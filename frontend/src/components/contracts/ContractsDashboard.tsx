import React, { useState } from 'react';
import { Box, Tab, Tabs } from '@mui/material';
import ServiceCategoriesList from './ServiceCategoriesList';
import ItemsTab from './ItemsTab';
import CityRatesTab from './CityRatesTab';
import RateContractsTab from './RateContractsTab';
import ContractsTab from './ContractsTab';
import PriceCheckTab from './PriceCheckTab';

/**
 * Contract Management — the price book:
 *   Items (what we sell, how each is priced) → City Rates (standard rate per city)
 *   → Rate Contracts (brand discount on ad-hoc items) → Contracts (what we bill monthly).
 */
const ContractsDashboard: React.FC = () => {
  const [activeTab, setActiveTab] = useState(1);

  return (
    <Box sx={{ p: 2 }}>
      <Tabs value={activeTab} onChange={(_, v) => setActiveTab(v)} sx={{ mb: 2 }}>
        <Tab label="Categories" />
        <Tab label="Items" />
        <Tab label="City Rates" />
        <Tab label="Rate Contracts" />
        <Tab label="Contracts" />
        <Tab label="Price Check" />
      </Tabs>
      {activeTab === 0 && <ServiceCategoriesList />}
      {activeTab === 1 && <ItemsTab />}
      {activeTab === 2 && <CityRatesTab />}
      {activeTab === 3 && <RateContractsTab />}
      {activeTab === 4 && <ContractsTab />}
      {activeTab === 5 && <PriceCheckTab />}
    </Box>
  );
};

export default ContractsDashboard;
