import React, { useMemo, useState } from 'react';
import {
  Alert, Box, Button, Chip, FormControlLabel, MenuItem, Stack, Switch, Table, TableBody, TableCell, TableContainer, TableHead, TableRow,
  TextField, ToggleButton, ToggleButtonGroup, Tooltip, Typography,
} from '@mui/material';
import { AddCircleOutline, DeleteOutline, Edit, InfoOutlined, Refresh } from '@mui/icons-material';
import { Dialog, DialogActions, DialogContent, DialogTitle } from '@mui/material';
import { api, Col, EditCell, errMsg, lookupOpts, nameOf, Opt, Options, PageTitle, Row, rupees, Section, useLoad, useNotice, useOptions } from './kit';
import { bapi, monthText, thisMonth, useB } from '../../billing/bkit';
import TxnDialog from '../../billing/TxnDialog';

/** Is the agreement running in the month (its dates cover any day of it; no date = open)? */
const runningIn = (h: Row, month: string): boolean => {
  const first = `${month}-01`;
  const d = new Date(`${month}-01T00:00:00`); d.setMonth(d.getMonth() + 1); d.setDate(0);
  const last = `${month}-${String(d.getDate()).padStart(2, '0')}`;
  return (!h.end_date || String(h.end_date).slice(0, 10) >= first) && (!h.start_date || String(h.start_date).slice(0, 10) <= last);
};

type Model = 'transport' | 'warehouse';
const CYCLES: Opt[] = [['Monthly', 'Monthly'], ['Every 10 days', 'Every 10 days'], ['Weekly', 'Weekly'], ['Per trip', 'Per trip']];
const KINDS: Opt[] = [['contract', 'Contract (C)'], ['rate', 'Rate agreement (A)']];

/** Components of a line: its bundle's, or its own (a-la-carte). */
const compsOf = (ln: Row, bundles: Row[]): Row => {
  if (ln.bundle_code) {
    const b = bundles.find((x) => x.code === ln.bundle_code);
    return b ? { service: b.components.service, duration: b.components.duration, resource_code: b.components.resource, temperature: b.components.temperature } : {};
  }
  return { service: ln.service, duration: ln.duration, resource_code: ln.resource_code, temperature: ln.temperature };
};

/** The city card rate for a line in the header's city (null = no city rate: a fixed agreed rate). */
const cardOf = (ln: Row, cityId: number, rates: Row[], bundles: Row[], model: Model): Row | null => {
  let r: Row | undefined;
  if (ln.addon_code) r = rates.find((x) => x.addon_code === ln.addon_code && x.cities[String(cityId)]?.amount != null);
  else {
    const c = compsOf(ln, bundles);
    r = rates.find((x) => !x.addon_code && x.resource_code === c.resource_code && x.temperature === c.temperature
      && (model === 'warehouse' || x.service === c.service) && (x.duration === c.duration || (x.rate_basis === 'per_km' && c.service === 'inter')));
  }
  const amt = r?.cities[String(cityId)]?.amount;
  return r && amt != null ? { amount: amt, perKm: r.rate_basis === 'per_km', unit: r.unit } : null;
};

/** Active bundles made of exactly these components (an a-la-carte line that is really a bundle). */
const bundlesMatching = (c: Row, bundles: Row[], model: Model): Row[] => bundles.filter((b) => b.is_active && b.components
  && b.components.resource === c.resource_code && b.components.temperature === c.temperature && b.components.duration === c.duration
  && (model === 'warehouse' || b.components.service === c.service));

const describeLine = (ln: Row, o: Options, model: Model): string => {
  if (ln.line_type === 'bundle') return ln.bundle_code;
  if (ln.line_type === 'addon') {
    const a = (model === 'transport' ? o.transport_addons : o.warehouse_addons).find((x) => x.code === ln.addon_code);
    return `+ ${a ? a.name : ln.addon_code}${ln.per ? ' · ' + ln.per : ''}`;
  }
  const res = ((model === 'transport' ? o.transport_resources : o.warehouse_resources) as { code: string; name: string }[]).find((x) => x.code === ln.resource_code);
  return ['a-la-carte:', ln.service && nameOf(lookupOpts(o, 'service'), ln.service), res ? res.name : ln.resource_code,
    nameOf(lookupOpts(o, 'temperature'), ln.temperature), nameOf(lookupOpts(o, 'duration'), ln.duration)].filter(Boolean).join(' ');
};

/** "A37", "C153" or "37" finds that agreement number (and its add-ons); other text matches customer, city, warehouse or item. */
const matches = (h: Row, ln: Row, q: string, o: Options, model: Model, lines: Row[]): boolean => {
  if (!q) return true;
  const m = q.trim().match(/^([AC])?\s*(\d+)$/i);
  if (m) {
    const want = (n: string) => (m[1] ? n.toUpperCase() === (m[1] + m[2]).toUpperCase() : n.slice(1) === m[2]);
    if (want(ln.agreement_no)) return true;
    const parent = lines.find((x) => x.line_id === ln.parent_line_id);
    return !!parent && want(parent.agreement_no);
  }
  const t = q.toLowerCase();
  return [h.brand_name, h.customer_code, h.city_name, h.warehouse_name, h.code, ln.agreement_no, describeLine(ln, o, model), ln.note]
    .join(' ').toLowerCase().includes(t);
};

const LineAdder: React.FC<{ model: Model; head: Row; o: Options; bundles: Row[]; onAdded: () => void; notify: (m: string, ok?: boolean) => void }> =
  ({ model, head, o, bundles, onAdded, notify }) => {
    const [v, setV] = useState<Row>({ line_type: 'bundle', kind: 'contract', billing_cycle: 'Monthly' });
    const T = model === 'transport';
    const set = (k: string, x: any) => setV({ ...v, [k]: x });
    const pick = (k: string, label: string, opts: Opt[], width = 150) => (
      <TextField select size="small" value={v[k] ?? ''} onChange={(e) => set(k, e.target.value)} sx={{ width }} SelectProps={{ displayEmpty: true }}>
        <MenuItem value=""><em>{label}…</em></MenuItem>
        {opts.map(([k2, l]) => <MenuItem key={String(k2)} value={k2 as any}>{l}</MenuItem>)}
      </TextField>
    );
    const res: Opt[] = ((T ? o.transport_resources : o.warehouse_resources) as { code: string; name: string; is_active: boolean }[])
      .filter((x) => x.is_active).map((x) => [x.code, x.name]);
    const adds: Opt[] = (T ? o.transport_addons : o.warehouse_addons).filter((x) => x.is_active).map((x) => [x.code, x.name]);
    const parents: Opt[] = (head.lines as Row[]).filter((l) => l.line_type !== 'addon' && l.is_active).map((l) => [l.line_id, `${l.agreement_no} ${describeLine(l, o, model)}`]);
    const lt = v.line_type;
    const ready = lt === 'bundle' ? v.bundle_code : lt === 'addon' ? v.addon_code && v.parent_line_id
      : v.duration && v.resource_code && v.temperature && (!T || v.service);
    return (
      <Stack direction="row" spacing={1} alignItems="center" sx={{ flexWrap: 'wrap', rowGap: 1, py: 1 }}>
        <ToggleButtonGroup size="small" exclusive value={lt} onChange={(_, x) => x && setV({ ...v, line_type: x })}>
          <ToggleButton value="bundle">Bundle</ToggleButton>
          <ToggleButton value="a-la-carte">A-la-carte</ToggleButton>
          <ToggleButton value="addon" disabled={!parents.length}>Add-on</ToggleButton>
        </ToggleButtonGroup>
        {lt === 'bundle' && pick('bundle_code', 'Bundle', bundles.filter((b) => b.is_active).map((b) => [b.code, `${b.code} · ${b.name}`]), 260)}
        {lt === 'a-la-carte' && <>
          {T && pick('service', 'Service', lookupOpts(o, 'service', 'T'), 120)}
          {pick('duration', 'Duration', lookupOpts(o, 'duration', T ? 'T' : 'WH'), 110)}
          {pick('resource_code', T ? 'Vehicle' : 'Measure', res, 120)}
          {pick('temperature', 'Temperature', lookupOpts(o, 'temperature'), 120)}
          {T && pick('incl_km', 'Km: standard', lookupOpts(o, 'included_km', 'T'), 140)}
          {T && pick('incl_hours', 'Hours: standard', lookupOpts(o, 'included_hours', 'T'), 140)}
        </>}
        {lt === 'addon' && <>{pick('addon_code', 'Add-on', adds, 200)}{pick('parent_line_id', 'Under', parents, 260)}</>}
        <TextField size="small" placeholder="Agreed ₹" value={v.rate ?? ''} onChange={(e) => set('rate', e.target.value)} sx={{ width: 100 }} />
        {lt !== 'addon' && <Tooltip title="A committed quantity makes it a contract (C); empty = a rate agreement (A)">
          <TextField size="small" placeholder="Committed" value={v.commit_qty ?? ''} onChange={(e) => set('commit_qty', e.target.value)} sx={{ width: 100 }} /></Tooltip>}
        {lt !== 'addon' && pick('billing_cycle', 'Cycle', CYCLES, 140)}
        <Button size="small" variant="contained" disabled={!ready} onClick={async () => {
          try {
            const r = await api<Row>('post', `/agreements/${model}/${head.agreement_id}/lines`, v);
            notify(`Added ${r.agreement_no}`, true); setV({ line_type: 'bundle', kind: 'contract', billing_cycle: 'Monthly' }); onAdded();
          } catch (e) { notify(errMsg(e)); }
        }}>Add line</Button>
      </Stack>
    );
  };

/** A new add-on row under a contract / rate agreement line: add-on, rate, committed (empty = charged as performed). */
const AddonAdder: React.FC<{ model: Model; head: Row; parent: Row; o: Options; cols: number; onClose: () => void; onAdded: (no: string) => void }> =
  ({ model, head, parent, o, cols, onClose, onAdded }) => {
    const [v, setV] = useState<Row>({ addon_code: '', rate: '', commit_qty: '' });
    const [err, setErr] = useState('');
    const taken = new Set((head.lines as Row[]).filter((l) => l.parent_line_id === parent.line_id).map((l) => l.addon_code));
    const adds = (model === 'transport' ? o.transport_addons : o.warehouse_addons).filter((x) => x.is_active);
    return (
      <TableRow sx={{ bgcolor: 'rgba(37,99,235,0.04)' }}>
        <TableCell colSpan={cols} sx={{ pl: 4 }}>
          <Stack direction="row" spacing={1} alignItems="center" sx={{ flexWrap: 'wrap', rowGap: 1 }}>
            <Typography variant="body2" sx={{ fontWeight: 600 }}>New add-on under {parent.agreement_no}:</Typography>
            <TextField select size="small" label="Add-on" value={v.addon_code} onChange={(e) => setV({ ...v, addon_code: e.target.value })} sx={{ width: 260 }}>
              {adds.map((x) => <MenuItem key={x.code} value={x.code}>{x.name}{taken.has(x.code) ? ' (already on it)' : ''}</MenuItem>)}
            </TextField>
            <TextField size="small" label="Agreed ₹" value={v.rate} onChange={(e) => setV({ ...v, rate: e.target.value })} sx={{ width: 110 }}
              placeholder="as billed" InputLabelProps={{ shrink: true }} />
            <TextField size="small" label="Committed" value={v.commit_qty} onChange={(e) => setV({ ...v, commit_qty: e.target.value })} sx={{ width: 130 }}
              placeholder="as performed" InputLabelProps={{ shrink: true }} />
            <Button size="small" variant="contained" disabled={!v.addon_code} onClick={async () => {
              try {
                const r = await api<Row>('post', `/agreements/${model}/${head.agreement_id}/lines`,
                  { ...v, line_type: 'addon', parent_line_id: parent.line_id, billing_cycle: parent.billing_cycle || 'Monthly' });
                onAdded(r.agreement_no);
              } catch (e) { setErr(errMsg(e)); }
            }}>Add</Button>
            <Button size="small" onClick={onClose}>Cancel</Button>
            {err && <Typography variant="body2" color="error">{err}</Typography>}
          </Stack>
        </TableCell>
      </TableRow>
    );
  };

/** Change what a line is (bundle, a-la-carte components or add-on) keeping its number, rate and terms. */
const ItemEditor: React.FC<{ model: Model; line: Row; o: Options; bundles: Row[]; preset?: Row; onClose: () => void; onSaved: () => void }> =
  ({ model, line, o, bundles, preset, onClose, onSaved }) => {
    const T = model === 'transport';
    const addon = line.line_type === 'addon';
    const [v, setV] = useState<Row>({ line_type: line.line_type, bundle_code: line.bundle_code || '', service: line.service || '',
      duration: line.duration || '', resource_code: line.resource_code || '', temperature: line.temperature || '', addon_code: line.addon_code || '',
      ...(preset || {}) });
    const same = v.line_type === 'a-la-carte' ? bundlesMatching(v, bundles, model) : [];
    const [err, setErr] = useState('');
    const [ask, setAsk] = useState<Row | null>(null);
    const set = (k: string, x: any) => setV({ ...v, [k]: x });
    const pick = (k: string, label: string, opts: Opt[], width = 200) => (
      <TextField select size="small" label={label} value={v[k] ?? ''} onChange={(e) => set(k, e.target.value)} sx={{ width }}>
        {opts.map(([k2, l]) => <MenuItem key={String(k2)} value={k2 as any}>{l}</MenuItem>)}
      </TextField>
    );
    const res: Opt[] = ((T ? o.transport_resources : o.warehouse_resources) as { code: string; name: string; is_active: boolean }[])
      .filter((x) => x.is_active || x.code === line.resource_code).map((x) => [x.code, x.name]);
    const adds: Opt[] = (T ? o.transport_addons : o.warehouse_addons).filter((x) => x.is_active || x.code === line.addon_code).map((x) => [x.code, x.name]);
    const save = async (confirm = false) => {
      try {
        const r = await api<Row>('put', `/agreement-lines/${model}/${line.line_id}/item`, { ...v, confirm });
        if (r.needs_confirm) { setAsk(r.usage); return; }
        onSaved();
      } catch (e) { setErr(errMsg(e)); }
    };
    const u = ask || {};
    return (
      <Dialog open onClose={onClose} maxWidth="md" fullWidth>
        <DialogTitle>Change the item of {line.agreement_no}</DialogTitle>
        <DialogContent>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            Now: <b>{describeLine(line, o, model)}</b>. The number, agreed rate, committed quantity, cycle and terms stay as they are.
          </Typography>
          <Stack direction="row" spacing={1.5} sx={{ flexWrap: 'wrap', rowGap: 1.5 }} alignItems="center">
            {addon ? pick('addon_code', 'Add-on', adds, 260) : <>
              <ToggleButtonGroup size="small" exclusive value={v.line_type} onChange={(_, x) => x && set('line_type', x)}>
                <ToggleButton value="bundle">Bundle</ToggleButton><ToggleButton value="a-la-carte">A-la-carte</ToggleButton>
              </ToggleButtonGroup>
              {v.line_type === 'bundle' && pick('bundle_code', 'Bundle', bundles.filter((b) => b.is_active || b.code === line.bundle_code).map((b) => [b.code, `${b.code} · ${b.name}`]), 320)}
              {v.line_type === 'a-la-carte' && <>
                {T && pick('service', 'Service', lookupOpts(o, 'service', 'T'), 140)}
                {pick('duration', 'Duration', lookupOpts(o, 'duration', T ? 'T' : 'WH'), 140)}
                {pick('resource_code', T ? 'Vehicle' : 'Measure', res, 160)}
                {pick('temperature', 'Temperature', lookupOpts(o, 'temperature'), 140)}
              </>}
            </>}
          </Stack>
          {same.length > 0 && (
            <Alert severity="info" sx={{ mt: 2 }} action={<Stack direction="row" spacing={1}>{same.map((b) => (
              <Button key={b.code} size="small" onClick={() => setV({ ...v, line_type: 'bundle', bundle_code: b.code })}>Use {b.code}</Button>))}</Stack>}>
              These components are the bundle {same.map((b) => `${b.code} (${b.name})`).join(' / ')}: reclassify the line as that bundle?
            </Alert>
          )}
          {ask && (
            <Alert severity="warning" sx={{ mt: 2 }}>
              {line.agreement_no} is already used:
              {(u.txns || []).length > 0 && <> billing {(u.txns as Row[]).map((t) => `${t.txn_no} (${t.status === 'draft' ? 'in progress' : t.status})`).join(', ')}.</>}
              {u.trips ? ` ${u.trips} transport trip(s).` : ''}{u.quotes ? ` ${u.quotes} quote line(s).` : ''}
              {' '}Completed months keep what they say; a month in progress shows the new item after ↻ (Seed again). Change it anyway?
            </Alert>
          )}
          {err && <Alert severity="error" sx={{ mt: 2 }}>{err}</Alert>}
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose}>Cancel</Button>
          {ask ? <Button variant="contained" color="warning" onClick={() => save(true)}>Change anyway</Button>
            : <Button variant="contained" onClick={() => save()}>Save</Button>}
        </DialogActions>
      </Dialog>
    );
  };

/** Form tab 7 · Customer agreements: a header per customer × warehouse; lines = a bundle (locked) or a-la-carte components, add-ons under
 * their contract. Numbers: C### contracts, A### rate agreements (one series across transport and warehouse). Replaces the old
 * Contract Management "Rate Contracts" and "Contracts" tabs. */
const AgreementsPage: React.FC = () => {
  const [model, setModel] = useState<Model>((window.location.hash.split(':')[1] as Model) === 'warehouse' ? 'warehouse' : 'transport');
  const opts = useOptions();
  const o = opts.data;
  const heads = useLoad<Row[]>(`/agreements/${model}`, []);
  const rates = useLoad<Row[]>(`/city-rates/${model}`, []);
  const bundles = useLoad<Row[]>(`/bundles/${model}`, []);
  const [notice, notify] = useNotice();
  const [q, setQ] = useState('');
  const [city, setCity] = useState('');
  const [kind, setKind] = useState('');
  const [dates, setDates] = useState(false);
  const [inactive, setInactive] = useState(false);
  const [adding, setAdding] = useState<number | null>(null);
  const [nh, setNh] = useState<Row>({});
  const [month, setMonth] = useState(thisMonth());
  const [running, setRunning] = useState(true);
  const [busy, setBusy] = useState<number | null>(null);
  const [openTx, setOpenTx] = useState<number | null>(null);
  const [editItem, setEditItem] = useState<Row | null>(null);
  const [preset, setPreset] = useState<Row | undefined>(undefined);
  const [addonFor, setAddonFor] = useState<number | null>(null);
  const [delLine, setDelLine] = useState<Row | null>(null);
  const removeAddon = async (ln: Row) => {
    setDelLine(null);
    try { await api('delete', `/agreement-lines/${model}/${ln.line_id}`); notify(`${ln.agreement_no} deleted`, true); await heads.reload(); }
    catch (e) { notify(errMsg(e)); }
  };
  const T = model === 'transport';
  const bType = T ? 'transport' : 'storage';
  const seedData = useB<Row>(`/seed?month=${month}`, { lines: [] });
  const seeded = useMemo(() => {
    const m: Record<number, Row> = {};
    (seedData.data.lines as Row[]).filter((r) => r.type === bType).forEach((r) => { m[r.line_id] = r; });
    return m;
  }, [seedData.data, bType]);
  const seed = async (ln: Row, refresh = false) => {
    setBusy(ln.line_id);
    try {
      const r = await bapi('post', '/seed', { month, picks: [{ type: bType, line_id: ln.line_id }], refresh });
      const t = r.created?.[0];
      notify(t ? `${ln.agreement_no} ${refresh ? 're-seeded' : 'seeded'} for ${monthText(month)}: ${t.txn_no}` : 'Already seeded', true);
      await seedData.reload();
    } catch (e) { notify(errMsg(e)); }
    setBusy(null);
  };
  const pickModel = (m: Model) => { setModel(m); setAdding(null); window.history.replaceState(null, '', '#admin-agreements:' + m); };

  const shown = useMemo(() => heads.data.map((h) => {
    const lines: Row[] = h.lines;
    const keep = lines.filter((ln) => (inactive || ln.is_active) && (!kind || ln.kind === kind) && matches(h, ln, q, o, model, lines));
    return { ...h, shownLines: keep } as Row;
  }).filter((h) => (!city || String(h.city_id) === city) && (!running || runningIn(h, month))
    && (h.shownLines.length || (!q && !kind && (inactive || h.is_active)))),
  [heads.data, q, city, kind, inactive, o, model, running, month]);
  const seedable = (ln: Row) => ln.kind === 'contract' && ln.line_type !== 'addon' && ln.is_active;
  const monthLines = shown.flatMap((h) => (h.shownLines as Row[]).filter(seedable));
  const done = monthLines.filter((ln) => seeded[ln.line_id]?.txn_id);
  const valueOf = (ln: Row) => Number(seeded[ln.line_id]?.month_value ?? (ln.rate != null && ln.commit_qty != null ? ln.rate * ln.commit_qty : 0));
  const sumOf = (ls: Row[]) => ls.reduce((a, ln) => a + valueOf(ln), 0);

  const all = heads.data.flatMap((h) => (h.lines as Row[]).filter((l) => l.is_active && l.line_type !== 'addon'));
  const nC = all.filter((l) => l.kind === 'contract').length;

  const saveLine = async (ln: Row, field: string, value: any) => {
    try {
      const r = await api<Row>('put', `/agreement-lines/${model}/${ln.line_id}`, { [field]: value });
      const ren: Row[] = r?.renamed || [];
      notify(ren.length ? `Reclassified: ${ren.map((x) => `${x.from} → ${x.to}`).join(', ')}` : 'Saved', true);
      await heads.reload(); if (ren.length) seedData.reload();
    } catch (e) { notify(errMsg(e)); await heads.reload(); }
  };
  const saveHead = async (h: Row, field: string, value: any) => {
    try {
      await api('put', `/agreements/${model}/${h.agreement_id}`, { [field]: value });
      notify('Saved', true); await heads.reload();
    } catch (e) { notify(errMsg(e)); await heads.reload(); }
  };

  const kmOpts = lookupOpts(o, 'included_km', 'T'); const hrOpts = lookupOpts(o, 'included_hours', 'T');
  const cityOpts: Opt[] = o.cities.map((c) => [c.city_name, c.city_name]);
  const lineCols: Col[] = [
    { field: 'commit_qty', label: 'Committed', type: 'number', width: 90, tip: 'Committed quantity a month. Add-ons: leave empty when it is not fixed; it is then charged at this rate when performed' },
    { field: 'billing_cycle', label: 'Cycle', type: 'select', options: CYCLES, width: 130, editable: (r) => r.line_type !== 'addon' },
    ...(T ? [{ field: 'trip_km', label: 'Km a trip', type: 'number' as const, width: 80, editable: (r: Row) => r.line_type !== 'addon', tip: 'Inter-city trip km (both ways) the rate is agreed on' },
      { field: 'from_city', label: 'From', type: 'select' as const, editable: (r: Row) => r.line_type !== 'addon', options: cityOpts, blank: '', width: 110 },
      { field: 'to_city', label: 'To', type: 'text' as const, editable: (r: Row) => r.line_type !== 'addon', width: 110 },
      { field: 'incl_km', label: 'Km', type: 'select' as const, editable: (r: Row) => r.line_type !== 'addon', options: kmOpts, blank: 'standard', width: 120, tip: 'Included km: blank = the service terms' },
      { field: 'incl_hours', label: 'Hours', type: 'select' as const, editable: (r: Row) => r.line_type !== 'addon', options: hrOpts, blank: 'standard', width: 110 }] : []),
  ];
  const cell = (ln: Row, c: Col) => <EditCell lazy col={c} row={ln} onSave={(v) => saveLine(ln, c.field, v)} />;
  const err = [opts, heads, rates, bundles].map((x) => x.error).find(Boolean);
  let total = 0;

  return (
    <>
      <PageTitle title="Agreements" hint={<>What each customer agreed: a <b>header</b> per customer × warehouse (dates, cancellation penalty) and
        <b> lines</b>: a bundle as it is (locked) or built <b>a-la-carte</b> from the same components; add-ons sit under their contract and are
        invoiced with it. <b>C</b> = contract (booked in advance, committed quantity), <b>A</b> = rate agreement (charged on actuals). The discount
        is the agreed rate against the city card; rows with no city rate stay at the agreed rate.</>}>
        <ToggleButtonGroup size="small" exclusive value={model} onChange={(_, m) => m && pickModel(m)}>
          <ToggleButton value="transport">Transport</ToggleButton>
          <ToggleButton value="warehouse">Warehouse</ToggleButton>
        </ToggleButtonGroup>
      </PageTitle>
      {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}
      <Section title={`${T ? 'Transport' : 'Warehouse'} agreements`} action={
        <Typography variant="body2" color="text.secondary">{heads.data.length} customers × warehouses · {nC} contracts (C), {all.length - nC} rate agreements (A)</Typography>}>
        <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 1.5, flexWrap: 'wrap', rowGap: 1 }}>
          <TextField size="small" placeholder="Search A37 / C153, customer, city or item" value={q} onChange={(e) => setQ(e.target.value)} sx={{ width: 300 }} />
          <TextField select size="small" value={city} onChange={(e) => setCity(e.target.value)} sx={{ width: 160 }} SelectProps={{ displayEmpty: true }}>
            <MenuItem value=""><em>All cities</em></MenuItem>
            {o.cities.map((c) => <MenuItem key={c.city_id} value={String(c.city_id)}>{c.city_name}</MenuItem>)}
          </TextField>
          <TextField select size="small" value={kind} onChange={(e) => setKind(e.target.value)} sx={{ width: 230 }} SelectProps={{ displayEmpty: true }}>
            <MenuItem value=""><em>Contracts and rate agreements</em></MenuItem>
            {KINDS.map(([k, l]) => <MenuItem key={k} value={k}>{l}</MenuItem>)}
          </TextField>
          <TextField size="small" type="month" label="Month" value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} InputLabelProps={{ shrink: true }} sx={{ width: 170 }} />
          <FormControlLabel control={<Switch size="small" checked={running} onChange={(e) => setRunning(e.target.checked)} />} label={`Running in ${monthText(month)} only`} />
          <FormControlLabel control={<Switch size="small" checked={dates} onChange={(e) => setDates(e.target.checked)} />} label="Contract dates" />
          <FormControlLabel control={<Switch size="small" checked={inactive} onChange={(e) => setInactive(e.target.checked)} />} label="Inactive lines" />
        </Stack>
        <Alert severity={done.length === monthLines.length && monthLines.length ? 'success' : 'info'} sx={{ mb: 1.5 }}>
          <b>{monthText(month)}</b>: {monthLines.length} running contract(s) shown, worth {rupees(sumOf(monthLines))} ·
          seeded {done.length} ({rupees(done.reduce((a, ln) => a + Number(seeded[ln.line_id].txn_amount || 0), 0))}) ·
          not seeded {monthLines.length - done.length} ({rupees(sumOf(monthLines.filter((ln) => !seeded[ln.line_id]?.txn_id)))}).
          <b> Seed</b> makes the contract's transaction for the month (committed quantity × agreed rate + its committed add-ons) in the
          {T ? ' transport' : ' storage'} transactions; ↻ rebuilds it from the agreement while it is not completed.
        </Alert>
        <TableContainer sx={{ border: '1px solid', borderColor: 'grey.200', borderRadius: 1, maxHeight: 700 }}>
          <Table size="small" stickyHeader>
            <TableHead>
              <TableRow>
                {['No.', 'Item / add-on', 'Kind', 'Agreed ₹', 'City card', 'Discount', ...lineCols.map((c) => c.label), 'Value', 'Active', `Seed · ${monthText(month)}`].map((l) => (
                  <TableCell key={l} sx={{ fontWeight: 600, bgcolor: 'grey.50', whiteSpace: 'nowrap' }}>{l}</TableCell>))}
              </TableRow>
            </TableHead>
            <TableBody>
              {shown.map((h) => (
                <React.Fragment key={h.agreement_id}>
                  <TableRow sx={{ bgcolor: 'grey.100' }}>
                    <TableCell colSpan={9 + lineCols.length} sx={{ py: 0.75 }}>
                      <Stack direction="row" spacing={1.5} alignItems="center" sx={{ flexWrap: 'wrap' }}>
                        <Typography variant="body2" sx={{ fontWeight: 700 }}>{h.brand_name}</Typography>
                        <Chip size="small" label={h.customer_code} />
                        <Typography variant="body2">{h.warehouse_name} · {h.city_name}</Typography>
                        <Typography variant="caption" color="text.secondary">{h.code}</Typography>
                        {dates && <>
                          <Box sx={{ width: 150 }}><EditCell lazy col={{ field: 'start_date', label: 'Start', type: 'date' }} row={h} onSave={(v) => saveHead(h, 'start_date', v)} /></Box>
                          <Typography variant="caption">to</Typography>
                          <Box sx={{ width: 150 }}><EditCell lazy col={{ field: 'end_date', label: 'End', type: 'date' }} row={h} onSave={(v) => saveHead(h, 'end_date', v)} /></Box>
                          <Box sx={{ width: 170 }}><EditCell lazy col={{ field: 'penalty', label: 'Penalty', placeholder: 'Cancellation penalty' }} row={h} onSave={(v) => saveHead(h, 'penalty', v)} /></Box>
                        </>}
                        <Box sx={{ flex: 1 }} />
                        <Button size="small" onClick={() => setAdding(adding === h.agreement_id ? null : h.agreement_id)}>{adding === h.agreement_id ? 'Close' : '+ Line'}</Button>
                      </Stack>
                      {adding === h.agreement_id && <LineAdder model={model} head={h} o={o} bundles={bundles.data} notify={notify} onAdded={heads.reload} />}
                    </TableCell>
                  </TableRow>
                  {(h.shownLines as Row[]).map((ln) => {
                    const card = cardOf(ln, h.city_id, rates.data, bundles.data, model);
                    const disc = card && ln.rate != null && !card.perKm ? ((ln.rate - card.amount) / card.amount) * 100 : null;
                    const value = ln.rate != null && ln.commit_qty != null && ln.kind === 'contract' ? ln.rate * ln.commit_qty : null;
                    if (value && ln.is_active) total += value;
                    const sub = ln.line_type === 'addon';
                    return (
                      <React.Fragment key={ln.line_id}>
                      <TableRow sx={{ opacity: ln.is_active ? 1 : 0.45 }}>
                        <TableCell sx={{ whiteSpace: 'nowrap', fontWeight: sub ? 400 : 600, pl: sub ? 4 : 2 }}>{ln.agreement_no}</TableCell>
                        <TableCell sx={{ minWidth: 220 }}>
                          <Stack direction="row" spacing={0.5} alignItems="center">
                            <Tooltip title={ln.line_type === 'bundle' ? (bundles.data.find((b) => b.code === ln.bundle_code)?.name || '') : ln.line_type}>
                              <span>{describeLine(ln, o, model)}</span>
                            </Tooltip>
                            {ln.line_type === 'a-la-carte' && (() => {
                              const same = bundlesMatching(ln, bundles.data, model);
                              return same.length ? (
                                <Tooltip title={`Same components as bundle ${same[0].code} (${same[0].name}): click to reclassify`}>
                                  <Chip size="small" color="info" variant="outlined" label={`= ${same[0].code}`} clickable
                                    onClick={() => { setPreset({ line_type: 'bundle', bundle_code: same[0].code }); setEditItem(ln); }} />
                                </Tooltip>) : null;
                            })()}
                            {ln.note && <Tooltip title={ln.note}><InfoOutlined sx={{ fontSize: 15, color: 'text.secondary' }} /></Tooltip>}
                            {!sub && (
                              <Tooltip title="Add an add-on under this line">
                                <Button size="small" sx={{ minWidth: 0, px: 0.5, opacity: 0.6 }} onClick={() => setAddonFor(addonFor === ln.line_id ? null : ln.line_id)}>
                                  <AddCircleOutline sx={{ fontSize: 16 }} /></Button>
                              </Tooltip>
                            )}
                            {sub && (
                              <Tooltip title="Delete this add-on (one already billed can only be switched off)">
                                <Button size="small" color="error" sx={{ minWidth: 0, px: 0.5, opacity: 0.6 }} onClick={() => setDelLine(ln)}>
                                  <DeleteOutline sx={{ fontSize: 16 }} /></Button>
                              </Tooltip>
                            )}
                            <Tooltip title="Change the item (keeps the number, rate and terms)">
                              <Button size="small" sx={{ minWidth: 0, px: 0.5, opacity: 0.6 }} onClick={() => { setPreset(undefined); setEditItem(ln); }}><Edit sx={{ fontSize: 16 }} /></Button>
                            </Tooltip>
                          </Stack>
                        </TableCell>
                        <TableCell sx={{ width: 150 }}>{sub ? <Typography variant="caption" color="text.secondary">with its contract</Typography>
                          : cell(ln, { field: 'kind', label: 'Kind', type: 'select', options: KINDS })}</TableCell>
                        <TableCell sx={{ width: 100 }}>{cell(ln, { field: 'rate', label: 'Agreed', type: 'number', placeholder: 'as billed' })}</TableCell>
                        <TableCell sx={{ whiteSpace: 'nowrap', textAlign: 'right' }}>{card ? `${rupees(card.amount)}${card.perKm ? '/km' : ''}` : '—'}</TableCell>
                        <TableCell sx={{ whiteSpace: 'nowrap', textAlign: 'right', color: disc == null ? 'text.secondary' : disc < 0 ? 'error.main' : 'success.main' }}>
                          {disc == null ? (ln.rate == null ? 'as billed' : 'fixed rate') : `${disc > 0 ? '+' : ''}${disc.toFixed(1)}%`}
                        </TableCell>
                        {lineCols.map((c) => <TableCell key={c.field} sx={{ width: c.width, minWidth: c.width }}>{cell(ln, c)}</TableCell>)}
                        <TableCell sx={{ textAlign: 'right', whiteSpace: 'nowrap', color: value == null ? 'text.secondary' : undefined }}>{value != null ? rupees(value) : sub && ln.commit_qty == null ? 'as performed' : ''}</TableCell>
                        <TableCell>{cell(ln, { field: 'is_active', label: 'Active', type: 'bool' })}</TableCell>
                        <TableCell sx={{ whiteSpace: 'nowrap' }}>{seedable(ln) && (() => {
                          const s = seeded[ln.line_id];
                          if (s?.txn_id) return (
                            <Stack direction="row" spacing={0.5} alignItems="center">
                              <Tooltip title={s.txn_status === 'draft' ? 'In progress: open it' : `${s.txn_status}: open it`}>
                                <Chip size="small" clickable onClick={() => setOpenTx(s.txn_id)} label={`${s.txn_no} · ${rupees(s.txn_amount)}`}
                                  color={s.txn_status === 'completed' ? 'success' : s.txn_status === 'cancelled' ? 'default' : 'primary'}
                                  variant={s.txn_status === 'draft' ? 'outlined' : 'filled'} />
                              </Tooltip>
                              {s.txn_status !== 'completed' && (
                                <Tooltip title="Seed again from the agreement as it is now (rate, committed, add-ons)">
                                  <span><Button size="small" sx={{ minWidth: 0, px: 0.5 }} disabled={busy === ln.line_id} onClick={() => seed(ln, true)}><Refresh fontSize="small" /></Button></span>
                                </Tooltip>
                              )}
                            </Stack>
                          );
                          const off = !runningIn(h, month);
                          return (
                            <Tooltip title={off ? `The agreement is not running in ${monthText(month)}` : `Make ${ln.agreement_no}'s ${monthText(month)} transaction`}>
                              <span><Button size="small" variant="outlined" disabled={off || busy === ln.line_id} onClick={() => seed(ln)}>Seed</Button></span>
                            </Tooltip>
                          );
                        })()}</TableCell>
                      </TableRow>
                      {addonFor === ln.line_id && <AddonAdder model={model} head={h} parent={ln} o={o} cols={9 + lineCols.length}
                        onClose={() => setAddonFor(null)} onAdded={(no) => { notify(`Added ${no} under ${ln.agreement_no}`, true); setAddonFor(null); heads.reload(); }} />}
                      </React.Fragment>
                    );
                  })}
                </React.Fragment>
              ))}
              <TableRow sx={{ bgcolor: 'grey.100' }}>
                <TableCell colSpan={6 + lineCols.length} sx={{ fontWeight: 700 }}>Total committed (contracts shown, rate × committed)</TableCell>
                <TableCell sx={{ fontWeight: 700, textAlign: 'right', whiteSpace: 'nowrap' }}>{rupees(total)}</TableCell>
                <TableCell /><TableCell />
              </TableRow>
            </TableBody>
          </Table>
        </TableContainer>
        <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 1.5 }}>
          <Typography variant="body2" sx={{ fontWeight: 600 }}>New agreement:</Typography>
          <TextField select size="small" value={nh.brand_id ?? ''} onChange={(e) => setNh({ ...nh, brand_id: e.target.value })} sx={{ width: 260 }} SelectProps={{ displayEmpty: true }}>
            <MenuItem value=""><em>Customer…</em></MenuItem>
            {o.customers.map((c) => <MenuItem key={c.brand_id} value={c.brand_id}>{c.customer_code} · {c.brand_name}</MenuItem>)}
          </TextField>
          <TextField select size="small" value={nh.warehouse_id ?? ''} onChange={(e) => setNh({ ...nh, warehouse_id: e.target.value })} sx={{ width: 220 }} SelectProps={{ displayEmpty: true }}>
            <MenuItem value=""><em>Warehouse…</em></MenuItem>
            {o.warehouses.map((w) => <MenuItem key={w.warehouse_id} value={w.warehouse_id}>{w.warehouse_name} · {w.city_name}</MenuItem>)}
          </TextField>
          <Button size="small" variant="contained" disabled={!nh.brand_id || !nh.warehouse_id} onClick={async () => {
            try {
              const r = await api<Row>('post', `/agreements/${model}`, nh);
              notify(`Added ${r.code}: add its lines with + Line`, true); setNh({}); await heads.reload(); setAdding(r.agreement_id);
            } catch (e) { notify(errMsg(e)); }
          }}>Add</Button>
        </Stack>
      </Section>
      <Dialog open={!!delLine} onClose={() => setDelLine(null)}>
        <DialogTitle>Delete {delLine?.agreement_no}?</DialogTitle>
        <DialogContent><Typography>The add-on {delLine ? describeLine(delLine, o, model).replace(/^\+ /, '') : ''} is removed from its line.
          One already on a billing transaction, trip or quote is kept: switch it off (Active) instead.</Typography></DialogContent>
        <DialogActions><Button onClick={() => setDelLine(null)}>Keep it</Button>
          <Button color="error" variant="contained" onClick={() => delLine && removeAddon(delLine)}>Delete</Button></DialogActions>
      </Dialog>
      {editItem && <ItemEditor model={model} line={editItem} o={o} bundles={bundles.data} preset={preset} onClose={() => setEditItem(null)}
        onSaved={() => { notify(`${editItem.agreement_no}: item changed`, true); setEditItem(null); heads.reload(); seedData.reload(); }} />}
      <TxnDialog type={bType} id={openTx} onClose={() => setOpenTx(null)} onChanged={seedData.reload} addons={T ? o.transport_addons : o.warehouse_addons} />
      {notice}
    </>
  );
};

export default AgreementsPage;
