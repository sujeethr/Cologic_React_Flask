-- 002_price_book.sql — Contract Management, step 1: tidy the price book.
--
-- Local-only tables (the syncs never touch them): serviceitems, citypricelist,
-- brandpricelist (= rate contracts), brand_contracts (+ new brand_contract_lines).
--
-- Business rules this supports:
--   * Every item has ONE pricing type:
--       contract  – pre-booked resource; only billable under a signed contract
--       rate      – ad-hoc; offered in a city when the city has a rate; a brand
--                   may get a rate-contract discount (same % in every city)
--       market    – billed at actuals, never rate-locked
--   * City rates and rate contracts keep their history (a change closes the old
--     row and opens a new one); an empty to_date means "open-ended".
--   * A contract = one agreement (brand, city, dates) with several lines:
--     item, quantity per month, agreed rate, and for vehicle hires the
--     dedicated vehicle (vehicles.vehicleid).
--
-- Run inside a transaction; everything or nothing.

BEGIN;

CREATE EXTENSION IF NOT EXISTS btree_gist;

-- ---------------------------------------------------------------------------
-- 1. Items: pricing type, unit, overflow item, vehicle types
-- ---------------------------------------------------------------------------
ALTER TABLE inventory.serviceitems
    ADD COLUMN pricing_type     varchar(10),
    ADD COLUMN unit             varchar(40),
    ADD COLUMN overflow_item_id integer REFERENCES inventory.serviceitems(service_item_id),
    ADD COLUMN vehicle_types    text[];

UPDATE inventory.serviceitems SET pricing_type = CASE
    WHEN qty_agmt_reqd  THEN 'contract'
    WHEN rate_agmt_reqd THEN 'rate'
    ELSE 'market' END;

ALTER TABLE inventory.serviceitems
    ALTER COLUMN pricing_type SET NOT NULL,
    ALTER COLUMN pricing_type SET DEFAULT 'rate',
    ADD CONSTRAINT chk_serviceitems_pricing_type
        CHECK (pricing_type IN ('contract', 'rate', 'market')),
    ALTER COLUMN service_item_name SET NOT NULL,
    ALTER COLUMN service_cat_id SET NOT NULL;

-- Units (first guess from the item names — to be reviewed on the Items tab)
UPDATE inventory.serviceitems SET unit = CASE service_item_id
    WHEN 1  THEN 'per vehicle per month'   -- Ambient Veh Monthly Hire
    WHEN 2  THEN 'per vehicle per month'   -- Frozen Veh Monthly Hire
    WHEN 3  THEN 'per vehicle per month'   -- 3W Monthly Hire
    WHEN 4  THEN 'per vehicle per month'   -- 2W Monthly Hire
    WHEN 28 THEN 'per vehicle per month'   -- Chilled Veh Monthly Hire
    WHEN 5  THEN 'per vehicle per day'     -- Ambient Veh Day Hire
    WHEN 6  THEN 'per vehicle per day'     -- Frozen Veh Day Hire
    WHEN 27 THEN 'per vehicle per day'     -- Chilled Veh Day Hire
    WHEN 8  THEN 'per drop'                -- 4W Per Drop
    WHEN 29 THEN 'per drop'                -- 2W Per Drop
    WHEN 25 THEN 'per km'                  -- Extra Kms
    WHEN 26 THEN 'per hour'                -- Extra Hrs
    WHEN 10 THEN 'per CFT per month'       -- Frozen CFT
    WHEN 13 THEN 'per CFT per month'       -- Chilled CFT
    WHEN 11 THEN 'per pallet per month'    -- Frozen Pallet
    WHEN 12 THEN 'per pallet per month'    -- Chilled Pallet
    WHEN 22 THEN 'per pallet per month'    -- AdHoc Chilled Pallet
    WHEN 24 THEN 'per pallet per month'    -- AdHoc Frozen Pallet
    WHEN 14 THEN 'per SQFT per month'      -- Ambient SQFT
    WHEN 23 THEN 'per SQFT per month'      -- AdHoc Ambient SQFT
    WHEN 16 THEN 'per person per month'    -- Fixed Monthly Manpower
    WHEN 17 THEN 'per kg'                  -- Dry Ice
    WHEN 18 THEN 'per box'                 -- Thermocol
    WHEN 19 THEN 'per unit'                -- Packing Material
    ELSE 'at actuals'                      -- Primary, Train, Handling, Printing, Toll
    END;

-- Over the allowance → billed as the paired ad-hoc item
UPDATE inventory.serviceitems SET overflow_item_id = 24 WHERE service_item_id = 11; -- Frozen Pallet  → AdHoc Frozen Pallet
UPDATE inventory.serviceitems SET overflow_item_id = 22 WHERE service_item_id = 12; -- Chilled Pallet → AdHoc Chilled Pallet
UPDATE inventory.serviceitems SET overflow_item_id = 23 WHERE service_item_id = 14; -- Ambient SQFT   → AdHoc Ambient SQFT

-- Per-drop items follow the vehicle that does the drop (vehicles.vehicletype)
UPDATE inventory.serviceitems SET vehicle_types = ARRAY['2W']                 WHERE service_item_id = 29;
UPDATE inventory.serviceitems SET vehicle_types = ARRAY['4W', 'Reefer Truck'] WHERE service_item_id = 8;

-- The two old yes/no flags are replaced by pricing_type
ALTER TABLE inventory.serviceitems
    DROP COLUMN rate_agmt_reqd,
    DROP COLUMN qty_agmt_reqd;

-- ---------------------------------------------------------------------------
-- 2. City rates: no copied names, open-ended = empty to_date, no overlaps
-- ---------------------------------------------------------------------------
ALTER TABLE inventory.citypricelist
    DROP COLUMN city_name,
    DROP COLUMN service_item_name;

UPDATE inventory.citypricelist SET to_date = NULL WHERE to_date = DATE '2030-03-31';

ALTER TABLE inventory.citypricelist
    ALTER COLUMN city_id SET NOT NULL,
    ALTER COLUMN service_item_id SET NOT NULL,
    ALTER COLUMN rate SET NOT NULL,
    ALTER COLUMN from_date SET NOT NULL,
    ALTER COLUMN is_active SET NOT NULL,
    ADD CONSTRAINT chk_citypricelist_rate CHECK (rate >= 0),
    ADD CONSTRAINT excl_citypricelist_overlap EXCLUDE USING gist (
        city_id WITH =, service_item_id WITH =,
        daterange(from_date, to_date, '[]') WITH &&
    ) WHERE (is_active);
-- (city_price_list_id is already an identity column)

-- ---------------------------------------------------------------------------
-- 3. Rate contracts (brandpricelist): brand + item discount, same in every city
-- ---------------------------------------------------------------------------
UPDATE inventory.brandpricelist SET to_date = NULL WHERE to_date = DATE '2030-03-31';

ALTER TABLE inventory.brandpricelist DROP COLUMN city_id;

ALTER TABLE inventory.brandpricelist
    ADD COLUMN is_active boolean NOT NULL DEFAULT true,
    ALTER COLUMN brand_id SET NOT NULL,
    ALTER COLUMN service_item_id SET NOT NULL,
    ALTER COLUMN discount_perc SET NOT NULL,
    ALTER COLUMN from_date SET NOT NULL,
    ADD CONSTRAINT chk_brandpricelist_discount CHECK (discount_perc >= 0 AND discount_perc <= 100),
    ADD CONSTRAINT excl_brandpricelist_overlap EXCLUDE USING gist (
        brand_id WITH =, service_item_id WITH =,
        daterange(from_date, to_date, '[]') WITH &&
    ) WHERE (is_active);

CREATE SEQUENCE IF NOT EXISTS inventory.brandpricelist_brand_price_list_id_seq
    OWNED BY inventory.brandpricelist.brand_price_list_id;
SELECT setval('inventory.brandpricelist_brand_price_list_id_seq',
              (SELECT COALESCE(MAX(brand_price_list_id), 0) + 1 FROM inventory.brandpricelist), false);
ALTER TABLE inventory.brandpricelist
    ALTER COLUMN brand_price_list_id SET DEFAULT nextval('inventory.brandpricelist_brand_price_list_id_seq');

-- ---------------------------------------------------------------------------
-- 4. Contracts: header + lines (the old one-item table is empty)
-- ---------------------------------------------------------------------------
DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM inventory.brand_contracts) THEN
        RAISE EXCEPTION 'inventory.brand_contracts is not empty — stop and migrate its rows first';
    END IF;
END $$;

DROP TABLE inventory.brand_contracts;

CREATE TABLE inventory.brand_contracts (
    contract_id        serial PRIMARY KEY,
    brand_id           integer NOT NULL REFERENCES inventory.brands(brand_id),
    city_id            integer NOT NULL REFERENCES inventory.cities(city_id),
    contract_reference varchar(100),
    from_date          date NOT NULL,
    to_date            date,
    status             varchar(20) NOT NULL DEFAULT 'active',
    notes              text,
    created_at         timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at         timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    created_by         integer,
    updated_by         integer,
    CONSTRAINT chk_brand_contracts_dates  CHECK (to_date IS NULL OR from_date <= to_date),
    CONSTRAINT chk_brand_contracts_status CHECK (status IN ('draft', 'active', 'cancelled'))
);
CREATE INDEX idx_brand_contracts_brand_city ON inventory.brand_contracts (brand_id, city_id);

CREATE TABLE inventory.brand_contract_lines (
    line_id         serial PRIMARY KEY,
    contract_id     integer NOT NULL REFERENCES inventory.brand_contracts(contract_id) ON DELETE CASCADE,
    service_item_id integer NOT NULL REFERENCES inventory.serviceitems(service_item_id),
    monthly_qty     numeric(12, 2) NOT NULL,
    rate            numeric(12, 2) NOT NULL,
    vehicle_id      varchar(50),   -- vehicles.vehicleid (no FK: vehicles is mirrored by Total Sync)
    notes           text,
    created_at      timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_contract_lines_qty  CHECK (monthly_qty > 0),
    CONSTRAINT chk_contract_lines_rate CHECK (rate >= 0)
);
CREATE INDEX idx_contract_lines_contract ON inventory.brand_contract_lines (contract_id);
CREATE INDEX idx_contract_lines_vehicle  ON inventory.brand_contract_lines (vehicle_id) WHERE vehicle_id IS NOT NULL;

COMMIT;
