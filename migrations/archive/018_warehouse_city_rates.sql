-- Price book master data, Warehouse 4 (2026-12-06): the storage rate card per city, dated like transport_city_rates. A rate is a
-- storage rate (duration + measure + temperature) or an add-on rate. Go-live 2026-11-01. Local-only.
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE TABLE IF NOT EXISTS inventory.warehouse_city_rates (
    city_rate_id  serial PRIMARY KEY,
    rate_code     text NOT NULL,
    duration      text REFERENCES inventory.price_lookups (code),
    resource_code text REFERENCES inventory.warehouse_resources (code),
    temperature   text REFERENCES inventory.price_lookups (code),
    addon_code    text REFERENCES inventory.warehouse_addons (code),
    city_id       integer NOT NULL REFERENCES inventory.cities (city_id),
    amount        numeric NOT NULL,
    unit          text,                      -- per pallet per month, per box ...
    from_date     date NOT NULL,
    to_date       date,
    note          text,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    CHECK (to_date IS NULL OR to_date >= from_date),
    CHECK ((addon_code IS NULL) = (duration IS NOT NULL AND resource_code IS NOT NULL AND temperature IS NOT NULL)),
    EXCLUDE USING gist (rate_code WITH =, city_id WITH =, daterange(from_date, to_date, '[]') WITH &&)
);
CREATE INDEX IF NOT EXISTS warehouse_city_rates_city ON inventory.warehouse_city_rates (city_id, from_date);
