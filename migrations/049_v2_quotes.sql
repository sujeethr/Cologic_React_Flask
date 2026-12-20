-- 049: quotes on contracting v2 (docs/contracting_model_v2.md "Adhoc", 2026-12-20).
-- The Trip Board's quote tables become the v2 ones (all empty: dev data): transport_quotes -> quotes (party_id, category, approval),
-- transport_quote_lines -> quote_lines (+ floor_rate), transport_quote_history -> quote_versions; a generic approvals log replaces
-- transport_rate_decisions (quote below the Rate Card floor; vendor rate above the quote). Trip Board trips are billed through usage
-- and invoices, so the trip's own bill columns go (bill value / cost / margin / invoice no. are now worked out from usage and issued
-- invoices) and the stage 'Billed' with them (a trip is billed once its usage is on an issued invoice).
-- Undo: migrations/049_v2_quotes_down.sql, or db_backups/cologictest_before_v2_quotes_step_20261220.dump.

ALTER TABLE inventory.transport_quotes RENAME TO quotes;
ALTER SEQUENCE inventory.transport_quotes_quote_id_seq RENAME TO quotes_quote_id_seq;
ALTER TABLE inventory.quotes RENAME COLUMN brand_id TO party_id;
ALTER TABLE inventory.quotes
    ADD COLUMN category_code text NOT NULL DEFAULT 'T' REFERENCES inventory.service_categories (category_code),
    ADD COLUMN approval text CHECK (approval IN ('Pending', 'Approved', 'Refused')),   -- NULL = not needed
    ADD COLUMN approval_reason text;
COMMENT ON COLUMN inventory.quotes.approval IS 'NULL = no line below the Rate Card floor; Pending / Refused block Send and Confirm';

ALTER TABLE inventory.transport_quote_lines RENAME TO quote_lines;
ALTER SEQUENCE inventory.transport_quote_lines_line_id_seq RENAME TO quote_lines_line_id_seq;
ALTER TABLE inventory.quote_lines ADD COLUMN floor_rate numeric(14, 2);
COMMENT ON COLUMN inventory.quote_lines.floor_rate IS 'Rate Card floor for the item in the pickup city (x km for per-km items) when the quote was saved';

ALTER TABLE inventory.transport_quote_history RENAME TO quote_versions;
ALTER SEQUENCE inventory.transport_quote_history_history_id_seq RENAME TO quote_versions_history_id_seq;

CREATE TABLE inventory.approvals (
    approval_id   serial PRIMARY KEY,
    object_type   text NOT NULL CHECK (object_type IN ('quote', 'trip_vendor_rate', 'usage', 'credit_note')),
    object_id     integer NOT NULL,
    reason        text NOT NULL,                         -- why it needs approval
    details       jsonb,                                 -- the figures (quoted, floor, vendor rate, gap %, limit %)
    requested_by  text,
    requested_at  timestamptz NOT NULL DEFAULT now(),
    status        text NOT NULL DEFAULT 'Pending'
                  CHECK (status IN ('Pending', 'Approved', 'Refused', 'Renegotiate', 'Dropped', 'Withdrawn')),
    decided_by    text,
    decided_at    timestamptz,
    note          text
);
CREATE INDEX approvals_object ON inventory.approvals (object_type, object_id);
CREATE UNIQUE INDEX approvals_one_pending ON inventory.approvals (object_type, object_id) WHERE status = 'Pending';
COMMENT ON TABLE inventory.approvals IS 'Generic approval log (v2): quote below floor, vendor rate above the quote, later manual usage / credit notes';

DROP TABLE inventory.transport_rate_decisions;

ALTER TABLE inventory.colo_trips DROP COLUMN extras_billed, DROP COLUMN bill_value, DROP COLUMN cost, DROP COLUMN margin,
                                 DROP COLUMN invoice_no, DROP COLUMN billed_date, DROP COLUMN billing_note;
DO $$
DECLARE c text;
BEGIN
    SELECT conname INTO c FROM pg_constraint
     WHERE conrelid = 'inventory.colo_trips'::regclass AND contype = 'c' AND pg_get_constraintdef(oid) LIKE '%stage = ANY%';
    EXECUTE format('ALTER TABLE inventory.colo_trips DROP CONSTRAINT %I', c);
END $$;
ALTER TABLE inventory.colo_trips ADD CONSTRAINT colo_trips_stage_check CHECK (stage IN ('Confirmed', 'Started', 'Ended', 'Lost'));
