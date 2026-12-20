-- Price book master data, Transport 4 (2026-12-06): bundles = named service + duration + vehicle + temperature. Included km /
-- hours are not part of a bundle (service_terms); add-ons never are (agreement lines). Local-only.
CREATE TABLE IF NOT EXISTS inventory.transport_bundles (
    bundle_id  serial PRIMARY KEY,
    code       text NOT NULL UNIQUE,      -- Intra-M-Ace-A ...
    name       text NOT NULL,
    note       text,
    is_active  boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
-- one row per component: the vehicle points to transport_resources, the rest to price_lookups
CREATE TABLE IF NOT EXISTS inventory.transport_bundle_components (
    bundle_id     integer NOT NULL REFERENCES inventory.transport_bundles (bundle_id) ON DELETE CASCADE,
    component     text NOT NULL CHECK (component IN ('service', 'duration', 'resource', 'temperature')),
    lookup_code   text REFERENCES inventory.price_lookups (code),
    resource_code text REFERENCES inventory.transport_resources (code),
    PRIMARY KEY (bundle_id, component),
    CHECK ((component = 'resource') = (resource_code IS NOT NULL) AND (component = 'resource') = (lookup_code IS NULL))
);
