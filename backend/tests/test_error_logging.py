import logging
import re

from app.db import get_db
from app.errors import api_error
from app.logging_setup import ERROR_LOGGER_NAME, CandidateTokenFilter
from app.main import app

TOKEN = "SECRET-TOKEN-XYZ"
LINK_URL = f"/api/v1/candidate-links/{TOKEN}"
ALLOWED_ORIGIN = "http://localhost:3000"


async def _failing_db():
    raise RuntimeError("database exploded")


async def _not_found_db():
    raise api_error("LINK_NOT_FOUND", "Link not found.", 404)


def _error_records(caplog):
    return [r for r in caplog.records if r.name == ERROR_LOGGER_NAME and r.levelno == logging.ERROR]


def _access_record(path: str) -> logging.LogRecord:
    return logging.LogRecord(
        "uvicorn.access", logging.INFO, __file__, 0,
        '%s - "%s %s HTTP/%s" %d', ("127.0.0.1:50000", "GET", path, "1.1", 200), None,
    )


def test_unhandled_error_returns_generic_500_with_error_id(client):
    app.dependency_overrides[get_db] = _failing_db
    response = client.get(LINK_URL)
    assert response.status_code == 500
    error = response.json()["error"]
    assert error["code"] == "INTERNAL_ERROR"
    assert error["message"] == "Internal server error."
    assert re.fullmatch(r"[0-9a-f]{8}", error["error_id"])
    assert "database exploded" not in response.text


def test_unhandled_error_is_logged_with_route_template_not_token(client, caplog):
    app.dependency_overrides[get_db] = _failing_db
    caplog.set_level(logging.ERROR, logger=ERROR_LOGGER_NAME)
    response = client.get(LINK_URL)
    error_id = response.json()["error"]["error_id"]
    records = _error_records(caplog)
    assert len(records) == 1
    message = records[0].getMessage()
    assert f"error_id={error_id}" in message
    assert "method=GET" in message
    assert "route=/api/v1/candidate-links/{token}" in message
    assert "type=RuntimeError" in message
    assert records[0].exc_info is not None
    assert TOKEN not in caplog.text


def test_500_has_cors_header_for_allowed_origin(client):
    app.dependency_overrides[get_db] = _failing_db
    response = client.get(LINK_URL, headers={"Origin": ALLOWED_ORIGIN})
    assert response.status_code == 500
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN


def test_cors_exposes_content_disposition_for_downloads(client):
    app.dependency_overrides[get_db] = _not_found_db
    response = client.get(LINK_URL, headers={"Origin": ALLOWED_ORIGIN})
    exposed = response.headers.get("access-control-expose-headers", "")
    assert "content-disposition" in exposed.lower()


def test_access_log_masks_candidate_token():
    record = _access_record("/api/v1/candidate-links/SECRET123/start")
    assert CandidateTokenFilter().filter(record) is True
    message = record.getMessage()
    assert "/api/v1/candidate-links/***/start" in message
    assert "SECRET123" not in message


def test_access_log_leaves_other_paths_untouched():
    path = "/api/v1/hr/reports/excel?exam_id=7"
    record = _access_record(path)
    CandidateTokenFilter().filter(record)
    assert path in record.getMessage()


def test_access_filter_is_installed_on_uvicorn_access_logger():
    access_filters = logging.getLogger("uvicorn.access").filters
    assert sum(isinstance(f, CandidateTokenFilter) for f in access_filters) == 1


def test_http_exception_is_unchanged_and_not_logged(client, caplog):
    app.dependency_overrides[get_db] = _not_found_db
    caplog.set_level(logging.ERROR, logger=ERROR_LOGGER_NAME)
    response = client.get(LINK_URL)
    assert response.status_code == 404
    assert response.json() == {"error": {"code": "LINK_NOT_FOUND", "message": "Link not found."}}
    assert _error_records(caplog) == []
