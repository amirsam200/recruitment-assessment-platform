from functools import lru_cache
import os

from dotenv import load_dotenv
load_dotenv()


class Settings:
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql+asyncpg://okala:okala@localhost:5432/okala_exam",
    )
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-change-me")
    HR_SESSION_COOKIE: str = "okala_hr_session"
    CANDIDATE_SESSION_COOKIE: str = "okala_candidate_session"
    SESSION_TTL_SECONDS: int = int(os.getenv("SESSION_TTL_SECONDS", "28800"))
    CANDIDATE_SESSION_TTL_SECONDS: int = int(os.getenv("CANDIDATE_SESSION_TTL_SECONDS", "21600"))
    CANDIDATE_BASE_URL: str = os.getenv("CANDIDATE_BASE_URL", "http://localhost:3000/c")
    RECORDING_UPLOAD_BASE_URL: str = os.getenv(
        "RECORDING_UPLOAD_BASE_URL", "http://localhost:8000/api/v1/candidate/recordings"
    )
    RECORDINGS_DIR: str = os.getenv("RECORDINGS_DIR", "./recordings")
    CONSENT_VERSION: str = os.getenv("CONSENT_VERSION", "v1")
    ADMIN_USERNAME: str = os.getenv("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD: str = os.getenv("ADMIN_PASSWORD", "X13788731m!")
    ADMIN_NAME: str = os.getenv("ADMIN_NAME", "Okala HR Admin")
    AI_BASE_URL: str | None = os.getenv("AI_BASE_URL") or None
    AI_API_KEY: str | None = os.getenv("AI_API_KEY") or None
    AI_MODEL: str = os.getenv("AI_MODEL", "gpt-4.1-mini")


@lru_cache
def get_settings() -> Settings:
    return Settings()
