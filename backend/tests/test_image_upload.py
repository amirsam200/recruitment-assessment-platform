from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.api.routes import images as images_route
from app.api.routes import uploads as uploads_route
from app.dependencies import get_current_hr
from app.main import app
from app.services.storage import LocalFilesystemStorage


def make_image(format_name: str) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (2, 2), color="white").save(buffer, format=format_name)
    return buffer.getvalue()


@pytest.fixture
def image_client(tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads"
    storage = LocalFilesystemStorage(tmp_path / "recordings", upload_dir)
    monkeypatch.setattr(images_route, "get_storage", lambda: storage)
    monkeypatch.setattr(uploads_route, "get_storage", lambda: storage)
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_current_hr] = lambda: SimpleNamespace(id="hr-test")
    # Do not use TestClient as a context manager: that starts the application
    # lifespan and attempts to connect to the real database.
    test_client = TestClient(
        app,
        raise_server_exceptions=False,
        headers={"origin": "http://localhost:3000"},
    )
    try:
        yield test_client
    finally:
        test_client.close()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


@pytest.mark.parametrize(
    ("format_name", "extension", "content_type"),
    [
        ("JPEG", ".jpg", "image/jpeg"),
        ("PNG", ".png", "image/png"),
        ("WEBP", ".webp", "image/webp"),
    ],
)
def test_upload_accepts_valid_supported_images(
    image_client, tmp_path, format_name, extension, content_type
):
    content = make_image(format_name)
    response = image_client.post(
        "/api/v1/hr/images",
        files={"file": (f"valid{extension}", content, content_type)},
    )

    assert response.status_code == 201
    data = response.json()
    assert data["filename"].endswith(extension)
    assert data["image_url"] == f"/uploads/{data['filename']}"
    assert (tmp_path / "uploads" / data["filename"]).read_bytes() == content
    image_response = image_client.get(data["image_url"])
    assert image_response.status_code == 200
    assert image_response.content == content


@pytest.mark.parametrize(
    ("content", "expected_status", "expected_code"),
    [
        (b"", 400, "EMPTY_IMAGE"),
        (b"not-an-image", 400, "INVALID_IMAGE_FORMAT"),
        (b"\\xff\\xd8\\xff" + b"x" * (5 * 1024 * 1024), 413, "IMAGE_TOO_LARGE"),
        (
            b"\\x89PNG\\r\\n\\x1a\\nthis-is-not-a-valid-png",
            400,
            "INVALID_IMAGE_FORMAT",
        ),
        (
            b"RIFF0000WEBPbut-not-a-valid-webp",
            400,
            "INVALID_IMAGE_FORMAT",
        ),
    ],
    ids=["empty", "unknown-format", "oversized", "forged-png", "forged-webp"],
)
def test_upload_rejects_empty_oversized_and_forged_images(
    image_client, tmp_path, content, expected_status, expected_code
):
    response = image_client.post(
        "/api/v1/hr/images",
        files={"file": ("upload.bin", content, "image/jpeg")},
    )

    assert response.status_code == expected_status
    assert response.json()["error"]["code"] == expected_code
    upload_dir = tmp_path / "uploads"
    assert not upload_dir.exists() or not list(upload_dir.iterdir())


def test_upload_requires_hr_session(tmp_path, monkeypatch):
    storage = LocalFilesystemStorage(tmp_path / "recordings", tmp_path / "uploads")
    monkeypatch.setattr(images_route, "get_storage", lambda: storage)
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides.pop(get_current_hr, None)
    unauthenticated_client = TestClient(
        app,
        raise_server_exceptions=False,
        headers={"origin": "http://localhost:3000"},
    )

    try:
        response = unauthenticated_client.post(
            "/api/v1/hr/images",
            files={"file": ("valid.png", make_image("PNG"), "image/png")},
        )
    finally:
        unauthenticated_client.close()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"
    assert not (tmp_path / "uploads").exists()
