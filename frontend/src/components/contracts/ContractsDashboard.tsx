import React, { useState, useEffect } from 'react';
import {
  Box,
  Typography,
  Tab,
  Tabs,
  Autocomplete,
  TextField,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Stack,
  Chip,
  Button,
} from "@mui/material";
import { Refresh as RefreshIcon } from '@mui/icons-material';
import ServiceCategoriesList from './ServiceCategoriesList';
import ServiceItemsList from './ServiceItemsList';
import CityPriceList from './CityPriceList';
import BrandPriceList from './BrandPriceList';
import ContractsView from './ContractsView';
import { ordersApiService } from '../../services/ordersApi';
import apiService from '../../services/api';

interface DropdownOption {
  Key: string;
  Value: string;
}

const ContractsDashboard: React.FC = () => {
  const [activeTab, setActiveTab] = useState(0);
  
  // Filter states - shared across tabs
  const [cityFilter, setCityFilter] = useState<DropdownOption | null>(null);
  const [categoryFilter, setCategoryFilter] = useState<DropdownOption | null>(null);
  const [brandFilter, setBrandFilter] = useState<DropdownOption[]>([]);
  
  // Dropdown data
  const [cities, setCities] = useState<DropdownOption[]>([]);
  const [categories, setCategories] = useState<DropdownOption[]>([]);
  const [brands, setBrands] = useState<DropdownOption[]>([]);

  const handleTabChange = (event: React.SyntheticEvent, newValue: number) => {
    setActiveTab(newValue);
  };

  // Load dropdown data based on active tab
  useEffect(() => {
    loadDropdownData();
  }, [activeTab]);

  const loadDropdownData = async () => {
    try {
      // Load cities for all tabs
      const citiesResponse = await ordersApiService.getDropdownCities();
      if (citiesResponse.isSuccess) {
        setCities(citiesResponse.data || []);
      }

      // Load service categories for all tabs
      const categoriesResponse: any = await apiService.get('/contracts/service-categories?format=dropdown');
      if (categoriesResponse.isSuccess) {
        setCategories(categoriesResponse.data || []);
      }

      // Load brands for Brand Price List tab (now tab index 3)
      if (activeTab === 3) {
        const brandsResponse: any = await apiService.get('/orders/dropdown/brands');
        if (brandsResponse.isSuccess) {
          setBrands(brandsResponse.data || []);
        }
      }
    } catch (err) {
      console.error('Error loading dropdown data:', err);
    }
  };

  const handleReset = () => {
    setCityFilter(null);
    setCategoryFilter(null);
    setBrandFilter([]);
  };

  return (
    <Box sx={{ p: 2 }}>
      {/* Aligned Tabs and Filters */}
      <Box display="flex" justifyContent="space-between" alignItems="center" sx={{ mb: 2 }}>
        <Tabs value={activeTab} onChange={handleTabChange}>
          <Tab label="Service Categories" />
          <Tab label="Service Items" />
          <Tab label="City Price List" />
          <Tab label="Brand Price List" />
          <Tab label="Contracts" />
        </Tabs>
        
        {/* Filters based on active tab */}
        <Box display="flex" gap={1.5} alignItems="center">
          {/* Brand filter - only show for Brand Price List */}
          {activeTab === 3 && (
            <Autocomplete
              multiple
              size="small"
              options={brands}
              getOptionLabel={(option) => option.Value}
              value={brandFilter}
              onChange={(_, newValue) => setBrandFilter(newValue || [])}
              sx={{ minWidth: 200 }}
              renderInput={(params) => (
                <TextField 
                  {...params} 
                  label="Brand (Required)" 
                  variant="outlined"
                  placeholder="Select brands..."
                />
              )}
              limitTags={2}
              renderTags={(value, getTagProps) =>
                value.map((option, index) => (
                  <Chip
                    variant="outlined"
                    label={option.Value}
                    size="small"
                    {...getTagProps({ index })}
                    key={option.Key}
                  />
                ))
              }
            />
          )}

          {/* City filter - show for City Price List and Brand Price List tabs */}
          {(activeTab === 2 || activeTab === 3) && (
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
          )}

          {/* Category filter - show for Service Items, City Price List, and Brand Price List */}
          {(activeTab === 1 || activeTab === 2 || activeTab === 3) && (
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
          )}
          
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
      </Box>

      {/* Tab Content */}
      {activeTab === 0 && <ServiceCategoriesList />}
      {activeTab === 1 && (
        <ServiceItemsList 
          categoryFilter={categoryFilter}
        />
      )}
      {activeTab === 2 && (
        <CityPriceList 
          cityFilter={cityFilter}
          categoryFilter={categoryFilter}
        />
      )}
      {activeTab === 3 && (
        <BrandPriceList 
          brandFilter={brandFilter}
          cityFilter={cityFilter}
          categoryFilter={categoryFilter}
        />
      )}
      {activeTab === 4 && <ContractsView />}
    </Box>
  );
};

export default ContractsDashboard;