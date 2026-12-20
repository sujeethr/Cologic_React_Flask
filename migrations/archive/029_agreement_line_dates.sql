-- 029: dates on agreement lines, for prices that change inside an agreement (e.g. a rate cut from the 21st).
-- Empty from_date = from the agreement's start; empty to_date = open-ended. A price change = close the old line
-- (to_date) and add a new one from the next day. Pricing and seeding use the line in force on the date.
ALTER TABLE inventory.transport_agreement_lines
    ADD COLUMN IF NOT EXISTS from_date date,
    ADD COLUMN IF NOT EXISTS to_date date;
ALTER TABLE inventory.warehouse_agreement_lines
    ADD COLUMN IF NOT EXISTS from_date date,
    ADD COLUMN IF NOT EXISTS to_date date;

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'transport_agreement_lines_dates_chk') THEN
        ALTER TABLE inventory.transport_agreement_lines ADD CONSTRAINT transport_agreement_lines_dates_chk
            CHECK (to_date IS NULL OR from_date IS NULL OR to_date >= from_date);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'warehouse_agreement_lines_dates_chk') THEN
        ALTER TABLE inventory.warehouse_agreement_lines ADD CONSTRAINT warehouse_agreement_lines_dates_chk
            CHECK (to_date IS NULL OR from_date IS NULL OR to_date >= from_date);
    END IF;
END $$;
