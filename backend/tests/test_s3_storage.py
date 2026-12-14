from datetime import datetime, timedelta, timezone
from io import BytesIO
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from botocore.exceptions import ClientError
from fastapi.responses import RedirectResponse

from app.services.recording_chunks import RecordingChunkConflict
from app.services.s3_storage import S3CompatibleStorage


class FakeS3Client:
    def __init__(self):
        self.objects = {}
        self.multipart_uploads = []
        self.aborted = []
        self.delete_calls = []
        self.head_bucket_calls = []

    @staticmethod
    def _not_found(operation):
        return ClientError(
            {"Error": {"Code": "NoSuchKey"}, "ResponseMetadata": {"HTTPStatusCode": 404}},
            operation,
        )

    def head_bucket(self, Bucket):
        self.head_bucket_calls.append(Bucket)
        return {}

    def put_object(self, Bucket, Key, Body, IfNoneMatch=None, Metadata=None, ContentType=None, ContentLength=None):
        if IfNoneMatch == "*" and Key in self.objects:
            raise ClientError(
                {"Error": {"Code": "PreconditionFailed"}, "ResponseMetadata": {"HTTPStatusCode": 412}},
                "PutObject",
            )
        data = Body.read() if hasattr(Body, "read") else bytes(Body)
        self.objects[Key] = {
            "Body": data,
            "Size": len(data),
            "Metadata": Metadata or {},
            "ContentType": ContentType,
            "LastModified": datetime.now(timezone.utc),
        }
        return {"ETag": '"fake-etag"'}

    def get_object(self, Bucket, Key):
        if Key not in self.objects:
            raise self._not_found("GetObject")
        return {"Body": BytesIO(self.objects[Key]["Body"])}

    def head_object(self, Bucket, Key):
        if Key not in self.objects:
            raise self._not_found("HeadObject")
        return {"ContentLength": self.objects[Key]["Size"]}

    def list_objects_v2(self, Bucket, Prefix, ContinuationToken=None):
        contents = [
            {"Key": key, "Size": value["Size"], "LastModified": value["LastModified"]}
            for key, value in sorted(self.objects.items())
            if key.startswith(Prefix)
        ]
        return {"Contents": contents, "IsTruncated": False}

    def list_object_versions(self, Bucket, Prefix, KeyMarker=None, VersionIdMarker=None):
        versions = [
            {"Key": key, "VersionId": "null", "IsLatest": True}
            for key in sorted(self.objects)
            if key.startswith(Prefix)
        ]
        return {"Versions": versions, "DeleteMarkers": [], "IsTruncated": False}

    def delete_objects(self, Bucket, Delete):
        self.delete_calls.extend(Delete["Objects"])
        deleted = []
        for item in Delete["Objects"]:
            key = item["Key"]
            if key in self.objects:
                del self.objects[key]
            deleted.append({"Key": key, "VersionId": item.get("VersionId", "null")})
        return {"Deleted": deleted}

    def delete_object(self, Bucket, Key):
        self.objects.pop(Key, None)
        return {}

    def upload_file(self, Filename, Bucket, Key, ExtraArgs=None, Config=None):
        with open(Filename, "rb") as source:
            data = source.read()
        self.objects[Key] = {
            "Body": data,
            "Size": len(data),
            "Metadata": {},
            "ContentType": (ExtraArgs or {}).get("ContentType"),
            "LastModified": datetime.now(timezone.utc),
        }

    def generate_presigned_url(self, ClientMethod, Params, ExpiresIn):
        return f"https://signed.example/{Params['Bucket']}/{Params['Key']}?ttl={ExpiresIn}"

    def list_multipart_uploads(self, Bucket, KeyMarker=None, UploadIdMarker=None):
        return {"Uploads": list(self.multipart_uploads), "IsTruncated": False}

    def abort_multipart_upload(self, Bucket, Key, UploadId):
        self.aborted.append((Key, UploadId))
        self.multipart_uploads = [
            item for item in self.multipart_uploads
            if (item["Key"], item["UploadId"]) != (Key, UploadId)
        ]
        return {}


def make_storage(tmp_path=None):
    settings = SimpleNamespace(
        S3_BUCKET="okala-private",
        S3_ENDPOINT_URL="https://s3.example.test",
        S3_ASSEMBLY_TEMP_DIR=str(tmp_path or Path(tempfile.gettempdir())),
        S3_REGION="us-east-1",
        S3_ACCESS_KEY_ID=None,
        S3_SECRET_ACCESS_KEY=None,
        S3_SESSION_TOKEN=None,
        S3_ADDRESSING_STYLE="path",
        S3_RECORDING_URL_TTL_SECONDS=3600,
        S3_IMAGE_URL_TTL_SECONDS=300,
    )
    client = FakeS3Client()
    return S3CompatibleStorage(settings, client=client), client


def test_s3_chunk_upload_is_idempotent_and_rejects_reused_sequence():
    storage, client = make_storage()
    recording_id = uuid4()
    chunk_id = uuid4()

    storage.store_recording_chunk(recording_id, 0, chunk_id, b"chunk-data")
    storage.store_recording_chunk(recording_id, 0, chunk_id, b"chunk-data")

    assert storage.recording_chunk_bytes(recording_id) == len(b"chunk-data")
    assert storage.recording_chunk_matches(
        recording_id, 0, chunk_id, b"chunk-data"
    )
    assert len(client.objects) == 2

    with pytest.raises(RecordingChunkConflict):
        storage.store_recording_chunk(recording_id, 0, uuid4(), b"different")


def test_s3_stale_cleanup_is_idempotent_when_another_instance_already_aborted_upload(tmp_path):
    storage, client = make_storage(tmp_path)
    client.multipart_uploads = [
        {
            "Key": "recordings/already-aborted.webm",
            "UploadId": "gone",
            "Initiated": datetime.now(timezone.utc) - timedelta(days=2),
        }
    ]

    def already_aborted(**kwargs):
        raise ClientError(
            {
                "Error": {"Code": "NoSuchUpload"},
                "ResponseMetadata": {"HTTPStatusCode": 404},
            },
            "AbortMultipartUpload",
        )

    client.abort_multipart_upload = already_aborted

    result = storage.cleanup_stale_temp_files(24 * 60 * 60)

    assert result == {
        "files_removed": 1,
        "bytes_removed": 0,
        "files_retained": 0,
    }


def test_s3_bucket_access_preflight_does_not_create_assembly_temp_directory(tmp_path):
    assembly_dir = tmp_path / "not-created"
    storage, client = make_storage(assembly_dir)

    storage.check_bucket_access()

    assert client.head_bucket_calls == ["okala-private"]
    assert not assembly_dir.exists()


def test_s3_assembles_ordered_chunks_and_preserves_quota_accounting(tmp_path):
    storage, _ = make_storage(tmp_path)
    recording_id = uuid4()
    storage.store_recording_chunk(recording_id, 1, uuid4(), b"B")
    storage.store_recording_chunk(recording_id, 0, uuid4(), b"A")
    recording = SimpleNamespace(id=recording_id, storage_key="camera.webm")

    assert storage.recording_storage_bytes([recording]) == 2
    assert storage.assemble_recording_chunks(recording_id, "camera.webm") == 2
    assert storage.recording_exists("camera.webm")
    assert storage.recording_size("camera.webm") == 2
    assert storage.recording_storage_bytes([recording]) == 2

    storage.cleanup_recording_chunks(recording_id)
    assert storage.recording_chunk_bytes(recording_id) == 0
    assert storage.recording_size("camera.webm") == 2


def test_s3_playback_and_image_delivery_use_short_lived_signed_redirects():
    storage, _ = make_storage()
    storage.save_image("question.png", b"image")

    image_response = storage.image_response("question.png")
    assert isinstance(image_response, RedirectResponse)
    assert image_response.status_code == 307
    assert "ttl=300" in image_response.headers["location"]

    storage.client.put_object(
        Bucket=storage.bucket,
        Key="recordings/camera.webm",
        Body=b"video",
    )
    recording_response = storage.recording_response("camera.webm")
    assert isinstance(recording_response, RedirectResponse)
    assert recording_response.status_code == 307
    assert "ttl=3600" in recording_response.headers["location"]


def test_s3_delete_removes_final_recording_and_all_chunks(tmp_path):
    storage, client = make_storage(tmp_path)
    recording_id = uuid4()
    storage.store_recording_chunk(recording_id, 0, uuid4(), b"chunk")
    storage.assemble_recording_chunks(recording_id, "camera.webm")
    recording = SimpleNamespace(id=recording_id, storage_key="camera.webm")

    assert storage.delete_recording_artifacts(recording) == 3
    assert not storage.recording_exists("camera.webm")
    assert storage.recording_chunk_bytes(recording_id) == 0
    assert not any(key.startswith("recordings/.recording-chunks/") for key in client.objects)




def test_s3_retention_deletes_all_versions_of_a_recording_object():
    storage, client = make_storage()
    recording_id = uuid4()
    client.put_object(
        Bucket=storage.bucket,
        Key="recordings/camera.webm",
        Body=b"current",
    )

    def list_versions(Bucket, Prefix, KeyMarker=None, VersionIdMarker=None):
        return {
            "Versions": [
                {"Key": "recordings/camera.webm", "VersionId": "v1"},
                {"Key": "recordings/camera.webm", "VersionId": "v2"},
            ],
            "DeleteMarkers": [
                {"Key": "recordings/camera.webm", "VersionId": "delete-marker"},
            ],
            "IsTruncated": False,
        }

    client.list_object_versions = list_versions
    # Simulate a current delete marker: HEAD is 404 while older versions remain.
    client.head_object = lambda **kwargs: (_ for _ in ()).throw(client._not_found("HeadObject"))
    recording = SimpleNamespace(id=recording_id, storage_key="camera.webm")

    assert storage.delete_recording_artifacts(recording) == 1
    assert {item["VersionId"] for item in client.delete_calls} == {
        "v1", "v2", "delete-marker"
    }

def test_s3_audit_reports_missing_orphan_and_valid_exam_assets():
    storage, client = make_storage()
    client.put_object(Bucket=storage.bucket, Key="recordings/orphan.webm", Body=b"orphan")
    storage.save_image("used.png", b"used")
    storage.save_image("orphan.png", b"orphan")
    recording = SimpleNamespace(
        id=uuid4(),
        storage_key="missing.webm",
        status=SimpleNamespace(value="COMPLETE"),
        is_complete=True,
    )

    report = storage.audit_storage(
        [recording],
        [
            ("question", "q1", "/uploads/used.png"),
            ("option", "o1", "/uploads/missing.png"),
            ("question", "q2", "https://cdn.example.test/image.png"),
        ],
    )

    assert report["recordings"]["referenced_files_missing"][0]["recording_id"] == str(recording.id)
    assert report["recordings"]["orphan_final_files"] == [{"file": "orphan.webm", "bytes": 6}]
    assert report["images"]["referenced_images_missing"][0]["entity_id"] == "o1"
    assert report["images"]["orphan_image_files"] == [{"file": "orphan.png", "bytes": 6}]
    assert report["has_issues"] is True




def test_s3_local_import_is_dry_run_first_checksum_verified_and_idempotent(tmp_path):
    storage, client = make_storage()
    source = tmp_path / "source.webm"
    source.write_bytes(b"source-video")

    preview = storage.import_local_file(source, "recordings/source.webm", dry_run=True)
    assert preview["status"] == "would_copy"
    assert "recordings/source.webm" not in client.objects

    applied = storage.import_local_file(source, "recordings/source.webm", dry_run=False)
    assert applied["status"] == "copied"
    assert client.objects["recordings/source.webm"]["Body"] == b"source-video"
    assert client.objects["recordings/source.webm"]["Metadata"]["sha256"] == applied["sha256"]

    retry = storage.import_local_file(source, "recordings/source.webm", dry_run=False)
    assert retry["status"] == "already_present"


def test_s3_local_import_refuses_to_overwrite_a_different_destination(tmp_path):
    storage, client = make_storage()
    source = tmp_path / "source.webp"
    source.write_bytes(b"local-image")
    client.put_object(
        Bucket=storage.bucket,
        Key="images/source.webp",
        Body=b"different-image",
    )

    with pytest.raises(RuntimeError, match="Destination conflict"):
        storage.import_local_file(source, "images/source.webp", dry_run=False)


@pytest.mark.parametrize(
    "object_key",
    [
        "../outside.webm",
        "recordings/../outside.webm",
        "recordings\\\\outside.webm",
        "/recordings/absolute.webm",
        "other/file.bin",
    ],
)
def test_s3_local_import_rejects_unsafe_destination_keys(tmp_path, object_key):
    storage, _ = make_storage()
    source = tmp_path / "source.webm"
    source.write_bytes(b"video")

    with pytest.raises(ValueError, match="Unsafe migration object key"):
        storage.import_local_file(source, object_key, dry_run=True)

def test_s3_audit_detects_orphaned_noncurrent_recording_versions():
    storage, client = make_storage()

    def versions(Bucket, Prefix, KeyMarker=None, VersionIdMarker=None):
        if Prefix == "recordings/":
            return {
                "Versions": [
                    {"Key": "recordings/ghost.webm", "VersionId": "old-v1", "IsLatest": False, "Size": 5}
                ],
                "DeleteMarkers": [
                    {"Key": "recordings/ghost.webm", "VersionId": "delete-marker", "IsLatest": True}
                ],
                "IsTruncated": False,
            }
        return {"Versions": [], "DeleteMarkers": [], "IsTruncated": False}

    client.list_object_versions = versions
    report = storage.audit_storage([], [])

    assert report["recordings"]["orphan_noncurrent_recording_versions"] == [
        {"file": "ghost.webm", "version_count": 2}
    ]
    assert report["has_issues"] is True


def test_s3_stale_temp_cleanup_aborts_old_local_assembly_files_and_multipart_uploads(tmp_path):
    storage, client = make_storage(tmp_path)
    now = datetime.now(timezone.utc)
    old_temp = tmp_path / "okala-recording-old.webm"
    fresh_temp = tmp_path / "okala-recording-fresh.webm"
    old_temp.write_bytes(b"stale-temp")
    fresh_temp.write_bytes(b"fresh-temp")
    os.utime(old_temp, (now.timestamp() - 2 * 86400, now.timestamp() - 2 * 86400))
    os.utime(fresh_temp, (now.timestamp() - 5 * 60, now.timestamp() - 5 * 60))
    client.multipart_uploads = [
        {"Key": "recordings/old.webm", "UploadId": "old", "Initiated": now - timedelta(days=2)},
        {"Key": "recordings/fresh.webm", "UploadId": "fresh", "Initiated": now - timedelta(minutes=5)},
        {"Key": "other/old.webm", "UploadId": "other", "Initiated": now - timedelta(days=2)},
    ]

    preview = storage.stale_temp_report(24 * 60 * 60)
    assert preview["files_would_be_removed"] == 2
    assert any(item["kind"] == "incomplete_multipart_upload" and item["upload_id"] == "old" for item in preview["files"])
    assert any(item["kind"] == "local_assembly_temp_file" and item["path"] == str(old_temp) for item in preview["files"])
    assert preview["bytes_would_be_removed"] == len(b"stale-temp")
    assert len(client.multipart_uploads) == 3

    result = storage.cleanup_stale_temp_files(24 * 60 * 60)
    assert result == {
        "files_removed": 2,
        "bytes_removed": len(b"stale-temp"),
        "files_retained": 2,
    }
    assert client.aborted == [("recordings/old.webm", "old")]
    assert not old_temp.exists()
    assert fresh_temp.exists()
