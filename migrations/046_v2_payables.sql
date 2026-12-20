-- 046: buy side on contracting v2 (docs/contracting_model_v2.md §2 Payables, §5 step 5).
-- * Vendor agreements = agreements with side 'buy' (party = a vendor): codes VT### (transport) / VW### (warehousing); a line may name
--   the vehicle ID it hires (agreement_lines.vehicleid: a monthly hire for that vehicle covers its trips).
-- * usage.buy_source: where the cost came from: typed (sheet / Trip Board), agreement (vendor's rate line), included (vendor's
--   monthly hire / minimum covers it), overage (beyond a vendor's minimum), none (no cost found).
-- * vendor_bills + vendor_bill_lines: built by CoLo per vendor x billing period from usage and vendor agreements (draft -> approved
--   (number VB/26-27/0001) -> cancelled); the vendor's own bill number / date / amount are recorded against it, a difference flagged.
-- * payments (PV/26-27/0001) knocked off against approved bills (bill_allocations); views bill_balances, vendor_ledger.
-- * No TDS / GST yet (decided 2026-12-20): amounts are gross.
-- Undo: 046_v2_payables_down.sql.

ALTER TABLE inventory.agreement_lines ADD COLUMN vehicleid varchar REFERENCES inventory.vehicles (vehicleid) ON DELETE SET NULL;
COMMENT ON COLUMN inventory.agreement_lines.vehicleid IS 'buy side: the vehicle ID this line hires (a monthly hire covers its trips)';

ALTER TABLE inventory.usage ADD COLUMN buy_source text
    CHECK (buy_source IN ('typed', 'agreement', 'included', 'overage', 'none'));
UPDATE inventory.usage SET buy_source = 'typed' WHERE buy_amount IS NOT NULL;

ALTER TABLE inventory.number_series DROP CONSTRAINT number_series_doc_type_check;
ALTER TABLE inventory.number_series ADD CONSTRAINT number_series_doc_type_check
    CHECK (doc_type IN ('invoice', 'credit_note', 'receipt', 'vendor_bill', 'payment'));

INSERT INTO inventory.settings (setting_code, setting_value) VALUES ('VENDOR_DEFAULT_TERMS_DAYS', '15')
    ON CONFLICT (setting_code) DO NOTHING;

CREATE TABLE inventory.vendor_bills (
    bill_id            serial PRIMARY KEY,
    bill_no            text UNIQUE,                                   -- VB/26-27/0001, set when approved
    party_id           integer NOT NULL REFERENCES inventory.parties (party_id),   -- the vendor
    agreement_id       integer REFERENCES inventory.agreements (agreement_id),     -- NULL = trips without a vendor agreement
    city_id            integer REFERENCES inventory.cities (city_id),
    period_from        date NOT NULL,
    period_to          date NOT NULL,
    bill_date          date NOT NULL,
    due_date           date,
    total              numeric(14,2) NOT NULL DEFAULT 0,
    vendor_bill_no     text,                                          -- the vendor's own bill, when it comes
    vendor_bill_date   date,
    vendor_amount      numeric(14,2),                                 -- what the vendor claims (difference = vendor_amount - total)
    status             text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'approved', 'cancelled')),
    note               text,
    cancel_reason      text,
    created_by         text,
    approved_by        text,
    approved_at        timestamptz,
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now(),
    CHECK (period_to >= period_from)
);
CREATE INDEX vendor_bills_party ON inventory.vendor_bills (party_id, period_from);

CREATE TABLE inventory.vendor_bill_lines (
    line_id            serial PRIMARY KEY,
    bill_id            integer NOT NULL REFERENCES inventory.vendor_bills (bill_id) ON DELETE CASCADE,
    line_no            integer NOT NULL,
    kind               text NOT NULL CHECK (kind IN ('fee', 'included', 'overage', 'trip', 'extra', 'other')),
    item_id            integer REFERENCES inventory.items (item_id),
    agreement_line_id  integer REFERENCES inventory.agreement_lines (line_id) ON DELETE SET NULL,
    vehicleid          varchar,
    description        text NOT NULL,
    qty                numeric(12,2),
    unit               text,
    rate               numeric(12,2),
    amount             numeric(14,2) NOT NULL,
    UNIQUE (bill_id, line_no)
);

ALTER TABLE inventory.usage ADD CONSTRAINT usage_vendor_bill_line_fk
    FOREIGN KEY (vendor_bill_line_id) REFERENCES inventory.vendor_bill_lines (line_id) ON DELETE SET NULL;

CREATE TABLE inventory.payments (
    payment_id   serial PRIMARY KEY,
    payment_no   text NOT NULL UNIQUE,                                -- PV/26-27/0001
    party_id     integer NOT NULL REFERENCES inventory.parties (party_id),
    payment_date date NOT NULL,
    amount       numeric(14,2) NOT NULL CHECK (amount > 0),
    mode         text NOT NULL DEFAULT 'bank' CHECK (mode IN ('bank', 'upi', 'cheque', 'cash', 'other')),
    reference    text,
    note         text,
    status       text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'cancelled')),
    created_by   text,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE inventory.bill_allocations (
    allocation_id serial PRIMARY KEY,
    bill_id       integer NOT NULL REFERENCES inventory.vendor_bills (bill_id),
    payment_id    integer NOT NULL REFERENCES inventory.payments (payment_id),
    amount        numeric(14,2) NOT NULL CHECK (amount > 0),
    allocated_on  date NOT NULL DEFAULT CURRENT_DATE,
    created_by    text,
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE VIEW inventory.bill_balances AS
SELECT b.bill_id, b.party_id, b.bill_no, b.bill_date, b.due_date, b.total,
       COALESCE(s.paid, 0) AS paid, b.total - COALESCE(s.paid, 0) AS balance
  FROM inventory.vendor_bills b
  LEFT JOIN (SELECT a.bill_id, sum(a.amount) AS paid FROM inventory.bill_allocations a
               JOIN inventory.payments p ON p.payment_id = a.payment_id AND p.status = 'active' GROUP BY 1) s ON s.bill_id = b.bill_id
 WHERE b.status = 'approved';

-- credit = we owe the vendor (approved bill), debit = we paid; balance = what we still owe
CREATE VIEW inventory.vendor_ledger AS
WITH d AS (
    SELECT party_id, bill_date AS doc_date, 'bill'::text AS doc_type, bill_id AS doc_id, bill_no AS doc_no, due_date,
           0::numeric AS debit, total AS credit, vendor_bill_no AS ref
      FROM inventory.vendor_bills WHERE status = 'approved'
    UNION ALL
    SELECT party_id, payment_date, 'payment', payment_id, payment_no, NULL, amount, 0, reference
      FROM inventory.payments WHERE status = 'active')
SELECT d.*, sum(credit - debit) OVER (PARTITION BY party_id ORDER BY doc_date, doc_type <> 'bill', doc_id) AS balance FROM d;

DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cologic_assistant_ro') THEN
        GRANT SELECT ON inventory.vendor_bills, inventory.vendor_bill_lines, inventory.payments, inventory.bill_allocations,
                        inventory.bill_balances, inventory.vendor_ledger TO cologic_assistant_ro;
    END IF;
END $$;
