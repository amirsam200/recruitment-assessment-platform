-- Add optional image support to answer options.
-- Safe to execute on both existing and already-migrated databases.

ALTER TABLE options
ADD COLUMN IF NOT EXISTS image_url TEXT;