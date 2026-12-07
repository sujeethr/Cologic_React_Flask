-- Distribution – Warehouses screen (2026-12-06): customers' (partner) warehouses get an address and coordinates in CoLo.
-- Local-only (live's warehouses have neither), so syncs keep them. latitude / longitude already exist locally.
ALTER TABLE inventory.warehouses ADD COLUMN IF NOT EXISTS address text;
