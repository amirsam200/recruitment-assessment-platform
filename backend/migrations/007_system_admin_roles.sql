-- Separate operations administration from content-blind technical support.
ALTER TABLE system_admins
    ADD COLUMN IF NOT EXISTS role VARCHAR(30) NOT NULL DEFAULT 'OPS_ADMIN';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'ck_system_admins_role'
          AND conrelid = 'system_admins'::regclass
    ) THEN
        ALTER TABLE system_admins
            ADD CONSTRAINT ck_system_admins_role
            CHECK (role IN ('OPS_ADMIN', 'TECH_SUPPORT'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS ix_system_admins_role_active
    ON system_admins(role, is_active);
