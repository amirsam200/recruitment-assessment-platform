"""Knowledge base ingest (Spec 11 §3): normalize, chunk and store a document for one organization."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ...models import KnowledgeChunk, KnowledgeDocument
from .text import chunk_text, normalize_fa, tokenize

MAX_DOCUMENT_BYTES = 200 * 1024
ALLOWED_EXTENSIONS = {".txt": "TEXT", ".md": "MARKDOWN"}


def build_document(
    *,
    organization_id: UUID,
    created_by: UUID,
    title: str,
    text: str,
    source_type: str = "TEXT",
    is_sample: bool = False,
) -> KnowledgeDocument:
    """A document with its chunks (not yet added to a session). Raises ValueError on empty text."""
    normalized = normalize_fa(text)
    chunks = chunk_text(normalized)
    if not chunks:
        raise ValueError("document has no text")
    document = KnowledgeDocument(
        organization_id=organization_id,
        created_by=created_by,
        title=normalize_fa(title)[:200],
        source_type=source_type,
        char_count=len(normalized),
        is_active=True,
        is_sample=is_sample,
    )
    document.chunks = [
        KnowledgeChunk(organization_id=organization_id, chunk_index=i, text=chunk, token_count=len(tokenize(chunk)))
        for i, chunk in enumerate(chunks)
    ]
    return document


async def add_document(db: AsyncSession, **kwargs) -> KnowledgeDocument:
    document = build_document(**kwargs)
    db.add(document)
    await db.flush()
    return document
