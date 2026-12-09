-- 032: versions of agreement lines. A change of rate, item or kind (contract <-> agreement) from a date closes the line in force
-- (to_date = the day before) and adds a new row from that date; the new row's prev_line_id points at the one it replaced.
-- All versions of a line share its number's digits (line_no): C86 -> A86 when a contract becomes a rate agreement. Old versions
-- stay in the table because billing transactions point at the exact version they were priced on.
ALTER TABLE inventory.transport_agreement_lines
    ADD COLUMN IF NOT EXISTS prev_line_id integer REFERENCES inventory.transport_agreement_lines (line_id),
    ADD COLUMN IF NOT EXISTS line_no integer GENERATED ALWAYS AS (CAST(substring(agreement_no FROM '[0-9]+') AS integer)) STORED;
ALTER TABLE inventory.warehouse_agreement_lines
    ADD COLUMN IF NOT EXISTS prev_line_id integer REFERENCES inventory.warehouse_agreement_lines (line_id),
    ADD COLUMN IF NOT EXISTS line_no integer GENERATED ALWAYS AS (CAST(substring(agreement_no FROM '[0-9]+') AS integer)) STORED;

-- a number may repeat (one row per version), but not twice from the same date
ALTER TABLE inventory.transport_agreement_lines DROP CONSTRAINT IF EXISTS transport_agreement_lines_agreement_no_key;
ALTER TABLE inventory.warehouse_agreement_lines DROP CONSTRAINT IF EXISTS warehouse_agreement_lines_agreement_no_key;
CREATE UNIQUE INDEX IF NOT EXISTS transport_agreement_lines_no_from
    ON inventory.transport_agreement_lines (agreement_no, COALESCE(from_date, DATE '1900-01-01'));
CREATE UNIQUE INDEX IF NOT EXISTS warehouse_agreement_lines_no_from
    ON inventory.warehouse_agreement_lines (agreement_no, COALESCE(from_date, DATE '1900-01-01'));
CREATE INDEX IF NOT EXISTS transport_agreement_lines_line_no ON inventory.transport_agreement_lines (line_no);
CREATE INDEX IF NOT EXISTS warehouse_agreement_lines_line_no ON inventory.warehouse_agreement_lines (line_no);
