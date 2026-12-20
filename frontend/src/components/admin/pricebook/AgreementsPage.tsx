import React, { useEffect, useMemo, useState } from 'react';
import {
  Alert, Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, MenuItem, Stack, TextField, ToggleButton,
  ToggleButtonGroup, Tooltip, Typography,
} from '@mui/material';
import { AddCircleOutline, DeleteOutline, History } from '@mui/icons-material';
import apiService from '../../../services/api';
import { AddRow, Col, EditTable, errMsg, Opt, PageTitle, Row, rupees, Section, useLoad, useNotice, useOptions } from './kit';
import { BASIS } from './ItemsTab';

/** v2 agreements API (backend/agreements_api.py) */
async function ag<T = any>(method: 'get' | 'post' | 'put' | 'delete', path: string, body?: any): Promise<T> {
  const r: any = method === 'get' ? await apiService.get(`/admin/agmt${path}`) : await (apiService as any)[method](`/admin/agmt${path}`, body);
  return r?.data as T;
}

type Cat = 'T' | 'WH';
const isoToday = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const CYCLE: Opt[] = [['monthly', 'Monthly'], ['10-day', 'Every 10 days']];
const STATUS: Opt[] = [['draft', 'Draft'], ['active', 'Active'], ['closed', 'Closed']];
const PRICE_FIELDS = ['unit_rate', 'overage_rate', 'extra_km_rate', 'extra_hour_rate', 'extra_drop_rate'];
const per = (u: string) => (u ? u.toLowerCase().replace('_', '-') : '');

/** A line's price history: correct a row in place, remove one, or add a price from a date. */
const PriceDialog: React.FC<{ line: Row | null; onClose: () => void; onChanged: () => void; notify: (m: string, ok?: boolean) => void }> =
  ({ line, onClose, onChanged, notify }) => {
    const prices = useLoad<Row[]>(line ? `/agmt/lines/${line.line_id}/prices` : '/agmt/lines/0/prices', []);
    const [nv, setNv] = useState<Row>({ from_date: isoToday() });
    if (!line) return null;
    const route = !!line.route_km;
    const save = async (row: Row, field: string, value: any) => {
      try { await ag('put', `/prices/${row.price_id}`, { [field]: value }); notify('Saved', true); onChanged(); } catch (e) { notify(errMsg(e)); }
      await prices.reload();
    };
    const cols: Col[] = [
      { field: 'from_date', label: 'From', type: 'date', width: 140 },
      { field: 'to_date', label: 'To', type: 'readonly', width: 100, render: (r) => r.to_date || 'open' },
      { field: 'unit_rate', label: `Rate ₹ per ${route ? 'trip' : per(line.item_unit)}`, type: 'number', width: 120, placeholder: 'at actuals' },
      ...(line.min_qty ? [{ field: 'overage_rate', label: 'Overage ₹', type: 'number' as const, width: 100, placeholder: '= rate',
        tip: 'Above the min qty (empty = the rate)' }] : []),
      ...(line.item_kind === 'main' && line.item_category !== 'WH' ? [
        { field: 'extra_km_rate', label: 'Extra km ₹', type: 'number' as const, width: 90, placeholder: '—' },
        { field: 'extra_hour_rate', label: 'Extra hr ₹', type: 'number' as const, width: 90, placeholder: '—' },
        { field: 'extra_drop_rate', label: 'Extra drop ₹', type: 'number' as const, width: 95, placeholder: '—' }] : []),
      { field: 'note', label: 'Note', width: 220 },
    ];
    const add = async () => {
      try {
        await ag('post', `/lines/${line.line_id}/prices`, nv);
        notify(`New price from ${nv.from_date}`, true); setNv({ from_date: isoToday() }); onChanged(); await prices.reload();
      } catch (e) { notify(errMsg(e)); }
    };
    return (
      <Dialog open onClose={onClose} maxWidth="lg" fullWidth>
        <DialogTitle>Prices of {line.code} · {line.item_name}</DialogTitle>
        <DialogContent>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
            A new price from a date closes the price in force the day before (a later scheduled price keeps its date); the line keeps its
            number, so trips and usage stay on it. Editing a row below corrects it in place.
          </Typography>
          {prices.error && <Alert severity="error">{prices.error}</Alert>}
          <EditTable cols={cols} rows={prices.data} rowKey="price_id" onSave={save}
            extra={(r) => prices.data.length > 1 && (
              <Tooltip title="Remove this price (the one before runs on)">
                <IconButton size="small" onClick={async () => {
                  try { await ag('delete', `/prices/${r.price_id}`); notify('Removed', true); onChanged(); } catch (e) { notify(errMsg(e)); }
                  await prices.reload();
                }}><DeleteOutline fontSize="small" /></IconButton>
              </Tooltip>)} />
          <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 2, flexWrap: 'wrap', rowGap: 1 }}>
            <Typography variant="subtitle2">New price from</Typography>
            <TextField size="small" type="date" value={nv.from_date} onChange={(e) => setNv({ ...nv, from_date: e.target.value })} sx={{ width: 160 }} />
            {cols.filter((c) => PRICE_FIELDS.includes(c.field)).map((c) => (
              <TextField key={c.field} size="small" label={c.label} value={nv[c.field] ?? ''} sx={{ width: 120 }}
                onChange={(e) => setNv({ ...nv, [c.field]: e.target.value })} />
            ))}
            <TextField size="small" label="Note" value={nv.note ?? ''} onChange={(e) => setNv({ ...nv, note: e.target.value })} sx={{ width: 200 }} />
            <Button variant="contained" size="small" disabled={!nv.from_date} onClick={add}>Add price</Button>
          </Stack>
          <Typography variant="caption" color="text.secondary">Blank fields carry on from the price in force.</Typography>
        </DialogContent>
        <DialogActions><Button onClick={onClose}>Close</Button></DialogActions>
      </Dialog>
    );
  };

/** One agreement: header fields, then its lines (add-ons under their main line). */
const AgreementCard: React.FC<{ h: Row; cat: Cat; items: Row[]; on: string; reload: () => Promise<void>; notify: (m: string, ok?: boolean) => void;
  whOpts: Opt[]; onPrices: (ln: Row) => void; vehOpts: Opt[] }> = ({ h, cat, items, on, reload, notify, whOpts, onPrices, vehOpts }) => {
  const buy = h.side === 'buy';
  const [addonFor, setAddonFor] = useState<number | null>(null);
  const T = cat === 'T';
  const mainOpts: Opt[] = items.filter((i) => i.kind === 'main' && i.is_active && (T ? ['T', 'TR'] : ['WH']).includes(i.category_code))
    .map((i) => [i.item_id, i.name]);
  const addonOpts: Opt[] = items.filter((i) => i.kind === 'addon' && i.is_active && (T ? ['T', 'TR'] : ['WH']).includes(i.category_code))
    .map((i) => [i.item_id, i.name]);
  const saveHead = async (_r: Row, field: string, value: any) => {
    try { await ag('put', `/agreements/${h.agreement_id}`, { [field]: value }); notify('Saved', true); } catch (e) { notify(errMsg(e)); }
    await reload();
  };
  const saveLine = async (ln: Row, field: string, value: any) => {
    try {
      if (PRICE_FIELDS.includes(field)) {
        if (!ln.price_id) throw new Error(`No price in force on ${on}: use the price history`);
        await ag('put', `/prices/${ln.price_id}`, { [field]: value });
      } else {
        await ag('put', `/lines/${ln.line_id}`, { [field]: value });
      }
      notify('Saved', true);
    } catch (e) { notify(errMsg(e)); }
    await reload();
  };
  const isAddon = (r: Row) => !!r.parent_line_id;
  const lineCols: Col[] = [
    { field: 'code', label: 'Line', width: 78, render: (r) => (
      <Typography variant="body2" noWrap sx={{ pl: isAddon(r) ? 1 : 0, fontWeight: isAddon(r) ? 400 : 600 }}>{isAddon(r) ? '↳ ' : ''}{r.code}</Typography>) },
    { field: 'item_id', label: 'Item', type: 'select', width: 250, options: (r) => (isAddon(r) ? addonOpts : mainOpts) },
    { field: 'min_qty', label: 'Min qty', type: 'number', width: 75, placeholder: 'rate agmt',
      tip: 'Contract: the quantity paid for every month (monthly fee = min qty × rate). Empty = rate agreement (pay per use).' },
    ...(buy ? [{ field: 'vehicleid', label: 'Vehicle', type: 'select' as const, width: 150, options: [['', '—'] as Opt, ...vehOpts],
      editable: (r: Row) => !isAddon(r), tip: "The vehicle ID this line hires: a monthly hire then covers that vehicle's trips (Rs 0 per trip)" }] : []),
    ...(T ? [
      { field: 'route_from', label: 'Route from', width: 105, placeholder: '—', editable: (r: Row) => !isAddon(r) },
      { field: 'route_to', label: 'to', width: 105, placeholder: '—', editable: (r: Row) => !isAddon(r) },
      { field: 'route_km', label: 'km', type: 'number' as const, width: 65, placeholder: '—', editable: (r: Row) => !isAddon(r),
        tip: 'A line with route km is priced per trip for that route' },
      { field: 'included_km', label: 'Incl. km', type: 'number' as const, width: 70, placeholder: '—', editable: (r: Row) => !isAddon(r) },
      { field: 'included_hours', label: 'Incl. hrs', type: 'number' as const, width: 65, placeholder: '—', editable: (r: Row) => !isAddon(r) },
      { field: 'included_drops', label: 'Incl. drops', type: 'number' as const, width: 75, placeholder: '—', editable: (r: Row) => !isAddon(r) },
    ] : []),
    { field: 'unit_rate', label: 'Rate ₹', type: 'number', width: 95, placeholder: 'actuals', editable: (r) => !!r.price_id,
      tip: `The price in force on ${on}, corrected in place. A change from a date: the history button.` },
    { field: 'rate_per', label: 'per', type: 'readonly', width: 60, render: (r) => per(r.rate_per) },
    { field: 'monthly_fee', label: 'Monthly ₹', type: 'readonly', width: 95, render: (r) => (r.monthly_fee != null ? rupees(r.monthly_fee) : '') },
    { field: 'vs_card_pct', label: 'vs card', type: 'readonly', width: 70, render: (r) => (r.vs_card_pct == null ? '' : (
      <Tooltip title={`Rate card in this city: ${rupees(r.card_rate)}`}>
        <Typography variant="caption" color={r.vs_card_pct < 0 ? 'success.main' : 'text.secondary'}>{r.vs_card_pct > 0 ? '+' : ''}{r.vs_card_pct}%</Typography>
      </Tooltip>)) },
    ...(T ? [{ field: 'extra_km_rate', label: 'Extra km ₹', type: 'number' as const, width: 80, placeholder: '—',
      editable: (r: Row) => !!r.price_id && !isAddon(r) }] : []),
    { field: 'note', label: 'Note', width: 180 },
    { field: 'is_active', label: 'Active', type: 'bool', width: 55 },
  ];
  const headCols: Col[] = [
    { field: 'warehouse_id', label: 'Warehouse', type: 'select', options: whOpts, width: 170 },
    { field: 'start_date', label: 'Start', type: 'date', width: 140 },
    { field: 'end_date', label: 'End', type: 'date', width: 140, placeholder: 'open' },
    { field: 'billing_cycle', label: 'Billing', type: 'select', options: CYCLE, width: 130 },
    { field: 'payment_terms_days', label: 'Pay in (days)', type: 'number', width: 100, placeholder: '—' },
    { field: 'status', label: 'Status', type: 'select', options: STATUS, width: 100 },
    { field: 'note', label: 'Note', width: 260 },
  ];
  return (
    <Section title={`${h.code} · ${h.party_name}${h.city_name ? ` · ${h.city_name}` : ''}`}
      action={<Stack direction="row" spacing={1} alignItems="center">
        {h.monthly_committed > 0 && <Chip size="small" variant="outlined" label={`Committed ${rupees(h.monthly_committed)} / month`} />}
        <Chip size="small" label={`${h.lines.length} line${h.lines.length === 1 ? '' : 's'}`} />
      </Stack>}>
      <Box sx={{ mb: 1.5 }}><EditTable cols={headCols} rows={[h]} rowKey="agreement_id" onSave={saveHead} /></Box>
      <EditTable cols={lineCols} rows={h.lines} rowKey="line_id" onSave={saveLine} dim={(r) => !r.is_active}
        extra={(r) => (
          <Stack direction="row" alignItems="center">
            {r.scheduled && <Tooltip title={(r.scheduled as Row[]).map((s) => `${rupees(s.unit_rate)} from ${s.from_date}`).join(', ')}>
              <Typography variant="caption" color="info.main" sx={{ mr: 0.5 }}>then {rupees(r.scheduled[0].unit_rate)}</Typography></Tooltip>}
            <Tooltip title={`Prices (${r.price_rows})`}><IconButton size="small" onClick={() => onPrices(r)}><History fontSize="small" /></IconButton></Tooltip>
            {!isAddon(r) && <Tooltip title="Add an add-on under this line">
              <IconButton size="small" onClick={() => setAddonFor(addonFor === r.line_id ? null : r.line_id)}><AddCircleOutline fontSize="small" /></IconButton></Tooltip>}
            {r.vehicles > 0 && !buy ? <Tooltip title={`${r.vehicles} vehicle(s) dedicated (Admin › Vehicles)`}><Chip size="small" label={`${r.vehicles} veh`} sx={{ ml: 0.5 }} /></Tooltip> : (
              <Tooltip title={isAddon(r) ? 'Delete this add-on' : 'Delete this line (and its add-ons)'}>
                <IconButton size="small" onClick={async () => {
                  if (!window.confirm(`Delete ${r.code}${isAddon(r) ? '' : ' and its add-ons'}?`)) return;
                  try { await ag('delete', `/lines/${r.line_id}`); notify(`${r.code} deleted`, true); } catch (e) { notify(errMsg(e)); }
                  await reload();
                }}><DeleteOutline fontSize="small" /></IconButton></Tooltip>)}
          </Stack>)} />
      {addonFor && (
        <AddRow label="+ Add add-on" required={['item_id']} key={`addon-${addonFor}`}
          cols={[{ field: 'item_id', label: `Add-on under ${h.lines.find((l: Row) => l.line_id === addonFor)?.code}`, type: 'select', options: addonOpts, width: 280 },
            { field: 'min_qty', label: 'Min qty (contract)', width: 140 }, { field: 'unit_rate', label: 'Rate ₹ (blank = actuals)', width: 170 },
            { field: 'note', label: 'Note', width: 200 }]}
          onAdd={async (v) => {
            try { const r = await ag<Row>('post', `/agreements/${h.agreement_id}/lines`, { ...v, parent_line_id: addonFor }); notify(`Added ${r.code}`, true); setAddonFor(null); }
            catch (e) { notify(errMsg(e)); throw e; }
            await reload();
          }} />
      )}
      <AddRow label="+ Add line" required={['item_id']} key={`line-${h.agreement_id}`}
        cols={[{ field: 'item_id', label: 'Item', type: 'select', options: mainOpts, width: 260 },
          { field: 'min_qty', label: 'Min qty (contract)', width: 140 },
          ...(buy ? [{ field: 'vehicleid', label: 'Vehicle (hire)', type: 'select' as const, options: vehOpts, width: 160 }] : []),
          { field: 'unit_rate', label: 'Rate ₹', width: 110 },
          ...(T ? [{ field: 'route_from', label: 'Route from', width: 120 }, { field: 'route_to', label: 'Route to', width: 120 },
            { field: 'route_km', label: 'Route km', width: 100 }, { field: 'included_km', label: 'Incl. km', width: 90 },
            { field: 'extra_km_rate', label: 'Extra km ₹', width: 100 }] : []),
          { field: 'price_from', label: 'Price from (date)', type: 'date', width: 160 }]}
        onAdd={async (v) => {
          try { const r = await ag<Row>('post', `/agreements/${h.agreement_id}/lines`, v); notify(`Added ${r.code}`, true); }
          catch (e) { notify(errMsg(e)); throw e; }
          await reload();
        }} />
    </Section>
  );
};

/** Admin › Agmt & Contracts on contracting v2: customer agreements (header + lines + dated prices). Tab in the address:
 * #admin-agreements:transport | :warehouse. API backend/agreements_api.py; items from the Price Book (catalogue_api.py). */
const AgreementsPage: React.FC = () => {
  const [cat, setCat] = useState<Cat>(window.location.hash.split(':')[1] === 'warehouse' ? 'WH' : 'T');
  const [side, setSide] = useState<'sell' | 'buy'>(window.location.hash.split(':')[2] === 'vendors' ? 'buy' : 'sell');
  const vehicles = useLoad<Row[]>('/fleet/vehicles', []);
  const [on, setOn] = useState(isoToday());
  const [party, setParty] = useState('');
  const opts = useOptions();
  const items = useLoad<Row[]>('/catalogue/items', []);
  const heads = useLoad<Row[]>(`/agmt/agreements?category=${cat}&side=${side}&on=${on}`, []);
  const [notice, notify] = useNotice();
  const [priceLine, setPriceLine] = useState<Row | null>(null);
  useEffect(() => {
    const onHash = () => {
      setCat(window.location.hash.split(':')[1] === 'warehouse' ? 'WH' : 'T');
      setSide(window.location.hash.split(':')[2] === 'vendors' ? 'buy' : 'sell');
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);
  const pick = (c: Cat, s = side) => {
    setCat(c); setSide(s); setParty('');
    window.history.replaceState(null, '', `#admin-agreements:${c === 'T' ? 'transport' : 'warehouse'}${s === 'buy' ? ':vendors' : ''}`);
  };
  const buy = side === 'buy';
  const who = buy ? 'vendor' : 'customer';
  const customers = opts.data.parties.filter((p) => (buy ? p.party_type !== 'customer' : p.party_type !== 'vendor'));
  const vehOpts: Opt[] = vehicles.data.map((v) => [v.vehicleid, `${v.vehicleid}${v.regn_no ? ` · ${v.regn_no}` : ''}`]);
  const custOpts: Opt[] = customers.filter((p) => p.active).map((p) => [p.party_id, `${p.name}${p.code ? ` (${p.code})` : ''}`]);
  const whOpts: Opt[] = opts.data.warehouses.map((w) => [w.warehouse_id, `${w.warehouse_name} · ${w.city_name}`]);
  const shown = useMemo(() => heads.data.filter((h) => !party || String(h.party_id) === party), [heads.data, party]);
  const withAgmt = useMemo(() => Array.from(new Set(heads.data.map((h) => h.party_id))), [heads.data]);
  return (
    <>
      <PageTitle title="Agreements & contracts" hint={<>What each customer has agreed (Customers) or we pay each vendor (Vendors), per Cologic warehouse. A <b>contract</b> line (C###) has a
        minimum quantity paid every month (monthly fee = min qty × rate; above it the overage rate); a <b>rate agreement</b> line (A###) is
        paid per use. Items come from the Price Book; add-ons sit under their main line. Prices are dated: a change from a date keeps the line
        number, so trips and usage stay on the same line. A line with a route (km) is priced per trip for that route.</>} />
      <Stack direction="row" spacing={2} alignItems="center" sx={{ mb: 2, flexWrap: 'wrap', rowGap: 1 }}>
        <ToggleButtonGroup size="small" exclusive value={side} onChange={(_, v) => v && pick(cat, v)}>
          <ToggleButton value="sell">Customers</ToggleButton>
          <ToggleButton value="buy">Vendors</ToggleButton>
        </ToggleButtonGroup>
        <ToggleButtonGroup size="small" exclusive value={cat} onChange={(_, v) => v && pick(v)}>
          <ToggleButton value="T">Transport</ToggleButton>
          <ToggleButton value="WH">Warehousing</ToggleButton>
        </ToggleButtonGroup>
        <TextField type="date" size="small" label="Prices on" value={on} onChange={(e) => setOn(e.target.value || isoToday())}
          InputLabelProps={{ shrink: true }} sx={{ width: 170 }} />
        <TextField select size="small" label={buy ? 'Vendor' : 'Customer'} value={party} onChange={(e) => setParty(e.target.value)} sx={{ width: 260 }}>
          <MenuItem value="">All {who}s</MenuItem>
          {customers.filter((p) => withAgmt.includes(p.party_id)).map((p) => <MenuItem key={p.party_id} value={String(p.party_id)}>{p.name}</MenuItem>)}
        </TextField>
        <Typography variant="body2" color="text.secondary">{shown.length} agreement(s)</Typography>
      </Stack>
      {(heads.error || items.error || opts.error) && <Alert severity="error" sx={{ mb: 2 }}>{heads.error || items.error || opts.error}</Alert>}
      {shown.map((h) => (
        <AgreementCard key={h.agreement_id} h={h} cat={cat} items={items.data} on={on} reload={heads.reload} notify={notify} whOpts={whOpts}
          onPrices={setPriceLine} vehOpts={vehOpts} />
      ))}
      <Section title={`New ${buy ? 'vendor ' : ''}${cat === 'T' ? 'transport' : 'warehousing'} agreement`}
        hint={buy ? "What we pay a vendor (codes VT### / VW###): a monthly hire of a vehicle (min qty 1 per month, name the vehicle), a minimum of trips, or a rate per trip / km. Trips without a typed cost are priced from it; vendor bills are built from it."
          : 'One agreement per customer and Cologic warehouse; add its lines once it is created.'}>
        <AddRow key={`new-${side}-${cat}`} label="+ Create agreement" required={['party_id', 'warehouse_id']} initial={{ start_date: isoToday(), billing_cycle: 'monthly' }}
          cols={[{ field: 'party_id', label: buy ? 'Vendor' : 'Customer', type: 'select', options: custOpts, width: 260 },
            { field: 'warehouse_id', label: 'Warehouse', type: 'select', options: whOpts, width: 220 },
            { field: 'start_date', label: 'Start', type: 'date', width: 160 },
            { field: 'billing_cycle', label: 'Billing', type: 'select', options: CYCLE, width: 150 }]}
          onAdd={async (v) => {
            try { const r = await ag<Row>('post', '/agreements', { ...v, category_code: cat, side }); notify(`Created ${r.code}`, true); }
            catch (e) { notify(errMsg(e)); throw e; }
            await heads.reload();
          }} />
      </Section>
      <PriceDialog line={priceLine} onClose={() => setPriceLine(null)} onChanged={heads.reload} notify={notify} />
      {notice}
      <Typography variant="caption" color="text.secondary">Billing basis of items: {BASIS.map(([, l]) => l).join(', ')} (set on the Price Book).</Typography>
    </>
  );
};

export default AgreementsPage;
