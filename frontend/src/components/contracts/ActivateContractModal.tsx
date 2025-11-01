import React, { useState, useEffect } from 'react';
import {
  Dialog, DialogTitle, DialogContent, DialogActions, Button,
  TextField, Typography, Alert, Box, Divider
} from '@mui/material';
import { BrandPrice } from '../../types/contracts';
import apiService from '../../services/api';

interface ActivateContractModalProps {
  open: boolean;
  serviceData: BrandPrice | null;
  onClose: () => void;
  onSubmit: (contractData: ContractFormData) => void;
  loading?: boolean;
  successMessage?: string;
  editMode?: boolean;
}

interface ContractFormData {
  brand_id: number;
  service_item_id: number;
  city_id: number;
  from_date: string;
  to_date: string;
  committed_rate: number;
  committed_qty: number;
  discount_perc?: number;
  contract_reference?: string;
  // Date coordination fields
  coordinate_discount_date?: boolean;
  new_discount_start_date?: string;
  // Edit mode fields
  editMode?: boolean;
  contract_id?: number;
}

const ActivateContractModal: React.FC<ActivateContractModalProps> = ({
  open, serviceData, onClose, onSubmit, loading = false, successMessage, editMode = false
}) => {
  const [formData, setFormData] = useState<ContractFormData>({
    brand_id: 0,
    service_item_id: 0,
    city_id: 0,
    from_date: '',
    to_date: '',
    committed_rate: 0,
    committed_qty: 1,
    discount_perc: 0,
    contract_reference: ''
  });

  const [errors, setErrors] = useState<{[key: string]: string}>({});
  
  // Use existing discount data from serviceData (no separate API call needed)
  const existingDiscounts = React.useMemo(() => {
    if (!serviceData) return { current: null, future: null };
    
    const current = serviceData.discount_perc > 0 ? {
      discount_perc: serviceData.discount_perc,
      from_date: serviceData.from_date,
      to_date: serviceData.to_date
    } : null;
    
    const future = serviceData.future_discount_perc > 0 ? {
      discount_perc: serviceData.future_discount_perc,
      from_date: serviceData.future_from_date,
      to_date: serviceData.future_to_date
    } : null;
    
    return { current, future };
  }, [serviceData]);

  // Reset form when modal opens
  React.useEffect(() => {
    if (open && serviceData) {
      if (editMode) {
        // Pre-populate with existing contract data for editing
        setFormData({
          brand_id: serviceData.brand_id,
          service_item_id: serviceData.service_item_id,
          city_id: serviceData.city_id || 0,
          from_date: serviceData.contract_from || '',
          to_date: serviceData.contract_to || '',
          committed_rate: serviceData.committed_rate || serviceData.city_rate,
          committed_qty: serviceData.committed_qty || 1,
          discount_perc: existingDiscounts.future?.discount_perc || existingDiscounts.current?.discount_perc || 0,
          contract_reference: serviceData.contract_reference || ''
        });
      } else {
        // Initialize for new contract creation
        setFormData({
          brand_id: serviceData.brand_id,
          service_item_id: serviceData.service_item_id,
          city_id: serviceData.city_id || 0,
          from_date: '',
          to_date: '',
          committed_rate: serviceData.city_rate,
          committed_qty: 1,
          discount_perc: 0,
          contract_reference: ''
        });
      }
      setErrors({});
    }
  }, [open, serviceData, editMode, existingDiscounts]);



  const handleFieldChange = (field: keyof ContractFormData, value: any) => {
    setFormData(prev => ({ ...prev, [field]: value }));
    
    // Clear error when user starts typing
    if (errors[field]) {
      setErrors(prev => ({ ...prev, [field]: '' }));
    }
  };

  const validateForm = (): boolean => {
    const newErrors: {[key: string]: string} = {};
    
    if (!formData.from_date) {
      newErrors.from_date = 'Contract start date is required';
    }
    
    if (!formData.to_date) {
      newErrors.to_date = 'Contract end date is required';
    }
    
    if (formData.from_date && formData.to_date) {
      if (new Date(formData.from_date) >= new Date(formData.to_date)) {
        newErrors.to_date = 'End date must be after start date';
      }
    }
    
    if (formData.committed_qty <= 0) {
      newErrors.committed_qty = 'Committed quantity must be greater than 0';
    }
    
    if (formData.discount_perc && (formData.discount_perc < 0 || formData.discount_perc > 100)) {
      newErrors.discount_perc = 'Discount percentage must be between 0 and 100';
    }
    
    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleSubmit = () => {
    if (validateForm()) {
      let submissionData = {
        ...formData,
        committed_rate: calculateEffectiveRate(), // Use effective rate (after discount) as committed rate
        editMode: editMode, // Add edit mode flag
        contract_id: serviceData?.contract_id // Add contract ID for updates
      };

      // Smart date coordination: If contract starts before future discount, coordinate the dates
      if (existingDiscounts.future && formData.from_date) {
        const contractStartDate = new Date(formData.from_date);
        const futureDiscountDate = new Date(existingDiscounts.future.from_date || '');
        
        if (contractStartDate < futureDiscountDate) {
          console.log('📅 Date coordination needed:', {
            contractStart: formData.from_date,
            currentFutureStart: existingDiscounts.future.from_date,
            action: 'Moving brandpricelist transition earlier'
          });
          
          // Add coordination data for backend to adjust brandpricelist dates
          submissionData = {
            ...submissionData,
            // Signal backend to coordinate brandpricelist transition date
            coordinate_discount_date: true,
            new_discount_start_date: formData.from_date, // Move future discount to contract start
            discount_perc: existingDiscounts.future.discount_perc // Use existing discount %
          };
        }
      }
      
      onSubmit(submissionData);
    }
  };

  const handleClose = () => {
    setFormData({
      brand_id: 0,
      service_item_id: 0,
      city_id: 0,
      from_date: '',
      to_date: '',
      committed_rate: 0,
      committed_qty: 1,
      discount_perc: 0,
      contract_reference: ''
    });
    setErrors({});
    onClose();
  };

  const calculateEffectiveRate = () => {
    // Use existing discount if available, otherwise use form discount
    let discount = 0;
    
    if (existingDiscounts.future) {
      // Future discount exists - always use it since contract will inherit this structure
      discount = existingDiscounts.future.discount_perc;
    } else if (existingDiscounts.current) {
      // Only current discount exists
      discount = existingDiscounts.current.discount_perc;
    } else {
      // No existing discounts - use form discount
      discount = formData.discount_perc || 0;
    }
    
    const effectiveRate = formData.committed_rate * (1 - discount / 100);
    
    console.log('💰 Rate calculation:', {
      cityRate: formData.committed_rate,
      discount,
      calculation: `${formData.committed_rate} * (1 - ${discount}/100)`,
      effectiveRate,
      existingDiscounts
    });
    
    return effectiveRate;
  };

  return (
    <Dialog 
      open={open} 
      onClose={handleClose} 
      maxWidth="md" 
      fullWidth
      PaperProps={{ sx: { minHeight: '600px' } }}
    >
      <DialogTitle>
        <Typography variant="h6" component="div">
          {editMode ? 'Edit Contract' : 'Activate Contract'}
        </Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
          {editMode ? 'Edit' : 'Activate'} contract for <strong>{serviceData?.service_name}</strong> with <strong>{serviceData?.brand_name}</strong>
        </Typography>
      </DialogTitle>
      
      <DialogContent>
        {successMessage && (
          <Alert severity="success" sx={{ mb: 2 }}>
            {successMessage}
          </Alert>
        )}
        
        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
          {/* Contract Duration */}
          <Box>
            <Typography variant="subtitle2" gutterBottom sx={{ fontWeight: 600 }}>
              Contract Duration
            </Typography>
            <Box sx={{ display: 'flex', gap: 2, mt: 1 }}>
              <TextField
                label="Contract Start Date"
                type="date"
                value={formData.from_date}
                onChange={(e) => handleFieldChange('from_date', e.target.value)}
                error={!!errors.from_date}
                helperText={errors.from_date}
                fullWidth
                required
                InputLabelProps={{ shrink: true }}
              />
              <TextField
                label="Contract End Date"
                type="date"
                value={formData.to_date}
                onChange={(e) => handleFieldChange('to_date', e.target.value)}
                error={!!errors.to_date}
                helperText={errors.to_date}
                fullWidth
                required
                InputLabelProps={{ shrink: true }}
              />
            </Box>
          </Box>

          <Divider />

          {/* Rate and Quantity */}
          <Box>
            <Typography variant="subtitle2" gutterBottom sx={{ fontWeight: 600 }}>
              Rate and Quantity Commitment
            </Typography>
            <Box sx={{ display: 'flex', gap: 2, mt: 1 }}>
              <TextField
                label="City Rate (₹)"
                value={`₹${formData.committed_rate.toLocaleString()}`}
                disabled
                fullWidth
                helperText="Base city rate (read-only)"
              />
              <TextField
                label="Committed Quantity"
                type="number"
                value={formData.committed_qty}
                onChange={(e) => handleFieldChange('committed_qty', parseInt(e.target.value) || 0)}
                error={!!errors.committed_qty}
                helperText={errors.committed_qty || 'Minimum quantity commitment'}
                fullWidth
                required
                inputProps={{ min: 1 }}
              />
            </Box>
          </Box>

          <Divider />

          {/* Discount Information */}
          <Box>
            <Typography variant="subtitle2" gutterBottom sx={{ fontWeight: 600 }}>
              Discount Information
            </Typography>
            
            {(() => {
              console.log('🎨 Rendering discount UI:', { 
                existingDiscounts, 
                hasExisting: !!(existingDiscounts.current || existingDiscounts.future),
                serviceData: serviceData ? {
                  discount_perc: serviceData.discount_perc,
                  future_discount_perc: serviceData.future_discount_perc
                } : null
              });
              return (existingDiscounts.current || existingDiscounts.future);
            })() ? (
              // Show existing discounts as read-only
              <Box>
                <Alert severity="info" sx={{ mb: 2 }}>
                  Existing discounts found for {serviceData?.brand_name} - {serviceData?.service_name}. 
                  Contract will inherit this discount structure.
                </Alert>
                
                {existingDiscounts.current && (
                  <Box sx={{ mb: 2, p: 2, bgcolor: 'grey.50', borderRadius: 1 }}>
                    <Typography variant="body2" sx={{ fontWeight: 600, mb: 1 }}>Current Discount:</Typography>
                    <Typography variant="body2">
                      {existingDiscounts.current.discount_perc}% discount
                      {existingDiscounts.current.from_date && ` (from ${existingDiscounts.current.from_date})`}
                      {existingDiscounts.current.to_date && ` (until ${existingDiscounts.current.to_date})`}
                    </Typography>
                  </Box>
                )}
                
                {existingDiscounts.future && (
                  <Box sx={{ mb: 2, p: 2, bgcolor: 'primary.50', borderRadius: 1 }}>
                    <Typography variant="body2" sx={{ fontWeight: 600, mb: 1 }}>Scheduled Discount:</Typography>
                    <Typography variant="body2">
                      {existingDiscounts.future.discount_perc}% discount from {existingDiscounts.future.from_date}
                      {existingDiscounts.future.to_date && ` until ${existingDiscounts.future.to_date}`}
                    </Typography>
                  </Box>
                )}
                
                <TextField
                  label="Effective Rate (₹)"
                  value={`₹${calculateEffectiveRate().toLocaleString()}`}
                  fullWidth
                  disabled
                  helperText="Rate includes existing discount structure"
                />
              </Box>
            ) : (
              // Allow new discount creation when no existing discounts
              <Box sx={{ display: 'flex', gap: 2, mt: 1 }}>
                <TextField
                  label="Discount Percentage (%)"
                  type="number"
                  value={formData.discount_perc}
                  onChange={(e) => handleFieldChange('discount_perc', parseFloat(e.target.value) || 0)}
                  error={!!errors.discount_perc}
                  helperText={errors.discount_perc || 'Additional discount on committed rate (optional)'}
                  fullWidth
                  inputProps={{ min: 0, max: 100, step: 0.1 }}
                />
                <TextField
                  label="Effective Rate (₹)"
                  value={`₹${calculateEffectiveRate().toLocaleString()}`}
                  fullWidth
                  disabled
                  helperText="Final rate after discount"
                />
              </Box>
            )}
          </Box>
          
          <TextField
            label="Contract Reference"
            value={formData.contract_reference}
            onChange={(e) => handleFieldChange('contract_reference', e.target.value)}
            fullWidth
            placeholder="Optional contract reference number"
            helperText="Internal reference for this contract"
          />

          {/* Summary */}
          <Box sx={{ bgcolor: 'grey.50', p: 2, borderRadius: 1 }}>
            <Typography variant="subtitle2" gutterBottom>
              Contract Summary
            </Typography>
            <Typography variant="body2" color="text.secondary">
              Service: <strong>{serviceData?.service_name}</strong><br />
              Duration: <strong>{formData.from_date || 'Not selected'} to {formData.to_date || 'Not selected'}</strong><br />
              Rate: <strong>₹{calculateEffectiveRate().toLocaleString()}</strong> (Base: ₹{formData.committed_rate}, Discount: {formData.discount_perc || 0}%)<br />
              Minimum Quantity: <strong>{formData.committed_qty}</strong>
            </Typography>
          </Box>
        </Box>
      </DialogContent>
      
      <DialogActions sx={{ px: 3, py: 2 }}>
        <Button onClick={handleClose} disabled={loading}>
          Cancel
        </Button>
        <Button 
          onClick={handleSubmit} 
          variant="contained" 
          disabled={loading || !formData.from_date || !formData.to_date}
        >
          {loading ? (editMode ? 'Updating...' : 'Activating...') : (editMode ? 'Update Contract' : 'Activate Contract')}
        </Button>
      </DialogActions>
    </Dialog>
  );
};

export default ActivateContractModal;