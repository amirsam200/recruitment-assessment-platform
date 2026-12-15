-- Add camera-presence monitoring events to the existing PostgreSQL enum.
ALTER TYPE eventtype ADD VALUE IF NOT EXISTS 'PERSON_NOT_DETECTED';
ALTER TYPE eventtype ADD VALUE IF NOT EXISTS 'PERSON_DETECTED';
