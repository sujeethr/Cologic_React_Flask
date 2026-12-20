-- Price book master data, Transport 7 (2026-12-06): the vehicles themselves (by registration). Local-only.
-- First filled from the October 2026 bills (backend/tools/vehicles_from_bills.py); the user completes the rest.
-- inventory.vehicles (live's dispatch list) is separate; app_vehicleid links a row to it when the registration is there.
CREATE TABLE IF NOT EXISTS inventory.fleet_vehicles (
    vehicle_id        serial PRIMARY KEY,
    registration      text NOT NULL UNIQUE,                                         -- MH48CB3164 (no spaces)
    resource_code     text REFERENCES inventory.transport_resources (code),         -- size: B04 14 FT ...
    temperature       text REFERENCES inventory.price_lookups (code),               -- TF / TC / TA
    use_type          text CHECK (use_type IN ('dedicated', 'ad-hoc', 'pool')),
    brand_id          integer REFERENCES inventory.brands (brand_id),               -- customer it is dedicated to
    warehouse_id      integer REFERENCES inventory.warehouses (warehouse_id),       -- base
    agreement_line_id integer REFERENCES inventory.transport_agreement_lines (line_id),
    route             text,
    ownership         text CHECK (ownership IN ('Own', 'Hired')),
    vendor            text,                                                         -- transporter / owner
    model             text,                                                         -- make / model
    gps_device        text,
    app_vehicleid     text,                                                         -- inventory.vehicles.vehicleid
    seen_from         date,                                                         -- first and last day on a bill
    seen_to           date,
    trips_seen        integer,
    source            text,
    note              text,
    is_active         boolean NOT NULL DEFAULT true,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now()
);
