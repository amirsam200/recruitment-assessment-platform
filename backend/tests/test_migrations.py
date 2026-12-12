import asyncio
import os
import shutil
from pathlib import Path

import asyncpg
import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from app import models  # noqa: F401
from app.db import Base
from app.migrate import (
    MIGRATION_LOCK_ID,
    MigrationError,
    apply_migrations,
    discover_migrations,
)


DATABASE_URL = os.getenv("TEST_POSTGRES_URL")
@pytest.mark.skipif(
    not DATABASE_URL,
    reason="Set TEST_POSTGRES_URL to run PostgreSQL migration integration tests.",
)
def test_sql_migrations_are_tracked_idempotently_and_checksum_protected(tmp_path):
    async def scenario():
        engine = create_async_engine(DATABASE_URL)
        connection = await asyncpg.connect(
            DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://", 1)
        )
        locked = False
        try:
            await connection.execute("SELECT pg_advisory_lock($1)", MIGRATION_LOCK_ID)
            locked = True
            async with engine.begin() as db:
                await db.run_sync(Base.metadata.create_all)

            migration_dir = Path(__file__).resolve().parents[1] / "migrations"
            applied = await apply_migrations(connection, migration_dir)
            assert all(name.endswith(".sql") for name in applied)

            # A second execution is a no-op, not a second application.
            assert await apply_migrations(connection, migration_dir) == []

            rows = await connection.fetch(
                "SELECT version, filename, checksum_sha256 FROM schema_migrations ORDER BY version"
            )
            assert len(rows) == len(list(migration_dir.glob("*.sql")))
            assert all(len(row["checksum_sha256"].strip()) == 64 for row in rows)

            changed_dir = tmp_path / "changed"
            changed_dir.mkdir()
            for source in migration_dir.glob("*.sql"):
                shutil.copyfile(source, changed_dir / source.name)
            first = sorted(changed_dir.glob("*.sql"))[0]
            first.write_text(first.read_text(encoding="utf-8") + "\n-- altered after apply\n", encoding="utf-8")

            with pytest.raises(MigrationError, match="has changed"):
                await apply_migrations(connection, changed_dir)
        finally:
            if locked:
                await connection.execute("SELECT pg_advisory_unlock($1)", MIGRATION_LOCK_ID)
            await connection.close()
            await engine.dispose()

    asyncio.run(scenario())



def test_migration_discovery_sorts_by_numeric_version(tmp_path):
    (tmp_path / "010_tenth.sql").write_text("SELECT 10;", encoding="utf-8")
    (tmp_path / "002_second.sql").write_text("SELECT 2;", encoding="utf-8")
    (tmp_path / "001_first.sql").write_text("SELECT 1;", encoding="utf-8")

    migrations = discover_migrations(tmp_path)
    assert [item[0] for item in migrations] == ["1", "2", "10"]


def test_migration_discovery_rejects_duplicate_numeric_versions(tmp_path):
    (tmp_path / "001_first.sql").write_text("SELECT 1;", encoding="utf-8")
    (tmp_path / "1_duplicate.sql").write_text("SELECT 1;", encoding="utf-8")

    with pytest.raises(MigrationError, match="Duplicate migration version"):
        discover_migrations(tmp_path)


def test_migration_discovery_rejects_unversioned_sql_files(tmp_path):
    (tmp_path / "manual_change.sql").write_text("SELECT 1;", encoding="utf-8")

    with pytest.raises(MigrationError, match="Invalid migration filename"):
        discover_migrations(tmp_path)
