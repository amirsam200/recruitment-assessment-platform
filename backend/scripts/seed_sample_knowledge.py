"""Spec 11 §3: seed one clearly fictional sample knowledge document for the question author agent.

    python scripts/seed_sample_knowledge.py                  # default organization
    python scripts/seed_sample_knowledge.py --org <uuid>     # a specific organization

Idempotent: an active sample document with the same title in that organization is left as is.
The text is generic, invented sample content (no real company data, no real people). Local database only.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import get_sessionmaker  # noqa: E402
from app.models import DEFAULT_ORGANIZATION_ID, HRUser, KnowledgeDocument, Organization  # noqa: E402
from app.services.question_author.knowledge import add_document  # noqa: E402

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
SAMPLE_TITLE = "دستورالعمل نمونه‌ی انبار و ارسال سفارش (داده‌ی نمونه)"

SAMPLE_TEXT = """# دستورالعمل نمونه‌ی انبار و ارسال سفارش

> این متن داده‌ی نمونه و ساختگی است. به هیچ شرکت، فروشگاه یا فرد واقعی اشاره نمی‌کند و فقط برای آزمایش ایجنت طراح سؤال نوشته شده است.

## ۱. هدف و دامنه

این دستورالعمل روال‌های پایه‌ی یک انبار نمونه‌ی فروش آنلاین را شرح می‌دهد: دریافت کالا از تأمین‌کننده، چیدمان در قفسه، جمع‌آوری اقلام سفارش، بسته‌بندی، تحویل به پیک و رسیدگی به کالای مرجوعی. همه‌ی کارکنان شیفت انبار، سرپرست شیفت و کارشناس کنترل کیفیت باید این روال‌ها را رعایت کنند.

## ۲. دریافت کالا از تأمین‌کننده

هر محموله‌ی ورودی باید با «برگه‌ی سفارش خرید» تطبیق داده شود. کارشناس دریافت ابتدا تعداد بسته‌ها را با بارنامه مقایسه می‌کند، سپس پلمب بسته‌ها را بررسی می‌کند. اگر پلمب باز یا آسیب‌دیده باشد، از بسته پیش از باز کردن عکس گرفته می‌شود و موضوع در «فرم مغایرت دریافت» ثبت می‌شود.

پس از شمارش اقلام، تاریخ انقضای کالاهای خوراکی و بهداشتی کنترل می‌شود. کالایی که کمتر از ۹۰ روز تا انقضای آن مانده باشد بدون تأیید سرپرست شیفت پذیرفته نمی‌شود. کالای پذیرفته‌شده در سامانه‌ی انبار «دریافت‌شده» ثبت و حداکثر تا ۴ ساعت بعد در قفسه چیده می‌شود.

## ۳. چیدمان و نشانی‌دهی قفسه‌ها

هر قفسه نشانی سه‌بخشی دارد: راهرو، ستون و طبقه؛ برای مثال B-07-3 یعنی راهروی B، ستون ۷، طبقه‌ی ۳. کالاهای پرفروش در طبقه‌های ۲ و ۳ (هم‌سطح دست) و نزدیک ایستگاه بسته‌بندی چیده می‌شوند. کالاهای سنگین‌تر از ۱۵ کیلوگرم همیشه در طبقه‌ی ۱ قرار می‌گیرند.

چیدمان بر اساس قاعده‌ی «اول منقضی، اول خارج» انجام می‌شود: کالایی که تاریخ انقضای نزدیک‌تری دارد جلوی قفسه قرار می‌گیرد. مایعات و مواد شوینده هرگز بالای مواد خوراکی چیده نمی‌شوند.

## ۴. جمع‌آوری اقلام سفارش (Picking)

سفارش‌ها در موج‌های ۳۰ دقیقه‌ای به جمع‌آورها اختصاص می‌یابند. جمع‌آور با دستگاه بارکدخوان، بارکد قفسه و سپس بارکد کالا را اسکن می‌کند؛ اگر بارکد کالا با سفارش هم‌خوانی نداشته باشد، دستگاه هشدار می‌دهد و کالا نباید در سبد گذاشته شود.

اگر کالایی در نشانی ثبت‌شده موجود نباشد، جمع‌آور آن را «کسری قفسه» گزارش می‌کند و سرپرست شیفت ظرف ۱۵ دقیقه موجودی را در نشانی‌های جایگزین بررسی می‌کند. سفارشی که حتی یک قلم کسری داشته باشد، پیش از بسته‌بندی باید وضعیتش با واحد پشتیبانی مشتری هماهنگ شود.

## ۵. بسته‌بندی و کنترل کیفیت

در ایستگاه بسته‌بندی، کارشناس کنترل کیفیت همه‌ی اقلام را دوباره اسکن می‌کند. کالای شکستنی با دو لایه پوشش حبابی و در کارتن جداگانه بسته‌بندی می‌شود. وزن نهایی بسته روی ترازو ثبت می‌شود؛ اگر اختلاف وزن واقعی با وزن مورد انتظار بیش از ۵ درصد باشد، بسته برای بازشماری باز می‌شود.

روی هر بسته «برچسب مقصد» شامل شماره‌ی سفارش، منطقه‌ی توزیع و بارکد مرسوله نصب می‌شود. برچسب پس از بستن کارتن و روی بزرگ‌ترین سطح آن چسبانده می‌شود. فاکتور چاپی داخل بسته و برچسب بیرون بسته قرار می‌گیرد.

## ۶. تحویل به پیک

بسته‌های آماده بر اساس منطقه‌ی توزیع در قفسه‌های خروجی دسته‌بندی می‌شوند. سفارش‌هایی که باید همان روز برسند، حداکثر تا ساعت ۱۶ به پیک تحویل داده می‌شوند. هنگام تحویل، پیک بارکد هر مرسوله را اسکن می‌کند و «صورت‌جلسه‌ی تحویل» را امضا می‌کند؛ تا پیش از این امضا، مسئولیت بسته با انبار است.

اگر پیک در زمان مقرر حاضر نشود، سرپرست شیفت پس از ۳۰ دقیقه تأخیر به واحد توزیع اطلاع می‌دهد. بسته‌های تحویل‌نشده در پایان شیفت به قفسه‌ی «در انتظار ارسال» برمی‌گردند و در سامانه ثبت می‌شوند.

## ۷. کالای مرجوعی

کالای مرجوعی ابتدا با شماره‌ی سفارش و «فاکتور مرجوعی» تطبیق داده می‌شود. کارشناس مرجوعی سلامت بسته را بررسی و در صورت آسیب از آن عکس می‌گیرد. همه‌ی کالاهای مرجوعی، پیش از هر تصمیمی، به «قفسه‌ی قرنطینه» منتقل می‌شوند و تا بازبینی کنترل کیفیت در فروش قرار نمی‌گیرند.

کنترل کیفیت ظرف ۴۸ ساعت یکی از سه نتیجه را ثبت می‌کند: «قابل فروش» (بازگشت به قفسه‌ی اصلی)، «نیازمند تعمیر یا بسته‌بندی دوباره» یا «غیرقابل فروش» (انتقال به انبار ضایعات). کالای خوراکی مرجوعی در هر حالت غیرقابل فروش است.

## ۸. ایمنی و نظم محیط کار

استفاده از کفش ایمنی و جلیقه‌ی شب‌رنگ در سالن انبار الزامی است. راهروهای اصلی باید همیشه دست‌کم ۱٫۵ متر عرض آزاد داشته باشند. جابه‌جایی بارهای سنگین‌تر از ۲۵ کیلوگرم فقط با جک پالت یا با کمک نفر دوم انجام می‌شود.

هر حادثه یا شبه‌حادثه (مثلاً سقوط کالا از قفسه بدون آسیب به کسی) باید در همان شیفت در «دفتر رخدادهای ایمنی» ثبت شود. سرپرست شیفت در پایان هر هفته رخدادها را مرور و اقدام اصلاحی را تعیین می‌کند.

## ۹. شمارش دوره‌ای موجودی

شمارش چرخه‌ای هر روز برای بخشی از قفسه‌ها انجام می‌شود، به‌طوری که همه‌ی نشانی‌ها هر ماه دست‌کم یک بار شمرده شوند. اگر اختلاف موجودی یک قلم بیش از ۲ عدد یا ۲ درصد باشد (هر کدام بیشتر بود)، شمارش دوباره به‌وسیله‌ی فرد دیگری انجام می‌شود و نتیجه به سرپرست انبار گزارش می‌شود.
"""


def require_local_database() -> None:
    host = make_url(get_settings().DATABASE_URL).host
    if host not in LOCAL_HOSTS:
        raise SystemExit(f"Refusing to seed: DATABASE_URL host is not local ({host!r}).")


async def main(org: str) -> None:
    require_local_database()
    org_id = DEFAULT_ORGANIZATION_ID if org == "default" else UUID(org)
    async with get_sessionmaker()() as db:
        if not await db.get(Organization, org_id):
            raise SystemExit(f"Organization {org_id} not found.")
        author = await db.scalar(
            select(HRUser)
            .where(HRUser.organization_id == org_id, HRUser.is_active.is_(True))
            .order_by(HRUser.username != get_settings().ADMIN_USERNAME, HRUser.created_at)
            .limit(1)
        )
        if not author:
            raise SystemExit("No active HR user in this organization; run the API once first.")
        existing = await db.scalar(
            select(KnowledgeDocument).where(
                KnowledgeDocument.organization_id == org_id,
                KnowledgeDocument.title == SAMPLE_TITLE,
                KnowledgeDocument.is_sample.is_(True),
                KnowledgeDocument.is_active.is_(True),
            )
        )
        if existing:
            print(f"sample knowledge document already exists: {existing.id}")
            return
        document = await add_document(
            db, organization_id=org_id, created_by=author.id, title=SAMPLE_TITLE,
            text=SAMPLE_TEXT, source_type="MARKDOWN", is_sample=True,
        )
        chunks = len(document.chunks)
        await db.commit()
        print(f"created sample knowledge document {document.id} ({document.char_count} chars, {chunks} chunks)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--org", default="default", help='organization id, or "default"')
    asyncio.run(main(parser.parse_args().org))
