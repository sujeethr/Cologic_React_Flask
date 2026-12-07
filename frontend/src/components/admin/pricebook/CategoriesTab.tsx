import React from 'react';
import { Alert } from '@mui/material';
import { AddRow, api, Col, EditTable, errMsg, Row, Section, tableSaver, useLoad, useNotice } from './kit';

/** Form tab 3 · Categories. Replaces the old Contract Management "Categories" tab. */
const CategoriesTab: React.FC = () => {
  const list = useLoad<Row[]>('/t/categories', []);
  const [notice, notify] = useNotice();
  const cols: Col[] = [
    { field: 'code', label: 'Code', width: 90, editable: (r) => !r.code, placeholder: 'code' },
    { field: 'service_cat_name', label: 'Category', width: 260 },
    { field: 'description', label: 'Note', width: 420 },
    { field: 'is_active', label: 'Active', type: 'bool', width: 60 },
  ];
  return (
    <Section title="Categories" hint={<>Two categories are priced: <b>T</b> Transportation and <b>WH</b> Warehousing (storage and its add-ons:
      inward / outward, picking, inventory management on monthly storage). Inventory management and reimbursements are add-ons, not
      categories: the old categories without a code stay only for past order charges.</>}>
      {list.error && <Alert severity="error">{list.error}</Alert>}
      <EditTable cols={cols} rows={list.data} rowKey="service_cat_id" onSave={tableSaver('categories', 'service_cat_id', list.setData, notify)}
        dim={(r) => !r.is_active || !r.code} />
      <AddRow cols={[{ field: 'code', label: 'Code', width: 90 }, { field: 'service_cat_name', label: 'Category', width: 260 }]}
        required={['code', 'service_cat_name']} label="+ Add a category"
        onAdd={async (v) => { try { await api('post', '/t/categories', v); notify('Added', true); list.reload(); } catch (e) { notify(errMsg(e)); throw e; } }} />
      {notice}
    </Section>
  );
};

export default CategoriesTab;
