-- 033: a transaction line used against a contract's month. The seeded contract line (committed qty x rate, rate_source 'contract')
-- is the allowance and its cost is fixed; each trip / service stays its own line and points at it:
--   covered_by_line_id = the seeded contract line it is charged against, covered_qty = how much of the allowance it uses.
--   Covered in full: amount 0, rate_source 'included'. Beyond the allowance: charged at the contract rate, rate_source 'overage'.
-- Used = sum(covered_qty) of the lines pointing at a contract line (nothing is added to the seeded transaction).
-- invoice_id: the invoice that bills the line (invoices are not built yet; filled when they are), so nothing is billed twice.
ALTER TABLE inventory.transport_txn_lines
    ADD COLUMN IF NOT EXISTS covered_by_line_id integer REFERENCES inventory.transport_txn_lines (line_id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS covered_qty numeric(14,3),
    ADD COLUMN IF NOT EXISTS invoice_id integer;
ALTER TABLE inventory.storage_txn_lines
    ADD COLUMN IF NOT EXISTS covered_by_line_id integer REFERENCES inventory.storage_txn_lines (line_id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS covered_qty numeric(14,3),
    ADD COLUMN IF NOT EXISTS invoice_id integer;
CREATE INDEX IF NOT EXISTS transport_txn_lines_cover_idx ON inventory.transport_txn_lines (covered_by_line_id);
CREATE INDEX IF NOT EXISTS storage_txn_lines_cover_idx ON inventory.storage_txn_lines (covered_by_line_id);

ALTER TABLE inventory.transport_txn_lines DROP CONSTRAINT IF EXISTS transport_txn_lines_rate_source_check;
ALTER TABLE inventory.transport_txn_lines ADD CONSTRAINT transport_txn_lines_rate_source_check CHECK (rate_source IN
    ('agreement', 'city_card', 'truck_rate', 'actuals', 'contract', 'quote', 'manual', 'included', 'overage'));
ALTER TABLE inventory.storage_txn_lines DROP CONSTRAINT IF EXISTS storage_txn_lines_rate_source_check;
ALTER TABLE inventory.storage_txn_lines ADD CONSTRAINT storage_txn_lines_rate_source_check CHECK (rate_source IN
    ('agreement', 'city_card', 'actuals', 'contract', 'manual', 'included', 'overage'));
