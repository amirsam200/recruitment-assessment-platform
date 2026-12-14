from __future__ import annotations

import json
import sys

import pytest

from scripts import storage_temp_cleanup


class FakeStorage:
    def __init__(self):
        self.cleanup_calls = []

    def stale_temp_report(self, older_than_seconds):
        return {
            "files": [{"path": "/tmp/stale.part", "bytes": 12}],
            "files_would_be_removed": 1,
            "bytes_would_be_removed": 12,
            "files_retained": 0,
            "age_threshold_seconds": older_than_seconds,
        }

    def cleanup_stale_temp_files(self, older_than_seconds):
        self.cleanup_calls.append(older_than_seconds)
        return {"files_removed": 1, "bytes_removed": 12, "files_retained": 0}


def test_storage_temp_cleanup_cli_is_read_only_by_default(monkeypatch, capsys):
    storage = FakeStorage()
    monkeypatch.setattr(storage_temp_cleanup, "get_storage", lambda: storage)
    monkeypatch.setattr(sys, "argv", ["storage_temp_cleanup"])

    assert storage_temp_cleanup.main() == 0

    report = json.loads(capsys.readouterr().out)
    assert report["mode"] == "DRY RUN"
    assert report["age_threshold_seconds"] == 24 * 60 * 60
    assert report["preview"]["files_would_be_removed"] == 1
    assert report["result"] is None
    assert storage.cleanup_calls == []


def test_storage_temp_cleanup_cli_applies_only_with_explicit_flag(monkeypatch, capsys):
    storage = FakeStorage()
    monkeypatch.setattr(storage_temp_cleanup, "get_storage", lambda: storage)
    monkeypatch.setattr(
        sys,
        "argv",
        ["storage_temp_cleanup", "--older-than-hours", "48", "--apply"],
    )

    assert storage_temp_cleanup.main() == 0

    report = json.loads(capsys.readouterr().out)
    assert report["mode"] == "APPLIED"
    assert report["age_threshold_seconds"] == 48 * 60 * 60
    assert report["result"]["files_removed"] == 1
    assert report["changed"] is True
    assert storage.cleanup_calls == [48 * 60 * 60]


def test_storage_temp_cleanup_cli_rejects_nonpositive_age(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["storage_temp_cleanup", "--older-than-hours", "0"])

    with pytest.raises(SystemExit) as exc:
        storage_temp_cleanup.main()

    assert exc.value.code == 2
