-- Price book master data, Warehouse 1 (2026-12-06): storage measures (CFT, Sq Ft, Pallet). Local-only.
CREATE TABLE IF NOT EXISTS inventory.warehouse_resources (
    resource_id      serial PRIMARY KEY,
    code             text NOT NULL UNIQUE,      -- B08 ... (the price book's key)
    name             text NOT NULL,
    counted_in       text NOT NULL,             -- CFT, Sq Ft, pallets
    uses_temperature boolean NOT NULL DEFAULT true,
    durations        text[],                    -- price_lookups.code (kind duration): {P1,P2,P3}
    per_cft          numeric,                   -- CFT in one unit (to compare measures), when known
    rank             integer,
    note             text,
    is_active        boolean NOT NULL DEFAULT true,
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now()
);
