import React, { useState, useEffect } from 'react';
import {
  Box, Paper, Typography, Table, TableBody, TableCell, TableContainer,
  TableHead, TableRow, CircularProgress, Alert, Chip
} from '@mui/material';
import { BrandPrice } from '../../types/contracts';
import apiService from '../../services/api';

const BrandPriceList: React.FC = () => {
  const [brandPrices, setBrandPrices] = useState<BrandPrice[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchBrandPrices();
  }, []);

  const fetchBrandPrices = async () => {
    try {
      setLoading(true);
      const response: any = await apiService.get('/contracts/brand-prices');
      setBrandPrices(response.data || []);
      setError(null);
    } catch (err) {
      setError('Failed to fetch brand prices');
      console.error('Error fetching brand prices:', err);
    } finally {
      setLoading(false);
    }
  };

  const formatDate = (dateString: string | null) => 
    dateString ? new Date(dateString).toLocaleDateString() : '-';

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'active': return 'success';
      case 'pending': return 'warning';
      case 'expired': return 'error';
      default: return 'default';
    }
  };

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" p={4}>
        <CircularProgress />
      </Box>
    );
  }

  if (error) {
    return <Alert severity="error">{error}</Alert>;
  }

  return (
    <Box>
      <Typography variant="h6" gutterBottom>
        Brand Price List ({brandPrices.length} entries)
      </Typography>
      
      <TableContainer component={Paper}>
        <Table>
          <TableHead>
            <TableRow>
              <TableCell>Brand</TableCell>
              <TableCell>Service Item</TableCell>
              <TableCell align="right">Discount %</TableCell>
              <TableCell>From Date</TableCell>
              <TableCell>To Date</TableCell>
              <TableCell>Status</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {brandPrices.map((brandPrice) => (
              <TableRow key={brandPrice.id} hover>
                <TableCell>{brandPrice.brand_name}</TableCell>
                <TableCell>{brandPrice.service_name}</TableCell>
                <TableCell align="right">{brandPrice.discount_perc}%</TableCell>
                <TableCell>{formatDate(brandPrice.from_date)}</TableCell>
                <TableCell>{formatDate(brandPrice.to_date)}</TableCell>
                <TableCell>
                  <Chip 
                    label={brandPrice.approval_status} 
                    color={getStatusColor(brandPrice.approval_status) as any}
                    size="small"
                  />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
    </Box>
  );
};

export default BrandPriceList;