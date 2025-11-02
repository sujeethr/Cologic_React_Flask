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
          {/* Basic Information Section */}
          <Box>
            <Typography variant="h6" sx={{ mb: 3, fontWeight: 600, color: 'text.primary' }}>
              Basic Information
            </Typography>
            <Box sx={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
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
            </Box>
          </Box>

          {/* Status Section */}
          <Box sx={{ 
            bgcolor: 'grey.50', 
            p: 3, 
            borderRadius: 2,
            border: '1px solid',
            borderColor: 'grey.300'
          }}>
            <Typography variant="h6" sx={{ mb: 2, fontWeight: 600, color: 'text.primary' }}>
              Status
            </Typography>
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
              label={
                <Typography variant="body1" sx={{ fontWeight: 500 }}>
                  Active
                </Typography>
              }
              sx={{ ml: 0 }}
            />
          </Box>

          {/* Information Note */}
          <Box sx={{ 
            bgcolor: 'info.light', 
            p: 3, 
            borderRadius: 2,
            border: '1px dashed',
            borderColor: 'info.main',
            '& .MuiTypography-root': {
              color: 'info.contrastText'
            }
          }}>
            <Typography variant="body2" sx={{ fontWeight: 500 }}>
              <strong>Note:</strong> Service categories are used to organize service items. 
              Inactive categories will not be available for new service items.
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
          disabled={submitLoading || loading || !formData.name.trim()}
          sx={{ minWidth: 100 }}
        >
          {submitLoading ? 'Saving...' : (mode === 'edit' ? 'Update' : 'Create')}
        </Button>
      </DialogActions>
    </Dialog>
  );
};

export default ServiceCategoryModal;