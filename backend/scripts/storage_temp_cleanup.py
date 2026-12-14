from __future__ import annotations

import argparse
import asyncio
import json

from app.services.storage import get_storage, run_storage


async def run_cleanup(older_than_seconds: int, apply: bool) -> dict:
    storage = get_storage()
    preview = await run_storage(storage.stale_temp_report, older_than_seconds)
    result = None
    if apply:
        result = await run_storage(storage.cleanup_stale_temp_files, older_than_seconds)
    return {
        "mode": "APPLIED" if apply else "DRY RUN",
        "age_threshold_seconds": older_than_seconds,
        "preview": preview,
        "result": result,
        "changed": bool(apply and result and result.get("files_removed", 0)),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inspect and optionally remove stale recording assembly/upload temporary files."
    )
    parser.add_argument(
        "--older-than-hours",
        type=int,
        default=24,
        help="Only consider temporary files and multipart uploads older than this many hours (default: 24).",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Perform cleanup. Without this flag the command is read-only.",
    )
    args = parser.parse_args()
    if args.older_than_hours < 1:
        parser.error("--older-than-hours must be at least 1.")

    report = asyncio.run(run_cleanup(args.older_than_hours * 60 * 60, args.apply))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
