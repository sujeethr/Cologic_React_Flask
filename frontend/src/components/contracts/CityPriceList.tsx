import React, { useState, useEffect } from 'react';
import {
  Box, Paper, Typography, Table, TableBody, TableCell, TableContainer,
  TableHead, TableRow, CircularProgress, Alert
} from '@mui/material';
import { CityPrice } from '../../types/contracts';
import apiService from '../../services/api';

const CityPriceList: React.FC = () => {
  const [cityPrices, setCityPrices] = useState<CityPrice[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchCityPrices();
  }, []);

  const fetchCityPrices = async () => {
    try {
      setLoading(true);
      const response: any = await apiService.get('/contracts/city-prices');
      setCityPrices(response.data || []);
      setError(null);
    } catch (err) {
      setError('Failed to fetch city prices');
      console.error('Error fetching city prices:', err);
    } finally {
      setLoading(false);
    }
  };

  const formatCurrency = (amount: number) => `$${amount.toLocaleString()}`;
  const formatDate = (dateString: string | null) => 
    dateString ? new Date(dateString).toLocaleDateString() : '-';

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
        City Price List ({cityPrices.length} entries)
      </Typography>
      
      <TableContainer component={Paper}>
        <Table>
          <TableHead>
            <TableRow>
              <TableCell>City</TableCell>
              <TableCell>Service Item</TableCell>
              <TableCell align="right">Rate</TableCell>
              <TableCell>From Date</TableCell>
              <TableCell>To Date</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {cityPrices.map((cityPrice) => (
              <TableRow key={cityPrice.id} hover>
                <TableCell>{cityPrice.city_name}</TableCell>
                <TableCell>{cityPrice.service_name}</TableCell>
                <TableCell align="right">{formatCurrency(cityPrice.rate)}</TableCell>
                <TableCell>{formatDate(cityPrice.from_date)}</TableCell>
                <TableCell>{formatDate(cityPrice.to_date)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
    </Box>
  );
};

export default CityPriceList;