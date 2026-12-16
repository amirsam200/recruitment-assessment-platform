"""FR-11: five identity failures lock the link for 15 minutes; an expired lock starts a fresh count."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.api.routes.candidate import register_identity_failure

T0 = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)


def new_link(failed=0, locked_until=None):
    return SimpleNamespace(failed_attempts=failed, locked_until=locked_until)


def test_fifth_failure_locks_for_fifteen_minutes():
    link = new_link()
    for _ in range(4):
        register_identity_failure(link, T0)
    assert link.failed_attempts == 4 and link.locked_until is None
    register_identity_failure(link, T0)
    assert link.failed_attempts == 5
    assert link.locked_until == T0 + timedelta(minutes=15)


def test_failure_after_lock_expiry_resets_the_count_first():
    link = new_link(failed=5, locked_until=T0)
    register_identity_failure(link, T0 + timedelta(seconds=1))
    assert link.failed_attempts == 1
    assert link.locked_until is None


def test_four_more_failures_after_expiry_do_not_lock_but_the_fifth_does():
    link = new_link(failed=5, locked_until=T0)
    later = T0 + timedelta(minutes=1)
    for _ in range(4):
        register_identity_failure(link, later)
    assert link.failed_attempts == 4 and link.locked_until is None
    register_identity_failure(link, later)
    assert link.locked_until == later + timedelta(minutes=15)


def test_failure_counts_below_the_threshold_are_kept_when_never_locked():
    link = new_link(failed=2)
    register_identity_failure(link, T0)
    assert link.failed_attempts == 3 and link.locked_until is None
