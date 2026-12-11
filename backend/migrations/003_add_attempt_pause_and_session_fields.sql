-- EventType is a PostgreSQL native enum generated from the Python EventType enum.
ALTER TYPE eventtype ADD VALUE IF NOT EXISTS 'REENTERED';
ALTER TYPE eventtype ADD VALUE IF NOT EXISTS 'CONCURRENT_SESSION_BLOCKED';

-- New consolidated migration. 002 is already used by candidate-link token encryption.
ALTER TABLE attempts
    ADD COLUMN IF NOT EXISTS paused_at TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS active_session_id VARCHAR(64) NULL,
    ADD COLUMN IF NOT EXISTS session_seen_at TIMESTAMPTZ NULL;
