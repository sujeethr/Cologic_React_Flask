-- 051: trip sheet rows are replayed on the Trip Board (backend/sync/trip_board.py, 2026-12-22); the duplicate check between
-- sheet trips and distribution trips is gone with the Trips screen.
ALTER TABLE inventory.colo_trips DROP COLUMN IF EXISTS dup_of, DROP COLUMN IF EXISTS dup_status;
