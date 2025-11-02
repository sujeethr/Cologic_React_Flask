import React, { useState, useEffect } from 'react';
import {
  Box, Card, CardContent, Typography, TextField, Button, Table, TableBody, 
  TableCell, TableContainer, TableHead, TableRow, Paper, IconButton, Chip,
  Tooltip, TablePagination, CircularProgress, Alert, Stack, Autocomplete,
} from '@mui/material';
import ServiceItemModal from './ServiceItemModal';
import {
  Edit as EditIcon, Save as SaveIcon, Cancel as CancelIcon,
  Refresh as RefreshIcon, FilterList as FilterIcon,
  ArrowUpward as ArrowUpIcon, ArrowDownward as ArrowDownIcon,
  UnfoldMore as UnfoldMoreIcon, ContentCopy as ContentCopyIcon,
  Add as AddIcon, Delete as DeleteIcon,
} from '@mui/icons-material';
import { ServiceItem } from '../../types/contracts';
import apiService from '../../services/api';

// ResizableTableCell component (copied from CityPriceList)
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

interface ServiceItemsListProps {
  categoryFilter: {Key: string, Value: string} | null;
}

const ServiceItemsList: React.FC<ServiceItemsListProps> = ({ categoryFilter }) => {
  // State management (following CityPriceList pattern)
  const [items, setItems] = useState<ServiceItem[]>([]);
  const [filteredItems, setFilteredItems] = useState<ServiceItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  
  // Table controls
  const [page, setPage] = useState(0);
  const [rowsPerPage, setRowsPerPage] = useState(25);
  const [sortBy, setSortBy] = useState<string>('name');
  const [sortOrder, setSortOrder] = useState<'asc' | 'desc'>('asc');
  
  // Modal states
  const [modalOpen, setModalOpen] = useState(false);
  const [modalMode, setModalMode] = useState<'add' | 'edit'>('add');
  const [selectedItem, setSelectedItem] = useState<ServiceItem | null>(null);
  const [submitLoading, setSubmitLoading] = useState(false);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  
  // Search functionality
  const [searchQuery, setSearchQuery] = useState('');
  
  // Compact column widths for tighter layout
  const [columnWidths, setColumnWidths] = useState<{[key: string]: number}>({
    name: 220,
    category: 160,
    rate_agreement: 130,
    qty_agreement: 130,
    status: 100,
    actions: 120
  });

  // Load data on component mount
  useEffect(() => {
    loadItems();
  }, []);

  // Apply filters when data or filters change
  useEffect(() => {
    applyFilters();
  }, [items, categoryFilter, searchQuery]);

  const loadItems = async () => {
    setLoading(true);
    setError(null);
    try {
      const params = categoryFilter ? `?category_id=${categoryFilter.Key}` : '';
      const response: any = await apiService.get(`/contracts/service-items${params}`);
      setItems(response.data || []);
    } catch (err) {
      setError('Failed to fetch service items');
      console.error('Error fetching service items:', err);
    } finally {
      setLoading(false);
    }
  };

  const applyFilters = () => {
    let filtered = items;

    // Apply dropdown category filter
    if (categoryFilter) {
      filtered = filtered.filter(item => item.category_name === categoryFilter.Value);
    }

    // Apply search filter
    if (searchQuery) {
      filtered = filtered.filter(item => 
        item.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
        item.category_name.toLowerCase().includes(searchQuery.toLowerCase())
      );
    }

    setFilteredItems(filtered);
  };

  const handleSort = (column: string) => {
    if (sortBy === column) {
      setSortOrder(sortOrder === 'asc' ? 'desc' : 'asc');
    } else {
      setSortBy(column);
      setSortOrder('asc');
    }
  };

  const handleColumnResize = (column: string, width: number) => {
    setColumnWidths(prev => ({
      ...prev,
      [column]: Math.max(60, width)
    }));
  };

  const handleChangePage = (event: unknown, newPage: number) => {
    setPage(newPage);
  };

  const handleChangeRowsPerPage = (event: React.ChangeEvent<HTMLInputElement>) => {
    setRowsPerPage(parseInt(event.target.value, 10));
    setPage(0);
  };

  const handleAdd = () => {
    setSelectedItem(null);
    setModalMode('add');
    setModalOpen(true);
  };

  const handleEdit = (item: ServiceItem) => {
    setSelectedItem(item);
    setModalMode('edit');
    setModalOpen(true);
  };

  const handleDelete = async (item: ServiceItem) => {
    if (!window.confirm(`Are you sure you want to delete the service item "${item.name}"?`)) {
      return;
    }

    try {
      await apiService.delete(`/contracts/service-items/${item.id}`);
      setSuccessMessage('Service item deleted successfully!');
      loadItems();
      
      setTimeout(() => {
        setSuccessMessage(null);
      }, 3000);
    } catch (error: any) {
      setError(`Error deleting item: ${error.message || 'Failed to delete item'}`);
    }
  };

  const handleModalClose = () => {
    setModalOpen(false);
    setSelectedItem(null);
    setSuccessMessage(null);
  };

  const handleModalSubmit = async (formData: any) => {
    setSubmitLoading(true);
    try {
      if (modalMode === 'edit') {
        // Update existing item
        await apiService.put(`/contracts/service-items/${selectedItem?.id}`, formData);
        setSuccessMessage('Service item updated successfully!');
      } else {
        // Create new item
        await apiService.post('/contracts/service-items', formData);
        setSuccessMessage('Service item created successfully!');
      }
      
      // Reload data
      loadItems();
      
      // Close modal after short delay to show success message
      setTimeout(() => {
        handleModalClose();
      }, 2000);
      
    } catch (error: any) {
      console.error('Error saving service item:', error);
      setSuccessMessage(`Error: ${error.message || 'Failed to save service item'}`);
    } finally {
      setSubmitLoading(false);
    }
  };

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" minHeight="400px">
        <CircularProgress />
        <Typography variant="h6" sx={{ ml: 2 }}>
          Loading Service Items...
        </Typography>
      </Box>
    );
  }

  // Sort filtered data
  const sortedItems = [...filteredItems].sort((a, b) => {
    const aValue = (a as any)[sortBy];
    const bValue = (b as any)[sortBy];
    
    if (aValue === null || aValue === undefined) return 1;
    if (bValue === null || bValue === undefined) return -1;
    
    if (sortOrder === 'asc') {
      return aValue > bValue ? 1 : -1;
    } else {
      return aValue < bValue ? 1 : -1;
    }
  });

  return (
    <Box>
      {/* Header with Add Button and Search */}
      <Box display="flex" justifyContent="space-between" alignItems="center" sx={{ mb: 2 }}>
        <Box display="flex" gap={2} alignItems="center">
          <Button
            variant="contained"
            startIcon={<AddIcon />}
            onClick={handleAdd}
            size="small"
            sx={{ textTransform: 'none' }}
          >
            Add Service Item
          </Button>
          
          <Button
            variant="outlined"
            startIcon={<RefreshIcon />}
            onClick={loadItems}
            size="small"
            sx={{ textTransform: 'none' }}
          >
            Refresh
          </Button>
        </Box>

        <TextField
          size="small"
          placeholder="Search service items..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          sx={{ minWidth: 200 }}
        />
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
                loadItems();
              }}
            >
              RETRY
            </Button>
          }
        >
          {error}
        </Alert>
      )}

      {successMessage && (
        <Alert 
          severity="success" 
          sx={{ mb: 3 }}
          onClose={() => setSuccessMessage(null)}
        >
          {successMessage}
        </Alert>
      )}

      {/* Compact Table */}
      <Card sx={{ border: '1px solid', borderColor: 'grey.200' }}>
        <TableContainer component={Paper} sx={{ boxShadow: 'none' }}>
          <Table size="small" sx={{ '& .MuiTableCell-root': { py: 0.5, px: 1 } }}>
              <TableHead>
                <TableRow sx={{ 
                  bgcolor: 'grey.50',
                  height: 36,
                  '& .MuiTableCell-head': { 
                    fontWeight: 600, 
                    fontSize: '0.75rem',
                    color: 'text.primary',
                    borderBottom: '1px solid',
                    borderColor: 'primary.main',
                    whiteSpace: 'nowrap',
                    py: 0.5,
                    px: 1
                  }
                }}>
                  <ResizableTableCell
                    width={columnWidths.name}
                    onResize={(width) => handleColumnResize('name', width)}
                    sortable
                    sortDirection={sortBy === 'name' ? sortOrder : undefined}
                    onSort={() => handleSort('name')}
                  >
                    Service Name
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.category}
                    onResize={(width) => handleColumnResize('category', width)}
                    sortable
                    sortDirection={sortBy === 'category_name' ? sortOrder : undefined}
                    onSort={() => handleSort('category_name')}
                  >
                    Category
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.rate_agreement}
                    onResize={(width) => handleColumnResize('rate_agreement', width)}
                    sortable
                    sortDirection={sortBy === 'rate_agmt_reqd' ? sortOrder : undefined}
                    onSort={() => handleSort('rate_agmt_reqd')}
                  >
                    Rate Agreement
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.qty_agreement}
                    onResize={(width) => handleColumnResize('qty_agreement', width)}
                    sortable
                    sortDirection={sortBy === 'qty_agmt_reqd' ? sortOrder : undefined}
                    onSort={() => handleSort('qty_agmt_reqd')}
                  >
                    Qty Agreement
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.status}
                    onResize={(width) => handleColumnResize('status', width)}
                    sortable
                    sortDirection={sortBy === 'is_active' ? sortOrder : undefined}
                    onSort={() => handleSort('is_active')}
                  >
                    Status
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.actions}
                    onResize={(width) => handleColumnResize('actions', width)}
                  >
                    Actions
                  </ResizableTableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {loading ? (
                  <TableRow>
                    <TableCell colSpan={6} align="center" sx={{ py: 4 }}>
                      <CircularProgress size={32} />
                      <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                        Loading items...
                      </Typography>
                    </TableCell>
                  </TableRow>
                ) : sortedItems.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={6} align="center" sx={{ py: 4 }}>
                      <Typography variant="body2" color="text.secondary">
                        No service items found
                      </Typography>
                    </TableCell>
                  </TableRow>
                ) : (
                  sortedItems
                    .slice(page * rowsPerPage, page * rowsPerPage + rowsPerPage)
                    .map((item) => (
                    <TableRow 
                      key={item.id} 
                      hover
                      sx={{ 
                        '&:nth-of-type(odd)': { bgcolor: 'grey.25' },
                        '&:hover': { bgcolor: 'primary.50' },
                        height: 32
                      }}
                    >
                      <TableCell sx={{ fontSize: '0.75rem', py: 0.5 }}>
                        {item.name}
                      </TableCell>
                      <TableCell sx={{ fontSize: '0.75rem', py: 0.5 }}>{item.category_name}</TableCell>
                      <TableCell align="center" sx={{ fontSize: '0.75rem', py: 0.5 }}>
                        <Box display="flex" alignItems="center" justifyContent="center">
                          {item.rate_agmt_reqd ? (
                            <Box sx={{ 
                              color: 'success.main', 
                              fontWeight: 'bold', 
                              fontSize: '1.1rem',
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'center'
                            }}>
                              ✓
                            </Box>
                          ) : (
                            <Box sx={{ 
                              color: 'error.main', 
                              fontWeight: 'bold', 
                              fontSize: '1.1rem',
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'center'
                            }}>
                              ✗
                            </Box>
                          )}
                        </Box>
                      </TableCell>
                      <TableCell align="center" sx={{ fontSize: '0.75rem', py: 0.5 }}>
                        <Box display="flex" alignItems="center" justifyContent="center">
                          {item.qty_agmt_reqd ? (
                            <Box sx={{ 
                              color: 'success.main', 
                              fontWeight: 'bold', 
                              fontSize: '1.1rem',
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'center'
                            }}>
                              ✓
                            </Box>
                          ) : (
                            <Box sx={{ 
                              color: 'error.main', 
                              fontWeight: 'bold', 
                              fontSize: '1.1rem',
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'center'
                            }}>
                              ✗
                            </Box>
                          )}
                        </Box>
                      </TableCell>
                      <TableCell sx={{ fontSize: '0.75rem', py: 0.5 }}>
                        <Chip 
                          label={item.is_active ? 'Active' : 'Inactive'} 
                          color={item.is_active ? 'success' : 'default'}
                          size="small"
                        />
                      </TableCell>
                      <TableCell sx={{ py: 0.5 }}>
                        <Box display="flex" gap={0.5}>
                          <Tooltip title="Edit Item">
                            <IconButton 
                              size="small" 
                              color="primary" 
                              sx={{ p: 0.5 }}
                              onClick={() => handleEdit(item)}
                            >
                              <EditIcon sx={{ fontSize: 16 }} />
                            </IconButton>
                          </Tooltip>
                          <Tooltip title="Delete Item">
                            <IconButton 
                              size="small" 
                              color="error"
                              sx={{ p: 0.5 }}
                              onClick={() => handleDelete(item)}
                            >
                              <DeleteIcon sx={{ fontSize: 16 }} />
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
        
        {/* Compact Pagination */}
        <Box sx={{ 
          borderTop: '1px solid', 
          borderColor: 'grey.200', 
          bgcolor: 'grey.25',
          px: 1,
          py: 0.5
        }}>
          <TablePagination
            rowsPerPageOptions={[25, 50, 100]}
            component="div"
            count={filteredItems.length}
            rowsPerPage={rowsPerPage}
            page={page}
            onPageChange={handleChangePage}
            onRowsPerPageChange={handleChangeRowsPerPage}
            labelDisplayedRows={({ from, to, count }) => 
              `${from}-${to} of ${count !== -1 ? count : `more than ${to}`}`
            }
            sx={{
              '& .MuiTablePagination-toolbar': {
                minHeight: 40,
                px: 1
              },
              '& .MuiTablePagination-selectLabel, & .MuiTablePagination-displayedRows': {
                fontSize: '0.8rem',
              }
            }}
          />
        </Box>
      </Card>

      {/* Add/Edit Modal */}
      <ServiceItemModal
        open={modalOpen}
        mode={modalMode}
        itemData={selectedItem}
        onClose={handleModalClose}
        onSubmit={handleModalSubmit}
        submitLoading={submitLoading}
        successMessage={successMessage || undefined}
      />
    </Box>
  );
};

export default ServiceItemsList;