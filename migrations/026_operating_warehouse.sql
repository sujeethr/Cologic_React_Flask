-- 026: plan and run trips per Cologic warehouse, not per city (2026-12-07).
-- The city is derived from the warehouse (warehouses.warehouse_parent_city_id). Local-only columns; filled by
-- sync rule ETL09 (backend/services/master_etl.py), which also runs after every Catch-up / Replay / Total Sync.
ALTER TABLE inventory.trips          ADD COLUMN IF NOT EXISTS warehouse_id integer REFERENCES inventory.warehouses(warehouse_id);
ALTER TABLE inventory.vehicles       ADD COLUMN IF NOT EXISTS home_warehouse_id integer REFERENCES inventory.warehouses(warehouse_id);
ALTER TABLE inventory.planning_rules ADD COLUMN IF NOT EXISTS warehouse_id integer REFERENCES inventory.warehouses(warehouse_id);
COMMENT ON COLUMN inventory.trips.warehouse_id IS 'Cologic warehouse the trip leaves from (local). City = its warehouse_parent_city_id.';
COMMENT ON COLUMN inventory.vehicles.home_warehouse_id IS 'Cologic warehouse the vehicle works from (local); vehicles.warehouse_id stays live''s vehicle stock location.';
COMMENT ON COLUMN inventory.planning_rules.warehouse_id IS 'Warehouse the rule applies to (blank = all); replaces the city text.';
CREATE INDEX IF NOT EXISTS trips_warehouse_idx ON inventory.trips(warehouse_id);
