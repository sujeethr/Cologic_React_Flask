import React, { useMemo, useState } from 'react';
import { Alert, FormControlLabel, Switch, TextField } from '@mui/material';
import { AddRow, api, Col, EditTable, errMsg, PageTitle, Row, Section, tableSaver, useLoad, useNotice } from './kit';

/** Form tab 2 · Customers = brands with billing details (customer code, billing GSTIN, billing accounts). Replaces Admin › Brands. */
const CustomersPage: React.FC = () => {
  const list = useLoad<Row[]>('/t/customers', []);
  const [notice, notify] = useNotice();
  const [all, setAll] = useState(false);
  const [q, setQ] = useState('');
  const shown = useMemo(() => list.data.filter((r) => (all || r.customer_code) &&
    (!q || [r.customer_code, r.brand_name, r.legal_entity, r.billing_gstin, (r.billing_accounts || []).join(' ')].join(' ').toLowerCase().includes(q.toLowerCase()))),
  [list.data, all, q]);
  const nCust = list.data.filter((r) => r.customer_code).length;

  const cols: Col[] = [
    { field: 'customer_code', label: 'Code', width: 80, editable: (r) => !r.customer_code, placeholder: 'C##',
      tip: 'Customer code used by agreements and invoices. Set once.' },
    { field: 'brand_name', label: 'Customer (brand)', width: 260 },
    { field: 'legal_entity', label: 'Legal entity', width: 200 },
    { field: 'billing_gstin', label: 'Billing GSTIN', width: 170, tip: 'GSTIN printed on our invoices to this customer' },
    { field: 'billing_accounts', label: 'Billing accounts', type: 'list', width: 260, placeholder: 'comma separated',
      tip: 'Names this customer is billed under (one invoice per account), comma separated' },
    { field: 'gstno', label: 'GST no. (live)', width: 160 },
    { field: 'active', label: 'Active', type: 'bool', width: 60 },
  ];

  const add = async (v: Row) => {
    try {
      const r = await api<Row>('post', '/t/customers', v);
      notify(`Added ${r.customer_code} ${r.brand_name}`, true);
      list.reload();
    } catch (e) {
      notify(errMsg(e));
      throw e;
    }
  };

  return (
    <>
      <PageTitle title="Customers" hint={<>{nCust} customers (brands with a customer code) of {list.data.length} brands. Customers are matched to
        uploaded invoices by name and items; new ones get the next code and brand id.</>} />
      {list.error && <Alert severity="error" sx={{ mb: 2 }}>{list.error}</Alert>}
      <Section title="Customers" action={<>
        <TextField size="small" placeholder="Search code, name, GSTIN, account" value={q} onChange={(e) => setQ(e.target.value)} sx={{ width: 280, mr: 2 }} />
        <FormControlLabel control={<Switch size="small" checked={all} onChange={(e) => setAll(e.target.checked)} />} label="Also brands without a code" />
      </>}>
        <EditTable cols={cols} rows={shown} rowKey="brand_id" onSave={tableSaver('customers', 'brand_id', list.setData, notify)}
          dim={(r) => !r.active} maxHeight={640} />
        <AddRow cols={[{ field: 'brand_name', label: 'Customer name', width: 260 }, { field: 'legal_entity', label: 'Legal entity', width: 200 },
          { field: 'billing_gstin', label: 'Billing GSTIN', width: 170 }]} required={['brand_name']} onAdd={add} label="+ Add a customer" />
      </Section>
      {notice}
    </>
  );
};

export default CustomersPage;
