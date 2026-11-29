import React, { useState, useEffect } from 'react';
import {
  Box,
  Typography,
  Button,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  Chip,
  IconButton,
  TextField,
  MenuItem,
  InputAdornment,
  CircularProgress,
  Alert,
  TablePagination,
} from '@mui/material';
import {
  PlayArrow,
  Search,
  Refresh,
} from '@mui/icons-material';
import { PrimaryOrder } from '../../types/orders';
import { primaryOrdersApiService } from '../../services/primaryOrdersApi';
import InwardingForm from './InwardingForm';

/**
 * InwardStock Component
 * 
 * Displays pending primary orders for inwarding process
 * Similar to Primary Orders view but filtered for "Accepted" (not yet inwarded) status only
 * with simplified actions (only "Start" action)
 */
const InwardStock: React.FC = () => {
  const [orders, setOrders] = useState<PrimaryOrder[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [searchTerm, setSearchTerm] = useState('');
  const [cityFilter, setCityFilter] = useState('All');
  const [brandFilter, setBrandFilter] = useState('All');
  const [page, setPage] = useState(0);
  const [rowsPerPage, setRowsPerPage] = useState(25);
  const [totalCount, setTotalCount] = useState(0);
  const [selectedOrder, setSelectedOrder] = useState<PrimaryOrder | null>(null);
  const [showInwardingForm, setShowInwardingForm] = useState(false);

  // Available filter options (will be populated from API)
  const [cities, setCities] = useState<string[]>(['All']);
  const [brands, setBrands] = useState<string[]>(['All']);

  useEffect(() => {
    loadPendingOrders();
  }, [page, rowsPerPage, searchTerm, cityFilter, brandFilter]);

  const loadPendingOrders = async () => {
    setLoading(true);
    setError(null);
    
    try {
      const params = {
        page: page + 1,
        per_page: rowsPerPage,
        search: searchTerm || undefined,
        status: 'Accepted', // Only load orders not yet inwarded
        // Every open order, however old (the API otherwise defaults to the last 2 days)
        start_date: '2000-01-01',
        end_date: '2100-12-31',
        city: cityFilter === 'All' ? undefined : cityFilter,
        brand: brandFilter === 'All' ? undefined : brandFilter,
        sort_by: 'order_date',
        sort_order: 'desc'
      };

      const response = await primaryOrdersApiService.getPrimaryOrders(params);
      
      if (response.isSuccess) {
        setOrders(response.data || []);
        setTotalCount(response.pagination?.total_records || 0);
        
        // Extract unique cities and brands for filters
        const ordersArray = response.data || [];
        const uniqueCities = Array.from(new Set(ordersArray.map((order: PrimaryOrder) => order.city).filter(Boolean))) as string[];
        const uniqueBrands = Array.from(new Set(ordersArray.map((order: PrimaryOrder) => order.brand_name).filter(Boolean))) as string[];
        
        setCities(['All', ...uniqueCities]);
        setBrands(['All', ...uniqueBrands]);
      } else {
        setError(response.message || 'Failed to load pending orders');
      }
    } catch (err) {
      console.error('Error loading pending orders:', err);
      setError('Error loading pending orders');
    } finally {
      setLoading(false);
    }
  };

  const handleStartInwarding = (order: PrimaryOrder) => {
    setSelectedOrder(order);
    setShowInwardingForm(true);
  };

  const handleCloseInwardingForm = () => {
    setShowInwardingForm(false);
    setSelectedOrder(null);
  };

  const handleSaveInwarding = () => {
    setShowInwardingForm(false);
    setSelectedOrder(null);
    // Refresh the orders list
    loadPendingOrders();
  };

  const handleRefresh = () => {
    setPage(0);
    loadPendingOrders();
  };

  const handleSearchChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    setSearchTerm(event.target.value);
    setPage(0);
  };

  const handleCityFilterChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    setCityFilter(event.target.value);
    setPage(0);
  };

  const handleBrandFilterChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    setBrandFilter(event.target.value);
    setPage(0);
  };

  const handleChangePage = (event: unknown, newPage: number) => {
    setPage(newPage);
  };

  const handleChangeRowsPerPage = (event: React.ChangeEvent<HTMLInputElement>) => {
    setRowsPerPage(parseInt(event.target.value, 10));
    setPage(0);
  };

  const getStatusColor = (status: string | undefined): "default" | "primary" | "secondary" | "error" | "info" | "success" | "warning" => {
    return 'warning'; // All orders are pending, so warning color
  };

  // Show the inwarding form if an order is selected
  if (showInwardingForm && selectedOrder) {
    return (
      <InwardingForm 
        order={selectedOrder}
        onClose={handleCloseInwardingForm}
        onSave={handleSaveInwarding}
      />
    );
  }

  return (
    <Box sx={{ p: 3 }}>
      {/* Header */}
      <Box display="flex" justifyContent="space-between" alignItems="flex-start" mb={3}>
        <Box>
          <Typography variant="h4" component="h1" sx={{ fontWeight: 600, color: 'text.primary' }}>
            Inward Stock
          </Typography>
          <Typography variant="body1" sx={{ color: 'text.secondary', mt: 1 }}>
            Manage pending primary orders for stock inwarding
          </Typography>
        </Box>
        <Button
          variant="outlined"
          startIcon={<Refresh />}
          onClick={handleRefresh}
          disabled={loading}
        >
          Refresh
        </Button>
      </Box>

      {/* Filters */}
      <Box 
        display="flex" 
        gap={2} 
        mb={3} 
        flexWrap="wrap" 
        alignItems="center"
      >
        <TextField
          label="Search Orders"
          variant="outlined"
          size="small"
          value={searchTerm}
          onChange={handleSearchChange}
          InputProps={{
            startAdornment: (
              <InputAdornment position="start">
                <Search />
              </InputAdornment>
            ),
          }}
          sx={{ minWidth: 250 }}
        />
        
        <TextField
          select
          label="City"
          value={cityFilter}
          onChange={handleCityFilterChange}
          variant="outlined"
          size="small"
          sx={{ minWidth: 150 }}
        >
          {cities.map((city) => (
            <MenuItem key={city} value={city}>
              {city}
            </MenuItem>
          ))}
        </TextField>

        <TextField
          select
          label="Brand"
          value={brandFilter}
          onChange={handleBrandFilterChange}
          variant="outlined"
          size="small"
          sx={{ minWidth: 150 }}
        >
          {brands.map((brand) => (
            <MenuItem key={brand} value={brand}>
              {brand}
            </MenuItem>
          ))}
        </TextField>
      </Box>

      {error && (
        <Alert severity="error" sx={{ mb: 3 }}>
          {error}
        </Alert>
      )}

      {/* Orders Table */}
      <Paper sx={{ width: '100%', overflow: 'hidden' }}>
        <TableContainer sx={{ maxHeight: 'calc(100vh - 300px)' }}>
          <Table stickyHeader>
            <TableHead>
              <TableRow>
                <TableCell sx={{ fontWeight: 600 }}>Order #</TableCell>
                <TableCell sx={{ fontWeight: 600 }}>Brand</TableCell>
                <TableCell sx={{ fontWeight: 600 }}>City</TableCell>
                <TableCell sx={{ fontWeight: 600 }}>Order Date</TableCell>
                <TableCell sx={{ fontWeight: 600 }}>Planned Date</TableCell>
                <TableCell sx={{ fontWeight: 600 }}>Total Qty</TableCell>
                <TableCell sx={{ fontWeight: 600 }}>Status</TableCell>
                <TableCell sx={{ fontWeight: 600 }}>Actions</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {loading ? (
                <TableRow>
                  <TableCell colSpan={8} align="center" sx={{ py: 4 }}>
                    <CircularProgress size={40} />
                  </TableCell>
                </TableRow>
              ) : orders.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={8} align="center" sx={{ py: 4 }}>
                    <Typography color="text.secondary">
                      No pending orders found
                    </Typography>
                  </TableCell>
                </TableRow>
              ) : (
                orders.map((order) => (
                  <TableRow 
                    key={order.primary_order_id} 
                    hover
                    sx={{ '&:hover': { backgroundColor: 'action.hover' } }}
                  >
                    <TableCell>
                      <Typography 
                        variant="body2" 
                        color="primary" 
                        sx={{ fontWeight: 500 }}
                      >
                        {order.order_number || `P-${order.primary_order_id}`}
                      </Typography>
                    </TableCell>
                    <TableCell>{order.brand_name}</TableCell>
                    <TableCell>{order.city}</TableCell>
                    <TableCell>
                      {order.primary_order_booking_date ? 
                        new Date(order.primary_order_booking_date).toLocaleDateString() : 
                        'N/A'
                      }
                    </TableCell>
                    <TableCell>
                      {order.primary_order_planned_date ? 
                        new Date(order.primary_order_planned_date).toLocaleDateString() : 
                        'N/A'
                      }
                    </TableCell>
                    <TableCell>
                      <Typography variant="body2" sx={{ fontWeight: 500 }}>
                        {order.primary_order_total_qty || 0}
                      </Typography>
                    </TableCell>
                    <TableCell>
                      <Chip 
                        label={order.primary_order_status || 'Accepted'}
                        color={getStatusColor(order.primary_order_status)} 
                        size="small"
                        variant="outlined"
                      />
                    </TableCell>
                    <TableCell>
                      <IconButton
                        size="small"
                        color="primary"
                        onClick={() => handleStartInwarding(order)}
                        title="Start Inwarding"
                      >
                        <PlayArrow />
                      </IconButton>
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </TableContainer>
        
        <TablePagination
          rowsPerPageOptions={[10, 25, 50, 100]}
          component="div"
          count={totalCount}
          rowsPerPage={rowsPerPage}
          page={page}
          onPageChange={handleChangePage}
          onRowsPerPageChange={handleChangeRowsPerPage}
        />
      </Paper>
    </Box>
  );
};

export default InwardStock;