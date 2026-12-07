-- Price book master data, table 2 (2026-12-06): a stable code on service categories (T = transport, WH = warehousing).
-- Local-only column; the old categories without a code (inventory management, consumables, reimbursements) stay for the old items.
ALTER TABLE inventory.servicecategories ADD COLUMN IF NOT EXISTS code text;
CREATE UNIQUE INDEX IF NOT EXISTS servicecategories_code_key ON inventory.servicecategories (code) WHERE code IS NOT NULL;
