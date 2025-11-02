import React, { useState, useEffect } from 'react';
import {
  Dialog, DialogTitle, DialogContent, DialogActions, Button,
  TextField, Autocomplete, Alert, Box, Typography,
  CircularProgress
} from '@mui/material';
import { BrandPrice } from '../../types/contracts';
import apiService from '../../services/api';

interface BrandPriceModalProps {
  open: boolean;
  mode: 'edit' | 'duplicate';
  priceData: BrandPrice | null;
  onClose: () => void;
  onSubmit: (data: any) => void;
  submitLoading?: boolean;
  successMessage?: string;
}

interface DropdownOption {
  Key: string;
  Value: string;
}

const BrandPriceModal: React.FC<BrandPriceModalProps> = ({
  open, mode, priceData, onClose, onSubmit, submitLoading = false, successMessage
}) => {
  const [formData, setFormData] = useState({
    brand_id: 0,
    brand_name: '',
    service_item_id: 0,
    service_item_name: '',
    category: '',
    city_id: 0,
    city_name: '',
    city_rate: 0,
    discount_perc: 0,
    effective_price: 0,
    from_date: '',
    to_date: '',
    contract_reference: '',
    scheduledDiscountId: null as number | null,
    isEditingScheduled: false
  });

  const [brands, setBrands] = useState<DropdownOption[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hasChanges, setHasChanges] = useState(false);
  const [originalFormData, setOriginalFormData] = useState<any>(null);

  // Helper function to get default dates
  const getDefaultDates = () => {
    const tomorrow = new Date();
    tomorrow.setDate(tomorrow.getDate() + 1);
    return {
      from_date: tomorrow.toISOString().split('T')[0],
      to_date: '2030-03-31'
    };
  };

  // Load scheduled discount context and set form data accordingly
  const loadDiscountContext = async (brandId: number, serviceId: number) => {
    try {
      const response = await apiService.get(`/contracts/brand-discount-context/${brandId}/${serviceId}`) as any;
      
      if (response.data.hasScheduledDiscount) {
        // Pre-fill with existing scheduled discount data
        return {
          discount_perc: response.data.discount_perc,
          from_date: response.data.from_date,
          to_date: response.data.to_date,
          contract_reference: response.data.contract_reference,
          scheduledDiscountId: response.data.brand_price_list_id,
          isEditingScheduled: true
        };
      } else {
        // Use default dates for new discount
        const defaultDates = getDefaultDates();
        return {
          discount_perc: priceData?.discount_perc || 0,
          from_date: defaultDates.from_date,
          to_date: defaultDates.to_date,
          contract_reference: priceData?.discount_reference || '',
          scheduledDiscountId: null,
          isEditingScheduled: false
        };
      }
    } catch (error) {
      console.error('Error loading discount context:', error);
      // Fallback to default dates
      const defaultDates = getDefaultDates();
      return {
        discount_perc: priceData?.discount_perc || 0,
        from_date: defaultDates.from_date,
        to_date: defaultDates.to_date,
        contract_reference: priceData?.discount_reference || '',
        scheduledDiscountId: null,
        isEditingScheduled: false
      };
    }
  };

  // Reset form when modal opens/closes or data changes
  useEffect(() => {
    if (open && priceData) {
      const initializeForm = async () => {
        setLoading(true);
        
        const discountContext = await loadDiscountContext(priceData.brand_id, priceData.service_item_id);
        
        // Calculate effective price based on discount and city rate
        const calculatedEffectivePrice = priceData.city_rate * (1 - discountContext.discount_perc / 100);
        
        const initialData = {
          brand_id: priceData.brand_id,
          brand_name: priceData.brand_name,
          service_item_id: priceData.service_item_id,
          service_item_name: priceData.service_name,
          category: priceData.category,
          city_id: priceData.city_id || 0,
          city_name: priceData.city_name || '',
          city_rate: priceData.city_rate,
          discount_perc: discountContext.discount_perc,
          effective_price: Math.round(calculatedEffectivePrice * 100) / 100,
          from_date: discountContext.from_date,
          to_date: discountContext.to_date,
          contract_reference: discountContext.contract_reference,
          scheduledDiscountId: discountContext.scheduledDiscountId,
          isEditingScheduled: discountContext.isEditingScheduled
        };
        
        setFormData(initialData);
        setOriginalFormData(initialData);
        setHasChanges(false);
        setLoading(false);
      };
      
      initializeForm();
    } else if (open) {
      const defaultDates = getDefaultDates();
      
      // Reset for new entry  
      const newData = {
        brand_id: 0,
        brand_name: '',
        service_item_id: 0,
        service_item_name: '',
        category: '',
        city_id: 0,
        city_name: '',
        city_rate: 0,
        discount_perc: 0,
        effective_price: 0,
        from_date: defaultDates.from_date,
        to_date: defaultDates.to_date,
        contract_reference: '',
        scheduledDiscountId: null as number | null,
        isEditingScheduled: false
      };
      
      setFormData(newData);
      setOriginalFormData(newData);
      setHasChanges(false);
    }
    
    setError(null);
  }, [open, priceData, mode]);

  // Load dropdown data
  useEffect(() => {
    if (open) {
      loadDropdownData();
    }
  }, [open]);

  const loadDropdownData = async () => {
    setLoading(true);
    try {
      const brandsRes: any = await apiService.get('/orders/dropdown/brands');
      setBrands(brandsRes.data || []);
    } catch (err) {
      console.error('Error loading dropdown data:', err);
      setError('Failed to load form data');
    } finally {
      setLoading(false);
    }
  };

  // Handle discount percentage change
  const handleDiscountChange = (discount: number) => {
    const effective = formData.city_rate * (1 - discount / 100);
    setFormData(prev => ({
      ...prev,
      discount_perc: discount,
      effective_price: Math.round(effective * 100) / 100
    }));
  };

  // Handle effective price change
  const handleEffectivePriceChange = (price: number) => {
    if (formData.city_rate > 0) {
      const discount = ((formData.city_rate - price) / formData.city_rate) * 100;
      setFormData(prev => ({
        ...prev,
        effective_price: price,
        discount_perc: Math.max(0, Math.min(100, Math.round(discount * 100) / 100))
      }));
    }
  };

  const handleSubmit = () => {
    if (!formData.brand_id || !formData.service_item_id || !formData.from_date) {
      setError('Please fill in all required fields');
      return;
    }

    if (formData.discount_perc < 0 || formData.discount_perc > 100) {
      setError('Discount percentage must be between 0 and 100');
      return;
    }

    onSubmit({
      brand_id: formData.brand_id,
      service_item_id: formData.service_item_id,
      city_id: formData.city_id,
      discount_perc: formData.discount_perc,
      from_date: formData.from_date,
      to_date: formData.to_date || null,
      contract_reference: formData.contract_reference,
      // Temporal context for backend processing
      scheduledDiscountId: formData.scheduledDiscountId,
      isEditingScheduled: formData.isEditingScheduled
    });
  };

  const handleClose = () => {
    setError(null);
    onClose();
  };

  return (
    <Dialog open={open} onClose={handleClose} maxWidth="md" fullWidth>
      <DialogTitle>
        {formData.isEditingScheduled ? `Edit Scheduled Discount${formData.city_name ? ` for ${formData.city_name}` : ''}` : 
         mode === 'edit' ? `Edit Brand Discount${formData.city_name ? ` for ${formData.city_name}` : ''}` : 
         `Duplicate Brand Discount${formData.city_name ? ` from ${formData.city_name}` : ''}`}
      </DialogTitle>
      
      <DialogContent>
        {loading && (
          <Box sx={{ display: 'flex', justifyContent: 'center', p: 2 }}>
            <CircularProgress />
          </Box>
        )}

        {successMessage && (
          <Alert severity="success" sx={{ mb: 2 }}>
            {successMessage}
          </Alert>
        )}

        {error && (
          <Alert severity="error" sx={{ mb: 2 }}>
            {error}
          </Alert>
        )}

        {formData.isEditingScheduled && (
          <Alert severity="info" sx={{ mb: 2 }}>
            📅 Editing existing scheduled discount for {formData.brand_name} - {formData.service_item_name}. 
            Changes will update the existing future discount record.
          </Alert>
        )}

        <Alert severity="success" sx={{ mb: 2 }}>
          💡 Brand discounts remain active indefinitely until manually updated. All future contracts for this brand+service will inherit this discount.
        </Alert>

        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2, mt: 1 }}>
          {/* First Row - Brand and Service Item */}
          <Box sx={{ display: 'flex', gap: 2 }}>
            <Box sx={{ flex: 1 }}>
              {mode === 'edit' ? (
                <TextField
                  fullWidth
                  label="Brand"
                  value={formData.brand_name || ''}
                  disabled
                  variant="outlined"
                />
              ) : (
                <Autocomplete
                  value={brands.find(brand => brand.Key === String(formData.brand_id)) || null}
                  onChange={(event, newValue) => {
                    setFormData(prev => ({
                      ...prev,
                      brand_id: newValue ? parseInt(newValue.Key) : 0,
                      brand_name: newValue?.Value || ''
                    }));
                  }}
                  options={brands}
                  getOptionLabel={(option) => option.Value}
                  renderInput={(params) => (
                    <TextField
                      {...params}
                      label="Brand *"
                      variant="outlined"
                    />
                  )}
                />
              )}
            </Box>

            <Box sx={{ flex: 1 }}>
              <TextField
                fullWidth
                label="Service Item"
                value={formData.service_item_name || ''}
                disabled
                variant="outlined"
              />
            </Box>
          </Box>

          {/* Second Row - Category, City, and City Rate */}
          <Box sx={{ display: 'flex', gap: 2 }}>
            <TextField
              label="Category"
              value={formData.category || ''}
              disabled
              variant="outlined"
              sx={{ flex: 1 }}
            />

            <TextField
              label="City"
              value={formData.city_name || ''}
              disabled
              variant="outlined"
              sx={{ flex: 1 }}
            />
            
            <TextField
              label="City Rate (Base Price)"
              value={`₹${formData.city_rate.toLocaleString()}`}
              disabled
              variant="outlined"
              sx={{ flex: 1 }}
            />
          </Box>

          {/* Third Row - Discount and Effective Price (Dual Input) */}
          <Box sx={{ display: 'flex', gap: 2, alignItems: 'center' }}>
            <TextField
              label="Discount *"
              type="text"
              value={formData.discount_perc || ''}
              onChange={(e) => {
                const value = e.target.value;
                // Allow empty string, numbers, and decimal points
                if (value === '' || /^\d*\.?\d*$/.test(value)) {
                  handleDiscountChange(value === '' ? 0 : parseFloat(value) || 0);
                }
              }}
              variant="outlined"
              sx={{ flex: 1 }}
              InputProps={{
                endAdornment: <span style={{ marginLeft: '8px', color: '#666' }}>%</span>
              }}
            />
            
            <Typography variant="h6" sx={{ mx: 1 }}>⟷</Typography>
            
            <TextField
              label="Effective Price *"
              type="number"
              value={formData.effective_price}
              onChange={(e) => handleEffectivePriceChange(parseFloat(e.target.value) || 0)}
              variant="outlined"
              sx={{ flex: 1 }}
              inputProps={{ step: 0.01, min: 0 }}
            />
          </Box>

          {/* Fourth Row - From Date */}
          <TextField
            label="From Date *"
            type="date"
            value={formData.from_date || ''}
            onChange={(e) => setFormData(prev => ({
              ...prev,
              from_date: e.target.value
            }))}
            variant="outlined"
            InputLabelProps={{ shrink: true }}
            helperText="Discount will be effective from this date onwards"
          />

          <TextField
            fullWidth
            label="Contract Reference"
            value={formData.contract_reference || ''}
            onChange={(e) => setFormData(prev => ({
              ...prev,
              contract_reference: e.target.value
            }))}
            variant="outlined"
          />

          {/* Calculation Display */}
          <Box sx={{ 
            bgcolor: 'grey.100', 
            p: 2, 
            borderRadius: 1,
            border: '1px dashed',
            borderColor: 'grey.400'
          }}>
            <Typography variant="body2" color="text.secondary">
              <strong>Calculation:</strong> ₹{formData.city_rate.toLocaleString()} × (1 - {formData.discount_perc}% / 100) = <strong>₹{formData.effective_price.toLocaleString()}</strong>
            </Typography>
          </Box>
        </Box>
      </DialogContent>

      <DialogActions>
        <Button onClick={handleClose}>Cancel</Button>
        <Button 
          onClick={handleSubmit} 
          variant="contained" 
          disabled={submitLoading || loading}
        >
          {submitLoading ? <CircularProgress size={20} /> : (mode === 'edit' ? 'Update' : 'Create')}
        </Button>
      </DialogActions>
    </Dialog>
  );
};

export default BrandPriceModal;