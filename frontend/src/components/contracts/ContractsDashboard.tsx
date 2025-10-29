import React, { useState, useEffect } from 'react';
import { Box, Tabs, Tab, Autocomplete, TextField, Button } from '@mui/material';
import { Refresh as RefreshIcon } from '@mui/icons-material';
import CityPriceList from './CityPriceList';
import BrandPriceList from './BrandPriceList';
import ContractsView from './ContractsView';
import { ordersApiService } from '../../services/ordersApi';
import apiService from '../../services/api';

const ContractsDashboard: React.FC = () => {
  const [activeTab, setActiveTab] = useState(0);
  
  // Filter states for City Price List
  const [cityFilter, setCityFilter] = useState<{Key: string, Value: string} | null>(null);
  const [categoryFilter, setCategoryFilter] = useState<{Key: string, Value: string} | null>(null);
  const [cities, setCities] = useState<{Key: string, Value: string}[]>([]);
  const [categories, setCategories] = useState<{Key: string, Value: string}[]>([]);

  const handleTabChange = (event: React.SyntheticEvent, newValue: number) => {
    setActiveTab(newValue);
  };

  // Load dropdown data for City Price List filters
  useEffect(() => {
    if (activeTab === 0) {
      loadDropdownData();
    }
  }, [activeTab]);

  const loadDropdownData = async () => {
    try {
      // Load cities
      const citiesResponse = await ordersApiService.getDropdownCities();
      if (citiesResponse.isSuccess) {
        setCities(citiesResponse.data || []);
      }

      // Load service categories
      const categoriesResponse: any = await apiService.get('/contracts/dropdown/service-categories');
      if (categoriesResponse.isSuccess) {
        setCategories(categoriesResponse.data || []);
      }
    } catch (err) {
      console.error('Error loading dropdown data:', err);
    }
  };

  const handleReset = () => {
    setCityFilter(null);
    setCategoryFilter(null);
  };

  return (
    <Box sx={{ p: 2 }}>
      {/* Aligned Tabs and Filters */}
      <Box display="flex" justifyContent="space-between" alignItems="center" sx={{ mb: 2 }}>
        <Tabs value={activeTab} onChange={handleTabChange}>
          <Tab label="City Price List" />
          <Tab label="Brand Price List" />
          <Tab label="Contracts" />
        </Tabs>
        
        {/* Show filters only for City Price List */}
        {activeTab === 0 && (
          <Box display="flex" gap={1.5} alignItems="center">
            <Autocomplete
              size="small"
              options={cities}
              getOptionLabel={(option) => option.Value}
              value={cityFilter}
              onChange={(_, newValue) => setCityFilter(newValue)}
              sx={{ minWidth: 160 }}
              renderInput={(params) => (
                <TextField {...params} label="City" variant="outlined" />
              )}
            />
            
            <Autocomplete
              size="small"
              options={categories}
              getOptionLabel={(option) => option.Value}
              value={categoryFilter}
              onChange={(_, newValue) => setCategoryFilter(newValue)}
              sx={{ minWidth: 160 }}
              renderInput={(params) => (
                <TextField {...params} label="Category" variant="outlined" />
              )}
            />
            
            <Button
              variant="outlined"
              startIcon={<RefreshIcon />}
              onClick={handleReset}
              size="small"
              sx={{ 
                textTransform: 'none',
                minWidth: 'auto'
              }}
            >
              Reset
            </Button>
          </Box>
        )}
      </Box>

      {activeTab === 0 && (
        <CityPriceList 
          cityFilter={cityFilter}
          categoryFilter={categoryFilter}
        />
      )}
      {activeTab === 1 && <BrandPriceList />}
      {activeTab === 2 && <ContractsView />}
    </Box>
  );
};

export default ContractsDashboard;