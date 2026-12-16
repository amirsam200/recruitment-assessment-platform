"""FR-15: transparent retention disclosure and one consent version across backend and frontend."""
import re
from pathlib import Path

import pytest


REPO = Path(__file__).resolve().parents[2]
PAGE = REPO / "frontend" / "src" / "app" / "c" / "[token]" / "page.tsx"
PRD_CONSENT_TEXT = (
    "این آزمون برای ارزیابی جذب کارآموز است. پس از شروع، تصویر دوربین و محتوای صفحه‌نمایش شما ضبط می‌شود. "
    "میکروفون ضبط نمی‌شود. ضبط فقط برای بازبینی منابع انسانی سازمان است و به‌معنی اعلام تقلب نیست. "
    "سیاست نگهداری سامانه، حذف داده‌های مرتبط با داوطلب را ۹۰ روز پس از پایان بازه دعوت پیش‌بینی می‌کند. "
    "اجرای حذف خودکار به فعال‌سازی و پایش زمان‌بند نگهداشت در محیط سازمان وابسته است؛ تا پیش از تأیید این فرایند، حذف در موعد مقرر تضمین‌شده نیست. با ادامه، این ضبط را می‌پذیرید."
)
needs_frontend = pytest.mark.skipif(not PAGE.exists(), reason="frontend sources are not available")


def test_backend_default_consent_version_is_v3():
    source = (REPO / "backend" / "app" / "config.py").read_text(encoding="utf-8")
    assert 'os.getenv("CONSENT_VERSION", "v3")' in source
    assert re.search(r"^CONSENT_VERSION=v3$", (REPO / "backend" / ".env.example").read_text(encoding="utf-8"), re.M)


@needs_frontend
def test_frontend_discloses_retention_scheduler_dependency_before_extra_bullets():
    source = PAGE.read_text(encoding="utf-8")
    assert f'const PRD_CONSENT_TEXT = "{PRD_CONSENT_TEXT}";' in source
    # The PRD paragraph is rendered first; local person-detection bullets stay below it.
    rendered = source.index("{PRD_CONSENT_TEXT}</p>")
    assert rendered < source.index("تشخیص محلی حضور یا نبود انسان")


@needs_frontend
def test_frontend_consent_version_matches_backend():
    source = PAGE.read_text(encoding="utf-8")
    assert 'process.env.NEXT_PUBLIC_CONSENT_VERSION ?? "v3"' in source
    env_example = (REPO / "frontend" / ".env.example").read_text(encoding="utf-8")
    assert re.search(r"^NEXT_PUBLIC_CONSENT_VERSION=v3$", env_example, re.M)
