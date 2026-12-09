-- 034: price-book items for train consignments and transport manpower (Desi Farm, October 2026 bills).
-- Train: service 'train' + resource B15 (consignments counted in boxes); pickup (per pickup) and delivery (per drop) at a rate,
-- the train freight itself at actuals. Manpower: helpers / loaders with a transport line, at actuals until a rate is agreed.
INSERT INTO inventory.price_lookups (kind, code, name, applies_to, needs_contract, note, is_active)
SELECT 'service', 'train', 'Train consignment', ARRAY['T'], false, 'Boxes sent by train (pickup, train freight, delivery at the far end)', true
WHERE NOT EXISTS (SELECT 1 FROM inventory.price_lookups WHERE kind = 'service' AND code = 'train');

INSERT INTO inventory.transport_resources (code, name, counted_in, uses_temperature, durations, rank, note, is_active)
SELECT 'B15', 'Train (boxes)', 'boxes', true, ARRAY['P4'], 100, 'Train consignment; freight at actuals', true
WHERE NOT EXISTS (SELECT 1 FROM inventory.transport_resources WHERE code = 'B15');

INSERT INTO inventory.transport_addons (code, name, unit, pricing_type, own_line, needs_contract, only_duration, is_common, note, is_active)
SELECT v.* FROM (VALUES
    ('A11', 'Train pickup', 'pickups', 'rate', true, false, NULL, false, 'Pickup to the station (once per pickup, several consignments)', true),
    ('A12', 'Train delivery (drop)', 'drops', 'rate', true, false, NULL, false, 'Delivery from the far-end station', true),
    ('A16', 'Train freight', 'consignments', 'market', true, false, NULL, false, 'Railway freight, at actuals', true),
    ('A17', 'Manpower', 'persons', 'market', true, false, NULL, false, 'Helpers / loaders with transport; at actuals until a rate is agreed', true)
) AS v(code, name, unit, pricing_type, own_line, needs_contract, only_duration, is_common, note, is_active)
WHERE NOT EXISTS (SELECT 1 FROM inventory.transport_addons a WHERE a.code = v.code);
