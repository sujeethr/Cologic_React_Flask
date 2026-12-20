-- Price book master data, Warehouse 2 (2026-12-06): warehouse add-ons. The common ones (Inward A07, Outward A08, Mathadi A10)
-- are also in transport_addons under the same code; here they are per pallet / box (Mathadi at actuals). Local-only.
CREATE TABLE IF NOT EXISTS inventory.warehouse_addons (
    addon_id       serial PRIMARY KEY,
    code           text NOT NULL UNIQUE,
    name           text NOT NULL,
    unit           text,                      -- unit-days, pallets / boxes, boxes, months; empty = at actuals
    pricing_type   text NOT NULL CHECK (pricing_type IN ('rate', 'market')),
    own_line       boolean NOT NULL DEFAULT true,
    needs_contract boolean NOT NULL DEFAULT false,
    only_duration  text REFERENCES inventory.price_lookups (code),
    is_common      boolean NOT NULL DEFAULT false,    -- also a transport add-on
    note           text,
    is_active      boolean NOT NULL DEFAULT true,
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now()
);
