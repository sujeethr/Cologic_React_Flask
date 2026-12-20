-- undo 043 (quotes / trips priced from the v1 price book again). Size codes come back from vehicle_types.legacy_code.
ALTER TABLE inventory.transport_trip_charges DROP COLUMN item_id;
ALTER TABLE inventory.colo_trips DROP COLUMN item_id, ADD COLUMN resource_code text;
UPDATE inventory.colo_trips t SET resource_code = vt.legacy_code FROM inventory.vehicle_types vt
 WHERE vt.vehicle_type_id = t.vehicle_type_id AND t.kind <> 'distribution' AND t.stage IS NOT NULL;
ALTER TABLE inventory.transport_quote_lines
    DROP CONSTRAINT transport_quote_lines_agreement_line_fk,
    DROP CONSTRAINT transport_quote_lines_price_basis_check,
    ADD COLUMN resource_code text, ADD COLUMN city_rate_id integer;
UPDATE inventory.transport_quote_lines l SET resource_code = vt.legacy_code, price_basis = CASE WHEN price_basis = 'rate_card' THEN 'manual' ELSE price_basis END
  FROM inventory.vehicle_types vt WHERE vt.vehicle_type_id = l.vehicle_type_id;
UPDATE inventory.transport_quote_lines SET agreement_line_id = NULL, price_basis = 'manual' WHERE price_basis = 'agreement';
ALTER TABLE inventory.transport_quote_lines
    ALTER COLUMN resource_code SET NOT NULL,
    DROP COLUMN vehicle_type_id, DROP COLUMN item_id, DROP COLUMN rate_card_id,
    ADD CONSTRAINT transport_quote_lines_price_basis_check CHECK (price_basis IN ('agreement', 'city_rate', 'vehicle_km', 'manual'));
