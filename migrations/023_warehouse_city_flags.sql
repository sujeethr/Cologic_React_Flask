-- Master-data ETL for cities and warehouses (2026-12-06). Local-only columns; syncs keep them.
-- colo_created: rows created in CoLo (Ahmedabad: city 7, warehouse 292). A live row arriving on one of these ids gets the next free
-- id (backend/services/master_etl.py ID_MAPS, inventory.etl_id_map). New rows from the Admin screens are flagged too.
-- warehouses.active: kept but hidden (ETL05 partner warehouses of inactive brands, ETL07 unused vehicle-type warehouses).
ALTER TABLE inventory.cities     ADD COLUMN IF NOT EXISTS colo_created boolean NOT NULL DEFAULT false;
ALTER TABLE inventory.warehouses ADD COLUMN IF NOT EXISTS colo_created boolean NOT NULL DEFAULT false;
ALTER TABLE inventory.warehouses ADD COLUMN IF NOT EXISTS active       boolean NOT NULL DEFAULT true;
UPDATE inventory.cities     SET colo_created = true WHERE city_id = 7 AND city_name = 'Ahmedabad';
UPDATE inventory.warehouses SET colo_created = true WHERE warehouse_id = 292 AND warehouse_name = 'WH_Ahm 01';
