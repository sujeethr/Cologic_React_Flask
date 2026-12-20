-- Price book master data, Transport 1 (2026-12-06): vehicle sizes. Local-only.
CREATE TABLE IF NOT EXISTS inventory.transport_resources (
    resource_id      serial PRIMARY KEY,
    code             text NOT NULL UNIQUE,      -- B01 ... (the price book's key)
    name             text NOT NULL,             -- Tata Ace, 8 FT ...
    counted_in       text NOT NULL DEFAULT 'vehicles',
    uses_temperature boolean NOT NULL DEFAULT true,
    durations        text[],                    -- price_lookups.code (kind duration) it can be booked for: {P1,P4}
    payload_kg       numeric,
    inside           text,                      -- inside size, e.g. 7 x 4 x 5 ft
    per_km           numeric,                   -- standard ₹ per km (inter-city trips)
    per_hour         numeric,                   -- standard ₹ per extra hour
    rank             integer,
    note             text,
    is_active        boolean NOT NULL DEFAULT true,
    created_at       timestamptz NOT NULL DEFAULT now(),
    updated_at       timestamptz NOT NULL DEFAULT now()
);
