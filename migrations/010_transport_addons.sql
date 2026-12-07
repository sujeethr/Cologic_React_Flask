-- Price book master data, Transport 2 (2026-12-06): transport add-ons, incl. the common ones (Inward, Outward, Mathadi), which
-- are also listed in warehouse_addons under the same code; on a transport agreement they are per trip at actuals. Local-only.
CREATE TABLE IF NOT EXISTS inventory.transport_addons (
    addon_id       serial PRIMARY KEY,
    code           text NOT NULL UNIQUE,      -- A01 ... (the price book's key)
    name           text NOT NULL,
    unit           text,                      -- drops, persons, km, hours, trips; empty = at actuals
    pricing_type   text NOT NULL CHECK (pricing_type IN ('rate', 'market')),   -- market = billed at actuals
    own_line       boolean NOT NULL DEFAULT true,     -- shown as its own invoice line
    needs_contract boolean NOT NULL DEFAULT false,    -- only on a contract (pre-booked)
    only_duration  text REFERENCES inventory.price_lookups (code),   -- e.g. P1: only with a monthly line
    is_common      boolean NOT NULL DEFAULT false,    -- also a warehouse add-on
    note           text,
    is_active      boolean NOT NULL DEFAULT true,
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now()
);
