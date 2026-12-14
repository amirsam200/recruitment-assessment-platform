from __future__ import annotations

import argparse
import asyncio
import json

from app.db import get_sessionmaker
from app.services.attempt_expiry import expire_due_attempts


async def run(apply: bool) -> dict:
    async with get_sessionmaker()() as db:
        return await expire_due_attempts(db, apply=apply)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Preview or finalize attempts whose server deadline or recording-recovery window has elapsed."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Finalize due attempts. Without this flag the command is read-only.",
    )
    args = parser.parse_args()
    report = asyncio.run(run(args.apply))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
