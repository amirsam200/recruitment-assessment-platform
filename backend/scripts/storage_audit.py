from __future__ import annotations

import argparse
import asyncio
import json

from sqlalchemy import select

from app.config import get_settings
from app.db import get_sessionmaker
from app.models import Option, Question, Recording
from app.services.storage_audit import audit_image_storage, audit_recording_storage


async def run_audit() -> dict:
    settings = get_settings()
    async with get_sessionmaker()() as db:
        recordings = list((await db.scalars(select(Recording))).all())
        questions = list((await db.execute(
            select(Question.id, Question.image_url)
        )).all())
        options = list((await db.execute(
            select(Option.id, Option.image_url)
        )).all())

    recording_report = audit_recording_storage(settings.RECORDINGS_DIR, recordings)
    image_references = [
        *(("question", str(item.id), item.image_url) for item in questions),
        *(("option", str(item.id), item.image_url) for item in options),
    ]
    image_report = audit_image_storage(settings.IMAGE_UPLOAD_DIR, image_references)
    return {
        "recordings": recording_report,
        "images": image_report,
        "has_issues": recording_report["has_issues"] or image_report["has_issues"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Read-only audit of recording and exam-image database references and local files."
    )
    parser.add_argument("--json", action="store_true", help="Print the full report as JSON.")
    args = parser.parse_args()
    report = asyncio.run(run_audit())

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        recordings = report["recordings"]
        images = report["images"]
        print(f"Recording root: {recordings['root']}")
        print(f"Database recording rows: {recordings['recording_rows']}")
        print(f"Final files: {recordings['final_file_count']} ({recordings['final_file_bytes']} bytes)")
        print(f"Pending chunk bytes: {recordings['pending_chunk_bytes']}")
        for key, label in (
            ("referenced_files_missing", "Missing referenced recordings"),
            ("recordings_missing_storage_keys", "Complete recordings without storage keys"),
            ("invalid_storage_keys", "Invalid recording storage keys"),
            ("orphan_final_files", "Unreferenced final recording files"),
            ("orphan_chunk_directories", "Orphan chunk directories"),
            ("stale_chunk_directories", "Chunks belonging to non-recording rows"),
            ("stale_temporary_files", "Stale temporary recording files"),
        ):
            entries = recordings[key]
            print(f"{label}: {len(entries)}")
            for entry in entries:
                print(f"  - {entry}")
        print(f"Image root: {images['root']}")
        print(f"Referenced question/option images: {images['referenced_image_count']}")
        print(f"Image files: {images['image_file_count']} ({images['image_file_bytes']} bytes)")
        for key, label in (
            ("referenced_images_missing", "Missing referenced images"),
            ("invalid_image_references", "Invalid image references"),
            ("orphan_image_files", "Unreferenced image files"),
        ):
            entries = images[key]
            print(f"{label}: {len(entries)}")
            for entry in entries:
                print(f"  - {entry}")
        print("No files were changed or deleted.")

    return 1 if report["has_issues"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
