"""PRD copy checks on the candidate entry page (the frontend has no test runner)."""
from pathlib import Path

import pytest

PAGE = Path(__file__).resolve().parents[2] / "frontend" / "src" / "app" / "c" / "[token]" / "page.tsx"
pytestmark = pytest.mark.skipif(not PAGE.exists(), reason="frontend sources are not available")


def page_source() -> str:
    return PAGE.read_text(encoding="utf-8")


def test_prestart_list_states_there_is_no_way_back_fr06():
    assert "<li>پس از رفتن به سؤال بعد، بازگشت به سؤال قبلی ممکن نیست.</li>" in page_source()
