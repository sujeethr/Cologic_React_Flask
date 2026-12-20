-- 044: usage, the core of contracting v2 (docs/contracting_model_v2.md "Usage — the core").
-- One row per thing used: a trip (main) and its extras (add-on rows under it). Built from the operations record by
-- backend/services/usage.py (never typed in, apart from source 'manual'); a source's draft rows are rebuilt whenever it changes.
-- Contract coverage (the first min_qty of a line in a month is included) is worked out at invoice time, not here.
-- Undo: migrations/044_v2_usage_down.sql

CREATE TABLE inventory.usage (
    usage_id        serial PRIMARY KEY,
    usage_date      date NOT NULL,
    category_code   text NOT NULL REFERENCES inventory.service_categories,
    party_id        integer NOT NULL REFERENCES inventory.parties,             -- the customer
    item_id         integer REFERENCES inventory.items,                        -- empty = an extra the sheet did not name
    description     text,                                                      -- route, or the extra as written
    qty             numeric(12,2),
    unit            text,
    parent_usage_id integer REFERENCES inventory.usage ON DELETE CASCADE,      -- an add-on under its main usage
    source_type     text NOT NULL CHECK (source_type IN ('trip', 'trip_charge', 'sheet_row', 'manual')),
    source_id       integer,                                                   -- colo_trips.trip_id / transport_trip_charges.charge_id
    trip_id         integer REFERENCES inventory.colo_trips ON DELETE CASCADE,  -- the trip it belongs to (all trip sources)
    sell_line_id    integer REFERENCES inventory.agreement_lines ON DELETE SET NULL,
    quote_line_id   integer REFERENCES inventory.transport_quote_lines ON DELETE SET NULL,
    sell_rate       numeric(14,2),
    sell_amount     numeric(14,2),                                             -- empty = not priced yet
    rate_source     text CHECK (rate_source IN ('agreement', 'quote', 'rate_card', 'sheet', 'actuals', 'manual', 'none')),
    book_amount     numeric(14,2),                                             -- what the agreement / Rate Card would charge
    book_note       text,
    vendor_id       integer REFERENCES inventory.parties,
    vehicleid       text,
    buy_rate        numeric(14,2),
    buy_amount      numeric(14,2),                                             -- our cost (vendor rate, toll / labour paid)
    buy_line_id     integer REFERENCES inventory.agreement_lines ON DELETE SET NULL,   -- vendor agreement (buy side, later)
    invoice_line_id integer,                                                   -- invoices (step 4)
    vendor_bill_line_id integer,                                               -- vendor bills (step 5)
    status          text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'confirmed', 'cancelled')),
    note            text,
    created_by      text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX usage_trip ON inventory.usage (trip_id);
CREATE INDEX usage_party_date ON inventory.usage (party_id, usage_date);
CREATE INDEX usage_parent ON inventory.usage (parent_usage_id);
COMMENT ON TABLE inventory.usage IS 'v2 usage (044): what each customer used, priced; built from trips by services/usage.py';

GRANT SELECT ON inventory.usage TO cologic_assistant_ro;
