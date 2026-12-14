-- Introduce reusable organization-scoped candidate profiles while preserving
-- every existing exam candidate ID, invitation link and attempt foreign key.
CREATE TABLE IF NOT EXISTS candidate_profiles (
    id UUID PRIMARY KEY,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    created_by UUID NOT NULL REFERENCES hr_users(id),
    first_name VARCHAR(100) NOT NULL,
    last_name VARCHAR(100) NOT NULL,
    email VARCHAR(320),
    phone VARCHAR(30),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE candidate_profiles ADD COLUMN IF NOT EXISTS anonymized_at TIMESTAMPTZ NULL;
ALTER TABLE candidates ADD COLUMN IF NOT EXISTS profile_id UUID NULL;

-- Legacy rows receive one profile each. We deliberately do not deduplicate
-- people automatically: shared email/phone can be stale or belong to families.
DO $$
DECLARE row_candidate RECORD;
profile_uuid UUID;
BEGIN
    FOR row_candidate IN
        SELECT c.id, c.first_name, c.last_name, c.email, c.phone,
               c.created_at, c.updated_at, e.organization_id, e.created_by
        FROM candidates c
        JOIN exams e ON e.id = c.exam_id
        WHERE c.profile_id IS NULL
        ORDER BY c.id
    LOOP
        profile_uuid := gen_random_uuid();
        INSERT INTO candidate_profiles (
            id, organization_id, created_by, first_name, last_name, email, phone,
            is_active, created_at, updated_at
        ) VALUES (
            profile_uuid, row_candidate.organization_id, row_candidate.created_by,
            row_candidate.first_name, row_candidate.last_name, row_candidate.email,
            row_candidate.phone, TRUE, row_candidate.created_at, row_candidate.updated_at
        );
        UPDATE candidates SET profile_id = profile_uuid WHERE id = row_candidate.id;
    END LOOP;
END $$;

ALTER TABLE candidates ALTER COLUMN profile_id SET NOT NULL;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'fk_candidates_profile'
          AND conrelid = 'candidates'::regclass
    ) THEN
        ALTER TABLE candidates
            ADD CONSTRAINT fk_candidates_profile
            FOREIGN KEY (profile_id) REFERENCES candidate_profiles(id) ON DELETE RESTRICT;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'uq_candidate_exam_profile'
          AND conrelid = 'candidates'::regclass
    ) THEN
        ALTER TABLE candidates
            ADD CONSTRAINT uq_candidate_exam_profile UNIQUE (exam_id, profile_id);
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS ix_candidate_profiles_org_active
    ON candidate_profiles(organization_id, is_active);
CREATE INDEX IF NOT EXISTS ix_candidate_profiles_org_email
    ON candidate_profiles(organization_id, email);
CREATE INDEX IF NOT EXISTS ix_candidate_profiles_org_phone
    ON candidate_profiles(organization_id, phone);
CREATE INDEX IF NOT EXISTS ix_candidate_profiles_org_name
    ON candidate_profiles(organization_id, last_name, first_name);
CREATE INDEX IF NOT EXISTS ix_candidates_profile ON candidates(profile_id);

