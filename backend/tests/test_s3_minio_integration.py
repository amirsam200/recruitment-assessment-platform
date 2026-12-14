from __future__ import annotations

import os
from pathlib import Path
import time
from types import SimpleNamespace
from urllib.request import Request, urlopen
from uuid import uuid4

import boto3
import pytest
from botocore.config import Config

from app.services.recording_chunks import RecordingChunkConflict
from app.services.s3_storage import S3CompatibleStorage


pytestmark = pytest.mark.skipif(
    not os.getenv("OKALA_S3_ENDPOINT"),
    reason="S3-compatible integration service is not configured.",
)


def _settings(bucket: str, temp_dir: Path):
    return SimpleNamespace(
        S3_BUCKET=bucket,
        S3_ENDPOINT_URL=os.environ["OKALA_S3_ENDPOINT"],
        S3_REGION="us-east-1",
        S3_ACCESS_KEY_ID=os.environ["MINIO_ROOT_USER"],
        S3_SECRET_ACCESS_KEY=os.environ["MINIO_ROOT_PASSWORD"],
        S3_SESSION_TOKEN=None,
        S3_ADDRESSING_STYLE="path",
        S3_RECORDING_URL_TTL_SECONDS=300,
        S3_IMAGE_URL_TTL_SECONDS=300,
        S3_ASSEMBLY_TEMP_DIR=str(temp_dir),
    )


def test_s3_compatible_server_smoke(tmp_path):
    client = boto3.client(
        "s3",
        endpoint_url=os.environ["OKALA_S3_ENDPOINT"],
        region_name="us-east-1",
        aws_access_key_id=os.environ["MINIO_ROOT_USER"],
        aws_secret_access_key=os.environ["MINIO_ROOT_PASSWORD"],
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            retries={"max_attempts": 10, "mode": "standard"},
        ),
    )
    bucket = f"okala-ci-{uuid4().hex[:20]}"

    # Silo may be running before its S3 API finishes initialization.
    last_error = None
    for _ in range(30):
        try:
            client.create_bucket(Bucket=bucket)
            last_error = None
            break
        except Exception as exc:  # noqa: BLE001 - bounded service readiness retry
            last_error = exc
            time.sleep(1)
    if last_error is not None:
        raise last_error

    client.put_bucket_versioning(
        Bucket=bucket,
        VersioningConfiguration={"Status": "Enabled"},
    )
    storage = S3CompatibleStorage(_settings(bucket, tmp_path))
    storage.check_bucket_access()

    recording_id = uuid4()
    chunk_id = uuid4()
    chunk = b"minio-recording-chunk"
    storage.store_recording_chunk(recording_id, 0, chunk_id, chunk)
    storage.store_recording_chunk(recording_id, 0, chunk_id, chunk)
    with pytest.raises(RecordingChunkConflict):
        storage.store_recording_chunk(recording_id, 0, uuid4(), b"different-content")

    assembled_size = storage.assemble_recording_chunks(recording_id, f"{recording_id}.webm")
    assert assembled_size == len(chunk)
    assert storage.recording_exists(f"{recording_id}.webm")
    recording_redirect = storage.recording_response(f"{recording_id}.webm")
    assert recording_redirect.status_code == 307
    assert "X-Amz-Signature=" in recording_redirect.headers["location"]
    with urlopen(Request(
        recording_redirect.headers["location"],
        headers={"Range": "bytes=0-4"},
    )) as response:
        assert response.status == 206
        assert response.read() == chunk[:5]

    storage.save_image("question-image.png", b"image-bytes")
    image_redirect = storage.image_response("question-image.png")
    assert image_redirect.status_code == 307
    assert "X-Amz-Signature=" in image_redirect.headers["location"]
    with urlopen(image_redirect.headers["location"]) as response:
        assert response.read() == b"image-bytes"

    source = tmp_path / "migration-source.png"
    source.write_bytes(b"migration-image")
    copied = storage.import_local_file(source, "images/migrated.png", dry_run=False)
    assert copied["status"] == "copied"
    assert client.get_object(
        Bucket=bucket, Key="images/migrated.png"
    )["Body"].read() == b"migration-image"
    already_present = storage.import_local_file(source, "images/migrated.png", dry_run=False)
    assert already_present["status"] == "already_present"

    different = tmp_path / "different.png"
    different.write_bytes(b"not-the-same")
    with pytest.raises(RuntimeError, match="Destination conflict"):
        storage.import_local_file(different, "images/migrated.png", dry_run=False)

    recording = SimpleNamespace(id=recording_id, storage_key=f"{recording_id}.webm")
    assert storage.delete_recording_artifacts(recording) >= 1
    assert not storage.recording_exists(f"{recording_id}.webm")

    versions = client.list_object_versions(Bucket=bucket)
    objects = [
        {"Key": item["Key"], "VersionId": item["VersionId"]}
        for field in ("Versions", "DeleteMarkers")
        for item in versions.get(field, [])
    ]
    if objects:
        client.delete_objects(Bucket=bucket, Delete={"Objects": objects, "Quiet": True})
    client.delete_bucket(Bucket=bucket)
