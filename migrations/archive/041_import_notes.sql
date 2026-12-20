-- 041 · Rows created by an import (trip sheets) carry a note until someone checks them on the Admin screens.
ALTER TABLE inventory.stores ADD COLUMN IF NOT EXISTS import_note text;     -- e.g. 'from trip import AdHoc, check'
ALTER TABLE inventory.parties ADD COLUMN IF NOT EXISTS import_note text;
