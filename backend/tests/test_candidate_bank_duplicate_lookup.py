import asyncio
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy.dialects import postgresql

from app.api.routes.candidate_bank import find_possible_duplicate_profiles


class FakeScalarsResult:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeDatabase:
    def __init__(self, rows=None):
        self.rows = rows or []
        self.statement = None
        self.calls = 0

    async def scalars(self, statement):
        self.statement = statement
        self.calls += 1
        return FakeScalarsResult(self.rows)


def test_duplicate_lookup_is_scoped_to_organization_and_exact_contact_values():
    organization_id = uuid4()
    profile = SimpleNamespace(id=uuid4())
    db = FakeDatabase([profile])
    user = SimpleNamespace(organization_id=organization_id)

    result = asyncio.run(
        find_possible_duplicate_profiles(
            email="  Person@Example.com ",
            phone=" 09123456789 ",
            exclude_profile_id=None,
            user=user,
            db=db,
        )
    )

    assert result == [profile]
    assert db.calls == 1
    compiled = db.statement.compile(dialect=postgresql.dialect())
    assert "candidate_profiles.organization_id" in str(compiled)
    assert "candidate_profiles.anonymized_at IS NULL" in str(compiled)
    assert organization_id in compiled.params.values()
    assert "person@example.com" in compiled.params.values()
    assert "09123456789" in compiled.params.values()


def test_duplicate_lookup_excludes_profile_being_edited():
    organization_id = uuid4()
    excluded_id = uuid4()
    db = FakeDatabase()
    user = SimpleNamespace(organization_id=organization_id)

    asyncio.run(
        find_possible_duplicate_profiles(
            email="person@example.com",
            phone=None,
            exclude_profile_id=excluded_id,
            user=user,
            db=db,
        )
    )

    compiled = db.statement.compile(dialect=postgresql.dialect())
    assert excluded_id in compiled.params.values()
    assert organization_id in compiled.params.values()


def test_duplicate_lookup_returns_empty_without_contact_values():
    db = FakeDatabase()
    user = SimpleNamespace(organization_id=uuid4())

    result = asyncio.run(
        find_possible_duplicate_profiles(
            email=None,
            phone=None,
            exclude_profile_id=None,
            user=user,
            db=db,
        )
    )

    assert result == []
    assert db.calls == 0
