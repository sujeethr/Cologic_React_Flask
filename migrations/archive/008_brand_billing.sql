-- Price book master data, table 4 (2026-12-06): brands are the billing customers. Local-only columns (Catch-up / Replay only
-- write the columns live has, so these survive). New customers not in live yet are new brands (next id after the highest).
ALTER TABLE inventory.brands ADD COLUMN IF NOT EXISTS customer_code    text;   -- C01 ... (the price book's key)
ALTER TABLE inventory.brands ADD COLUMN IF NOT EXISTS billing_gstin    text;   -- live's gstno is overwritten by Catch-up
ALTER TABLE inventory.brands ADD COLUMN IF NOT EXISTS billing_accounts text[]; -- sub-accounts billed separately (Go Zero: Mumbai B2C, B2B ...)
CREATE UNIQUE INDEX IF NOT EXISTS brands_customer_code_key ON inventory.brands (customer_code) WHERE customer_code IS NOT NULL;
