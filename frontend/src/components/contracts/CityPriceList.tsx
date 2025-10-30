import React, { useState, useEffect } from 'react';
import {
  Box, Card, CardContent, Typography, TextField, Button, Table, TableBody, 
  TableCell, TableContainer, TableHead, TableRow, Paper, IconButton, Chip,
  Tooltip, TablePagination, CircularProgress, Alert, Stack, Autocomplete,
} from '@mui/material';
import CityPriceModal from './CityPriceModal';
import {
  Edit as EditIcon, Save as SaveIcon, Cancel as CancelIcon,
  Refresh as RefreshIcon, FilterList as FilterIcon,
  ArrowUpward as ArrowUpIcon, ArrowDownward as ArrowDownIcon,
  UnfoldMore as UnfoldMoreIcon, ContentCopy as ContentCopyIcon,
} from '@mui/icons-material';
import { CityPrice } from '../../types/contracts';
import apiService from '../../services/api';


// ResizableTableCell component (copied from SecondaryOrders)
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

interface CityPriceListProps {
  cityFilter: {Key: string, Value: string} | null;
  categoryFilter: {Key: string, Value: string} | null;
}

const CityPriceList: React.FC<CityPriceListProps> = ({ cityFilter, categoryFilter }) => {
  // State management (following SecondaryOrders pattern)
  const [cityPrices, setCityPrices] = useState<CityPrice[]>([]);
  const [filteredPrices, setFilteredPrices] = useState<CityPrice[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  
  // Table controls
  const [page, setPage] = useState(0);
  const [rowsPerPage, setRowsPerPage] = useState(25);
  const [sortBy, setSortBy] = useState<string>('city_name');
  const [sortOrder, setSortOrder] = useState<'asc' | 'desc'>('asc');
  
  // Modal states
  const [modalOpen, setModalOpen] = useState(false);
  const [modalMode, setModalMode] = useState<'edit' | 'duplicate'>('edit');
  const [selectedPrice, setSelectedPrice] = useState<CityPrice | null>(null);
  const [submitLoading, setSubmitLoading] = useState(false);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  
  // Compact column widths for tighter layout
  const [columnWidths, setColumnWidths] = useState<{[key: string]: number}>({
    city_name: 120,
    service_name: 180,
    category: 120,
    rate: 100,
    from_date: 100,
    to_date: 100,
    actions: 80
  });

  // Load data on component mount
  useEffect(() => {
    loadCityPrices();
  }, []);

  // Apply filters when data or filters change
  useEffect(() => {
    applyFilters();
  }, [cityPrices, cityFilter, categoryFilter]);

  const loadCityPrices = async () => {
    setLoading(true);
    setError(null);
    try {
      const response: any = await apiService.get('/contracts/city-prices');
      setCityPrices(response.data || []);
    } catch (err) {
      setError('Failed to fetch city prices');
      console.error('Error fetching city prices:', err);
    } finally {
      setLoading(false);
    }
  };

  const applyFilters = () => {
    let filtered = cityPrices;

    // Apply dropdown filters
    if (cityFilter) {
      filtered = filtered.filter(price => price.city_name === cityFilter.Value);
    }

    if (categoryFilter) {
      filtered = filtered.filter(price => price.category === categoryFilter.Value);
    }

    setFilteredPrices(filtered);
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

  const handleEdit = (price: CityPrice) => {
    setSelectedPrice(price);
    setModalMode('edit');
    setModalOpen(true);
  };

  const handleDuplicate = (price: CityPrice) => {
    setSelectedPrice(price);
    setModalMode('duplicate');
    setModalOpen(true);
  };

  const handleModalClose = () => {
    setModalOpen(false);
    setSelectedPrice(null);
    setSuccessMessage(null);
  };

  const handleModalSubmit = async (formData: any) => {
    setSubmitLoading(true);
    try {
      if (modalMode === 'edit') {
        // Update existing price
        await apiService.put(`/contracts/city-prices/${selectedPrice?.id}`, formData);
        setSuccessMessage('City price updated successfully!');
      } else {
        // Create new price (duplicate)
        await apiService.post('/contracts/city-prices', formData);
        setSuccessMessage('City price duplicated successfully!');
      }
      
      // Reload data
      loadCityPrices();
      
      // Close modal after short delay to show success message
      setTimeout(() => {
        handleModalClose();
      }, 2000);
      
    } catch (error: any) {
      console.error('Error saving city price:', error);
      setSuccessMessage(`Error: ${error.message || 'Failed to save city price'}`);
    } finally {
      setSubmitLoading(false);
    }
  };

  const formatCurrency = (amount: number) => `₹${amount.toLocaleString()}`;
  const formatDate = (dateString: string | null) => 
    dateString ? new Date(dateString).toLocaleDateString('en-US', {
      year: '2-digit',
      month: '2-digit', 
      day: '2-digit'
    }) : '-';

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" minHeight="400px">
        <CircularProgress />
        <Typography variant="h6" sx={{ ml: 2 }}>
          Loading City Prices...
        </Typography>
      </Box>
    );
  }

  // Sort filtered data
  const sortedPrices = [...filteredPrices].sort((a, b) => {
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
                loadCityPrices();
              }}
            >
              RETRY
            </Button>
          }
        >
          {error}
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
                    width={columnWidths.city_name}
                    onResize={(width) => handleColumnResize('city_name', width)}
                    sortable
                    sortDirection={sortBy === 'city_name' ? sortOrder : undefined}
                    onSort={() => handleSort('city_name')}
                  >
                    City
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.category}
                    onResize={(width) => handleColumnResize('category', width)}
                    sortable
                    sortDirection={sortBy === 'category' ? sortOrder : undefined}
                    onSort={() => handleSort('category')}
                  >
                    Category
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.service_name}
                    onResize={(width) => handleColumnResize('service_name', width)}
                    sortable
                    sortDirection={sortBy === 'service_name' ? sortOrder : undefined}
                    onSort={() => handleSort('service_name')}
                  >
                    Service Item
                  </ResizableTableCell>
                  <TableCell
                    align="right"
                    sx={{
                      width: columnWidths.rate,
                      minWidth: columnWidths.rate,
                      maxWidth: columnWidths.rate,
                      fontWeight: 600, 
                      fontSize: '0.75rem',
                      color: 'text.primary',
                      borderBottom: '1px solid',
                      borderColor: 'primary.main',
                      whiteSpace: 'nowrap',
                      py: 0.5,
                      px: 1,
                      cursor: 'pointer'
                    }}
                    onClick={() => handleSort('rate')}
                  >
                    <Box display="flex" alignItems="center" justifyContent="flex-end">
                      Rate
                      {sortBy === 'rate' && (
                        <Box ml={1}>
                          {sortOrder === 'asc' && <ArrowUpIcon fontSize="small" />}
                          {sortOrder === 'desc' && <ArrowDownIcon fontSize="small" />}
                        </Box>
                      )}
                      {sortBy !== 'rate' && <UnfoldMoreIcon fontSize="small" sx={{ opacity: 0.5, ml: 1 }} />}
                    </Box>
                  </TableCell>
                  <ResizableTableCell
                    width={columnWidths.from_date}
                    onResize={(width) => handleColumnResize('from_date', width)}
                    sortable
                    sortDirection={sortBy === 'from_date' ? sortOrder : undefined}
                    onSort={() => handleSort('from_date')}
                  >
                    From Date
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.to_date}
                    onResize={(width) => handleColumnResize('to_date', width)}
                    sortable
                    sortDirection={sortBy === 'to_date' ? sortOrder : undefined}
                    onSort={() => handleSort('to_date')}
                  >
                    To Date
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
                    <TableCell colSpan={7} align="center" sx={{ py: 4 }}>
                      <CircularProgress size={32} />
                      <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                        Loading prices...
                      </Typography>
                    </TableCell>
                  </TableRow>
                ) : sortedPrices.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={7} align="center" sx={{ py: 4 }}>
                      <Typography variant="body2" color="text.secondary">
                        No city prices found
                      </Typography>
                    </TableCell>
                  </TableRow>
                ) : (
                  sortedPrices
                    .slice(page * rowsPerPage, page * rowsPerPage + rowsPerPage)
                    .map((price) => (
                    <TableRow 
                      key={price.id} 
                      hover
                      sx={{ 
                        '&:nth-of-type(odd)': { bgcolor: 'grey.25' },
                        '&:hover': { bgcolor: 'primary.50' },
                        height: 32
                      }}
                    >
                      <TableCell sx={{ fontSize: '0.75rem', py: 0.5 }}>{price.city_name}</TableCell>
                      <TableCell sx={{ fontSize: '0.75rem', py: 0.5 }}>{price.category}</TableCell>
                      <TableCell sx={{ fontSize: '0.75rem', py: 0.5 }}>{price.service_name}</TableCell>
                      <TableCell align="right" sx={{ fontSize: '0.75rem', fontWeight: 500, py: 0.5 }}>
                        {formatCurrency(price.rate)}
                      </TableCell>
                      <TableCell sx={{ fontSize: '0.75rem', py: 0.5 }}>{formatDate(price.from_date)}</TableCell>
                      <TableCell sx={{ fontSize: '0.75rem', py: 0.5 }}>{formatDate(price.to_date)}</TableCell>
                      <TableCell sx={{ py: 0.5 }}>
                        <Box display="flex" gap={0.5}>
                          <Tooltip title="Edit Price">
                            <IconButton 
                              size="small" 
                              color="primary" 
                              sx={{ p: 0.5 }}
                              onClick={() => handleEdit(price)}
                            >
                              <EditIcon sx={{ fontSize: 16 }} />
                            </IconButton>
                          </Tooltip>
                          <Tooltip title="Duplicate to Other City">
                            <IconButton 
                              size="small" 
                              color="secondary"
                              sx={{ p: 0.5 }}
                              onClick={() => handleDuplicate(price)}
                            >
                              <ContentCopyIcon sx={{ fontSize: 16 }} />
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
            count={filteredPrices.length}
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

      {/* Edit/Duplicate Modal */}
      <CityPriceModal
        open={modalOpen}
        mode={modalMode}
        priceData={selectedPrice}
        onClose={handleModalClose}
        onSubmit={handleModalSubmit}
        submitLoading={submitLoading}
        successMessage={successMessage || undefined}
      />
    </Box>
  );
};

export default CityPriceList;