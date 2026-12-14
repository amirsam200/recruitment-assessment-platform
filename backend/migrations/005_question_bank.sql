-- Organization-scoped question bank. Existing exam questions remain immutable snapshots.
CREATE TABLE IF NOT EXISTS question_categories (
    id UUID PRIMARY KEY,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    parent_id UUID NULL REFERENCES question_categories(id) ON DELETE SET NULL,
    created_by UUID NOT NULL REFERENCES hr_users(id),
    name VARCHAR(120) NOT NULL,
    slug VARCHAR(120) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_question_category_org_slug UNIQUE (organization_id, slug)
);

CREATE INDEX IF NOT EXISTS ix_question_categories_org_active
    ON question_categories(organization_id, is_active);

CREATE TABLE IF NOT EXISTS question_bank_items (
    id UUID PRIMARY KEY,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    created_by UUID NOT NULL REFERENCES hr_users(id),
    category_id UUID NULL REFERENCES question_categories(id) ON DELETE SET NULL,
    text TEXT NOT NULL,
    image_url TEXT NULL,
    score NUMERIC(10, 2) NOT NULL,
    difficulty VARCHAR(20) NOT NULL DEFAULT 'MEDIUM',
    question_type VARCHAR(30) NOT NULL DEFAULT 'SINGLE_CHOICE',
    skill VARCHAR(120) NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_question_bank_score_positive CHECK (score > 0),
    CONSTRAINT ck_question_bank_difficulty CHECK (difficulty IN ('EASY', 'MEDIUM', 'HARD')),
    CONSTRAINT ck_question_bank_type CHECK (question_type = 'SINGLE_CHOICE')
);

CREATE INDEX IF NOT EXISTS ix_question_bank_org_active
    ON question_bank_items(organization_id, is_active);
CREATE INDEX IF NOT EXISTS ix_question_bank_category
    ON question_bank_items(category_id);

CREATE TABLE IF NOT EXISTS question_bank_options (
    id UUID PRIMARY KEY,
    question_id UUID NOT NULL REFERENCES question_bank_items(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    image_url TEXT NULL,
    display_order INTEGER NOT NULL,
    is_correct BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT uq_question_bank_option_order UNIQUE (question_id, display_order)
);

CREATE INDEX IF NOT EXISTS ix_question_bank_options_question
    ON question_bank_options(question_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_question_bank_option_single_correct
    ON question_bank_options(question_id) WHERE is_correct IS TRUE;

ALTER TABLE questions
    ADD COLUMN IF NOT EXISTS bank_item_id UUID NULL;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint AS constraint_row
        JOIN pg_attribute AS column_row
          ON column_row.attrelid = constraint_row.conrelid
         AND column_row.attnum = ANY(constraint_row.conkey)
        WHERE constraint_row.conrelid = 'questions'::regclass
          AND constraint_row.contype = 'f'
          AND column_row.attname = 'bank_item_id'
    ) THEN
        ALTER TABLE questions
            ADD CONSTRAINT fk_questions_bank_item
            FOREIGN KEY (bank_item_id) REFERENCES question_bank_items(id) ON DELETE SET NULL;
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS ix_questions_bank_item ON questions(bank_item_id);
