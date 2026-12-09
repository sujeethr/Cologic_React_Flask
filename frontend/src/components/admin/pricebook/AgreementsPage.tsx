import React, { useEffect, useMemo, useState } from 'react';
import {
  Alert, Box, Button, Chip, MenuItem, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow,
  TextField, ToggleButton, ToggleButtonGroup, Tooltip, Typography,
} from '@mui/material';
import { AddCircleOutline, DeleteOutline, Edit, History, InfoOutlined, Refresh } from '@mui/icons-material';
import { Dialog, DialogActions, DialogContent, DialogTitle } from '@mui/material';
import { api, Col, EditCell, errMsg, lookupOpts, nameOf, Opt, Options, PageTitle, Row, rupees, Section, useLoad, useNotice, useOptions } from './kit';
import { bapi, monthText, thisMonth, useB } from '../../billing/bkit';
import TxnDialog from '../../billing/TxnDialog';
import AgreementImportDialog from './AgreementImportDialog';

/** Is the agreement running in the month (its dates cover any day of it; no date = open)? */
const runningIn = (h: Row, month: string): boolean => {
  const first = `${month}-01`;
  const d = new Date(`${month}-01T00:00:00`); d.setMonth(d.getMonth() + 1); d.setDate(0);
  const last = `${month}-${String(d.getDate()).padStart(2, '0')}`;
  return (!h.end_date || String(h.end_date).slice(0, 10) >= first) && (!h.start_date || String(h.start_date).slice(0, 10) <= last);
};

/** Is the line version in force on any day of the month (its from / to dates; empty = open)? */
const lineIn = (ln: Row, month: string): boolean => runningIn({ start_date: ln.from_date, end_date: ln.to_date }, month);
const today = () => new Date().toISOString().slice(0, 10);
const inForce = (ln: Row, day: string): boolean =>
  (!ln.from_date || String(ln.from_date).slice(0, 10) <= day) && (!ln.to_date || String(ln.to_date).slice(0, 10) >= day);
const dmy = (d: any) => (d ? new Date(`${String(d).slice(0, 10)}T00:00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : '');

type Model = 'transport' | 'warehouse';
const CYCLES: Opt[] = [['Monthly', 'Monthly'], ['Every 10 days', 'Every 10 days'], ['Weekly', 'Weekly'], ['Per trip', 'Per trip']];
const KINDS: Opt[] = [['contract', 'Contract (C)'], ['rate', 'Rate agreement (A)']];
const OTHER = '__other';   // 'Other…' in the included km / hours lists: a typed value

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

/** Change a line: correct this version in place (item only, number / rate / terms kept), or start a new version from a date
 * (rate, committed quantity, item, note): the old version is closed the day before and kept as history. */
const ItemEditor: React.FC<{ model: Model; line: Row; o: Options; bundles: Row[]; preset?: Row; versioning: boolean; onClose: () => void;
  onSaved: (msg: string) => void }> =
  ({ model, line, o, bundles, preset, versioning, onClose, onSaved }) => {
    const T = model === 'transport';
    const addon = line.line_type === 'addon';
    const [v, setV] = useState<Row>({ line_type: line.line_type, bundle_code: line.bundle_code || '', service: line.service || '',
      duration: line.duration || '', resource_code: line.resource_code || '', temperature: line.temperature || '', addon_code: line.addon_code || '',
      ...(preset || {}) });
    const same = v.line_type === 'a-la-carte' ? bundlesMatching(v, bundles, model) : [];
    const [err, setErr] = useState('');
    const [ask, setAsk] = useState<Row | null>(null);
    // versioning: off while the brand's book is being set up (until tools/confirm_agreement_book.py)
    const [mode, setMode] = useState<'version' | 'correct'>(versioning && !preset ? 'version' : 'correct');
    const [nv, setNv] = useState<Row>({ effective_date: '', rate: line.rate ?? '', commit_qty: line.commit_qty ?? '', note: line.note || '' });
    const set = (k: string, x: any) => setV({ ...v, [k]: x });
    const itemKeys = ['line_type', 'bundle_code', 'service', 'duration', 'resource_code', 'temperature', 'addon_code'];
    const itemChanged = itemKeys.some((k) => String(v[k] ?? '') !== String(line[k] ?? ''));
    const newKind = addon ? line.kind : Number(nv.commit_qty || 0) > 0 ? 'contract' : 'rate';
    const saveVersion = async () => {
      try {
        const body: Row = { effective_date: nv.effective_date, rate: nv.rate, note: nv.note };
        if (!addon) body.commit_qty = nv.commit_qty;
        if (itemChanged) itemKeys.forEach((k) => { body[k] = v[k]; });
        const r = await api<Row>('post', `/agreement-lines/${model}/${line.line_id}/version`, body);
        onSaved(`${r.closed} closed ${dmy(new Date(new Date(`${r.from}T00:00:00`).getTime() - 86400000).toISOString())}; ${r.agreement_no} from ${dmy(r.from)}`
          + (r.addons?.length ? ` (add-ons ${r.addons.join(', ')} follow)` : ''));
      } catch (e) { setErr(errMsg(e)); }
    };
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
        onSaved(`${line.agreement_no}: item corrected`);
      } catch (e) { setErr(errMsg(e)); }
    };
    const u = ask || {};
    return (
      <Dialog open onClose={onClose} maxWidth="md" fullWidth>
        <DialogTitle>Change {line.agreement_no}</DialogTitle>
        <DialogContent>
          <ToggleButtonGroup size="small" exclusive value={mode} onChange={(_, x) => x && setMode(x)} sx={{ mb: 2 }}>
            <ToggleButton value="version" disabled={!versioning}>New version from a date{versioning ? '' : ' (off during set-up)'}</ToggleButton>
            <ToggleButton value="correct">Correct this version (a mistake)</ToggleButton>
          </ToggleButtonGroup>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            Now: <b>{describeLine(line, o, model)}</b> at <b>{line.rate != null ? rupees(line.rate) : 'as billed'}</b>
            {line.commit_qty != null ? <>, committed <b>{line.commit_qty}</b></> : ''}
            {line.from_date || line.to_date ? <> · in force {line.from_date ? `from ${dmy(line.from_date)}` : 'from the start'}{line.to_date ? ` to ${dmy(line.to_date)}` : ''}</> : ''}.{' '}
            {mode === 'version'
              ? <>The business changed from a date: this version is closed the day before and kept (transactions before keep it); the new
                version starts on the date. A rate, the item, or committed ↔ actuals (contract ↔ rate agreement) can change.</>
              : <>Fix what was entered wrong, for the whole life of this version. The number, rate, committed quantity and terms stay
                (edit those in the table).</>}
          </Typography>
          {mode === 'version' && (
            <Stack direction="row" spacing={1.5} sx={{ mb: 2, flexWrap: 'wrap', rowGap: 1.5 }} alignItems="center">
              <TextField size="small" type="date" label="Takes effect on" value={nv.effective_date} InputLabelProps={{ shrink: true }}
                onChange={(e) => setNv({ ...nv, effective_date: e.target.value })} sx={{ width: 170 }} />
              <TextField size="small" label="Agreed ₹" value={nv.rate} onChange={(e) => setNv({ ...nv, rate: e.target.value })} sx={{ width: 130 }}
                placeholder="as billed" InputLabelProps={{ shrink: true }} />
              {!addon && <TextField size="small" label="Committed" value={nv.commit_qty} onChange={(e) => setNv({ ...nv, commit_qty: e.target.value })}
                sx={{ width: 120 }} placeholder="actuals" InputLabelProps={{ shrink: true }} />}
              {!addon && <Chip size="small" color={newKind === 'contract' ? 'primary' : 'default'}
                label={newKind === 'contract' ? 'Contract (C): committed' : 'Rate agreement (A): on actuals'} />}
              <TextField size="small" label="Note" value={nv.note} onChange={(e) => setNv({ ...nv, note: e.target.value })} sx={{ flex: 1, minWidth: 260 }} />
            </Stack>
          )}
          {mode === 'version' && <Typography variant="caption" color="text.secondary">Item (change it only if the service itself changes):</Typography>}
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
          {ask && mode === 'correct' && (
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
          {mode === 'version'
            ? <Button variant="contained" disabled={!nv.effective_date} onClick={saveVersion}>Start the new version</Button>
            : ask ? <Button variant="contained" color="warning" onClick={() => save(true)}>Change anyway</Button>
              : <Button variant="contained" disabled={!itemChanged} onClick={() => save()}>Save the correction</Button>}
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
  const [adding, setAdding] = useState<number | null>(null);
  const [nh, setNh] = useState<Row>({});
  const [month, setMonth] = useState(thisMonth());
  const [busy, setBusy] = useState<number | null>(null);
  const [importing, setImporting] = useState(false);
  const [openTx, setOpenTx] = useState<number | null>(null);
  const [editItem, setEditItem] = useState<Row | null>(null);
  const [preset, setPreset] = useState<Row | undefined>(undefined);
  const [addonFor, setAddonFor] = useState<number | null>(null);
  const [delLine, setDelLine] = useState<Row | null>(null);
  const [delUse, setDelUse] = useState<string[] | null>(null);   // where the add-on is used (null = still checking)
  useEffect(() => {
    setDelUse(null);
    if (!delLine) return;
    api<Row>('get', `/agreement-lines/${model}/${delLine.line_id}/usage`).then((u) => setDelUse([
      ...((u?.txns as Row[]) || []).map((t) => `billing ${t.txn_no}`),
      ...(u?.trips ? [`${u.trips} trip(s)`] : []), ...(u?.quotes ? [`${u.quotes} quote(s)`] : []),
    ])).catch(() => setDelUse([]));   // a main line's add-ons are checked by the server when deleting
  }, [delLine, model]);
  const [openHist, setOpenHist] = useState<Record<number, boolean>>({});
  // a brand's book is set up until confirmed (tools/confirm_agreement_book.py): edits correct in place and main lines can be deleted;
  // once confirmed, changes are versions
  const vers = useLoad<Row>('/agreement-versioning', { all: false, confirmed: {} });
  const bookOn = (brandId: any) => !!vers.data.all || !!vers.data.confirmed?.[String(brandId)];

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
    const keep = lines.filter((ln) => ln.is_active && (!kind || ln.kind === kind) && matches(h, ln, q, o, model, lines)
      && (openHist[ln.line_no] || lineIn(ln, month)));
    // a line's versions together (oldest first), each version's add-ons right under it
    const top = (l: Row) => (l.parent_line_id ? lines.find((p) => p.line_id === l.parent_line_id) || l : l);
    const key = (l: Row) => { const t = top(l); return [t.line_no, String(t.from_date || ''), l.parent_line_id ? 1 : 0, l.line_no, String(l.from_date || '')]; };
    keep.sort((a, b) => { const x = key(a), y = key(b); for (let i = 0; i < x.length; i++) { if (x[i] < y[i]) return -1; if (x[i] > y[i]) return 1; } return 0; });
    return { ...h, shownLines: keep } as Row;
  }).filter((h) => (!city || String(h.city_id) === city) && runningIn(h, month)
    && (h.shownLines.length || (!q && !kind && h.is_active))),
  [heads.data, q, city, kind, o, model, month, openHist]);
  /** All versions of each line number (oldest first) across the page. */
  const versions = useMemo(() => {
    const m: Record<number, Row[]> = {};
    heads.data.forEach((h) => (h.lines as Row[]).forEach((l) => { (m[l.line_no] = m[l.line_no] || []).push(l); }));
    Object.values(m).forEach((vs) => vs.sort((a, b) => String(a.from_date || '').localeCompare(String(b.from_date || ''))));
    return m;
  }, [heads.data]);
  const seedable = (ln: Row) => ln.kind === 'contract' && ln.line_type !== 'addon' && ln.is_active;
  const monthLines = shown.flatMap((h) => (h.shownLines as Row[]).filter(seedable));
  const done = monthLines.filter((ln) => seeded[ln.line_id]?.txn_id);
  const valueOf = (ln: Row) => Number(seeded[ln.line_id]?.month_value ?? (ln.rate != null && ln.commit_qty != null ? ln.rate * ln.commit_qty : 0));
  const sumOf = (ls: Row[]) => ls.reduce((a, ln) => a + valueOf(ln), 0);

  const all = heads.data.flatMap((h) => (h.lines as Row[]).filter((l) => l.is_active && l.line_type !== 'addon' && inForce(l, today())));
  const nC = all.filter((l) => l.kind === 'contract').length;

  const saveLine = async (ln: Row, field: string, value: any) => {
    if (value === OTHER) {      // a value not in the list: typed, its lookup is added by the server
      const km = field === 'incl_km';
      const t = window.prompt(km ? 'Included km a month (e.g. 10000)' : 'Included hours a day (e.g. 12)');
      if (!t || !/^\d[\d,]*$/.test(t.trim())) { await heads.reload(); return; }
      value = t.trim(); await saveLineRaw(ln, { [field]: value, [field + '_per']: km ? 'month' : 'day' }); await opts.reload(); return;
    }
    await saveLineRaw(ln, { [field]: value });
  };
  const saveLineRaw = async (ln: Row, body: Row) => {
    try {
      const r = await api<Row>('put', `/agreement-lines/${model}/${ln.line_id}`, body);
      const ren: Row[] = r?.renamed || [];
      notify(ren.length ? `Reclassified: ${ren.map((x) => `${x.from} → ${x.to}`).join(', ')}` : 'Saved', true);
      await heads.reload(); if (ren.length) seedData.reload();
    } catch (e) { notify(errMsg(e)); await heads.reload(); }
  };

  const kmOpts: Opt[] = [...lookupOpts(o, 'included_km', 'T'), [OTHER, 'Other…']];
  const hrOpts: Opt[] = [...lookupOpts(o, 'included_hours', 'T'), [OTHER, 'Other…']];
  const cityOpts: Opt[] = o.cities.map((c) => [c.city_name, c.city_name]);
  const lineCols: Col[] = [
    { field: 'commit_qty', label: 'Committed', type: 'number', width: 90, tip: 'Committed quantity a month. Add-ons: leave empty when it is not fixed; it is then charged at this rate when performed' },
    { field: 'billing_cycle', label: 'Cycle', type: 'select', options: CYCLES, width: 130, editable: (r) => r.line_type !== 'addon' },
    { field: 'from_date', label: 'Valid from', type: 'date', width: 120, tip: 'Line in force from (empty = the agreement start). A price change: end the old line, add a new one from the next day' },
    { field: 'to_date', label: 'Valid to', type: 'date', width: 120, tip: 'Line in force until (empty = open-ended)' },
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
      <PageTitle title="Agmt & Contracts" hint={<>What each brand agreed: a <b>header</b> per brand × warehouse (dates, cancellation penalty) and
        <b> lines</b>: a bundle as it is (locked) or built <b>a-la-carte</b> from the same components; add-ons sit under their contract and are
        invoiced with it. <b>C</b> = contract (booked in advance, committed quantity), <b>A</b> = rate agreement (charged on actuals). The discount
        is the agreed rate against the city card; rows with no city rate stay at the agreed rate.</>}>
        <ToggleButtonGroup size="small" exclusive value={model} onChange={(_, m) => m && pickModel(m)}>
          <ToggleButton value="transport">Transport</ToggleButton>
          <ToggleButton value="warehouse">Storage</ToggleButton>
        </ToggleButtonGroup>
        <Tooltip title="Build the book as on 30 Sep 2026 from the price book form (the sheet + October bills), one brand at a time">
          <Button variant="outlined" size="small" sx={{ ml: 1 }} onClick={() => setImporting(true)}>Import</Button>
        </Tooltip>
      </PageTitle>
      <AgreementImportDialog open={importing} onClose={() => setImporting(false)} onDone={() => { heads.reload(); }} />
      {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}
      <Section title={`${T ? 'Transport' : 'Storage'} agreements`} action={
        <Typography variant="body2" color="text.secondary">{heads.data.length} customers × warehouses · {nC} contracts (C), {all.length - nC} rate agreements (A)</Typography>}>
        <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 1.5, flexWrap: 'wrap', rowGap: 1 }}>
          <TextField size="small" placeholder="Search A37 / C153, brand, city or item" value={q} onChange={(e) => setQ(e.target.value)} sx={{ width: 300 }} />
          <TextField select size="small" value={city} onChange={(e) => setCity(e.target.value)} sx={{ width: 160 }} SelectProps={{ displayEmpty: true }}>
            <MenuItem value=""><em>All cities</em></MenuItem>
            {o.cities.map((c) => <MenuItem key={c.city_id} value={String(c.city_id)}>{c.city_name}</MenuItem>)}
          </TextField>
          <TextField select size="small" value={kind} onChange={(e) => setKind(e.target.value)} sx={{ width: 230 }} SelectProps={{ displayEmpty: true }}>
            <MenuItem value=""><em>Contracts and rate agreements</em></MenuItem>
            {KINDS.map(([k, l]) => <MenuItem key={k} value={k}>{l}</MenuItem>)}
          </TextField>
          <TextField size="small" type="month" label="Month" value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} InputLabelProps={{ shrink: true }} sx={{ width: 170 }} />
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
                        <Typography variant="body2" sx={{ fontWeight: 700 }}>{h.brand_name}
                          {h.customer_code && <Tooltip title="Brand code (Admin › Brands)">
                            <Typography component="span" variant="caption" color="text.secondary" sx={{ fontWeight: 400, ml: 0.75 }}>brand {h.customer_code}</Typography>
                          </Tooltip>}</Typography>
                        <Typography variant="body2">{h.warehouse_name} · {h.city_name}</Typography>
                        <Tooltip title="Agreement header number">
                          <Typography variant="caption" color="text.secondary">agreement {h.code}</Typography>
                        </Tooltip>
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
                      <TableRow sx={{ opacity: ln.is_active ? (ln.to_date && String(ln.to_date).slice(0, 10) < today() ? 0.6 : 1) : 0.45,
                        bgcolor: ln.to_date && String(ln.to_date).slice(0, 10) < today() ? 'grey.50' : undefined }}>
                        <TableCell sx={{ whiteSpace: 'nowrap', fontWeight: sub ? 400 : 600, pl: sub ? 4 : 2 }}>
                          {ln.agreement_no}
                          {(() => {
                            const vs = versions[ln.line_no] || [];
                            if (vs.length < 2) return null;
                            const i = vs.findIndex((x) => x.line_id === ln.line_id) + 1;
                            return (
                              <Tooltip title={<>{vs.map((x, k) => <div key={x.line_id}>v{k + 1} {x.agreement_no} · {x.rate != null ? rupees(x.rate) : 'as billed'}
                                {x.commit_qty != null ? ` × ${x.commit_qty}` : ''} · {x.from_date ? dmy(x.from_date) : 'start'} → {x.to_date ? dmy(x.to_date) : 'open'}</div>)}
                                <div>Click to {openHist[ln.line_no] ? 'hide' : 'show'} every version</div></>}>
                                <Chip size="small" variant="outlined" icon={<History sx={{ fontSize: 14 }} />} label={`v${i}/${vs.length}`} sx={{ ml: 0.5, height: 20 }}
                                  onClick={() => setOpenHist({ ...openHist, [ln.line_no]: !openHist[ln.line_no] })} />
                              </Tooltip>);
                          })()}
                        </TableCell>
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
                            {(sub || !bookOn(h.brand_id)) && (
                              <Tooltip title={sub ? 'Delete this add-on (one already billed can only be switched off)'
                                : 'Delete this line and its add-ons (allowed while the book is being set up)'}>
                                <Button size="small" color="error" sx={{ minWidth: 0, px: 0.5, opacity: 0.6 }} onClick={() => setDelLine(ln)}>
                                  <DeleteOutline sx={{ fontSize: 16 }} /></Button>
                              </Tooltip>
                            )}
                            <Tooltip title="Change this line: a new version from a date (rate, item, committed ↔ actuals), or correct this version">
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
                              <Tooltip title={`${s.txn_status === 'draft' ? 'In progress' : s.txn_status}: open it`
                                + (Number(s.used_lines) ? ` · used ${Number(s.used_qty)} of ${Number(ln.commit_qty)} (${s.used_lines} line(s) charged against it)` : ' · nothing charged against it yet')}>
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
        <DialogContent><Typography>
          {delUse === null ? 'Checking where it is used…'
            : delUse.length ? <>{delLine ? describeLine(delLine, o, model).replace(/^\+ /, '') : ''} is used on {delUse.join(', ')}, so it can't be
              deleted. Untick <b>Active</b> to stop using it.</>
              : <>{delLine ? describeLine(delLine, o, model).replace(/^\+ /, '') : ''} isn't used anywhere. {delLine?.line_type === 'addon' ? 'It will be removed from its line.'
                : 'The line and its add-ons will be deleted.'}</>}
        </Typography></DialogContent>
        <DialogActions><Button onClick={() => setDelLine(null)}>{delUse?.length ? 'Close' : 'Keep it'}</Button>
          {!delUse?.length && <Button color="error" variant="contained" disabled={delUse === null} onClick={() => delLine && removeAddon(delLine)}>Delete</Button>}</DialogActions>
      </Dialog>
      {editItem && <ItemEditor model={model} line={editItem} o={o} bundles={bundles.data} preset={preset}
        versioning={bookOn((heads.data.find((h) => h.agreement_id === editItem.agreement_id) || {}).brand_id)} onClose={() => setEditItem(null)}
        onSaved={(msg) => { notify(msg, true); setEditItem(null); heads.reload(); seedData.reload(); }} />}
      <TxnDialog type={bType} id={openTx} onClose={() => setOpenTx(null)} onChanged={seedData.reload} addons={T ? o.transport_addons : o.warehouse_addons} />
      {notice}
    </>
  );
};

export default AgreementsPage;
