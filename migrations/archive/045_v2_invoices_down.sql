DROP VIEW inventory.customer_ledger;
DROP VIEW inventory.invoice_balances;
ALTER TABLE inventory.usage DROP CONSTRAINT usage_invoice_line_fk;
UPDATE inventory.usage SET invoice_line_id = NULL, status = 'draft' WHERE invoice_line_id IS NOT NULL OR status = 'confirmed';
DROP TABLE inventory.invoice_allocations, inventory.credit_note_lines, inventory.credit_notes, inventory.receipts,
           inventory.invoice_lines, inventory.invoices, inventory.number_series;
DELETE FROM inventory.settings WHERE setting_code IN ('COMPANY_LEGAL_NAME', 'COMPANY_GSTIN', 'COMPANY_ADDRESS', 'COMPANY_PAN',
                                                      'INVOICE_DEFAULT_TERMS_DAYS', 'INVOICE_BANK_DETAILS');
UPDATE inventory.items SET gst_rate = NULL, hsn_sac = NULL;
