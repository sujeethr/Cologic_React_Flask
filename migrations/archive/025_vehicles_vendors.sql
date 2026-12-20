-- Vehicles, registrations and vendors (2026-12-07; docs/vehicle_schema.md). Local-only tables and columns.
-- vehicles (live's inventory.vehicles) = the stable vehicle ID trips point at, with a name the team uses;
-- registrations = the physical trucks; vehicle_regn_periods = which truck a vehicle ID had when (the only dated table).

CREATE TABLE IF NOT EXISTS inventory.vendors (
    vendor_id        serial PRIMARY KEY,
    vendor_code      text NOT NULL UNIQUE,                     -- V000 Cologic (own), V001 ...
    name             text NOT NULL,
    kind             text NOT NULL DEFAULT 'transporter' CHECK (kind IN ('own', 'transporter', 'individual')),
    registered       boolean NOT NULL DEFAULT true,            -- false: no GSTIN (e.g. owner-driver)
    gstin            text,
    pan              text,
    contact_name     text,
    phone            text,
    city_id          integer REFERENCES inventory.cities (city_id),
    gps_portal       text,                                     -- the vendor's GPS portal (URL / provider)
    gps_login        text,
    gps_password_enc text,                                     -- encrypted with the app's secret key (admin_api)
    active           boolean NOT NULL DEFAULT true,
    created_at       timestamptz NOT NULL DEFAULT now()
);
INSERT INTO inventory.vendors (vendor_code, name, kind, registered)
VALUES ('V000', 'Cologic (own)', 'own', true) ON CONFLICT (vendor_code) DO NOTHING;

CREATE TABLE IF NOT EXISTS inventory.registrations (
    regn_no          text PRIMARY KEY,                         -- MH48CB3164 (upper case, no spaces)
    owner_vendor_id  integer NOT NULL REFERENCES inventory.vendors (vendor_id),
    size             text REFERENCES inventory.transport_resources (code),   -- B02 8 FT ... (Price Book sizes)
    temperature      text REFERENCES inventory.price_lookups (code),         -- TF / TC / TA
    make             text,
    model            text,
    gps_device_id    text,
    active           boolean NOT NULL DEFAULT true,
    created_at       timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE inventory.vehicles ADD COLUMN IF NOT EXISTS vehicle_name      text;
ALTER TABLE inventory.vehicles ADD COLUMN IF NOT EXISTS use_type          text CHECK (use_type IN ('dedicated', 'pool', 'ad-hoc'));
ALTER TABLE inventory.vehicles ADD COLUMN IF NOT EXISTS brand_id          integer REFERENCES inventory.brands (brand_id);
ALTER TABLE inventory.vehicles ADD COLUMN IF NOT EXISTS agreement_line_id integer REFERENCES inventory.transport_agreement_lines (line_id);
ALTER TABLE inventory.vehicles ADD COLUMN IF NOT EXISTS active            boolean NOT NULL DEFAULT true;
ALTER TABLE inventory.vehicles ADD COLUMN IF NOT EXISTS colo_created      boolean NOT NULL DEFAULT false;

CREATE TABLE IF NOT EXISTS inventory.vehicle_regn_periods (
    period_id   serial PRIMARY KEY,
    vehicleid   varchar NOT NULL REFERENCES inventory.vehicles (vehicleid),
    regn_no     text NOT NULL REFERENCES inventory.registrations (regn_no),
    from_date   date NOT NULL,
    to_date     date,                                          -- blank = current
    CHECK (to_date IS NULL OR to_date >= from_date)
);
-- one current truck per vehicle ID, one current vehicle ID per truck (overlaps of closed periods are checked by the API)
CREATE UNIQUE INDEX IF NOT EXISTS vehicle_regn_periods_open_vehicle ON inventory.vehicle_regn_periods (vehicleid) WHERE to_date IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS vehicle_regn_periods_open_regn ON inventory.vehicle_regn_periods (regn_no) WHERE to_date IS NULL;
CREATE INDEX IF NOT EXISTS vehicle_regn_periods_vehicle ON inventory.vehicle_regn_periods (vehicleid, from_date);

-- CoLo (read-only assistant): everything except the GPS password
GRANT SELECT ON inventory.registrations, inventory.vehicle_regn_periods, inventory.vehicles TO cologic_assistant_ro;
GRANT SELECT (vendor_id, vendor_code, name, kind, registered, gstin, pan, contact_name, phone, city_id, gps_portal, active, created_at)
    ON inventory.vendors TO cologic_assistant_ro;
