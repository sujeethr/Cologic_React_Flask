import React, { useState, useEffect } from 'react';
import {
  Dialog, DialogTitle, DialogContent, DialogActions, Button,
  TextField, Alert, Box, Typography, FormControlLabel, Switch,
  CircularProgress
} from '@mui/material';
import { ServiceCategory } from '../../types/contracts';

interface ServiceCategoryModalProps {
  open: boolean;
  mode: 'add' | 'edit';
  categoryData: ServiceCategory | null;
  onClose: () => void;
  onSubmit: (data: any) => void;
  submitLoading?: boolean;
  successMessage?: string;
}

const ServiceCategoryModal: React.FC<ServiceCategoryModalProps> = ({
  open, mode, categoryData, onClose, onSubmit, submitLoading = false, successMessage
}) => {
  const [formData, setFormData] = useState({
    name: '',
    description: '',
    is_active: true
  });

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Initialize form data when modal opens or data changes
  useEffect(() => {
    if (open) {
      if (mode === 'edit' && categoryData) {
        setFormData({
          name: categoryData.name,
          description: categoryData.description || '',
          is_active: categoryData.is_active
        });
      } else {
        // Reset form for add mode
        setFormData({
          name: '',
          description: '',
          is_active: true
        });
      }
      setError(null);
    }
  }, [open, mode, categoryData]);

  const handleClose = () => {
    setFormData({
      name: '',
      description: '',
      is_active: true
    });
    setError(null);
    onClose();
  };

  const handleSubmit = async () => {
    // Validate required fields
    if (!formData.name.trim()) {
      setError('Category name is required');
      return;
    }

    try {
      await onSubmit(formData);
    } catch (error: any) {
      setError(error.message || 'Failed to save category');
    }
  };

  const getModalTitle = () => {
    return mode === 'edit' ? 'Edit Service Category' : 'Add Service Category';
  };

  return (
    <Dialog 
      open={open} 
      onClose={handleClose}
      maxWidth="sm"
      fullWidth
      PaperProps={{
        sx: { minHeight: '300px' }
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
        {submitLoading && <CircularProgress size={24} sx={{ color: 'white' }} />}
      </DialogTitle>

      <DialogContent sx={{ pt: 3 }}>
        {error && (
          <Alert severity="error" sx={{ mb: 2 }}>
            {error}
          </Alert>
        )}

        {successMessage && (
          <Alert severity="success" sx={{ mb: 2 }}>
            {successMessage}
          </Alert>
        )}

        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          {/* Category Name */}
          <TextField
            fullWidth
            label="Category Name *"
            value={formData.name}
            onChange={(e) => setFormData(prev => ({
              ...prev,
              name: e.target.value
            }))}
            variant="outlined"
            disabled={submitLoading || loading}
          />

          {/* Description */}
          <TextField
            fullWidth
            label="Description"
            value={formData.description}
            onChange={(e) => setFormData(prev => ({
              ...prev,
              description: e.target.value
            }))}
            variant="outlined"
            multiline
            rows={3}
            disabled={submitLoading || loading}
          />

          {/* Active Status */}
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
              <strong>Note:</strong> Service categories are used to organize service items. 
              Inactive categories will not be available for new service items.
            </Typography>
          </Box>
        </Box>
      </DialogContent>

      <DialogActions>
        <Button onClick={handleClose} disabled={submitLoading}>
          Cancel
        </Button>
        <Button 
          onClick={handleSubmit} 
          variant="contained" 
          disabled={submitLoading || loading || !formData.name.trim()}
        >
          {submitLoading ? 'Saving...' : (mode === 'edit' ? 'Update' : 'Create')}
        </Button>
      </DialogActions>
    </Dialog>
  );
};

export default ServiceCategoryModal;