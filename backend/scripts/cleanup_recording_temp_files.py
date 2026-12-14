from __future__ import annotations

import argparse
import asyncio
import json

from app.services.recording_chunks import TEMP_FILE_MAX_AGE_SECONDS
from app.services.storage import get_storage, run_storage


async def run_cleanup(apply: bool) -> dict:
    storage = get_storage()
    location = (
        str(storage.recordings_root)
        if hasattr(storage, "recordings_root")
        else f"s3://{storage.bucket}/recordings"
    )
    if apply:
        result = await run_storage(
            storage.cleanup_stale_temp_files,
            TEMP_FILE_MAX_AGE_SECONDS,
        )
        return {"dry_run": False, "location": location, **result}

    report = await run_storage(
        storage.stale_temp_report,
        TEMP_FILE_MAX_AGE_SECONDS,
    )
    return {"dry_run": True, "location": location, **report}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Dry-run-first cleanup of abandoned recording temporary files or incomplete S3 multipart uploads."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Delete stale local temp files or abort stale S3 multipart uploads.",
    )
    parser.add_argument("--json", action="store_true", help="Print the report as JSON.")
    args = parser.parse_args()
    report = asyncio.run(run_cleanup(args.apply))

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Storage location: {report['location']}")
        print(f"Mode: {'APPLY' if args.apply else 'DRY RUN'}")
        if args.apply:
            print(f"Stale items removed/aborted: {report['files_removed']}")
            print(f"Bytes removed: {report['bytes_removed']}")
            print(f"Fresh items retained: {report['files_retained']}")
        else:
            print(f"Stale items eligible for cleanup: {report['files_would_be_removed']}")
            print(f"Bytes eligible for cleanup: {report['bytes_would_be_removed']}")
            for item in report["files"]:
                print(f"  - {item}")
            print("No files or multipart uploads were changed. Re-run with --apply to clean eligible items.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
