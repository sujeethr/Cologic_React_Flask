-- 035: a brand's agreement book is confirmed (set-up done): from then on its changes from a date are versions (tracked), and main
-- lines can no longer be deleted. Before it, edits correct lines in place. Settings AGREEMENT_VERSIONING = 'on' still turns it on for all.
CREATE TABLE IF NOT EXISTS inventory.agreement_books (
    brand_id      integer PRIMARY KEY,
    confirmed_at  timestamptz NOT NULL DEFAULT now(),
    confirmed_by  text,
    note          text
);
