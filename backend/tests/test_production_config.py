from pathlib import Path
from types import SimpleNamespace

import pytest

from app.config import validate_security_settings


def make_settings(**overrides):
    values = {
        "APP_ENV": "production",
        "SECRET_KEY": "a" * 48,
        "ADMIN_PASSWORD": "a-unique-admin-password",
        "DATABASE_URL": "postgresql+asyncpg://app:strong-password@db:5432/okala",
        "ALLOWED_ORIGINS": ["https://hr.example.com"],
        # Build absolute paths using the host platform's path semantics.
        "RECORDINGS_DIR": str(Path.cwd() / "var" / "lib" / "okala" / "recordings"),
        "RECORDINGS_DIR_CONFIGURED": True,
        "IMAGE_UPLOAD_DIR": str(Path.cwd() / "var" / "lib" / "okala" / "uploads"),
        "IMAGE_UPLOAD_DIR_CONFIGURED": True,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_production_settings_accept_strong_unique_values():
    validate_security_settings(make_settings())


@pytest.mark.parametrize(
    "overrides",
    [
        {"SECRET_KEY": "dev-change-me"},
        {"SECRET_KEY": "too-short"},
        {"ADMIN_PASSWORD": "X13788731m!"},
        {"ADMIN_PASSWORD": "short"},
        {"DATABASE_URL": "postgresql+asyncpg://okala:okala@localhost:5432/okala_exam"},
        {"ALLOWED_ORIGINS": ["http://localhost:3000"]},
        {"ALLOWED_ORIGINS": []},
        {"RECORDINGS_DIR": "recordings"},
        {"RECORDINGS_DIR": ""},
        {"RECORDINGS_DIR_CONFIGURED": False},
        {"IMAGE_UPLOAD_DIR": "uploads"},
        {"IMAGE_UPLOAD_DIR": ""},
        {"IMAGE_UPLOAD_DIR_CONFIGURED": False},
    ],
)
def test_production_settings_reject_development_credentials(overrides):
    with pytest.raises(RuntimeError, match="Unsafe production configuration"):
        validate_security_settings(make_settings(**overrides))


def test_development_settings_allow_local_defaults():
    validate_security_settings(
        make_settings(
            APP_ENV="development",
            SECRET_KEY="dev-change-me",
            ADMIN_PASSWORD="X13788731m!",
            DATABASE_URL="postgresql+asyncpg://okala:okala@localhost:5432/okala_exam",
            ALLOWED_ORIGINS=["http://localhost:3000"],
        )
    )
