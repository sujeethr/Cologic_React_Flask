-- 028: Billing stage 1 — transaction records (docs/billing_design.md, 2026-12-07)
-- Every service Cologic gives becomes a transaction on an agreement: a month's contract line (seeded before the month),
-- a trip (transport or distribution: draft when started, completed when it ends) or storage (per day without a contract).
-- Transport and storage are kept apart; each has a header and lines. All local (CoLo); syncs never write these.

BEGIN;

-- ---------------------------------------------------------------- agreements: card-rate standard + payment terms
ALTER TABLE inventory.transport_agreements ADD COLUMN IF NOT EXISTS is_standard   boolean NOT NULL DEFAULT false;  -- auto-made for a new customer: city card rates
ALTER TABLE inventory.transport_agreements ADD COLUMN IF NOT EXISTS payment_terms text;                             -- as agreed, free text for now
ALTER TABLE inventory.warehouse_agreements ADD COLUMN IF NOT EXISTS is_standard   boolean NOT NULL DEFAULT false;
ALTER TABLE inventory.warehouse_agreements ADD COLUMN IF NOT EXISTS payment_terms text;

-- ---------------------------------------------------------------- transport transactions
CREATE TABLE IF NOT EXISTS inventory.transport_txns (
    txn_id            serial PRIMARY KEY,
    txn_no            text NOT NULL UNIQUE,                       -- TT-2612-0001 (month of service)
    source            text NOT NULL CHECK (source IN ('contract_month', 'transport_trip', 'distribution_trip', 'manual')),
    brand_id          integer NOT NULL REFERENCES inventory.brands (brand_id),
    agreement_id      integer NOT NULL REFERENCES inventory.transport_agreements (agreement_id),
    agreement_line_id integer REFERENCES inventory.transport_agreement_lines (line_id),   -- the line it bills (none = card rate)
    city_id           integer REFERENCES inventory.cities (city_id),
    warehouse_id      integer REFERENCES inventory.warehouses (warehouse_id),
    period_month      date NOT NULL,                              -- first day of the month it belongs to
    service_date      date,                                       -- trip date (contract month: the 1st)
    transport_trip_id integer REFERENCES inventory.transport_trips (trip_id),
    trip_id           integer,                                    -- distribution trip (inventory.trips, no FK: syncs rewrite trips)
    status            text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'completed', 'cancelled')),
    card_rate         boolean NOT NULL DEFAULT false,             -- priced at the city card (no agreement line)
    amount            numeric(14,2) NOT NULL DEFAULT 0,           -- sum of the lines
    note              text,
    completed_at      timestamptz,
    created_by        text,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS transport_txns_contract_month_uq ON inventory.transport_txns (agreement_line_id, period_month)
    WHERE source = 'contract_month';
CREATE UNIQUE INDEX IF NOT EXISTS transport_txns_ttrip_uq ON inventory.transport_txns (transport_trip_id) WHERE source = 'transport_trip';
-- a distribution trip carries several customers' orders: one transaction per trip × customer
CREATE UNIQUE INDEX IF NOT EXISTS transport_txns_dtrip_uq ON inventory.transport_txns (trip_id, brand_id) WHERE source = 'distribution_trip';
CREATE INDEX IF NOT EXISTS transport_txns_month_idx ON inventory.transport_txns (period_month, status);

CREATE TABLE IF NOT EXISTS inventory.transport_txn_lines (
    line_id           serial PRIMARY KEY,
    txn_id            integer NOT NULL REFERENCES inventory.transport_txns (txn_id) ON DELETE CASCADE,
    line_kind         text NOT NULL CHECK (line_kind IN ('main', 'extra_km', 'extra_hours', 'addon', 'additional_vehicle', 'drop', 'trip_on_contract', 'other')),
    description       text NOT NULL,
    agreement_line_id integer REFERENCES inventory.transport_agreement_lines (line_id),
    addon_code        text,
    qty               numeric(14,3) NOT NULL DEFAULT 1,
    unit              text,
    rate              numeric(14,2) NOT NULL DEFAULT 0,
    amount            numeric(14,2) NOT NULL DEFAULT 0,
    rate_source       text NOT NULL DEFAULT 'manual' CHECK (rate_source IN ('agreement', 'city_card', 'truck_rate', 'actuals', 'contract', 'quote', 'manual', 'included')),
    ref               text,                                       -- trip No, order No, LR No ...
    created_by        text,
    created_at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS transport_txn_lines_txn_idx ON inventory.transport_txn_lines (txn_id);

-- ---------------------------------------------------------------- storage transactions
CREATE TABLE IF NOT EXISTS inventory.storage_txns (
    txn_id            serial PRIMARY KEY,
    txn_no            text NOT NULL UNIQUE,                       -- ST-2612-0001
    source            text NOT NULL CHECK (source IN ('contract_month', 'inward', 'manual')),
    brand_id          integer NOT NULL REFERENCES inventory.brands (brand_id),
    agreement_id      integer NOT NULL REFERENCES inventory.warehouse_agreements (agreement_id),
    agreement_line_id integer REFERENCES inventory.warehouse_agreement_lines (line_id),
    warehouse_id      integer REFERENCES inventory.warehouses (warehouse_id),
    city_id           integer REFERENCES inventory.cities (city_id),
    period_month      date NOT NULL,
    start_date        date,                                       -- per-day storage: first day in
    end_date          date,                                       -- per-day storage: last day (empty = still in)
    status            text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'completed', 'cancelled')),
    card_rate         boolean NOT NULL DEFAULT false,
    amount            numeric(14,2) NOT NULL DEFAULT 0,
    note              text,
    completed_at      timestamptz,
    created_by        text,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS storage_txns_contract_month_uq ON inventory.storage_txns (agreement_line_id, period_month)
    WHERE source = 'contract_month';
CREATE INDEX IF NOT EXISTS storage_txns_month_idx ON inventory.storage_txns (period_month, status);

-- inward / outward of material at our warehouses: itemised (an order says what) or bulk (a full load, only the LR known)
CREATE TABLE IF NOT EXISTS inventory.material_movements (
    movement_id        serial PRIMARY KEY,
    direction          text NOT NULL CHECK (direction IN ('in', 'out')),
    kind               text NOT NULL CHECK (kind IN ('itemised', 'bulk')),
    brand_id           integer NOT NULL REFERENCES inventory.brands (brand_id),
    warehouse_id       integer NOT NULL REFERENCES inventory.warehouses (warehouse_id),
    movement_date      date NOT NULL,
    lr_no              text,
    full_loads         numeric(10,2),                             -- bulk: counted in full loads
    packages           integer,
    boxes              integer,
    pallets            numeric(10,2),
    cft                numeric(12,2),
    primary_order_id   integer,                                   -- itemised: the order it came on
    warehouse_order_id integer,
    transport_trip_id  integer REFERENCES inventory.transport_trips (trip_id),
    storage_txn_id     integer NOT NULL REFERENCES inventory.storage_txns (txn_id),
    note               text,
    created_by         text,
    created_at         timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS material_movements_txn_idx ON inventory.material_movements (storage_txn_id);

CREATE TABLE IF NOT EXISTS inventory.storage_txn_lines (
    line_id           serial PRIMARY KEY,
    txn_id            integer NOT NULL REFERENCES inventory.storage_txns (txn_id) ON DELETE CASCADE,
    line_kind         text NOT NULL CHECK (line_kind IN ('storage', 'storage_days', 'inward', 'outward', 'addon', 'consumable', 'other')),
    description       text NOT NULL,
    agreement_line_id integer REFERENCES inventory.warehouse_agreement_lines (line_id),
    addon_code        text,
    qty               numeric(14,3) NOT NULL DEFAULT 1,
    unit              text,
    days              integer,                                    -- storage_days: days charged
    from_date         date,                                       -- storage_days: in store from
    to_date           date,                                       -- storage_days: out on (empty = still in)
    rate              numeric(14,2) NOT NULL DEFAULT 0,
    amount            numeric(14,2) NOT NULL DEFAULT 0,
    rate_source       text NOT NULL DEFAULT 'manual' CHECK (rate_source IN ('agreement', 'city_card', 'actuals', 'contract', 'manual', 'included')),
    movement_id       integer REFERENCES inventory.material_movements (movement_id),
    ref               text,
    created_by        text,
    created_at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS storage_txn_lines_txn_idx ON inventory.storage_txn_lines (txn_id);
ALTER TABLE inventory.storage_txn_lines ADD COLUMN IF NOT EXISTS from_date date;   -- (for databases that had 028 before these columns)
ALTER TABLE inventory.storage_txn_lines ADD COLUMN IF NOT EXISTS to_date date;

-- ---------------------------------------------------------------- write-back: which transaction captured a trip
ALTER TABLE inventory.trips           ADD COLUMN IF NOT EXISTS txn_ids integer[];   -- distribution trip: one per customer on it; local, syncs keep it
ALTER TABLE inventory.transport_trips ADD COLUMN IF NOT EXISTS txn_id integer;

-- ---------------------------------------------------------------- GPS positions of a transport trip (device or simulated)
CREATE TABLE IF NOT EXISTS inventory.transport_trip_positions (
    position_id  bigserial PRIMARY KEY,
    trip_id      integer NOT NULL REFERENCES inventory.transport_trips (trip_id) ON DELETE CASCADE,
    at           timestamptz NOT NULL DEFAULT now(),
    lat          numeric(10,6) NOT NULL,
    lng          numeric(10,6) NOT NULL,
    speed_kmh    numeric(6,1),
    source       text NOT NULL DEFAULT 'simulated' CHECK (source IN ('device', 'driver_app', 'simulated'))
);
CREATE INDEX IF NOT EXISTS transport_trip_positions_trip_idx ON inventory.transport_trip_positions (trip_id, at);

-- ---------------------------------------------------------------- settings
-- BILLING_START_DATE: trips from this date on create billing transactions (older trips are left alone)
INSERT INTO inventory.settings (setting_code, setting_value)
SELECT 'BILLING_START_DATE', '2026-12-01' WHERE NOT EXISTS (SELECT 1 FROM inventory.settings WHERE setting_code = 'BILLING_START_DATE');
-- UPI ID and payee name on payment QR codes (samples until the real ones are given)
INSERT INTO inventory.settings (setting_code, setting_value)
SELECT 'BILLING_UPI_ID', 'cologic.sample@upi' WHERE NOT EXISTS (SELECT 1 FROM inventory.settings WHERE setting_code = 'BILLING_UPI_ID');
INSERT INTO inventory.settings (setting_code, setting_value)
SELECT 'BILLING_UPI_NAME', 'Cologic (sample)' WHERE NOT EXISTS (SELECT 1 FROM inventory.settings WHERE setting_code = 'BILLING_UPI_NAME');

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cologic_assistant_ro') THEN
    GRANT SELECT ON inventory.transport_txns, inventory.transport_txn_lines, inventory.storage_txns, inventory.storage_txn_lines,
          inventory.material_movements, inventory.transport_trip_positions TO cologic_assistant_ro;
  END IF;
END $$;

COMMIT;
