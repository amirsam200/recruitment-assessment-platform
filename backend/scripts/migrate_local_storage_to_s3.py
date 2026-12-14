from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from sqlalchemy import select

from app.config import get_settings
from app.db import get_sessionmaker
from app.models import Option, Question, Recording
from app.services.s3_storage import S3CompatibleStorage


STABLE_CLAIM = re.compile(r"^\d{10}\.claim$")


def collect_migration_files(recordings_root: Path, images_root: Path):
    entries = []
    skipped = []

    for path in sorted(recordings_root.rglob("*")):
        if path.is_symlink():
            skipped.append({"path": str(path), "reason": "symbolic_link"})
            continue
        if not path.is_file():
            continue
        relative = path.relative_to(recordings_root)
        if relative.parts and relative.parts[0] == ".recording-chunks":
            if path.name.startswith((".upload-", ".claim-", ".recording-")):
                skipped.append({"path": str(path), "reason": "temporary_file"})
            elif path.suffix == ".part" or STABLE_CLAIM.fullmatch(path.name):
                key = "recordings/" + relative.as_posix()
                entries.append((path, key, "recording_chunk"))
            else:
                skipped.append({"path": str(path), "reason": "unsupported_recording_artifact"})
        elif len(relative.parts) == 1 and path.suffix.lower() == ".webm":
            entries.append((path, f"recordings/{path.name}", "recording"))
        else:
            skipped.append({"path": str(path), "reason": "unsupported_recording_file"})

    for path in sorted(images_root.rglob("*")):
        if path.is_symlink():
            skipped.append({"path": str(path), "reason": "symbolic_link"})
            continue
        if not path.is_file():
            continue
        relative = path.relative_to(images_root)
        if len(relative.parts) != 1:
            skipped.append({"path": str(path), "reason": "nested_image_path_not_supported"})
            continue
        if path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
            skipped.append({"path": str(path), "reason": "unsupported_image_file"})
            continue
        entries.append((path, f"images/{path.name}", "exam_image"))

    return entries, skipped


async def load_database_references():
    async with get_sessionmaker()() as db:
        recordings = list((await db.scalars(select(Recording))).all())
        questions = list((await db.execute(
            select(Question.id, Question.image_url)
        )).all())
        options = list((await db.execute(
            select(Option.id, Option.image_url)
        )).all())
    return recordings, questions, options


def validate_local_references(
    recordings_root: Path,
    images_root: Path,
    entries,
    recordings,
    questions,
    options,
):
    available_keys = {key for _, key, _ in entries}
    errors = []

    for recording in recordings:
        storage_key = recording.storage_key
        status = getattr(recording.status, "value", str(recording.status))
        if not storage_key:
            if status == "COMPLETE" or bool(getattr(recording, "is_complete", False)):
                errors.append({
                    "entity": "recording",
                    "id": str(recording.id),
                    "error": "complete_recording_missing_storage_key",
                })
            continue
        if "/" in storage_key or chr(92) in storage_key or storage_key in {".", ".."}:
            errors.append({
                "entity": "recording",
                "id": str(recording.id),
                "error": "invalid_storage_key",
                "storage_key": storage_key,
            })
            continue
        # storage_key is assigned on the first uploaded chunk. The final
        # WebM is only expected after successful assembly, so only COMPLETE
        # recordings must have the final file. In-progress/incomplete chunks
        # are discovered and migrated independently under .recording-chunks.
        if status != "COMPLETE" and not bool(getattr(recording, "is_complete", False)):
            continue
        source = recordings_root / storage_key
        if source.is_symlink() or not source.is_file() or f"recordings/{storage_key}" not in available_keys:
            errors.append({
                "entity": "recording",
                "id": str(recording.id),
                "error": "referenced_local_recording_missing",
                "storage_key": storage_key,
            })

    for entity_type, rows in (("question", questions), ("option", options)):
        for row in rows:
            image_url = row.image_url
            if not image_url:
                continue
            parsed = urlsplit(str(image_url))
            if parsed.scheme or parsed.netloc:
                continue
            path = parsed.path
            prefix = "/uploads/"
            filename = path[len(prefix):] if path.startswith(prefix) else ""
            if not filename or "/" in filename or chr(92) in filename or filename in {".", ".."}:
                errors.append({
                    "entity": entity_type,
                    "id": str(row.id),
                    "error": "invalid_local_image_reference",
                    "image_url": str(image_url),
                })
                continue
            source = images_root / filename
            if source.is_symlink() or not source.is_file() or f"images/{filename}" not in available_keys:
                errors.append({
                    "entity": entity_type,
                    "id": str(row.id),
                    "error": "referenced_local_image_missing",
                    "image_url": str(image_url),
                })

    return errors


def validate_s3_settings(settings) -> None:
    if not settings.S3_BUCKET.strip():
        raise RuntimeError("S3_BUCKET must be configured for local-to-S3 migration.")
    if not settings.S3_REGION.strip():
        raise RuntimeError("S3_REGION must be configured for local-to-S3 migration.")
    if not settings.S3_ASSEMBLY_TEMP_DIR_CONFIGURED or not Path(settings.S3_ASSEMBLY_TEMP_DIR).expanduser().is_absolute():
        raise RuntimeError("S3_ASSEMBLY_TEMP_DIR must be explicitly configured as an absolute path for S3 migration.")
    if settings.APP_ENV.lower() == "production" and settings.S3_ENDPOINT_URL and not settings.S3_ENDPOINT_URL.startswith("https://"):
        raise RuntimeError("Production S3_ENDPOINT_URL must use HTTPS.")
    if bool(settings.S3_ACCESS_KEY_ID) != bool(settings.S3_SECRET_ACCESS_KEY):
        raise RuntimeError("S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY must be configured together.")
    if settings.S3_SESSION_TOKEN and not (settings.S3_ACCESS_KEY_ID and settings.S3_SECRET_ACCESS_KEY):
        raise RuntimeError("S3_SESSION_TOKEN requires S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY.")
    if settings.S3_ADDRESSING_STYLE not in {"path", "virtual"}:
        raise RuntimeError("S3_ADDRESSING_STYLE must be either path or virtual.")
    if not 60 <= settings.S3_RECORDING_URL_TTL_SECONDS <= 86400:
        raise RuntimeError("S3_RECORDING_URL_TTL_SECONDS must be between 60 and 86400.")
    if not 60 <= settings.S3_IMAGE_URL_TTL_SECONDS <= 3600:
        raise RuntimeError("S3_IMAGE_URL_TTL_SECONDS must be between 60 and 3600.")


async def run_migration(apply: bool, as_json: bool) -> int:
    settings = get_settings()
    validate_s3_settings(settings)

    recordings_root = Path(settings.RECORDINGS_DIR).resolve()
    images_root = Path(settings.IMAGE_UPLOAD_DIR).resolve()
    if not recordings_root.is_dir():
        raise RuntimeError(f"Recording source directory does not exist: {recordings_root}")
    if not images_root.is_dir():
        raise RuntimeError(f"Image source directory does not exist: {images_root}")

    entries, skipped = collect_migration_files(recordings_root, images_root)
    recordings, questions, options = await load_database_references()
    reference_errors = validate_local_references(
        recordings_root, images_root, entries, recordings, questions, options
    )

    report = {
        "mode": "apply" if apply else "dry_run",
        "bucket": settings.S3_BUCKET,
        "recordings_source": str(recordings_root),
        "images_source": str(images_root),
        "database_recording_rows_checked": len(recordings),
        "database_question_image_refs_checked": sum(1 for row in questions if row.image_url),
        "database_option_image_refs_checked": sum(1 for row in options if row.image_url),
        "reference_errors": reference_errors,
        "files_discovered": len(entries),
        "files_skipped": len(skipped),
        "skipped": skipped,
        "files_would_copy": 0,
        "bytes_would_copy": 0,
        "files_copied": 0,
        "files_already_present": 0,
        "bytes_copied": 0,
        "bytes_verified": 0,
        "errors": [],
        "results": [],
        "source_files_deleted": 0,
        "database_rows_changed": 0,
    }

    if reference_errors:
        report["has_errors"] = True
        report["errors"].append({
            "error": "Local source is missing one or more files referenced by the database. No S3 writes were attempted."
        })
    else:
        storage = S3CompatibleStorage(settings)
        # A dry run may contact the bucket but must not create local directories.
        if apply:
            storage.ensure_directories()
        else:
            storage.check_bucket_access()
        for source, key, kind in entries:
            try:
                result = storage.import_local_file(source, key, dry_run=not apply)
                report["results"].append({"kind": kind, "source": str(source), **result})
                if result["status"] == "would_copy":
                    report["files_would_copy"] += 1
                    report["bytes_would_copy"] += result["bytes"]
                elif result["status"] == "copied":
                    report["files_copied"] += 1
                    report["bytes_copied"] += result["bytes"]
                    report["bytes_verified"] += result["bytes"]
                elif result["status"] == "already_present":
                    report["files_already_present"] += 1
                    report["bytes_verified"] += result["bytes"]
            except Exception as exc:
                report["errors"].append({
                    "source": str(source),
                    "key": key,
                    "error": f"{type(exc).__name__}: {exc}",
                })

    report["has_errors"] = bool(report["errors"])
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Mode: {report['mode'].upper()}")
        print(f"Bucket: {report['bucket']}")
        print(f"Database recording rows checked: {report['database_recording_rows_checked']}")
        print(f"Question/option image references checked: {report['database_question_image_refs_checked'] + report['database_option_image_refs_checked']}")
        print(f"Files discovered: {report['files_discovered']}")
        print(f"Files skipped: {report['files_skipped']}")
        print(f"Files that would be copied: {report['files_would_copy']}")
        print(f"Bytes that would be copied: {report['bytes_would_copy']}")
        print(f"Files copied: {report['files_copied']}")
        print(f"Already present and checksum-verified: {report['files_already_present']}")
        print(f"Bytes copied: {report['bytes_copied']}")
        print(f"Bytes checksum-verified: {report['bytes_verified']}")
        print(f"Reference/preflight errors: {len(reference_errors)}")
        print(f"Migration errors: {len(report['errors'])}")
        print("Source files deleted: 0")
        print("Database rows changed: 0")
        for item in reference_errors:
            print(f"REFERENCE ERROR: {item}")
        for item in report["errors"]:
            print(f"ERROR {item.get('source', '')} -> {item.get('key', '')}: {item['error']}")
        if not apply and not report["has_errors"]:
            print("Dry run only. No object was written; re-run with --apply after reviewing the report.")

    return 1 if report["has_errors"] else 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Dry-run-first, checksum-verified migration of local recording chunks, final recordings and exam images to S3."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Upload missing objects and verify their full SHA-256 checksum. Local sources are never deleted.",
    )
    parser.add_argument("--confirm-quiesced", action="store_true", help="Confirm Backend candidate uploads and retention jobs are stopped for the apply window.")
    parser.add_argument("--json", action="store_true", help="Print the full migration manifest as JSON.")
    args = parser.parse_args()
    if args.apply and not args.confirm_quiesced:
        parser.error("--apply requires --confirm-quiesced after stopping Backend writes and retention jobs.")
    return asyncio.run(run_migration(apply=args.apply, as_json=args.json))


if __name__ == "__main__":
    raise SystemExit(main())
