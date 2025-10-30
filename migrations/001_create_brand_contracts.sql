-- Migration: Create brand_contracts table for quantity commitments
-- Purpose: Separate access control from pricing for agreement-required services
-- Date: 2025-10-30

-- Create brand_contracts table
CREATE TABLE inventory.brand_contracts (
    contract_id SERIAL PRIMARY KEY,
    brand_id INTEGER NOT NULL,
    service_item_id INTEGER NOT NULL,
    committed_qty INTEGER NOT NULL,
    committed_rate NUMERIC(15,4),
    from_date DATE NOT NULL DEFAULT CURRENT_DATE,
    to_date DATE,
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    created_by INTEGER,
    updated_by INTEGER,
    contract_reference VARCHAR(255),
    approval_status VARCHAR(50) DEFAULT 'active',
    
    -- Constraints
    CONSTRAINT check_contract_dates CHECK ((to_date IS NULL) OR (from_date <= to_date)),
    CONSTRAINT check_positive_qty CHECK (committed_qty > 0),
    CONSTRAINT check_positive_rate CHECK (committed_rate >= 0),
    
    -- Foreign keys
    CONSTRAINT fk_brand_contracts_brand 
        FOREIGN KEY (brand_id) REFERENCES inventory.brands(brand_id) 
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_brand_contracts_service 
        FOREIGN KEY (service_item_id) REFERENCES inventory.serviceitems(service_item_id) 
        ON UPDATE CASCADE ON DELETE RESTRICT,
    
    -- Unique constraint to prevent duplicate active contracts
    CONSTRAINT uk_brand_service_active 
        UNIQUE (brand_id, service_item_id, is_active) 
        DEFERRABLE INITIALLY DEFERRED
);

-- Add indexes for performance
CREATE INDEX idx_brand_contracts_brand_id ON inventory.brand_contracts(brand_id);
CREATE INDEX idx_brand_contracts_service_id ON inventory.brand_contracts(service_item_id);
CREATE INDEX idx_brand_contracts_active ON inventory.brand_contracts(is_active) WHERE is_active = true;
CREATE INDEX idx_brand_contracts_dates ON inventory.brand_contracts(from_date, to_date);

-- Add updated_at trigger
CREATE OR REPLACE FUNCTION inventory.update_brand_contracts_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER tr_brand_contracts_updated_at
    BEFORE UPDATE ON inventory.brand_contracts
    FOR EACH ROW
    EXECUTE FUNCTION inventory.update_brand_contracts_updated_at();

-- Grant permissions
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE inventory.brand_contracts TO testuser;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE inventory.brand_contracts TO uatuser;
GRANT USAGE ON SEQUENCE inventory.brand_contracts_contract_id_seq TO testuser;
GRANT USAGE ON SEQUENCE inventory.brand_contracts_contract_id_seq TO uatuser;

-- Add comments
COMMENT ON TABLE inventory.brand_contracts IS 'Manages quantity commitments and access control for agreement-required services';
COMMENT ON COLUMN inventory.brand_contracts.committed_qty IS 'Minimum quantity commitment for the contract period';
COMMENT ON COLUMN inventory.brand_contracts.committed_rate IS 'Negotiated rate for this service (optional, can use city rate)';
COMMENT ON COLUMN inventory.brand_contracts.is_active IS 'Controls service access - only one active contract per brand-service combination';