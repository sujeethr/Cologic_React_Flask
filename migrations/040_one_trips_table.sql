-- 040 · One trips table for every trip (docs/schema_map.md, group C).
-- * Wipes the v1 Trip Board and billing dev data (trips, stops, GPS, charges, quotes, rate decisions, documents, alerts,
--   transport / storage transactions, material movements). Only live's orders and inventory are real data.
-- * transport_trips becomes inventory.colo_trips and transport_trip_stops becomes inventory.colo_trip_stops.
--   Kinds: distribution (orders from the live system), intra, inter (black-box loads). Sources: live (copied from live's trips
--   after every sync), colo (planned in CoLo), excel (imported trip sheets).
-- * Same id space as live's trips: a live trip keeps its id; CoLo / Excel trips are numbered from 1,000,001, so the order
--   tables (secondaryorders / primaryorders.trip_assigned, warehouseorders.trip_id) point at colo_trips for every trip.
--   Their foreign keys to live's mirror (inventory.trips) are dropped; inventory.trips stays a read-only copy of live.
-- * Column names follow live's trips (trip_date timestamp, trip_vehicle_id, trip_city, assigned_driver, status_id,
--   warehouse_id) so the planning code reads it the same way.
-- * The v1 pricing columns stay (empty) until the clean-up (contracting_model_v2.md §7).

-- ---------------------------------------------------------------- wipe dev data
TRUNCATE inventory.transport_trip_positions, inventory.transport_trip_stops, inventory.transport_trip_charges,
         inventory.transport_rate_decisions, inventory.transport_documents, inventory.transport_alerts,
         inventory.transport_txn_lines, inventory.transport_txns, inventory.storage_txn_lines, inventory.storage_txns,
         inventory.material_movements, inventory.transport_quote_history, inventory.transport_quote_lines,
         inventory.transport_quotes, inventory.transport_trips RESTART IDENTITY;
UPDATE inventory.trips SET txn_ids = NULL WHERE txn_ids IS NOT NULL;
DELETE FROM inventory.trip_assignments;

-- ---------------------------------------------------------------- trips
ALTER TABLE inventory.transport_trips RENAME TO colo_trips;
ALTER SEQUENCE inventory.transport_trips_trip_id_seq RENAME TO colo_trips_trip_id_seq;
ALTER TABLE inventory.colo_trips RENAME COLUMN pickup_date TO trip_date;
ALTER TABLE inventory.colo_trips ALTER COLUMN trip_date TYPE timestamp USING trip_date::timestamp;
ALTER TABLE inventory.colo_trips RENAME COLUMN vehicleid TO trip_vehicle_id;
ALTER TABLE inventory.colo_trips RENAME COLUMN source TO booked_via;            -- quote / contract_run / hail (Trip Board)
ALTER TABLE inventory.colo_trips ALTER COLUMN booked_via DROP NOT NULL;
ALTER TABLE inventory.colo_trips ALTER COLUMN booked_via DROP DEFAULT;
ALTER TABLE inventory.colo_trips ALTER COLUMN brand_id DROP NOT NULL;           -- a distribution trip can carry several brands
ALTER TABLE inventory.colo_trips ALTER COLUMN service DROP NOT NULL;
ALTER TABLE inventory.colo_trips ALTER COLUMN from_location_id DROP NOT NULL;
ALTER TABLE inventory.colo_trips ALTER COLUMN to_location_id DROP NOT NULL;
ALTER TABLE inventory.colo_trips ALTER COLUMN resource_code DROP NOT NULL;
ALTER TABLE inventory.colo_trips ALTER COLUMN stage DROP NOT NULL;              -- Trip Board stages (point-to-point)
ALTER TABLE inventory.colo_trips ALTER COLUMN stage DROP DEFAULT;
ALTER TABLE inventory.colo_trips
    ADD COLUMN kind text NOT NULL DEFAULT 'distribution' CHECK (kind IN ('distribution', 'intra', 'inter')),
    ADD COLUMN source text NOT NULL DEFAULT 'colo' CHECK (source IN ('live', 'colo', 'excel')),
    ADD COLUMN trip_city text,
    ADD COLUMN trip_type text,
    ADD COLUMN assigned_driver bigint,                                          -- live's employee id (hr.employees)
    ADD COLUMN trip_status text DEFAULT 'planned',                              -- live's text, kept as copied
    ADD COLUMN status_id smallint,                                              -- 30 Planned … 60 Completed, 90 Cancelled
    ADD COLUMN warehouse_id integer REFERENCES inventory.warehouses,
    ADD COLUMN vehicle_type_id integer REFERENCES inventory.vehicle_types,
    ADD COLUMN vendor_name text,                                                -- supplier as written, until matched
    ADD COLUMN import_row jsonb,                                                -- Excel row as read (amounts, extras, places)
    ADD COLUMN import_batch text,
    ADD COLUMN dup_of integer,                                                  -- the live trip this one may duplicate
    ADD COLUMN dup_status text CHECK (dup_status IN ('open', 'same_trip', 'different')),
    ADD COLUMN synced_at timestamptz;
ALTER TABLE inventory.colo_trips ALTER COLUMN trip_no DROP NOT NULL;
ALTER SEQUENCE inventory.colo_trips_trip_id_seq RESTART WITH 1000001;
CREATE INDEX colo_trips_date ON inventory.colo_trips (trip_date);
CREATE INDEX colo_trips_vehicle ON inventory.colo_trips (trip_vehicle_id, trip_date);
CREATE INDEX colo_trips_source ON inventory.colo_trips (source, kind);
ALTER TABLE inventory.colo_trips ADD CONSTRAINT colo_trips_live_ids CHECK (source <> 'live' OR trip_id < 1000000);

-- ---------------------------------------------------------------- stops / drops
ALTER TABLE inventory.transport_trip_stops RENAME TO colo_trip_stops;
ALTER SEQUENCE inventory.transport_trip_stops_stop_id_seq RENAME TO colo_trip_stops_stop_id_seq;
ALTER TABLE inventory.colo_trip_stops ALTER COLUMN location_id DROP NOT NULL;
ALTER TABLE inventory.colo_trip_stops
    ADD COLUMN order_no integer,                                                -- secondary order delivered here
    ADD COLUMN primary_order_id bigint,                                         -- or the primary order picked up / delivered
    ADD COLUMN brand_id integer REFERENCES inventory.parties(party_id),
    ADD COLUMN place_text text;                                                 -- place as written (Excel), until matched
CREATE INDEX colo_trip_stops_order ON inventory.colo_trip_stops (order_no);

-- ---------------------------------------------------------------- orders point at colo_trips
ALTER TABLE inventory.secondaryorders DROP CONSTRAINT IF EXISTS fk_secondaryorders_trip;
ALTER TABLE inventory.primaryorders DROP CONSTRAINT IF EXISTS fk_primaryorders_trip;
ALTER TABLE inventory.warehouseorders DROP CONSTRAINT IF EXISTS fk_warehouseorders_trips;
ALTER TABLE inventory.trip_assignments DROP CONSTRAINT IF EXISTS trip_assignments_trip_id_fkey;
ALTER TABLE inventory.trip_assignments ADD CONSTRAINT trip_assignments_trip_id_fkey
    FOREIGN KEY (trip_id) REFERENCES inventory.colo_trips (trip_id) ON DELETE CASCADE;

-- the old Trip Board / billing links
ALTER TABLE inventory.transport_txns DROP CONSTRAINT IF EXISTS transport_txns_transport_trip_id_fkey;
ALTER TABLE inventory.material_movements DROP CONSTRAINT IF EXISTS material_movements_transport_trip_id_fkey;

-- ---------------------------------------------------------------- today's trips move in once (orders keep pointing at them)
-- every trip in the local copy today (live's and the practice trips planned on it) keeps its id; their drops are built by
-- services/colo_trips.py (refresh_stops) right after this migration and after every sync
INSERT INTO inventory.colo_trips (trip_id, trip_date, trip_city, trip_type, trip_vehicle_id, assigned_driver, trip_status, status_id,
                                  warehouse_id, kind, source, synced_at)
SELECT trip_id, trip_date, trip_city, trip_type, trip_vehicle_id, assigned_driver, trip_status, status_id, warehouse_id,
       'distribution', 'live', now()
  FROM inventory.trips;

-- ---------------------------------------------------------------- AiCoLo's read-only login
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cologic_assistant_ro') THEN
    GRANT SELECT ON inventory.colo_trips, inventory.colo_trip_stops TO cologic_assistant_ro;
  END IF;
END $$;
