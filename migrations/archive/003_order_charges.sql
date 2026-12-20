-- 003_order_charges.sql — what each secondary order (drop) is charged, from Contract Management.
--
-- Local-only: the syncs never touch it. Rows are (re)computed by backend/services/order_charges.py
-- whenever orders are shown; a row is frozen once the order is Delivered/Completed and priced.
-- If a sync resets or replaces an order (different order_number, trip or status), the row is
-- simply recomputed, so nothing has to clean it up.

BEGIN;

CREATE TABLE IF NOT EXISTS inventory.order_charges (
    order_no        integer PRIMARY KEY,          -- secondaryorders.order_no (no FK: orders are synced)
    order_number    text NOT NULL,                -- to detect a replaced order with the same order_no
    order_status    varchar(30),
    brand_id        integer,
    city_id         integer,
    trip_id         integer,
    vehicle_id      text,
    on_date         date,
    stage           varchar(10) NOT NULL,         -- estimate (no vehicle) | planned (vehicle known) | final
    service_item_id integer,
    service_name    text,
    unit            text,
    basis           varchar(20) NOT NULL,         -- included | contract | rate_contract | city_rate | market | not_offered | no_contract | no_item
    basis_label     text,
    qty             numeric(12, 2),
    rate            numeric(12, 2),
    amount          numeric(12, 2),               -- NULL = no price (see warning)
    city_rate       numeric(12, 2),
    discount_perc   numeric(5, 2),
    contract_id     integer,
    same_drop_as    text,                         -- order_number of the order that carries this drop's charge
    warning         text,
    note            text,
    computed_at     timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_order_charges_stage CHECK (stage IN ('estimate', 'planned', 'final'))
);
CREATE INDEX IF NOT EXISTS idx_order_charges_trip ON inventory.order_charges (trip_id);
CREATE INDEX IF NOT EXISTS idx_order_charges_brand_date ON inventory.order_charges (brand_id, on_date);

COMMIT;
