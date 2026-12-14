from functools import lru_cache
import os
from pathlib import Path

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
    CONSENT_VERSION: str = os.getenv("CONSENT_VERSION", "v1")
    ADMIN_USERNAME: str = os.getenv("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD: str = _required("ADMIN_PASSWORD")
    ADMIN_NAME: str = os.getenv("ADMIN_NAME", "Okala HR Admin")
    AI_BASE_URL: str | None = os.getenv("AI_BASE_URL") or None
    AI_API_KEY: str | None = os.getenv("AI_API_KEY") or None
    # Rules are deterministic and require no external provider. Set to "provider" to opt in to an LLM.
    AI_ENGINE: str = os.getenv("AI_ENGINE", "rules").strip().lower()
    AI_MODEL: str = os.getenv("AI_MODEL", "gpt-4.1-mini")


def validate_security_settings(settings: Settings) -> None:
    """Fail closed when production is configured with weak or unsafe settings."""
    if settings.APP_ENV not in {"production", "prod"}:
        return
    problems = []
    if settings.SECRET_KEY == DEFAULT_SECRET_KEY or len(settings.SECRET_KEY) < 32:
        problems.append("SECRET_KEY must be a unique random value of at least 32 characters")
    if settings.ADMIN_PASSWORD == DEFAULT_ADMIN_PASSWORD or len(settings.ADMIN_PASSWORD) < 16:
        problems.append("ADMIN_PASSWORD must be unique and at least 16 characters")
    if settings.DATABASE_URL == DEFAULT_DATABASE_URL:
        problems.append("DATABASE_URL must not use the development database credentials")
    if not settings.ALLOWED_ORIGINS or any(not origin.startswith("https://") for origin in settings.ALLOWED_ORIGINS):
        problems.append("ALLOWED_ORIGINS must contain only HTTPS frontend origins in production")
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

    if problems:
        raise RuntimeError("Unsafe production configuration: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
