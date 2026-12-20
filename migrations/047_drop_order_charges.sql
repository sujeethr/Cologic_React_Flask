-- 047: distribution trips are priced per trip by the truck's size, one charge per customer (contracting v2,
-- services/distribution_pricing.py, usage); the per-drop method is gone (decided 2026-12-20). inventory.order_charges was a computed
-- cache of per-drop charges (local-only, migration 003): nothing reads it any more.
-- Undo: re-run migrations/003_order_charges.sql (the table comes back empty; it was recomputed on demand).
DROP TABLE IF EXISTS inventory.order_charges;
