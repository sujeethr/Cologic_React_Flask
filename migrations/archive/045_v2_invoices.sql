-- 045: invoices and receivables on contracting v2 (docs/contracting_model_v2.md "Billing and receivables").
-- Decided 2026-12-20: GST per item (SAC / HSN + rate on items; 18% everywhere as November's bills), CGST + SGST when the customer's
-- state = the billing GSTIN's state, else IGST; total rounded to the rupee. Numbers per financial year: CL/26-27/0001 (invoices),
-- CN/26-27/0001 (credit notes), RC/26-27/0001 (receipts). One invoice per customer x category x billing period (agreement cycle:
-- monthly or 10-day thirds; ad-hoc usage on a monthly invoice). Built by backend/services/invoicing.py.
-- Undo: migrations/045_v2_invoices_down.sql

-- GST on items, as November 2026's bills
UPDATE inventory.items SET gst_rate = 18, hsn_sac = CASE
    WHEN code IN ('T-A07', 'T-A08', 'T-A10', 'T-A17', 'WH-A10') THEN '998519'                      -- labour / manpower
    WHEN category_code = 'TR' THEN '996512'                                                            -- train
    WHEN category_code = 'WH' AND kind = 'main' THEN '996721'                                         -- cold storage
    WHEN category_code = 'WH' AND code = 'WH-A13' THEN '998519'                                       -- inventory management (manpower)
    WHEN category_code = 'C' THEN '28112110'                                                           -- dry ice
    ELSE '996511' END                                                                                  -- road transport, inward / outward
 WHERE hsn_sac IS NULL AND gst_rate IS NULL;

-- the company that bills (a warehouse's own GSTIN wins; blank = the state is taken from the warehouse's city)
INSERT INTO inventory.settings (setting_code, setting_value) VALUES
    ('COMPANY_LEGAL_NAME', ''), ('COMPANY_GSTIN', ''), ('COMPANY_ADDRESS', ''), ('COMPANY_PAN', ''),
    ('INVOICE_DEFAULT_TERMS_DAYS', '30'), ('INVOICE_BANK_DETAILS', '')
ON CONFLICT DO NOTHING;

CREATE TABLE inventory.number_series (
    doc_type text NOT NULL CHECK (doc_type IN ('invoice', 'credit_note', 'receipt')),
    fy       text NOT NULL,                                  -- '26-27'
    last_no  integer NOT NULL DEFAULT 0,
    PRIMARY KEY (doc_type, fy)
);

CREATE TABLE inventory.invoices (
    invoice_id      serial PRIMARY KEY,
    invoice_no      text UNIQUE,                             -- given when issued
    party_id        integer NOT NULL REFERENCES inventory.parties,
    category_code   text NOT NULL REFERENCES inventory.service_categories,
    agreement_id    integer REFERENCES inventory.agreements, -- empty = ad-hoc usage only
    warehouse_id    integer REFERENCES inventory.warehouses,
    period_from     date NOT NULL,
    period_to       date NOT NULL,
    invoice_date    date NOT NULL,
    due_date        date,
    supplier_gstin  text,
    supplier_state  text,                                    -- GST state code we bill from
    customer_gstin  text,
    place_of_supply text,                                    -- the customer's state code
    taxable         numeric(14,2) NOT NULL DEFAULT 0,
    cgst            numeric(14,2) NOT NULL DEFAULT 0,
    sgst            numeric(14,2) NOT NULL DEFAULT 0,
    igst            numeric(14,2) NOT NULL DEFAULT 0,
    round_off       numeric(6,2) NOT NULL DEFAULT 0,
    total           numeric(14,2) NOT NULL DEFAULT 0,
    status          text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'issued', 'cancelled')),
    note            text,
    cancel_reason   text,
    created_by      text,
    issued_by       text,
    issued_at       timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    CHECK (period_to >= period_from)
);
CREATE INDEX invoices_party ON inventory.invoices (party_id, invoice_date);

CREATE TABLE inventory.invoice_lines (
    line_id           serial PRIMARY KEY,
    invoice_id        integer NOT NULL REFERENCES inventory.invoices ON DELETE CASCADE,
    line_no           integer NOT NULL,
    kind              text NOT NULL CHECK (kind IN ('fee', 'included', 'overage', 'usage', 'addon', 'other')),
    item_id           integer REFERENCES inventory.items,
    agreement_line_id integer REFERENCES inventory.agreement_lines ON DELETE SET NULL,
    description       text NOT NULL,
    qty               numeric(12,2),
    unit              text,
    rate              numeric(14,2),
    amount            numeric(14,2) NOT NULL DEFAULT 0,       -- taxable value
    hsn_sac           text,
    gst_rate          numeric(5,2) NOT NULL DEFAULT 0,
    tax_amount        numeric(14,2) NOT NULL DEFAULT 0,
    UNIQUE (invoice_id, line_no)
);
ALTER TABLE inventory.usage ADD CONSTRAINT usage_invoice_line_fk FOREIGN KEY (invoice_line_id)
    REFERENCES inventory.invoice_lines (line_id) ON DELETE SET NULL;

CREATE TABLE inventory.receipts (
    receipt_id   serial PRIMARY KEY,
    receipt_no   text NOT NULL UNIQUE,
    party_id     integer NOT NULL REFERENCES inventory.parties,
    receipt_date date NOT NULL,
    amount       numeric(14,2) NOT NULL CHECK (amount >= 0),  -- money received
    tds_amount   numeric(14,2) NOT NULL DEFAULT 0 CHECK (tds_amount >= 0),   -- tax the customer deducted (counts as paid)
    mode         text NOT NULL DEFAULT 'bank' CHECK (mode IN ('bank', 'upi', 'cheque', 'cash', 'other')),
    reference    text,
    note         text,
    status       text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'cancelled')),
    created_by   text,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    CHECK (amount + tds_amount > 0)
);

CREATE TABLE inventory.credit_notes (
    credit_note_id serial PRIMARY KEY,
    cn_no          text UNIQUE,
    party_id       integer NOT NULL REFERENCES inventory.parties,
    invoice_id     integer NOT NULL REFERENCES inventory.invoices,
    cn_date        date NOT NULL,
    reason         text NOT NULL,
    taxable        numeric(14,2) NOT NULL DEFAULT 0,
    cgst           numeric(14,2) NOT NULL DEFAULT 0,
    sgst           numeric(14,2) NOT NULL DEFAULT 0,
    igst           numeric(14,2) NOT NULL DEFAULT 0,
    round_off      numeric(6,2) NOT NULL DEFAULT 0,
    total          numeric(14,2) NOT NULL DEFAULT 0,
    status         text NOT NULL DEFAULT 'issued' CHECK (status IN ('issued', 'cancelled')),
    created_by     text,
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE inventory.credit_note_lines (
    line_id        serial PRIMARY KEY,
    credit_note_id integer NOT NULL REFERENCES inventory.credit_notes ON DELETE CASCADE,
    invoice_line_id integer REFERENCES inventory.invoice_lines,
    description    text NOT NULL,
    amount         numeric(14,2) NOT NULL CHECK (amount > 0),
    hsn_sac        text,
    gst_rate       numeric(5,2) NOT NULL DEFAULT 0,
    tax_amount     numeric(14,2) NOT NULL DEFAULT 0
);

-- knock-off: a receipt or a credit note against an invoice
CREATE TABLE inventory.invoice_allocations (
    allocation_id  serial PRIMARY KEY,
    invoice_id     integer NOT NULL REFERENCES inventory.invoices,
    receipt_id     integer REFERENCES inventory.receipts ON DELETE CASCADE,
    credit_note_id integer REFERENCES inventory.credit_notes ON DELETE CASCADE,
    amount         numeric(14,2) NOT NULL CHECK (amount > 0),
    allocated_on   date NOT NULL DEFAULT CURRENT_DATE,
    created_by     text,
    created_at     timestamptz NOT NULL DEFAULT now(),
    CHECK ((receipt_id IS NULL) <> (credit_note_id IS NULL))
);
CREATE INDEX invoice_allocations_invoice ON inventory.invoice_allocations (invoice_id);

-- what is still owed on each issued invoice
CREATE VIEW inventory.invoice_balances AS
SELECT i.invoice_id, i.party_id, i.total,
       COALESCE((SELECT sum(a.amount) FROM inventory.invoice_allocations a
                  LEFT JOIN inventory.receipts r ON r.receipt_id = a.receipt_id
                  LEFT JOIN inventory.credit_notes c ON c.credit_note_id = a.credit_note_id
                 WHERE a.invoice_id = i.invoice_id AND COALESCE(r.status, c.status) <> 'cancelled'), 0) AS settled,
       i.total - COALESCE((SELECT sum(a.amount) FROM inventory.invoice_allocations a
                  LEFT JOIN inventory.receipts r ON r.receipt_id = a.receipt_id
                  LEFT JOIN inventory.credit_notes c ON c.credit_note_id = a.credit_note_id
                 WHERE a.invoice_id = i.invoice_id AND COALESCE(r.status, c.status) <> 'cancelled'), 0) AS balance
  FROM inventory.invoices i WHERE i.status = 'issued';

-- the customer's account: invoices (debit), receipts and credit notes (credit) in date order, running balance
CREATE VIEW inventory.customer_ledger AS
WITH e AS (
    SELECT party_id, invoice_date AS doc_date, 'invoice' AS doc_type, invoice_id AS doc_id, invoice_no AS doc_no, total AS debit,
           0::numeric AS credit, due_date FROM inventory.invoices WHERE status = 'issued'
    UNION ALL
    SELECT party_id, receipt_date, 'receipt', receipt_id, receipt_no, 0, amount + tds_amount, NULL FROM inventory.receipts WHERE status = 'active'
    UNION ALL
    SELECT party_id, cn_date, 'credit_note', credit_note_id, cn_no, 0, total, NULL FROM inventory.credit_notes WHERE status = 'issued')
SELECT e.*, sum(debit - credit) OVER (PARTITION BY party_id ORDER BY doc_date, doc_type <> 'invoice', doc_id
                                      ROWS UNBOUNDED PRECEDING) AS balance
  FROM e;

GRANT SELECT ON inventory.invoices, inventory.invoice_lines, inventory.receipts, inventory.credit_notes, inventory.credit_note_lines,
                inventory.invoice_allocations, inventory.invoice_balances, inventory.customer_ledger, inventory.number_series
   TO cologic_assistant_ro;
