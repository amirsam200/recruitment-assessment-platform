from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.api.routes.candidate import recording_storage_bytes


client = TestClient(app)


def test_state_changing_request_rejects_missing_origin():
    response = client.post("/__csrf_test__")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_ORIGIN_REJECTED"


def test_state_changing_request_rejects_untrusted_origin():
    response = client.post("/__csrf_test__", headers={"Origin": "https://attacker.example"})
    assert response.status_code == 403


def test_state_changing_request_accepts_allowlisted_origin():
    response = client.post("/__csrf_test__", headers={"Origin": "http://localhost:3000"})
    assert response.status_code != 403


def test_state_changing_request_accepts_allowlisted_referer_fallback():
    response = client.post(
        "/__csrf_test__",
        headers={"Referer": "http://localhost:3000/hr/exams"},
    )
    assert response.status_code != 403


def test_safe_get_does_not_require_origin():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_attempt_recording_quota_counts_all_segments(tmp_path):
    (tmp_path / "camera.webm").write_bytes(b"a" * 100)
    (tmp_path / "screen.webm").write_bytes(b"b" * 250)
    recordings = [
        SimpleNamespace(storage_key="camera.webm"),
        SimpleNamespace(storage_key="screen.webm"),
        SimpleNamespace(storage_key=None),
    ]
    assert recording_storage_bytes(tmp_path, recordings) == 350


def test_attempt_recording_quota_rejects_path_traversal(tmp_path):
    recordings = [SimpleNamespace(storage_key="../outside.webm")]
    with pytest.raises(Exception, match="Invalid recording storage reference"):
        recording_storage_bytes(tmp_path, recordings)
