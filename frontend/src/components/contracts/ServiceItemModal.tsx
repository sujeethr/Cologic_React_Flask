import React, { useState, useEffect } from 'react';
import {
  Dialog, DialogTitle, DialogContent, DialogActions, Button,
  TextField, Autocomplete, Alert, Box, Typography, FormControlLabel, Switch,
  CircularProgress
} from '@mui/material';
import { ServiceItem, ServiceCategory } from '../../types/contracts';
import apiService from '../../services/api';

interface ServiceItemModalProps {
  open: boolean;
  mode: 'add' | 'edit';
  itemData: ServiceItem | null;
  onClose: () => void;
  onSubmit: (data: any) => void;
  submitLoading?: boolean;
  successMessage?: string;
}

const ServiceItemModal: React.FC<ServiceItemModalProps> = ({
  open, mode, itemData, onClose, onSubmit, submitLoading = false, successMessage
}) => {
  const [formData, setFormData] = useState({
    name: '',
    category_id: null as number | null,
    rate_agmt_reqd: false,
    qty_agmt_reqd: false,
    is_active: true
  });

  const [categories, setCategories] = useState<ServiceCategory[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Load categories when modal opens
  useEffect(() => {
    if (open) {
      loadCategories();
    }
  }, [open]);

  // Initialize form data when modal opens or data changes
  useEffect(() => {
    if (open) {
      if (mode === 'edit' && itemData) {
        setFormData({
          name: itemData.name,
          category_id: itemData.category_id,
          rate_agmt_reqd: itemData.rate_agmt_reqd || false,
          qty_agmt_reqd: itemData.qty_agmt_reqd || false,
          is_active: itemData.is_active
        });
      } else {
        // Reset form for add mode
        setFormData({
          name: '',
          category_id: null,
          rate_agmt_reqd: false,
          qty_agmt_reqd: false,
          is_active: true
        });
      }
      setError(null);
    }
  }, [open, mode, itemData]);

  const loadCategories = async () => {
    setLoading(true);
    try {
      const response: any = await apiService.get('/contracts/service-categories');
      setCategories(response.data || []);
    } catch (err) {
      setError('Failed to load categories');
      console.error('Error loading categories:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleClose = () => {
    setFormData({
      name: '',
      category_id: null,
      rate_agmt_reqd: false,
      qty_agmt_reqd: false,
      is_active: true
    });
    setError(null);
    onClose();
  };

  const handleSubmit = async () => {
    // Validate required fields
    if (!formData.name.trim()) {
      setError('Service name is required');
      return;
    }

    if (!formData.category_id) {
      setError('Category is required');
      return;
    }

    try {
      await onSubmit(formData);
    } catch (error: any) {
      setError(error.message || 'Failed to save service item');
    }
  };

  const getModalTitle = () => {
    return mode === 'edit' ? 'Edit Service Item' : 'Add Service Item';
  };

  const selectedCategory = categories.find(cat => cat.id === formData.category_id);

  return (
    <Dialog 
      open={open} 
      onClose={handleClose}
      maxWidth="md"
      fullWidth
      PaperProps={{
        sx: { minHeight: '500px' }
      }}
    >
      <DialogTitle sx={{ 
        bgcolor: 'primary.main', 
        color: 'white', 
        py: 2,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between'
      }}>
        <Typography variant="h6" component="div">
          {getModalTitle()}
        </Typography>
        {(submitLoading || loading) && <CircularProgress size={24} sx={{ color: 'white' }} />}
      </DialogTitle>

      <DialogContent sx={{ pt: 4, pb: 3, px: 4 }}>
        {error && (
          <Alert severity="error" sx={{ mb: 3 }}>
            {error}
          </Alert>
        )}

        {successMessage && (
          <Alert severity="success" sx={{ mb: 3 }}>
            {successMessage}
          </Alert>
        )}

        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          {/* Service Information Section */}
          <Box sx={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
            <Typography variant="h6" sx={{ color: 'text.primary', fontWeight: 600, mb: 1 }}>
              Service Information
            </Typography>
            
            <Box sx={{ display: 'flex', gap: 3 }}>
              <TextField
                fullWidth
                label="Service Name *"
                value={formData.name}
                onChange={(e) => setFormData(prev => ({
                  ...prev,
                  name: e.target.value
                }))}
                variant="outlined"
                disabled={submitLoading || loading}
                sx={{ flex: 1.5 }}
              />

              <Autocomplete
                fullWidth
                options={categories}
                getOptionLabel={(option) => option.name}
                value={selectedCategory || null}
                onChange={(_, newValue) => {
                  setFormData(prev => ({
                    ...prev,
                    category_id: newValue?.id || null
                  }));
                }}
                loading={loading}
                disabled={submitLoading || loading}
                renderInput={(params) => (
                  <TextField
                    {...params}
                    label="Category *"
                    variant="outlined"
                  />
                )}
                sx={{ flex: 1 }}
              />
            </Box>
          </Box>

          {/* Agreement Requirements Section */}
          <Box sx={{ 
            bgcolor: 'grey.50', 
            p: 3, 
            borderRadius: 2,
            border: '1px solid',
            borderColor: 'grey.300'
          }}>
            <Typography variant="h6" sx={{ mb: 3, fontWeight: 600, color: 'text.primary' }}>
              Agreement Requirements
            </Typography>
            <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
              <FormControlLabel
                control={
                  <Switch
                    checked={formData.rate_agmt_reqd}
                    onChange={(e) => setFormData(prev => ({
                      ...prev,
                      rate_agmt_reqd: e.target.checked
                    }))}
                    disabled={submitLoading || loading}
                  />
                }
                label={
                  <Typography variant="body1" sx={{ fontWeight: 500 }}>
                    Rate Agreement Required
                  </Typography>
                }
                sx={{ ml: 0, mb: 1 }}
              />
              <FormControlLabel
                control={
                  <Switch
                    checked={formData.qty_agmt_reqd}
                    onChange={(e) => setFormData(prev => ({
                      ...prev,
                      qty_agmt_reqd: e.target.checked
                    }))}
                    disabled={submitLoading || loading}
                  />
                }
                label={
                  <Typography variant="body1" sx={{ fontWeight: 500 }}>
                    Quantity Agreement Required
                  </Typography>
                }
                sx={{ ml: 0 }}
              />
            </Box>
          </Box>

          {/* Third Row - Active Status */}
          <FormControlLabel
            control={
              <Switch
                checked={formData.is_active}
                onChange={(e) => setFormData(prev => ({
                  ...prev,
                  is_active: e.target.checked
                }))}
                disabled={submitLoading || loading}
              />
            }
            label="Active"
          />

          {/* Information Box */}
          <Box sx={{ 
            bgcolor: 'grey.100', 
            p: 2, 
            borderRadius: 1,
            border: '1px dashed',
            borderColor: 'grey.400'
          }}>
            <Typography variant="body2" color="text.secondary">
              <strong>Note:</strong> Service items with agreement requirements will need contracts 
              before being available for pricing.
            </Typography>
          </Box>
        </Box>
      </DialogContent>

      <DialogActions sx={{ 
        p: 3, 
        gap: 2, 
        borderTop: '1px solid', 
        borderTopColor: 'grey.200',
        justifyContent: 'flex-end'
      }}>
        <Button 
          onClick={handleClose} 
          disabled={submitLoading}
          variant="outlined"
          sx={{ minWidth: 100 }}
        >
          Cancel
        </Button>
        <Button 
          onClick={handleSubmit} 
          variant="contained" 
          disabled={submitLoading || loading || !formData.name.trim() || !formData.category_id}
          sx={{ minWidth: 100 }}
        >
          {submitLoading ? 'Saving...' : (mode === 'edit' ? 'Update' : 'Create')}
        </Button>
      </DialogActions>
    </Dialog>
  );
};

export default ServiceItemModal;