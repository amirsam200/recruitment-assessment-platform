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

ALTER TABLE candidates ADD COLUMN IF NOT EXISTS profile_id UUID NULL;

-- Legacy rows receive one profile each. We deliberately do not deduplicate
-- people automatically: shared email/phone can be stale or belong to families.
INSERT INTO candidate_profiles (
    id, organization_id, created_by, first_name, last_name, email, phone,
    is_active, created_at, updated_at
)
SELECT gen_random_uuid(), e.organization_id, e.created_by,
       c.first_name, c.last_name, c.email, c.phone, TRUE,
       c.created_at, c.updated_at
FROM candidates c
JOIN exams e ON e.id = c.exam_id
WHERE c.profile_id IS NULL;

UPDATE candidates c
SET profile_id = p.id
FROM candidate_profiles p
JOIN exams e ON e.organization_id = p.organization_id
WHERE c.profile_id IS NULL
  AND e.id = c.exam_id
  AND p.created_at = c.created_at
  AND p.first_name = c.first_name
  AND p.last_name = c.last_name
  AND p.email IS NOT DISTINCT FROM c.email
  AND p.phone IS NOT DISTINCT FROM c.phone
  AND p.id = (
      SELECT p2.id FROM candidate_profiles p2
      WHERE p2.organization_id = e.organization_id
        AND p2.created_at = c.created_at
        AND p2.first_name = c.first_name
        AND p2.last_name = c.last_name
        AND p2.email IS NOT DISTINCT FROM c.email
        AND p2.phone IS NOT DISTINCT FROM c.phone
      ORDER BY p2.id LIMIT 1
  );

-- Deterministic backfill for any rows not matched by the multi-row insert.
DO $$
DECLARE row_candidate RECORD;
DECLARE profile_uuid UUID;
BEGIN
    FOR row_candidate IN SELECT c.id, c.exam_id, c.first_name, c.last_name, c.email, c.phone,
                                c.created_at, c.updated_at, e.organization_id, e.created_by
                         FROM candidates c JOIN exams e ON e.id = c.exam_id
                         WHERE c.profile_id IS NULL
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
ALTER TABLE candidates
    ADD CONSTRAINT fk_candidates_profile
    FOREIGN KEY (profile_id) REFERENCES candidate_profiles(id) ON DELETE RESTRICT;

CREATE INDEX IF NOT EXISTS ix_candidate_profiles_org_active
    ON candidate_profiles(organization_id, is_active);
CREATE INDEX IF NOT EXISTS ix_candidate_profiles_org_email
    ON candidate_profiles(organization_id, email);
CREATE INDEX IF NOT EXISTS ix_candidate_profiles_org_phone
    ON candidate_profiles(organization_id, phone);
CREATE INDEX IF NOT EXISTS ix_candidate_profiles_org_name
    ON candidate_profiles(organization_id, last_name, first_name);
CREATE INDEX IF NOT EXISTS ix_candidates_profile ON candidates(profile_id);
