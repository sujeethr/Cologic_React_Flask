-- 050: CoLo is the master of every trip, built from the field team's Google Sheet (decided 2026-12-22).
-- Live's trip info is ignored: from live CoLo takes only inventory and the secondary orders' delivery status. Orders keep live's
-- trip numbers (secondaryorders / primaryorders.trip_assigned, trip_number, warehouseorders.trip_id) as plain references.
-- * Drop live's trip tables (trips, tripplannigs, with the 18 copies of live's search views on them; nothing in CoLo reads them)
--   and the empty route plans (trip_assignments).
-- * Empty the one trips table and everything built from its trips (stops, usage, the draft invoices / vendor bills, Trip Board
--   extras / alerts / documents / GPS points): dev data, rebuilt from the sheet by `python -m sync.run trips --apply`.
-- * colo_trips: source 'colo' (planned in CoLo) | 'sheet' (from the Google Sheet); sheet_row_id = the sheet's Row_ID (one row = one
--   trip, the key for later syncs), sheet_source = the field team's sheet it came from (Source column).
-- Undo: restore db_backups/cologictest_before_trips_from_sheet_20261222.dump (pg_restore --clean --if-exists).

DROP TABLE inventory.trip_assignments;
DROP TABLE inventory.tripplannigs CASCADE;
DROP TABLE inventory.trips CASCADE;

TRUNCATE inventory.invoices, inventory.vendor_bills, inventory.usage, inventory.colo_trips CASCADE;
UPDATE inventory.quote_lines SET trip_id = NULL WHERE trip_id IS NOT NULL;
ALTER SEQUENCE inventory.colo_trips_trip_id_seq RESTART WITH 1000001;

ALTER TABLE inventory.colo_trips DROP CONSTRAINT colo_trips_live_ids;
ALTER TABLE inventory.colo_trips DROP CONSTRAINT colo_trips_source_check;
ALTER TABLE inventory.colo_trips ADD CONSTRAINT colo_trips_source_check CHECK (source IN ('colo', 'sheet'));
ALTER TABLE inventory.colo_trips ALTER COLUMN source SET DEFAULT 'colo';
ALTER TABLE inventory.colo_trips DROP COLUMN synced_at;
ALTER TABLE inventory.colo_trips ADD COLUMN sheet_row_id text UNIQUE, ADD COLUMN sheet_source text;
COMMENT ON COLUMN inventory.colo_trips.sheet_row_id IS 'Row_ID of the Google Sheet row this trip comes from (source sheet)';
COMMENT ON COLUMN inventory.colo_trips.sheet_source IS 'The field team sheet the row came from (Source column: Tank, Satyam, ...)';
