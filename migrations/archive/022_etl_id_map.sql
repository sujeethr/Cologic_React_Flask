-- Master-data ETL: ids of rows created in CoLo (2026-12-06). Local-only; the syncs never overwrite these.
-- Brands created in CoLo (customers from the billing files, ids 40-60, and new ones from the Customers screen, max + 1) are
-- flagged colo_created. When live later sends a brand whose id is already taken by one of ours, the sync gives live's row the
-- next free id and remembers it here; every live row pointing at that brand (orders, products, stock ...) is switched too
-- (backend/services/master_etl.py, ID_MAPS).
ALTER TABLE inventory.brands DROP COLUMN IF EXISTS billed_to_brand_id;
ALTER TABLE inventory.brands ADD COLUMN IF NOT EXISTS colo_created boolean NOT NULL DEFAULT false;
UPDATE inventory.brands SET colo_created = true WHERE brand_id BETWEEN 40 AND 60 AND NOT colo_created;

CREATE TABLE IF NOT EXISTS inventory.etl_id_map (
    entity      text    NOT NULL,             -- brands
    live_id     integer NOT NULL,             -- the id on live
    colo_id     integer NOT NULL,             -- the id it has in CoLo
    live_name   text,                         -- live's name when first mapped
    mapped_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (entity, live_id),
    UNIQUE (entity, colo_id)
);
GRANT SELECT ON inventory.etl_id_map TO cologic_assistant_ro;
