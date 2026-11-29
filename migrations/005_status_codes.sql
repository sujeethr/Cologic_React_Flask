-- 005_status_codes.sql — numeric statuses for secondary orders, primary orders and trips.
--
-- The app works on the numbers (status_id); the text columns copied from live
-- (order_status, primary_order_status) are kept up to date for reports and for live
-- compatibility until the one-time migration away from live.
--
--   status_id is ordered: rules can say "status_id >= 50" (Delivered or later); the
--   category tells open / done / cancelled apart (Cancelled is not "after" Completed).
--   live_text is what the app writes into the live text column for that status.
--   status_text_map turns live's text into a status_id after every sync.
--
-- Local-only: the syncs never touch these tables or the status_id columns; after each
-- Total Sync / Replay / Catch-up, backend/services/statuses.py refresh_from_text() fills them.

BEGIN;

CREATE TABLE IF NOT EXISTS inventory.status_codes (
    entity      varchar(20) NOT NULL,          -- secondary | primary | trip
    status_id   smallint    NOT NULL,
    code        varchar(30) NOT NULL,          -- stable name used in code
    label       varchar(40) NOT NULL,          -- shown on screens
    category    varchar(10) NOT NULL,          -- open | done | cancelled
    live_text   varchar(45),                   -- written to the live text column (NULL = leave it)
    description text,
    PRIMARY KEY (entity, status_id),
    UNIQUE (entity, code),
    CONSTRAINT chk_status_codes_category CHECK (category IN ('open', 'done', 'cancelled'))
);

CREATE TABLE IF NOT EXISTS inventory.status_text_map (
    entity      varchar(20) NOT NULL,
    text_value  varchar(45) NOT NULL,          -- lower-case live text
    status_id   smallint    NOT NULL,
    PRIMARY KEY (entity, text_value),
    FOREIGN KEY (entity, status_id) REFERENCES inventory.status_codes (entity, status_id)
);

INSERT INTO inventory.status_codes (entity, status_id, code, label, category, live_text, description) VALUES
 ('secondary', 10, 'uploaded',   'Uploaded',   'open', 'Accepted',  'Saved from an uploaded invoice; needs review and Accept before planning'),
 ('secondary', 20, 'accepted',   'Accepted',   'open', 'Accepted',  'Booked, not on a trip'),
 ('secondary', 30, 'planned',    'Planned',    'open', 'Planned',   'On a trip'),
 ('secondary', 40, 'loaded_out', 'Loaded out', 'open', 'Planned',   'Stock loaded onto the trip vehicle'),
 ('secondary', 50, 'delivered',  'Delivered',  'open', 'Delivered', 'Delivered to the store'),
 ('secondary', 60, 'completed',  'Completed',  'done', 'Completed', 'Trip completed: vehicle back, returns received'),
 ('secondary', 90, 'cancelled',  'Cancelled',  'cancelled', 'Cancelled', 'Cancelled'),
 ('primary',   10, 'uploaded',   'Uploaded',   'open', 'Accepted',  'Saved from an uploaded document; needs review and Accept'),
 ('primary',   20, 'accepted',   'Accepted',   'open', 'Accepted',  'Booked, not yet received'),
 ('primary',   60, 'completed',  'Completed',  'done', 'Completed', 'Inwarded into the Cologic warehouse'),
 ('primary',   90, 'cancelled',  'Cancelled',  'cancelled', 'Cancelled', 'Cancelled'),
 ('trip',      30, 'planned',    'Planned',    'open', NULL, 'Orders assigned'),
 ('trip',      40, 'loaded_out', 'Loaded out', 'open', NULL, 'Loaded and dispatched'),
 ('trip',      50, 'delivered',  'Delivered',  'open', NULL, 'All its orders delivered'),
 ('trip',      60, 'completed',  'Completed',  'done', NULL, 'Closed by a user (vehicle back)'),
 ('trip',      90, 'cancelled',  'Cancelled',  'cancelled', NULL, 'Cancelled')
ON CONFLICT (entity, status_id) DO NOTHING;

INSERT INTO inventory.status_text_map (entity, text_value, status_id) VALUES
 ('secondary', 'accepted', 20), ('secondary', 'pending', 20),
 ('secondary', 'planned', 30), ('secondary', 'in progress', 30),
 ('secondary', 'delivered', 50),
 ('secondary', 'completed', 60), ('secondary', 'closed', 60),
 ('secondary', 'cancelled', 90),
 ('primary', 'accepted', 20), ('primary', 'pending', 20),
 ('primary', 'completed', 60), ('primary', 'closed', 60),
 ('primary', 'cancelled', 90)
ON CONFLICT (entity, text_value) DO NOTHING;

ALTER TABLE inventory.secondaryorders ADD COLUMN IF NOT EXISTS status_id smallint;
ALTER TABLE inventory.primaryorders   ADD COLUMN IF NOT EXISTS status_id smallint;
ALTER TABLE inventory.trips           ADD COLUMN IF NOT EXISTS status_id smallint;
CREATE INDEX IF NOT EXISTS idx_secondaryorders_status_id ON inventory.secondaryorders (status_id);
CREATE INDEX IF NOT EXISTS idx_primaryorders_status_id   ON inventory.primaryorders (status_id);
CREATE INDEX IF NOT EXISTS idx_trips_status_id           ON inventory.trips (status_id);

COMMIT;
-- The first fill is done by refresh_from_text() (backend/services/statuses.py).
