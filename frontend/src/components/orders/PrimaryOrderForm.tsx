import React, { useState, useEffect } from 'react';
import {
  Box,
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
  IconButton,
} from '@mui/material';
import {
  Save as SaveIcon,
  Clear as ClearIcon,
  Add as AddIcon,
  Edit as EditIcon,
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
    primaryTransportRequired: false,  // Default to false (Not required)
    priority: 'Normal',
    remarks: '',
  });

  // Dropdown data state
  const [dropdownData, setDropdownData] = useState({
    brands: [] as DropdownOption[],
    cities: [] as DropdownOption[],
    products: [] as ProductOption[],
  });

  // Loading states
  const [loading, setLoading] = useState({
    brands: false,
    cities: false,
    products: false,
    saving: false,
  });

  // Search states for autocomplete
  const [searchQueries, setSearchQueries] = useState({
    products: '',
  });

  // Line items management state
  const [lineItems, setLineItems] = useState<PrimaryOrderDetail[]>([]);
  const [editingRows, setEditingRows] = useState<{ [key: number]: boolean }>({ 0: true }); // Start with first row in edit mode
  const [newRowData, setNewRowData] = useState<{ [key: number]: Partial<PrimaryOrderDetail> }>({
    0: {
      line_number: 1,
      product_name: '',
      batch_code: '',
      planned_qty: 0,
      manufacturing_date: '',
      expiry_date: '',
    }
  });

  // Store selected options for line item form
  const [selectedProductOptions, setSelectedProductOptions] = useState<{ [key: number]: ProductOption | null }>({ 0: null });

  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // Load initial data
  useEffect(() => {
    loadBrands();
  }, []);

  // Load existing order data if in edit mode or view mode
  useEffect(() => {
    if ((editMode || viewMode) && existingOrder) {
      setFormData({
        brand: existingOrder.brand_name ? { Key: existingOrder.primary_order_brand_id, Value: existingOrder.brand_name } : null,
        city: existingOrder.city ? { Key: existingOrder.city, Value: existingOrder.city } : null,
        orderNumber: existingOrder.order_number || '',
        orderDate: existingOrder.primary_order_booking_date ? 
          new Date(existingOrder.primary_order_booking_date + 'T12:00:00') : new Date(),
        plannedDate: existingOrder.primary_order_planned_date ? 
          new Date(existingOrder.primary_order_planned_date + 'T12:00:00') : new Date(),
        primaryTransportRequired: existingOrder.primary_transport_required || false,
        priority: 'Normal',
        remarks: '',
      });

      // Load cities for the selected brand
      if (existingOrder.primary_order_brand_id) {
        loadCities(existingOrder.primary_order_brand_id);
      }

      if (existingOrder.details && existingOrder.details.length > 0) {
        setLineItems(existingOrder.details);
        
        // Set up editing states for existing line items (not in edit mode initially)
        const editingState: { [key: number]: boolean } = {};
        const rowDataState: { [key: number]: Partial<PrimaryOrderDetail> } = {};
        const productOptionsState: { [key: number]: ProductOption | null } = {};
        
        existingOrder.details.forEach((item: any, index: number) => {
          editingState[index] = false; // Not editing initially
          rowDataState[index] = {
            line_number: item.line_number,
            product_id: item.product_id,
            product_name: item.product_name,
            batch_code: item.batch_code || '',
            planned_qty: item.planned_qty,
            manufacturing_date: item.mfg_date || '',
            expiry_date: item.exp_date || '',
          };
          productOptionsState[index] = {
            Key: item.product_id,
            Value: item.product_name,
          };
        });
        
        setEditingRows(editingState);
        setNewRowData(rowDataState);
        setSelectedProductOptions(productOptionsState);
      } else {
        setLineItems([]);
        // Reset to initial state with one empty row for new items
        setEditingRows({ 0: true });
        setNewRowData({
          0: {
            line_number: 1,
            product_name: '',
            batch_code: '',
            planned_qty: 0,
            manufacturing_date: '',
            expiry_date: '',
          }
        });
        setSelectedProductOptions({ 0: null });
      }
    } else if (!editMode && !viewMode) {
      // For create mode, ensure we start with one editable row
      setEditingRows({ 0: true });
      setNewRowData({
        0: {
          line_number: 1,
          product_name: '',
          batch_code: '',
          planned_qty: 0,
          manufacturing_date: '',
          expiry_date: '',
        }
      });
      setSelectedProductOptions({ 0: null });
    }
  }, [editMode, viewMode, existingOrder]);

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
        inventoryCheck: false  // For primary orders, show all products not just those in inventory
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

  // Handle brand change
  const handleBrandChange = (newBrand: DropdownOption | null) => {
    // Clear success state when user starts making changes
    if (success) {
      setSuccess(null);
    }
    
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
    // Clear success state when user starts making changes
    if (success) {
      setSuccess(null);
    }
    
    setFormData(prev => ({ ...prev, city: newCity }));
  };

  // Add new line item row
  const addNewLineItem = () => {
    // Clear success state when user starts adding new items
    if (success) {
      setSuccess(null);
    }
    
    // Find the next available index - check both existing data and lineItems
    const maxExistingIndex = Math.max(
      ...Object.keys(newRowData).map(k => parseInt(k)),
      -1
    );
    const newIndex = maxExistingIndex + 1;
    const newLineNumber = Math.max(
      ...Object.values(newRowData).map(row => row.line_number || 0),
      lineItems.length
    ) + 1;
    
    setNewRowData(prev => ({
      ...prev,
      [newIndex]: {
        line_number: newLineNumber,
        product_name: '',
        batch_code: '',
        planned_qty: 0,
        manufacturing_date: '',
        expiry_date: '',
      }
    }));
    setEditingRows(prev => ({ ...prev, [newIndex]: true }));
    setSelectedProductOptions(prev => ({ ...prev, [newIndex]: null }));
  };

  // Update row data and auto-save to lineItems when valid
  const updateRowData = (rowId: number, field: string, value: any) => {
    setNewRowData(prev => {
      const updated = {
        ...prev,
        [rowId]: {
          ...prev[rowId],
          [field]: value
        }
      };
      
      // Auto-save to lineItems if we have required fields
      const rowData = updated[rowId];
      const selectedProduct = selectedProductOptions[rowId];
      
      if (selectedProduct && rowData && (rowData.planned_qty || 0) > 0) {
        const itemData: PrimaryOrderDetail = {
          ...rowData as PrimaryOrderDetail,
          product_id: selectedProduct.Key,
          product_name: selectedProduct.Value,
        };
        
        // Update or add to lineItems
        setLineItems(currentItems => {
          const existingIndex = currentItems.findIndex(item => item.line_number === rowData.line_number);
          if (existingIndex >= 0) {
            // Update existing
            const updatedItems = [...currentItems];
            updatedItems[existingIndex] = itemData;
            return updatedItems;
          } else {
            // Add new
            return [...currentItems, itemData];
          }
        });
        
        // Note: Removed auto-exit edit mode to allow continued typing
      }
      
      return updated;
    });
  };

  // Handle product selection
  const handleProductSelection = (rowId: number, product: ProductOption | null) => {
    setSelectedProductOptions(prev => ({ ...prev, [rowId]: product }));
    
    if (product) {
      updateRowData(rowId, 'product_id', product.Key);
      updateRowData(rowId, 'product_name', product.Value);
      
      // Check if row is now complete and auto-exit edit mode
      const rowData = newRowData[rowId];
      if (rowData && (rowData.planned_qty || 0) > 0) {
        setEditingRows(prev => ({ ...prev, [rowId]: false }));
      }
    }
  };

  // Remove row
  const removeRow = (rowId: number) => {
    // Remove from editing state
    setEditingRows(prev => {
      const updated = { ...prev };
      delete updated[rowId];
      return updated;
    });
    setNewRowData(prev => {
      const updated = { ...prev };
      delete updated[rowId];
      return updated;
    });
    setSelectedProductOptions(prev => {
      const updated = { ...prev };
      delete updated[rowId];
      return updated;
    });
    
    // Remove from lineItems if it exists there
    const rowData = newRowData[rowId];
    if (rowData && rowData.line_number) {
      setLineItems(prev => prev.filter(item => item.line_number !== rowData.line_number));
    }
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

  // Check if any rows are being edited
  const hasActiveEdits = Object.values(editingRows).some(isEditing => isEditing);

  // Check if there are incomplete rows (being edited but missing required fields)
  const hasIncompleteRows = Object.entries(editingRows).some(([rowId, isEditing]) => {
    if (!isEditing) return false;
    const rowData = newRowData[parseInt(rowId)];
    const selectedProduct = selectedProductOptions[parseInt(rowId)];
    return !selectedProduct || !rowData?.planned_qty || rowData.planned_qty <= 0;
  });

  // Check if form can be submitted - allow submission if no incomplete rows (even if some rows are being edited but complete)
  const canSubmit = !loading.saving && !hasIncompleteRows && !success;

  // Handle form submission
  const handleSubmit = async () => {
    // Prevent submission if there are incomplete rows
    if (hasIncompleteRows) {
      setError('Please complete all required fields (product and quantity) before submitting');
      return;
    }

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
        order_date: formData.orderDate.toISOString().split('T')[0] + 'T' + new Date().toTimeString().split(' ')[0],
        planned_date: formData.plannedDate.toISOString().split('T')[0] + 'T00:00:00',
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
            orderNumber: '', // Auto-generated by backend
            orderDate: new Date(),
            plannedDate: new Date(),
            primaryTransportRequired: false,  // Default to false (Not required)
            priority: 'Normal',
            remarks: '',
          });
          setLineItems([]);
          // Reset editing states and prepare for next order
          setEditingRows({ 0: true });
          setNewRowData({
            0: {
              line_number: 1,
              product_name: '',
              batch_code: '',
              planned_qty: 0,
              manufacturing_date: '',
              expiry_date: '',
            }
          });
          setSelectedProductOptions({ 0: null });
          // Clear success message after 3 seconds to allow new order creation
          setTimeout(() => {
            setSuccess(null);
          }, 3000);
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
      orderNumber: '', // Auto-generated by backend
      orderDate: new Date(),
      plannedDate: new Date(),
      primaryTransportRequired: false,  // Default to false (Not required)
      priority: 'Normal',
      remarks: '',
    });
    setLineItems([]);
    // Reset to initial state with one empty row
    setEditingRows({ 0: true });
    setNewRowData({
      0: {
        line_number: 1,
        product_name: '',
        batch_code: '',
        planned_qty: 0,
        manufacturing_date: '',
        expiry_date: '',
      }
    });
    setSelectedProductOptions({ 0: null });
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

        {hasIncompleteRows && !success && (
          <Alert severity="warning" sx={{ mb: 2 }}>
            <Typography variant="body2">
              Please complete all required fields (product and quantity) before submitting the order.
            </Typography>
          </Alert>
        )}

        <Box component="form" onSubmit={(e) => { e.preventDefault(); handleSubmit(); }}>
          <Stack spacing={3}>
            {/* Basic Info Section */}
            <Stack direction={{ xs: 'column', md: 'row' }} spacing={2}>
              <TextField
                fullWidth
                label="Order Number"
                value={editMode ? formData.orderNumber : ''}
                placeholder={editMode ? '' : 'Auto-generated (P-001, P-002, etc.)'}
                onChange={(e) => setFormData(prev => ({ ...prev, orderNumber: e.target.value }))}
                disabled
                helperText={editMode ? '' : 'Order number will be automatically generated when creating'}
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
              <TextField
                fullWidth
                label="Planned Delivery Date"
                type="date"
                value={formData.plannedDate.toISOString().split('T')[0]}
                onChange={(e) => setFormData(prev => ({ ...prev, plannedDate: new Date(e.target.value) }))}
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

            {/* Primary Transport Toggle */}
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
            </Stack>

            {/* Order Line Items */}
            <Divider>
              <Typography variant="subtitle1" color="text.secondary">
                Order Line Items
              </Typography>
            </Divider>

            {/* Line Items Table with Auto-save */}
            <Paper sx={{ p: 2 }}>
              <Box display="flex" justifyContent="space-between" alignItems="center" sx={{ mb: 2 }}>
                <Typography variant="subtitle2">Order Items ({lineItems.length})</Typography>
                {!isReadOnly && (
                  <Button
                    variant="outlined"
                    onClick={addNewLineItem}
                    startIcon={<AddIcon />}
                    size="small"
                  >
                    Add Row
                  </Button>
                )}
              </Box>
              
              <Box sx={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                  <thead>
                    <tr style={{ backgroundColor: '#f5f5f5' }}>
                      <th style={{ padding: '8px', textAlign: 'left', border: '1px solid #ddd', minWidth: '40px' }}>#</th>
                      <th style={{ padding: '8px', textAlign: 'left', border: '1px solid #ddd', minWidth: '250px' }}>Product</th>
                      <th style={{ padding: '8px', textAlign: 'left', border: '1px solid #ddd', minWidth: '120px' }}>Batch Code</th>
                      <th style={{ padding: '8px', textAlign: 'left', border: '1px solid #ddd', minWidth: '140px' }}>Mfg Date</th>
                      <th style={{ padding: '8px', textAlign: 'left', border: '1px solid #ddd', minWidth: '140px' }}>Expiry Date</th>
                      <th style={{ padding: '8px', textAlign: 'right', border: '1px solid #ddd', minWidth: '120px' }}>Planned Qty</th>
                      {!isReadOnly && (
                        <th style={{ padding: '8px', textAlign: 'center', border: '1px solid #ddd', minWidth: '80px' }}>Remove</th>
                      )}
                    </tr>
                  </thead>
                  <tbody>
                    {/* Render existing and editing rows */}
                    {Object.entries(newRowData).map(([rowIdStr, rowData]) => {
                      const rowId = parseInt(rowIdStr);
                      const isEditing = editingRows[rowId];
                      const selectedProduct = selectedProductOptions[rowId];
                      
                      return (
                        <tr key={`row-${rowId}`}>
                          <td style={{ padding: '4px', textAlign: 'left', border: '1px solid #ddd' }}>
                            {rowData.line_number}
                          </td>
                          <td style={{ padding: '4px', textAlign: 'left', border: '1px solid #ddd' }}>
                            {isEditing ? (
                              <FormControl fullWidth size="small">
                                <Autocomplete
                                  options={dropdownData.products}
                                  getOptionLabel={(option) => option.Value}
                                  isOptionEqualToValue={(option, value) => option.Key === value.Key}
                                  value={selectedProduct || null}
                                  onChange={(_, newValue) => handleProductSelection(rowId, newValue)}
                                  loading={loading.products}
                                  noOptionsText="Start typing to search products..."
                                  onInputChange={(_, value) => {
                                    setSearchQueries(prev => ({ ...prev, products: value }));
                                    searchProducts(value);
                                  }}
                                  renderInput={(params) => (
                                    <TextField
                                      {...params}
                                      size="small"
                                      placeholder="Select product..."
                                      sx={{ minWidth: 250 }}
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
                            ) : (
                              <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', minHeight: '40px' }}>
                                <Typography variant="body2" sx={{ minWidth: 250 }}>
                                  {selectedProduct?.Value || rowData.product_name || 'No product selected'}
                                </Typography>
                                {!isReadOnly && (
                                  <IconButton
                                    size="small"
                                    onClick={() => setEditingRows(prev => ({ ...prev, [rowId]: true }))}
                                    color="primary"
                                  >
                                    <EditIcon fontSize="small" />
                                  </IconButton>
                                )}
                              </Box>
                            )}
                          </td>
                          <td style={{ padding: '4px', textAlign: 'left', border: '1px solid #ddd' }}>
                            {isEditing ? (
                              <TextField
                                size="small"
                                placeholder="Batch code"
                                value={rowData.batch_code || ''}
                                onChange={(e) => updateRowData(rowId, 'batch_code', e.target.value)}
                                sx={{ minWidth: 120 }}
                              />
                            ) : (
                              <Typography variant="body2" sx={{ minHeight: '40px', display: 'flex', alignItems: 'center', minWidth: 120 }}>
                                {rowData.batch_code || '-'}
                              </Typography>
                            )}
                          </td>
                          <td style={{ padding: '4px', textAlign: 'left', border: '1px solid #ddd' }}>
                            {isEditing ? (
                              <TextField
                                type="date"
                                size="small"
                                value={rowData.manufacturing_date || ''}
                                onChange={(e) => updateRowData(rowId, 'manufacturing_date', e.target.value)}
                                InputLabelProps={{ shrink: true }}
                                sx={{ minWidth: 140 }}
                              />
                            ) : (
                              <Typography variant="body2" sx={{ minHeight: '40px', display: 'flex', alignItems: 'center', minWidth: 140 }}>
                                {rowData.manufacturing_date || '-'}
                              </Typography>
                            )}
                          </td>
                          <td style={{ padding: '4px', textAlign: 'left', border: '1px solid #ddd' }}>
                            {isEditing ? (
                              <TextField
                                type="date"
                                size="small"
                                value={rowData.expiry_date || ''}
                                onChange={(e) => updateRowData(rowId, 'expiry_date', e.target.value)}
                                InputLabelProps={{ shrink: true }}
                                sx={{ minWidth: 140 }}
                              />
                            ) : (
                              <Typography variant="body2" sx={{ minHeight: '40px', display: 'flex', alignItems: 'center', minWidth: 140 }}>
                                {rowData.expiry_date || '-'}
                              </Typography>
                            )}
                          </td>
                          <td style={{ padding: '4px', textAlign: 'right', border: '1px solid #ddd' }}>
                            {isEditing ? (
                              <TextField
                                type="number"
                                size="small"
                                placeholder="Qty"
                                value={rowData.planned_qty || ''}
                                onChange={(e) => updateRowData(rowId, 'planned_qty', parseFloat(e.target.value) || 0)}
                                onBlur={() => {
                                  // Exit edit mode when user finishes typing if row is complete
                                  const selectedProduct = selectedProductOptions[rowId];
                                  if (selectedProduct && rowData && (rowData.planned_qty || 0) > 0) {
                                    setEditingRows(prev => ({ ...prev, [rowId]: false }));
                                  }
                                }}
                                sx={{ minWidth: 120 }}
                                inputProps={{ min: 0 }}
                              />
                            ) : (
                              <Typography variant="body2" sx={{ minHeight: '40px', display: 'flex', alignItems: 'center', justifyContent: 'flex-end', minWidth: 120 }}>
                                {rowData.planned_qty || 0}
                              </Typography>
                            )}
                          </td>
                          {!isReadOnly && (
                            <td style={{ padding: '4px', textAlign: 'center', border: '1px solid #ddd' }}>
                              <IconButton
                                size="small"
                                onClick={() => removeRow(rowId)}
                                color="error"
                              >
                                <ClearIcon fontSize="small" />
                              </IconButton>
                            </td>
                          )}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </Box>

              {/* Order Summary */}
              {lineItems.length > 0 && (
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
              )}
            </Paper>

            {/* Form Actions */}
            <Stack direction="row" spacing={2} justifyContent="flex-end" sx={{ pt: 2 }}>
              {!isReadOnly && (
                <>
                  <Button
                    type="submit"
                    variant="contained"
                    startIcon={<SaveIcon />}
                    disabled={!canSubmit}
                    size="large"
                  >
                    {loading.saving 
                      ? 'Saving...' 
                      : hasIncompleteRows
                        ? 'Complete Required Fields'
                        : success 
                          ? 'Order Created!' 
                          : (editMode ? 'Update Order' : 'Create Order')
                    }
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