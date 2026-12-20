-- Undo 049 (the v2 quote tables were empty when it ran; rows added since are kept where the columns survive).
ALTER TABLE inventory.colo_trips DROP CONSTRAINT colo_trips_stage_check;
ALTER TABLE inventory.colo_trips ADD CONSTRAINT colo_trips_stage_check CHECK (stage IN ('Confirmed', 'Started', 'Ended', 'Billed', 'Lost'));
ALTER TABLE inventory.colo_trips ADD COLUMN extras_billed numeric(14, 2), ADD COLUMN bill_value numeric(14, 2), ADD COLUMN cost numeric(14, 2),
                                 ADD COLUMN margin numeric(14, 2), ADD COLUMN invoice_no text, ADD COLUMN billed_date date,
                                 ADD COLUMN billing_note text;

CREATE TABLE inventory.transport_rate_decisions (
    decision_id serial PRIMARY KEY, trip_id integer NOT NULL REFERENCES inventory.colo_trips (trip_id), quoted_rate numeric(14, 2),
    vendor_rate numeric(14, 2), gap_pct numeric(8, 2), limit_pct numeric(8, 2), decision text NOT NULL, decided_by text,
    decided_at timestamptz NOT NULL DEFAULT now(), note text);
DROP TABLE inventory.approvals;

ALTER SEQUENCE inventory.quote_versions_history_id_seq RENAME TO transport_quote_history_history_id_seq;
ALTER TABLE inventory.quote_versions RENAME TO transport_quote_history;
ALTER TABLE inventory.quote_lines DROP COLUMN floor_rate;
ALTER SEQUENCE inventory.quote_lines_line_id_seq RENAME TO transport_quote_lines_line_id_seq;
ALTER TABLE inventory.quote_lines RENAME TO transport_quote_lines;
ALTER TABLE inventory.quotes DROP COLUMN approval_reason, DROP COLUMN approval, DROP COLUMN category_code;
ALTER TABLE inventory.quotes RENAME COLUMN party_id TO brand_id;
ALTER SEQUENCE inventory.quotes_quote_id_seq RENAME TO transport_quotes_quote_id_seq;
ALTER TABLE inventory.quotes RENAME TO transport_quotes;
