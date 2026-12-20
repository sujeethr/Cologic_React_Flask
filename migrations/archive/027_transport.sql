-- 027: Transport quotes -> trips -> bill (docs/transport_trips_design.md, 2026-12-07)
-- All tables / columns here are local (CoLo); syncs never write them. Rules copied from the Portal brief.

BEGIN;

-- ---------------------------------------------------------------- Locations = stores, repurposed
-- inventory.stores stays the physical table while live still syncs stores (Catch-up / Replay upsert it);
-- inventory.locations is the name the app uses. Every pickup / drop place is a row with a location type.
CREATE TABLE IF NOT EXISTS inventory.location_types (
    location_type_id smallint PRIMARY KEY,
    code             text UNIQUE NOT NULL,
    name             text NOT NULL,
    note             text
);
INSERT INTO inventory.location_types VALUES
    (1, 'cologic_wh',  'Cologic warehouse',  'Our own facility (warehouses.wh_type = own)'),
    (2, 'customer_wh', 'Customer warehouse', 'A customer''s (brand''s) warehouse / factory (warehouses.wh_type = partner)'),
    (3, 'store',       'Store',              'Retail outlet a customer''s goods are delivered to (live''s stores)'),
    (4, 'address',     'Other address',      'Any other pickup / drop place, added from a quote or trip')
ON CONFLICT (location_type_id) DO NOTHING;

ALTER TABLE inventory.stores ADD COLUMN IF NOT EXISTS location_type_id smallint NOT NULL DEFAULT 3
    REFERENCES inventory.location_types(location_type_id);
ALTER TABLE inventory.stores ADD COLUMN IF NOT EXISTS warehouse_id integer REFERENCES inventory.warehouses(warehouse_id);
ALTER TABLE inventory.stores ADD COLUMN IF NOT EXISTS brand_id integer REFERENCES inventory.brands(brand_id);
ALTER TABLE inventory.stores ADD COLUMN IF NOT EXISTS pincode text;
ALTER TABLE inventory.stores ADD COLUMN IF NOT EXISTS contact_name text;
ALTER TABLE inventory.stores ADD COLUMN IF NOT EXISTS contact_phone text;
ALTER TABLE inventory.stores ADD COLUMN IF NOT EXISTS active boolean NOT NULL DEFAULT true;
ALTER TABLE inventory.stores ADD COLUMN IF NOT EXISTS colo_created boolean NOT NULL DEFAULT false;
ALTER TABLE inventory.stores ADD COLUMN IF NOT EXISTS last_used timestamptz;
CREATE UNIQUE INDEX IF NOT EXISTS stores_warehouse_uq ON inventory.stores(warehouse_id) WHERE warehouse_id IS NOT NULL;
COMMENT ON COLUMN inventory.stores.location_type_id IS 'Locations (027): 1 Cologic warehouse, 2 customer warehouse, 3 store, 4 other address';

-- Warehouses become locations: Cologic (own) and customer (partner) warehouses, ids after the highest store id
-- (CoLo rows: colo_created; a live store arriving on one of these ids is renumbered by the sync, ETL03).
INSERT INTO inventory.stores (store_id, store_name, address, city_id, latitude, longitude, location_type_id, warehouse_id,
                              brand_id, active, colo_created)
SELECT (SELECT COALESCE(MAX(store_id), 0) FROM inventory.stores) + row_number() OVER (ORDER BY w.warehouse_id),
       w.warehouse_name, w.address, w.warehouse_parent_city_id, w.latitude, w.longitude,
       CASE w.wh_type WHEN 'own' THEN 1 ELSE 2 END, w.warehouse_id, w.brand_id, COALESCE(w.active, true), true
  FROM inventory.warehouses w
 WHERE w.wh_type IN ('own', 'partner')
   AND NOT EXISTS (SELECT 1 FROM inventory.stores s WHERE s.warehouse_id = w.warehouse_id);

CREATE OR REPLACE VIEW inventory.locations AS
SELECT s.store_id AS location_id, s.location_type_id, t.name AS location_type, s.store_name AS name, s.address, s.pincode,
       s.city_id, c.city_name, s.store_locality AS locality, s.latitude, s.longitude, s.warehouse_id,
       COALESCE(s.brand_id, w.brand_id) AS brand_id, s.contact_name, s.contact_phone, s.active, s.colo_created, s.last_used
  FROM inventory.stores s
  JOIN inventory.location_types t ON t.location_type_id = s.location_type_id
  LEFT JOIN inventory.cities c ON c.city_id = s.city_id
  LEFT JOIN inventory.warehouses w ON w.warehouse_id = s.warehouse_id;

-- ---------------------------------------------------------------- CoLo roles
CREATE TABLE IF NOT EXISTS inventory.colo_roles (
    role_code text PRIMARY KEY,
    name      text NOT NULL,
    note      text
);
INSERT INTO inventory.colo_roles VALUES
    ('admin', 'Admin', 'Everything, including settings'),
    ('sales', 'Sales', 'Quotes; owner of the alerts for their quotes'),
    ('operations', 'Operations', 'Trip Board: vendor, vehicle, driver, start / end'),
    ('transport_approver', 'Transport approver', 'Decides vendor rates outside the limit and truck hails'),
    ('finance', 'Finance', 'Transport billing')
ON CONFLICT (role_code) DO NOTHING;
CREATE TABLE IF NOT EXISTS inventory.colo_login_roles (
    login_id   integer NOT NULL,
    role_code  text NOT NULL REFERENCES inventory.colo_roles(role_code),
    granted_by text,
    granted_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (login_id, role_code)
);
-- the only login in use today (admin@cologic.com) gets Admin + Transport approver so approvals can be used
INSERT INTO inventory.colo_login_roles (login_id, role_code, granted_by)
SELECT 2, r, 'migration 027' FROM unnest(ARRAY['admin', 'transport_approver']) r
ON CONFLICT DO NOTHING;

-- ---------------------------------------------------------------- Drivers
CREATE TABLE IF NOT EXISTS inventory.drivers (
    driver_id           serial PRIMARY KEY,
    name                text NOT NULL,
    phone               text NOT NULL,
    phone_verified_at   timestamptz,
    vendor_id           integer REFERENCES inventory.vendors(vendor_id),   -- blank = our employee
    licence_no          text,
    licence_valid_until date,
    aadhaar_last4       text CHECK (aadhaar_last4 ~ '^[0-9]{4}$'),
    active              boolean NOT NULL DEFAULT true,
    note                text,
    created_by          text,
    created_at          timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS drivers_phone_uq ON inventory.drivers(phone);

-- ---------------------------------------------------------------- Quotes
CREATE TABLE IF NOT EXISTS inventory.transport_quotes (
    quote_id      serial PRIMARY KEY,
    quote_no      text UNIQUE,
    brand_id      integer NOT NULL REFERENCES inventory.brands(brand_id),
    contact_name  text,
    contact_phone text,
    sales_owner   integer,                       -- login id
    stage         text NOT NULL DEFAULT 'Draft' CHECK (stage IN ('Draft', 'Sent', 'Confirmed', 'Lost')),
    followup_date date,
    lost_reason   text,
    note          text,
    total_rate    numeric(14,2) NOT NULL DEFAULT 0,
    created_by    text,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    confirmed_at  timestamptz
);
CREATE TABLE IF NOT EXISTS inventory.transport_quote_history (
    history_id serial PRIMARY KEY,
    quote_id   integer NOT NULL REFERENCES inventory.transport_quotes(quote_id) ON DELETE CASCADE,
    version_no integer NOT NULL,
    total_rate numeric(14,2),
    snapshot   jsonb NOT NULL,                  -- the OLD lines
    note       text,
    changed_by text,
    changed_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (quote_id, version_no)
);
CREATE TABLE IF NOT EXISTS inventory.transport_quote_lines (
    line_id           serial PRIMARY KEY,
    quote_id          integer NOT NULL REFERENCES inventory.transport_quotes(quote_id) ON DELETE CASCADE,
    line_no           integer NOT NULL,
    service           text NOT NULL CHECK (service IN ('intra', 'inter')),
    from_location_id  integer NOT NULL REFERENCES inventory.stores(store_id),
    to_location_id    integer NOT NULL REFERENCES inventory.stores(store_id),
    stops             integer[] NOT NULL DEFAULT '{}',      -- more drop locations, in order (journey plan)
    resource_code     text NOT NULL,                       -- truck size (transport_resources.code)
    temperature       text,                                -- TF / TC / TA
    product_type      text,
    quantity          text,
    pickup_date       date,
    pickup_time       time,
    est_km            numeric(10,1),
    price_basis       text NOT NULL DEFAULT 'manual' CHECK (price_basis IN ('agreement', 'city_rate', 'vehicle_km', 'manual')),
    agreement_line_id integer,
    city_rate_id      integer,
    suggested_rate    numeric(14,2),
    price_note        text,                                -- how the suggestion was worked out
    quoted_rate       numeric(14,2) NOT NULL CHECK (quoted_rate > 0 AND quoted_rate <= 100000000),
    all_inclusive     boolean NOT NULL DEFAULT false,
    trip_id           integer,
    UNIQUE (quote_id, line_no)
);

-- ---------------------------------------------------------------- Trips (our LR: customer side + vendor side)
CREATE TABLE IF NOT EXISTS inventory.transport_trips (
    trip_id           serial PRIMARY KEY,
    trip_no           text UNIQUE,
    source            text NOT NULL DEFAULT 'quote' CHECK (source IN ('quote', 'contract_run', 'hail')),
    quote_line_id     integer REFERENCES inventory.transport_quote_lines(line_id),
    agreement_line_id integer,
    brand_id          integer NOT NULL REFERENCES inventory.brands(brand_id),
    city_id           integer REFERENCES inventory.cities(city_id),    -- the origin's city
    service           text NOT NULL,
    from_location_id  integer NOT NULL REFERENCES inventory.stores(store_id),
    to_location_id    integer NOT NULL REFERENCES inventory.stores(store_id),
    resource_code     text NOT NULL,
    temperature       text,
    product_type      text,
    quantity          text,
    pickup_date       date,
    pickup_time       time,
    est_km            numeric(10,1),
    inventory_accounted boolean NOT NULL DEFAULT false,
    billing_mode      text NOT NULL DEFAULT 'individual' CHECK (billing_mode IN ('individual', 'monthly')),
    stage             text NOT NULL DEFAULT 'Confirmed' CHECK (stage IN ('Confirmed', 'Started', 'Ended', 'Billed', 'Lost')),
    -- customer side
    quoted_rate       numeric(14,2) NOT NULL DEFAULT 0,
    all_inclusive     boolean NOT NULL DEFAULT false,
    extras_billed     numeric(14,2),
    bill_value        numeric(14,2),
    cost              numeric(14,2),
    margin            numeric(14,2),
    -- vendor side
    vehicleid         text,
    regn_no           text,
    vendor_id         integer REFERENCES inventory.vendors(vendor_id),
    driver_id         integer REFERENCES inventory.drivers(driver_id),
    vendor_rate       numeric(14,2),
    vendor_pay_basis  text NOT NULL DEFAULT 'per_trip' CHECK (vendor_pay_basis IN ('per_trip', 'in_month')),
    advance_paid      numeric(14,2) NOT NULL DEFAULT 0,
    rate_gap_pct      numeric(8,2),
    rate_approval     text CHECK (rate_approval IN ('Auto', 'Pending', 'Approved', 'Renegotiate', 'Dropped', 'NotNeeded')),
    rate_reason       text,
    assigned_by       text,
    assigned_at       timestamptz,
    -- execution (stored UTC, entered and shown in IST)
    started_at        timestamptz,
    start_km          numeric(10,1),
    start_note        text,
    ended_at          timestamptz,
    end_km            numeric(10,1),
    end_note          text,
    lr_no             text,
    eway_bill_no      text,
    eway_valid_until  timestamptz,
    eway_status       text,                       -- result of the last generate / verify
    -- billing
    invoice_no        text,
    billed_date       date,
    billing_note      text,
    lost_reason       text,
    created_by        text,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS transport_trips_stage_idx ON inventory.transport_trips(stage, rate_approval);

CREATE TABLE IF NOT EXISTS inventory.transport_trip_stops (
    stop_id     serial PRIMARY KEY,
    trip_id     integer NOT NULL REFERENCES inventory.transport_trips(trip_id) ON DELETE CASCADE,
    seq         integer NOT NULL,
    location_id integer NOT NULL REFERENCES inventory.stores(store_id),
    kind        text NOT NULL CHECK (kind IN ('pickup', 'drop')),
    arrived_at  timestamptz,
    left_at     timestamptz,
    note        text,
    UNIQUE (trip_id, seq)
);

CREATE TABLE IF NOT EXISTS inventory.transport_trip_charges (
    charge_id   serial PRIMARY KEY,
    trip_id     integer NOT NULL REFERENCES inventory.transport_trips(trip_id) ON DELETE CASCADE,
    addon_code  text NOT NULL,                  -- transport_addons.code
    name        text NOT NULL,
    qty         numeric(12,2),
    unit        text,
    rate        numeric(14,2),
    amount      numeric(14,2) NOT NULL DEFAULT 0,
    billable    boolean NOT NULL,
    paid_amount numeric(14,2) NOT NULL DEFAULT 0, -- what we paid (toll, labour): a cost even when not billed
    decided_by  text,                           -- 'agreement A26' / 'city rate Mumbai' / 'at actuals' / 'no rate'
    why         text
);

CREATE TABLE IF NOT EXISTS inventory.transport_rate_decisions (
    decision_id serial PRIMARY KEY,
    trip_id     integer NOT NULL REFERENCES inventory.transport_trips(trip_id) ON DELETE CASCADE,
    quoted_rate numeric(14,2),
    vendor_rate numeric(14,2),
    gap_pct     numeric(8,2),
    limit_pct   numeric(8,2),
    decision    text NOT NULL CHECK (decision IN ('Auto', 'Pending', 'Approved', 'Renegotiate', 'Dropped')),
    decided_by  text,
    decided_at  timestamptz NOT NULL DEFAULT now(),
    note        text
);

CREATE TABLE IF NOT EXISTS inventory.transport_documents (
    document_id serial PRIMARY KEY,
    trip_id     integer NOT NULL REFERENCES inventory.transport_trips(trip_id) ON DELETE CASCADE,
    kind        text NOT NULL CHECK (kind IN ('lr', 'manifest', 'eway_bill', 'pod', 'other')),
    file_name   text NOT NULL,
    mime_type   text,
    file_bytes  bytea NOT NULL,
    extracted   jsonb,
    uploaded_by text,
    uploaded_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS inventory.transport_alerts (
    alert_id   serial PRIMARY KEY,
    trip_id    integer REFERENCES inventory.transport_trips(trip_id) ON DELETE CASCADE,
    quote_id   integer REFERENCES inventory.transport_quotes(quote_id) ON DELETE CASCADE,
    stage      text NOT NULL,                   -- Confirmed | Started | Ended | Billed | Rate | Lost
    recipient  integer,                         -- sales owner login id
    headline   text NOT NULL,
    details    text,
    acted_by   text,
    emailed    boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    read_at    timestamptz,
    read_by    text
);

-- ---------------------------------------------------------------- Settings (group Transport)
INSERT INTO inventory.settings (setting_code, setting_value) VALUES
    ('TRANSPORT_RATE_APPROVAL_LIMIT_PCT', '10'),
    ('TRANSPORT_APPROVE_LOW_RATES', 'false'),
    ('TRANSPORT_LOW_RATE_LIMIT_PCT', '20'),
    ('TRANSPORT_RATE_APPROVER_ROLES', 'transport_approver'),
    ('TRANSPORT_HAIL_NEEDS_APPROVAL', 'true'),
    ('TRANSPORT_ALERT_EMAIL_ENABLED', 'false'),
    ('TRANSPORT_ALERT_STAGES', 'Confirmed,Started,Ended'),
    ('EWAY_PROVIDER', ''),
    ('EWAY_GSTIN', '')
ON CONFLICT (setting_code) DO NOTHING;

-- CoLo (read-only assistant) can read the new tables
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cologic_assistant_ro') THEN
    GRANT SELECT ON inventory.location_types, inventory.locations, inventory.colo_roles, inventory.colo_login_roles,
          inventory.transport_quotes, inventory.transport_quote_history, inventory.transport_quote_lines,
          inventory.transport_trips, inventory.transport_trip_stops, inventory.transport_trip_charges,
          inventory.transport_rate_decisions, inventory.transport_alerts TO cologic_assistant_ro;
    GRANT SELECT (driver_id, name, phone, phone_verified_at, vendor_id, licence_valid_until, active) ON inventory.drivers
          TO cologic_assistant_ro;
  END IF;
END $$;

COMMIT;
