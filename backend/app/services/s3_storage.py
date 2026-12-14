from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import hashlib
import mimetypes
import os
import tempfile
from uuid import UUID

import boto3
from boto3.s3.transfer import TransferConfig
from botocore.config import Config
from botocore.exceptions import ClientError
from fastapi.responses import RedirectResponse

from ..models import Recording
from .recording_chunks import RecordingChunkConflict
from .storage import LocalFilesystemStorage


class S3CompatibleStorage:
    """Private-bucket S3-compatible adapter.

    Browser chunks are stored as individual objects. Final WebM assembly is
    streamed through a temporary file and uploaded with the SDK transfer
    manager, avoiding S3's minimum multipart-part size constraint for browser
    MediaRecorder chunks.
    """

    def __init__(self, settings, client=None):
        self.bucket = settings.S3_BUCKET
        self.recording_url_ttl = settings.S3_RECORDING_URL_TTL_SECONDS
        self.image_url_ttl = settings.S3_IMAGE_URL_TTL_SECONDS
        self.assembly_temp_dir = Path(settings.S3_ASSEMBLY_TEMP_DIR).expanduser().resolve()
        self.client = client or boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL,
            region_name=settings.S3_REGION,
            aws_access_key_id=settings.S3_ACCESS_KEY_ID,
            aws_secret_access_key=settings.S3_SECRET_ACCESS_KEY,
            aws_session_token=settings.S3_SESSION_TOKEN,
            config=Config(
                signature_version="s3v4",
                connect_timeout=10,
                read_timeout=300,
                max_pool_connections=20,
                retries={"max_attempts": 5, "mode": "standard"},
                s3={"addressing_style": settings.S3_ADDRESSING_STYLE},
            ),
        )
        self.transfer_config = TransferConfig(
            multipart_threshold=8 * 1024 * 1024,
            multipart_chunksize=8 * 1024 * 1024,
            max_concurrency=4,
            use_threads=True,
        )

    def check_bucket_access(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError as exc:
            raise RuntimeError(
                f"Configured S3 bucket '{self.bucket}' is not reachable or not accessible."
            ) from exc

    def ensure_directories(self) -> None:
        self.assembly_temp_dir.mkdir(parents=True, exist_ok=True)
        self.check_bucket_access()

    @staticmethod
    def _safe_filename(value: str) -> str:
        return LocalFilesystemStorage._safe_filename(value)

    def _recording_key(self, storage_key: str | None) -> str | None:
        if not storage_key:
            return None
        return f"recordings/{self._safe_filename(storage_key)}"

    @staticmethod
    def _chunk_prefix(recording_id: UUID) -> str:
        return f"recordings/.recording-chunks/{recording_id}/"

    def _chunk_key(self, recording_id: UUID, sequence: int, chunk_id: UUID) -> str:
        return f"{self._chunk_prefix(recording_id)}{sequence:010d}-{chunk_id}.part"

    def _claim_key(self, recording_id: UUID, sequence: int) -> str:
        return f"{self._chunk_prefix(recording_id)}{sequence:010d}.claim"

    @staticmethod
    def _error_status(exc: ClientError) -> tuple[int, str]:
        response = exc.response or {}
        metadata = response.get("ResponseMetadata") or {}
        code = str((response.get("Error") or {}).get("Code", ""))
        return int(metadata.get("HTTPStatusCode", 0)), code

    @classmethod
    def _is_missing(cls, exc: ClientError) -> bool:
        status, code = cls._error_status(exc)
        return status == 404 or code in {"NoSuchKey", "NotFound", "404"}

    def _read_object(self, key: str) -> bytes:
        response = self.client.get_object(Bucket=self.bucket, Key=key)
        body = response["Body"]
        try:
            return body.read()
        finally:
            close = getattr(body, "close", None)
            if close:
                close()

    def _put_if_absent(self, key: str, content: bytes, *, metadata: dict[str, str] | None = None) -> None:
        args = {
            "Bucket": self.bucket,
            "Key": key,
            "Body": content,
            "IfNoneMatch": "*",
        }
        if metadata:
            args["Metadata"] = metadata
        try:
            self.client.put_object(**args)
        except ClientError as exc:
            status, code = self._error_status(exc)
            if status == 409 or code == "ConditionalRequestConflict":
                raise RecordingChunkConflict(
                    "Concurrent chunk write conflicted; retry the same chunk."
                ) from exc
            if status != 412 and code != "PreconditionFailed":
                raise
            if self._read_object(key) != content:
                raise RecordingChunkConflict(
                    "Chunk sequence or identity was already used with different content."
                ) from exc

    def _list_objects(self, prefix: str) -> list[dict]:
        objects: list[dict] = []
        token = None
        while True:
            args = {"Bucket": self.bucket, "Prefix": prefix}
            if token:
                args["ContinuationToken"] = token
            response = self.client.list_objects_v2(**args)
            objects.extend(response.get("Contents", []))
            if not response.get("IsTruncated"):
                break
            token = response.get("NextContinuationToken")
            if not token:
                raise RuntimeError("S3 list response is truncated without a continuation token.")
        return objects

    def _list_versions(self, prefix: str) -> list[dict]:
        versions: list[dict] = []
        key_marker = version_marker = None
        while True:
            args = {"Bucket": self.bucket, "Prefix": prefix}
            if key_marker:
                args["KeyMarker"] = key_marker
            if version_marker:
                args["VersionIdMarker"] = version_marker
            response = self.client.list_object_versions(**args)
            for field in ("Versions", "DeleteMarkers"):
                versions.extend(response.get(field, []))
            if not response.get("IsTruncated"):
                break
            key_marker = response.get("NextKeyMarker")
            version_marker = response.get("NextVersionIdMarker")
            if not key_marker:
                raise RuntimeError("S3 version listing is truncated without a key marker.")
        return versions

    def _delete_prefix_all_versions(self, prefix: str) -> int:
        versions = [
            item for item in self._list_versions(prefix)
            if str(item.get("Key", "")).startswith(prefix)
        ]
        keys = {str(item["Key"]) for item in versions}
        targets = [
            {"Key": str(item["Key"]), "VersionId": item["VersionId"]}
            for item in versions
        ]
        if not targets:
            # Defensive fallback for S3-compatible providers that do not return
            # unversioned objects from ListObjectVersions.
            keys = {
                str(item["Key"]) for item in self._list_objects(prefix)
            }
            return self._delete_keys(sorted(keys))

        for offset in range(0, len(targets), 1000):
            batch = targets[offset:offset + 1000]
            response = self.client.delete_objects(
                Bucket=self.bucket,
                Delete={"Objects": batch, "Quiet": True},
            )
            errors = response.get("Errors", [])
            if errors:
                raise RuntimeError(
                    f"S3 prefix deletion failed for {len(errors)} version(s)."
                )
        return len(keys)

    def _delete_keys(self, keys: list[str]) -> int:
        deleted_logical_keys = 0
        groups: dict[str, list[str]] = {}
        unique_keys = list(dict.fromkeys(keys))
        parent_counts: dict[str, int] = {}
        for key in unique_keys:
            parent = key.rsplit("/", 1)[0] + "/" if "/" in key else ""
            parent_counts[parent] = parent_counts.get(parent, 0) + 1
        for key in unique_keys:
            parent = key.rsplit("/", 1)[0] + "/" if "/" in key else ""
            # Exact-key prefix avoids listing the whole recordings/ namespace
            # when deleting a single final recording object.
            prefix = parent if parent_counts[parent] > 1 else key
            groups.setdefault(prefix, []).append(key)

        for prefix, group_keys in groups.items():
            wanted = set(group_keys)
            versions = [
                item for item in self._list_versions(prefix)
                if item.get("Key") in wanted
            ]
            by_key: dict[str, list[dict]] = {}
            for item in versions:
                by_key.setdefault(str(item["Key"]), []).append(item)

            targets = []
            existing_logical_keys = 0
            for key in group_keys:
                matching = by_key.get(key, [])
                if matching:
                    existing_logical_keys += 1
                    targets.extend(
                        {"Key": key, "VersionId": item["VersionId"]}
                        for item in matching
                    )
                else:
                    try:
                        self.client.head_object(Bucket=self.bucket, Key=key)
                    except ClientError as exc:
                        if self._is_missing(exc):
                            continue
                        raise
                    existing_logical_keys += 1
                    targets.append({"Key": key})

            for offset in range(0, len(targets), 1000):
                batch = targets[offset:offset + 1000]
                if not batch:
                    continue
                response = self.client.delete_objects(
                    Bucket=self.bucket,
                    Delete={"Objects": batch, "Quiet": True},
                )
                errors = response.get("Errors", [])
                if errors:
                    raise RuntimeError(
                        f"S3 object deletion failed for {len(errors)} version/object(s)."
                    )
            deleted_logical_keys += existing_logical_keys
        return deleted_logical_keys


    def recording_chunk_bytes(self, recording_id: UUID) -> int:
        return sum(
            int(item.get("Size", 0))
            for item in self._list_objects(self._chunk_prefix(recording_id))
            if str(item.get("Key", "")).endswith(".part")
        )

    def recording_chunk_matches(
        self, recording_id: UUID, sequence: int, chunk_id: UUID, content: bytes
    ) -> bool:
        key = self._chunk_key(recording_id, sequence, chunk_id)
        try:
            stored = self._read_object(key)
        except ClientError as exc:
            if self._is_missing(exc):
                return False
            raise
        return hashlib.sha256(stored).digest() == hashlib.sha256(content).digest()

    def store_recording_chunk(
        self, recording_id: UUID, sequence: int, chunk_id: UUID, content: bytes
    ) -> None:
        if sequence < 0:
            raise ValueError("Chunk sequence must be non-negative.")
        digest = hashlib.sha256(content).hexdigest()
        claim = f"{chunk_id}\n{digest}\n".encode("ascii")
        self._put_if_absent(
            self._claim_key(recording_id, sequence),
            claim,
            metadata={"sha256": hashlib.sha256(claim).hexdigest()},
        )
        self._put_if_absent(
            self._chunk_key(recording_id, sequence, chunk_id),
            content,
            metadata={"sha256": digest},
        )

    def assemble_recording_chunks(self, recording_id: UUID, storage_key: str) -> int:
        prefix = self._chunk_prefix(recording_id)
        chunks = sorted(
            (
                item for item in self._list_objects(prefix)
                if str(item.get("Key", "")).endswith(".part")
            ),
            key=lambda item: str(item["Key"]),
        )
        if not chunks:
            return 0
        sequences = [
            int(Path(str(item["Key"])).name.split("-", 1)[0])
            for item in chunks
        ]
        if sequences != list(range(len(sequences))):
            raise RecordingChunkConflict("Recording chunks are incomplete or out of order.")

        final_key = self._recording_key(storage_key)
        if not final_key:
            raise ValueError("Recording storage key is required.")
        total = 0
        temp_path: Path | None = None
        try:
            self.assembly_temp_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                prefix="okala-recording-",
                suffix=".webm",
                dir=self.assembly_temp_dir,
                delete=False,
            ) as temp:
                temp_path = Path(temp.name)
                for item in chunks:
                    response = self.client.get_object(
                        Bucket=self.bucket, Key=item["Key"]
                    )
                    body = response["Body"]
                    try:
                        while block := body.read(1024 * 1024):
                            temp.write(block)
                            total += len(block)
                    finally:
                        close = getattr(body, "close", None)
                        if close:
                            close()
                temp.flush()
                os.fsync(temp.fileno())
            self.client.upload_file(
                str(temp_path),
                self.bucket,
                final_key,
                ExtraArgs={"ContentType": "video/webm"},
                Config=self.transfer_config,
            )
            return total
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)

    def cleanup_recording_chunks(self, recording_id: UUID) -> None:
        self._delete_prefix_all_versions(self._chunk_prefix(recording_id))

    def recording_size(self, storage_key: str | None) -> int:
        key = self._recording_key(storage_key)
        if not key:
            return 0
        try:
            response = self.client.head_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            if self._is_missing(exc):
                return 0
            raise
        return int(response.get("ContentLength", 0))

    def recording_exists(self, storage_key: str | None) -> bool:
        key = self._recording_key(storage_key)
        if not key:
            return False
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError as exc:
            if self._is_missing(exc):
                return False
            raise

    def recording_storage_bytes(self, recordings: list[Recording]) -> int:
        total = 0
        for item in recordings:
            total += max(
                self.recording_size(item.storage_key),
                self.recording_chunk_bytes(item.id),
            )
        return total

    def delete_recording_artifacts(self, recording: Recording) -> int:
        deleted = 0
        key = self._recording_key(recording.storage_key)
        if key:
            deleted += self._delete_keys([key])
        deleted += self._delete_prefix_all_versions(
            self._chunk_prefix(recording.id)
        )
        return deleted

    def _presigned_response(self, key: str, ttl: int) -> RedirectResponse:
        url = self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=ttl,
        )
        return RedirectResponse(url, status_code=307)

    def recording_response(self, storage_key: str):
        key = self._recording_key(storage_key)
        if not key or not self.recording_exists(storage_key):
            raise FileNotFoundError(storage_key)
        return self._presigned_response(key, self.recording_url_ttl)

    @staticmethod
    def _hash_file(path: Path) -> tuple[str, int]:
        digest = hashlib.sha256()
        size = 0
        with path.open("rb") as source:
            while block := source.read(1024 * 1024):
                digest.update(block)
                size += len(block)
        return digest.hexdigest(), size

    def _hash_object(self, key: str) -> tuple[str, int]:
        response = self.client.get_object(Bucket=self.bucket, Key=key)
        body = response["Body"]
        digest = hashlib.sha256()
        size = 0
        try:
            while block := body.read(1024 * 1024):
                digest.update(block)
                size += len(block)
        finally:
            close = getattr(body, "close", None)
            if close:
                close()
        return digest.hexdigest(), size

    def import_local_file(
        self,
        source_path: str | Path,
        object_key: str,
        *,
        dry_run: bool = True,
    ) -> dict:
        """Checksum-verified, non-overwriting local-to-S3 copy primitive."""
        source = Path(source_path)
        if source.is_symlink() or not source.is_file():
            raise ValueError(f"Migration source is not a regular file: {source}")
        source = source.resolve()
        key_path = Path(object_key)
        key_parts = object_key.split("/")
        if (
            not object_key
            or object_key.startswith("/")
            or chr(92) in object_key
            or any(part in {"", ".", ".."} for part in key_parts)
            or ".." in key_path.parts
            or key_path.name in {"", ".", ".."}
            or not object_key.startswith(("recordings/", "images/"))
        ):
            raise ValueError(f"Unsafe migration object key: {object_key}")

        source_sha, source_size = self._hash_file(source)
        if source_size > 5_000_000_000:
            raise ValueError("S3 single-PUT migration supports files up to 5 GB.")
        try:
            existing = self.client.head_object(Bucket=self.bucket, Key=object_key)
        except ClientError as exc:
            if not self._is_missing(exc):
                raise
            existing = None

        if existing is not None:
            existing_size = int(existing.get("ContentLength", 0))
            existing_sha, verified_size = self._hash_object(object_key)
            if existing_size != source_size or verified_size != source_size or existing_sha != source_sha:
                raise RuntimeError(
                    f"Destination conflict for {object_key}: existing object differs from local source."
                )
            return {
                "status": "already_present",
                "key": object_key,
                "bytes": source_size,
                "sha256": source_sha,
            }

        if dry_run:
            return {
                "status": "would_copy",
                "key": object_key,
                "bytes": source_size,
                "sha256": source_sha,
            }

        content_type = mimetypes.guess_type(source.name)[0] or "application/octet-stream"
        try:
            with source.open("rb") as body:
                self.client.put_object(
                    Bucket=self.bucket,
                    Key=object_key,
                    Body=body,
                    ContentLength=source_size,
                    ContentType=content_type,
                    Metadata={"sha256": source_sha},
                    IfNoneMatch="*",
                )
        except ClientError as exc:
            status, code = self._error_status(exc)
            if status != 412 and code != "PreconditionFailed":
                raise
            # Another migration worker may have created the object. Accept it
            # only if its full content checksum and size match.
            existing_sha, existing_size = self._hash_object(object_key)
            if existing_size != source_size or existing_sha != source_sha:
                raise RuntimeError(
                    f"Destination conflict for {object_key}: concurrent object differs from local source."
                ) from exc
            return {
                "status": "already_present",
                "key": object_key,
                "bytes": source_size,
                "sha256": source_sha,
            }

        verified_sha, verified_size = self._hash_object(object_key)
        if verified_size != source_size or verified_sha != source_sha:
            raise RuntimeError(
                f"Post-upload checksum verification failed for {object_key}."
            )
        return {
            "status": "copied",
            "key": object_key,
            "bytes": source_size,
            "sha256": source_sha,
        }

    def save_image(self, filename: str, content: bytes) -> None:
        safe_name = self._safe_filename(filename)
        key = f"images/{safe_name}"
        content_type = mimetypes.guess_type(safe_name)[0] or "application/octet-stream"
        self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=content,
            ContentType=content_type,
        )

    def image_response(self, filename: str):
        safe_name = self._safe_filename(filename)
        key = f"images/{safe_name}"
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            if self._is_missing(exc):
                raise FileNotFoundError(filename) from exc
            raise
        return self._presigned_response(key, self.image_url_ttl)

    def audit_storage(
        self,
        recordings: list[Recording],
        image_references: list[tuple[str, str, str | None]],
    ) -> dict:
        from urllib.parse import urlsplit

        rows_by_id = {str(item.id): item for item in recordings}
        recording_keys = set()
        for item in recordings:
            if item.storage_key:
                try:
                    recording_keys.add(self._recording_key(item.storage_key))
                except ValueError:
                    pass
        recording_objects = self._list_objects("recordings/")
        final_objects = [
            item for item in recording_objects
            if str(item.get("Key", "")).startswith("recordings/")
            and not str(item.get("Key", "")).startswith("recordings/.recording-chunks/")
        ]
        object_keys = {str(item["Key"]) for item in final_objects}
        all_recording_versions = self._list_versions("recordings/")
        hidden_final_versions: dict[str, int] = {}
        for version in all_recording_versions:
            key = str(version.get("Key", ""))
            if (
                key.startswith("recordings/")
                and not key.startswith("recordings/.recording-chunks/")
                and key not in object_keys
            ):
                hidden_final_versions[key] = hidden_final_versions.get(key, 0) + 1
        missing_files = []
        missing_storage_keys = []
        invalid_storage_keys = []
        for row in recordings:
            status = getattr(row.status, "value", str(row.status))
            if not row.storage_key:
                if status == "COMPLETE" or bool(getattr(row, "is_complete", False)):
                    missing_storage_keys.append({"recording_id": str(row.id), "status": status})
                continue
            try:
                key = self._recording_key(row.storage_key)
            except ValueError:
                invalid_storage_keys.append({"recording_id": str(row.id), "storage_key": str(row.storage_key)})
                continue
            if status != "RECORDING" and key not in object_keys:
                missing_files.append({"recording_id": str(row.id), "storage_key": str(row.storage_key), "status": status})

        orphan_final_files = [
            {"file": key.removeprefix("recordings/"), "bytes": int(item.get("Size", 0))}
            for item in final_objects
            for key in [str(item["Key"])]
            if key not in recording_keys
        ]
        orphan_noncurrent_recording_versions = [
            {"file": key.removeprefix("recordings/"), "version_count": count}
            for key, count in sorted(hidden_final_versions.items())
            if key not in recording_keys
        ]

        chunk_prefix = "recordings/.recording-chunks/"
        chunk_objects = [
            item for item in recording_objects
            if str(item.get("Key", "")).startswith(chunk_prefix)
        ]
        grouped: dict[str, list[dict]] = {}
        for item in chunk_objects:
            relative = str(item["Key"])[len(chunk_prefix):]
            recording_id = relative.split("/", 1)[0]
            if recording_id:
                grouped.setdefault(recording_id, []).append(item)
        pending_chunk_dirs = []
        orphan_chunk_dirs = []
        stale_chunk_dirs = []
        pending_chunk_bytes = 0
        for recording_id, items in sorted(grouped.items()):
            size = sum(int(item.get("Size", 0)) for item in items)
            pending_chunk_bytes += size
            row = rows_by_id.get(recording_id)
            status = getattr(row.status, "value", str(row.status)) if row is not None else None
            entry = {
                "recording_id": recording_id,
                "file_count": len(items),
                "bytes": size,
                "files": [str(item["Key"]).split("/", 3)[-1] for item in items],
                "status": status,
            }
            pending_chunk_dirs.append(entry)
            if row is None:
                orphan_chunk_dirs.append(entry)
            elif status != "RECORDING":
                stale_chunk_dirs.append(entry)

        image_objects = self._list_objects("images/")
        image_keys = {str(item["Key"]) for item in image_objects}
        referenced_names: set[str] = set()
        missing_images = []
        invalid_images = []
        for entity_type, entity_id, image_url in image_references:
            if not image_url:
                continue
            parsed = urlsplit(str(image_url))
            if parsed.scheme or parsed.netloc:
                continue
            path = parsed.path
            prefix = "/uploads/"
            filename = path[len(prefix):] if path.startswith(prefix) else ""
            if not filename or "/" in filename or chr(92) in filename or filename in {".", ".."}:
                invalid_images.append({
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "image_url": str(image_url),
                })
                continue
            referenced_names.add(filename)
            if f"images/{filename}" not in image_keys:
                missing_images.append({
                    "entity_type": entity_type,
                    "entity_id": str(entity_id),
                    "image_url": str(image_url),
                })

        orphan_images = [
            {"file": str(item["Key"]).removeprefix("images/"), "bytes": int(item.get("Size", 0))}
            for item in image_objects
            if str(item["Key"]).removeprefix("images/") not in referenced_names
        ]
        final_bytes = sum(int(item.get("Size", 0)) for item in final_objects)
        image_bytes = sum(int(item.get("Size", 0)) for item in image_objects)
        recording_report = {
            "root": f"s3://{self.bucket}/recordings",
            "recording_rows": len(recordings),
            "referenced_files_missing": missing_files,
            "recordings_missing_storage_keys": missing_storage_keys,
            "invalid_storage_keys": invalid_storage_keys,
            "orphan_final_files": orphan_final_files,
            "orphan_noncurrent_recording_versions": orphan_noncurrent_recording_versions,
            "pending_chunk_directories": pending_chunk_dirs,
            "orphan_chunk_directories": orphan_chunk_dirs,
            "stale_chunk_directories": stale_chunk_dirs,
            "temporary_files": [],
            "stale_temporary_files": [],
            "final_file_count": len(final_objects),
            "final_file_bytes": final_bytes,
            "pending_chunk_bytes": pending_chunk_bytes,
            "has_issues": bool(
                missing_files or missing_storage_keys or invalid_storage_keys
                or orphan_final_files or orphan_noncurrent_recording_versions
                or orphan_chunk_dirs or stale_chunk_dirs
            ),
        }
        image_report = {
            "root": f"s3://{self.bucket}/images",
            "referenced_image_count": len(referenced_names),
            "referenced_images_missing": missing_images,
            "invalid_image_references": invalid_images,
            "orphan_image_files": orphan_images,
            "image_file_count": len(image_objects),
            "image_file_bytes": image_bytes,
            "has_issues": bool(missing_images or invalid_images or orphan_images),
        }
        return {
            "recordings": recording_report,
            "images": image_report,
            "has_issues": recording_report["has_issues"] or image_report["has_issues"],
        }

    def _list_multipart_uploads(self) -> list[dict]:
        uploads: list[dict] = []
        key_marker = upload_id_marker = None
        while True:
            args = {"Bucket": self.bucket}
            if key_marker:
                args["KeyMarker"] = key_marker
            if upload_id_marker:
                args["UploadIdMarker"] = upload_id_marker
            response = self.client.list_multipart_uploads(**args)
            uploads.extend(response.get("Uploads", []))
            if not response.get("IsTruncated"):
                break
            key_marker = response.get("NextKeyMarker")
            upload_id_marker = response.get("NextUploadIdMarker")
            if not key_marker:
                raise RuntimeError("S3 multipart listing is truncated without a key marker.")
        return uploads

    def stale_temp_report(self, older_than_seconds: int) -> dict:
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=max(0, older_than_seconds))
        now = datetime.now(timezone.utc)
        stale_multipart = []
        retained_multipart = 0
        for item in self._list_multipart_uploads():
            if not str(item.get("Key", "")).startswith("recordings/"):
                continue
            initiated = item.get("Initiated")
            if initiated is None:
                continue
            if initiated.tzinfo is None:
                initiated = initiated.replace(tzinfo=timezone.utc)
            age_seconds = max(0, int((now - initiated).total_seconds()))
            if initiated <= cutoff:
                stale_multipart.append({
                    "kind": "incomplete_multipart_upload",
                    "key": str(item["Key"]),
                    "upload_id": str(item["UploadId"]),
                    "age_seconds": age_seconds,
                    "bytes": 0,
                })
            else:
                retained_multipart += 1

        stale_local = []
        retained_local = 0
        if self.assembly_temp_dir.is_dir() and not self.assembly_temp_dir.is_symlink():
            for path in self.assembly_temp_dir.glob("okala-recording-*.webm"):
                if not path.is_file() or path.is_symlink():
                    continue
                try:
                    stat = path.stat()
                    age_seconds = max(0, int(now.timestamp() - stat.st_mtime))
                    item = {
                        "kind": "local_assembly_temp_file",
                        "path": str(path),
                        "age_seconds": age_seconds,
                        "bytes": stat.st_size,
                    }
                    if stat.st_mtime <= cutoff.timestamp():
                        stale_local.append(item)
                    else:
                        retained_local += 1
                except OSError:
                    continue

        stale = stale_local + stale_multipart
        return {
            "files": stale,
            "files_would_be_removed": len(stale),
            "bytes_would_be_removed": sum(item["bytes"] for item in stale_local),
            "files_retained": retained_local + retained_multipart,
            "age_threshold_seconds": older_than_seconds,
            "kind": "s3_multipart_and_local_assembly_temps",
        }


    def cleanup_stale_temp_files(self, older_than_seconds: int) -> dict:
        report = self.stale_temp_report(older_than_seconds)
        removed = 0
        bytes_removed = 0
        for item in report["files"]:
            if item["kind"] == "incomplete_multipart_upload":
                try:
                    self.client.abort_multipart_upload(
                        Bucket=self.bucket,
                        Key=item["key"],
                        UploadId=item["upload_id"],
                    )
                except ClientError as exc:
                    status, code = self._error_status(exc)
                    # Multiple API instances may run the same daily cleanup.
                    # An upload already aborted by a peer is an idempotent success.
                    if status != 404 and code not in {"NoSuchUpload", "NotFound", "404"}:
                        raise
            elif item["kind"] == "local_assembly_temp_file":
                Path(item["path"]).unlink(missing_ok=True)
                bytes_removed += int(item["bytes"])
            removed += 1
        return {
            "files_removed": removed,
            "bytes_removed": bytes_removed,
            "files_retained": report["files_retained"],
        }
