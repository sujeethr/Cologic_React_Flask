-- 036: what was actually billed to customers before billing moved into CoLo (October 2026 bills), kept as a reference to reconcile
-- CoLo's transactions against. Not invoices: CoLo's own invoices will have their own tables. Loaded by backend/tools/load_billed_reference.py.
CREATE TABLE IF NOT EXISTS inventory.billed_reference (
    ref_id        serial PRIMARY KEY,
    brand_id      integer NOT NULL,
    city_id       integer,
    period_month  date NOT NULL,                 -- the billed month (1st)
    period_label  text,                          -- '1–10', '11–20', '21–30' for 10-day bills, else empty (whole month)
    bill_date     date,                          -- a dated item (train consignment, trip)
    bill_name     text,                          -- the bill as headed (e.g. 'DesiFarms (1st - 10th Bill)')
    line_key      text,                          -- the form's bill line (L012) or the detail row's own key
    parent_key    text,                          -- an add-on / extra under a line
    level         text NOT NULL DEFAULT 'summary' CHECK (level IN ('summary', 'detail')),
    in_total      boolean NOT NULL DEFAULT true, -- counted in the billed total (false: a detail of a summary line, or replaced by detail)
    category      text,                          -- T transport, WH storage, TR train, ...
    service       text,
    resource      text,                          -- price book base (B02 ...) / vehicle
    temperature   text,
    duration      text,                          -- P1 month / P4 trip
    addons        text[],
    qty           numeric,
    amount        numeric NOT NULL,              -- billed (net)
    gross         numeric,                       -- the bill's gross where it differs
    source        text NOT NULL,                 -- 'price book form' or the bill file
    note          text,
    loaded_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS billed_reference_brand_month ON inventory.billed_reference (brand_id, period_month);

-- billed vs CoLo per brand and month (CoLo = transport + storage transactions not cancelled)
CREATE OR REPLACE VIEW inventory.billed_vs_colo AS
WITH billed AS (
    SELECT brand_id, period_month, sum(amount) AS billed FROM inventory.billed_reference WHERE in_total GROUP BY 1, 2
), colo AS (
    SELECT brand_id, period_month, sum(amount) AS colo FROM (
        SELECT brand_id, period_month, amount FROM inventory.transport_txns WHERE status <> 'cancelled'
        UNION ALL SELECT brand_id, period_month, amount FROM inventory.storage_txns WHERE status <> 'cancelled') t
    GROUP BY 1, 2
)
SELECT COALESCE(b.brand_id, c.brand_id) AS brand_id, br.brand_name, br.customer_code, COALESCE(b.period_month, c.period_month) AS period_month,
       COALESCE(b.billed, 0) AS billed, COALESCE(c.colo, 0) AS colo, COALESCE(c.colo, 0) - COALESCE(b.billed, 0) AS colo_minus_billed
FROM billed b FULL JOIN colo c ON c.brand_id = b.brand_id AND c.period_month = b.period_month
JOIN inventory.brands br ON br.brand_id = COALESCE(b.brand_id, c.brand_id);
