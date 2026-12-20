-- Undo 037_v2_masters.sql (vendors added after 037 come back with vendor_id = party_id - 100000).
DROP TRIGGER IF EXISTS registrations_vehicle_type ON inventory.registrations;
DROP FUNCTION IF EXISTS inventory.registrations_vehicle_type();
ALTER TABLE inventory.registrations DROP COLUMN IF EXISTS vehicle_type_id;
DROP TABLE IF EXISTS inventory.vehicle_types, inventory.lookups, inventory.service_categories, inventory.party_contacts;
ALTER TABLE inventory.warehouses DROP COLUMN IF EXISTS gstin;
ALTER TABLE inventory.cities DROP COLUMN IF EXISTS state_code;

CREATE TABLE inventory.vendors_restore AS
SELECT party_id - 100000 AS vendor_id, code AS vendor_code, name, COALESCE(vendor_kind, 'transporter') AS kind,
       COALESCE(gst_registered, true) AS registered, gstin, pan, contact_name, phone, city_id,
       g.gps_portal, g.gps_login, g.gps_password_enc, active, p.created_at
  FROM inventory.parties p LEFT JOIN inventory.vendor_gps_accounts g USING (party_id)
 WHERE party_type = 'vendor';

DROP VIEW inventory.vendors;
DROP FUNCTION inventory.vendors_view_write();
CREATE OR REPLACE VIEW inventory.brandsearchview AS
SELECT party_id AS brand_id, name AS brand_name, address, gstno, contactno, billing_method, legal_entity, billing_rate
  FROM inventory.parties;
DROP VIEW inventory.brands;

CREATE TABLE inventory.vendors (
    vendor_id serial PRIMARY KEY, vendor_code text NOT NULL UNIQUE, name text NOT NULL,
    kind text NOT NULL DEFAULT 'transporter', registered boolean NOT NULL DEFAULT true, gstin text, pan text,
    contact_name text, phone text, city_id integer REFERENCES inventory.cities (city_id),
    gps_portal text, gps_login text, gps_password_enc text, active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now());
INSERT INTO inventory.vendors SELECT * FROM inventory.vendors_restore;
SELECT setval('inventory.vendors_vendor_id_seq', GREATEST((SELECT MAX(vendor_id) FROM inventory.vendors), 1));
DROP TABLE inventory.vendors_restore;

ALTER TABLE inventory.registrations   DROP CONSTRAINT registrations_owner_party_fkey;
ALTER TABLE inventory.drivers         DROP CONSTRAINT drivers_vendor_party_fkey;
ALTER TABLE inventory.transport_trips DROP CONSTRAINT transport_trips_vendor_party_fkey;
UPDATE inventory.registrations   SET owner_vendor_id = owner_vendor_id - 100000 WHERE owner_vendor_id > 100000;
UPDATE inventory.drivers         SET vendor_id = vendor_id - 100000 WHERE vendor_id > 100000;
UPDATE inventory.transport_trips SET vendor_id = vendor_id - 100000 WHERE vendor_id > 100000;
ALTER TABLE inventory.registrations   ADD FOREIGN KEY (owner_vendor_id) REFERENCES inventory.vendors (vendor_id);
ALTER TABLE inventory.drivers         ADD FOREIGN KEY (vendor_id) REFERENCES inventory.vendors (vendor_id);
ALTER TABLE inventory.transport_trips ADD FOREIGN KEY (vendor_id) REFERENCES inventory.vendors (vendor_id);

DROP TABLE inventory.vendor_gps_accounts;
DELETE FROM inventory.parties WHERE party_type = 'vendor';
ALTER TABLE inventory.parties DROP COLUMN party_type, DROP COLUMN pan, DROP COLUMN state_code, DROP COLUMN city_id,
    DROP COLUMN contact_name, DROP COLUMN phone, DROP COLUMN payment_terms_days, DROP COLUMN credit_limit, DROP COLUMN tds_rate,
    DROP COLUMN vendor_kind, DROP COLUMN gst_registered, DROP COLUMN created_at, DROP COLUMN updated_at;
ALTER TABLE inventory.parties RENAME COLUMN gstin TO billing_gstin;
ALTER TABLE inventory.parties RENAME COLUMN code TO customer_code;
ALTER TABLE inventory.parties RENAME COLUMN name TO brand_name;
ALTER TABLE inventory.parties RENAME COLUMN party_id TO brand_id;
ALTER TABLE inventory.parties RENAME TO brands;
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cologic_assistant_ro') THEN
    GRANT SELECT ON inventory.vendors TO cologic_assistant_ro;
  END IF;
END $$;
