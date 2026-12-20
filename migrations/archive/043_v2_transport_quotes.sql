-- 043: Trip Board quotes and trips priced from contracting v2 (Price Book items, Rate Card, v2 agreements).
-- A quote line / trip asks for a vehicle type + temperature + intra | inter, which is a v2 trip item (items.duration = 'TRIP').
-- Price: the customer's agreement line (agreement_lines + agreement_line_prices) > Rate Card (item x pickup city) > typed by hand.
-- The old truck per-km fallback (transport_resources.per_km) is gone. Quotes and Trip Board trips were empty (dev data).
-- Undo: migrations/043_v2_transport_quotes_down.sql

-- quote lines: size as a vehicle type, the item, the agreement line (v2) or Rate Card row the suggestion came from
ALTER TABLE inventory.transport_quote_lines
    DROP COLUMN resource_code,
    DROP COLUMN city_rate_id,
    ADD COLUMN vehicle_type_id integer NOT NULL REFERENCES inventory.vehicle_types,
    ADD COLUMN item_id integer REFERENCES inventory.items,
    ADD COLUMN rate_card_id integer REFERENCES inventory.rate_card ON DELETE SET NULL,
    DROP CONSTRAINT transport_quote_lines_price_basis_check,
    ADD CONSTRAINT transport_quote_lines_price_basis_check CHECK (price_basis IN ('agreement', 'rate_card', 'manual')),
    ADD CONSTRAINT transport_quote_lines_agreement_line_fk FOREIGN KEY (agreement_line_id)
        REFERENCES inventory.agreement_lines (line_id) ON DELETE SET NULL;

-- trips: vehicle_type_id (already there) is the size asked for; the item it is billed as
ALTER TABLE inventory.colo_trips
    DROP COLUMN resource_code,
    ADD COLUMN item_id integer REFERENCES inventory.items;

-- extras at End: the v2 add-on item (addon_code stays as the short code A05 / A04 ... the End form uses)
ALTER TABLE inventory.transport_trip_charges
    ADD COLUMN item_id integer REFERENCES inventory.items;

COMMENT ON COLUMN inventory.transport_quote_lines.item_id IS 'v2 trip item (vehicle type + temperature + intra / inter); empty = no Price Book item';
COMMENT ON COLUMN inventory.colo_trips.item_id IS 'v2 trip item a Trip Board trip is billed as (043)';
