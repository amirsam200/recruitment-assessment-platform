"""Retrieval over the organization's knowledge chunks (Spec 11 §4)."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import KnowledgeChunk, KnowledgeDocument
from .text import tokenize

BM25_K1 = 1.5
BM25_B = 0.75
DEFAULT_K = 5


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: UUID
    document_id: UUID
    document_title: str
    text: str
    score: float


class Retriever(Protocol):
    async def search(self, org_id: UUID, query: str, k: int = DEFAULT_K) -> list[RetrievedChunk]: ...


def bm25_scores(documents: list[list[str]], query: list[str], k1: float = BM25_K1, b: float = BM25_B) -> list[float]:
    """Okapi BM25 with the non-negative (Lucene) idf; a document sharing no query term scores 0."""
    n = len(documents)
    if n == 0:
        return []
    terms = set(query)
    avgdl = sum(len(d) for d in documents) / n or 1.0
    df = Counter(t for d in documents for t in set(d) if t in terms)
    idf = {t: math.log((n - df[t] + 0.5) / (df[t] + 0.5) + 1) for t in terms}
    scores = []
    for doc in documents:
        tf = Counter(doc)
        length_norm = k1 * (1 - b + b * len(doc) / avgdl)
        scores.append(sum(
            idf[t] * tf[t] * (k1 + 1) / (tf[t] + length_norm)
            for t in terms if tf[t]
        ))
    return scores


def rank(chunks: list[tuple[KnowledgeChunk, str]], query: str, k: int = DEFAULT_K) -> list[RetrievedChunk]:
    """Top-k chunks by BM25 for query; zero-score chunks are dropped. chunks: (chunk, document_title)."""
    query_tokens = tokenize(query)
    if not query_tokens or not chunks:
        return []
    scores = bm25_scores([tokenize(c.text) for c, _ in chunks], query_tokens)
    order = sorted(range(len(chunks)), key=lambda i: (-scores[i], i))
    return [
        RetrievedChunk(chunks[i][0].id, chunks[i][0].document_id, chunks[i][1], chunks[i][0].text, round(scores[i], 4))
        for i in order[:k] if scores[i] > 0
    ]


class KeywordRetriever:
    """BM25 in pure Python over the organization's active chunks.

    Loads every active chunk of the organization per search: fine for a small knowledge base.

    Future: an EmbeddingRetriever implementing the same Retriever protocol could store vectors in
    pgvector and embed chunks/queries via the provider's /v1/embeddings endpoint. Not built (no new
    dependencies in this experiment).
    """

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def search(self, org_id: UUID, query: str, k: int = DEFAULT_K) -> list[RetrievedChunk]:
        rows = await self.db.execute(
            select(KnowledgeChunk, KnowledgeDocument.title)
            .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
            .where(
                KnowledgeChunk.organization_id == org_id,
                KnowledgeDocument.organization_id == org_id,
                KnowledgeDocument.is_active.is_(True),
            )
            .order_by(KnowledgeDocument.created_at, KnowledgeChunk.chunk_index)
        )
        return rank([(chunk, title) for chunk, title in rows.all()], query, k)
