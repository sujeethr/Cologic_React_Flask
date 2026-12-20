-- Price book master data, Transport 3 (2026-12-06): included km / hours per service × duration. Bundles and a-la-carte agreement
-- lines take them from here; an agreement line may override them. Every column is a price_lookups code. Local-only.
CREATE TABLE IF NOT EXISTS inventory.service_terms (
    service_term_id serial PRIMARY KEY,
    service         text NOT NULL REFERENCES inventory.price_lookups (code),   -- intra / inter
    duration        text NOT NULL REFERENCES inventory.price_lookups (code),   -- P1 Month, P4 Trip
    incl_km         text NOT NULL REFERENCES inventory.price_lookups (code),   -- KM01 ...
    incl_hours      text NOT NULL REFERENCES inventory.price_lookups (code),   -- HR02, HRNA
    note            text,
    is_active       boolean NOT NULL DEFAULT true,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (service, duration)
);
