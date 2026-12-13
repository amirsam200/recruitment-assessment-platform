from __future__ import annotations

import argparse
import asyncio

from app.db import get_engine, get_sessionmaker
from app.services.retention import cleanup_expired_data


async def run(apply: bool) -> dict[str, int | bool | list[str]]:
    async with get_sessionmaker()() as db:
        return await cleanup_expired_data(db, apply=apply)


async def run_and_dispose(apply: bool) -> dict[str, int | bool | list[str]]:
    try:
        return await run(apply)
    finally:
        # Dispose the async engine on the same event loop that used its connections.
        await get_engine().dispose()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="DD-14 retention cleanup: remove candidate recordings, answers, events and contact fields 90 days after exam link end."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Perform deletion. Without this flag the command only reports eligible records.",
    )
    args = parser.parse_args()
    result = asyncio.run(run_and_dispose(args.apply))
    mode = "APPLIED" if args.apply else "DRY RUN"
    print(f"Retention cleanup ({mode})")
    for key, value in result.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
