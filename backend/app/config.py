from functools import lru_cache
import os
from pathlib import Path
import tempfile

from dotenv import load_dotenv

_BACKEND_DIR = Path(__file__).resolve().parents[1]
# Load the backend's own .env regardless of the process working directory.
# Existing process environment variables still take precedence.
load_dotenv(dotenv_path=_BACKEND_DIR / ".env", override=False)

DEFAULT_SECRET_KEY = "dev-change-me"
DEFAULT_ADMIN_PASSWORD = "X13788731m!"
DEFAULT_DATABASE_URL = "postgresql+asyncpg://okala:okala@localhost:5432/okala_exam"


def _required(name: str) -> str:
    """Secrets have no default: fail at startup instead of running with a known value."""
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"{name} is not set. Add it to backend/.env (see .env.example).")
    return value


def resolve_storage_dir(value: str, *, backend_dir: Path = _BACKEND_DIR) -> Path:
    """Resolve relative storage paths against this backend checkout, never the CWD."""
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = backend_dir / path
    return path.resolve()


class Settings:
    APP_ENV: str = os.getenv("APP_ENV", "development").strip().lower()
    DATABASE_URL: str = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)
    SECRET_KEY: str = _required("SECRET_KEY")
    COOKIE_SECURE: bool = APP_ENV in {"production", "prod"}
    ALLOWED_ORIGINS: list[str] = [
        item.strip().rstrip("/")
        for item in os.getenv(
            "ALLOWED_ORIGINS",
            "http://localhost:3000,http://127.0.0.1:3000",
        ).split(",")
        if item.strip()
    ]
    HR_SESSION_COOKIE: str = "okala_hr_session"
    CANDIDATE_SESSION_COOKIE: str = "okala_candidate_session"
    SESSION_TTL_SECONDS: int = int(os.getenv("SESSION_TTL_SECONDS", "28800"))
    CANDIDATE_SESSION_TTL_SECONDS: int = int(os.getenv("CANDIDATE_SESSION_TTL_SECONDS", "21600"))
    CANDIDATE_BASE_URL: str = os.getenv("CANDIDATE_BASE_URL", "http://localhost:3000/c")
    RECORDING_UPLOAD_BASE_URL: str = os.getenv(
        "RECORDING_UPLOAD_BASE_URL", "http://localhost:8000/api/v1/candidate/recordings"
    )
    # Track explicit configuration separately: the resolved default is absolute too.
    RECORDINGS_DIR_CONFIGURED: bool = bool(os.getenv("RECORDINGS_DIR", "").strip())
    IMAGE_UPLOAD_DIR_CONFIGURED: bool = bool(os.getenv("IMAGE_UPLOAD_DIR", "").strip())
    # Always expose absolute paths so every storage consumer uses canonical roots.
    RECORDINGS_DIR: str = str(resolve_storage_dir(os.getenv("RECORDINGS_DIR", "./recordings")))
    IMAGE_UPLOAD_DIR: str = str(resolve_storage_dir(os.getenv("IMAGE_UPLOAD_DIR", "./uploads")))
    STORAGE_BACKEND: str = os.getenv("STORAGE_BACKEND", "local").strip().lower()
    S3_ENDPOINT_URL: str | None = (os.getenv("S3_ENDPOINT_URL") or "").strip() or None
    S3_REGION: str = os.getenv("S3_REGION", "us-east-1").strip()
    S3_BUCKET: str = os.getenv("S3_BUCKET", "").strip()
    S3_ASSEMBLY_TEMP_DIR: str = os.getenv("S3_ASSEMBLY_TEMP_DIR", tempfile.gettempdir())
    S3_ASSEMBLY_TEMP_DIR_CONFIGURED: bool = bool(os.getenv("S3_ASSEMBLY_TEMP_DIR"))
    S3_ACCESS_KEY_ID: str | None = os.getenv("S3_ACCESS_KEY_ID") or None
    S3_SECRET_ACCESS_KEY: str | None = os.getenv("S3_SECRET_ACCESS_KEY") or None
    S3_SESSION_TOKEN: str | None = os.getenv("S3_SESSION_TOKEN") or None
    S3_ADDRESSING_STYLE: str = os.getenv("S3_ADDRESSING_STYLE", "path").strip().lower()
    S3_RECORDING_URL_TTL_SECONDS: int = int(os.getenv("S3_RECORDING_URL_TTL_SECONDS", "3600"))
    S3_IMAGE_URL_TTL_SECONDS: int = int(os.getenv("S3_IMAGE_URL_TTL_SECONDS", "300"))
    CONSENT_VERSION: str = os.getenv("CONSENT_VERSION", "v2")
    ADMIN_USERNAME: str = os.getenv("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD: str = _required("ADMIN_PASSWORD")
    ADMIN_NAME: str = os.getenv("ADMIN_NAME", "Okala HR Admin")
    OPS_ADMIN_USERNAME: str | None = (os.getenv("OPS_ADMIN_USERNAME") or "").strip() or None
    OPS_ADMIN_PASSWORD: str | None = os.getenv("OPS_ADMIN_PASSWORD") or None
    OPS_ADMIN_NAME: str = os.getenv("OPS_ADMIN_NAME", "Okala System Admin")
    AI_BASE_URL: str | None = os.getenv("AI_BASE_URL") or None
    AI_API_KEY: str | None = os.getenv("AI_API_KEY") or None
    # Prefer the configured OpenAI-compatible provider; existing AI features fall back to deterministic rules when unavailable.
    AI_ENGINE: str = os.getenv("AI_ENGINE", "provider").strip().lower()
    AI_MODEL: str = os.getenv("AI_MODEL", "gpt-4.1-mini")
    # Per-call timeout for the investigator agent's LLM planner only (summary/report calls keep 15s).
    AI_AGENT_TIMEOUT_SECONDS: float = float(os.getenv("AI_AGENT_TIMEOUT_SECONDS", "45"))
    # Send response_format=json_object on agent calls; off by default (slow on some providers).
    AI_AGENT_JSON_MODE: bool = os.getenv("AI_AGENT_JSON_MODE", "false").strip().lower() in ("1", "true", "yes", "on")
    # Spec 11 is explicitly outside the MVP (PRD §7.6 / DD-21); opt in only after an explicit product decision.
    AI_QUESTION_AGENT_ENABLED: bool = os.getenv("AI_QUESTION_AGENT_ENABLED", "false").strip().lower() in (
        "1", "true", "yes", "on"
    )
    # Per-call timeout for the question author agent only (the investigator planner keeps AI_AGENT_TIMEOUT_SECONDS).
    AI_QUESTION_AGENT_TIMEOUT_SECONDS: float = float(os.getenv("AI_QUESTION_AGENT_TIMEOUT_SECONDS", "120"))


def validate_security_settings(settings: Settings) -> None:
    """Fail closed when production is configured with weak or unsafe settings."""
    ops_admin_username = getattr(settings, "OPS_ADMIN_USERNAME", None)
    ops_admin_password = getattr(settings, "OPS_ADMIN_PASSWORD", None)
    if bool(ops_admin_username) != bool(ops_admin_password):
        raise RuntimeError("OPS_ADMIN_USERNAME and OPS_ADMIN_PASSWORD must be configured together")
    if settings.APP_ENV not in {"production", "prod"}:
        return
    problems = []
    if settings.SECRET_KEY == DEFAULT_SECRET_KEY or len(settings.SECRET_KEY) < 32:
        problems.append("SECRET_KEY must be a unique random value of at least 32 characters")
    if settings.ADMIN_PASSWORD == DEFAULT_ADMIN_PASSWORD or len(settings.ADMIN_PASSWORD) < 16:
        problems.append("ADMIN_PASSWORD must be unique and at least 16 characters")
    if not ops_admin_username or not ops_admin_password:
        problems.append("OPS_ADMIN_USERNAME and OPS_ADMIN_PASSWORD must be configured for the operations panel")
    elif len(ops_admin_password) < 16:
        problems.append("OPS_ADMIN_PASSWORD must be at least 16 characters")
    if settings.DATABASE_URL == DEFAULT_DATABASE_URL:
        problems.append("DATABASE_URL must not use the development database credentials")
    if not settings.ALLOWED_ORIGINS or any(not origin.startswith("https://") for origin in settings.ALLOWED_ORIGINS):
        problems.append("ALLOWED_ORIGINS must contain only HTTPS frontend origins in production")
    storage_backend = getattr(settings, "STORAGE_BACKEND", "local")
    if storage_backend == "local":
        if (
            not getattr(settings, "RECORDINGS_DIR_CONFIGURED", False)
            or not Path(getattr(settings, "RECORDINGS_DIR", "")).expanduser().is_absolute()
        ):
            problems.append("RECORDINGS_DIR must be an explicitly configured absolute path in production")
        if (
            not getattr(settings, "IMAGE_UPLOAD_DIR_CONFIGURED", False)
            or not Path(getattr(settings, "IMAGE_UPLOAD_DIR", "")).expanduser().is_absolute()
        ):
            problems.append("IMAGE_UPLOAD_DIR must be an explicitly configured absolute path in production")
    elif storage_backend == "s3":
        if not getattr(settings, "S3_BUCKET", "").strip():
            problems.append("S3_BUCKET must be configured when STORAGE_BACKEND=s3")
        endpoint = getattr(settings, "S3_ENDPOINT_URL", None)
        if endpoint and not endpoint.startswith("https://"):
            problems.append("S3_ENDPOINT_URL must use HTTPS in production")
        access_key = getattr(settings, "S3_ACCESS_KEY_ID", None)
        secret_key = getattr(settings, "S3_SECRET_ACCESS_KEY", None)
        if bool(access_key) != bool(secret_key):
            problems.append("S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY must be configured together")
        if getattr(settings, "S3_SESSION_TOKEN", None) and not (access_key and secret_key):
            problems.append("S3_SESSION_TOKEN requires S3_ACCESS_KEY_ID and S3_SECRET_ACCESS_KEY")
        if not getattr(settings, "S3_REGION", "").strip():
            problems.append("S3_REGION must be configured when STORAGE_BACKEND=s3")
        if (
            not getattr(settings, "S3_ASSEMBLY_TEMP_DIR_CONFIGURED", False)
            or not Path(getattr(settings, "S3_ASSEMBLY_TEMP_DIR", "")).expanduser().is_absolute()
        ):
            problems.append("S3_ASSEMBLY_TEMP_DIR must be an explicitly configured absolute path in production")
        if getattr(settings, "S3_ADDRESSING_STYLE", "path") not in {"path", "virtual"}:
            problems.append("S3_ADDRESSING_STYLE must be either path or virtual")
        if not 60 <= getattr(settings, "S3_RECORDING_URL_TTL_SECONDS", 3600) <= 86400:
            problems.append("S3_RECORDING_URL_TTL_SECONDS must be between 60 and 86400")
        if not 60 <= getattr(settings, "S3_IMAGE_URL_TTL_SECONDS", 300) <= 3600:
            problems.append("S3_IMAGE_URL_TTL_SECONDS must be between 60 and 3600")
    else:
        problems.append("STORAGE_BACKEND must be either local or s3")

    if problems:
        raise RuntimeError("Unsafe production configuration: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
