import React, { useState } from 'react';
import {
  Dialog, DialogTitle, DialogContent, DialogActions, Button,
  TextField, Typography, Alert, Box, Divider
} from '@mui/material';
import { BrandPrice } from '../../types/contracts';

interface ActivateContractModalProps {
  open: boolean;
  serviceData: BrandPrice | null;
  onClose: () => void;
  onSubmit: (contractData: ContractFormData) => void;
  loading?: boolean;
  successMessage?: string;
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
}

const ActivateContractModal: React.FC<ActivateContractModalProps> = ({
  open, serviceData, onClose, onSubmit, loading = false, successMessage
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

  // Reset form when modal opens
  React.useEffect(() => {
    if (open && serviceData) {
      console.log('DEBUG - Modal opening with serviceData:', JSON.stringify(serviceData, null, 2));
      setFormData({
        brand_id: serviceData.brand_id,
        service_item_id: serviceData.service_item_id,
        city_id: serviceData.city_id || 0, // Fallback to 0 if undefined
        from_date: '',
        to_date: '',
        committed_rate: serviceData.city_rate,
        committed_qty: 1,
        discount_perc: 0,
        contract_reference: ''
      });
      setErrors({});
    }
  }, [open, serviceData]);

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
    
    if (formData.committed_rate <= 0) {
      newErrors.committed_rate = 'Committed rate must be greater than 0';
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
      console.log('DEBUG - Submitting formData:', formData);
      onSubmit(formData);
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
    const discount = formData.discount_perc || 0;
    return formData.committed_rate * (1 - discount / 100);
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
          Activate Contract
        </Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
          Activate contract for <strong>{serviceData?.service_name}</strong> with <strong>{serviceData?.brand_name}</strong>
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
                label="Committed Rate (₹)"
                type="number"
                value={formData.committed_rate}
                onChange={(e) => handleFieldChange('committed_rate', parseFloat(e.target.value) || 0)}
                error={!!errors.committed_rate}
                helperText={errors.committed_rate || `City rate: ₹${serviceData?.city_rate || 0}`}
                fullWidth
                required
                inputProps={{ min: 0, step: 0.01 }}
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

          {/* Optional Discount */}
          <Box>
            <Typography variant="subtitle2" gutterBottom sx={{ fontWeight: 600 }}>
              Optional Additional Discount
            </Typography>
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
          {loading ? 'Activating...' : 'Activate Contract'}
        </Button>
      </DialogActions>
    </Dialog>
  );
};

export default ActivateContractModal;