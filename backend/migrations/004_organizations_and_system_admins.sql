-- Organization boundary and isolated System Admin accounts.
CREATE TABLE IF NOT EXISTS organizations (
    id UUID PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    slug VARCHAR(100) NOT NULL UNIQUE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO organizations (id, name, slug, is_active)
VALUES ('00000000-0000-4000-8000-000000000001', 'سازمان پیش‌فرض', 'default', TRUE)
ON CONFLICT (slug) DO NOTHING;

ALTER TABLE hr_users
    ADD COLUMN IF NOT EXISTS organization_id UUID;

UPDATE hr_users
SET organization_id = '00000000-0000-4000-8000-000000000001'
WHERE organization_id IS NULL;

ALTER TABLE hr_users
    ALTER COLUMN organization_id SET NOT NULL;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint AS constraint_row
        JOIN pg_attribute AS column_row
          ON column_row.attrelid = constraint_row.conrelid
         AND column_row.attnum = ANY(constraint_row.conkey)
        WHERE constraint_row.conrelid = 'hr_users'::regclass
          AND constraint_row.contype = 'f'
          AND column_row.attname = 'organization_id'
    ) THEN
        ALTER TABLE hr_users
            ADD CONSTRAINT fk_hr_users_organization
            FOREIGN KEY (organization_id) REFERENCES organizations(id) ON DELETE RESTRICT;
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS ix_hr_users_organization_id ON hr_users(organization_id);

ALTER TABLE exams
    ADD COLUMN IF NOT EXISTS organization_id UUID;

UPDATE exams AS e
SET organization_id = h.organization_id
FROM hr_users AS h
WHERE e.created_by = h.id
  AND e.organization_id IS NULL;

UPDATE exams
SET organization_id = '00000000-0000-4000-8000-000000000001'
WHERE organization_id IS NULL;

ALTER TABLE exams
    ALTER COLUMN organization_id SET NOT NULL;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint AS constraint_row
        JOIN pg_attribute AS column_row
          ON column_row.attrelid = constraint_row.conrelid
         AND column_row.attnum = ANY(constraint_row.conkey)
        WHERE constraint_row.conrelid = 'exams'::regclass
          AND constraint_row.contype = 'f'
          AND column_row.attname = 'organization_id'
    ) THEN
        ALTER TABLE exams
            ADD CONSTRAINT fk_exams_organization
            FOREIGN KEY (organization_id) REFERENCES organizations(id) ON DELETE RESTRICT;
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS ix_exams_organization_id ON exams(organization_id);

CREATE TABLE IF NOT EXISTS system_admins (
    id UUID PRIMARY KEY,
    username VARCHAR(100) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    name VARCHAR(200) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
