-- Undo 042: dedicated vehicles / Trip Board trips back to the v1 line (the latest version = the highest old line id), then drop
-- the v2 agreement tables. Or restore db_backups/cologictest_before_v2_agreements_20261220.dump.
ALTER TABLE inventory.vehicles DROP CONSTRAINT IF EXISTS vehicles_agreement_line_fk;
ALTER TABLE inventory.colo_trips DROP CONSTRAINT IF EXISTS colo_trips_agreement_line_fk;
UPDATE inventory.vehicles v SET agreement_line_id = n.legacy_line_ids[array_upper(n.legacy_line_ids, 1)]
  FROM inventory.agreement_lines n WHERE v.agreement_line_id = n.line_id;
UPDATE inventory.colo_trips t SET agreement_line_id = n.legacy_line_ids[array_upper(n.legacy_line_ids, 1)]
  FROM inventory.agreement_lines n WHERE t.agreement_line_id = n.line_id;
ALTER TABLE inventory.vehicles ADD FOREIGN KEY (agreement_line_id) REFERENCES inventory.transport_agreement_lines (line_id);
DROP TABLE inventory.agreement_line_prices, inventory.agreement_lines, inventory.agreements;
DROP FUNCTION inventory.agreement_line_prices_no_overlap();
