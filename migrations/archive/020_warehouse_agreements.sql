-- Price book master data, Warehouse 6 (2026-12-06): customer agreements for storage. Local-only.
-- Header = customer (brand) x warehouse; line = a bundle, its components (a-la-carte) or an add-on under a main line (parent).
CREATE TABLE IF NOT EXISTS inventory.warehouse_agreements (
    agreement_id serial PRIMARY KEY,
    code         text NOT NULL UNIQUE,                                          -- WH001 ...
    brand_id     integer NOT NULL REFERENCES inventory.brands (brand_id),
    warehouse_id integer NOT NULL REFERENCES inventory.warehouses (warehouse_id),
    start_date   date,
    end_date     date,
    penalty      text,
    is_active    boolean NOT NULL DEFAULT true,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (brand_id, warehouse_id),
    CHECK (end_date IS NULL OR start_date IS NULL OR end_date >= start_date)
);

CREATE TABLE IF NOT EXISTS inventory.warehouse_agreement_lines (
    line_id           serial PRIMARY KEY,
    agreement_no      text NOT NULL UNIQUE,                                     -- C63, A65 ...
    agreement_id      integer NOT NULL REFERENCES inventory.warehouse_agreements (agreement_id),
    kind              text NOT NULL CHECK (kind IN ('contract', 'rate')),
    line_type         text NOT NULL CHECK (line_type IN ('bundle', 'a-la-carte', 'addon')),
    bundle_code       text REFERENCES inventory.warehouse_bundles (code),
    duration          text REFERENCES inventory.price_lookups (code),
    resource_code     text REFERENCES inventory.warehouse_resources (code),
    temperature       text REFERENCES inventory.price_lookups (code),
    addon_code        text REFERENCES inventory.warehouse_addons (code),
    per               text,                                                     -- add-on basis when it has several (per box / per pallet)
    parent_line_id    integer REFERENCES inventory.warehouse_agreement_lines (line_id),
    commit_qty        numeric,                                                  -- CFT / pallets / persons committed
    rate              numeric,
    billing_cycle     text NOT NULL CHECK (billing_cycle IN ('Monthly', 'Every 10 days', 'Weekly', 'Per trip')),
    discount_perc     numeric,
    discount_ref_rate numeric,
    note              text,
    is_active         boolean NOT NULL DEFAULT true,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    CHECK (line_type <> 'bundle' OR (bundle_code IS NOT NULL AND duration IS NULL AND resource_code IS NULL AND temperature IS NULL AND addon_code IS NULL)),
    CHECK (line_type <> 'a-la-carte' OR (bundle_code IS NULL AND duration IS NOT NULL AND resource_code IS NOT NULL AND temperature IS NOT NULL AND addon_code IS NULL)),
    CHECK (line_type <> 'addon' OR (addon_code IS NOT NULL AND parent_line_id IS NOT NULL AND bundle_code IS NULL AND resource_code IS NULL))
);
CREATE INDEX IF NOT EXISTS warehouse_agreement_lines_agreement ON inventory.warehouse_agreement_lines (agreement_id);
