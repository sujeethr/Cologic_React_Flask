import React, { useState } from 'react';
import {
  Container,
  Paper,
  Typography,
  Box,
  Button,
  ButtonGroup
} from '@mui/material';
import CityPriceList from './contracts/CityPriceList';
import BrandPriceList from './contracts/BrandPriceList';
import ContractsView from './contracts/ContractsView';

const ContractsDashboard: React.FC = () => {
  const [activeView, setActiveView] = useState<'city' | 'brand' | 'contracts'>('city');

  const renderContent = () => {
    switch (activeView) {
      case 'city':
        return <CityPriceList cityFilter={null} categoryFilter={null} />;
      case 'brand':
        return <BrandPriceList />;
      case 'contracts':
        return <ContractsView />;
      default:
        return <CityPriceList cityFilter={null} categoryFilter={null} />;
    }
  };

  return (
    <Container maxWidth="xl" sx={{ mt: 4, mb: 4 }}>
      {/* Header */}
      <Box mb={4}>
        <Typography variant="h4" component="h1" gutterBottom>
          Contract Management
        </Typography>
        <Typography variant="subtitle1" color="textSecondary">
          Manage pricing and contracts using existing inventory tables
        </Typography>
      </Box>

      {/* Navigation Tabs */}
      <Box mb={3}>
        <ButtonGroup variant="outlined" size="large">
          <Button
            variant={activeView === 'city' ? 'contained' : 'outlined'}
            onClick={() => setActiveView('city')}
          >
            City Price List
          </Button>
          <Button
            variant={activeView === 'brand' ? 'contained' : 'outlined'}
            onClick={() => setActiveView('brand')}
          >
            Brand Price List
          </Button>
          <Button
            variant={activeView === 'contracts' ? 'contained' : 'outlined'}
            onClick={() => setActiveView('contracts')}
          >
            Contracts
          </Button>
        </ButtonGroup>
      </Box>

      {/* Content */}
      <Paper sx={{ p: 3, minHeight: '600px' }}>
        {renderContent()}
      </Paper>
    </Container>
  );
};

export default ContractsDashboard;