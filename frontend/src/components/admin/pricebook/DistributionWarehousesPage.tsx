import React, { useState } from 'react';
import { Alert, Chip, FormControlLabel, MenuItem, Stack, Switch, TextField, Tooltip, Typography } from '@mui/material';
import { AddRow, api, Col, EditTable, errMsg, Opt, PageTitle, Row, Section, tableSaver, useLoad, useNotice, useOptions } from './kit';

const fromLive = (r: Row) => !r.colo_created;
const source = (r: Row) => r.colo_created
  ? <Chip size="small" color="primary" variant="outlined" label="CoLo" />
  : <Tooltip title="Comes from live: name, customer and city are kept in step with live; it is active only once used (a pickup into our warehouses). Address and coordinates are CoLo's own.">
    <Chip size="small" variant="outlined" label="live" /></Tooltip>;

/** Admin › Distribution – Warehouses: customers' (partner) warehouses, the origin of primary orders, and the vehicle-type
 * warehouses live uses for stock on a vehicle. Cologic's own warehouses are on Cities & Warehouses. */
const DistributionWarehousesPage: React.FC = () => {
  const opts = useOptions();
  const o = opts.data;
  const partner = useLoad<Row[]>('/t/partner_warehouses', []);
  const vehicle = useLoad<Row[]>('/t/vehicle_warehouses', []);
  const [notice, notify] = useNotice();
  const [q, setQ] = useState('');
  const [city, setCity] = useState('');
  const [inactive, setInactive] = useState(false);

  const cityOpts: Opt[] = o.cities.map((c) => [c.city_id, c.city_name]);
  const brandOpts: Opt[] = o.brands.map((b) => [b.brand_id, b.customer_code ? `${b.customer_code} ${b.brand_name}` : b.brand_name]);
  const match = (r: Row) => (inactive || r.active) && (!city || String(r.warehouse_parent_city_id) === city)
    && (!q || [r.warehouse_name, r.brand_name, r.customer_code, r.address].join(' ').toLowerCase().includes(q.toLowerCase()));
  const shownP = partner.data.filter(match);
  const shownV = vehicle.data.filter(match);
  const noCoords = partner.data.filter((r) => r.active && (r.primary_orders > 0) && (r.latitude == null || r.longitude == null)).length;

  const add = (table: string, reload: () => void) => async (v: Row) => {
    try { await api('post', `/t/${table}`, v); notify('Added', true); reload(); } catch (e) { notify(errMsg(e)); throw e; }
  };
  const usage = (r: Row) => r.primary_orders
    ? <Tooltip title={`Last primary order ${r.last_primary || '—'}`}><span>{r.primary_orders}</span></Tooltip> : '—';

  const pCols: Col[] = [
    { field: 'warehouse_id', label: 'ID', type: 'readonly', width: 55 },
    { field: 'warehouse_name', label: 'Warehouse', width: 210, editable: (r) => !fromLive(r) },
    { field: 'brand_id', label: 'Customer / brand', type: 'select', options: brandOpts, width: 220, editable: (r) => !fromLive(r) },
    { field: 'warehouse_parent_city_id', label: 'City', type: 'select', options: cityOpts, width: 120, editable: (r) => !fromLive(r) },
    { field: 'address', label: 'Address', width: 260, placeholder: 'Pickup address' },
    { field: 'latitude', label: 'Latitude', type: 'number', width: 105 },
    { field: 'longitude', label: 'Longitude', type: 'number', width: 105 },
    { field: 'primary_orders', label: 'Primary orders', render: usage, width: 90, align: 'right' },
    { field: 'stock_rows', label: 'Stock lines', render: (r) => r.stock_rows || '—', width: 75, align: 'right' },
    { field: 'source', label: 'Source', render: source, width: 70 },
    { field: 'active', label: 'Active', type: 'bool', width: 55, editable: (r) => !fromLive(r) },
  ];
  const vCols: Col[] = [
    { field: 'warehouse_id', label: 'ID', type: 'readonly', width: 55 },
    { field: 'warehouse_name', label: 'Vehicle stock location', width: 210, editable: (r) => !fromLive(r) },
    { field: 'warehouse_parent_city_id', label: 'City', type: 'select', options: cityOpts, width: 120, editable: (r) => !fromLive(r) },
    { field: 'stock_rows', label: 'Stock lines', render: (r) => r.stock_rows || '—', width: 80, align: 'right' },
    { field: 'warehouse_orders', label: 'Warehouse orders', render: (r) => r.warehouse_orders || '—', width: 100, align: 'right' },
    { field: 'source', label: 'Source', render: source, width: 70 },
    { field: 'active', label: 'Active', type: 'bool', width: 55 },
  ];

  return (
    <>
      <PageTitle title="Distribution – Warehouses" hint={<>Customers' warehouses (where primary orders are picked up) and the vehicle stock locations.
        Cologic's own warehouses are on <b>Cities & Warehouses</b>; stores on <b>Distribution – Stores</b>.</>} />
      {(opts.error || partner.error || vehicle.error) && <Alert severity="error" sx={{ mb: 2 }}>{opts.error || partner.error || vehicle.error}</Alert>}
      <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 2 }}>
        <TextField size="small" placeholder="Search warehouse, customer, address" value={q} onChange={(e) => setQ(e.target.value)} sx={{ width: 280 }} />
        <TextField select size="small" value={city} onChange={(e) => setCity(e.target.value)} sx={{ width: 160 }} SelectProps={{ displayEmpty: true }}>
          <MenuItem value=""><em>All cities</em></MenuItem>
          {o.cities.map((c) => <MenuItem key={c.city_id} value={String(c.city_id)}>{c.city_name}</MenuItem>)}
        </TextField>
        <FormControlLabel control={<Switch size="small" checked={inactive} onChange={(e) => setInactive(e.target.checked)} />} label="Show idle / inactive" />
      </Stack>

      <Section title={`Customer warehouses (${partner.data.filter((r) => r.active).length} in use)`} hint={<>Only warehouses Cologic has picked up
        from into our warehouses (or delivered to intercity) are needed. Live creates one per brand per city; the unused ones stay idle
        (hidden) and become active with their first pickup. Add one here only for a pickup or an intercity delivery.
        {noCoords > 0 && <Chip size="small" color="warning" variant="outlined" sx={{ ml: 1 }} label={`${noCoords} used ones without coordinates`} />}</>}>
        <EditTable cols={pCols} rows={shownP} rowKey="warehouse_id" onSave={tableSaver('partner_warehouses', 'warehouse_id', partner.setData, notify)}
          dim={(r) => !r.active} maxHeight={560} />
        <AddRow label="+ Add a customer warehouse (for a pickup or an intercity delivery)" required={['warehouse_name', 'brand_id', 'warehouse_parent_city_id']}
          cols={[{ field: 'warehouse_name', label: 'Warehouse', width: 220, placeholder: 'Brand-WH-City' },
            { field: 'brand_id', label: 'Customer / brand', type: 'select', options: brandOpts, width: 230 },
            { field: 'warehouse_parent_city_id', label: 'City', type: 'select', options: cityOpts, width: 140 },
            { field: 'address', label: 'Address', width: 260 }]}
          onAdd={add('partner_warehouses', partner.reload)} />
      </Section>

      <Section title={`Vehicle stock locations (${vehicle.data.filter((r) => r.active).length} active)`}
        hint="Live keeps the stock loaded on a vehicle in a warehouse of type vehicle. Inactive ones are kept but hidden.">
        <EditTable cols={vCols} rows={shownV} rowKey="warehouse_id" onSave={tableSaver('vehicle_warehouses', 'warehouse_id', vehicle.setData, notify)}
          dim={(r) => !r.active} />
        <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>
          New ones from CoLo keep their ids even if live later creates a warehouse with the same id (sync rule ETL03).
        </Typography>
      </Section>
      {notice}
    </>
  );
};

export default DistributionWarehousesPage;
