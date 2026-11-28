import React, { useState, useEffect } from 'react';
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
  DialogTitle,
  DialogContent,
  DialogActions,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Tooltip,
  TablePagination,
  CircularProgress,
  Alert,
  Stack,
} from '@mui/material';
import {
  Add as AddIcon,
  Edit as EditIcon,
  Delete as DeleteIcon,
  Visibility as ViewIcon,
  AttachFile as AttachmentIcon,
  Search as SearchIcon,
  Refresh as RefreshIcon,
  FilterList as FilterIcon,
  FileDownload as ExportIcon,
  Comment as CommentIcon,
  MoreVert as MoreIcon,
  ArrowUpward as ArrowUpIcon,
  ArrowDownward as ArrowDownIcon,
  UnfoldMore as UnfoldMoreIcon,
  DragIndicator as DragIcon,
} from '@mui/icons-material';
import { SecondaryOrder } from '../../types/orders';
import { ordersApiService } from '../../services/ordersApi';
import SecondaryOrderForm from './SecondaryOrderForm';
import RouteOptimizationModal from './RouteOptimizationModal';
import InvoiceUploader from '../InvoiceUploader';
import InvoiceProcessor from './InvoiceProcessor';

// Resizable Table Cell Component
const ResizableTableCell: React.FC<{
  children: React.ReactNode;
  width: number;
  onResize: (width: number) => void;
  sortable?: boolean;
  sortDirection?: 'asc' | 'desc' | undefined;
  onSort?: () => void;
}> = ({ children, width, onResize, sortable, sortDirection, onSort }) => {
  const [isResizing, setIsResizing] = useState(false);
  const [startX, setStartX] = useState(0);
  const [startWidth, setStartWidth] = useState(0);

  const handleMouseDown = (e: React.MouseEvent) => {
    setIsResizing(true);
    setStartX(e.clientX);
    setStartWidth(width);
    e.preventDefault();
  };

  const handleMouseMove = (e: MouseEvent) => {
    if (!isResizing) return;
    const newWidth = startWidth + (e.clientX - startX);
    onResize(newWidth);
  };

  const handleMouseUp = () => {
    setIsResizing(false);
  };

  useEffect(() => {
    if (isResizing) {
      document.addEventListener('mousemove', handleMouseMove);
      document.addEventListener('mouseup', handleMouseUp);
      return () => {
        document.removeEventListener('mousemove', handleMouseMove);
        document.removeEventListener('mouseup', handleMouseUp);
      };
    }
  }, [isResizing, startX, startWidth]);

  return (
    <TableCell
      sx={{
        width: width,
        minWidth: width,
        maxWidth: width,
        position: 'relative',
        padding: '8px 4px',
        cursor: sortable ? 'pointer' : 'default',
        userSelect: 'none',
        '&:hover .resize-handle': {
          opacity: 1
        }
      }}
      onClick={sortable ? onSort : undefined}
    >
      <Box display="flex" alignItems="center" justifyContent="space-between">
        <Box display="flex" alignItems="center" sx={{ minWidth: 0, flex: 1 }}>
          {children}
          {sortable && (
            <Box ml={1}>
              {sortDirection === 'asc' && <ArrowUpIcon fontSize="small" />}
              {sortDirection === 'desc' && <ArrowDownIcon fontSize="small" />}
              {!sortDirection && <UnfoldMoreIcon fontSize="small" sx={{ opacity: 0.5 }} />}
            </Box>
          )}
        </Box>
        <Box
          className="resize-handle"
          sx={{
            position: 'absolute',
            right: 0,
            top: 0,
            bottom: 0,
            width: 4,
            cursor: 'col-resize',
            opacity: 0,
            bgcolor: 'primary.main',
            transition: 'opacity 0.2s',
            '&:hover': {
              opacity: 1,
              bgcolor: 'primary.dark'
            }
          }}
          onMouseDown={handleMouseDown}
        />
      </Box>
    </TableCell>
  );
};

const SecondaryOrders: React.FC = () => {
  const [orders, setOrders] = useState<SecondaryOrder[]>([]);
  const [filteredOrders, setFilteredOrders] = useState<SecondaryOrder[]>([]);
  const [loading, setLoading] = useState(false);

  const [startDate, setStartDate] = useState<Date | null>(new Date(Date.now() - 24 * 60 * 60 * 1000)); // Yesterday
  const [endDate, setEndDate] = useState<Date | null>(new Date()); // Today
  const [openDialog, setOpenDialog] = useState(false);
  const [selectedOrder, setSelectedOrder] = useState<SecondaryOrder | null>(null);
  const [isEditing, setIsEditing] = useState(false);
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [page, setPage] = useState(0);
  const [rowsPerPage, setRowsPerPage] = useState(25);
  const [error, setError] = useState<string | null>(null);
  const [sortBy, setSortBy] = useState<string>('order_date');
  const [sortOrder, setSortOrder] = useState<'asc' | 'desc'>('desc');
  
  // Invoice upload states
  const [showInvoiceUploader, setShowInvoiceUploader] = useState(false);
  const [uploadedInvoice, setUploadedInvoice] = useState<{ uploadId: string; filename: string; filePath: string } | null>(null);
  
  // Route optimization modal state
  const [routeModalOpen, setRouteModalOpen] = useState(false);
  const [selectedTripId, setSelectedTripId] = useState<number | null>(null);
  
  const [columnFilters, setColumnFilters] = useState<{[key: string]: string}>({});
  const [columnWidths, setColumnWidths] = useState<{[key: string]: number}>({
    order_number: 120,
    brand_name: 150,
    store_name: 150,
    city: 100,
    locality: 120,
    trip: 100,
    invoice_number: 120,
    order_quantity: 80,
    invoice_amount: 100,
    cologic_charges: 100,
    driver: 120,
    order_date: 100,
    status: 100,
    files: 60,
    notes: 60,
    actions: 120
  });

  // Load orders on component mount and when filters change
  useEffect(() => {
    // Only load if we have both start and end dates set
    if (startDate && endDate) {
      loadOrders();
    }
  }, [startDate, endDate, sortBy, sortOrder]);

  const loadOrders = async () => {
    setLoading(true);
    setError(null);
    try {
      // Column filtering happens in the browser, so load every page for the period
      const baseParams = {
        per_page: 500,
        start_date: startDate ? startDate.toISOString().split('T')[0] : undefined,
        end_date: endDate ? endDate.toISOString().split('T')[0] : undefined,
        sort_by: sortBy,
        sort_order: sortOrder
      };

      const orders: any[] = [];
      let page = 1;
      let hasNext = true;
      while (hasNext) {
        const response = await ordersApiService.getSecondaryOrders({ ...baseParams, page });
        if (!response.isSuccess) {
          throw new Error(response.message || 'API request failed');
        }
        orders.push(...(response.data.orders || []));
        hasNext = !!response.data.pagination?.has_next;
        page += 1;
      }

      console.log(`✅ Loaded ${orders.length} orders from API`);
      setOrders(orders);
      setFilteredOrders(orders);
    } catch (error) {
      console.error('❌ Failed to load orders:', error);
      setError(`Failed to load orders from server: ${error instanceof Error ? error.message : 'Unknown error'}`);
      setOrders([]);
      setFilteredOrders([]);
    } finally {
      setLoading(false);
    }
  };



  const handleReset = () => {
    setStartDate(new Date(Date.now() - 24 * 60 * 60 * 1000)); // Yesterday
    setEndDate(new Date()); // Today
    setColumnFilters({});
    setSortBy('order_date');
    setSortOrder('desc');
    setPage(0);
  };

  const handleSort = (column: string) => {
    if (sortBy === column) {
      setSortOrder(sortOrder === 'asc' ? 'desc' : 'asc');
    } else {
      setSortBy(column);
      setSortOrder('asc');
    }
  };

  const handleColumnFilter = (column: string, value: string) => {
    setColumnFilters(prev => ({
      ...prev,
      [column]: value
    }));
  };

  const handleColumnResize = (column: string, width: number) => {
    setColumnWidths(prev => ({
      ...prev,
      [column]: Math.max(60, width) // Minimum width of 60px
    }));
  };

  // Apply client-side column filters
  useEffect(() => {
    let filtered = orders;
    
    // Apply column filters
    Object.entries(columnFilters).forEach(([column, filterValue]) => {
      if (filterValue.trim()) {
        filtered = filtered.filter(order => {
          const value = (order as any)[column];
          return value && value.toString().toLowerCase().includes(filterValue.toLowerCase());
        });
      }
    });
    
    setFilteredOrders(filtered);
  }, [orders, columnFilters]);

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'Accepted': return 'success';
      case 'Pending': return 'warning';
      case 'In Progress': return 'info';
      case 'Completed': return 'primary';
      case 'Cancelled': return 'error';
      default: return 'default';
    }
  };

  const handleNewOrder = () => {
    setShowCreateForm(true);
  };

  const handleCloseCreateForm = () => {
    setShowCreateForm(false);
    loadOrders(); // Refresh the orders list
  };

  const handleEditOrder = async (order: SecondaryOrder) => {
    try {
      // Fetch complete order data with line items
      const response = await ordersApiService.getSecondaryOrder(order.id);
      if (response.isSuccess) {
        setSelectedOrder(response.data);
        setIsEditing(true);
        setOpenDialog(true);
      } else {
        console.error('Failed to fetch order details:', response.message);
        // Fallback to basic order data
        setSelectedOrder(order);
        setIsEditing(true);
        setOpenDialog(true);
      }
    } catch (error) {
      console.error('Error fetching order details:', error);
      // Fallback to basic order data
      setSelectedOrder(order);
      setIsEditing(true);
      setOpenDialog(true);
    }
  };

  const handleViewOrder = (order: SecondaryOrder) => {
    setSelectedOrder(order);
    setIsEditing(false);
    setOpenDialog(true);
  };

  const handleDeleteOrder = (orderNumber: string) => {
    // Implementation for delete
    console.log('Delete order:', orderNumber);
  };



  const handleChangePage = (event: unknown, newPage: number) => {
    setPage(newPage);
  };

  const handleChangeRowsPerPage = (event: React.ChangeEvent<HTMLInputElement>) => {
    setRowsPerPage(parseInt(event.target.value, 10));
    setPage(0);
  };

  const handleTripClick = (tripId?: number) => {
    if (tripId) {
      setSelectedTripId(tripId);
      setRouteModalOpen(true);
    }
  };

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" minHeight="400px">
        <CircularProgress />
        <Typography variant="h6" sx={{ ml: 2 }}>
          Loading Secondary Orders...
        </Typography>
      </Box>
    );
  }

  return (
    <Box>
      {/* Header */}
      <Box display="flex" justifyContent="space-between" alignItems="center" mb={3}>
        <Box>
          <Typography variant="h4" component="h1" sx={{ fontWeight: 600, color: 'text.primary' }}>
            Secondary Orders
          </Typography>
          <Typography variant="body2" sx={{ color: 'text.secondary', mt: 0.5 }}>
            Manage and track your secondary order operations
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
            startIcon={<ExportIcon />}
            onClick={() => {/* Export logic */}}
            size="small"
            sx={{ 
              color: 'success.main', 
              borderColor: 'success.main',
              textTransform: 'none'
            }}
          >
            Export
          </Button>
          <Button
            variant="outlined"
            startIcon={<RefreshIcon />}
            onClick={handleReset}
            size="small"
            sx={{ 
              color: 'text.secondary', 
              borderColor: 'grey.300',
              textTransform: 'none'
            }}
          >
            Reset
          </Button>
          <Button
            variant="outlined"
            startIcon={<AttachmentIcon />}
            onClick={() => setShowInvoiceUploader(true)}
            sx={{ 
              borderRadius: 2,
              px: 3,
              py: 1.5,
              textTransform: 'none',
              fontWeight: 500,
              mr: 2,
            }}
          >
            Upload Invoice
          </Button>
          <Button
            variant="contained"
            startIcon={<AddIcon />}
            onClick={handleNewOrder}
            sx={{ 
              borderRadius: 2,
              px: 3,
              py: 1.5,
              textTransform: 'none',
              fontWeight: 500,
            }}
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
              Secondary Orders ({filteredOrders.length})
            </Typography>
          </Box>
          <TableContainer component={Paper} sx={{ boxShadow: 'none', mt: 1 }}>
            <Table size="small" sx={{ '& .MuiTableCell-root': { py: 1 } }}>
              <TableHead>
                <TableRow sx={{ 
                  bgcolor: 'grey.50',
                  '& .MuiTableCell-head': { 
                    fontWeight: 600, 
                    fontSize: '0.8rem',
                    color: 'text.primary',
                    borderBottom: '2px solid',
                    borderColor: 'primary.main',
                    whiteSpace: 'nowrap',
                    padding: 0
                  }
                }}>
                  <ResizableTableCell
                    width={columnWidths.order_number}
                    onResize={(width) => handleColumnResize('order_number', width)}
                    sortable
                    sortDirection={sortBy === 'order_number' ? sortOrder : undefined}
                    onSort={() => handleSort('order_number')}
                  >
                    Order #
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.brand_name}
                    onResize={(width) => handleColumnResize('brand_name', width)}
                    sortable
                    sortDirection={sortBy === 'brand_name' ? sortOrder : undefined}
                    onSort={() => handleSort('brand_name')}
                  >
                    Brand
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.store_name}
                    onResize={(width) => handleColumnResize('store_name', width)}
                    sortable
                    sortDirection={sortBy === 'store_name' ? sortOrder : undefined}
                    onSort={() => handleSort('store_name')}
                  >
                    Store
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.city}
                    onResize={(width) => handleColumnResize('city', width)}
                    sortable
                    sortDirection={sortBy === 'city' ? sortOrder : undefined}
                    onSort={() => handleSort('city')}
                  >
                    City
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.locality}
                    onResize={(width) => handleColumnResize('locality', width)}
                    sortable
                    sortDirection={sortBy === 'locality' ? sortOrder : undefined}
                    onSort={() => handleSort('locality')}
                  >
                    Area
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.trip}
                    onResize={(width) => handleColumnResize('trip', width)}
                    sortable
                    sortDirection={sortBy === 'trip' ? sortOrder : undefined}
                    onSort={() => handleSort('trip')}
                  >
                    Trip
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.invoice_number}
                    onResize={(width) => handleColumnResize('invoice_number', width)}
                    sortable
                    sortDirection={sortBy === 'invoice_number' ? sortOrder : undefined}
                    onSort={() => handleSort('invoice_number')}
                  >
                    Invoice #
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.order_quantity}
                    onResize={(width) => handleColumnResize('order_quantity', width)}
                    sortable
                    sortDirection={sortBy === 'order_quantity' ? sortOrder : undefined}
                    onSort={() => handleSort('order_quantity')}
                  >
                    Qty
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.invoice_amount}
                    onResize={(width) => handleColumnResize('invoice_amount', width)}
                    sortable
                    sortDirection={sortBy === 'invoice_amount' ? sortOrder : undefined}
                    onSort={() => handleSort('invoice_amount')}
                  >
                    Amount
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.cologic_charges}
                    onResize={(width) => handleColumnResize('cologic_charges', width)}
                    sortable
                    sortDirection={sortBy === 'cologic_charges' ? sortOrder : undefined}
                    onSort={() => handleSort('cologic_charges')}
                  >
                    Charges
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.driver}
                    onResize={(width) => handleColumnResize('driver', width)}
                    sortable
                    sortDirection={sortBy === 'driver' ? sortOrder : undefined}
                    onSort={() => handleSort('driver')}
                  >
                    Driver
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.order_date}
                    onResize={(width) => handleColumnResize('order_date', width)}
                    sortable
                    sortDirection={sortBy === 'order_date' ? sortOrder : undefined}
                    onSort={() => handleSort('order_date')}
                  >
                    Date
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.status}
                    onResize={(width) => handleColumnResize('status', width)}
                    sortable
                    sortDirection={sortBy === 'status' ? sortOrder : undefined}
                    onSort={() => handleSort('status')}
                  >
                    Status
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.files}
                    onResize={(width) => handleColumnResize('files', width)}
                  >
                    Files
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.notes}
                    onResize={(width) => handleColumnResize('notes', width)}
                  >
                    Notes
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.actions}
                    onResize={(width) => handleColumnResize('actions', width)}
                  >
                    Actions
                  </ResizableTableCell>
                </TableRow>
                {/* Column Filter Row */}
                <TableRow sx={{ bgcolor: 'grey.25' }}>
                  {Object.keys(columnWidths).map((column) => (
                    <TableCell 
                      key={column} 
                      sx={{ 
                        py: 1, 
                        px: 1,
                        width: columnWidths[column],
                        minWidth: columnWidths[column],
                        maxWidth: columnWidths[column]
                      }}
                    >
                      {!['files', 'notes', 'actions'].includes(column) && (
                        <TextField
                          size="small"
                          variant="outlined"
                          placeholder={`Filter ${column.replace('_', ' ')}`}
                          value={columnFilters[column] || ''}
                          onChange={(e) => handleColumnFilter(column, e.target.value)}
                          sx={{
                            '& .MuiOutlinedInput-root': {
                              height: 28,
                              fontSize: '0.75rem',
                              '& fieldset': { borderColor: 'grey.300' },
                              '&:hover fieldset': { borderColor: 'primary.main' },
                            }
                          }}
                          fullWidth
                        />
                      )}
                    </TableCell>
                  ))}
                </TableRow>
              </TableHead>
              <TableBody>
                {loading ? (
                  <TableRow>
                    <TableCell colSpan={16} align="center" sx={{ py: 4 }}>
                      <CircularProgress size={32} />
                      <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                        Loading orders...
                      </Typography>
                    </TableCell>
                  </TableRow>
                ) : filteredOrders.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={16} align="center" sx={{ py: 4 }}>
                      <Typography variant="body2" color="text.secondary">
                        No orders found
                      </Typography>
                    </TableCell>
                  </TableRow>
                ) : (
                  filteredOrders
                    .slice(page * rowsPerPage, page * rowsPerPage + rowsPerPage)
                    .map((order, index) => (
                    <TableRow 
                      key={order.order_number} 
                      hover
                      sx={{ 
                        '&:nth-of-type(odd)': { bgcolor: 'grey.25' },
                        '&:hover': { bgcolor: 'primary.50' }
                      }}
                    >
                      <TableCell>
                        <Typography variant="body2" color="primary.main" fontWeight="bold" fontSize="0.8rem">
                          {order.order_number}
                        </Typography>
                      </TableCell>
                      <TableCell sx={{ fontSize: '0.8rem' }}>{order.brand_name}</TableCell>
                      <TableCell sx={{ fontSize: '0.8rem' }}>{order.store_name}</TableCell>
                      <TableCell sx={{ fontSize: '0.8rem' }}>{order.city}</TableCell>
                      <TableCell sx={{ fontSize: '0.8rem' }}>{order.locality}</TableCell>
                      <TableCell sx={{ fontSize: '0.8rem' }}>{order.trip}</TableCell>
                      <TableCell sx={{ fontSize: '0.8rem' }}>{order.invoice_number}</TableCell>
                      <TableCell align="right" sx={{ fontSize: '0.8rem', fontWeight: 500 }}>
                        {order.order_quantity?.toLocaleString() || 0}
                      </TableCell>
                      <TableCell align="right" sx={{ fontSize: '0.8rem', fontWeight: 500 }}>
                        {order.invoice_amount || '-'}
                      </TableCell>
                      <TableCell align="right" sx={{ fontSize: '0.8rem', fontWeight: 500 }}>
                        {order.cologic_charges || '-'}
                      </TableCell>
                      <TableCell sx={{ fontSize: '0.8rem' }}>
                        {order.driver && order.driver !== '-' ? (
                          <Button
                            variant="text"
                            size="small"
                            onClick={() => handleTripClick(order.trip_assigned)}
                            sx={{
                              fontSize: '0.8rem',
                              textTransform: 'none',
                              minWidth: 'auto',
                              padding: '2px 4px',
                              color: 'primary.main',
                              '&:hover': {
                                backgroundColor: 'primary.light',
                                color: 'primary.contrastText'
                              }
                            }}
                          >
                            {order.driver}
                          </Button>
                        ) : (
                          order.driver || '-'
                        )}
                      </TableCell>
                      <TableCell sx={{ fontSize: '0.8rem' }}>
                        {order.order_date ? new Date(order.order_date).toLocaleDateString('en-US', {
                          year: '2-digit',
                          month: '2-digit',
                          day: '2-digit'
                        }) : '-'}
                      </TableCell>
                      <TableCell>
                        <Chip
                          label={order.status || 'Pending'}
                          color={getStatusColor(order.status) as any}
                          size="small"
                          variant="outlined"
                          sx={{ 
                            fontSize: '0.7rem',
                            height: 22,
                            '& .MuiChip-label': { px: 1 }
                          }}
                        />
                      </TableCell>
                      <TableCell align="center">
                        <IconButton 
                          size="small" 
                          sx={{ 
                            color: 'text.secondary',
                            '&:hover': { bgcolor: 'grey.100', color: 'primary.main' }
                          }}
                        >
                          <AttachmentIcon fontSize="small" />
                        </IconButton>
                      </TableCell>
                      <TableCell align="center">
                        <IconButton 
                          size="small"
                          sx={{ 
                            color: 'text.secondary',
                            '&:hover': { bgcolor: 'grey.100', color: 'primary.main' }
                          }}
                        >
                          <CommentIcon fontSize="small" />
                        </IconButton>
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
                          <Tooltip title="Edit">
                            <IconButton 
                              size="small" 
                              onClick={() => handleEditOrder(order)}
                              sx={{ 
                                color: 'text.secondary',
                                '&:hover': { bgcolor: 'grey.100' }
                              }}
                            >
                              <EditIcon fontSize="small" />
                            </IconButton>
                          </Tooltip>
                          <Tooltip title="Delete">
                            <IconButton 
                              size="small" 
                              onClick={() => handleDeleteOrder(order.order_number)}
                              sx={{ 
                                color: 'error.main',
                                '&:hover': { bgcolor: 'error.50' }
                              }}
                            >
                              <DeleteIcon fontSize="small" />
                            </IconButton>
                          </Tooltip>
                        </Box>
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </TableContainer>
          
          <Box sx={{ 
            borderTop: '1px solid', 
            borderColor: 'grey.200', 
            bgcolor: 'grey.25',
            px: 2
          }}>
            <TablePagination
              rowsPerPageOptions={[25, 50, 100]}
              component="div"
              count={filteredOrders.length}
              rowsPerPage={rowsPerPage}
              page={page}
              onPageChange={handleChangePage}
              onRowsPerPageChange={handleChangeRowsPerPage}
              labelDisplayedRows={({ from, to, count }) => 
                `${from}-${to} of ${count !== -1 ? count : `more than ${to}`} orders`
              }
              sx={{
                '& .MuiTablePagination-toolbar': {
                  minHeight: 48,
                },
                '& .MuiTablePagination-selectLabel, & .MuiTablePagination-displayedRows': {
                  fontSize: '0.875rem',
                  color: 'text.secondary'
                }
              }}
            />
          </Box>
        </CardContent>
      </Card>

      {/* Create New Order Dialog */}
      <Dialog 
        open={showCreateForm} 
        onClose={handleCloseCreateForm}
        maxWidth="xl"
        fullWidth
        PaperProps={{
          sx: { height: '95vh' }
        }}
      >
        <DialogContent sx={{ p: 0 }}>
          <SecondaryOrderForm onClose={handleCloseCreateForm} />
        </DialogContent>
      </Dialog>

      {/* View/Edit Order Dialog */}
      <Dialog 
        open={openDialog} 
        onClose={() => setOpenDialog(false)}
        maxWidth="lg"
        fullWidth
      >
        {/* Using SecondaryOrderForm for consistency */}
        <SecondaryOrderForm 
          editMode={true}
          existingOrder={selectedOrder}
          onClose={() => {
            setOpenDialog(false);
            loadOrders(); // Refresh the orders list after edit
          }}
        />
      </Dialog>

      {/* Route Optimization Modal */}
      <RouteOptimizationModal
        open={routeModalOpen}
        tripId={selectedTripId}
        onClose={() => {
          setRouteModalOpen(false);
          setSelectedTripId(null);
        }}
      />

      {/* Invoice Upload Dialog */}
      {showInvoiceUploader && !uploadedInvoice && (
        <Dialog 
          open={showInvoiceUploader} 
          onClose={() => setShowInvoiceUploader(false)}
          maxWidth="sm"
          fullWidth
        >
          <DialogTitle>Upload Invoice</DialogTitle>
          <DialogContent>
            <InvoiceUploader
              onUploadComplete={(uploadId, filename, filePath) => {
                setUploadedInvoice({ uploadId, filename, filePath });
                setShowInvoiceUploader(false);
              }}
              onError={(error) => {
                setError(error);
                setShowInvoiceUploader(false);
              }}
            />
          </DialogContent>
        </Dialog>
      )}

      {/* Invoice Processor (Split Pane) */}
      {uploadedInvoice && (
        <InvoiceProcessor
          uploadId={uploadedInvoice.uploadId}
          filename={uploadedInvoice.filename}
          filePath={uploadedInvoice.filePath}
          onClose={() => {
            setUploadedInvoice(null);
            loadOrders(); // Refresh orders after submission
          }}
        />
      )}
    </Box>
  );
};

export default SecondaryOrders;