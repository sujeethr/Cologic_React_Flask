/**
 * Warehouse Loadout Page
 * 
 * Provides interface for warehouse loadout operations:
 * - City selection with auto-warehouse detection (default) or manual warehouse selection
 * - Warehouse order listing in card format with detailed view
 * - Inline batch allocation and loadout execution
 * - Toggle between auto-detection and manual warehouse selection modes
 */

import React, { useState, useEffect } from 'react';
import {
  Box,
  Typography,
  Paper,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Button,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Chip,
  Alert,
  CircularProgress,
  Card,
  CardContent,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions
} from '@mui/material';
import {
  LocalShipping as TruckIcon,
  Inventory as InventoryIcon,
  CheckCircle as CheckIcon,
  AutoFixHigh as AutoIcon
} from '@mui/icons-material';
import { SelectChangeEvent } from '@mui/material/Select';
import loadoutService, { 
  City, 
  Warehouse, 
  WarehouseOrder,
  WarehouseOrderDetails
} from '../../services/loadoutService';

const WarehouseLoadoutPage: React.FC = () => {
  // State management
  const [cities, setCities] = useState<City[]>([]);
  const [warehouses, setWarehouses] = useState<Warehouse[]>([]);
  const [warehouseOrders, setWarehouseOrders] = useState<WarehouseOrder[]>([]);
  
  const [selectedCity, setSelectedCity] = useState<string>('');
  const [selectedWarehouse, setSelectedWarehouse] = useState<number | ''>('');
  const [selectedOrderId, setSelectedOrderId] = useState<number | null>(null);
  const [orderDetails, setOrderDetails] = useState<WarehouseOrderDetails | null>(null);
  
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [autoWarehouseSelection, setAutoWarehouseSelection] = useState(true);
  const [successModalOpen, setSuccessModalOpen] = useState(false);
  const [loadoutResult, setLoadoutResult] = useState<any>(null);

  // Load initial data
  useEffect(() => {
    loadCities();
  }, []);

  useEffect(() => {
    if (selectedCity) {
      if (autoWarehouseSelection) {
        // Auto-load warehouse orders directly from city selection
        loadWarehouseOrdersByCity(selectedCity);
      } else {
        // Load warehouses for manual selection
        loadWarehouses(selectedCity);
      }
    } else {
      setWarehouses([]);
      setSelectedWarehouse('');
      setWarehouseOrders([]);
    }
  }, [selectedCity, autoWarehouseSelection]);

  useEffect(() => {
    if (selectedWarehouse && !autoWarehouseSelection) {
      loadWarehouseOrders(selectedWarehouse);
    } else if (!autoWarehouseSelection) {
      setWarehouseOrders([]);
    }
  }, [selectedWarehouse, autoWarehouseSelection]);

  // Data loading functions
  const loadCities = async () => {
    try {
      setLoading(true);
      const cityData = await loadoutService.getCities();
      setCities(cityData);
    } catch (err) {
      setError('Failed to load cities');
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const loadWarehouses = async (city: string) => {
    try {
      setLoading(true);
      const warehouseData = await loadoutService.getWarehouses(city);
      setWarehouses(warehouseData);
    } catch (err) {
      setError('Failed to load warehouses');
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const loadWarehouseOrders = async (warehouseId: number) => {
    try {
      setLoading(true);
      const orderData = await loadoutService.getWarehouseOrders(warehouseId, 'planned');
      setWarehouseOrders(orderData);
    } catch (err) {
      setError('Failed to load warehouse orders');
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const loadWarehouseOrdersByCity = async (city: string) => {
    try {
      setLoading(true);
      const orderData = await loadoutService.getWarehouseOrdersByCity(city, 'planned');
      setWarehouseOrders(orderData);
    } catch (err) {
      setError('Failed to load warehouse orders');
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const loadOrderDetails = async (whOrderId: number) => {
    try {
      setLoading(true);
      const detailData = await loadoutService.getWarehouseOrderDetails(whOrderId);
      setOrderDetails(detailData);
      setSelectedOrderId(whOrderId);
    } catch (err) {
      setError('Failed to load order details');
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  // Event handlers
  const handleSelectOrder = (whOrderId: number) => {
    loadOrderDetails(whOrderId);
  };

  const handleCityChange = (event: SelectChangeEvent<string>) => {
    const newCity = event.target.value;
    setSelectedCity(newCity);
    setSelectedWarehouse('');
    setWarehouseOrders([]);
    setSelectedOrderId(null);
    setOrderDetails(null);
    setError(null);
    setSuccess(null);
    
    // Clear warehouses if switching to auto mode or if no city selected
    if (autoWarehouseSelection || !newCity) {
      setWarehouses([]);
    }
  };

  const handleWarehouseChange = (event: SelectChangeEvent<number | ''>) => {
    setSelectedWarehouse(event.target.value as number);
    setWarehouseOrders([]);
    setSelectedOrderId(null);
    setOrderDetails(null);
    setError(null);
    setSuccess(null);
  };

  // Execute loadout directly
  const handleExecuteLoadout = async () => {
    try {
      setLoading(true);
      setError(null);
      setSuccess(null);
      
      if (!orderDetails || !selectedOrderId) {
        setError('No order selected for loadout');
        return;
      }
      
      // Get all actual quantity inputs from the form
      const actualQtyInputs = document.querySelectorAll('input[type="number"]') as NodeListOf<HTMLInputElement>;
      const actualQuantities: { [productId: number]: number } = {};
      
      // Parse actual quantities from inputs (match with products in order)
      orderDetails.products.forEach((product: any, index: number) => {
        if (actualQtyInputs[index]) {
          const actualQty = parseFloat(actualQtyInputs[index].value) || 0;
          actualQuantities[product.product_id] = actualQty;
        }
      });
      
      // Build loadout details using existing batch allocations from order data
      const loadoutDetails = orderDetails.products
        .filter((product: any) => {
          const actualQty = actualQuantities[product.product_id] || 0;
          return actualQty > 0;
        })
        .map((product: any) => {
          const actualQty = actualQuantities[product.product_id] || 0;
          
          // Create batch allocations based on available batches with actual_qty as selected_qty
          const batchAllocations = product.available_batches?.length > 0 
            ? product.available_batches.map((batch: any) => ({
                inventory_id: batch.inventory_id,
                batch_code: batch.batch_code || null, // Handle null/blank batch codes
                selected_qty: actualQty, // Use the actual quantity entered by user
                mfg_date: batch.mfg_date,
                exp_date: batch.exp_date
              }))
            : [{
                inventory_id: null, // No specific inventory ID
                batch_code: null,   // Null batch code - will match any batch in backend
                selected_qty: actualQty, // Use the actual quantity entered by user
                mfg_date: null,
                exp_date: null
              }];
          
          return {
            wh_order_detail_id: product.wh_order_detail_id,
            product_id: product.product_id,
            product_name: product.product_name,
            planned_qty: product.planned_qty,
            actual_qty: actualQty,
            batch_allocations: batchAllocations // Properly constructed batch data
          };
        });
      
      if (loadoutDetails.length === 0) {
        setError('No products with valid quantities to load out');
        return;
      }
      
      const loadoutRequest = {
        wh_order_id: selectedOrderId,
        loadout_details: loadoutDetails,
        user_id: 'current_user', // TODO: Get from auth context
        notes: `Loadout executed via web interface - ${new Date().toISOString()}`
      };
      
      console.log('Executing loadout request:', loadoutRequest);
      
      const response = await loadoutService.executeLoadout(loadoutRequest);
      
      if (response.success) {
        // Store the result and show success modal
        setLoadoutResult({
          orderId: selectedOrderId,
          productsCount: loadoutDetails.length,
          totalQuantity: loadoutDetails.reduce((sum: number, item: any) => sum + (item.actual_qty || 0), 0),
          response: response
        });
        setSuccessModalOpen(true);
        
        // Refresh the entire page data
        if (selectedWarehouse) {
          // Refresh warehouse orders list
          const orders = await loadoutService.getWarehouseOrders(selectedWarehouse);
          setWarehouseOrders(orders);
          
          // Clear current order details to force re-selection
          setOrderDetails(null);
          setSelectedOrderId(null);
        }
      } else {
        throw new Error(response.error || 'Failed to execute loadout');
      }
      
    } catch (err) {
      console.error('Error executing loadout:', err);
      setError(err instanceof Error ? err.message : 'Failed to execute loadout');
    } finally {
      setLoading(false);
    }
  };

  // Close success modal
  const handleCloseSuccessModal = () => {
    setSuccessModalOpen(false);
    setLoadoutResult(null);
  };

  return (
    <Box sx={{ p: 3 }}>
      <Typography variant="h4" component="h1" sx={{ fontWeight: 600, mb: 3 }}>
        Warehouse Loadout
      </Typography>

      {/* Success/Error Messages */}
      {error && (
        <Alert 
          severity="error" 
          sx={{ mb: 3 }}
          onClose={() => setError(null)}
        >
          {error}
        </Alert>
      )}

      {success && (
        <Alert 
          severity="success" 
          sx={{ mb: 3 }}
          onClose={() => setSuccess(null)}
        >
          {success}
        </Alert>
      )}

      {/* City and Warehouse Selection */}
      <Paper sx={{ p: 3, mb: 3 }}>
        <Typography variant="h6" gutterBottom>
          Select Location
        </Typography>
        
        <Box sx={{ display: 'flex', gap: 2, flexWrap: 'wrap', alignItems: 'center' }}>
          <Box sx={{ flex: 1, minWidth: 200 }}>
            <FormControl fullWidth>
              <InputLabel>City</InputLabel>
              <Select
                value={selectedCity}
                onChange={handleCityChange}
                label="City"
                disabled={loading}
              >
                <MenuItem value="">Select City</MenuItem>
                {cities.map((city) => (
                  <MenuItem key={city.city_name} value={city.city_name}>
                    {city.city_name}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
          </Box>
          
          {!autoWarehouseSelection && (
            <Box sx={{ flex: 1, minWidth: 200 }}>
              <FormControl fullWidth>
                <InputLabel>Warehouse</InputLabel>
                <Select
                  value={selectedWarehouse}
                  onChange={handleWarehouseChange}
                  label="Warehouse"
                  disabled={loading || !selectedCity}
                >
                  <MenuItem value="">Select Warehouse</MenuItem>
                  {warehouses.map((warehouse) => (
                    <MenuItem key={warehouse.warehouse_id} value={warehouse.warehouse_id}>
                      {warehouse.warehouse_name}
                    </MenuItem>
                  ))}
                </Select>
              </FormControl>
            </Box>
          )}

          {autoWarehouseSelection && selectedCity && warehouseOrders.length > 0 && (
            <Box sx={{ 
              flex: 1, 
              minWidth: 200, 
              p: 2, 
              bgcolor: 'success.light', 
              borderRadius: 1,
              display: 'flex',
              alignItems: 'center',
              gap: 1
            }}>
              <CheckIcon sx={{ color: 'success.dark' }} />
              <Typography variant="body2" color="success.dark">
                Auto-detected warehouse for {selectedCity}
              </Typography>
            </Box>
          )}

          <Button
            onClick={() => setAutoWarehouseSelection(!autoWarehouseSelection)}
            variant="outlined"
            size="small"
            startIcon={<AutoIcon />}
            sx={{ minWidth: 160 }}
          >
            {autoWarehouseSelection ? 'Manual Select' : 'Auto Detect'}
          </Button>
        </Box>
      </Paper>

      {/* Warehouse Orders List - Clickable Cards */}
      {warehouseOrders.length > 0 && (autoWarehouseSelection ? selectedCity : selectedWarehouse) && (
        <Paper sx={{ p: 3, mb: 3 }}>
          <Typography variant="h6" gutterBottom>
            Planned Warehouse Orders ({warehouseOrders.length})
            {autoWarehouseSelection && (
              <Chip 
                label="Auto-detected" 
                size="small" 
                color="success" 
                sx={{ ml: 1 }} 
              />
            )}
          </Typography>
          
          <Box sx={{ 
            display: 'grid', 
            gridTemplateColumns: { xs: '1fr', md: 'repeat(2, 1fr)', lg: 'repeat(3, 1fr)' },
            gap: 2 
          }}>
            {warehouseOrders.map((order) => (
              <Card 
                key={order.wh_order_id}
                sx={{ 
                  cursor: 'pointer',
                  border: selectedOrderId === order.wh_order_id ? 2 : 0,
                  borderColor: 'primary.main',
                  '&:hover': { 
                    boxShadow: 4,
                    transform: 'translateY(-2px)',
                    transition: 'all 0.2s'
                  }
                }}
                onClick={() => handleSelectOrder(order.wh_order_id)}
              >
                <CardContent>
                  <Box sx={{ display: 'flex', alignItems: 'center', mb: 2 }}>
                    <TruckIcon sx={{ mr: 1, color: 'primary.main' }} />
                    <Typography variant="h6">
                      Order #{order.wh_order_id}
                    </Typography>
                  </Box>
                  
                  <Typography variant="body2" color="text.secondary" gutterBottom>
                    <strong>Vehicle:</strong> {order.vehicle_code} - {order.vehicle_name}
                  </Typography>
                  
                  <Typography variant="body2" color="text.secondary" gutterBottom>
                    <strong>Trip:</strong> {order.trip_city} on {loadoutService.formatDate(order.trip_date)}
                  </Typography>
                  
                  <Typography variant="body2" color="text.secondary" gutterBottom>
                    <strong>Total Qty:</strong> {order.total_qty} units
                  </Typography>
                  
                  <Chip 
                    label={order.status}
                    size="small"
                    color={order.status === 'planned' ? 'warning' : 'default'}
                    sx={{ mt: 1 }}
                  />
                </CardContent>
              </Card>
            ))}
          </Box>
        </Paper>
      )}

      {/* No Orders Message */}
      {selectedCity && autoWarehouseSelection && warehouseOrders.length === 0 && !loading && (
        <Paper sx={{ p: 3, mb: 3, textAlign: 'center' }}>
          <Typography variant="h6" color="text.secondary" gutterBottom>
            No Warehouse Orders Found
          </Typography>
          <Typography variant="body2" color="text.secondary">
            No planned warehouse orders found for <strong>{selectedCity}</strong>.
            Orders may already be completed or no trips are scheduled for this location.
          </Typography>
        </Paper>
      )}

      {!autoWarehouseSelection && selectedCity && !selectedWarehouse && warehouses.length === 0 && !loading && (
        <Paper sx={{ p: 3, mb: 3, textAlign: 'center' }}>
          <Typography variant="h6" color="text.secondary" gutterBottom>
            No Warehouses Found
          </Typography>
          <Typography variant="body2" color="text.secondary">
            No warehouses found for <strong>{selectedCity}</strong>.
          </Typography>
        </Paper>
      )}

      {!autoWarehouseSelection && selectedWarehouse && warehouseOrders.length === 0 && !loading && (
        <Paper sx={{ p: 3, mb: 3, textAlign: 'center' }}>
          <Typography variant="h6" color="text.secondary" gutterBottom>
            No Warehouse Orders Found
          </Typography>
          <Typography variant="body2" color="text.secondary">
            No planned warehouse orders found for the selected warehouse.
          </Typography>
        </Paper>
      )}

      {/* Product Details Table - Shows when order is selected */}
      {orderDetails && (
        <Paper sx={{ mb: 3 }}>
          <Box sx={{ p: 2, borderBottom: '1px solid', borderColor: 'divider', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <Typography variant="h6">
              Loadout Details - Order #{orderDetails.header.wh_order_id}
            </Typography>
            <Button
              variant="contained"
              color="primary"
              startIcon={<CheckIcon />}
              onClick={handleExecuteLoadout}
            >
              Execute Loadout
            </Button>
          </Box>
          
          <TableContainer>
            <Table size="small">
              <TableHead>
                <TableRow sx={{ backgroundColor: 'grey.50' }}>
                  <TableCell><strong>Product Name</strong></TableCell>
                  <TableCell><strong>SKU</strong></TableCell>
                  <TableCell><strong>Brand</strong></TableCell>
                  <TableCell><strong>Planned Qty</strong></TableCell>
                  <TableCell><strong>Actual Qty</strong></TableCell>
                  <TableCell><strong>Batch Code</strong></TableCell>
                  <TableCell><strong>Mfg Date</strong></TableCell>
                  <TableCell><strong>Exp Date</strong></TableCell>
                  <TableCell><strong>Available Qty</strong></TableCell>
                  <TableCell><strong>Before → After</strong></TableCell>
                  <TableCell><strong>Status</strong></TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {orderDetails.products.map((product: any) => (
                  product.available_batches && product.available_batches.length > 0 ? (
                    product.available_batches.map((batch: any, batchIndex: number) => (
                      <TableRow 
                        key={`${product.product_id}-${batch.inventory_id}`}
                        sx={{ 
                          '&:hover': { backgroundColor: 'grey.50' },
                          '& .MuiTableCell-root': { py: 2 }
                        }}
                      >
                        {/* Only show product info on first batch row */}
                        {batchIndex === 0 && (
                          <>
                            <TableCell rowSpan={product.available_batches.length}>
                              <Typography variant="body2" fontWeight="medium">
                                {product.product_name}
                              </Typography>
                            </TableCell>
                            <TableCell rowSpan={product.available_batches.length}>
                              <Typography variant="body2">
                                {product.sku_id}
                              </Typography>
                            </TableCell>
                            <TableCell rowSpan={product.available_batches.length}>
                              <Typography variant="body2">
                                {product.brand_name}
                              </Typography>
                            </TableCell>
                            <TableCell rowSpan={product.available_batches.length}>
                              <Typography variant="body2" fontWeight="bold">
                                {product.planned_qty}
                              </Typography>
                            </TableCell>
                            <TableCell rowSpan={product.available_batches.length}>
                              <TextField
                                size="small"
                                type="number"
                                defaultValue={product.actual_qty}
                                sx={{ width: 80 }}
                                inputProps={{ min: 0, max: product.planned_qty }}
                              />
                            </TableCell>
                          </>
                        )}
                        
                        {/* Batch-specific columns */}
                        <TableCell>
                          <Chip 
                            label={batch.batch_code}
                            size="small"
                            variant="outlined"
                            sx={{ fontFamily: 'monospace' }}
                          />
                        </TableCell>
                        <TableCell>
                          <Typography variant="body2">
                            {batch.mfg_date ? loadoutService.formatDate(batch.mfg_date) : 'N/A'}
                          </Typography>
                        </TableCell>
                        <TableCell>
                          <Typography variant="body2">
                            {batch.exp_date ? loadoutService.formatDate(batch.exp_date) : 'N/A'}
                          </Typography>
                        </TableCell>
                        <TableCell>
                          <Typography variant="body2">
                            {batch.quantity_available}
                          </Typography>
                        </TableCell>
                        <TableCell>
                          <Typography variant="body2" fontWeight="medium">
                            {batch.quantity_available} → {batch.quantity_available - (product.actual_qty || 0)}
                          </Typography>
                        </TableCell>
                        <TableCell>
                          <Chip 
                            label="Good"
                            size="small"
                            color="success"
                            sx={{ fontWeight: 'bold' }}
                          />
                        </TableCell>
                      </TableRow>
                    ))
                  ) : (
                    <TableRow key={product.product_id}>
                      <TableCell>
                        <Typography variant="body2" fontWeight="medium">
                          {product.product_name}
                        </Typography>
                      </TableCell>
                      <TableCell>
                        <Typography variant="body2">
                          {product.sku_id}
                        </Typography>
                      </TableCell>
                      <TableCell>
                        <Typography variant="body2">
                          {product.brand_name}
                        </Typography>
                      </TableCell>
                      <TableCell>
                        <Typography variant="body2" fontWeight="bold">
                          {product.planned_qty}
                        </Typography>
                      </TableCell>
                      <TableCell>
                        <TextField
                          size="small"
                          type="number"
                          defaultValue={product.actual_qty}
                          sx={{ width: 80 }}
                          inputProps={{ min: 0, max: product.planned_qty }}
                        />
                      </TableCell>
                      <TableCell colSpan={6}>
                        <Alert severity="warning">
                          No inventory batches available for this product
                        </Alert>
                      </TableCell>
                    </TableRow>
                  )
                ))}
              </TableBody>
            </Table>
          </TableContainer>
        </Paper>
      )}

      {/* Loading Indicator */}
      {loading && (
        <Box sx={{ display: 'flex', justifyContent: 'center', p: 3 }}>
          <CircularProgress />
        </Box>
      )}

      {/* No Data Messages */}
      {!loading && selectedWarehouse && warehouseOrders.length === 0 && (
        <Paper sx={{ p: 3, textAlign: 'center' }}>
          <InventoryIcon sx={{ fontSize: 64, color: 'text.secondary', mb: 2 }} />
          <Typography variant="h6" color="text.secondary">
            No planned warehouse orders found
          </Typography>
          <Typography variant="body2" color="text.secondary">
            All orders for this warehouse may have been completed already.
          </Typography>
        </Paper>
      )}

      {/* Success Modal */}
      <Dialog
        open={successModalOpen}
        onClose={handleCloseSuccessModal}
        maxWidth="sm"
        fullWidth
      >
        <DialogTitle>
          <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, color: 'success.main' }}>
            <CheckIcon fontSize="large" />
            <Typography variant="h6" color="success.main">
              Loadout Executed Successfully!
            </Typography>
          </Box>
        </DialogTitle>
        
        <DialogContent>
          {loadoutResult && (
            <Box sx={{ textAlign: 'center', py: 2 }}>
              <Typography variant="h4" sx={{ fontWeight: 'bold', color: 'success.main', mb: 2 }}>
                ✅ Order #{loadoutResult.orderId}
              </Typography>
              
              <Paper sx={{ p: 3, bgcolor: 'success.50', border: '1px solid', borderColor: 'success.200', mb: 2 }}>
                <Typography variant="h6" sx={{ mb: 1, color: 'success.dark' }}>
                  Loadout Summary
                </Typography>
                <Typography variant="body1" sx={{ mb: 1 }}>
                  <strong>{loadoutResult.productsCount}</strong> products loaded
                </Typography>
                <Typography variant="body1" sx={{ color: 'text.secondary' }}>
                  <strong>{loadoutResult.totalQuantity}</strong> total units transferred
                </Typography>
              </Paper>
              
              <Alert severity="success" sx={{ mb: 2 }}>
                <Typography variant="body2">
                  Inventory has been updated and the warehouse order status has been marked as complete.
                  You can now proceed with the next loadout operation.
                </Typography>
              </Alert>
              
              <Typography variant="body2" color="text.secondary">
                The page has been refreshed to show the latest order status.
              </Typography>
            </Box>
          )}
        </DialogContent>
        
        <DialogActions sx={{ justifyContent: 'center', p: 2 }}>
          <Button
            onClick={handleCloseSuccessModal}
            variant="contained"
            size="large"
            sx={{ minWidth: 120 }}
          >
            Continue
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default WarehouseLoadoutPage;