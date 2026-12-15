"""Spec 11 AC1: Persian normalization, chunking and BM25 ranking (pure, no database)."""

from types import SimpleNamespace
from uuid import uuid4

from app.services.question_author.retriever import bm25_scores, rank
from app.services.question_author.text import (
    CHUNK_OVERLAP_CHARS,
    CHUNK_TARGET_CHARS,
    chunk_text,
    jaccard,
    normalize_fa,
    tokenize,
)


def test_normalize_unifies_arabic_letters_keeps_zwnj_and_collapses_whitespace():
    text = "كيفيت   بسته‌بندي\t\tسفارش\r\n\r\n\r\n\r\nمرحله ۲"
    assert normalize_fa(text) == "کیفیت بسته‌بندی سفارش\n\nمرحله ۲"
    assert "‌" in normalize_fa("بسته‌بندی")


def test_tokenize_drops_stopwords_and_splits_zwnj_suffixes():
    tokens = tokenize("سفارش‌ها در انبار و Picking List را بررسی کنید")
    assert tokens == ["سفارش", "انبار", "picking", "list", "بررسی"]
    assert tokenize("ساعت ۱۶ و 16") == ["ساعت", "16", "16"]


def test_chunking_respects_target_size_overlap_and_headings():
    paragraph = "کالا باید پیش از ارسال با برگه‌ی سفارش تطبیق داده شود و برچسب مقصد روی بسته نصب شود. " * 4
    text = "# دریافت کالا\n\n" + "\n\n".join([paragraph] * 6) + "\n\n## ارسال\n\nبسته‌ها تا ساعت ۱۶ تحویل پیک می‌شوند."
    chunks = chunk_text(text)
    assert len(chunks) > 3
    assert all(len(c) <= CHUNK_TARGET_CHARS + CHUNK_OVERLAP_CHARS + 2 for c in chunks)
    assert chunks[0].startswith("# دریافت کالا")
    # Size-based splits repeat the end of the previous chunk.
    assert chunks[1][:40] in chunks[0]
    # A heading starts a new chunk once the current one has enough text.
    assert chunks[-1].startswith("## ارسال")
    assert "تحویل پیک" in chunks[-1]


def test_chunking_splits_a_single_overlong_paragraph():
    text = "واژه " * 600
    chunks = chunk_text(text)
    assert len(chunks) >= 3
    assert all(c.strip() for c in chunks)


def test_jaccard():
    assert jaccard({"a", "b"}, {"a", "b"}) == 1
    assert jaccard({"a", "b"}, {"c"}) == 0
    assert jaccard(set(), {"a"}) == 0


def _chunk(text):
    return SimpleNamespace(id=uuid4(), document_id=uuid4(), text=text)


def test_bm25_ranks_the_obviously_relevant_chunk_first_and_drops_zero_scores():
    chunks = [
        (_chunk("ساعت کاری واحد مالی از هشت صبح تا چهار عصر است."), "مالی"),
        (_chunk("در زمان مرجوعی کالا، کارشناس انبار باید سلامت بسته و شماره‌ی سفارش را با فاکتور مرجوعی تطبیق دهد."), "انبار"),
        (_chunk("کالای مرجوعی پس از بازبینی به قفسه‌ی قرنطینه منتقل می‌شود."), "انبار"),
        (_chunk("جلسه‌ی هفتگی تیم فروش روزهای شنبه برگزار می‌شود."), "فروش"),
    ]
    ranked = rank(chunks, "روال تطبیق سفارش مرجوعی با فاکتور", k=5)
    assert ranked[0].chunk_id == chunks[1][0].id
    assert {r.chunk_id for r in ranked} == {chunks[1][0].id, chunks[2][0].id}
    assert all(r.score > 0 for r in ranked)
    assert ranked[0].document_title == "انبار"


def test_bm25_scores_basic_properties():
    docs = [["انبار", "سفارش"], ["مالی"], []]
    scores = bm25_scores(docs, ["انبار"])
    assert scores[0] > 0 and scores[1] == 0 and scores[2] == 0
    assert bm25_scores([], ["x"]) == []
    assert rank([], "انبار") == []
    assert rank([(_chunk("انبار"), "t")], "و در به") == []  # stopword-only query
