import React, { useState, useEffect } from 'react';
import {
  Box, Paper, Typography, Table, TableBody, TableCell, TableContainer,
  TableHead, TableRow, CircularProgress, Alert, Chip
} from '@mui/material';
import { Contract } from '../../types/contracts';
import apiService from '../../services/api';

const ContractsView: React.FC = () => {
  const [contracts, setContracts] = useState<Contract[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchContracts();
  }, []);

  const fetchContracts = async () => {
    try {
      setLoading(true);
      const response: any = await apiService.get('/contracts/contracts');
      setContracts(response.data || []);
      setError(null);
    } catch (err) {
      setError('Failed to fetch contracts');
      console.error('Error fetching contracts:', err);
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
        Active Contracts ({contracts.length} entries)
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
              <TableCell>Contract Ref</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {contracts.map((contract) => (
              <TableRow key={contract.id} hover>
                <TableCell>{contract.brand_name}</TableCell>
                <TableCell>{contract.service_name}</TableCell>
                <TableCell align="right">{contract.discount_perc}%</TableCell>
                <TableCell>{formatDate(contract.from_date)}</TableCell>
                <TableCell>{formatDate(contract.to_date)}</TableCell>
                <TableCell>
                  <Chip 
                    label={contract.approval_status} 
                    color={getStatusColor(contract.approval_status) as any}
                    size="small"
                  />
                </TableCell>
                <TableCell>{contract.contract_reference || '-'}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
    </Box>
  );
};

export default ContractsView;