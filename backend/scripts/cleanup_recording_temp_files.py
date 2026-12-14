from __future__ import annotations

import argparse
import json

from app.config import get_settings
from app.services.recording_chunks import (
    TEMP_FILE_MAX_AGE_SECONDS,
    cleanup_stale_recording_temp_files,
)
from app.services.storage_audit import audit_recording_storage


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Dry-run-first cleanup of abandoned local recording temporary files."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Delete only known temporary files older than the 24-hour safety window.",
    )
    parser.add_argument("--json", action="store_true", help="Print the report as JSON.")
    args = parser.parse_args()

    root = get_settings().RECORDINGS_DIR
    if args.apply:
        result = cleanup_stale_recording_temp_files(
            root, older_than_seconds=TEMP_FILE_MAX_AGE_SECONDS
        )
        report = {"dry_run": False, "root": root, **result}
    else:
        audit = audit_recording_storage(root, [])
        stale = audit["stale_temporary_files"]
        report = {
            "dry_run": True,
            "root": root,
            "age_threshold_seconds": TEMP_FILE_MAX_AGE_SECONDS,
            "files_would_be_removed": len(stale),
            "bytes_would_be_removed": sum(item["bytes"] for item in stale),
            "files": stale,
        }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Recording root: {root}")
        print(f"Mode: {'APPLY' if args.apply else 'DRY RUN'}")
        if args.apply:
            print(f"Temporary files removed: {report['files_removed']}")
            print(f"Bytes removed: {report['bytes_removed']}")
            print(f"Fresh temporary files retained: {report['files_retained']}")
        else:
            print(f"Stale temporary files eligible for cleanup: {report['files_would_be_removed']}")
            print(f"Bytes eligible for cleanup: {report['bytes_would_be_removed']}")
            for item in report["files"]:
                print(f"  - {item}")
            print("No files were changed or deleted. Re-run with --apply to delete eligible files.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
