from collections import OrderedDict, deque
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit


LOGIN_WINDOW_SECONDS = 15 * 60
LOGIN_IP_LIMIT = 30
LOGIN_PAIR_LIMIT = 5
MAX_TRACKED_LOGIN_BUCKETS = 10_000

_login_failures: OrderedDict[str, deque[float]] = OrderedDict()
_overflow_failures: deque[float] = deque()
_login_lock = Lock()


def _prune(bucket: deque[float], now: float) -> None:
    cutoff = now - LOGIN_WINDOW_SECONDS
    while bucket and bucket[0] <= cutoff:
        bucket.popleft()


def _prune_expired_buckets(now: float) -> None:
    for key, bucket in list(_login_failures.items()):
        _prune(bucket, now)
        if not bucket:
            _login_failures.pop(key, None)


def _get_or_create_bucket(key: str) -> deque[float] | None:
    bucket = _login_failures.get(key)
    if bucket is not None:
        _login_failures.move_to_end(key)
        return bucket
    if len(_login_failures) >= MAX_TRACKED_LOGIN_BUCKETS:
        return None
    bucket = deque()
    _login_failures[key] = bucket
    return bucket


def login_retry_after(ip: str, username: str, now: float | None = None) -> int:
    """Return remaining lockout seconds, or zero when login may proceed."""
    current = monotonic() if now is None else now
    keys = (f"ip:{ip}", f"pair:{ip}:{username.strip().casefold()}")
    limits = (LOGIN_IP_LIMIT, LOGIN_PAIR_LIMIT)
    with _login_lock:
        _prune_expired_buckets(current)
        overflowed = False
        for key, limit in zip(keys, limits):
            bucket = _login_failures.get(key)
            if bucket is None:
                if len(_login_failures) >= MAX_TRACKED_LOGIN_BUCKETS:
                    overflowed = True
                continue
            _login_failures.move_to_end(key)
            if len(bucket) >= limit:
                return max(1, int(LOGIN_WINDOW_SECONDS - (current - bucket[0])))
        if overflowed:
            _prune(_overflow_failures, current)
            if len(_overflow_failures) >= LOGIN_IP_LIMIT:
                return max(1, int(LOGIN_WINDOW_SECONDS - (current - _overflow_failures[0])))
    return 0


def record_failed_login(ip: str, username: str, now: float | None = None) -> None:
    current = monotonic() if now is None else now
    keys = (f"ip:{ip}", f"pair:{ip}:{username.strip().casefold()}")
    with _login_lock:
        _prune_expired_buckets(current)
        overflowed = False
        for key in keys:
            bucket = _get_or_create_bucket(key)
            if bucket is None:
                overflowed = True
                continue
            _prune(bucket, current)
            bucket.append(current)
        if overflowed:
            _prune(_overflow_failures, current)
            # Once saturated, fail closed for new identities without evicting
            # active buckets. Store only the first limit timestamps per window.
            if len(_overflow_failures) < LOGIN_IP_LIMIT:
                _overflow_failures.append(current)


def clear_login_failures(ip: str, username: str) -> None:
    key = f"pair:{ip}:{username.strip().casefold()}"
    with _login_lock:
        _login_failures.pop(key, None)


def origin_from_header(origin: str | None, referer: str | None = None) -> str | None:
    """Normalize an Origin or Referer header to its scheme/host origin."""
    value = origin or referer
    if not value:
        return None
    try:
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc or parsed.username or parsed.password:
            return None
        return f"{parsed.scheme}://{parsed.netloc}".lower()
    except ValueError:
        return None


def is_allowed_origin(origin: str | None, allowed_origins: list[str]) -> bool:
    if not origin:
        return False
    return origin.rstrip("/").lower() in {item.rstrip("/").lower() for item in allowed_origins if item}
