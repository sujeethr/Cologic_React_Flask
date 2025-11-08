import React, { useState, useEffect } from 'react';
import {
  Box,
  Card,
  CardContent,
  Typography,
  TextField,
  Button,
  FormControl,
  FormControlLabel,
  Switch,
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
import { primaryOrdersApiService } from '../../services/primaryOrdersApi';
import { PrimaryOrderDetail } from '../../types/orders';

// Interface definitions for dropdown data
interface DropdownOption {
  Key: any;
  Value: string;
}

interface ProductOption extends DropdownOption {
  SKU?: string;
  BrandId?: number;
}

interface BatchOption extends DropdownOption {
  MfgDate?: string;
  ExpDate?: string;
  AvailableQty?: number;
  City?: string;
}

interface PrimaryOrderFormData {
  // Dropdown selections
  brand: DropdownOption | null;
  city: DropdownOption | null;
  
  // Form fields
  orderNumber: string;
  orderDate: Date;
  plannedDate: Date;
  primaryTransportRequired: boolean;
  priority: string;
  remarks: string;
}

interface PrimaryOrderFormProps {
  onClose?: () => void;
  editMode?: boolean;
  viewMode?: boolean;
  existingOrder?: any;
}

const PrimaryOrderForm: React.FC<PrimaryOrderFormProps> = ({ onClose, editMode = false, viewMode = false, existingOrder }) => {
  const isReadOnly = viewMode;
  // Form state
  const [formData, setFormData] = useState<PrimaryOrderFormData>({
    brand: null,
    city: null,
    orderNumber: '',
    orderDate: new Date(),
    plannedDate: new Date(),
    primaryTransportRequired: true,
    priority: 'Normal',
    remarks: '',
  });

  // Dropdown data state
  const [dropdownData, setDropdownData] = useState({
    brands: [] as DropdownOption[],
    cities: [] as DropdownOption[],
    products: [] as ProductOption[],
    batches: [] as BatchOption[],
  });

  // Loading states
  const [loading, setLoading] = useState({
    brands: false,
    cities: false,
    products: false,
    batches: false,
    saving: false,
  });

  // Search states for autocomplete
  const [searchQueries, setSearchQueries] = useState({
    products: '',
  });

  // Line items management state
  const [lineItems, setLineItems] = useState<PrimaryOrderDetail[]>([]);
  const [currentLineItem, setCurrentLineItem] = useState<Partial<PrimaryOrderDetail>>({
    line_number: 1,
    product_name: '',
    batch_code: '',
    planned_qty: 0,
    manufacturing_date: '',
    expiry_date: '',
  });

  // Store selected options for line item form
  const [selectedProductOption, setSelectedProductOption] = useState<ProductOption | null>(null);
  const [selectedBatchOption, setSelectedBatchOption] = useState<BatchOption | null>(null);

  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // Load initial data
  useEffect(() => {
    loadBrands();
    generateOrderNumber();
  }, []);

  // Load existing order data if in edit mode or view mode
  useEffect(() => {
    if ((editMode || viewMode) && existingOrder) {
      setFormData({
        brand: existingOrder.brand_name ? { Key: existingOrder.primary_order_brand_id, Value: existingOrder.brand_name } : null,
        city: existingOrder.city ? { Key: existingOrder.city, Value: existingOrder.city } : null,
        orderNumber: existingOrder.order_number || '',
        orderDate: existingOrder.primary_order_booking_date ? 
          new Date(existingOrder.primary_order_booking_date + 'T00:00:00') : new Date(),
        plannedDate: existingOrder.primary_order_planned_date ? 
          new Date(existingOrder.primary_order_planned_date + 'T00:00:00') : new Date(),
        primaryTransportRequired: existingOrder.primary_transport_required || false,
        priority: 'Normal',
        remarks: '',
      });

      if (existingOrder.details && existingOrder.details.length > 0) {
        setLineItems(existingOrder.details);
      } else {
        setLineItems([]);
      }
    }
  }, [editMode, viewMode, existingOrder]);

  // Generate order number
  const generateOrderNumber = () => {
    const now = new Date();
    const month = String(now.getMonth() + 1).padStart(2, '0');
    const year = now.getFullYear();
    const random = Math.random().toString(36).substring(2, 6).toUpperCase();
    return `P-${month}${year}-${random}`;
  };

  // Load brands
  const loadBrands = async () => {
    setLoading(prev => ({ ...prev, brands: true }));
    try {
      const response = await primaryOrdersApiService.getBrands();
      if (response.isSuccess) {
        setDropdownData(prev => ({ ...prev, brands: response.data }));
      }
    } catch (error) {
      console.error('Error loading brands:', error);
    } finally {
      setLoading(prev => ({ ...prev, brands: false }));
    }
  };

  // Load cities based on selected brand
  const loadCities = async (brandId?: number) => {
    setLoading(prev => ({ ...prev, cities: true }));
    try {
      const response = await primaryOrdersApiService.getCities(brandId);
      if (response.isSuccess) {
        setDropdownData(prev => ({ ...prev, cities: response.data }));
      }
    } catch (error) {
      console.error('Error loading cities:', error);
    } finally {
      setLoading(prev => ({ ...prev, cities: false }));
    }
  };

  // Load products based on search and filters
  const searchProducts = async (searchTerm: string) => {
    if (!searchTerm || searchTerm.length < 2) {
      setDropdownData(prev => ({ ...prev, products: [] }));
      return;
    }

    setLoading(prev => ({ ...prev, products: true }));
    try {
      const response = await primaryOrdersApiService.searchProducts({
        searchText: searchTerm,
        brandId: formData.brand?.Key ? parseInt(formData.brand.Key) : undefined,
        cityId: formData.city?.Key ? parseInt(formData.city.Key) : undefined,
        dataSize: 50,
        inventoryCheck: true
      });
      if (response.isSuccess) {
        // The orders API returns Data instead of data for products
        setDropdownData(prev => ({ ...prev, products: response.Data || [] }));
      }
    } catch (error) {
      console.error('Error searching products:', error);
    } finally {
      setLoading(prev => ({ ...prev, products: false }));
    }
  };

  // Load batches for selected product
  const loadBatches = async (productId: number) => {
    setLoading(prev => ({ ...prev, batches: true }));
    try {
      // Note: Batch endpoint was removed to avoid duplication
      // For now, we'll provide a default batch option
      // This could be enhanced to use inventory data or other sources
      const defaultBatch = {
        Key: '0',
        Value: 'Default Batch'
      };
      setDropdownData(prev => ({ ...prev, batches: [defaultBatch] }));
    } catch (error) {
      console.error('Error loading batches:', error);
      // Provide fallback batch option
      const defaultBatch = {
        Key: '0',
        Value: 'Default Batch'
      };
      setDropdownData(prev => ({ ...prev, batches: [defaultBatch] }));
    } finally {
      setLoading(prev => ({ ...prev, batches: false }));
    }
  };

  // Handle brand change
  const handleBrandChange = (newBrand: DropdownOption | null) => {
    setFormData(prev => ({ 
      ...prev, 
      brand: newBrand, 
      city: null 
    }));
    
    if (newBrand) {
      loadCities(newBrand.Key);
    } else {
      setDropdownData(prev => ({ ...prev, cities: [] }));
    }
  };

  // Handle city change
  const handleCityChange = (newCity: DropdownOption | null) => {
    setFormData(prev => ({ ...prev, city: newCity }));
  };

  // Add line item
  const addLineItem = () => {
    setError(null);

    // Validation
    if (!selectedProductOption) {
      setError('Please select a product');
      return;
    }

    if ((currentLineItem.planned_qty || 0) <= 0) {
      setError('Planned quantity must be greater than 0');
      return;
    }

    const newLineItem: PrimaryOrderDetail = {
      ...currentLineItem as PrimaryOrderDetail,
      line_number: lineItems.length + 1,
      product_id: selectedProductOption.Key,
      product_name: selectedProductOption.Value,
    };

    setLineItems(prev => [...prev, newLineItem]);
    
    // Reset current line item and selected options
    setCurrentLineItem({
      line_number: lineItems.length + 2,
      product_name: '',
      batch_code: '',
      planned_qty: 0,
      manufacturing_date: '',
      expiry_date: '',
    });

    setSelectedProductOption(null);
    setSelectedBatchOption(null);
    setError(null);
  };

  // Remove line item
  const removeLineItem = (index: number) => {
    const updatedItems = lineItems.filter((_, i) => i !== index);
    // Renumber line items
    const renumberedItems = updatedItems.map((item, i) => ({
      ...item,
      line_number: i + 1
    }));
    setLineItems(renumberedItems);
  };

  // Handle form submission
  const handleSubmit = async () => {
    setError(null);
    setSuccess(null);

    // Validation
    if (!formData.brand) {
      setError('Please select a brand');
      return;
    }

    if (!formData.city) {
      setError('Please select a city');
      return;
    }

    if (lineItems.length === 0) {
      setError('Please add at least one product');
      return;
    }

    setLoading(prev => ({ ...prev, saving: true }));

    try {
      const orderData = {
        brand_id: formData.brand.Key,
        brand_name: formData.brand.Value,
        city: formData.city.Value,
        planned_date: formData.plannedDate.toISOString(),
        primary_transport_required: formData.primaryTransportRequired,
        line_items: lineItems.map((item) => ({
          product_id: item.product_id,
          product_name: item.product_name,
          planned_qty: item.planned_qty,
          batch_code: item.batch_code,
          mfg_date: item.manufacturing_date || undefined,
          exp_date: item.expiry_date || undefined,
        })),
      };

      let response;
      if (editMode && existingOrder?.id) {
        // Update existing order
        response = await primaryOrdersApiService.updatePrimaryOrder(existingOrder.id, orderData);
      } else {
        // Create new order
        response = await primaryOrdersApiService.createPrimaryOrder(orderData);
      }
      
      if (response.isSuccess) {
        const successMessage = editMode ? 'Primary order updated successfully!' : 'Primary order created successfully!';
        setSuccess(successMessage);
        
        // For edit mode, close the modal; for create mode, reset form
        if (editMode) {
          setTimeout(() => {
            onClose?.();
          }, 1500); // Give time to show success message
        } else {
          // Reset form for new order creation
          setFormData({
            brand: null,
            city: null,
            orderNumber: generateOrderNumber(),
            orderDate: new Date(),
            plannedDate: new Date(),
            primaryTransportRequired: true,
            priority: 'Normal',
            remarks: '',
          });
          setLineItems([]);
          setCurrentLineItem({
            line_number: 1,
            product_name: '',
            batch_code: '',
            planned_qty: 0,
            manufacturing_date: '',
            expiry_date: '',
          });
          setSelectedProductOption(null);
          setSelectedBatchOption(null);
        }
      } else {
        setError(response.message || 'Failed to save primary order');
      }
    } catch (error: any) {
      console.error('Error saving primary order:', error);
      setError(error.message || 'An error occurred while saving the primary order');
    } finally {
      setLoading(prev => ({ ...prev, saving: false }));
    }
  };

  // Handle form clear
  const handleClear = () => {
    setFormData({
      brand: null,
      city: null,
      orderNumber: generateOrderNumber(),
      orderDate: new Date(),
      plannedDate: new Date(),
      primaryTransportRequired: true,
      priority: 'Normal',
      remarks: '',
    });
    setLineItems([]);
    setCurrentLineItem({
      line_number: 1,
      product_name: '',
      batch_code: '',
      planned_qty: 0,
      manufacturing_date: '',
      expiry_date: '',
    });
    setSelectedProductOption(null);
    setSelectedBatchOption(null);
    setError(null);
    setSuccess(null);
  };

  // Handle cancel
  const handleCancel = () => {
    if (onClose) {
      onClose();
    }
  };

  return (
    <Box sx={{ p: 3 }}>
      <Paper elevation={3} sx={{ p: 3 }}>
        <Typography variant="h5" gutterBottom>
          {isReadOnly ? 'View Primary Order' : editMode ? 'Edit Primary Order' : 'Create Primary Order'}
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
                disabled={isReadOnly}
              />
              <FormControl fullWidth>
                <TextField
                  select
                  label="Priority"
                  value={formData.priority}
                  onChange={(e) => setFormData(prev => ({ ...prev, priority: e.target.value }))}
                  disabled={isReadOnly}
                  SelectProps={{
                    native: true,
                  }}
                >
                  <option value="Low">Low</option>
                  <option value="Normal">Normal</option>
                  <option value="High">High</option>
                  <option value="Urgent">Urgent</option>
                </TextField>
              </FormControl>
            </Stack>

            {/* Brand & City Selection */}
            <Divider>
              <Typography variant="subtitle1" color="text.secondary">
                Origin & Destination Selection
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
                  disabled={isReadOnly}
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
                  disabled={isReadOnly || !formData.brand}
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
            </Stack>

            {/* Primary Transport Toggle & Planned Date */}
            <Stack direction={{ xs: 'column', md: 'row' }} spacing={2} alignItems="center">
              <FormControlLabel
                control={
                  <Switch
                    checked={formData.primaryTransportRequired}
                    onChange={(e) => setFormData(prev => ({ ...prev, primaryTransportRequired: e.target.checked }))}
                    name="primaryTransportRequired"
                    disabled={isReadOnly}
                  />
                }
                label="Primary Transport Required"
                sx={{ minWidth: 200 }}
              />
              
              <TextField
                fullWidth
                label="Planned Delivery Date"
                type="date"
                value={formData.plannedDate.toISOString().split('T')[0]}
                onChange={(e) => setFormData(prev => ({ ...prev, plannedDate: new Date(e.target.value) }))}
                InputLabelProps={{ shrink: true }}
                disabled={isReadOnly}
              />
            </Stack>

            {/* Order Line Items */}
            <Divider>
              <Typography variant="subtitle1" color="text.secondary">
                Order Line Items
              </Typography>
            </Divider>

            {/* Current Line Item Form - Only show in edit/create mode */}
            {!isReadOnly && (
              <Paper sx={{ p: 2, bgcolor: 'grey.50' }}>
                <Typography variant="subtitle2" sx={{ mb: 2 }}>Add New Item</Typography>
                
                {/* All Product Fields in Single Row */}
                <Stack direction={{ xs: 'column', xl: 'row' }} spacing={1} sx={{ mb: 2 }}>
                  <FormControl sx={{ minWidth: 200 }}>
                    <Autocomplete
                      options={dropdownData.products}
                      getOptionLabel={(option) => option.Value}
                      isOptionEqualToValue={(option, value) => option.Key === value.Key}
                      value={selectedProductOption}
                      onChange={(_, newValue) => {
                        setSelectedProductOption(newValue);
                        setCurrentLineItem(prev => ({
                          ...prev,
                          product_id: newValue?.Key || 0,
                          product_name: newValue?.Value || ''
                        }));
                        
                        if (newValue) {
                          loadBatches(newValue.Key);
                        } else {
                          setDropdownData(prev => ({ ...prev, batches: [] }));
                        }
                      }}
                      loading={loading.products}
                      disabled={isReadOnly}
                      onInputChange={(_, value) => {
                        setSearchQueries(prev => ({ ...prev, products: value }));
                        searchProducts(value);
                      }}
                      renderOption={(props, option) => (
                        <Box component="li" {...props} key={option.Key}>
                          <Box>
                            <Typography variant="body2">{option.Value}</Typography>
                            {option.SKU && (
                              <Typography variant="caption" color="text.secondary">
                                SKU: {option.SKU}
                              </Typography>
                            )}
                          </Box>
                        </Box>
                      )}
                      renderInput={(params) => (
                        <TextField
                          {...params}
                          label="Product *"
                          size="small"
                          InputProps={{
                            ...params.InputProps,
                            endAdornment: (
                              <>
                                {loading.products ? <CircularProgress color="inherit" size={16} /> : null}
                                {params.InputProps.endAdornment}
                              </>
                            ),
                          }}
                        />
                      )}
                    />
                  </FormControl>

                  <FormControl sx={{ minWidth: 150 }}>
                    <Autocomplete
                      options={dropdownData.batches}
                      getOptionLabel={(option) => option.Value}
                      isOptionEqualToValue={(option, value) => option.Key === value.Key}
                      value={selectedBatchOption}
                      onChange={(_, newValue) => {
                        setSelectedBatchOption(newValue);
                        setCurrentLineItem(prev => ({
                          ...prev,
                          batch_code: newValue?.Value || '',
                          manufacturing_date: newValue?.MfgDate || '',
                          expiry_date: newValue?.ExpDate || ''
                        }));
                      }}
                      loading={loading.batches}
                      disabled={!selectedProductOption || isReadOnly}
                      renderOption={(props, option) => (
                        <Box component="li" {...props} key={option.Key}>
                          <Box>
                            <Typography variant="body2">{option.Value}</Typography>
                            {(option.MfgDate || option.ExpDate) && (
                              <Typography variant="caption" color="text.secondary">
                                {option.MfgDate && `Mfg: ${option.MfgDate}`}
                                {option.MfgDate && option.ExpDate && ' | '}
                                {option.ExpDate && `Exp: ${option.ExpDate}`}
                              </Typography>
                            )}
                          </Box>
                        </Box>
                      )}
                      renderInput={(params) => (
                        <TextField
                          {...params}
                          label="Batch Code"
                          size="small"
                          InputProps={{
                            ...params.InputProps,
                            endAdornment: (
                              <>
                                {loading.batches ? <CircularProgress color="inherit" size={16} /> : null}
                                {params.InputProps.endAdornment}
                              </>
                            ),
                          }}
                        />
                      )}
                    />
                  </FormControl>

                  <TextField
                    label="Planned Quantity *"
                    type="number"
                    size="small"
                    sx={{ minWidth: 120 }}
                    value={currentLineItem.planned_qty || ''}
                    disabled={isReadOnly}
                    onChange={(e) => setCurrentLineItem(prev => ({ 
                      ...prev, 
                      planned_qty: parseFloat(e.target.value) || 0 
                    }))}
                  />

                  <Button
                    variant="contained"
                    onClick={addLineItem}
                    startIcon={<AddIcon />}
                    size="small"
                    sx={{ minWidth: 100, height: 40 }}
                    disabled={isReadOnly}
                  >
                    Add Item
                  </Button>
                </Stack>
              </Paper>
            )}

            {/* Display Line Items */}
            {lineItems.length > 0 && (
              <Paper sx={{ p: 2 }}>
                <Typography variant="subtitle2" sx={{ mb: 2 }}>Order Items ({lineItems.length})</Typography>
                <Box sx={{ overflowX: 'auto' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                    <thead>
                      <tr style={{ backgroundColor: '#f5f5f5' }}>
                        <th style={{ padding: '8px', textAlign: 'left', border: '1px solid #ddd' }}>#</th>
                        <th style={{ padding: '8px', textAlign: 'left', border: '1px solid #ddd' }}>Product</th>
                        <th style={{ padding: '8px', textAlign: 'left', border: '1px solid #ddd' }}>Batch</th>
                        <th style={{ padding: '8px', textAlign: 'right', border: '1px solid #ddd' }}>Planned Qty</th>
                        {!isReadOnly && (
                          <th style={{ padding: '8px', textAlign: 'center', border: '1px solid #ddd' }}>Action</th>
                        )}
                      </tr>
                    </thead>
                    <tbody>
                      {lineItems.map((item, index) => (
                        <tr key={index}>
                          <td style={{ padding: '8px', textAlign: 'left', border: '1px solid #ddd' }}>{item.line_number}</td>
                          <td style={{ padding: '8px', textAlign: 'left', border: '1px solid #ddd' }}>{item.product_name}</td>
                          <td style={{ padding: '8px', textAlign: 'left', border: '1px solid #ddd' }}>{item.batch_code}</td>
                          <td style={{ padding: '8px', textAlign: 'right', border: '1px solid #ddd' }}>{item.planned_qty}</td>
                          {!isReadOnly && (
                            <td style={{ padding: '8px', textAlign: 'center', border: '1px solid #ddd' }}>
                              <Button
                                size="small"
                                color="error"
                                onClick={() => removeLineItem(index)}
                                startIcon={<ClearIcon />}
                              >
                                Remove
                              </Button>
                            </td>
                          )}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </Box>

                {/* Order Summary */}
                <Box sx={{ mt: 2, p: 2, bgcolor: 'primary.main', color: 'white', borderRadius: 1 }}>
                  <Stack direction="row" justifyContent="space-between">
                    <Typography variant="subtitle2">
                      Total Items: {lineItems.length}
                    </Typography>
                    <Typography variant="subtitle2">
                      Total Planned Quantity: {lineItems.reduce((sum, item) => sum + (item.planned_qty || 0), 0)}
                    </Typography>
                  </Stack>
                </Box>
              </Paper>
            )}

            {/* Form Actions */}
            <Stack direction="row" spacing={2} justifyContent="flex-end" sx={{ pt: 2 }}>
              {!isReadOnly && (
                <>
                  <Button
                    type="submit"
                    variant="contained"
                    startIcon={<SaveIcon />}
                    disabled={loading.saving}
                    size="large"
                  >
                    {loading.saving ? 'Saving...' : (editMode ? 'Update Order' : 'Create Order')}
                  </Button>

                  <Button
                    type="button"
                    variant="outlined"
                    startIcon={<ClearIcon />}
                    onClick={handleClear}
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
                </>
              )}

              {/* Show Cancel/Close button when used in dialog */}
              {onClose && (
                <Button
                  type="button"
                  variant="text"
                  onClick={handleCancel}
                  disabled={loading.saving}
                  size="large"
                  sx={{ ml: 'auto' }}
                >
                  {isReadOnly ? 'Close' : 'Cancel'}
                </Button>
              )}
            </Stack>
          </Stack>
        </Box>
      </Paper>
    </Box>
  );
};

export default PrimaryOrderForm;