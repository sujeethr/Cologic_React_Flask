-- Price book master data, Transport 5 (2026-12-06): the transport rate card per city, dated. A rate is either a vehicle rate
-- (service + duration + resource + temperature) or an add-on rate (add-on, optionally per resource + temperature). A change later
-- closes the old row (to_date) and opens a new one; empty to_date = open-ended; overlaps are refused. Go-live: 2026-11-01. Local-only.
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE TABLE IF NOT EXISTS inventory.transport_city_rates (
    city_rate_id    serial PRIMARY KEY,
    rate_code       text NOT NULL,                                              -- R02 ... (one per rate, shared by its cities)
    service         text REFERENCES inventory.price_lookups (code),
    duration        text REFERENCES inventory.price_lookups (code),
    resource_code   text REFERENCES inventory.transport_resources (code),
    temperature     text REFERENCES inventory.price_lookups (code),
    addon_code      text REFERENCES inventory.transport_addons (code),
    city_id         integer NOT NULL REFERENCES inventory.cities (city_id),
    amount          numeric NOT NULL,
    unit            text,                                                       -- per trip, per km, per vehicle per month ...
    rate_basis      text NOT NULL CHECK (rate_basis IN ('unit', 'per_km')),     -- per_km: amount x the trip's km
    extra_km_rate   numeric,
    extra_hour_rate numeric,
    from_date       date NOT NULL,
    to_date         date,
    note            text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    CHECK (to_date IS NULL OR to_date >= from_date),
    CHECK ((addon_code IS NULL) = (service IS NOT NULL AND duration IS NOT NULL AND resource_code IS NOT NULL AND temperature IS NOT NULL)),
    EXCLUDE USING gist (rate_code WITH =, city_id WITH =, daterange(from_date, to_date, '[]') WITH &&)
);
CREATE INDEX IF NOT EXISTS transport_city_rates_city ON inventory.transport_city_rates (city_id, from_date);
