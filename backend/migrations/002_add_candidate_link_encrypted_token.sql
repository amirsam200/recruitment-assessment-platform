-- Store an encrypted copy of candidate invitation tokens so HR can retrieve
-- the same active invitation URL later. Existing rows are upgraded lazily on
-- the first authenticated HR retrieval because their original raw token is lost.
ALTER TABLE candidate_links
ADD COLUMN IF NOT EXISTS token_encrypted VARCHAR(512);
