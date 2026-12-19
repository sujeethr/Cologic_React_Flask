-- 037 · Contracting v2, step 1: masters (docs/contracting_model_v2.md, docs/data_model/Contracting_Data_Model_2026-12-19.xlsx)
--
-- * brands -> parties (customers keep their brand_id as party_id; every foreign key follows the rename). Vendors move in with
--   party_id = 100000 + their old vendor_id, so a future live brand id can never land on a vendor.
-- * Compatibility views `brands` and `vendors` keep today's code and screens working unchanged until they read parties
--   (both views are dropped in the clean-up step at the end of the build).
-- * New: party_contacts, vendor_gps_accounts, service_categories, lookups, vehicle_types; registrations.vehicle_type_id;
--   cities.state_code; warehouses.gstin.
-- Undo: 037_v2_masters_down.sql (or restore db_backups/cologictest_before_v2_masters_20261219.dump).

-- ---------------------------------------------------------------- parties
ALTER TABLE inventory.brands RENAME TO parties;
ALTER TABLE inventory.parties RENAME COLUMN brand_id TO party_id;
ALTER TABLE inventory.parties RENAME COLUMN brand_name TO name;
ALTER TABLE inventory.parties RENAME COLUMN customer_code TO code;
ALTER TABLE inventory.parties RENAME COLUMN billing_gstin TO gstin;      -- the GSTIN used on invoices; gstno = live's old text

ALTER TABLE inventory.parties
    ADD COLUMN party_type text NOT NULL DEFAULT 'customer' CHECK (party_type IN ('customer', 'vendor', 'both')),
    ADD COLUMN pan text,
    ADD COLUMN state_code text,
    ADD COLUMN city_id integer REFERENCES inventory.cities (city_id),
    ADD COLUMN contact_name text,
    ADD COLUMN phone text,
    ADD COLUMN payment_terms_days integer,
    ADD COLUMN credit_limit numeric(14,2),
    ADD COLUMN tds_rate numeric(5,2),
    ADD COLUMN vendor_kind text CHECK (vendor_kind IN ('own', 'transporter', 'individual')),
    ADD COLUMN gst_registered boolean,
    ADD COLUMN created_at timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN updated_at timestamptz NOT NULL DEFAULT now();
COMMENT ON TABLE inventory.parties IS 'v2: customers (brands, party_id = live brand_id) and vendors (party_id >= 100000)';
COMMENT ON COLUMN inventory.parties.code IS 'BR## customers, V### vendors';
COMMENT ON COLUMN inventory.parties.gstno IS 'Live''s GSTIN text (old); use gstin';
-- customers' state from their GSTIN
UPDATE inventory.parties SET state_code = left(gstin, 2) WHERE gstin ~ '^[0-9]{2}';

CREATE TABLE inventory.vendor_gps_accounts (
    party_id integer PRIMARY KEY REFERENCES inventory.parties (party_id) ON DELETE CASCADE,
    gps_portal text,
    gps_login text,
    gps_password_enc text,           -- Fernet, app secret key; never granted to AiCoLo's login
    updated_at timestamptz NOT NULL DEFAULT now()
);

INSERT INTO inventory.parties (party_id, party_type, code, name, vendor_kind, gst_registered, gstin, pan, contact_name, phone,
                               city_id, active, created_at, state_code)
SELECT 100000 + vendor_id, 'vendor', vendor_code, name, kind, registered, gstin, pan, contact_name, phone,
       city_id, active, created_at, CASE WHEN gstin ~ '^[0-9]{2}' THEN left(gstin, 2) END
  FROM inventory.vendors;
INSERT INTO inventory.vendor_gps_accounts (party_id, gps_portal, gps_login, gps_password_enc)
SELECT 100000 + vendor_id, gps_portal, gps_login, gps_password_enc FROM inventory.vendors
 WHERE gps_portal IS NOT NULL OR gps_login IS NOT NULL OR gps_password_enc IS NOT NULL;

-- the three tables that pointed at vendors now point at parties
ALTER TABLE inventory.registrations   DROP CONSTRAINT IF EXISTS registrations_owner_vendor_id_fkey;
ALTER TABLE inventory.drivers         DROP CONSTRAINT IF EXISTS drivers_vendor_id_fkey;
ALTER TABLE inventory.transport_trips DROP CONSTRAINT IF EXISTS transport_trips_vendor_id_fkey;
DO $$ DECLARE r record; BEGIN       -- any other name the constraints may carry
  FOR r IN SELECT conrelid::regclass AS t, conname FROM pg_constraint
            WHERE contype = 'f' AND confrelid = 'inventory.vendors'::regclass LOOP
    EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I', r.t, r.conname);
  END LOOP; END $$;
UPDATE inventory.registrations   SET owner_vendor_id = 100000 + owner_vendor_id WHERE owner_vendor_id IS NOT NULL;
UPDATE inventory.drivers         SET vendor_id = 100000 + vendor_id WHERE vendor_id IS NOT NULL;
UPDATE inventory.transport_trips SET vendor_id = 100000 + vendor_id WHERE vendor_id IS NOT NULL;
ALTER TABLE inventory.registrations   ADD CONSTRAINT registrations_owner_party_fkey  FOREIGN KEY (owner_vendor_id) REFERENCES inventory.parties (party_id);
ALTER TABLE inventory.drivers         ADD CONSTRAINT drivers_vendor_party_fkey       FOREIGN KEY (vendor_id) REFERENCES inventory.parties (party_id);
ALTER TABLE inventory.transport_trips ADD CONSTRAINT transport_trips_vendor_party_fkey FOREIGN KEY (vendor_id) REFERENCES inventory.parties (party_id);
DROP TABLE inventory.vendors;

-- ---------------------------------------------------------------- compatibility views
-- brands: simple view, so INSERT / UPDATE / DELETE through it work (new rows default to party_type 'customer').
CREATE VIEW inventory.brands AS
SELECT party_id AS brand_id, name AS brand_name, address, gstno, contactno, billing_method, billing_rate, legal_entity, fssai_no,
       active, code AS customer_code, gstin AS billing_gstin, billing_accounts, colo_created
  FROM inventory.parties
 WHERE party_type IN ('customer', 'both');
COMMENT ON VIEW inventory.brands IS 'v2 compatibility: customers in parties. Dropped once all code reads parties.';

-- live's brandsearchview lists the brands table, which now also holds vendors: read the customers view instead
CREATE OR REPLACE VIEW inventory.brandsearchview AS
SELECT brand_id, brand_name, address, gstno, contactno, billing_method, legal_entity, billing_rate FROM inventory.brands;

CREATE VIEW inventory.vendors AS
SELECT p.party_id AS vendor_id, p.code AS vendor_code, p.name, COALESCE(p.vendor_kind, 'transporter') AS kind,
       COALESCE(p.gst_registered, true) AS registered, p.gstin, p.pan, p.contact_name, p.phone, p.city_id,
       g.gps_portal, g.gps_login, g.gps_password_enc, p.active, p.created_at
  FROM inventory.parties p LEFT JOIN inventory.vendor_gps_accounts g ON g.party_id = p.party_id
 WHERE p.party_type IN ('vendor', 'both');
COMMENT ON VIEW inventory.vendors IS 'v2 compatibility: vendors in parties (+ vendor_gps_accounts). Dropped once all code reads parties.';

CREATE FUNCTION inventory.vendors_view_write() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE pid integer;
BEGIN
  IF TG_OP = 'DELETE' THEN
    DELETE FROM inventory.parties WHERE party_id = OLD.vendor_id AND party_type = 'vendor';
    RETURN OLD;
  END IF;
  IF TG_OP = 'INSERT' THEN
    PERFORM pg_advisory_xact_lock(hashtext('inventory.parties.vendor_id'));
    pid := COALESCE(NEW.vendor_id, (SELECT GREATEST(100000, COALESCE(MAX(party_id), 100000)) + 1
                                      FROM inventory.parties WHERE party_id > 100000));
    INSERT INTO inventory.parties (party_id, party_type, code, name, vendor_kind, gst_registered, gstin, pan, contact_name, phone,
                                   city_id, active, state_code)
    VALUES (pid, 'vendor', NEW.vendor_code, NEW.name, COALESCE(NEW.kind, 'transporter'), COALESCE(NEW.registered, true), NEW.gstin,
            NEW.pan, NEW.contact_name, NEW.phone, NEW.city_id, COALESCE(NEW.active, true),
            CASE WHEN NEW.gstin ~ '^[0-9]{2}' THEN left(NEW.gstin, 2) END);
  ELSE
    pid := OLD.vendor_id;
    UPDATE inventory.parties
       SET code = NEW.vendor_code, name = NEW.name, vendor_kind = NEW.kind, gst_registered = NEW.registered, gstin = NEW.gstin,
           pan = NEW.pan, contact_name = NEW.contact_name, phone = NEW.phone, city_id = NEW.city_id, active = NEW.active,
           state_code = CASE WHEN NEW.gstin ~ '^[0-9]{2}' THEN left(NEW.gstin, 2) ELSE state_code END, updated_at = now()
     WHERE party_id = pid;
  END IF;
  IF NEW.gps_portal IS NOT NULL OR NEW.gps_login IS NOT NULL OR NEW.gps_password_enc IS NOT NULL
     OR EXISTS (SELECT 1 FROM inventory.vendor_gps_accounts WHERE party_id = pid) THEN
    INSERT INTO inventory.vendor_gps_accounts (party_id, gps_portal, gps_login, gps_password_enc)
    VALUES (pid, NEW.gps_portal, NEW.gps_login, NEW.gps_password_enc)
    ON CONFLICT (party_id) DO UPDATE SET gps_portal = EXCLUDED.gps_portal, gps_login = EXCLUDED.gps_login,
                                         gps_password_enc = EXCLUDED.gps_password_enc, updated_at = now();
  END IF;
  NEW.vendor_id := pid;
  RETURN NEW;
END $$;
CREATE TRIGGER vendors_view_write INSTEAD OF INSERT OR UPDATE OR DELETE ON inventory.vendors
    FOR EACH ROW EXECUTE FUNCTION inventory.vendors_view_write();

-- ---------------------------------------------------------------- contacts
CREATE TABLE inventory.party_contacts (
    contact_id serial PRIMARY KEY,
    party_id integer NOT NULL REFERENCES inventory.parties (party_id) ON DELETE CASCADE,
    name text NOT NULL,
    role text,                                   -- accounts | operations | owner …
    phone text,
    email text,
    receives_invoices boolean NOT NULL DEFAULT false,
    portal_login_id integer UNIQUE,              -- admin."Logins"."LoginIID": self-service login, sees only this party
    is_active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX party_contacts_party_idx ON inventory.party_contacts (party_id);

-- ---------------------------------------------------------------- code tables
CREATE TABLE inventory.service_categories (
    category_code text PRIMARY KEY,
    name text NOT NULL,
    has_modes boolean NOT NULL DEFAULT false,    -- contract / adhoc apply
    rank integer,
    is_active boolean NOT NULL DEFAULT true
);
INSERT INTO inventory.service_categories VALUES
    ('T', 'Transportation', true, 1, true), ('WH', 'Warehousing', true, 2, true),
    ('C', 'Consumables', false, 3, true), ('TR', 'Train transportation', false, 4, true);

CREATE TABLE inventory.lookups (
    kind text NOT NULL CHECK (kind IN ('temperature', 'duration', 'unit', 'trip_type')),
    code text NOT NULL,
    name text NOT NULL,
    rank integer,
    is_active boolean NOT NULL DEFAULT true,
    PRIMARY KEY (kind, code)
);
INSERT INTO inventory.lookups (kind, code, name, rank) VALUES
    ('temperature', 'TA', 'Ambient', 1), ('temperature', 'TC', 'Chilled', 2), ('temperature', 'TF', 'Frozen', 3),
    ('duration', 'MONTH', 'Month', 1), ('duration', 'WEEK', 'Week', 2), ('duration', 'DAY', 'Day', 3), ('duration', 'TRIP', 'Trip', 4),
    ('trip_type', 'INTRA', 'Intra-city', 1), ('trip_type', 'INTER', 'Inter-city', 2),
    ('unit', 'TRIP', 'Trip', 1), ('unit', 'MONTH', 'Month', 2), ('unit', 'KM', 'Km', 3), ('unit', 'HOUR', 'Hour', 4),
    ('unit', 'DROP', 'Drop point', 5), ('unit', 'PERSON', 'Person', 6), ('unit', 'PALLET', 'Pallet', 7), ('unit', 'CFT', 'CFT', 8),
    ('unit', 'SQFT', 'Sq ft', 9), ('unit', 'BOX', 'Box', 10), ('unit', 'PICKUP', 'Pickup', 11),
    ('unit', 'CONSIGNMENT', 'Consignment', 12), ('unit', 'UNIT_DAY', 'Unit-day', 13), ('unit', 'ACTUALS', 'At actuals', 14);

CREATE TABLE inventory.vehicle_types (
    vehicle_type_id integer PRIMARY KEY,
    code text NOT NULL UNIQUE,
    name text NOT NULL,
    payload_kg numeric,
    cft numeric,
    legacy_code text UNIQUE,                     -- transport_resources code (B01…), until that table goes
    rank integer,
    is_active boolean NOT NULL DEFAULT true
);
INSERT INTO inventory.vehicle_types (vehicle_type_id, code, name, payload_kg, legacy_code, rank)
SELECT row_number() OVER (ORDER BY rank, code), CASE WHEN code = 'B01' THEN 'ACE' ELSE replace(name, ' ', '') END,
       name, payload_kg, code, rank
  FROM inventory.transport_resources WHERE counted_in = 'vehicles';

ALTER TABLE inventory.registrations ADD COLUMN vehicle_type_id integer REFERENCES inventory.vehicle_types (vehicle_type_id);
UPDATE inventory.registrations r SET vehicle_type_id = t.vehicle_type_id FROM inventory.vehicle_types t WHERE t.legacy_code = r.size;
-- until the Vehicles screen writes vehicle_type_id itself, keep it in step with size (a B-code)
CREATE FUNCTION inventory.registrations_vehicle_type() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  NEW.vehicle_type_id := (SELECT vehicle_type_id FROM inventory.vehicle_types WHERE legacy_code = NEW.size);
  RETURN NEW;
END $$;
CREATE TRIGGER registrations_vehicle_type BEFORE INSERT OR UPDATE OF size ON inventory.registrations
    FOR EACH ROW EXECUTE FUNCTION inventory.registrations_vehicle_type();

-- ---------------------------------------------------------------- cities, warehouses
ALTER TABLE inventory.cities ADD COLUMN IF NOT EXISTS state_code text;      -- GST state code (local column; syncs keep it)
UPDATE inventory.cities SET state_code = CASE city_name WHEN 'Delhi' THEN '07' WHEN 'Bengaluru' THEN '29' WHEN 'Pune' THEN '27'
                                          WHEN 'Mumbai' THEN '27' WHEN 'Hyderabad' THEN '36' WHEN 'Ahmedabad' THEN '24' END
 WHERE state_code IS NULL;
ALTER TABLE inventory.warehouses ADD COLUMN IF NOT EXISTS gstin text;       -- Cologic's GSTIN for invoices issued from here

-- ---------------------------------------------------------------- AiCoLo's read-only login (not vendor_gps_accounts)
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cologic_assistant_ro') THEN
    GRANT SELECT ON inventory.parties, inventory.brands, inventory.party_contacts,
                    inventory.service_categories, inventory.lookups, inventory.vehicle_types TO cologic_assistant_ro;
    -- vendors without the GPS login / password columns
    REVOKE ALL ON inventory.vendors FROM cologic_assistant_ro;
    GRANT SELECT (vendor_id, vendor_code, name, kind, registered, gstin, pan, contact_name, phone, city_id, gps_portal, active,
                  created_at) ON inventory.vendors TO cologic_assistant_ro;
    REVOKE ALL ON inventory.vendor_gps_accounts FROM cologic_assistant_ro;   -- a schema-wide grant would include it
  END IF;
END $$;
