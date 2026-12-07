import React, { useEffect, useState } from 'react';
import { Box, Tab, Tabs } from '@mui/material';
import { PageTitle } from './kit';
import CategoriesTab from './CategoriesTab';
import TransportTab from './TransportTab';
import WarehouseTab from './WarehouseTab';
import CityRatesTab from './CityRatesTab';
import PriceCheckTab from '../../contracts/PriceCheckTab';

const TABS: [string, string][] = [['categories', 'Categories'], ['transport', 'Transport'], ['warehouse', 'Warehouse'],
  ['rates', 'City Rates & Capacity'], ['check', 'Price Check']];

/** Admin › Price Book: the catalogue the agreements are built from (form tabs 3, 4, 5 and 12) plus the price calculator.
 * The tab is kept in the address: #admin-pricebook:transport. */
const PriceBookPage: React.FC = () => {
  const fromHash = window.location.hash.split(':')[1];
  const [tab, setTab] = useState(TABS.some(([k]) => k === fromHash) ? fromHash : 'transport');
  useEffect(() => {
    const onHash = () => { const k = window.location.hash.split(':')[1]; if (TABS.some(([t]) => t === k)) setTab(k); };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);
  const pick = (k: string) => {
    setTab(k);
    window.history.replaceState(null, '', '#admin-pricebook:' + k);
  };
  return (
    <>
      <PageTitle title="Price Book" hint={<>What Cologic sells: <b>bundles</b> built from components (service, duration, vehicle or measure,
        temperature), <b>add-ons</b>, and the standard <b>city rates</b>. Customer agreements take a bundle as it is or are built a-la-carte from
        the same components. Bundles are fixed once created.</>} />
      <Tabs value={tab} onChange={(_, v) => pick(v)} sx={{ mb: 2 }}>
        {TABS.map(([k, l]) => <Tab key={k} value={k} label={l} />)}
      </Tabs>
      <Box>
        {tab === 'categories' && <CategoriesTab />}
        {tab === 'transport' && <TransportTab />}
        {tab === 'warehouse' && <WarehouseTab />}
        {tab === 'rates' && <CityRatesTab />}
        {tab === 'check' && <PriceCheckTab />}
      </Box>
    </>
  );
};

export default PriceBookPage;
