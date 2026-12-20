-- 048: contracting v2 clean-up (docs/contracting_model_v2.md §7, 2026-12-20).
-- Drops the first price book, the v1 catalogue, v1 agreements, v1 billing transactions, the old fleet list and the October bills
-- reference: nothing in backend/ or frontend/src/ reads them any more (their code, screens and routes were deleted in the same
-- change), no sync touches them and no kept view or foreign key depends on them (registrations' two are replaced below).
-- Kept for now (user's call): the brands / vendors views, and the Trip Board's quote tables (transport_quotes, transport_quote_lines,
-- transport_quote_history, transport_rate_decisions, transport_trip_charges) until quotes move to v2.
-- Undo: restore db_backups/cologictest_before_v2_cleanup_20261220.dump (pg_restore --clean --if-exists).

-- trucks: the size is vehicle_type_id (037 / 038); temperature checked against the v2 lookups codes
DROP TRIGGER IF EXISTS registrations_vehicle_type ON inventory.registrations;
DROP FUNCTION IF EXISTS inventory.registrations_vehicle_type();
ALTER TABLE inventory.registrations DROP CONSTRAINT IF EXISTS registrations_size_fkey;
ALTER TABLE inventory.registrations DROP CONSTRAINT IF EXISTS registrations_temperature_fkey;
ALTER TABLE inventory.registrations DROP COLUMN IF EXISTS size;
ALTER TABLE inventory.registrations ADD CONSTRAINT registrations_temperature_check CHECK (temperature IN ('TA', 'TC', 'TF'));

-- October bills reference (compared with the v1 transactions)
DROP VIEW IF EXISTS inventory.billed_vs_colo;
DROP TABLE IF EXISTS inventory.billed_reference;

-- columns that pointed at v1 transactions / lines
ALTER TABLE inventory.colo_trips DROP COLUMN IF EXISTS txn_id;
ALTER TABLE inventory.trips DROP COLUMN IF EXISTS txn_ids;
ALTER TABLE inventory.agreement_lines DROP COLUMN IF EXISTS legacy_line_ids;

-- one statement, so the old tables' foreign keys among themselves need no order:
--   v1 billing transactions (emptied by 040); v1 agreements (carried into v2 by 042); v1 catalogue (replaced by items / item_addons /
--   rate_card, 039) and the old fleet list (replaced by registrations); the first price book (002)
DROP TABLE IF EXISTS
    inventory.storage_txn_lines, inventory.storage_txns, inventory.transport_txn_lines, inventory.transport_txns, inventory.material_movements,
    inventory.agreement_books, inventory.transport_agreement_lines, inventory.warehouse_agreement_lines,
    inventory.transport_agreements, inventory.warehouse_agreements,
    inventory.fleet_vehicles, inventory.storage_capacity, inventory.transport_city_rates, inventory.warehouse_city_rates,
    inventory.transport_bundle_components, inventory.warehouse_bundle_components, inventory.transport_bundles, inventory.warehouse_bundles,
    inventory.transport_addons, inventory.warehouse_addons, inventory.service_terms, inventory.transport_resources,
    inventory.warehouse_resources, inventory.price_lookups,
    inventory.brand_contract_lines, inventory.brand_contracts, inventory.brandpricelist, inventory.citypricelist,
    inventory.serviceitems, inventory.servicecategories;
DROP FUNCTION IF EXISTS inventory.update_brand_contracts_updated_at();

-- settings only the v1 billing read
DELETE FROM inventory.settings WHERE setting_code IN ('BILLING_START_DATE', 'BILLING_UPI_ID', 'BILLING_UPI_NAME');
