/**
 * Warehouse Loadout Page
 * 
 * Provides interface for warehouse loadout operations:
 * - City and warehouse selection  
 * - Warehouse order listing with trip/vehicle details
 * - Detailed batch-wise loadout with inventory tracking
 * - Real-time before/after quantity display
 */

import React, { useState, useEffect } from 'react';
import {
  Box,
  Typography,
  Paper,
  Grid,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Card,
  CardContent,
  CardActions,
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
  Collapse,
  IconButton,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Tooltip,
  CircularProgress,
  Accordion,
  AccordionSummary,
  AccordionDetails
} from '@mui/material';
import {
  ExpandMore as ExpandMoreIcon,
  ExpandLess as ExpandLessIcon,
  LocalShipping as TruckIcon,
  Inventory as InventoryIcon,
  CheckCircle as CheckIcon,
  Warning as WarningIcon,
  Error as ErrorIcon,
  AutoFixHigh as AutoIcon
} from '@mui/icons-material';
import { SelectChangeEvent } from '@mui/material/Select';
import loadoutService, { 
  City, 
  Warehouse, 
  WarehouseOrder, 
  WarehouseOrderDetails, 
  ProductDetail, 
  BatchInfo,
  LoadoutDetail 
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
  const [expandedProducts, setExpandedProducts] = useState<Set<number>>(new Set());
  
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  
  const [loadoutDialogOpen, setLoadoutDialogOpen] = useState(false);
  const [executingLoadout, setExecutingLoadout] = useState(false);

  // Load initial data
  useEffect(() => {
    loadCities();
  }, []);

  useEffect(() => {
    if (selectedCity) {
      loadWarehouses(selectedCity);
    } else {
      setWarehouses([]);
      setSelectedWarehouse('');
    }
  }, [selectedCity]);

  useEffect(() => {
    if (selectedWarehouse) {
      loadWarehouseOrders(selectedWarehouse);
    } else {
      setWarehouseOrders([]);
      setSelectedOrderId(null);
      setOrderDetails(null);
    }
  }, [selectedWarehouse, selectedCity]);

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

  const loadOrderDetails = async (whOrderId: number) => {
    try {
      setLoading(true);
      const detailData = await loadoutService.getWarehouseOrderDetails(whOrderId);
      setOrderDetails(detailData);
      setSelectedOrderId(whOrderId);
      
      // Auto-allocate batches for all products using FEFO logic
      detailData.products.forEach(product => {
        loadoutService.autoAllocateBatches(product, product.actual_qty);
      });
      
      // Trigger re-render
      setOrderDetails({...detailData});
    } catch (err) {
      setError('Failed to load order details');
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  // Event handlers
  const handleCityChange = (event: SelectChangeEvent<string>) => {
    setSelectedCity(event.target.value);
    setError(null);
    
    // Clear all dependent state when city changes
    setWarehouses([]);
    setSelectedWarehouse('');
    setWarehouseOrders([]);
    setSelectedOrderId(null);
    setOrderDetails(null);
    setExpandedProducts(new Set());
  };

  const handleWarehouseChange = (event: SelectChangeEvent<number | ''>) => {
    setSelectedWarehouse(event.target.value as number);
    setError(null);
    
    // Clear order-related state when warehouse changes
    setWarehouseOrders([]);
    setSelectedOrderId(null);
    setOrderDetails(null);
    setExpandedProducts(new Set());
  };

  const handleSelectOrder = (whOrderId: number) => {
    // Clear previous order details when selecting a new order
    setOrderDetails(null);
    setExpandedProducts(new Set());
    setSelectedOrderId(whOrderId);
    
    loadOrderDetails(whOrderId);
  };

  const handleProductExpand = (productId: number) => {
    const newExpanded = new Set(expandedProducts);
    if (newExpanded.has(productId)) {
      newExpanded.delete(productId);
    } else {
      newExpanded.add(productId);
    }
    setExpandedProducts(newExpanded);
  };

  const handleActualQuantityChange = (productId: number, newQuantity: number) => {
    if (!orderDetails) return;
    
    const updatedDetails = { ...orderDetails };
    const product = updatedDetails.products.find(p => p.product_id === productId);
    
    if (product) {
      product.actual_qty = newQuantity;
      // Auto-reallocate batches when actual quantity changes
      loadoutService.autoAllocateBatches(product, newQuantity);
      setOrderDetails(updatedDetails);
    }
  };

  const handleBatchQuantityChange = (productId: number, inventoryId: number, newQuantity: number) => {
    if (!orderDetails) return;
    
    const updatedDetails = { ...orderDetails };
    const product = updatedDetails.products.find(p => p.product_id === productId);
    const batch = product?.available_batches.find(b => b.inventory_id === inventoryId);
    
    if (batch) {
      batch.selected_qty = Math.max(0, Math.min(newQuantity, batch.quantity_available));
      setOrderDetails(updatedDetails);
    }
  };

  const handleAutoAllocate = (productId: number) => {
    if (!orderDetails) return;
    
    const product = orderDetails.products.find(p => p.product_id === productId);
    if (product) {
      loadoutService.autoAllocateBatches(product, product.actual_qty);
      setOrderDetails({...orderDetails});
    }
  };

  const handleExecuteLoadout = async () => {
    if (!orderDetails) return;
    
    try {
      setExecutingLoadout(true);
      
      // Validate all products
      const allErrors: string[] = [];
      for (const product of orderDetails.products) {
        const validation = loadoutService.validateBatchAllocations(product);
        if (!validation.isValid) {
          allErrors.push(...validation.errors);
        }
      }
      
      if (allErrors.length > 0) {
        setError(allErrors.join('; '));
        return;
      }
      
      // Prepare loadout request
      const loadoutDetails: LoadoutDetail[] = orderDetails.products.map(product => ({
        wh_order_detail_id: product.wh_order_detail_id,
        product_id: product.product_id,
        planned_qty: product.planned_qty,
        actual_qty: product.actual_qty,
        batch_allocations: product.available_batches
          .filter(batch => batch.selected_qty > 0)
          .map(batch => ({
            inventory_id: batch.inventory_id,
            batch_code: batch.batch_code,
            selected_qty: batch.selected_qty,
            mfg_date: batch.mfg_date || undefined,
            exp_date: batch.exp_date || undefined
          }))
      }));
      
      const result = await loadoutService.executeLoadout({
        wh_order_id: orderDetails.header.wh_order_id,
        loadout_details: loadoutDetails,
        user_id: 'current_user', // TODO: Get from auth context
        notes: 'Executed from warehouse loadout interface'
      });
      
      if (result.success) {
        setSuccess(result.message || 'Loadout executed successfully');
        setLoadoutDialogOpen(false);
        
        // Refresh warehouse orders list
        if (selectedWarehouse) {
          loadWarehouseOrders(selectedWarehouse);
        }
        
        // Clear selected order
        setOrderDetails(null);
        setSelectedOrderId(null);
      } else {
        setError(result.error || 'Failed to execute loadout');
      }
      
    } catch (err) {
      setError('Error executing loadout');
      console.error(err);
    } finally {
      setExecutingLoadout(false);
    }
  };

  // Utility functions
  const getExpiryChipColor = (expDate: string | null) => {
    const status = loadoutService.getExpiryStatus(expDate);
    switch (status) {
      case 'expired': return 'error';
      case 'expiring-soon': return 'warning';
      case 'good': return 'success';
      default: return 'default';
    }
  };

  const getExpiryChipText = (expDate: string | null) => {
    if (!expDate) return 'No Expiry';
    
    const daysUntilExpiry = loadoutService.getDaysUntilExpiry(expDate);
    if (daysUntilExpiry === null) return 'Unknown';
    if (daysUntilExpiry < 0) return 'Expired';
    if (daysUntilExpiry === 0) return 'Expires Today';
    if (daysUntilExpiry <= 30) return `${daysUntilExpiry} days left`;
    return 'Good';
  };

  return (
    <Box sx={{ p: 3 }}>
      <Typography variant="h4" component="h1" gutterBottom>
        🏭 Warehouse Loadout
      </Typography>

      {/* Error and Success Messages */}
      {error && (
        <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError(null)}>
          {error}
        </Alert>
      )}
      
      {success && (
        <Alert severity="success" sx={{ mb: 2 }} onClose={() => setSuccess(null)}>
          {success}
        </Alert>
      )}

      {/* Filter Section */}
      <Paper sx={{ p: 3, mb: 3 }}>
        <Typography variant="h6" gutterBottom>
          Select City & Warehouse
        </Typography>
        
        <Box sx={{ display: 'flex', gap: 3, flexDirection: { xs: 'column', md: 'row' } }}>
          <Box sx={{ flex: 1 }}>
            <FormControl fullWidth>
              <InputLabel>City</InputLabel>
              <Select
                value={selectedCity}
                onChange={handleCityChange}
                label="City"
                disabled={loading}
              >
                <MenuItem value="">All Cities</MenuItem>
                {cities.map((city) => (
                  <MenuItem key={city.city_name} value={city.city_name}>
                    {city.city_name}
                  </MenuItem>
                ))}
              </Select>
            </FormControl>
          </Box>
          
          <Box sx={{ flex: 1 }}>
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
        </Box>
      </Paper>

      {/* Warehouse Orders List */}
      {warehouseOrders.length > 0 && (
        <Paper sx={{ p: 3, mb: 3 }}>
          <Typography variant="h6" gutterBottom>
            Planned Warehouse Orders ({warehouseOrders.length})
          </Typography>
          
          <Box sx={{ 
            display: 'grid', 
            gridTemplateColumns: { xs: '1fr', md: 'repeat(2, 1fr)', lg: 'repeat(3, 1fr)' },
            gap: 2 
          }}>
            {warehouseOrders.map((order) => (
              <Box key={order.wh_order_id}>
                <Card 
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
              </Box>
            ))}
          </Box>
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

      {/* Order Details Section */}
      {orderDetails && (
        <Paper sx={{ p: 3 }}>
          <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 3 }}>
            <Typography variant="h6">
              Loadout Details - Order #{orderDetails.header.wh_order_id}
            </Typography>
            
            <Button
              variant="contained"
              color="primary"
              onClick={() => setLoadoutDialogOpen(true)}
              startIcon={<CheckIcon />}
              disabled={!orderDetails.products.length}
            >
              Execute Loadout
            </Button>
          </Box>

          {/* Order Header Info */}
          <Box sx={{ 
            display: 'grid', 
            gridTemplateColumns: { xs: '1fr', sm: 'repeat(2, 1fr)', md: 'repeat(4, 1fr)' },
            gap: 2,
            mb: 3 
          }}>
            <Box>
              <Typography variant="body2" color="text.secondary">Warehouse</Typography>
              <Typography variant="body1">{orderDetails.header.origin_warehouse_name}</Typography>
            </Box>
            <Box>
              <Typography variant="body2" color="text.secondary">Vehicle</Typography>
              <Typography variant="body1">
                {orderDetails.header.vehicle_code} - {orderDetails.header.vehicle_name}
              </Typography>
            </Box>
            <Box>
              <Typography variant="body2" color="text.secondary">Trip Date</Typography>
              <Typography variant="body1">
                {loadoutService.formatDate(orderDetails.header.trip_date)}
              </Typography>
            </Box>
            <Box>
              <Typography variant="body2" color="text.secondary">Total Quantity</Typography>
              <Typography variant="body1">{orderDetails.header.total_qty} units</Typography>
            </Box>
          </Box>

          {/* Products Accordion */}
          {orderDetails.products.map((product) => {
            const inventoryImpact = loadoutService.calculateInventoryImpact(product.available_batches);
            const validation = loadoutService.validateBatchAllocations(product);
            
            return (
              <Accordion key={product.product_id} sx={{ mb: 2 }}>
                <AccordionSummary expandIcon={<ExpandMoreIcon />}>
                  <Box sx={{ display: 'flex', alignItems: 'center', width: '100%' }}>
                    <Box sx={{ flexGrow: 1 }}>
                      <Typography variant="h6">
                        {product.brand_name} - {product.product_name}
                      </Typography>
                      <Typography variant="body2" color="text.secondary">
                        SKU: {product.sku_id} | Planned: {product.planned_qty} | 
                        Before: {inventoryImpact.before} → After: {inventoryImpact.after}
                      </Typography>
                    </Box>
                    
                    {!validation.isValid && (
                      <Tooltip title={validation.errors.join('; ')}>
                        <ErrorIcon color="error" />
                      </Tooltip>
                    )}
                  </Box>
                </AccordionSummary>
                
                <AccordionDetails>
                  {/* Actual Quantity Input */}
                  <Box sx={{ mb: 3 }}>
                    <Box sx={{ display: 'flex', gap: 2, alignItems: 'center', flexDirection: { xs: 'column', md: 'row' } }}>
                      <Box sx={{ flex: 1, minWidth: { xs: '100%', md: '200px' } }}>
                        <TextField
                          label="Actual Quantity"
                          type="number"
                          value={product.actual_qty}
                          onChange={(e) => handleActualQuantityChange(
                            product.product_id, 
                            parseInt(e.target.value) || 0
                          )}
                          fullWidth
                          inputProps={{ min: 0, max: product.planned_qty }}
                        />
                      </Box>
                      <Box>
                        <Button
                          variant="outlined"
                          startIcon={<AutoIcon />}
                          onClick={() => handleAutoAllocate(product.product_id)}
                          size="small"
                        >
                          Auto Allocate (FEFO)
                        </Button>
                      </Box>
                    </Box>
                  </Box>

                  {/* Batch Selection Table */}
                  {product.available_batches.length > 0 ? (
                    <TableContainer component={Paper} variant="outlined">
                      <Table size="small">
                        <TableHead>
                          <TableRow>
                            <TableCell>Batch Code</TableCell>
                            <TableCell>Available Qty</TableCell>
                            <TableCell>Select Qty</TableCell>
                            <TableCell>Mfg Date</TableCell>
                            <TableCell>Exp Date</TableCell>
                            <TableCell>Status</TableCell>
                            <TableCell>Before → After</TableCell>
                          </TableRow>
                        </TableHead>
                        <TableBody>
                          {product.available_batches.map((batch) => (
                            <TableRow key={batch.inventory_id}>
                              <TableCell>
                                <Chip 
                                  label={batch.batch_code}
                                  size="small"
                                  variant="outlined"
                                />
                              </TableCell>
                              <TableCell>{batch.quantity_available}</TableCell>
                              <TableCell>
                                <TextField
                                  type="number"
                                  value={batch.selected_qty}
                                  onChange={(e) => handleBatchQuantityChange(
                                    product.product_id,
                                    batch.inventory_id,
                                    parseInt(e.target.value) || 0
                                  )}
                                  size="small"
                                  inputProps={{ 
                                    min: 0, 
                                    max: batch.quantity_available,
                                    style: { width: '80px' }
                                  }}
                                />
                              </TableCell>
                              <TableCell>
                                {loadoutService.formatDate(batch.mfg_date)}
                              </TableCell>
                              <TableCell>
                                {loadoutService.formatDate(batch.exp_date)}
                              </TableCell>
                              <TableCell>
                                <Chip
                                  label={getExpiryChipText(batch.exp_date)}
                                  size="small"
                                  color={getExpiryChipColor(batch.exp_date)}
                                />
                              </TableCell>
                              <TableCell>
                                <Typography variant="body2">
                                  {batch.quantity_available} → {batch.quantity_available - batch.selected_qty}
                                </Typography>
                              </TableCell>
                            </TableRow>
                          ))}
                        </TableBody>
                      </Table>
                    </TableContainer>
                  ) : (
                    <Alert severity="warning">
                      No inventory batches available for this product
                    </Alert>
                  )}
                  
                  {/* Validation Errors */}
                  {!validation.isValid && (
                    <Alert severity="error" sx={{ mt: 2 }}>
                      {validation.errors.join('; ')}
                    </Alert>
                  )}
                </AccordionDetails>
              </Accordion>
            );
          })}
        </Paper>
      )}

      {/* Execute Loadout Confirmation Dialog */}
      <Dialog open={loadoutDialogOpen} onClose={() => setLoadoutDialogOpen(false)} maxWidth="md">
        <DialogTitle>
          Confirm Loadout Execution
        </DialogTitle>
        <DialogContent>
          <Typography variant="body1" gutterBottom>
            Are you sure you want to execute this loadout? This will:
          </Typography>
          <ul>
            <li>Update inventory quantities for all selected batches</li>
            <li>Mark the warehouse order as completed or partially loaded</li>
            <li>Create permanent loadout records</li>
          </ul>
          
          {orderDetails && (
            <Box sx={{ mt: 2 }}>
              <Typography variant="h6" gutterBottom>Summary:</Typography>
              {orderDetails.products.map(product => {
                const inventoryImpact = loadoutService.calculateInventoryImpact(product.available_batches);
                return (
                  <Typography key={product.product_id} variant="body2">
                    • {product.product_name}: {inventoryImpact.selected} units from {inventoryImpact.before} available
                  </Typography>
                );
              })}
            </Box>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setLoadoutDialogOpen(false)} disabled={executingLoadout}>
            Cancel
          </Button>
          <Button 
            onClick={handleExecuteLoadout} 
            variant="contained" 
            color="primary"
            disabled={executingLoadout}
          >
            {executingLoadout ? <CircularProgress size={20} /> : 'Execute Loadout'}
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default WarehouseLoadoutPage;