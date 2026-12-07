-- Price book master data, Transport 6 (2026-12-06): customer agreements for transport. Local-only.
-- Header = customer (brand) x warehouse (the city comes from the warehouse); start / end / cancellation penalty.
-- Line = one agreement (C = contract, A = rate agreement): a bundle, or its components (a-la-carte), or an add-on attached to a
-- main line of the same header (parent). Included km / hours come from service_terms unless the line overrides them.
CREATE TABLE IF NOT EXISTS inventory.transport_agreements (
    agreement_id serial PRIMARY KEY,
    code         text NOT NULL UNIQUE,                                          -- TH001 ...
    brand_id     integer NOT NULL REFERENCES inventory.brands (brand_id),
    warehouse_id integer NOT NULL REFERENCES inventory.warehouses (warehouse_id),
    start_date   date,
    end_date     date,
    penalty      text,                                                          -- cancellation penalty, as agreed
    is_active    boolean NOT NULL DEFAULT true,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (brand_id, warehouse_id),
    CHECK (end_date IS NULL OR start_date IS NULL OR end_date >= start_date)
);

CREATE TABLE IF NOT EXISTS inventory.transport_agreement_lines (
    line_id           serial PRIMARY KEY,
    agreement_no      text NOT NULL UNIQUE,                                     -- C153, A30 ...
    agreement_id      integer NOT NULL REFERENCES inventory.transport_agreements (agreement_id),
    kind              text NOT NULL CHECK (kind IN ('contract', 'rate')),
    line_type         text NOT NULL CHECK (line_type IN ('bundle', 'a-la-carte', 'addon')),
    bundle_code       text REFERENCES inventory.transport_bundles (code),
    service           text REFERENCES inventory.price_lookups (code),
    duration          text REFERENCES inventory.price_lookups (code),
    resource_code     text REFERENCES inventory.transport_resources (code),
    temperature       text REFERENCES inventory.price_lookups (code),
    addon_code        text REFERENCES inventory.transport_addons (code),
    parent_line_id    integer REFERENCES inventory.transport_agreement_lines (line_id),
    commit_qty        numeric,                                                  -- vehicles / trips / persons / km committed
    rate              numeric,                                                  -- agreed rate
    trip_km           numeric,                                                  -- inter-city: estimated km a trip
    from_city         text,                                                     -- inter-city trips: places, not only Cologic cities
    to_city           text,
    incl_km           text REFERENCES inventory.price_lookups (code),           -- override of service_terms (agreed exception)
    incl_hours        text REFERENCES inventory.price_lookups (code),
    billing_cycle     text NOT NULL CHECK (billing_cycle IN ('Monthly', 'Every 10 days', 'Weekly', 'Per trip')),
    discount_perc     numeric,                                                  -- vs the city rate when agreed (negative = below the card)
    discount_ref_rate numeric,                                                  -- the city rate it was compared with
    note              text,
    is_active         boolean NOT NULL DEFAULT true,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    CHECK (line_type <> 'bundle' OR (bundle_code IS NOT NULL AND service IS NULL AND duration IS NULL AND resource_code IS NULL AND temperature IS NULL AND addon_code IS NULL)),
    CHECK (line_type <> 'a-la-carte' OR (bundle_code IS NULL AND service IS NOT NULL AND duration IS NOT NULL AND resource_code IS NOT NULL AND temperature IS NOT NULL AND addon_code IS NULL)),
    CHECK (line_type <> 'addon' OR (addon_code IS NOT NULL AND parent_line_id IS NOT NULL AND bundle_code IS NULL AND resource_code IS NULL))
);
CREATE INDEX IF NOT EXISTS transport_agreement_lines_agreement ON inventory.transport_agreement_lines (agreement_id);
