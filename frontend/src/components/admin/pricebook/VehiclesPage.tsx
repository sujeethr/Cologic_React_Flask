import React, { useMemo, useState } from 'react';
import {
  Alert, Autocomplete, Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, IconButton, MenuItem,
  Stack, Switch, Tab, Table, TableBody, TableCell, TableHead, TableRow, Tabs, TextField, Tooltip, Typography,
} from '@mui/material';
import { History, SwapHoriz, LinkOff, Visibility } from '@mui/icons-material';
import { AddRow, api, Col, EditTable, errMsg, lookupOpts, Opt, PageTitle, Row, Section, useLoad, useNotice, useOptions } from './kit';
import VehiclePicker from './VehiclePicker';

const USE: Opt[] = [['dedicated', 'Dedicated'], ['pool', 'Pool (own, shared)'], ['ad-hoc', 'Ad-hoc hire']];
const KIND: Opt[] = [['transporter', 'Transporter'], ['individual', 'Owner-driver'], ['own', 'Cologic (own)']];
const today = () => new Date().toISOString().slice(0, 10);
const TABS: [string, string][] = [['vehicles', 'Vehicles'], ['trucks', 'Trucks (registrations)'], ['vendors', 'Vendors']];

/** Saver for the /fleet routes (path built per row); keeps listed extras on the row. */
function saver(path: (r: Row) => string, key: string, setRows: (f: (rs: Row[]) => Row[]) => void, notify: (m: string, ok?: boolean) => void) {
  return async (row: Row, field: string, value: any) => {
    try {
      const fresh = await api<Row>('put', path(row), { [field]: value });
      setRows((rs) => rs.map((r) => (r[key] === row[key] ? { ...r, ...fresh } : r)));
      notify('Saved', true);
    } catch (e) { notify(errMsg(e)); setRows((rs) => [...rs]); }
  };
}

/** Admin › Vehicles (docs/vehicle_schema.md): vehicle IDs with a name the team uses, the trucks (registrations) on them over
 * time, and the vendors who own or supply them. Trips and contracts point at the vehicle ID; swapping the truck keeps history. */
const VehiclesPage: React.FC = () => {
  const opts = useOptions();
  const o = opts.data;
  const veh = useLoad<Row[]>('/fleet/vehicles', []);
  const trucks = useLoad<Row[]>('/fleet/registrations', []);
  const vendors = useLoad<Row[]>('/fleet/vendors', []);
  const agrT = useLoad<Row[]>('/agreements/transport', []);
  const [notice, notify] = useNotice();
  const fromHash = window.location.hash.split(':')[1];
  const [tab, setTab] = useState(TABS.some(([k]) => k === fromHash) ? fromHash : 'vehicles');
  const [q, setQ] = useState('');
  const [inactive, setInactive] = useState(false);
  const [swapFor, setSwapFor] = useState<Row | null>(null);
  const [histFor, setHistFor] = useState<Row | null>(null);
  const [releaseFor, setReleaseFor] = useState<Row | null>(null);
  const [hireOpen, setHireOpen] = useState(false);
  const [picked, setPicked] = useState<string | null>(null);

  const pick = (k: string) => { setTab(k); window.history.replaceState(null, '', '#admin-vehicles:' + k); };
  const reloadAll = () => { veh.reload(); trucks.reload(); };
  const cityOpts: Opt[] = o.cities.map((c) => [c.city_id, c.city_name]);
  // Cologic warehouses a vehicle works from (its city follows the warehouse)
  const whOpts: Opt[] = o.warehouses.map((w) => [w.warehouse_id, w.city_name && !w.warehouse_name.toLowerCase().includes(w.city_name.toLowerCase())
    ? `${w.warehouse_name} · ${w.city_name}` : w.warehouse_name]);
  const brandOpts: Opt[] = o.brands.map((b) => [b.brand_id, b.customer_code ? `${b.customer_code} ${b.brand_name}` : b.brand_name]);
  const sizeOpts: Opt[] = o.transport_resources.map((x) => [x.code, x.name]);
  const tempOpts = lookupOpts(o, 'temperature');
  const vendorOpts: Opt[] = vendors.data.filter((v) => v.active).map((v) => [v.vendor_id, `${v.vendor_code} ${v.name}`]);
  const lines = useMemo(() => agrT.data.flatMap((h) => (h.lines as Row[]).filter((l) => l.line_type !== 'addon' && l.is_active)
    .map((l) => ({ id: l.line_id, brand: h.brand_id, label: `${l.agreement_no} · ${h.customer_code} ${h.city_name} · ${l.bundle_code || [l.service, l.resource_code, l.temperature, l.duration].join(' ')}${l.commit_qty ? ` × ${l.commit_qty}` : ''}` }))), [agrT.data]);
  const onLine = (id: number) => veh.data.filter((v) => v.active && v.agreement_line_id === id).length;
  const text = (r: Row, fields: string[]) => !q || fields.map((f) => r[f]).join(' ').toLowerCase().replace(/\s/g, '').includes(q.toLowerCase().replace(/\s/g, ''));

  // ---------------- vehicles
  const shownV = veh.data.filter((r) => (inactive || r.active) && (!picked || r.vehicleid === picked)
    && text(r, ['vehicle_name', 'vehicleid', 'regn_no', 'brand_name', 'vendor_name', 'city_name', 'home_warehouse_name']));
  const vCols: Col[] = [
    { field: 'vehicleid', label: 'ID', type: 'readonly', width: 95 },
    { field: 'vehicle_name', label: 'Name', width: 200 },
    { field: 'home_warehouse_id', label: 'Works from', type: 'select', options: whOpts, blank: 'not set', width: 170 },
    { field: 'use_type', label: 'Use', type: 'select', options: USE, width: 130 },
    { field: 'brand_id', label: 'Customer', type: 'select', options: brandOpts, blank: 'none', width: 180 },
    { field: 'agreement_line_id', label: 'Contract line', type: 'select', width: 250, blank: 'none',
      options: (r) => lines.filter((l) => !r.brand_id || l.brand === r.brand_id).map((l) => [l.id, l.label] as Opt),
      render: undefined },
    { field: 'regn_no', label: 'Truck now', width: 150, render: (r) => r.regn_no
      ? <Tooltip title={`since ${r.regn_from}`}><b>{r.regn_no}</b></Tooltip> : <Typography variant="caption" color="warning.main">no truck</Typography> },
    { field: 'size', label: 'Size · temp', width: 120, render: (r) => !r.regn_no ? '—' : <>
      {r.size_name || '?'} {r.temperature ? `· ${r.temperature}` : ''}
      {r.line_size && r.size && r.line_size !== r.size && <Tooltip title={`The contract line is for ${o.transport_resources.find((x) => x.code === r.line_size)?.name || r.line_size}`}>
        <Chip size="small" color="warning" label="≠ contract" sx={{ ml: 0.5, height: 18 }} /></Tooltip>}</> },
    { field: 'vendor_name', label: 'Owner', width: 160, render: (r) => r.vendor_code === 'V999'
      ? <Typography variant="caption" color="warning.main">not recorded</Typography> : r.vendor_name || '—' },
    { field: 'trips', label: 'Trips', width: 60, align: 'right', render: (r) => r.trips
      ? <Tooltip title={`last ${r.last_trip}`}><span>{r.trips}</span></Tooltip> : '—' },
    { field: 'active', label: 'Active', type: 'bool', width: 55 },
  ];
  const overLines = lines.filter((l) => {
    const n = onLine(l.id); const c = Number((l.label.match(/× ([\d.]+)$/) || [])[1]);
    return c && n > c;
  });

  // ---------------- trucks
  const shownT = trucks.data.filter((r) => (inactive || r.active) && text(r, ['regn_no', 'vendor_name', 'vehicle_name', 'make', 'model']));
  const tCols: Col[] = [
    { field: 'regn_no', label: 'Registration', type: 'readonly', width: 125, render: (r) => <b>{r.regn_no}</b> },
    { field: 'owner_vendor_id', label: 'Owner', type: 'select', options: vendorOpts, width: 200 },
    { field: 'size', label: 'Size', type: 'select', options: sizeOpts, blank: '', width: 110 },
    { field: 'temperature', label: 'Temperature', type: 'select', options: tempOpts, blank: '', width: 115 },
    { field: 'make', label: 'Make', width: 110 },
    { field: 'model', label: 'Model', width: 120 },
    { field: 'gps_device_id', label: 'GPS device', width: 130 },
    { field: 'vehicleid', label: 'On vehicle', width: 190, render: (r) => r.vehicleid ? `${r.vehicle_name} (${r.vehicleid}) since ${r.on_vehicle_from}` : '—' },
    { field: 'active', label: 'Active', type: 'bool', width: 55 },
  ];

  // ---------------- vendors
  const shownD = vendors.data.filter((r) => (inactive || r.active) && text(r, ['vendor_code', 'name', 'contact_name', 'phone', 'gstin', 'pan']));
  const dCols: Col[] = [
    { field: 'vendor_code', label: 'Code', type: 'readonly', width: 60 },
    { field: 'name', label: 'Name', width: 200 },
    { field: 'kind', label: 'Kind', type: 'select', options: KIND, width: 130 },
    { field: 'registered', label: 'GST registered', type: 'bool', width: 70 },
    { field: 'gstin', label: 'GSTIN', width: 150, editable: (r) => r.registered },
    { field: 'pan', label: 'PAN', width: 110 },
    { field: 'contact_name', label: 'Contact', width: 130 },
    { field: 'phone', label: 'Phone', width: 115 },
    { field: 'city_id', label: 'City', type: 'select', options: cityOpts, blank: '', width: 110 },
    { field: 'gps_portal', label: 'GPS portal', width: 150 },
    { field: 'gps_login', label: 'GPS login', width: 120 },
    { field: 'has_gps_password', label: 'GPS password', width: 120, render: (r) => <GpsPassword row={r} notify={notify} onSaved={vendors.reload} /> },
    { field: 'trucks', label: 'Trucks', type: 'readonly', width: 55, align: 'right' },
    { field: 'active', label: 'Active', type: 'bool', width: 55 },
  ];

  const addTo = (path: string, reload: () => void) => async (v: Row) => {
    try { await api('post', path, v); notify('Added', true); reload(); } catch (e) { notify(errMsg(e)); throw e; }
  };
  const error = opts.error || veh.error || trucks.error || vendors.error;

  return (
    <>
      <PageTitle title="Vehicles" hint={<>A <b>vehicle</b> is the ID and name the team uses; trips and contracts point at it. The <b>truck</b> on it
        (registration) can change: Swap truck closes the old one the day before, so every trip keeps the truck that ran it.
        Size, temperature and owner come from the truck.</>} />
      {error && <Alert severity="error" sx={{ mb: 2 }}>{error}</Alert>}
      <Tabs value={tab} onChange={(_, v) => pick(v)} sx={{ mb: 2 }}>
        {TABS.map(([k, l]) => <Tab key={k} value={k} label={l} />)}
      </Tabs>
      <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 2 }}>
        {tab === 'vehicles' && <VehiclePicker value={picked} onChange={(id) => setPicked(id)} label="Find a vehicle (name or registration)" />}
        <TextField size="small" placeholder="Filter the list" value={q} onChange={(e) => setQ(e.target.value)} sx={{ width: 220 }} />
        <FormControlLabel control={<Switch size="small" checked={inactive} onChange={(e) => setInactive(e.target.checked)} />} label="Show inactive" />
        {tab === 'vehicles' && <Button variant="outlined" size="small" onClick={() => setHireOpen(true)}>+ One-off hire</Button>}
      </Stack>

      {tab === 'vehicles' && (
        <Section title={`Vehicles (${veh.data.filter((r) => r.active).length} active)`} hint={overLines.length > 0 ? <Chip size="small" color="warning" variant="outlined"
          label={`More vehicles than committed on: ${overLines.map((l) => l.label.split(' · ')[0]).join(', ')}`} /> : undefined}>
          <EditTable cols={vCols} rows={shownV} rowKey="vehicleid" maxHeight={620} dim={(r) => !r.active}
            onSave={saver((r) => `/fleet/vehicles/${encodeURIComponent(r.vehicleid)}`, 'vehicleid', veh.setData, notify)}
            extra={(r) => <>
              <Tooltip title="Swap truck"><IconButton size="small" onClick={() => setSwapFor(r)}><SwapHoriz fontSize="small" /></IconButton></Tooltip>
              <Tooltip title="Trucks over time"><IconButton size="small" onClick={() => setHistFor(r)}><History fontSize="small" /></IconButton></Tooltip>
              {r.regn_no && <Tooltip title="Release the truck (vehicle stays, without a truck)">
                <IconButton size="small" onClick={() => setReleaseFor(r)}><LinkOff fontSize="small" /></IconButton></Tooltip>}
            </>} />
          <AddRow label="+ Add a vehicle" required={['vehicle_name', 'home_warehouse_id', 'use_type']}
            cols={[{ field: 'vehicle_name', label: 'Name', width: 190, placeholder: 'Desi farm 14 FT 7' },
              { field: 'home_warehouse_id', label: 'Works from', type: 'select', options: whOpts, width: 170 },
              { field: 'use_type', label: 'Use', type: 'select', options: USE, width: 140 },
              { field: 'brand_id', label: 'Customer', type: 'select', options: brandOpts, width: 180 },
              { field: 'regn_no', label: 'Truck (registration)', type: 'select', width: 160,
                options: trucks.data.filter((t) => t.active && !t.vehicleid).map((t) => [t.regn_no, t.regn_no] as Opt) },
              { field: 'from_date', label: 'Truck from', type: 'date', width: 140 }]}
            onAdd={addTo('/fleet/vehicles', reloadAll)} />
          <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>
            A truck not in the list yet: add it on <b>Trucks</b>, or use Swap truck (it can create the truck). The contract line list follows the customer.
          </Typography>
        </Section>
      )}

      {tab === 'trucks' && (
        <Section title={`Trucks (${trucks.data.filter((r) => r.active).length} active)`}
          hint={`${trucks.data.filter((r) => r.vendor_code === 'V999').length} with the owner not recorded (V999)`}>
          <EditTable cols={tCols} rows={shownT} rowKey="regn_no" maxHeight={620} dim={(r) => !r.active}
            onSave={saver((r) => `/fleet/registrations/${r.regn_no}`, 'regn_no', trucks.setData, notify)} />
          <AddRow label="+ Add a truck" required={['regn_no', 'owner_vendor_id']}
            cols={[{ field: 'regn_no', label: 'Registration', width: 150, placeholder: 'MH48CB3164' },
              { field: 'owner_vendor_id', label: 'Owner', type: 'select', options: vendorOpts, width: 200 },
              { field: 'size', label: 'Size', type: 'select', options: sizeOpts, width: 110 },
              { field: 'temperature', label: 'Temperature', type: 'select', options: tempOpts, width: 120 },
              { field: 'make', label: 'Make', width: 110 }, { field: 'model', label: 'Model', width: 110 }]}
            onAdd={addTo('/fleet/registrations', trucks.reload)} />
        </Section>
      )}

      {tab === 'vendors' && (
        <Section title={`Vendors (${vendors.data.filter((r) => r.active).length} active)`}
          hint="Who owns or supplies a truck. Owner-drivers are often not GST registered; PAN matters for TDS on payments.">
          <EditTable cols={dCols} rows={shownD} rowKey="vendor_id" maxHeight={620} dim={(r) => !r.active}
            onSave={saver((r) => `/fleet/vendors/${r.vendor_id}`, 'vendor_id', vendors.setData, notify)} />
          <AddRow label="+ Add a vendor" required={['name', 'kind']} initial={{ kind: 'transporter', registered: true }}
            cols={[{ field: 'name', label: 'Name', width: 220 }, { field: 'kind', label: 'Kind', type: 'select', options: KIND, width: 140 },
              { field: 'phone', label: 'Phone', width: 130 }, { field: 'pan', label: 'PAN', width: 120 },
              { field: 'city_id', label: 'City', type: 'select', options: cityOpts, width: 120 }]}
            onAdd={addTo('/fleet/vendors', vendors.reload)} />
        </Section>
      )}

      {swapFor && <SwapDialog vehicle={swapFor} trucks={trucks.data} vendorOpts={vendorOpts} sizeOpts={sizeOpts} tempOpts={tempOpts}
        onClose={() => setSwapFor(null)} onDone={(m) => { notify(m, true); setSwapFor(null); reloadAll(); }} notify={notify} />}
      {histFor && <HistoryDialog vehicle={histFor} onClose={() => setHistFor(null)} />}
      {releaseFor && <ReleaseDialog vehicle={releaseFor} onClose={() => setReleaseFor(null)} notify={notify}
        onDone={() => { notify('Truck released', true); setReleaseFor(null); reloadAll(); }} />}
      {hireOpen && <HireDialog whOpts={whOpts} brandOpts={brandOpts} vendorOpts={vendorOpts} sizeOpts={sizeOpts} tempOpts={tempOpts}
        trucks={trucks.data} onClose={() => setHireOpen(false)} notify={notify}
        onDone={(v) => { notify(`Added ${v.vehicle_name} (${v.vehicleid})`, true); setHireOpen(false); reloadAll(); }} />}
      {notice}
    </>
  );
};

const Sel: React.FC<{ label: string; value: any; options: Opt[]; onChange: (v: any) => void; width?: number }> = ({ label, value, options, onChange, width = 200 }) => (
  <TextField select size="small" label={label} value={value ?? ''} onChange={(e) => onChange(e.target.value)} sx={{ width }}>
    {options.map(([k, l]) => <MenuItem key={String(k)} value={k as any}>{l}</MenuItem>)}
  </TextField>
);

/** Registration box: pick a known truck or type a new one (then owner / size / temperature are asked). */
const TruckFields: React.FC<{ trucks: Row[]; v: Row; set: (p: Row) => void; vendorOpts: Opt[]; sizeOpts: Opt[]; tempOpts: Opt[] }> =
  ({ trucks, v, set, vendorOpts, sizeOpts, tempOpts }) => {
    const norm = (s: string) => (s || '').replace(/[\s\-.]/g, '').toUpperCase();
    const known = trucks.find((t) => t.regn_no === norm(v.regn_no));
    return (
      <Stack spacing={2}>
        <Autocomplete freeSolo size="small" options={trucks.filter((t) => t.active).map((t) => t.regn_no)} value={v.regn_no || ''}
          onInputChange={(_, x) => set({ regn_no: x })}
          renderOption={(p, x) => { const t = trucks.find((y) => y.regn_no === x); return <li {...p} key={x}>
            <span><b>{x}</b> <Typography component="span" variant="caption" color="text.secondary">
              {[t?.size_name, t?.temperature, t?.vendor_name, t?.vehicleid ? `on ${t.vehicle_name}` : 'free'].filter(Boolean).join(' · ')}</Typography></span></li>; }}
          renderInput={(p) => <TextField {...p} label="Truck registration" placeholder="MH48CB3164" />} />
        {known && <Typography variant="caption" color={known.vehicleid ? 'warning.main' : 'text.secondary'}>
          {known.size_name || 'size ?'} · {known.temperature || 'temp ?'} · {known.vendor_name}{known.vehicleid ? ` · now on ${known.vehicle_name} (${known.vehicleid})` : ''}</Typography>}
        {v.regn_no && !known && <>
          <Typography variant="caption" color="text.secondary">New truck: it is added to Trucks.</Typography>
          <Stack direction="row" spacing={1}>
            <Sel label="Owner" value={v.owner_vendor_id} options={vendorOpts} onChange={(x) => set({ owner_vendor_id: x })} width={220} />
            <Sel label="Size" value={v.size} options={sizeOpts} onChange={(x) => set({ size: x })} width={110} />
            <Sel label="Temperature" value={v.temperature} options={tempOpts} onChange={(x) => set({ temperature: x })} width={120} />
          </Stack>
        </>}
      </Stack>
    );
  };

const SwapDialog: React.FC<{ vehicle: Row; trucks: Row[]; vendorOpts: Opt[]; sizeOpts: Opt[]; tempOpts: Opt[]; onClose: () => void;
  onDone: (m: string) => void; notify: (m: string, ok?: boolean) => void }> = ({ vehicle, trucks, vendorOpts, sizeOpts, tempOpts, onClose, onDone, notify }) => {
  const [v, setV] = useState<Row>({ from_date: today() });
  const set = (p: Row) => setV((x) => ({ ...x, ...p }));
  const isNew = v.regn_no && !trucks.some((t) => t.regn_no === v.regn_no.replace(/[\s\-.]/g, '').toUpperCase());
  const go = async () => {
    try {
      await api('post', `/fleet/vehicles/${encodeURIComponent(vehicle.vehicleid)}/swap`, {
        regn_no: v.regn_no, from_date: v.from_date,
        new_truck: isNew ? { owner_vendor_id: v.owner_vendor_id, size: v.size, temperature: v.temperature } : undefined });
      onDone(`${vehicle.vehicle_name}: truck ${v.regn_no} from ${v.from_date}`);
    } catch (e) { notify(errMsg(e)); }
  };
  return (
    <Dialog open onClose={onClose} maxWidth="sm" fullWidth>
      <DialogTitle>Swap truck · {vehicle.vehicle_name} ({vehicle.vehicleid})</DialogTitle>
      <DialogContent>
        <Typography variant="body2" sx={{ mb: 2 }}>Now: <b>{vehicle.regn_no || 'no truck'}</b>{vehicle.regn_from ? ` since ${vehicle.regn_from}` : ''}.
          It ends the day before the new truck starts.</Typography>
        <Stack spacing={2}>
          <TruckFields trucks={trucks} v={v} set={set} vendorOpts={vendorOpts} sizeOpts={sizeOpts} tempOpts={tempOpts} />
          <TextField type="date" size="small" label="New truck from" value={v.from_date} onChange={(e) => set({ from_date: e.target.value })}
            InputLabelProps={{ shrink: true }} sx={{ width: 200 }} />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" onClick={go} disabled={!v.regn_no || !v.from_date || (isNew && !v.owner_vendor_id)}>Swap</Button>
      </DialogActions>
    </Dialog>
  );
};

const HireDialog: React.FC<{ whOpts: Opt[]; brandOpts: Opt[]; vendorOpts: Opt[]; sizeOpts: Opt[]; tempOpts: Opt[]; trucks: Row[];
  onClose: () => void; onDone: (v: Row) => void; notify: (m: string, ok?: boolean) => void }> =
  ({ whOpts, brandOpts, vendorOpts, sizeOpts, tempOpts, trucks, onClose, onDone, notify }) => {
    const [v, setV] = useState<Row>({ from_date: today() });
    const set = (p: Row) => setV((x) => ({ ...x, ...p }));
    const isNew = v.regn_no && !trucks.some((t) => t.regn_no === v.regn_no.replace(/[\s\-.]/g, '').toUpperCase());
    const go = async () => {
      try { onDone(await api<Row>('post', '/fleet/vehicles/hire', v)); } catch (e) { notify(errMsg(e)); }
    };
    return (
      <Dialog open onClose={onClose} maxWidth="sm" fullWidth>
        <DialogTitle>One-off hire</DialogTitle>
        <DialogContent>
          <Typography variant="body2" sx={{ mb: 2 }}>Creates an ad-hoc vehicle named "Hire &lt;registration&gt;" with this truck, ready for a trip.</Typography>
          <Stack spacing={2}>
            <TruckFields trucks={trucks} v={v} set={set} vendorOpts={vendorOpts} sizeOpts={sizeOpts} tempOpts={tempOpts} />
            <Stack direction="row" spacing={1}>
              <Sel label="Works from" value={v.home_warehouse_id} options={whOpts} onChange={(x) => set({ home_warehouse_id: x })} width={200} />
              <Sel label="For customer (optional)" value={v.brand_id} options={brandOpts} onChange={(x) => set({ brand_id: x })} width={240} />
            </Stack>
            <TextField type="date" size="small" label="From" value={v.from_date} onChange={(e) => set({ from_date: e.target.value })}
              InputLabelProps={{ shrink: true }} sx={{ width: 200 }} />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="contained" onClick={go} disabled={!v.regn_no || !v.home_warehouse_id || (isNew && !v.owner_vendor_id)}>Add hire</Button>
        </DialogActions>
      </Dialog>
    );
  };

const HistoryDialog: React.FC<{ vehicle: Row; onClose: () => void }> = ({ vehicle, onClose }) => {
  const ps = useLoad<Row[]>(`/fleet/vehicles/${encodeURIComponent(vehicle.vehicleid)}/periods`, []);
  return (
    <Dialog open onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle>Trucks on {vehicle.vehicle_name} ({vehicle.vehicleid})</DialogTitle>
      <DialogContent>
        {ps.error && <Alert severity="error">{ps.error}</Alert>}
        {ps.data.length === 0 ? <Typography variant="body2">No truck has been attached yet.</Typography> : (
          <Table size="small">
            <TableHead><TableRow>{['Truck', 'From', 'To', 'Size', 'Temp', 'Owner', 'Trips'].map((h) => <TableCell key={h}>{h}</TableCell>)}</TableRow></TableHead>
            <TableBody>{ps.data.map((p) => (
              <TableRow key={p.period_id}><TableCell><b>{p.regn_no}</b></TableCell><TableCell>{p.from_date}</TableCell>
                <TableCell>{p.to_date || 'now'}</TableCell><TableCell>{p.size_name || '—'}</TableCell><TableCell>{p.temperature || '—'}</TableCell>
                <TableCell>{p.vendor_name}</TableCell><TableCell>{p.trips || '—'}</TableCell></TableRow>))}
            </TableBody>
          </Table>)}
      </DialogContent>
      <DialogActions><Button onClick={onClose}>Close</Button></DialogActions>
    </Dialog>
  );
};

const ReleaseDialog: React.FC<{ vehicle: Row; onClose: () => void; onDone: () => void; notify: (m: string, ok?: boolean) => void }> =
  ({ vehicle, onClose, onDone, notify }) => {
    const [d, setD] = useState(today());
    const go = async () => {
      try { await api('post', `/fleet/vehicles/${encodeURIComponent(vehicle.vehicleid)}/release`, { to_date: d }); onDone(); } catch (e) { notify(errMsg(e)); }
    };
    return (
      <Dialog open onClose={onClose}>
        <DialogTitle>Release {vehicle.regn_no} from {vehicle.vehicle_name}</DialogTitle>
        <DialogContent>
          <Typography variant="body2" sx={{ mb: 2 }}>The vehicle stays (e.g. while the vendor finds a replacement); the truck is free for another vehicle after this date.</Typography>
          <TextField type="date" size="small" label="Last day on this vehicle" value={d} onChange={(e) => setD(e.target.value)} InputLabelProps={{ shrink: true }} />
        </DialogContent>
        <DialogActions><Button onClick={onClose}>Cancel</Button><Button variant="contained" onClick={go}>Release</Button></DialogActions>
      </Dialog>
    );
  };

/** Set / show a vendor's GPS portal password (stored encrypted on the server). */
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

export default VehiclesPage;
