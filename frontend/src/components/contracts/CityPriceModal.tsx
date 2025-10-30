import React, { useState, useEffect } from 'react';
import {
  Dialog, DialogTitle, DialogContent, DialogActions, Button,
  TextField, Autocomplete, Alert, Box, Typography,
  CircularProgress
} from '@mui/material';
import { CityPrice } from '../../types/contracts';
import { ordersApiService } from '../../services/ordersApi';
import apiService from '../../services/api';

interface CityPriceModalProps {
  open: boolean;
  mode: 'edit' | 'duplicate';
  priceData: CityPrice | null;
  onClose: () => void;
  onSubmit: (data: any) => void;
  submitLoading?: boolean;
  successMessage?: string;
}

interface City {
  id: number;
  name: string;
}

const CityPriceModal: React.FC<CityPriceModalProps> = ({
  open, mode, priceData, onClose, onSubmit, submitLoading = false, successMessage
}) => {
  const [formData, setFormData] = useState({
    city_id: null as number | null,
    city_name: '',
    service_item_id: 0,
    service_item_name: '',
    category: '',
    rate: 0,
    from_date: '',
    to_date: ''
  });

  const [cities, setCities] = useState<City[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Reset form when modal opens/closes or data changes
  useEffect(() => {
    if (open && priceData) {
      setFormData({
        city_id: priceData.city_id || null,
        city_name: priceData.city_name,
        service_item_id: priceData.service_item_id || 0,
        service_item_name: priceData.service_name,
        category: priceData.category,
        rate: priceData.rate,
        from_date: priceData.from_date || new Date().toISOString().split('T')[0],
        to_date: priceData.to_date || ''
      });
    } else if (open) {
      // Reset for new entry (this should only happen if no priceData is provided)
      setFormData({
        city_id: null,
        city_name: '',
        service_item_id: 0,
        service_item_name: '',
        category: '',
        rate: 0,
        from_date: new Date().toISOString().split('T')[0],
        to_date: ''
      });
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
      const [citiesRes, existingPricesRes] = await Promise.all([
        apiService.get('/orders/dropdown/cities') as Promise<{ data: { Key: string; Value: string }[] }>,
        apiService.get('/contracts/city-prices') as Promise<{ data: any[] }>
      ]);
      
      // Transform cities data
      const allCities = citiesRes.data?.map(item => ({
        id: parseInt(item.Key),
        name: item.Value
      })) || [];
      
      // For duplicate mode, filter out cities that already have this service item
      let availableCities = allCities;
      if (mode === 'duplicate' && priceData) {
        const existingPrices = existingPricesRes.data || [];
        
        // Get cities that already have prices for this service item
        const citiesWithThisService = existingPrices
          .filter(price => price.service_name === priceData.service_name)
          .map(price => price.city_name);
        
        // Filter out cities that already have this service item
        availableCities = allCities.filter(city => 
          !citiesWithThisService.includes(city.name)
        );
      }
      
      setCities(availableCities);
    } catch (err) {
      console.error('Error loading dropdown data:', err);
      setError('Failed to load form data');
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = () => {
    if (!formData.city_id || !formData.service_item_id || !formData.rate || !formData.from_date) {
      setError('Please fill in all required fields');
      return;
    }

    onSubmit(formData);
  };

  const handleClose = () => {
    setFormData({
      city_id: null,
      city_name: '',
      service_item_id: 0,
      service_item_name: '',
      category: '',
      rate: 0,
      from_date: '',
      to_date: ''
    });
    setError(null);
    onClose();
  };

  // Cities are already filtered in loadDropdownData for duplicate mode
  // Just exclude the current city for duplicate mode (can't duplicate to same city)
  const filteredCities = mode === 'duplicate' 
    ? cities.filter(city => city.id !== priceData?.city_id)
    : cities;

  return (
    <Dialog open={open} onClose={handleClose} maxWidth="md" fullWidth>
      <DialogTitle>
        {mode === 'edit' ? 'Edit City Price' : 'Duplicate City Price'}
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

        <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2, mt: 1 }}>
          {/* First Row - City and Service Item */}
          <Box sx={{ display: 'flex', gap: 2 }}>
            <Box sx={{ flex: 1 }}>
              {mode === 'edit' ? (
                <TextField
                  fullWidth
                  label="City"
                  value={formData.city_name}
                  disabled
                  variant="outlined"
                />
              ) : (
                <Autocomplete
                  value={cities.find(city => city.id === formData.city_id) || null}
                  onChange={(event, newValue) => {
                    setFormData(prev => ({
                      ...prev,
                      city_id: newValue?.id || null,
                      city_name: newValue?.name || ''
                    }));
                  }}
                  options={filteredCities}
                  getOptionLabel={(option) => option.name}
                  renderInput={(params) => (
                    <TextField
                      {...params}
                      label="City *"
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
                value={formData.service_item_name}
                disabled
                variant="outlined"
              />
            </Box>
          </Box>

          {/* Second Row - Category */}
          <TextField
            fullWidth
            label="Category"
            value={formData.category}
            disabled
            variant="outlined"
          />

          {/* Third Row - Rate, From Date, To Date */}
          <Box sx={{ display: 'flex', gap: 2 }}>
            <TextField
              label="Rate per Sq Ft *"
              type="number"
              value={formData.rate}
              onChange={(e) => setFormData(prev => ({
                ...prev,
                rate: parseFloat(e.target.value) || 0
              }))}
              variant="outlined"
              sx={{ flex: 1 }}
              inputProps={{ step: 0.01, min: 0 }}
            />

            <TextField
              label="From Date *"
              type="date"
              value={formData.from_date}
              onChange={(e) => setFormData(prev => ({
                ...prev,
                from_date: e.target.value
              }))}
              variant="outlined"
              InputLabelProps={{ shrink: true }}
              sx={{ flex: 1 }}
            />

            <TextField
              label="To Date"
              type="date"
              value={formData.to_date}
              onChange={(e) => setFormData(prev => ({
                ...prev,
                to_date: e.target.value
              }))}
              variant="outlined"
              InputLabelProps={{ shrink: true }}
              sx={{ flex: 1 }}
            />
          </Box>

          {mode === 'duplicate' && (
            <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
              {filteredCities.length === 0 
                ? `No cities available - all cities already have prices for ${priceData?.service_name || 'this service item'}`
                : `Only cities without existing ${priceData?.service_name || 'service item'} prices are shown`
              }
            </Typography>
          )}
        </Box>
      </DialogContent>

      <DialogActions>
        <Button onClick={handleClose}>Cancel</Button>
        <Button 
          onClick={handleSubmit} 
          variant="contained" 
          disabled={submitLoading || loading || (mode === 'duplicate' && filteredCities.length === 0)}
        >
          {submitLoading ? <CircularProgress size={20} /> : (mode === 'edit' ? 'Update' : 'Create')}
        </Button>
      </DialogActions>
    </Dialog>
  );
};

export default CityPriceModal;