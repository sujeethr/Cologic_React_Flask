-- Migration: Add delivered_time column to secondaryorders table
-- Date: 2025-11-11
-- Purpose: Track actual delivery timestamp for mobile app delivery confirmation

-- Add delivered_time column
ALTER TABLE inventory.secondaryorders 
ADD COLUMN IF NOT EXISTS delivered_time timestamp without time zone;

-- Add comment
COMMENT ON COLUMN inventory.secondaryorders.delivered_time IS 'Timestamp when order was delivered by driver (mobile app)';

-- Create index for faster queries on delivered orders
CREATE INDEX IF NOT EXISTS idx_secondaryorders_delivered_time 
ON inventory.secondaryorders(delivered_time) 
WHERE delivered_time IS NOT NULL;

-- Verify the change
SELECT column_name, data_type, is_nullable
FROM information_schema.columns
WHERE table_schema = 'inventory' 
  AND table_name = 'secondaryorders'
  AND column_name = 'delivered_time';
