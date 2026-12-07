-- Price book master data, Warehouse 3 (2026-12-06): storage bundles = named duration + measure + temperature. Local-only.
CREATE TABLE IF NOT EXISTS inventory.warehouse_bundles (
    bundle_id  serial PRIMARY KEY,
    code       text NOT NULL UNIQUE,      -- WH-M-Pallet-F ...
    name       text NOT NULL,
    note       text,
    is_active  boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS inventory.warehouse_bundle_components (
    bundle_id     integer NOT NULL REFERENCES inventory.warehouse_bundles (bundle_id) ON DELETE CASCADE,
    component     text NOT NULL CHECK (component IN ('duration', 'resource', 'temperature')),
    lookup_code   text REFERENCES inventory.price_lookups (code),
    resource_code text REFERENCES inventory.warehouse_resources (code),
    PRIMARY KEY (bundle_id, component),
    CHECK ((component = 'resource') = (resource_code IS NOT NULL) AND (component = 'resource') = (lookup_code IS NULL))
);
