from pathlib import Path
from types import SimpleNamespace

import pytest

from app.config import validate_security_settings


def make_settings(**overrides):
    values = {
        "APP_ENV": "production",
        "SECRET_KEY": "a" * 48,
        "ADMIN_PASSWORD": "a-unique-admin-password",
        "OPS_ADMIN_USERNAME": "ops-root",
        "OPS_ADMIN_PASSWORD": "a-unique-operations-admin-password",
        "DATABASE_URL": "postgresql+asyncpg://app:strong-password@db:5432/okala",
        "ALLOWED_ORIGINS": ["https://hr.example.com"],
        # Build absolute paths using the host platform's path semantics.
        "RECORDINGS_DIR": str(Path.cwd() / "var" / "lib" / "okala" / "recordings"),
        "RECORDINGS_DIR_CONFIGURED": True,
        "IMAGE_UPLOAD_DIR": str(Path.cwd() / "var" / "lib" / "okala" / "uploads"),
        "IMAGE_UPLOAD_DIR_CONFIGURED": True,
        "STORAGE_BACKEND": "local",
        "S3_BUCKET": "",
        "S3_ENDPOINT_URL": None,
        "S3_REGION": "us-east-1",
        "S3_ASSEMBLY_TEMP_DIR": str(Path.cwd() / "var" / "tmp" / "okala"),
        "S3_ASSEMBLY_TEMP_DIR_CONFIGURED": True,
        "S3_ACCESS_KEY_ID": None,
        "S3_SECRET_ACCESS_KEY": None,
        "S3_SESSION_TOKEN": None,
        "S3_ADDRESSING_STYLE": "path",
        "S3_RECORDING_URL_TTL_SECONDS": 3600,
        "S3_IMAGE_URL_TTL_SECONDS": 300,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_production_settings_accept_strong_unique_values():
    validate_security_settings(make_settings())


def test_s3_production_settings_accept_https_private_bucket_and_role_credentials():
    validate_security_settings(
        make_settings(
            STORAGE_BACKEND="s3",
            S3_BUCKET="okala-private",
            S3_ENDPOINT_URL="https://s3.example.test",
        )
    )


def test_s3_production_does_not_require_local_storage_paths():
    validate_security_settings(
        make_settings(
            STORAGE_BACKEND="s3",
            S3_BUCKET="okala-private",
            RECORDINGS_DIR="relative-recordings",
            RECORDINGS_DIR_CONFIGURED=False,
            IMAGE_UPLOAD_DIR="relative-uploads",
            IMAGE_UPLOAD_DIR_CONFIGURED=False,
        )
    )


@pytest.mark.parametrize(
    "overrides",
    [
        {"STORAGE_BACKEND": "unknown"},
        {"STORAGE_BACKEND": "s3", "S3_BUCKET": ""},
        {"STORAGE_BACKEND": "s3", "S3_BUCKET": "okala-private", "S3_ENDPOINT_URL": "http://minio:9000"},
        {"STORAGE_BACKEND": "s3", "S3_BUCKET": "okala-private", "S3_ACCESS_KEY_ID": "only-key"},
        {"STORAGE_BACKEND": "s3", "S3_BUCKET": "okala-private", "S3_SESSION_TOKEN": "token"},
        {"STORAGE_BACKEND": "s3", "S3_BUCKET": "okala-private", "S3_REGION": ""},
        {"STORAGE_BACKEND": "s3", "S3_BUCKET": "okala-private", "S3_ASSEMBLY_TEMP_DIR_CONFIGURED": False},
        {"STORAGE_BACKEND": "s3", "S3_BUCKET": "okala-private", "S3_ASSEMBLY_TEMP_DIR": "relative-tmp"},
        {"STORAGE_BACKEND": "s3", "S3_BUCKET": "okala-private", "S3_ADDRESSING_STYLE": "auto"},
        {"STORAGE_BACKEND": "s3", "S3_BUCKET": "okala-private", "S3_RECORDING_URL_TTL_SECONDS": 10},
        {"STORAGE_BACKEND": "s3", "S3_BUCKET": "okala-private", "S3_IMAGE_URL_TTL_SECONDS": 4000},
    ],
)
def test_s3_production_settings_reject_unsafe_configuration(overrides):
    with pytest.raises(RuntimeError, match="Unsafe production configuration"):
        validate_security_settings(make_settings(**overrides))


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
