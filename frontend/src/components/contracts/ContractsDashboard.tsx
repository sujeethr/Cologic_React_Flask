import React, { useState } from 'react';
import { Box, Typography, Tabs, Tab } from '@mui/material';
import CityPriceList from './CityPriceList';
import BrandPriceList from './BrandPriceList';
import ContractsView from './ContractsView';

const ContractsDashboard: React.FC = () => {
  const [activeTab, setActiveTab] = useState(0);

  const handleTabChange = (event: React.SyntheticEvent, newValue: number) => {
    setActiveTab(newValue);
  };

  return (
    <Box sx={{ p: 3 }}>
      <Typography variant="h4" component="h1" gutterBottom>
        Contract Management
      </Typography>
      <Typography variant="subtitle1" color="text.secondary" sx={{ mb: 3 }}>
        Manage pricing and contracts using existing inventory tables
      </Typography>

      <Tabs value={activeTab} onChange={handleTabChange} sx={{ mb: 3 }}>
        <Tab label="City Price List" />
        <Tab label="Brand Price List" />
        <Tab label="Contracts" />
      </Tabs>

      {activeTab === 0 && <CityPriceList />}
      {activeTab === 1 && <BrandPriceList />}
      {activeTab === 2 && <ContractsView />}
    </Box>
  );
};

export default ContractsDashboard;