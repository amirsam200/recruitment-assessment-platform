from __future__ import annotations

import asyncio
import hashlib
import re
from pathlib import Path

import asyncpg

from . import models  # noqa: F401 - register all ORM metadata before create_all
from .config import get_settings
from .db import Base, get_engine


MIGRATION_LOCK_ID = 7_214_095_311
MIGRATION_FILENAME = re.compile(r"^(\d+)_([a-z0-9_]+)\.sql$")


class MigrationError(RuntimeError):
    """Raised when the migration history is inconsistent or unsafe."""


def discover_migrations(directory: Path) -> list[tuple[str, str, Path]]:
    migrations: list[tuple[str, str, Path]] = []
    seen_versions: set[str] = set()

    for path in sorted(directory.glob("*.sql")):
        match = MIGRATION_FILENAME.fullmatch(path.name)
        if not match:
            raise MigrationError(
                f"Invalid migration filename {path.name!r}; expected NNN_description.sql"
            )
        version = str(int(match.group(1)))
        if version in seen_versions:
            raise MigrationError(f"Duplicate migration version {version}")
        seen_versions.add(version)
        migrations.append((version, path.name, path))

    if not migrations:
        raise MigrationError(f"No SQL migrations found in {directory}")
    return sorted(migrations, key=lambda item: (int(item[0]), item[1]))


async def apply_migrations(
    connection: asyncpg.Connection, directory: Path
) -> list[str]:
    """Apply ordered SQL migrations and persist immutable checksums.

    The caller must hold MIGRATION_LOCK_ID for the lifetime of this operation.
    """
    await connection.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version VARCHAR(32) PRIMARY KEY,
            filename VARCHAR(255) NOT NULL UNIQUE,
            checksum_sha256 CHAR(64) NOT NULL,
            applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )

    migrations = discover_migrations(directory)
    known_versions = {version for version, _, _ in migrations}
    recorded_rows = await connection.fetch(
        "SELECT version, filename, checksum_sha256 FROM schema_migrations"
    )
    recorded_versions = {row["version"] for row in recorded_rows}
    unknown_versions = recorded_versions - known_versions
    if unknown_versions:
        raise MigrationError(
            "Database contains migration versions absent from this release: "
            + ", ".join(sorted(unknown_versions, key=int))
        )

    highest_recorded = max((int(version) for version in recorded_versions), default=0)
    applied: list[str] = []
    for version, filename, path in migrations:
        sql = path.read_text(encoding="utf-8")
        checksum = hashlib.sha256(sql.encode("utf-8")).hexdigest()
        existing = await connection.fetchrow(
            """
            SELECT filename, checksum_sha256
            FROM schema_migrations
            WHERE version = $1
            """,
            version,
        )
        if not existing and int(version) <= highest_recorded:
            raise MigrationError(
                f"Migration {filename} is missing from history but a later version "
                "has already been applied"
            )
        if existing:
            if existing["filename"] != filename:
                raise MigrationError(
                    f"Migration version {version} was recorded as "
                    f"{existing['filename']!r}, not {filename!r}"
                )
            if existing["checksum_sha256"].strip() != checksum:
                raise MigrationError(
                    f"Applied migration {filename} has changed; "
                    "create a new migration instead of editing history"
                )
            continue

        async with connection.transaction():
            await connection.execute(sql)
            await connection.execute(
                """
                INSERT INTO schema_migrations (version, filename, checksum_sha256)
                VALUES ($1, $2, $3)
                """,
                version,
                filename,
                checksum,
            )
        applied.append(filename)

    return applied


async def run() -> None:
    settings = get_settings()
    migration_dir = Path(__file__).resolve().parents[1] / "migrations"
    dsn = settings.DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://", 1)

    connection = await asyncpg.connect(dsn)
    lock_acquired = False
    try:
        await connection.execute("SELECT pg_advisory_lock($1)", MIGRATION_LOCK_ID)
        lock_acquired = True

        # create_all only creates missing baseline tables/types. It does not
        # alter existing tables; numbered SQL files remain responsible for upgrades.
        engine = get_engine()
        try:
            async with engine.begin() as sqlalchemy_connection:
                await sqlalchemy_connection.run_sync(Base.metadata.create_all)
        finally:
            await engine.dispose()

        applied = await apply_migrations(connection, migration_dir)
        if applied:
            for filename in applied:
                print(f"Applied migration: {filename}")
        else:
            print("Database schema is up to date.")
    finally:
        if lock_acquired:
            await connection.execute("SELECT pg_advisory_unlock($1)", MIGRATION_LOCK_ID)
        await connection.close()


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
