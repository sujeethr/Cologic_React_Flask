-- Undo 046_v2_payables.sql.
DROP VIEW IF EXISTS inventory.vendor_ledger;
DROP VIEW IF EXISTS inventory.bill_balances;
DROP TABLE IF EXISTS inventory.bill_allocations;
DROP TABLE IF EXISTS inventory.payments;
ALTER TABLE inventory.usage DROP CONSTRAINT IF EXISTS usage_vendor_bill_line_fk;
UPDATE inventory.usage SET vendor_bill_line_id = NULL WHERE vendor_bill_line_id IS NOT NULL;
DROP TABLE IF EXISTS inventory.vendor_bill_lines;
DROP TABLE IF EXISTS inventory.vendor_bills;
DELETE FROM inventory.settings WHERE setting_code = 'VENDOR_DEFAULT_TERMS_DAYS';
DELETE FROM inventory.number_series WHERE doc_type IN ('vendor_bill', 'payment');
ALTER TABLE inventory.number_series DROP CONSTRAINT number_series_doc_type_check;
ALTER TABLE inventory.number_series ADD CONSTRAINT number_series_doc_type_check CHECK (doc_type IN ('invoice', 'credit_note', 'receipt'));
-- buy agreements and their lines are left (side 'buy' existed before 046); only the vehicle column goes
ALTER TABLE inventory.usage DROP COLUMN IF EXISTS buy_source;
ALTER TABLE inventory.agreement_lines DROP COLUMN IF EXISTS vehicleid;
