-- Store coordinates found by backend/geocode_stores.py (local-only; syncs never touch it).
-- Usable rows are copied into inventory.stores.latitude/longitude; Total Sync overwrites those
-- from live, so run `geocode_stores.py --apply` after a sync to copy them back.
CREATE TABLE IF NOT EXISTS inventory.store_geocodes (
    store_id           integer PRIMARY KEY,
    latitude           numeric(12, 8),
    longitude          numeric(12, 8),
    google_place_id    text,            -- geocoder place ids can exceed 255 chars
    source             varchar(20),     -- invoice | address | places | locality
    confidence         varchar(20) NOT NULL,  -- high | medium | low | out_of_city | failed
    query              text,            -- the text that was geocoded / searched
    location_type      varchar(30),     -- Google: ROOFTOP, RANGE_INTERPOLATED, GEOMETRIC_CENTER, APPROXIMATE, PLACE
    formatted_address  text,
    distance_city_km   numeric(8, 1),
    invoice_file_id    integer,         -- attachment the address was read from
    invoice_address    text,            -- what Gemini read (JSON)
    error              text,
    applied_latitude   numeric(12, 8),  -- what was last written into inventory.stores
    applied_longitude  numeric(12, 8),
    applied_at         timestamp,
    updated_at         timestamp NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS store_geocodes_confidence_idx ON inventory.store_geocodes (confidence);
ALTER TABLE inventory.store_geocodes ALTER COLUMN google_place_id TYPE text;
