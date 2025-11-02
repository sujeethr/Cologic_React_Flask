import React, { useState, useEffect } from 'react';
import {
  Box, Card, CardContent, Typography, TextField, Button, Table, TableBody, 
  TableCell, TableContainer, TableHead, TableRow, Paper, IconButton, Chip,
  Tooltip, TablePagination, CircularProgress, Alert, Stack, Autocomplete,
} from '@mui/material';
import ServiceCategoryModal from './ServiceCategoryModal';
import {
  Edit as EditIcon, Save as SaveIcon, Cancel as CancelIcon,
  Refresh as RefreshIcon, FilterList as FilterIcon,
  ArrowUpward as ArrowUpIcon, ArrowDownward as ArrowDownIcon,
  UnfoldMore as UnfoldMoreIcon, ContentCopy as ContentCopyIcon,
  Add as AddIcon, Delete as DeleteIcon,
} from '@mui/icons-material';
import { ServiceCategory } from '../../types/contracts';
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

interface ServiceCategoriesListProps {
  // No filter props needed for categories
}

const ServiceCategoriesList: React.FC<ServiceCategoriesListProps> = () => {
  // State management (following CityPriceList pattern)
  const [categories, setCategories] = useState<ServiceCategory[]>([]);
  const [filteredCategories, setFilteredCategories] = useState<ServiceCategory[]>([]);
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
  const [selectedCategory, setSelectedCategory] = useState<ServiceCategory | null>(null);
  const [submitLoading, setSubmitLoading] = useState(false);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  
  // Search functionality
  const [searchQuery, setSearchQuery] = useState('');
  
  // Compact column widths for tighter layout
  const [columnWidths, setColumnWidths] = useState<{[key: string]: number}>({
    name: 200,
    description: 300,
    status: 100,
    created_at: 120,
    actions: 120
  });

  // Load data on component mount
  useEffect(() => {
    loadCategories();
  }, []);

  // Apply filters when data or search changes
  useEffect(() => {
    applyFilters();
  }, [categories, searchQuery]);

  const loadCategories = async () => {
    setLoading(true);
    setError(null);
    try {
      const response: any = await apiService.get('/contracts/service-categories');
      setCategories(response.data || []);
    } catch (err) {
      setError('Failed to fetch service categories');
      console.error('Error fetching service categories:', err);
    } finally {
      setLoading(false);
    }
  };

  const applyFilters = () => {
    let filtered = categories;

    // Apply search filter
    if (searchQuery) {
      filtered = filtered.filter(category => 
        category.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
        category.description.toLowerCase().includes(searchQuery.toLowerCase())
      );
    }

    setFilteredCategories(filtered);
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
    setSelectedCategory(null);
    setModalMode('add');
    setModalOpen(true);
  };

  const handleEdit = (category: ServiceCategory) => {
    setSelectedCategory(category);
    setModalMode('edit');
    setModalOpen(true);
  };

  const handleDelete = async (category: ServiceCategory) => {
    if (!window.confirm(`Are you sure you want to delete the category "${category.name}"?`)) {
      return;
    }

    try {
      await apiService.delete(`/contracts/service-categories/${category.id}`);
      setSuccessMessage('Service category deleted successfully!');
      loadCategories();
      
      setTimeout(() => {
        setSuccessMessage(null);
      }, 3000);
    } catch (error: any) {
      setError(`Error deleting category: ${error.message || 'Failed to delete category'}`);
    }
  };

  const handleModalClose = () => {
    setModalOpen(false);
    setSelectedCategory(null);
    setSuccessMessage(null);
  };

  const handleModalSubmit = async (formData: any) => {
    setSubmitLoading(true);
    try {
      if (modalMode === 'edit') {
        // Update existing category
        await apiService.put(`/contracts/service-categories/${selectedCategory?.id}`, formData);
        setSuccessMessage('Service category updated successfully!');
      } else {
        // Create new category
        await apiService.post('/contracts/service-categories', formData);
        setSuccessMessage('Service category created successfully!');
      }
      
      // Reload data
      loadCategories();
      
      // Close modal after short delay to show success message
      setTimeout(() => {
        handleModalClose();
      }, 2000);
      
    } catch (error: any) {
      console.error('Error saving service category:', error);
      setSuccessMessage(`Error: ${error.message || 'Failed to save service category'}`);
    } finally {
      setSubmitLoading(false);
    }
  };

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
          Loading Service Categories...
        </Typography>
      </Box>
    );
  }

  // Sort filtered data
  const sortedCategories = [...filteredCategories].sort((a, b) => {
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
            Add Category
          </Button>
          
          <Button
            variant="outlined"
            startIcon={<RefreshIcon />}
            onClick={loadCategories}
            size="small"
            sx={{ textTransform: 'none' }}
          >
            Refresh
          </Button>
        </Box>

        <TextField
          size="small"
          placeholder="Search categories..."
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
                loadCategories();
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
                    Category Name
                  </ResizableTableCell>
                  <ResizableTableCell
                    width={columnWidths.description}
                    onResize={(width) => handleColumnResize('description', width)}
                    sortable
                    sortDirection={sortBy === 'description' ? sortOrder : undefined}
                    onSort={() => handleSort('description')}
                  >
                    Description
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
                    width={columnWidths.created_at}
                    onResize={(width) => handleColumnResize('created_at', width)}
                    sortable
                    sortDirection={sortBy === 'created_at' ? sortOrder : undefined}
                    onSort={() => handleSort('created_at')}
                  >
                    Created Date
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
                    <TableCell colSpan={5} align="center" sx={{ py: 4 }}>
                      <CircularProgress size={32} />
                      <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                        Loading categories...
                      </Typography>
                    </TableCell>
                  </TableRow>
                ) : sortedCategories.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={5} align="center" sx={{ py: 4 }}>
                      <Typography variant="body2" color="text.secondary">
                        No service categories found
                      </Typography>
                    </TableCell>
                  </TableRow>
                ) : (
                  sortedCategories
                    .slice(page * rowsPerPage, page * rowsPerPage + rowsPerPage)
                    .map((category) => (
                    <TableRow 
                      key={category.id} 
                      hover
                      sx={{ 
                        '&:nth-of-type(odd)': { bgcolor: 'grey.25' },
                        '&:hover': { bgcolor: 'primary.50' },
                        height: 32
                      }}
                    >
                      <TableCell sx={{ fontSize: '0.75rem', py: 0.5 }}>{category.name}</TableCell>
                      <TableCell sx={{ fontSize: '0.75rem', py: 0.5 }}>{category.description || '-'}</TableCell>
                      <TableCell sx={{ fontSize: '0.75rem', py: 0.5 }}>
                        <Chip 
                          label={category.is_active ? 'Active' : 'Inactive'} 
                          color={category.is_active ? 'success' : 'default'}
                          size="small"
                        />
                      </TableCell>
                      <TableCell sx={{ fontSize: '0.75rem', py: 0.5 }}>{formatDate(category.created_at)}</TableCell>
                      <TableCell sx={{ py: 0.5 }}>
                        <Box display="flex" gap={0.5}>
                          <Tooltip title="Edit Category">
                            <IconButton 
                              size="small" 
                              color="primary" 
                              sx={{ p: 0.5 }}
                              onClick={() => handleEdit(category)}
                            >
                              <EditIcon sx={{ fontSize: 16 }} />
                            </IconButton>
                          </Tooltip>
                          <Tooltip title="Delete Category">
                            <IconButton 
                              size="small" 
                              color="error"
                              sx={{ p: 0.5 }}
                              onClick={() => handleDelete(category)}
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
            count={filteredCategories.length}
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
      <ServiceCategoryModal
        open={modalOpen}
        mode={modalMode}
        categoryData={selectedCategory}
        onClose={handleModalClose}
        onSubmit={handleModalSubmit}
        submitLoading={submitLoading}
        successMessage={successMessage || undefined}
      />
    </Box>
  );
};

export default ServiceCategoriesList;