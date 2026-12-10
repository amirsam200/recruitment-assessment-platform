from app.security_controls import (
    clear_login_failures,
    is_allowed_origin,
    login_retry_after,
    origin_from_header,
    record_failed_login,
)


def test_login_rate_limit_blocks_repeated_bad_passwords():
    ip, username, now = "192.0.2.10", "admin", 1000.0
    for _ in range(4):
        record_failed_login(ip, username, now)
    assert login_retry_after(ip, username, now) == 0
    record_failed_login(ip, username, now)
    assert login_retry_after(ip, username, now) > 0
    clear_login_failures(ip, username)


def test_login_rate_limit_applies_ip_wide():
    ip, now = "192.0.2.11", 2000.0
    for index in range(30):
        record_failed_login(ip, f"user-{index}", now)
    assert login_retry_after(ip, "another-user", now) > 0


def test_login_rate_limit_expires_after_window():
    ip, username = "192.0.2.12", "admin"
    for _ in range(5):
        record_failed_login(ip, username, 100.0)
    assert login_retry_after(ip, username, 100.0 + 15 * 60 + 1) == 0
    clear_login_failures(ip, username)


def test_origin_normalization_and_allowlist():
    assert origin_from_header("https://example.com/path") == "https://example.com"
    assert origin_from_header(None, "http://localhost:3000/login") == "http://localhost:3000"
    assert origin_from_header("null") is None
    assert is_allowed_origin("https://example.com", ["https://example.com/"])
    assert not is_allowed_origin("https://evil.example", ["https://example.com"])
    assert not is_allowed_origin(None, ["https://example.com"])


def test_login_rate_limit_state_is_bounded_and_fails_closed_at_capacity():
    from app.security_controls import (
        MAX_TRACKED_LOGIN_BUCKETS,
        _login_failures,
        _overflow_failures,
    )

    record_failed_login("192.0.2.200", "protected-user", 5000.0)
    for index in range(MAX_TRACKED_LOGIN_BUCKETS // 2 + 100):
        record_failed_login(f"198.51.100.{index}", f"user-{index}", 5000.0)

    assert len(_login_failures) <= MAX_TRACKED_LOGIN_BUCKETS
    assert "ip:192.0.2.200" in _login_failures
    assert len(_overflow_failures) <= 30
    assert login_retry_after("203.0.113.250", "new-user", 5000.0) > 0

    _login_failures.clear()
    _overflow_failures.clear()
