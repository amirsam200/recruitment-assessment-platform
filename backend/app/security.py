import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken

from .config import get_settings


def hash_token(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _candidate_link_cipher() -> Fernet:
    """Encrypt recoverable invitation tokens with a key derived from SECRET_KEY."""
    secret = get_settings().SECRET_KEY.encode("utf-8")
    key_material = hashlib.sha256(b"okala-candidate-link-token:v1:" + secret).digest()
    return Fernet(base64.urlsafe_b64encode(key_material))


def encrypt_candidate_link_token(value: str) -> str:
    return _candidate_link_cipher().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_candidate_link_token(value: str) -> str:
    try:
        return _candidate_link_cipher().decrypt(value.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeError, ValueError) as exc:
        raise ValueError("Candidate link token cannot be decrypted with the current SECRET_KEY.") from exc


def generate_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    n = 2**14
    r = 8
    p = 1
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=64)
    return "scrypt${}${}${}${}${}".format(
        n, r, p, base64.urlsafe_b64encode(salt).decode(), base64.urlsafe_b64encode(digest).decode()
    )


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, n, r, p, salt_b64, digest_b64 = encoded.split("$")
        if algorithm != "scrypt":
            return False
        salt = base64.urlsafe_b64decode(salt_b64.encode())
        expected = base64.urlsafe_b64decode(digest_b64.encode())
        actual = hashlib.scrypt(
            password.encode("utf-8"), salt=salt, n=int(n), r=int(r), p=int(p), dklen=len(expected)
        )
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _sign(payload: bytes) -> str:
    secret = get_settings().SECRET_KEY.encode("utf-8")
    return hmac.new(secret, payload, hashlib.sha256).hexdigest()


def create_signed_session(subject: UUID | str, ttl_seconds: int, sid: str | None = None) -> str:
    payload = {
        "sub": str(subject),
        "exp": int(time.time()) + ttl_seconds,
        "jti": secrets.token_urlsafe(8),
    }
    if sid is not None:
        payload["sid"] = sid
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    encoded = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return f"{encoded}.{_sign(encoded.encode('ascii'))}"


def _read_signed_payload(token: str | None) -> dict | None:
    if not token or len(token) > 4096 or "." not in token:
        return None
    try:
        encoded, signature = token.rsplit(".", 1)
        if not hmac.compare_digest(_sign(encoded.encode("ascii")), signature):
            return None
        padded = encoded + "=" * (-len(encoded) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
        if int(payload["exp"]) < int(time.time()):
            return None
        UUID(payload["sub"])
        return payload
    except (ValueError, KeyError, TypeError, UnicodeError, json.JSONDecodeError):
        return None


def verify_signed_session(token: str | None) -> UUID | None:
    payload = _read_signed_payload(token)
    return UUID(payload["sub"]) if payload else None


def verify_candidate_session(token: str | None) -> tuple[UUID, str | None] | None:
    payload = _read_signed_payload(token)
    if not payload:
        return None
    sid = payload.get("sid")
    return UUID(payload["sub"]), sid if isinstance(sid, str) else None


def new_session_id() -> str:
    return secrets.token_urlsafe(16)
