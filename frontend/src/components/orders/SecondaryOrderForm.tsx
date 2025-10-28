import React, { useState, useEffect } from 'react';
import {
  Box,
  Card,
  CardContent,
  Typography,
  TextField,
  Button,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Paper,
  Divider,
  Autocomplete,
  CircularProgress,
  Alert,
  Stack,
  Chip,
} from '@mui/material';
import {
  Save as SaveIcon,
  Clear as ClearIcon,
  Add as AddIcon,
  Search as SearchIcon,
} from '@mui/icons-material';
import { ordersApiService } from '../../services/ordersApi';

// Interface definitions for dropdown data
interface DropdownOption {
  Key: string;      // Unique identifier (string format for dropdown compatibility)
  Value: string;    // Display text for the dropdown option
}

interface ProductOption extends DropdownOption {
  ProductSKUMapIID: number;   // Required: Actual product ID (numeric) used for API calls
  ProductSKU?: string;        // Optional: Product name (same as Value, kept for compatibility)
  SKUCode?: string;           // Optional: Product SKU code for display
  SKUName?: string;           // Optional: Alternative display name
}

interface SecondaryOrderFormData {
  // Dropdown selections
  brand: DropdownOption | null;
  city: DropdownOption | null;
  warehouse: DropdownOption | null;
  store: DropdownOption | null;
  product: ProductOption | null;
  batchCode: DropdownOption | null;
  
  // Form fields
  quantity: number;
  unitPrice: number;
  totalAmount: number;
  remarks: string;
  
  // Additional fields from screenshot
  orderNumber: string;
  orderDate: Date;
  deliveryDate: Date;
  priority: string;
}

interface SecondaryOrderFormProps {
  onClose?: () => void;
}

const SecondaryOrderForm: React.FC<SecondaryOrderFormProps> = ({ onClose }) => {
  // Form state
  const [formData, setFormData] = useState<SecondaryOrderFormData>({
    brand: null,
    city: null,
    warehouse: null,
    store: null,
    product: null,
    batchCode: null,
    quantity: 0,
    unitPrice: 0,
    totalAmount: 0,
    remarks: '',
    orderNumber: '',
    orderDate: new Date(),
    deliveryDate: new Date(),
    priority: 'Normal',
  });

  // Dropdown data state
  const [dropdownData, setDropdownData] = useState({
    brands: [] as DropdownOption[],
    cities: [] as DropdownOption[],
    warehouses: [] as DropdownOption[],
    stores: [] as DropdownOption[],
    products: [] as ProductOption[],
    batches: [] as DropdownOption[],
  });

  // Loading states
  const [loading, setLoading] = useState({
    brands: false,
    cities: false,
    warehouses: false,
    stores: false,
    products: false,
    batches: false,
    saving: false,
  });

  // Search states for autocomplete
  const [searchQueries, setSearchQueries] = useState({
    products: '',
  });

  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // Load initial data
  useEffect(() => {
    loadBrands();
    // Generate initial order number
    setFormData(prev => ({ ...prev, orderNumber: generateOrderNumber() }));
  }, []);

  // Load brands - this is the starting point of the cascade
  const loadBrands = async () => {
    setLoading(prev => ({ ...prev, brands: true }));
    try {
      const response = await ordersApiService.getDropdownBrands();
      if (response.isSuccess) {
        setDropdownData(prev => ({ ...prev, brands: response.data }));
      } else {
        setError('Failed to load brands');
      }
    } catch (err) {
      setError('Error loading brands');
      console.error('Brand loading error:', err);
    } finally {
      setLoading(prev => ({ ...prev, brands: false }));
    }
  };

  // Load cities when brand changes
  const loadCities = async (brandId?: string) => {
    setLoading(prev => ({ ...prev, cities: true }));
    try {
      const response = await ordersApiService.getDropdownCities(brandId);
      if (response.isSuccess) {
        setDropdownData(prev => ({ ...prev, cities: response.data }));
      } else {
        setError('Failed to load cities');
      }
    } catch (err) {
      setError('Error loading cities');
      console.error('Cities loading error:', err);
    } finally {
      setLoading(prev => ({ ...prev, cities: false }));
    }
  };

  // Load warehouses when brand or city changes
  const loadWarehouses = async (brandId?: string, cityId?: string) => {
    setLoading(prev => ({ ...prev, warehouses: true }));
    try {
      const response = await ordersApiService.getDropdownWarehouses(brandId, cityId);
      if (response.isSuccess) {
        setDropdownData(prev => ({ ...prev, warehouses: response.data }));
      } else {
        setError('Failed to load warehouses');
      }
    } catch (err) {
      setError('Error loading warehouses');
      console.error('Warehouses loading error:', err);
    } finally {
      setLoading(prev => ({ ...prev, warehouses: false }));
    }
  };

  // Load stores when brand or city changes
  const loadStores = async (brandId?: string, cityId?: string) => {
    setLoading(prev => ({ ...prev, stores: true }));
    try {
      const response = await ordersApiService.getDropdownStores(brandId, cityId);
      if (response.isSuccess) {
        setDropdownData(prev => ({ ...prev, stores: response.data }));
      } else {
        setError('Failed to load stores');
      }
    } catch (err) {
      setError('Error loading stores');
      console.error('Stores loading error:', err);
    } finally {
      setLoading(prev => ({ ...prev, stores: false }));
    }
  };

  // Load products with search and filters
  const loadProducts = async (searchText: string = '', brandId?: string, cityId?: string) => {
    setLoading(prev => ({ ...prev, products: true }));
    try {
      const response = await ordersApiService.searchProductsSKU({
        lookupName: 'ProductSKU',
        searchText,
        brandId: brandId ? parseInt(brandId) : undefined,
        cityId: cityId ? parseInt(cityId) : undefined,
        inventoryCheck: true,
        dataSize: 20
      });
      
      if (response.isSuccess) {
        setDropdownData(prev => ({ ...prev, products: response.Data || [] }));
      } else {
        setError('Failed to load products');
      }
    } catch (err: any) {
      // Parse backend error response for fail-fast handling
      let errorMessage = '❌ Failed to load products';
      let errorDetails = '';
      
      if (err.response && err.response.data) {
        const errorData = err.response.data;
        
        switch (errorData.errorType) {
          case 'DATABASE_CONNECTION':
            errorMessage = '🔌 Database Connection Failed';
            errorDetails = 'Cannot connect to the database server. Please check your network connection.';
            break;
          case 'DATABASE_AUTH':
            errorMessage = '🔐 Database Authentication Failed';
            errorDetails = 'Database credentials are invalid. Please contact support.';
            break;
          case 'DATABASE_ERROR':
            errorMessage = '� Database Error';
            errorDetails = errorData.message || 'An unexpected database error occurred.';
            break;
          default:
            errorMessage = '❌ Error Loading Products';
            errorDetails = errorData.message || err.message || 'Unknown error occurred.';
        }
        
        // Show user action guidance if provided
        if (errorData.userAction) {
          errorDetails += `\n\n${errorData.userAction}`;
        }
      } else {
        errorDetails = err.message || 'Network or server error occurred.';
      }
      
      setError(`${errorMessage}\n${errorDetails}`);
      console.error('Products loading error:', err);
    } finally {
      setLoading(prev => ({ ...prev, products: false }));
    }
  };

  // Load product batches when product changes
  const loadProductBatches = async (productId: string) => {
    setLoading(prev => ({ ...prev, batches: true }));
    try {
      const numericProductId = parseInt(productId);
      if (isNaN(numericProductId)) {
        throw new Error('Invalid product ID');
      }
      
      const response = await ordersApiService.getProductBatches(numericProductId);
      if (response.isSuccess) {
        setDropdownData(prev => ({ ...prev, batches: response.data }));
      } else {
        setError('Failed to load product batches');
      }
    } catch (err) {
      setError('Error loading product batches');
      console.error('Batches loading error:', err);
    } finally {
      setLoading(prev => ({ ...prev, batches: false }));
    }
  };

  // Handle brand change - cascade to reset and reload dependent dropdowns
  const handleBrandChange = (brand: DropdownOption | null) => {
    setFormData(prev => ({
      ...prev,
      brand,
      city: null,
      warehouse: null,
      store: null,
      product: null,
      batchCode: null,
    }));

    // Reset dependent dropdown data
    setDropdownData(prev => ({
      ...prev,
      cities: [],
      warehouses: [],
      stores: [],
      products: [],
      batches: [],
    }));

    // Load cities for the selected brand
    if (brand) {
      loadCities(brand.Key);
    }
  };

  // Handle city change - cascade to reload dependent dropdowns
  const handleCityChange = (city: DropdownOption | null) => {
    setFormData(prev => ({
      ...prev,
      city,
      warehouse: null,
      store: null,
      product: null,
      batchCode: null,
    }));

    // Reset dependent dropdown data
    setDropdownData(prev => ({
      ...prev,
      warehouses: [],
      stores: [],
      products: [],
      batches: [],
    }));

    // Load warehouses and stores for the selected brand and city
    if (formData.brand && city) {
      loadWarehouses(formData.brand.Key, city.Key);
      loadStores(formData.brand.Key, city.Key);
      // Also refresh products with new filters
      loadProducts(searchQueries.products, formData.brand.Key, city.Key);
    }
  };

  // Handle warehouse change
  const handleWarehouseChange = (warehouse: DropdownOption | null) => {
    setFormData(prev => ({ ...prev, warehouse }));
  };

  // Handle store change
  const handleStoreChange = (store: DropdownOption | null) => {
    setFormData(prev => ({ ...prev, store }));
  };

  // Handle product change - load batches
  const handleProductChange = (product: ProductOption | null) => {
    setFormData(prev => ({
      ...prev,
      product,
      batchCode: null,
    }));

    // Reset batches
    setDropdownData(prev => ({
      ...prev,
      batches: [],
    }));

    // Load batches for the selected product using ProductSKUMapIID (the actual product ID)
    if (product) {
      // Use ProductSKUMapIID as primary, fallback to Key for compatibility
      const productId = product.ProductSKUMapIID || parseInt(product.Key);
      if (productId) {
        loadProductBatches(productId.toString());
      }
    }
  };

  // Handle batch code change
  const handleBatchCodeChange = (batchCode: DropdownOption | null) => {
    setFormData(prev => ({ ...prev, batchCode }));
  };

  // Handle product search
  const handleProductSearch = (searchText: string) => {
    setSearchQueries(prev => ({ ...prev, products: searchText }));
    loadProducts(searchText, formData.brand?.Key, formData.city?.Key);
  };

  // Calculate total amount when quantity or unit price changes
  useEffect(() => {
    const total = formData.quantity * formData.unitPrice;
    setFormData(prev => ({ ...prev, totalAmount: total }));
  }, [formData.quantity, formData.unitPrice]);

  // Handle form submission
  const handleSubmit = async () => {
    setLoading(prev => ({ ...prev, saving: true }));
    setError(null);
    setSuccess(null);

    try {
      // Validate required fields
      if (!formData.brand || !formData.city || !formData.store || !formData.product) {
        setError('Please fill all required fields: Brand, City, Store, and Product');
        return;
      }

      if (formData.quantity <= 0) {
        setError('Quantity must be greater than 0');
        return;
      }

      // Prepare order data - matching backend schema
      const orderData = {
        order_brand: parseInt(formData.brand.Key),
        brand_name: formData.brand.Value,
        order_city: formData.city.Value,
        order_locality: formData.warehouse?.Value || '',
        store_id: parseInt(formData.store.Key),
        store_name: formData.store.Value,
        product_name: formData.product.Value,
        batch_code: formData.batchCode?.Value || '',
        order_qty: formData.quantity,
        unit_price: formData.unitPrice,
        invoice_amount: formData.totalAmount,
        comments: formData.remarks,
        order_number: formData.orderNumber,
        order_date: formData.orderDate.toISOString().split('T')[0], // YYYY-MM-DD format
        delivery_reqd_date: formData.deliveryDate.toISOString().split('T')[0],
        order_status: 'Pending',
      };

      const response = await ordersApiService.createSecondaryOrder(orderData);
      
      if (response.isSuccess) {
        setSuccess('Secondary order created successfully!');
        // Reset form
        setFormData({
          brand: null,
          city: null,
          warehouse: null,
          store: null,
          product: null,
          batchCode: null,
          quantity: 0,
          unitPrice: 0,
          totalAmount: 0,
          remarks: '',
          orderNumber: '',
          orderDate: new Date(),
          deliveryDate: new Date(),
          priority: 'Normal',
        });
        // Reset dropdown data
        setDropdownData({
          brands: dropdownData.brands, // Keep brands loaded
          cities: [],
          warehouses: [],
          stores: [],
          products: [],
          batches: [],
        });
        
        // Close the dialog after a short delay to show success message
        if (onClose) {
          setTimeout(() => {
            onClose();
          }, 1500);
        }
      } else {
        setError(response.message || 'Failed to create order');
      }
    } catch (err) {
      setError('Error creating order');
      console.error('Order creation error:', err);
    } finally {
      setLoading(prev => ({ ...prev, saving: false }));
    }
  };

  // Generate unique order number
  const generateOrderNumber = () => {
    const now = new Date();
    const year = now.getFullYear();
    const month = (now.getMonth() + 1).toString().padStart(2, '0');
    const day = now.getDate().toString().padStart(2, '0');
    const randomSuffix = Math.random().toString(36).substr(2, 6).toUpperCase();
    return `SO-${year}${month}${day}-${randomSuffix}`;
  };

  // Handle form reset
  const handleReset = () => {
    const newOrderNumber = generateOrderNumber();
    setFormData({
      brand: null,
      city: null,
      warehouse: null,
      store: null,
      product: null,
      batchCode: null,
      quantity: 0,
      unitPrice: 0,
      totalAmount: 0,
      remarks: '',
      orderNumber: newOrderNumber,
      orderDate: new Date(),
      deliveryDate: new Date(),
      priority: 'Normal',
    });
    
    // Reset dependent dropdown data but keep brands
    setDropdownData(prev => ({
      ...prev,
      cities: [],
      warehouses: [],
      stores: [],
      products: [],
      batches: [],
    }));

    setError(null);
    setSuccess(null);
  };

  // Handle cancel/close
  const handleCancel = () => {
    if (onClose) {
      onClose();
    }
  };

  return (
    <Box sx={{ p: 3 }}>
      <Paper elevation={3} sx={{ p: 3 }}>
        <Typography variant="h5" gutterBottom>
          Create Secondary Order
        </Typography>
        
        {error && (
          <Alert severity="error" sx={{ mb: 2 }}>
            <Box sx={{ whiteSpace: 'pre-line' }}>
              {error}
            </Box>
          </Alert>
        )}
        
        {success && (
          <Alert severity="success" sx={{ mb: 2 }}>
            {success}
          </Alert>
        )}

        <Box component="form" onSubmit={(e) => { e.preventDefault(); handleSubmit(); }}>
          <Stack spacing={3}>
            {/* Basic Info Section */}
            <Stack direction={{ xs: 'column', md: 'row' }} spacing={2}>
              <TextField
                fullWidth
                label="Order Number"
                value={formData.orderNumber}
                onChange={(e) => setFormData(prev => ({ ...prev, orderNumber: e.target.value }))}
                disabled
              />
              <TextField
                fullWidth
                label="Order Date"
                type="date"
                value={formData.orderDate.toISOString().split('T')[0]}
                onChange={(e) => setFormData(prev => ({ ...prev, orderDate: new Date(e.target.value) }))}
                InputLabelProps={{ shrink: true }}
              />
              <FormControl fullWidth>
                <InputLabel>Priority</InputLabel>
                <Select
                  value={formData.priority}
                  label="Priority"
                  onChange={(e) => setFormData(prev => ({ ...prev, priority: e.target.value }))}
                >
                  <MenuItem value="Low">Low</MenuItem>
                  <MenuItem value="Normal">Normal</MenuItem>
                  <MenuItem value="High">High</MenuItem>
                  <MenuItem value="Urgent">Urgent</MenuItem>
                </Select>
              </FormControl>
            </Stack>

            {/* Location & Store Selection */}
            <Divider>
              <Typography variant="subtitle1" color="text.secondary">
                Location & Store Selection
              </Typography>
            </Divider>

            <Stack direction={{ xs: 'column', md: 'row' }} spacing={2}>
              <FormControl fullWidth>
                <Autocomplete
                  options={dropdownData.brands}
                  getOptionLabel={(option) => option.Value}
                  isOptionEqualToValue={(option, value) => option.Key === value.Key}
                  value={formData.brand}
                  onChange={(_, newValue) => handleBrandChange(newValue)}
                  loading={loading.brands}
                  renderOption={(props, option) => (
                    <Box component="li" {...props} key={option.Key}>
                      {option.Value}
                    </Box>
                  )}
                  renderInput={(params) => (
                    <TextField
                      {...params}
                      label="Brand *"
                      InputProps={{
                        ...params.InputProps,
                        endAdornment: (
                          <>
                            {loading.brands ? <CircularProgress color="inherit" size={20} /> : null}
                            {params.InputProps.endAdornment}
                          </>
                        ),
                      }}
                    />
                  )}
                />
              </FormControl>

              <FormControl fullWidth>
                <Autocomplete
                  options={dropdownData.cities}
                  getOptionLabel={(option) => option.Value}
                  isOptionEqualToValue={(option, value) => option.Key === value.Key}
                  value={formData.city}
                  onChange={(_, newValue) => handleCityChange(newValue)}
                  loading={loading.cities}
                  disabled={!formData.brand}
                  renderOption={(props, option) => (
                    <Box component="li" {...props} key={option.Key}>
                      {option.Value}
                    </Box>
                  )}
                  renderInput={(params) => (
                    <TextField
                      {...params}
                      label="City *"
                      InputProps={{
                        ...params.InputProps,
                        endAdornment: (
                          <>
                            {loading.cities ? <CircularProgress color="inherit" size={20} /> : null}
                            {params.InputProps.endAdornment}
                          </>
                        ),
                      }}
                    />
                  )}
                />
              </FormControl>

              <FormControl fullWidth>
                <Autocomplete
                  options={dropdownData.warehouses}
                  getOptionLabel={(option) => option.Value}
                  isOptionEqualToValue={(option, value) => option.Key === value.Key}
                  value={formData.warehouse}
                  onChange={(_, newValue) => handleWarehouseChange(newValue)}
                  loading={loading.warehouses}
                  disabled={!formData.city}
                  renderOption={(props, option) => (
                    <Box component="li" {...props} key={option.Key}>
                      {option.Value}
                    </Box>
                  )}
                  renderInput={(params) => (
                    <TextField
                      {...params}
                      label="Warehouse"
                      InputProps={{
                        ...params.InputProps,
                        endAdornment: (
                          <>
                            {loading.warehouses ? <CircularProgress color="inherit" size={20} /> : null}
                            {params.InputProps.endAdornment}
                          </>
                        ),
                      }}
                    />
                  )}
                />
              </FormControl>

              <FormControl fullWidth>
                <Autocomplete
                  options={dropdownData.stores}
                  getOptionLabel={(option) => option.Value}
                  isOptionEqualToValue={(option, value) => option.Key === value.Key}
                  value={formData.store}
                  onChange={(_, newValue) => handleStoreChange(newValue)}
                  loading={loading.stores}
                  disabled={!formData.city}
                  renderOption={(props, option) => (
                    <Box component="li" {...props} key={option.Key}>
                      {option.Value}
                    </Box>
                  )}
                  renderInput={(params) => (
                    <TextField
                      {...params}
                      label="Store Name *"
                      InputProps={{
                        ...params.InputProps,
                        endAdornment: (
                          <>
                            {loading.stores ? <CircularProgress color="inherit" size={20} /> : null}
                            {params.InputProps.endAdornment}
                          </>
                        ),
                      }}
                    />
                  )}
                />
              </FormControl>
            </Stack>

            {/* Product Selection */}
            <Divider>
              <Typography variant="subtitle1" color="text.secondary">
                Product Selection
              </Typography>
            </Divider>

            <Stack direction={{ xs: 'column', md: 'row' }} spacing={2}>
              <FormControl fullWidth>
                <Autocomplete
                  options={dropdownData.products}
                  getOptionLabel={(option) => option.Value}
                  isOptionEqualToValue={(option, value) => option.Key === value.Key}
                  value={formData.product}
                  onChange={(_, newValue) => handleProductChange(newValue)}
                  onInputChange={(_, newInputValue) => handleProductSearch(newInputValue)}
                  loading={loading.products}
                  disabled={!formData.brand || !formData.city}
                  filterOptions={(x) => x} // Don't filter client-side, use server search
                  renderOption={(props, option) => (
                    <Box component="li" {...props} key={option.Key}>
                      <Box>
                        <Typography variant="body2">{option.Value}</Typography>
                        {option.SKUCode && (
                          <Typography variant="caption" color="text.secondary">
                            SKU: {option.SKUCode}
                          </Typography>
                        )}
                      </Box>
                    </Box>
                  )}
                  renderInput={(params) => (
                    <TextField
                      {...params}
                      label="Product *"
                      InputProps={{
                        ...params.InputProps,
                        endAdornment: (
                          <>
                            {loading.products ? <CircularProgress color="inherit" size={20} /> : null}
                            {params.InputProps.endAdornment}
                          </>
                        ),
                      }}
                    />
                  )}
                />
              </FormControl>

              <FormControl fullWidth>
                <Autocomplete
                  options={dropdownData.batches}
                  getOptionLabel={(option) => option.Value}
                  isOptionEqualToValue={(option, value) => option.Key === value.Key}
                  value={formData.batchCode}
                  onChange={(_, newValue) => handleBatchCodeChange(newValue)}
                  loading={loading.batches}
                  disabled={!formData.product}
                  renderOption={(props, option) => (
                    <Box component="li" {...props} key={option.Key}>
                      {option.Value}
                    </Box>
                  )}
                  renderInput={(params) => (
                    <TextField
                      {...params}
                      label="Batch Code"
                      InputProps={{
                        ...params.InputProps,
                        endAdornment: (
                          <>
                            {loading.batches ? <CircularProgress color="inherit" size={20} /> : null}
                            {params.InputProps.endAdornment}
                          </>
                        ),
                      }}
                    />
                  )}
                />
              </FormControl>
            </Stack>

            {/* Order Details */}
            <Divider>
              <Typography variant="subtitle1" color="text.secondary">
                Order Details
              </Typography>
            </Divider>

            <Stack direction={{ xs: 'column', md: 'row' }} spacing={2}>
              <TextField
                fullWidth
                label="Quantity *"
                type="number"
                value={formData.quantity}
                onChange={(e) => setFormData(prev => ({ ...prev, quantity: parseFloat(e.target.value) || 0 }))}
                inputProps={{ min: 0, step: 1 }}
              />

              <TextField
                fullWidth
                label="Unit Price"
                type="number"
                value={formData.unitPrice}
                onChange={(e) => setFormData(prev => ({ ...prev, unitPrice: parseFloat(e.target.value) || 0 }))}
                inputProps={{ min: 0, step: 0.01 }}
              />

              <TextField
                fullWidth
                label="Total Amount"
                type="number"
                value={formData.totalAmount.toFixed(2)}
                disabled
                InputProps={{ readOnly: true }}
              />

              <TextField
                fullWidth
                label="Delivery Date"
                type="date"
                value={formData.deliveryDate.toISOString().split('T')[0]}
                onChange={(e) => setFormData(prev => ({ ...prev, deliveryDate: new Date(e.target.value) }))}
                InputLabelProps={{ shrink: true }}
              />
            </Stack>

            <TextField
              fullWidth
              label="Remarks"
              multiline
              rows={3}
              value={formData.remarks}
              onChange={(e) => setFormData(prev => ({ ...prev, remarks: e.target.value }))}
              placeholder="Enter any additional remarks or special instructions..."
            />

            {/* Action Buttons */}
            <Stack direction="row" spacing={2} sx={{ mt: 2 }}>
              <Button
                type="submit"
                variant="contained"
                startIcon={loading.saving ? <CircularProgress size={20} /> : <SaveIcon />}
                disabled={loading.saving}
                size="large"
              >
                {loading.saving ? 'Creating...' : 'Create Order'}
              </Button>
              
              <Button
                type="button"
                variant="outlined"
                startIcon={<ClearIcon />}
                onClick={handleReset}
                disabled={loading.saving}
                size="large"
              >
                Clear Form
              </Button>

              <Button
                type="button"
                variant="text"
                startIcon={<AddIcon />}
                onClick={() => setFormData(prev => ({ ...prev, orderNumber: generateOrderNumber() }))}
                disabled={loading.saving}
                size="large"
              >
                Generate New Order #
              </Button>

              {/* Show Cancel button when used in dialog */}
              {onClose && (
                <Button
                  type="button"
                  variant="text"
                  onClick={handleCancel}
                  disabled={loading.saving}
                  size="large"
                  sx={{ ml: 'auto' }}
                >
                  Cancel
                </Button>
              )}
            </Stack>
          </Stack>
        </Box>
      </Paper>
    </Box>
  );
};

export default SecondaryOrderForm;