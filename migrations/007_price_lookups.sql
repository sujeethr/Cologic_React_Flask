-- Price book master data, table 3 (2026-12-06): the small code lists the transport and warehouse models point to.
-- One table instead of five: temperatures, durations, services, included km, included hours. Local-only.
CREATE TABLE IF NOT EXISTS inventory.price_lookups (
    lookup_id      serial PRIMARY KEY,
    kind           text NOT NULL CHECK (kind IN ('temperature', 'duration', 'service', 'included_km', 'included_hours')),
    code           text NOT NULL UNIQUE,          -- TA, P1, intra, KM01, HR02 ... (the form's keys)
    name           text NOT NULL,
    value          numeric,                       -- included km / hours; empty = not applicable / set per trip
    per            text CHECK (per IN ('day', 'month')),
    applies_to     text[],                        -- servicecategories.code: {T}, {WH}, {T,WH}; empty = all
    needs_contract boolean NOT NULL DEFAULT false,   -- duration only booked under a contract (Month)
    rank           integer,
    note           text,
    is_active      boolean NOT NULL DEFAULT true,
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS price_lookups_kind ON inventory.price_lookups (kind);
