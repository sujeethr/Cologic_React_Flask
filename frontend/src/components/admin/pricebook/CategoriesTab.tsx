import React from 'react';
import { Alert } from '@mui/material';
import { Col, EditTable, errMsg, Row, Section, useNotice } from './kit';
import { cat, useCat } from './ItemsTab';

/** Price Book › Categories: the four service categories of contracting v2 (inventory.service_categories). */
const CategoriesTab: React.FC = () => {
  const list = useCat<Row[]>('/categories', []);
  const [notice, notify] = useNotice();
  const cols: Col[] = [
    { field: 'category_code', label: 'Code', type: 'readonly', width: 70 },
    { field: 'name', label: 'Category', width: 260 },
    { field: 'has_modes', label: 'Contract / adhoc', type: 'bool', width: 120, tip: 'Sold both on contracts and adhoc (Transport, Warehousing)' },
    { field: 'rank', label: 'Order', type: 'number', width: 70 },
    { field: 'items', label: 'Items', type: 'readonly', width: 60 },
    { field: 'is_active', label: 'Active', type: 'bool', width: 60 },
  ];
  const save = async (row: Row, field: string, value: any) => {
    try {
      const fresh = await cat<Row>('put', `/categories/${row.category_code}`, { [field]: value });
      list.setData((rs) => rs.map((r) => (r.category_code === row.category_code ? { ...r, ...fresh } : r)));
      notify('Saved', true);
    } catch (e) { notify(errMsg(e)); list.setData((rs) => [...rs]); }
  };
  return (
    <Section title="Categories" hint={<><b>T</b> Transport and <b>WH</b> Warehousing are sold on contracts or adhoc; <b>C</b> Consumables and
      <b> TR</b> Train are sold as used. Every item belongs to one category.</>}>
      {list.error && <Alert severity="error">{list.error}</Alert>}
      <EditTable cols={cols} rows={list.data} rowKey="category_code" onSave={save} dim={(r) => !r.is_active} />
      {notice}
    </Section>
  );
};

export default CategoriesTab;
