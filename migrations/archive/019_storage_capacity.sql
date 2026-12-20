-- Price book master data, Warehouse 5 (2026-12-06): storage capacity Cologic has booked per warehouse x measure x temperature
-- (our minimum commitment to the warehouse supplier, docs/price_book_migration.md §7). Dated: a new commitment closes the old row.
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE TABLE IF NOT EXISTS inventory.storage_capacity (
    capacity_id   serial PRIMARY KEY,
    capacity_code text NOT NULL,                                                -- K01 ... (one per measure x temperature)
    warehouse_id  integer NOT NULL REFERENCES inventory.warehouses (warehouse_id),
    resource_code text NOT NULL REFERENCES inventory.warehouse_resources (code),
    temperature   text NOT NULL REFERENCES inventory.price_lookups (code),
    amount        numeric NOT NULL CHECK (amount >= 0),                         -- in the measure's unit (pallets, CFT, Sq Ft)
    from_date     date NOT NULL,
    to_date       date,
    note          text,
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now(),
    CHECK (to_date IS NULL OR to_date >= from_date),
    EXCLUDE USING gist (warehouse_id WITH =, resource_code WITH =, temperature WITH =, daterange(from_date, to_date, '[]') WITH &&)
);
