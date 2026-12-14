from io import BytesIO
from types import SimpleNamespace
from uuid import UUID

from openpyxl import load_workbook

from app.db import get_db
from app.dependencies import get_current_hr
from app.main import app
from app.models import DEFAULT_ORGANIZATION_ID, Exam

EXAM_ID = UUID("00000000-0000-0000-0000-000000000001")
EXCEL_URL = f"/api/v1/hr/reports/excel?exam_id={EXAM_ID}"
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# Literal on purpose (Spec 02 AC1/AC20): not imported from app code.
FR28_HEADERS = [
    "شناسه آزمون",
    "شناسه تلاش",
    "نام و نام خانوادگی",
    "ایمیل",
    "شماره تماس",
    "وضعیت تلاش",
    "زمان شروع",
    "زمان پایان",
    "مدت پاسخ\u200cگویی",
    "نمره کل",
    "بیشینه نمره",
    "تعداد رخدادها",
    "جزئیات رخدادها",
    "وضعیت ضبط",
    "مدت قطعی ضبط",
    "تصمیم HR",
]


async def _unused_db():
    # No session cookie -> get_current_hr must reject before touching the DB.
    yield None


class _EmptyResult:
    def scalars(self):
        return self

    def all(self):
        return []


class _FakeSession:
    """Just enough AsyncSession for the export route: one exam, no attempts, no questions."""

    async def scalar(self, statement):
        return Exam(id=EXAM_ID)

    async def execute(self, statement):
        return _EmptyResult()

    async def commit(self):
        pass


async def _fake_db():
    yield _FakeSession()


def test_excel_without_hr_session_returns_401(client):  # Spec 02 AC19
    app.dependency_overrides[get_db] = _unused_db

    response = client.get(EXCEL_URL)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"
    assert XLSX_TYPE not in response.headers.get("content-type", "")


def test_excel_with_hr_session_returns_fr28_workbook(client):  # Spec 02 AC20
    app.dependency_overrides[get_db] = _fake_db
    app.dependency_overrides[get_current_hr] = lambda: SimpleNamespace(id=UUID(int=7), organization_id=DEFAULT_ORGANIZATION_ID)

    response = client.get(EXCEL_URL)

    assert response.status_code == 200
    assert response.headers["content-type"] == XLSX_TYPE
    assert f"exam_{EXAM_ID}.xlsx" in response.headers["content-disposition"]
    sheet = load_workbook(BytesIO(response.content)).active
    assert sheet.title == "Attempts"
    assert [c.value for c in sheet[1]] == FR28_HEADERS
