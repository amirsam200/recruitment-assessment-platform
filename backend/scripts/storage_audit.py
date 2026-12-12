from __future__ import annotations

import argparse
import asyncio
import json

from sqlalchemy import select

from app.config import get_settings
from app.db import get_sessionmaker
from app.models import Recording
from app.services.storage_audit import audit_recording_storage


async def run_audit() -> dict:
    settings = get_settings()
    async with get_sessionmaker()() as db:
        recordings = list((await db.scalars(select(Recording))).all())
    return audit_recording_storage(settings.RECORDINGS_DIR, recordings)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Read-only audit of recording database references and local files."
    )
    parser.add_argument("--json", action="store_true", help="Print the full report as JSON.")
    args = parser.parse_args()
    report = asyncio.run(run_audit())

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Recording root: {report['root']}")
        print(f"Database recording rows: {report['recording_rows']}")
        print(f"Final files: {report['final_file_count']} ({report['final_file_bytes']} bytes)")
        print(f"Pending chunk bytes: {report['pending_chunk_bytes']}")
        for key, label in (
            ("referenced_files_missing", "Missing referenced files"),
            ("recordings_missing_storage_keys", "Complete recordings without storage keys"),
            ("invalid_storage_keys", "Invalid storage keys"),
            ("orphan_final_files", "Unreferenced final files"),
            ("orphan_chunk_directories", "Orphan chunk directories"),
            ("stale_chunk_directories", "Chunks belonging to non-recording rows"),
        ):
            entries = report[key]
            print(f"{label}: {len(entries)}")
            for entry in entries:
                print(f"  - {entry}")
        active_chunk_dirs = (
            len(report["pending_chunk_directories"])
            - len(report["orphan_chunk_directories"])
            - len(report["stale_chunk_directories"])
        )
        print(f"Active/in-progress chunk directories: {active_chunk_dirs}")
        print("No files were changed or deleted.")

    return 1 if report["has_issues"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
