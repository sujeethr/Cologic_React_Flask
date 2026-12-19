import React, { useMemo, useState } from 'react';
import {
  Alert, Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, IconButton, Stack, Switch, Tab, Tabs,
  TextField, Tooltip,
} from '@mui/material';
import { Visibility } from '@mui/icons-material';
import { AddRow, api, Col, EditTable, errMsg, Opt, PageTitle, Row, Section, tableSaver, useLoad, useNotice, useOptions } from './kit';

/** Admin › Customers & Vendors (contracting v2 masters, migration 037): one `parties` table for everyone we sell to (customers =
 * brands, party_id = live brand id) or buy from (vendors, party_id 100000 + n), plus their contacts. */
const TABS: [string, string][] = [['customers', 'Customers'], ['vendors', 'Vendors'], ['contacts', 'Contacts']];
const KIND: Opt[] = [['transporter', 'Transporter'], ['individual', 'Owner-driver'], ['own', 'Cologic (own)']];
const ROLES: Opt[] = [['accounts', 'Accounts'], ['operations', 'Operations'], ['owner', 'Owner'], ['sales', 'Sales'], ['other', 'Other']];

/** Saver for /fleet/vendors (vendor_id = party_id). */
function vendorSaver(setRows: (f: (rs: Row[]) => Row[]) => void, notify: (m: string, ok?: boolean) => void) {
  return async (row: Row, field: string, value: any) => {
    try {
      const fresh = await api<Row>('put', `/fleet/vendors/${row.vendor_id}`, { [field]: value });
      setRows((rs) => rs.map((r) => (r.vendor_id === row.vendor_id ? { ...r, ...fresh } : r)));
      notify('Saved', true);
    } catch (e) { notify(errMsg(e)); setRows((rs) => [...rs]); }
  };
}

const PartiesPage: React.FC = () => {
  const opts = useOptions();
  const customers = useLoad<Row[]>('/t/customers', []);
  const vendors = useLoad<Row[]>('/fleet/vendors', []);
  const contacts = useLoad<Row[]>('/t/contacts', []);
  const [notice, notify] = useNotice();
  const fromHash = window.location.hash.split(':')[1];
  const [tab, setTab] = useState(TABS.some(([k]) => k === fromHash) ? fromHash : 'customers');
  const pick = (k: string) => { setTab(k); window.history.replaceState(null, '', '#admin-customers:' + k); };
  const [q, setQ] = useState('');
  const [all, setAll] = useState(false);
  const has = (r: Row, fields: string[]) => !q || fields.map((f) => Array.isArray(r[f]) ? r[f].join(' ') : r[f] ?? '').join(' ')
    .toLowerCase().includes(q.toLowerCase());
  const cityOpts: Opt[] = opts.data.cities.map((c) => [c.city_id, c.city_name]);
  const partyName = useMemo(() => {
    const m: Record<number, string> = {};
    customers.data.forEach((c) => { m[c.party_id] = `${c.code ? c.code + ' ' : ''}${c.name}`; });
    vendors.data.forEach((v) => { m[v.vendor_id] = `${v.vendor_code} ${v.name}`; });
    return m;
  }, [customers.data, vendors.data]);
  const partyOpts: Opt[] = [
    ...customers.data.filter((c) => c.code && c.active).map((c): Opt => [c.party_id, `${c.code} ${c.name}`]),
    ...vendors.data.filter((v) => v.active).map((v): Opt => [v.vendor_id, `${v.vendor_code} ${v.name} (vendor)`]),
  ];
  const nContacts = (pid: number) => contacts.data.filter((c) => c.party_id === pid && c.is_active).length;

  // ---------------- customers
  const shownC = customers.data.filter((r) => (all || r.code) && has(r, ['code', 'name', 'legal_entity', 'gstin', 'pan', 'billing_accounts']));
  const cCols: Col[] = [
    { field: 'code', label: 'Code', width: 70, editable: (r) => !r.code, placeholder: 'BR##', tip: 'Customer code used by agreements and invoices. Set once.' },
    { field: 'name', label: 'Customer (brand)', width: 230 },
    { field: 'legal_entity', label: 'Legal entity', width: 200, tip: 'Name printed on our invoices' },
    { field: 'gstin', label: 'GSTIN', width: 160, tip: 'GSTIN on our invoices to this customer; its first two digits set the state' },
    { field: 'state_code', label: 'State', type: 'readonly', width: 50, tip: 'GST state code, from the GSTIN' },
    { field: 'pan', label: 'PAN', width: 110 },
    { field: 'city_id', label: 'City', type: 'select', options: cityOpts, blank: '', width: 110 },
    { field: 'payment_terms_days', label: 'Credit days', type: 'number', width: 70, align: 'right' },
    { field: 'credit_limit', label: 'Credit limit ₹', type: 'number', width: 100, align: 'right' },
    { field: 'tds_rate', label: 'TDS %', type: 'number', width: 60, align: 'right', tip: 'TDS this customer deducts from our invoices' },
    { field: 'billing_accounts', label: 'Billing accounts', type: 'list', width: 200, placeholder: 'comma separated',
      tip: 'Names this customer is billed under (one invoice per account), comma separated' },
    { field: 'contact_name', label: 'Contact', width: 130 },
    { field: 'phone', label: 'Phone', width: 110 },
    { field: 'contacts', label: 'Contacts', width: 70, align: 'right', render: (r) => nContacts(r.party_id) || '—' },
    { field: 'gstno', label: 'GST no. (live)', width: 150 },
    { field: 'active', label: 'Active', type: 'bool', width: 55 },
  ];

  // ---------------- vendors
  const shownV = vendors.data.filter((r) => (all || r.active) && has(r, ['vendor_code', 'name', 'contact_name', 'phone', 'gstin', 'pan']));
  const vCols: Col[] = [
    { field: 'vendor_code', label: 'Code', type: 'readonly', width: 60 },
    { field: 'name', label: 'Name', width: 200 },
    { field: 'kind', label: 'Kind', type: 'select', options: KIND, width: 130 },
    { field: 'registered', label: 'GST registered', type: 'bool', width: 70 },
    { field: 'gstin', label: 'GSTIN', width: 150, editable: (r) => r.registered },
    { field: 'state_code', label: 'State', type: 'readonly', width: 50 },
    { field: 'pan', label: 'PAN', width: 110, tip: 'Needed for TDS on payments' },
    { field: 'contact_name', label: 'Contact', width: 130 },
    { field: 'phone', label: 'Phone', width: 115 },
    { field: 'city_id', label: 'City', type: 'select', options: cityOpts, blank: '', width: 110 },
    { field: 'payment_terms_days', label: 'Credit days', type: 'number', width: 70, align: 'right' },
    { field: 'tds_rate', label: 'TDS %', type: 'number', width: 60, align: 'right', tip: 'TDS we deduct from this vendor\'s bills' },
    { field: 'gps_portal', label: 'GPS portal', width: 150 },
    { field: 'gps_login', label: 'GPS login', width: 120 },
    { field: 'has_gps_password', label: 'GPS password', width: 120, render: (r) => <GpsPassword row={r} notify={notify} onSaved={vendors.reload} /> },
    { field: 'trucks', label: 'Trucks', type: 'readonly', width: 55, align: 'right' },
    { field: 'active', label: 'Active', type: 'bool', width: 55 },
  ];

  // ---------------- contacts
  const shownK = contacts.data.filter((r) => (all || r.is_active) && (!q || [partyName[r.party_id], r.name, r.role, r.phone, r.email]
    .join(' ').toLowerCase().includes(q.toLowerCase())));
  const kCols: Col[] = [
    { field: 'party_id', label: 'Customer / vendor', width: 240, render: (r) => partyName[r.party_id] || r.party_id },
    { field: 'name', label: 'Name', width: 180 },
    { field: 'role', label: 'Role', type: 'select', options: ROLES, blank: '', width: 120 },
    { field: 'phone', label: 'Phone', width: 130 },
    { field: 'email', label: 'Email', width: 220 },
    { field: 'receives_invoices', label: 'Gets invoices', type: 'bool', width: 80, tip: 'Invoices are mailed to these contacts' },
    { field: 'is_active', label: 'Active', type: 'bool', width: 55 },
  ];

  const add = (path: string, reload: () => void, what: (r: Row) => string) => async (v: Row) => {
    try { const r = await api<Row>('post', path, v); notify(`Added ${what(r)}`, true); reload(); } catch (e) { notify(errMsg(e)); throw e; }
  };
  const error = opts.error || customers.error || vendors.error || contacts.error;

  return (
    <>
      <PageTitle title="Customers & Vendors" hint={<>Everyone Cologic sells to (<b>customers</b>, the brands) or buys from (<b>vendors</b>: truck
        owners and transporters). Agreements, usage, invoices and payments point at these. {customers.data.filter((r) => r.code).length} customers
        with a BR code, {vendors.data.filter((r) => r.active).length} active vendors.</>} />
      {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
      <Tabs value={tab} onChange={(_, v) => pick(v)} sx={{ mb: 2 }}>
        {TABS.map(([k, l]) => <Tab key={k} value={k} label={l} />)}
      </Tabs>
      <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 2 }}>
        <TextField size="small" placeholder="Search name, code, GSTIN, PAN, phone" value={q} onChange={(e) => setQ(e.target.value)} sx={{ width: 300 }} />
        <FormControlLabel control={<Switch size="small" checked={all} onChange={(e) => setAll(e.target.checked)} />}
          label={tab === 'customers' ? 'Also brands without a code' : 'Show inactive'} />
      </Stack>

      {tab === 'customers' && (
        <Section title={`Customers (${shownC.length})`} hint="Brands are matched to uploaded invoices by name and items; a new one gets the next BR code and brand id.">
          <EditTable cols={cCols} rows={shownC} rowKey="party_id" onSave={tableSaver('customers', 'party_id', customers.setData, notify)}
            dim={(r) => !r.active} maxHeight={620} />
          <AddRow cols={[{ field: 'name', label: 'Customer name', width: 240 }, { field: 'legal_entity', label: 'Legal entity', width: 220 },
            { field: 'gstin', label: 'GSTIN', width: 170 }, { field: 'city_id', label: 'City', type: 'select', options: cityOpts, width: 120 }]}
            required={['name']} onAdd={add('/t/customers', customers.reload, (r) => `${r.code} ${r.name}`)} label="+ Add a customer" />
        </Section>
      )}

      {tab === 'vendors' && (
        <Section title={`Vendors (${shownV.length})`}
          hint="Who owns or supplies a truck. Owner-drivers are often not GST registered; PAN matters for TDS on payments.">
          <EditTable cols={vCols} rows={shownV} rowKey="vendor_id" maxHeight={620} dim={(r) => !r.active} onSave={vendorSaver(vendors.setData, notify)} />
          <AddRow label="+ Add a vendor" required={['name', 'kind']} initial={{ kind: 'transporter', registered: true }}
            cols={[{ field: 'name', label: 'Name', width: 220 }, { field: 'kind', label: 'Kind', type: 'select', options: KIND, width: 140 },
              { field: 'phone', label: 'Phone', width: 130 }, { field: 'pan', label: 'PAN', width: 120 },
              { field: 'city_id', label: 'City', type: 'select', options: cityOpts, width: 120 }]}
            onAdd={add('/fleet/vendors', vendors.reload, (r) => `${r.vendor_code} ${r.name}`)} />
        </Section>
      )}

      {tab === 'contacts' && (
        <Section title={`Contacts (${shownK.length})`} hint="People at a customer or vendor. Later, a contact can be given a login to see their own charges.">
          <EditTable cols={kCols} rows={shownK} rowKey="contact_id" onSave={tableSaver('contacts', 'contact_id', contacts.setData, notify)}
            dim={(r) => !r.is_active} maxHeight={620} />
          <AddRow cols={[{ field: 'party_id', label: 'Customer / vendor', type: 'select', options: partyOpts, width: 260 },
            { field: 'name', label: 'Name', width: 180 }, { field: 'role', label: 'Role', type: 'select', options: ROLES, width: 120 },
            { field: 'phone', label: 'Phone', width: 130 }, { field: 'email', label: 'Email', width: 200 }]}
            required={['party_id', 'name']} onAdd={add('/t/contacts', contacts.reload, (r) => r.name)} label="+ Add a contact" />
        </Section>
      )}
      {notice}
    </>
  );
};

/** Set / show a vendor's GPS portal password (stored encrypted on the server, in vendor_gps_accounts). */
const GpsPassword: React.FC<{ row: Row; notify: (m: string, ok?: boolean) => void; onSaved: () => void }> = ({ row, notify, onSaved }) => {
  const [shown, setShown] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [pw, setPw] = useState('');
  const save = async () => {
    try {
      await api('put', `/fleet/vendors/${row.vendor_id}/gps-password`, { password: pw });
      notify(pw ? 'GPS password saved' : 'GPS password removed', true); setEditing(false); setPw(''); setShown(null); onSaved();
    } catch (e) { notify(errMsg(e)); }
  };
  const show = async () => {
    try { setShown((await api<Row>('get', `/fleet/vendors/${row.vendor_id}/gps-password`)).password); } catch (e) { notify(errMsg(e)); }
  };
  return (
    <Box sx={{ display: 'flex', alignItems: 'center', gap: 0.5 }}>
      {row.has_gps_password ? (shown ? <code>{shown}</code> : <>••••
        <Tooltip title="Show"><IconButton size="small" onClick={show}><Visibility fontSize="inherit" /></IconButton></Tooltip></>) : null}
      <Button size="small" onClick={() => setEditing(true)} sx={{ minWidth: 0 }}>{row.has_gps_password ? 'Change' : 'Set'}</Button>
      {editing && (
        <Dialog open onClose={() => setEditing(false)}>
          <DialogTitle>GPS portal password · {row.name}</DialogTitle>
          <DialogContent>
            <TextField autoFocus type="password" size="small" label="Password" value={pw} onChange={(e) => setPw(e.target.value)}
              helperText="Stored encrypted. Leave empty and save to remove it." sx={{ mt: 1, width: 320 }} />
          </DialogContent>
          <DialogActions><Button onClick={() => setEditing(false)}>Cancel</Button><Button variant="contained" onClick={save}>Save</Button></DialogActions>
        </Dialog>
      )}
    </Box>
  );
};

export default PartiesPage;
