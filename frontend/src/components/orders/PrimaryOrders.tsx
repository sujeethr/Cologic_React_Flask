import React, { useState, useEffect, useCallback } from 'react';
import {
  Box,
  Card,
  CardContent,
  Typography,
  TextField,
  Button,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  Paper,
  IconButton,
  Chip,
  Dialog,
  DialogContent,
  Tooltip,
  TablePagination,
  CircularProgress,
  Alert,
} from '@mui/material';
import {
  Add as AddIcon,
  Edit as EditIcon,
  Delete as DeleteIcon,
  Visibility as ViewIcon,
  Refresh as RefreshIcon,
  FileDownload as ExportIcon,
} from '@mui/icons-material';
import { PrimaryOrder } from '../../types/orders';
import { primaryOrdersApiService } from '../../services/primaryOrdersApi';
import PrimaryOrderForm from './PrimaryOrderForm';
import OrderJournalDialog, { JournalTarget } from './OrderJournalDialog';

/**
 * PrimaryOrders Component
 * 
 * This component handles primary order operations.
 * It displays a list of primary orders and allows creating/editing them.
 */
const PrimaryOrders: React.FC = () => {
  const [orders, setOrders] = useState<PrimaryOrder[]>([]);
  const [filteredOrders, setFilteredOrders] = useState<PrimaryOrder[]>([]);
  const [loading, setLoading] = useState(false);

  const [startDate, setStartDate] = useState<Date | null>(new Date(Date.now() - 24 * 60 * 60 * 1000)); // Yesterday
  const [endDate, setEndDate] = useState<Date | null>(new Date()); // Today
  const [openDialog, setOpenDialog] = useState(false);
  const [selectedOrder, setSelectedOrder] = useState<PrimaryOrder | null>(null);
  const [isEditing, setIsEditing] = useState(false);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [page, setPage] = useState(0);
  const [rowsPerPage, setRowsPerPage] = useState(25);
  const [error, setError] = useState<string | null>(null);
  const [journalTarget, setJournalTarget] = useState<JournalTarget | null>(null);

  // Filter orders when orders array changes
  useEffect(() => {
    setFilteredOrders(orders);
  }, [orders]);

  // Load orders from API
  const loadOrders = useCallback(async () => {
    if (!startDate || !endDate) return;

    setLoading(true);
    setError(null);
    
    try {
      const response = await primaryOrdersApiService.getPrimaryOrders({
        start_date: startDate.toISOString().split('T')[0],
        end_date: endDate.toISOString().split('T')[0],
        page: page + 1,
        per_page: rowsPerPage,
        sort_by: 'primary_order_booking_date',
        sort_order: 'desc'
      });
      
      if (response.isSuccess) {
        setOrders(response.data || []);
      } else {
        setError(response.message || 'Failed to load primary orders');
      }
    } catch (error: any) {
      console.error('Error loading primary orders:', error);
      setError(error.message || 'An error occurred while loading primary orders');
    } finally {
      setLoading(false);
    }
  }, [startDate, endDate, page, rowsPerPage]);

  // Load orders on component mount and when filters change
  useEffect(() => {
    // Only load if we have both start and end dates set
    if (startDate && endDate) {
      loadOrders();
    }
  }, [startDate, endDate, loadOrders]);

  // Handle view order
  const handleViewOrder = async (order: PrimaryOrder) => {
    try {
      // Fetch full order details including line items for read-only view
      const response = await primaryOrdersApiService.getPrimaryOrder(order.primary_order_id);
      if (response.isSuccess) {
        setSelectedOrder(response.data);
        setIsEditing(false);
        setOpenDialog(true);
      } else {
        setError(response.message || 'Failed to load order details for viewing');
      }
    } catch (error: any) {
      console.error('Error loading order for view:', error);
      setError(error.message || 'An error occurred while loading order details');
    }
  };

  // Handle edit order
  const handleEditOrder = async (order: PrimaryOrder) => {
    try {
      // Fetch full order details including line items
      const response = await primaryOrdersApiService.getPrimaryOrder(order.primary_order_id);
      if (response.isSuccess) {
        setSelectedOrder(response.data);
        setIsEditing(true);
        setOpenDialog(true);
      } else {
        setError(response.message || 'Failed to load order details for editing');
      }
    } catch (error: any) {
      console.error('Error loading order for edit:', error);
      setError(error.message || 'An error occurred while loading order details');
    }
  };

  // Handle delete order
  const handleDeleteOrder = async (orderId: number) => {
    if (!window.confirm('Are you sure you want to delete this primary order?')) {
      return;
    }

    try {
      const response = await primaryOrdersApiService.deletePrimaryOrder(orderId);
      if (response.isSuccess) {
        loadOrders(); // Refresh the list
      } else {
        setError(response.message || 'Failed to delete primary order');
      }
    } catch (error: any) {
      console.error('Error deleting primary order:', error);
      setError(error.message || 'An error occurred while deleting the primary order');
    }
  };

  // Handle page change
  const handleChangePage = (event: unknown, newPage: number) => {
    setPage(newPage);
  };

  // Handle rows per page change
  const handleChangeRowsPerPage = (event: React.ChangeEvent<HTMLInputElement>) => {
    setRowsPerPage(parseInt(event.target.value, 10));
    setPage(0);
  };

  // Handle create form close
  const handleCloseCreateForm = () => {
    setShowCreateForm(false);
    loadOrders(); // Refresh the orders list
  };

  // Get status color
  const getStatusColor = (status: string) => {
    switch (status.toLowerCase()) {
      case 'pending': return 'warning';
      case 'accepted': return 'info';
      case 'in progress': return 'primary';
      case 'completed': return 'success';
      case 'cancelled': return 'error';
      default: return 'default';
    }
  };

  return (
    <Box sx={{ p: 3 }}>
      {/* Header */}
      <Box display="flex" justifyContent="space-between" alignItems="flex-start" mb={3}>
        <Box>
          <Typography variant="h4" component="h1" sx={{ fontWeight: 600, color: 'text.primary' }}>
            Primary Orders
          </Typography>
          <Typography variant="body2" sx={{ color: 'text.secondary', mt: 0.5 }}>
            Manage and track your primary order operations
          </Typography>
        </Box>
        <Box display="flex" gap={2} alignItems="center">
          <TextField
            label="From"
            type="date"
            size="small"
            value={startDate ? startDate.toISOString().split('T')[0] : ''}
            onChange={(e) => setStartDate(e.target.value ? new Date(e.target.value) : null)}
            InputLabelProps={{ shrink: true }}
            sx={{ width: 140 }}
          />
          <TextField
            label="To"
            type="date"
            size="small"
            value={endDate ? endDate.toISOString().split('T')[0] : ''}
            onChange={(e) => setEndDate(e.target.value ? new Date(e.target.value) : null)}
            InputLabelProps={{ shrink: true }}
            sx={{ width: 140 }}
          />
          <Button
            variant="outlined"
            startIcon={<RefreshIcon />}
            onClick={loadOrders}
            disabled={loading}
            size="small"
          >
            Refresh
          </Button>
          <Button
            variant="outlined"
            startIcon={<ExportIcon />}
            size="small"
          >
            Export
          </Button>
          <Button
            variant="contained"
            startIcon={<AddIcon />}
            onClick={() => setShowCreateForm(true)}
            size="small"
          >
            New Order
          </Button>
        </Box>
      </Box>

      {error && (
        <Alert 
          severity="error" 
          sx={{ mb: 3 }}
          action={
            <Button 
              color="inherit" 
              size="small" 
              onClick={() => {
                setError(null);
                loadOrders();
              }}
            >
              RETRY
            </Button>
          }
        >
          {error}
        </Alert>
      )}

      {/* Table */}
      <Card sx={{ border: '1px solid', borderColor: 'grey.200' }}>
        <CardContent sx={{ p: 0 }}>
          <Box sx={{ p: 2, pb: 0 }}>
            <Typography variant="h6" sx={{ fontWeight: 600, color: 'text.primary' }}>
              Primary Orders ({filteredOrders.length})
            </Typography>
          </Box>
          <TableContainer component={Paper} sx={{ boxShadow: 'none', mt: 1 }}>
            <Table size="small" sx={{ '& .MuiTableCell-root': { py: 1 } }}>
              <TableHead>
                <TableRow sx={{ 
                  bgcolor: 'grey.50',
                  '& .MuiTableCell-head': { 
                    fontWeight: 600,
                    color: 'text.primary',
                    borderBottom: '2px solid',
                    borderColor: 'grey.200'
                  }
                }}>
                  <TableCell>Order #</TableCell>
                  <TableCell>Brand</TableCell>
                  <TableCell>City</TableCell>
                  <TableCell>Order Date</TableCell>
                  <TableCell>Planned Date</TableCell>
                  <TableCell align="center">Total Qty</TableCell>
                  <TableCell align="center">Transport</TableCell>
                  <TableCell align="center">Status</TableCell>
                  <TableCell align="center">Actions</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {loading ? (
                  <TableRow>
                    <TableCell colSpan={9} align="center" sx={{ py: 4 }}>
                      <CircularProgress size={24} />
                    </TableCell>
                  </TableRow>
                ) : filteredOrders.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={9} align="center" sx={{ py: 4 }}>
                      <Typography color="text.secondary">
                        No primary orders found for the selected date range
                      </Typography>
                    </TableCell>
                  </TableRow>
                ) : (
                  filteredOrders.slice(page * rowsPerPage, page * rowsPerPage + rowsPerPage).map((order) => (
                    <TableRow 
                      key={order.primary_order_id}
                      sx={{ 
                        '&:hover': { bgcolor: 'grey.50' },
                        '& .MuiTableCell-root': { borderBottom: '1px solid', borderColor: 'grey.100' }
                      }}
                    >
                      <TableCell>
                        <Tooltip title="Show order journal">
                          <Typography
                            variant="body2"
                            component="button"
                            onClick={() => setJournalTarget({ orderType: 'Primary', orderNo: Number(order.primary_order_id), orderNumber: order.order_number })}
                            sx={{ fontWeight: 500, color: 'primary.main', background: 'none', border: 0, p: 0, cursor: 'pointer', textAlign: 'left', '&:hover': { textDecoration: 'underline' } }}
                          >
                            {order.order_number}
                          </Typography>
                        </Tooltip>
                      </TableCell>
                      <TableCell>
                        <Typography variant="body2">{order.brand_name}</Typography>
                      </TableCell>
                      <TableCell>
                        <Typography variant="body2">{order.city}</Typography>
                      </TableCell>
                      <TableCell>
                        <Typography variant="body2">
                          {order.display_date || '-'}
                        </Typography>
                      </TableCell>
                      <TableCell>
                        <Typography variant="body2">
                          {order.primary_order_planned_date 
                            ? new Date(order.primary_order_planned_date).toLocaleDateString()
                            : '-'
                          }
                        </Typography>
                      </TableCell>
                      <TableCell align="center">
                        <Typography variant="body2">{order.primary_order_total_qty || 0}</Typography>
                      </TableCell>
                      <TableCell align="center">
                        <Chip
                          label={order.primary_transport_required ? 'Required' : 'Not Required'}
                          size="small"
                          color={order.primary_transport_required ? 'primary' : 'default'}
                          variant={order.primary_transport_required ? 'filled' : 'outlined'}
                        />
                      </TableCell>
                      <TableCell align="center">
                        <Chip
                          label={order.primary_order_status || 'Accepted'}
                          size="small"
                          color={getStatusColor(order.primary_order_status || 'Accepted')}
                          variant="filled"
                        />
                      </TableCell>
                      <TableCell align="center">
                        <Box display="flex" gap={0.5} justifyContent="center">
                          <Tooltip title="View Details">
                            <IconButton 
                              size="small" 
                              onClick={() => handleViewOrder(order)}
                              sx={{ 
                                color: 'primary.main',
                                '&:hover': { bgcolor: 'primary.50' }
                              }}
                            >
                              <ViewIcon fontSize="small" />
                            </IconButton>
                          </Tooltip>
                          <Tooltip title={order.primary_order_status?.toLowerCase() === 'completed' ? 'Cannot edit completed orders' : 'Edit'}>
                            <span>
                              <IconButton 
                                size="small" 
                                onClick={() => handleEditOrder(order)}
                                disabled={order.primary_order_status?.toLowerCase() === 'completed'}
                                sx={{ 
                                  color: order.primary_order_status?.toLowerCase() === 'completed' ? 'grey.400' : 'secondary.main',
                                  '&:hover': { bgcolor: order.primary_order_status?.toLowerCase() === 'completed' ? 'transparent' : 'secondary.50' }
                                }}
                              >
                                <EditIcon fontSize="small" />
                              </IconButton>
                            </span>
                          </Tooltip>
                          <Tooltip title={order.primary_order_status?.toLowerCase() === 'completed' ? 'Cannot delete completed orders' : 'Delete'}>
                            <span>
                              <IconButton 
                                size="small" 
                                onClick={() => handleDeleteOrder(order.primary_order_id)}
                                disabled={order.primary_order_status?.toLowerCase() === 'completed'}
                                sx={{ 
                                  color: order.primary_order_status?.toLowerCase() === 'completed' ? 'grey.400' : 'error.main',
                                  '&:hover': { bgcolor: order.primary_order_status?.toLowerCase() === 'completed' ? 'transparent' : 'error.50' }
                                }}
                              >
                                <DeleteIcon fontSize="small" />
                              </IconButton>
                            </span>
                          </Tooltip>
                        </Box>
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </TableContainer>
          
          {/* Pagination */}
          <TablePagination
            rowsPerPageOptions={[10, 25, 50, 100]}
            component="div"
            count={filteredOrders.length}
            rowsPerPage={rowsPerPage}
            page={page}
            onPageChange={handleChangePage}
            onRowsPerPageChange={handleChangeRowsPerPage}
            sx={{
              borderTop: '1px solid',
              borderColor: 'grey.200',
              '& .MuiTablePagination-toolbar': {
                px: 2
              }
            }}
          />
        </CardContent>
      </Card>

      {/* Create Order Dialog */}
      <Dialog 
        open={showCreateForm} 
        onClose={() => setShowCreateForm(false)}
        maxWidth="lg"
        fullWidth
      >
        <DialogContent sx={{ p: 0 }}>
          <PrimaryOrderForm onClose={handleCloseCreateForm} />
        </DialogContent>
      </Dialog>

      {/* View/Edit Order Dialog */}
      <Dialog 
        open={openDialog} 
        onClose={() => setOpenDialog(false)}
        maxWidth="lg"
        fullWidth
      >
        <PrimaryOrderForm 
          editMode={isEditing}
          viewMode={!isEditing}
          existingOrder={selectedOrder}
          onClose={() => {
            setOpenDialog(false);
            loadOrders(); // Refresh the orders list after edit
          }}
        />
      </Dialog>
      <OrderJournalDialog target={journalTarget} onClose={() => setJournalTarget(null)} />
    </Box>
  );
};

export default PrimaryOrders;