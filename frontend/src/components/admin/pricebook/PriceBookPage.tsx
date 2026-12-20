import React, { useEffect, useState } from 'react';
import { Box, Tab, Tabs } from '@mui/material';
import { PageTitle } from './kit';
import CategoriesTab from './CategoriesTab';
import ItemsTab from './ItemsTab';
import RateCardTab from './RateCardTab';

const TABS: [string, string][] = [['items', 'Items'], ['rates', 'Rate Card'], ['categories', 'Categories']];

/** Admin › Price Book on contracting v2 (docs/contracting_model_v2.md §2): items, the rate card and the service categories.
 * API: backend/catalogue_api.py. The old bundles / resources / city rates / capacity tabs were retired 2026-12-20.
 * The tab is kept in the address: #admin-pricebook:rates. */
const PriceBookPage: React.FC = () => {
  const fromHash = window.location.hash.split(':')[1];
  const [tab, setTab] = useState(TABS.some(([k]) => k === fromHash) ? fromHash : 'items');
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
      <PageTitle title="Price Book" hint={<>What Cologic sells: <b>items</b> (main items and their add-ons, in four categories) and the
        standard price of each item per city on the <b>rate card</b>. Agreements and quotes are priced from these.</>} />
      <Tabs value={tab} onChange={(_, v) => pick(v)} sx={{ mb: 2 }}>
        {TABS.map(([k, l]) => <Tab key={k} value={k} label={l} />)}
      </Tabs>
      <Box>
        {tab === 'items' && <ItemsTab />}
        {tab === 'rates' && <RateCardTab />}
        {tab === 'categories' && <CategoriesTab />}
      </Box>
    </>
  );
};

export default PriceBookPage;
