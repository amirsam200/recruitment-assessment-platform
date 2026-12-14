from __future__ import annotations

import argparse
import asyncio
import json

from app.db import get_sessionmaker
from app.services.completed_recording_chunk_cleanup import (
    cleanup_completed_recording_chunks,
)


async def run(apply: bool, batch_size: int) -> dict:
    async with get_sessionmaker()() as db:
        return await cleanup_completed_recording_chunks(
            db, apply=apply, batch_size=batch_size
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Preview or remove leftover chunks for COMPLETE recordings "
            "whose final storage object exists."
        )
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Delete eligible chunks. Without this flag the command is read-only.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=200,
        help="Number of completed recording rows to inspect per database page (default: 200).",
    )
    args = parser.parse_args()
    if args.batch_size < 1 or args.batch_size > 2000:
        parser.error("--batch-size must be between 1 and 2000")

    report = asyncio.run(run(args.apply, args.batch_size))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
