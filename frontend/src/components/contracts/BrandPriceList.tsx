import React, { useState, useEffect } from 'react';
import {
  Box,
  Card,
  Paper,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TablePagination,
  CircularProgress,
  Typography,
  Alert,
  Button,
  IconButton,
  Tooltip,
  Select,
  MenuItem,
  FormControl,
  InputLabel
} from '@mui/material';
import { Edit as EditIcon, ToggleOff } from '@mui/icons-material';
import { BrandPrice } from '../../types/contracts';
import BrandPriceModal from './BrandPriceModal';
import ActivateContractModal from './ActivateContractModal';
import apiService from '../../services/api';

interface DropdownOption {
  Key: string;
  Value: string;
}

interface BrandPriceListProps {
  brandFilter: DropdownOption[];
  cityFilter: DropdownOption | null;
  categoryFilter: DropdownOption | null;
}

const BrandPriceList: React.FC<BrandPriceListProps> = ({ brandFilter, cityFilter, categoryFilter }) => {
  const [brandPrices, setBrandPrices] = useState<BrandPrice[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(0);
  const [rowsPerPage, setRowsPerPage] = useState(25);
  
  const handleChangePage = (event: unknown, newPage: number) => {
    setPage(newPage);
  };

  const handleChangeRowsPerPage = (event: React.ChangeEvent<HTMLInputElement>) => {
    setRowsPerPage(parseInt(event.target.value, 10));
    setPage(0);
  };
  
  // Modal states
  const [modalOpen, setModalOpen] = useState(false);
  const [modalMode, setModalMode] = useState<'edit' | 'duplicate'>('edit');
  const [activateModalOpen, setActivateModalOpen] = useState(false);
  const [selectedPrice, setSelectedPrice] = useState<BrandPrice | null>(null);
  const [submitLoading, setSubmitLoading] = useState(false);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [isEditMode, setIsEditMode] = useState(false);
  const [allowDiscountEdit, setAllowDiscountEdit] = useState(true);
  // Toggle to show only open items (qty_agmt_reqd === false)
  const [filterType, setFilterType] = useState<'all' | 'open' | 'contract'>('all');

  useEffect(() => {
    loadBrandPrices();
  }, [brandFilter, cityFilter, categoryFilter]);

  const loadBrandPrices = async () => {
    setLoading(true);
    setError(null);
    
    if (!brandFilter || brandFilter.length === 0) {
      setBrandPrices([]);
      setError('Please select at least one brand to view price list');
      setLoading(false);
      return;
    }
    
    try {
      const params = new URLSearchParams();
      brandFilter.forEach(brand => params.append('brand_id', brand.Key));
      if (categoryFilter) params.append('category', categoryFilter.Value);
      if (cityFilter) params.append('city_id', cityFilter.Key);
      
      const url = `/contracts/brand-prices${params.toString() ? '?' + params.toString() : ''}`;
      const response: any = await apiService.get(url);
      setBrandPrices(response.data || []);
    } catch (err) {
      setError('Failed to fetch brand prices');
      console.error('Error fetching brand prices:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleEdit = (price: BrandPrice) => {
    setSelectedPrice(price);
    setModalMode('edit');
    setModalOpen(true);
  };

  const handleDuplicate = (price: BrandPrice) => {
    setSelectedPrice(price);
    setModalMode('duplicate');
    setModalOpen(true);
  };

  const handleActivate = async (price: BrandPrice) => {
    setSelectedPrice(price);
    setIsEditMode(false); // Creating new contract
    
    // Check if there's an existing city-specific discount - if yes, make it read-only
    const hasExistingDiscount = (price.future_discount_perc && price.future_discount_perc > 0) || 
                               (price.discount_perc && price.discount_perc > 0);
    setAllowDiscountEdit(!hasExistingDiscount); // Read-only if city-specific discount exists
    
    setActivateModalOpen(true);
  };

  const handleEditContract = (price: BrandPrice) => {
    setSelectedPrice(price);
    setIsEditMode(true); // Editing existing contract
    setAllowDiscountEdit(true); // Always allow discount edit in edit mode
    setActivateModalOpen(true);
  };

  const checkFirstCityActivation = async (brandId: number, serviceId: number): Promise<boolean> => {
    try {
      const response = await apiService.get(`/contracts/check-brand-service-cities/${brandId}/${serviceId}`) as any;
      return response.data.isFirstCity;
    } catch (error) {
      console.error('Error checking first city activation:', error);
      return true; // Default to allowing discount edit on error
    }
  };


  const handleContractActivation = async (contractData: any) => {
    setSubmitLoading(true);
    try {
      let response;
      if (isEditMode && contractData.contract_id) {
        // Update existing contract
        response = await apiService.put(`/contracts/brand-contracts/${contractData.contract_id}`, contractData);
        setSuccessMessage('Contract updated successfully!');
      } else {
        // Create new contract
        response = await apiService.post('/contracts/activate-contract', contractData);
        setSuccessMessage('Contract activated successfully!');
      }
      
      setActivateModalOpen(false);
      loadBrandPrices();
      setTimeout(() => setSuccessMessage(null), 3000);
    } catch (error: any) {
      console.error('Error with contract operation:', error);
      const operation = isEditMode ? 'update' : 'activate';
      setError(`Error: ${error.message || `Failed to ${operation} contract`}`);
      setTimeout(() => setError(null), 5000);
    } finally {
      setSubmitLoading(false);
    }
  };

  const handleModalClose = () => {
    setModalOpen(false);
    setSelectedPrice(null);
    setSuccessMessage(null);
  };

  const handleModalSubmit = async (formData: any) => {
    setSubmitLoading(true);
    try {
      if (modalMode === 'edit' && selectedPrice?.id && selectedPrice.id > 0) {
        await apiService.put(`/contracts/brand-prices/${selectedPrice.id}`, formData);
        setSuccessMessage('Brand discount updated successfully!');
      } else {
        await apiService.post('/contracts/brand-prices', formData);
        setSuccessMessage('Brand discount created successfully!');
      }
      
      loadBrandPrices();
      setTimeout(() => handleModalClose(), 2000);
    } catch (error: any) {
      console.error('Error saving brand discount:', error);
      setSuccessMessage(`Error: ${error.message || 'Failed to save brand discount'}`);
    } finally {
      setSubmitLoading(false);
    }
  };

  const handleContractDelete = async (contractId: number) => {
    try {
      await apiService.delete(`/contracts/brand-contracts/${contractId}`);
      setSuccessMessage('Contract deleted successfully!');
      loadBrandPrices();
      setTimeout(() => setSuccessMessage(null), 3000);
    } catch (error: any) {
      console.error('Error deleting contract:', error);
      setError(`Error: ${error.message || 'Failed to delete contract'}`);
      setTimeout(() => setError(null), 5000);
    }
  };

  const formatCurrency = (amount: number) => `₹${amount.toLocaleString()}`;
  const formatDate = (dateString: string | null) => 
    dateString ? new Date(dateString).toLocaleDateString('en-US', {
      year: '2-digit', month: '2-digit', day: '2-digit'
    }) : '-';

  // Filtered list depending on toggle. When showing open items, filter out agreement-required ones.
  const filteredPrices = filterType === 'open' 
    ? brandPrices.filter(p => !p.qty_agmt_reqd) 
    : filterType === 'contract' 
    ? brandPrices.filter(p => p.qty_agmt_reqd) 
    : brandPrices;

  // Check if we have any agreement-required items to show date columns (based on filtered list)
  const hasAgreementRequiredItems = filteredPrices.some(price => price.qty_agmt_reqd);

  // When showing 'open' items, we explicitly hide the date columns
  const showDateCols = filterType !== 'open' && hasAgreementRequiredItems;

  // Compute table colspan dynamically (base 10 columns without date cols, +2 when date cols present)
  const colSpan = showDateCols ? 12 : 10;

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" minHeight="400px">
        <CircularProgress />
        <Typography variant="h6" sx={{ ml: 2 }}>Loading Brand Prices...</Typography>
      </Box>
    );
  }

  return (
    <Box>
      {error && (
        <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>
      )}
      
      {!brandFilter || brandFilter.length === 0 ? (
        <Box display="flex" justifyContent="center" alignItems="center" minHeight="300px">
          <Typography variant="h6" color="text.secondary">
            Please select brands from the filter above to view price list
          </Typography>
        </Box>
      ) : (
        <Card sx={{ border: '1px solid', borderColor: 'grey.200' }}>
        <Box display="flex" justifyContent="flex-end" alignItems="center" sx={{ p: 1 }}>
          <FormControl size="small" sx={{ minWidth: 160 }}>
            <InputLabel>Filter Items</InputLabel>
            <Select
              value={filterType}
              onChange={(e) => setFilterType(e.target.value as 'all' | 'open' | 'contract')}
              label="Filter Items"
            >
              <MenuItem value="all">All Items</MenuItem>
              <MenuItem value="open">Open Items</MenuItem>
              <MenuItem value="contract">Contract Items</MenuItem>
            </Select>
          </FormControl>
        </Box>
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
                <TableCell>City</TableCell>
                <TableCell>Brand</TableCell>
                <TableCell>Category</TableCell>
                <TableCell>Service Item</TableCell>
                <TableCell align="center">Access</TableCell>
                <TableCell align="center">Discount %</TableCell>
                <TableCell align="right">City Rate</TableCell>
                <TableCell align="right">Effective Price</TableCell>
                <TableCell align="right">Scheduled Rate</TableCell>
                {showDateCols && <TableCell align="center">Valid From</TableCell>}
                {showDateCols && <TableCell align="center">Valid To</TableCell>}
                <TableCell align="center">Actions</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {loading ? (
                <TableRow>
                  <TableCell colSpan={colSpan} align="center" sx={{ py: 4 }}>
                    <CircularProgress size={32} />
                    <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
                      Loading brand prices...
                    </Typography>
                  </TableCell>
                </TableRow>
              ) : filteredPrices.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={colSpan} align="center" sx={{ py: 4 }}>
                    <Typography variant="body2" color="text.secondary">
                      No brand prices found
                    </Typography>
                  </TableCell>
                </TableRow>
              ) : (
                filteredPrices
                  .slice(page * rowsPerPage, page * rowsPerPage + rowsPerPage)
                  .map((price, index) => (
                  <TableRow 
                    key={`${price.city_id}-${price.brand_id}-${price.category}-${price.service_item_id}-${index}`}
                    hover
                    sx={{ 
                      '&:nth-of-type(odd)': { bgcolor: 'grey.25' },
                      '&:hover': { bgcolor: 'primary.50' },
                      height: 32
                    }}
                  >
                    <TableCell sx={{ py: 0.5, px: 1, fontSize: '0.8rem' }}>{price.city_name}</TableCell>
                    <TableCell sx={{ py: 0.5, px: 1, fontSize: '0.8rem' }}>{price.brand_name}</TableCell>
                    <TableCell sx={{ py: 0.5, px: 1, fontSize: '0.8rem' }}>{price.category}</TableCell>
                    <TableCell sx={{ 
                      py: 0.5, px: 1, fontSize: '0.8rem',
                      color: price.qty_agmt_reqd ? 'primary.main' : 'text.primary',
                      fontWeight: price.qty_agmt_reqd ? 600 : 400
                    }}>
                      {price.service_name}
                      {price.qty_agmt_reqd && ' *'}
                    </TableCell>
                    <TableCell align="center" sx={{ py: 0.5, px: 1, fontSize: '0.8rem' }}>
                      {price.has_access ? (
                        <Box sx={{ color: 'success.main', fontWeight: 600 }}>✓</Box>
                      ) : (
                        <Box sx={{ color: 'error.main', fontWeight: 600 }}>✗</Box>
                      )}
                    </TableCell>
                    <TableCell align="center" sx={{ py: 0.5, px: 1, fontSize: '0.8rem' }}>
                      {price.discount_perc ? `${price.discount_perc}%` : '-'}
                    </TableCell>
                    <TableCell align="right" sx={{ py: 0.5, px: 1, fontSize: '0.8rem' }}>{formatCurrency(price.city_rate)}</TableCell>
                    <TableCell align="right" sx={{ py: 0.5, px: 1, fontSize: '0.8rem' }}>
                      {price.effective_price !== null ? formatCurrency(price.effective_price) : '-'}
                    </TableCell>
                    <TableCell align="right" sx={{ py: 0.5, px: 1, fontSize: '0.8rem' }}>
                      {price.future_discount_perc > 0 ? (
                        <Box>
                          <Box sx={{ fontSize: '0.75rem', color: 'primary.main', fontWeight: 600 }}>
                            {price.future_discount_perc}% from {formatDate(price.future_from_date)}
                          </Box>
                          <Box sx={{ fontSize: '0.8rem' }}>
                            {formatCurrency(price.city_rate * (1 - price.future_discount_perc / 100))}
                          </Box>
                        </Box>
                      ) : '-'}
                    </TableCell>
                    {showDateCols && (
                      <TableCell align="center" sx={{ py: 0.5, px: 1, fontSize: '0.8rem' }}>
                        {price.qty_agmt_reqd ? formatDate(price.contract_from || null) : '-'}
                      </TableCell>
                    )}
                    {showDateCols && (
                      <TableCell align="center" sx={{ py: 0.5, px: 1, fontSize: '0.8rem' }}>
                        {price.qty_agmt_reqd ? formatDate(price.contract_to || null) : '-'}
                      </TableCell>
                    )}
                    <TableCell align="center" sx={{ py: 0.5, px: 1 }}>
                      <Box display="flex" gap={0.5} justifyContent="center">
                        {price.qty_agmt_reqd ? (
                          // Contract-required items - check if contract exists
                          (price.contract_id && price.contract_id > 0) ? (
                            // Existing contract - show edit button
                            <Tooltip title="Edit Contract">
                              <IconButton 
                                size="small" 
                                color="primary" 
                                sx={{ p: 0.5 }}
                                onClick={() => handleEditContract(price)}
                              >
                                <EditIcon sx={{ fontSize: 16 }} />
                              </IconButton>
                            </Tooltip>
                          ) : (
                            // No contract - show activate button
                            <Tooltip title="Activate Contract">
                              <IconButton 
                                size="small" 
                                color="error"
                                sx={{ p: 0.5 }}
                                onClick={() => handleActivate(price)}
                              >
                                <ToggleOff sx={{ fontSize: 20, color: 'error.main' }} />
                              </IconButton>
                            </Tooltip>
                          )
                        ) : (
                          // Open access items - edit discount only (no contract data)
                          <Tooltip title="Edit Discount">
                            <IconButton 
                              size="small" 
                              color="primary" 
                              sx={{ p: 0.5 }}
                              onClick={() => handleEdit(price)}
                            >
                              <EditIcon sx={{ fontSize: 16 }} />
                            </IconButton>
                          </Tooltip>
                        )}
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
      )}

      <BrandPriceModal
        open={modalOpen}
        onClose={handleModalClose}
        onSubmit={handleModalSubmit}
        priceData={selectedPrice}
        mode={modalMode}
        submitLoading={submitLoading}
        successMessage={successMessage || undefined}
      />

      {/* Contract Activation Modal */}
      <ActivateContractModal
        open={activateModalOpen}
        serviceData={selectedPrice}
        onClose={() => setActivateModalOpen(false)}
        onSubmit={handleContractActivation}
        loading={loading}
        successMessage={successMessage || undefined}
        editMode={isEditMode}
        allowDiscountEdit={allowDiscountEdit}
        onDelete={handleContractDelete}
      />
    </Box>
  );
};

export default BrandPriceList;