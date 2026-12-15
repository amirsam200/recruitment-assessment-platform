-- Spec 11 (extra beyond the MVP, behind AI_QUESTION_AGENT_ENABLED): knowledge base and question suggestions.
-- Only adds tables; no existing table is changed.
CREATE TABLE IF NOT EXISTS knowledge_documents (
    id UUID PRIMARY KEY,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    created_by UUID NOT NULL REFERENCES hr_users(id),
    title VARCHAR(200) NOT NULL,
    source_type VARCHAR(20) NOT NULL,
    char_count INTEGER NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_sample BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_knowledge_document_source_type CHECK (source_type IN ('TEXT', 'MARKDOWN'))
);

CREATE INDEX IF NOT EXISTS ix_knowledge_documents_org_active
    ON knowledge_documents(organization_id, is_active);

CREATE TABLE IF NOT EXISTS knowledge_chunks (
    id UUID PRIMARY KEY,
    document_id UUID NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    text TEXT NOT NULL,
    token_count INTEGER NOT NULL,
    CONSTRAINT uq_knowledge_chunk_document_index UNIQUE (document_id, chunk_index)
);

CREATE INDEX IF NOT EXISTS ix_knowledge_chunks_org
    ON knowledge_chunks(organization_id);

CREATE TABLE IF NOT EXISTS question_suggestions (
    id UUID PRIMARY KEY,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    requested_by UUID NOT NULL REFERENCES hr_users(id),
    batch_id UUID NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    text TEXT NOT NULL,
    options JSONB NOT NULL,
    correct_option_index INTEGER NOT NULL,
    difficulty VARCHAR(20) NOT NULL,
    skill VARCHAR(120) NULL,
    category_id UUID NULL REFERENCES question_categories(id) ON DELETE SET NULL,
    rationale_fa TEXT NOT NULL DEFAULT '',
    grounded BOOLEAN NOT NULL,
    source_chunk_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    critique_fa TEXT NULL,
    bank_item_id UUID NULL REFERENCES question_bank_items(id) ON DELETE SET NULL,
    model VARCHAR(100) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at TIMESTAMPTZ NULL,
    CONSTRAINT ck_question_suggestion_status CHECK (status IN ('PENDING', 'ACCEPTED', 'REJECTED')),
    CONSTRAINT ck_question_suggestion_difficulty CHECK (difficulty IN ('EASY', 'MEDIUM', 'HARD')),
    CONSTRAINT ck_question_suggestion_correct_index CHECK (correct_option_index BETWEEN 0 AND 3)
);

CREATE INDEX IF NOT EXISTS ix_question_suggestions_org_status
    ON question_suggestions(organization_id, status);
CREATE INDEX IF NOT EXISTS ix_question_suggestions_batch
    ON question_suggestions(batch_id);
