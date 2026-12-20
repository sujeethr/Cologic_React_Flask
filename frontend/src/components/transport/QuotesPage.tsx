import React, { useEffect, useState } from 'react';
import {
  Alert, Autocomplete, Box, Button, Card, Checkbox, Chip, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel,
  IconButton, MenuItem, Stack, Switch, Table, TableBody, TableCell, TableHead, TableRow, TextField, ToggleButton,
  ToggleButtonGroup, Tooltip, Typography,
} from '@mui/material';
import { Delete, AutoFixHigh } from '@mui/icons-material';
import LocationPicker from './LocationPicker';
import {
  dateText, errMsg, PageTitle, route, Row, rupees, StageChip, tapi, TOptions, useNotice, useT, useTOptions,
} from './tkit';

const FILTERS: [string, string][] = [['Open', 'Open'], ['Followup', 'Follow-ups due'], ['Draft', 'Draft'], ['Sent', 'Sent'],
  ['Confirmed', 'Confirmed'], ['Lost', 'Lost'], ['', 'All']];

/** Transport › Quotes: the customer's enquiry priced from the price book; Confirm turns each line into a trip. */
const QuotesPage: React.FC = () => {
  const [stage, setStage] = useState('Open');
  const [search, setSearch] = useState('');
  const [mine, setMine] = useState(false);
  const list = useT<Row[]>(`/quotes?stage=${stage}&search=${encodeURIComponent(search)}&mine=${mine}`, []);
  const opts = useTOptions();
  const [open, setOpen] = useState<number | 'new' | null>(null);
  const [notice, notify] = useNotice();

  return (
    <Box>
      <PageTitle title="Quotes" hint="Price a customer's enquiry from the price book (the customer's agreement, else the Rate Card of the pickup city; else type it), send it, then Confirm: each trip on the quote goes to the Trip Board.">
        <Button variant="contained" onClick={() => setOpen('new')}>New quote</Button>
      </PageTitle>
      <Stack direction="row" spacing={2} alignItems="center" sx={{ mb: 1.5 }} flexWrap="wrap">
        <ToggleButtonGroup size="small" exclusive value={stage} onChange={(_, v) => v !== null && setStage(v)}>
          {FILTERS.map(([v, l]) => <ToggleButton key={l} value={v}>{l}</ToggleButton>)}
        </ToggleButtonGroup>
        <TextField size="small" placeholder="Search quote no, brand, contact" value={search} onChange={(e) => setSearch(e.target.value)} sx={{ width: 300 }} />
        <FormControlLabel control={<Switch checked={mine} onChange={(e) => setMine(e.target.checked)} />} label="Mine only" />
      </Stack>
      {list.error && <Alert severity="error" sx={{ mb: 1 }}>{list.error}</Alert>}
      <Card>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Quote</TableCell><TableCell>Customer</TableCell><TableCell>Contact</TableCell><TableCell>Stage</TableCell>
              <TableCell align="right">Trips</TableCell><TableCell align="right">Total</TableCell><TableCell>Follow-up</TableCell>
              <TableCell>Sales owner</TableCell><TableCell>Version</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {list.data.map((r) => {
              const due = r.followup_date && ['Draft', 'Sent'].includes(r.stage) && r.followup_date <= new Date().toISOString().slice(0, 10);
              return (
                <TableRow key={r.quote_id} hover sx={{ cursor: 'pointer' }} onClick={() => setOpen(r.quote_id)}>
                  <TableCell><b>{r.quote_no}</b></TableCell>
                  <TableCell>{r.brand_name} <Typography component="span" variant="caption" color="text.secondary">{r.customer_code}</Typography></TableCell>
                  <TableCell>{r.contact_name || '—'}</TableCell>
                  <TableCell><StageChip stage={r.stage} />{r.approval && r.approval !== 'Approved' && <Chip size="small" sx={{ ml: 0.5 }} color={r.approval === 'Pending' ? 'warning' : 'error'} label={r.approval === 'Pending' ? 'needs approval' : 'price refused'} />}{r.stage === 'Lost' && r.lost_reason && <Typography variant="caption" display="block" color="text.secondary">{r.lost_reason}</Typography>}</TableCell>
                  <TableCell align="right">{r.lines}</TableCell>
                  <TableCell align="right">{rupees(r.total_rate)}</TableCell>
                  <TableCell sx={{ color: due ? 'error.main' : undefined, fontWeight: due ? 600 : undefined }}>{dateText(r.followup_date)}</TableCell>
                  <TableCell>{r.sales_owner_email || '—'}</TableCell>
                  <TableCell>{r.version ? `v${r.version}` : '—'}</TableCell>
                </TableRow>
              );
            })}
            {!list.loading && !list.data.length && (
              <TableRow><TableCell colSpan={9}><Typography color="text.secondary" sx={{ py: 2 }}>No quotes here.</Typography></TableCell></TableRow>
            )}
          </TableBody>
        </Table>
      </Card>
      {open !== null && (
        <QuoteEditor id={open === 'new' ? null : open} options={opts.data} reloadOptions={opts.reload}
          onClose={() => { setOpen(null); list.reload(); }} notify={notify} />
      )}
      {notice}
    </Box>
  );
};

const blankLine = (): Row => ({ from_location_id: null, to_location_id: null, vehicle_type_id: '', temperature: 'TF', pickup_date: '', pickup_time: '', est_km: '', quoted_rate: '', all_inclusive: false });

const QuoteEditor: React.FC<{ id: number | null; options: TOptions; reloadOptions: () => void; onClose: () => void; notify: (m: string, ok?: boolean) => void }> =
  ({ id, options, reloadOptions, onClose, notify }) => {
    const [q, setQ] = useState<Row>({ lines: [blankLine()], sales_owner: options.me });
    const [err, setErr] = useState('');
    const [lostOpen, setLostOpen] = useState(false);
    const [addCust, setAddCust] = useState(false);
    const [busy, setBusy] = useState(false);
    const [prices, setPrices] = useState<Record<number, Row>>({});

    useEffect(() => {
      if (id) tapi('get', `/quotes/${id}`).then(setQ).catch((e) => setErr(errMsg(e)));
    }, [id]);
    const editable = !q.stage || ['Draft', 'Sent'].includes(q.stage);
    const set = (p: Row) => setQ((x) => ({ ...x, ...p }));
    const setLine = (i: number, p: Row) => setQ((x) => ({ ...x, lines: x.lines.map((l: Row, j: number) => (j === i ? { ...l, ...p } : l)) }));
    const total = (q.lines || []).reduce((s: number, l: Row) => s + (Number(l.quoted_rate) || 0), 0);

    const price = async (i: number, line: Row) => {
      if (!q.brand_id || !line.from_location_id || !line.to_location_id || !line.vehicle_type_id) {
        setErr('Pick the customer, pickup, drop and truck size to price a trip.');
        return;
      }
      try {
        const s = await tapi('post', '/suggest-rate', { ...line, brand_id: q.brand_id });
        setPrices((p) => ({ ...p, [i]: s }));
        setLine(i, {
          service: s.service, est_km: line.est_km || s.est_km || '', price_basis: s.price_basis, price_note: s.note,
          agreement_line_id: s.agreement_line_id, rate_card_id: s.rate_card_id, item_id: s.item_id, suggested_rate: s.rate,
          ...(s.rate && !line.quoted_rate ? { quoted_rate: s.rate } : {}),
        });
        setErr('');
      } catch (e) { setErr(errMsg(e)); }
    };

    const save = async () => {
      setBusy(true);
      try {
        const r = await tapi('post', '/quotes', { ...q, quote_id: q.quote_id || null });
        setQ(r);
        notify(`Saved ${r.quote_no}`, true);
        setErr('');
        return r;
      } catch (e) { setErr(errMsg(e)); return null; } finally { setBusy(false); }
    };
    const stage = async (to: string, extra: Row = {}) => {
      try {
        setQ(await tapi('post', `/quotes/${q.quote_id}/stage`, { stage: to, ...extra }));
        notify(`Quote is ${to}`, true);
        setErr('');
      } catch (e) { setErr(errMsg(e)); }
    };
    const confirm = async () => {
      const saved = editable ? await save() : q;
      if (!saved) return;
      try {
        const r = await tapi('post', `/quotes/${saved.quote_id}/confirm`);
        setQ(r.quote);
        notify(`Confirmed: ${r.trip_nos.join(', ')} on the Trip Board`, true);
      } catch (e) { setErr(errMsg(e)); }
    };

    const customer = options.customers.find((c) => c.brand_id === q.brand_id) || null;
    return (
      <Dialog open onClose={onClose} maxWidth="xl" fullWidth>
        <DialogTitle>
          <Stack direction="row" spacing={1.5} alignItems="center">
            <span>{q.quote_no || 'New quote'}</span>
            {q.stage && <StageChip stage={q.stage} />}
            {q.version ? <Chip size="small" variant="outlined" label={`version ${q.version}`} /> : null}
            <Box sx={{ flex: 1 }} />
            <Typography variant="h6">{rupees(total)}</Typography>
          </Stack>
        </DialogTitle>
        <DialogContent dividers>
          <Stack direction="row" spacing={1.5} sx={{ mb: 2 }} flexWrap="wrap" useFlexGap>
            <Stack direction="row" spacing={0.5} alignItems="center">
              <Autocomplete size="small" sx={{ width: 300 }} options={options.customers} value={customer} disabled={!editable}
                getOptionLabel={(c) => `${c.brand_name} · ${c.customer_code}`} isOptionEqualToValue={(a, b) => a.brand_id === b.brand_id}
                onChange={(_, v) => set({ brand_id: v?.brand_id || null })} renderInput={(p) => <TextField {...p} label="Customer" />} />
              {editable && <Button size="small" onClick={() => setAddCust(true)}>+ New</Button>}
            </Stack>
            <TextField size="small" label="Contact" value={q.contact_name || ''} disabled={!editable} onChange={(e) => set({ contact_name: e.target.value })} />
            <TextField size="small" label="Phone" value={q.contact_phone || ''} disabled={!editable} onChange={(e) => set({ contact_phone: e.target.value })} sx={{ width: 150 }} />
            <TextField size="small" type="date" label="Follow up on" InputLabelProps={{ shrink: true }} value={q.followup_date || ''}
              disabled={!editable} onChange={(e) => set({ followup_date: e.target.value })} />
            <TextField select size="small" label="Sales owner" value={q.sales_owner || ''} disabled={!editable} onChange={(e) => set({ sales_owner: e.target.value })} sx={{ width: 220 }}>
              {options.logins.map((l) => <MenuItem key={l.login_id} value={l.login_id}>{l.email}</MenuItem>)}
            </TextField>
            <TextField size="small" label="Note" value={q.note || ''} disabled={!editable} onChange={(e) => set({ note: e.target.value })} sx={{ flex: 1, minWidth: 200 }} />
          </Stack>

          {(q.lines || []).map((l: Row, i: number) => (
            <Card key={i} variant="outlined" sx={{ p: 1.5, mb: 1.5 }}>
              <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
                <Typography variant="subtitle2" sx={{ width: 50 }}>Trip {i + 1}</Typography>
                <LocationPicker label="Pickup" value={l.from_location_id} brandId={q.brand_id} options={options}
                  initial={l.from_name ? { location_id: l.from_location_id, name: l.from_name, city_name: l.from_city } : null}
                  onChange={(v) => setLine(i, { from_location_id: v })} />
                <LocationPicker label="Drop" value={l.to_location_id} brandId={q.brand_id} options={options}
                  initial={l.to_name ? { location_id: l.to_location_id, name: l.to_name, city_name: l.to_city } : null}
                  onChange={(v) => setLine(i, { to_location_id: v })} />
                <TextField select size="small" label="Truck size" value={l.vehicle_type_id || ''} disabled={!editable} onChange={(e) => setLine(i, { vehicle_type_id: e.target.value })} sx={{ width: 130 }}>
                  {options.sizes.map((s) => <MenuItem key={s.vehicle_type_id} value={s.vehicle_type_id}>{s.name}</MenuItem>)}
                </TextField>
                <TextField select size="small" label="Temp." value={l.temperature || ''} disabled={!editable} onChange={(e) => setLine(i, { temperature: e.target.value })} sx={{ width: 110 }}>
                  {options.temperatures.map((t) => <MenuItem key={t.code} value={t.code}>{t.name}</MenuItem>)}
                </TextField>
                {l.trip_no && <Chip size="small" color="success" label={l.trip_no} />}
                {editable && q.lines.length > 1 && (
                  <IconButton size="small" onClick={() => set({ lines: q.lines.filter((_: Row, j: number) => j !== i) })}><Delete fontSize="small" /></IconButton>
                )}
              </Stack>
              <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 1, pl: '58px' }} flexWrap="wrap" useFlexGap>
                <TextField size="small" type="date" label="Pickup date" InputLabelProps={{ shrink: true }} value={l.pickup_date || ''} disabled={!editable} onChange={(e) => setLine(i, { pickup_date: e.target.value })} />
                <TextField size="small" type="time" label="Time" InputLabelProps={{ shrink: true }} value={(l.pickup_time || '').slice(0, 5)} disabled={!editable} onChange={(e) => setLine(i, { pickup_time: e.target.value })} sx={{ width: 120 }} />
                <TextField size="small" label="Km" value={l.est_km ?? ''} disabled={!editable} onChange={(e) => setLine(i, { est_km: e.target.value })} sx={{ width: 90 }} />
                <TextField size="small" label="Product" value={l.product_type || ''} disabled={!editable} onChange={(e) => setLine(i, { product_type: e.target.value })} sx={{ width: 140 }} />
                <TextField size="small" label="Quantity" value={l.quantity || ''} disabled={!editable} onChange={(e) => setLine(i, { quantity: e.target.value })} sx={{ width: 120 }} />
                <Tooltip title="Price it from the price book"><span>
                  <Button size="small" startIcon={<AutoFixHigh />} disabled={!editable} onClick={() => price(i, l)}>Price</Button>
                </span></Tooltip>
                <TextField size="small" label="Quoted rate ₹" value={l.quoted_rate ?? ''} disabled={!editable} onChange={(e) => setLine(i, { quoted_rate: e.target.value, price_basis: 'manual' })} sx={{ width: 140 }} />
                <FormControlLabel control={<Checkbox size="small" checked={!!l.all_inclusive} disabled={!editable} onChange={(e) => setLine(i, { all_inclusive: e.target.checked })} />} label="All-inclusive (no extras)" />
              </Stack>
              {(prices[i]?.note || l.price_note) && (
                <Stack direction="row" spacing={1} sx={{ mt: 1, pl: '58px' }} alignItems="center">
                  <Chip size="small" color={(prices[i]?.rate ?? l.suggested_rate) ? 'info' : 'default'} label={prices[i]?.note || l.price_note} />
                  {prices[i]?.km_note && <Typography variant="caption" color="text.secondary">{prices[i].km_note}</Typography>}
                  {l.suggested_rate && Number(l.quoted_rate) !== Number(l.suggested_rate) && (
                    <Typography variant="caption" color="warning.main">quoted {rupees(l.quoted_rate)} vs price book {rupees(l.suggested_rate)}</Typography>
                  )}
                  {(prices[i]?.floor_rate ?? l.floor_rate) != null && (
                    <Typography variant="caption" color={l.price_basis !== 'agreement' && Number(l.quoted_rate) < Number(prices[i]?.floor_rate ?? l.floor_rate) ? 'error.main' : 'text.secondary'}>
                      floor {rupees(prices[i]?.floor_rate ?? l.floor_rate)}
                      {l.price_basis !== 'agreement' && Number(l.quoted_rate) < Number(prices[i]?.floor_rate ?? l.floor_rate) ? ' · below: needs approval before sending' : ''}
                    </Typography>
                  )}
                </Stack>
              )}
            </Card>
          ))}
          {editable && <Button onClick={() => set({ lines: [...q.lines, { ...blankLine(), ...(q.lines.length ? { pickup_date: q.lines[q.lines.length - 1].pickup_date } : {}) }] })}>+ Add trip</Button>}

          {!!q.history?.length && (
            <Box sx={{ mt: 2 }}>
              <Typography variant="subtitle2">History</Typography>
              <Table size="small">
                <TableBody>
                  {q.history.map((h: Row) => (
                    <TableRow key={h.history_id}>
                      <TableCell>v{h.version_no}</TableCell><TableCell>{h.changed_by}</TableCell>
                      <TableCell>{new Date(h.changed_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })}</TableCell>
                      <TableCell>before: {rupees(h.total_rate)} · {(h.snapshot || []).length} trip(s) {(h.snapshot || []).map((s: Row) => rupees(s.quoted_rate)).join(', ')}</TableCell>
                      <TableCell>{h.note}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Box>
          )}
          {q.approval === 'Pending' && <Alert severity="warning" sx={{ mt: 2 }}>Waiting for approval (Rate Approvals): {q.approval_reason} It cannot be sent or confirmed until approved.</Alert>}
          {q.approval === 'Refused' && <Alert severity="error" sx={{ mt: 2 }}>The price below the floor was refused{(q.approvals || [])[0]?.note ? `: ${(q.approvals || [])[0].note}` : ''}. Change the rates and save to ask again.</Alert>}
          {q.approval === 'Approved' && q.stage !== 'Confirmed' && <Alert severity="success" sx={{ mt: 2 }}>The price below the floor was approved{(q.approvals || [])[0]?.decided_by ? ` by ${(q.approvals || [])[0].decided_by}` : ''}.</Alert>}
          {q.stage === 'Confirmed' && <Alert severity="success" sx={{ mt: 2 }}>Confirmed; the trips are on the Trip Board ({(q.lines || []).map((l: Row) => l.trip_no).join(', ')}). A confirmed quote cannot change.</Alert>}
          {q.stage === 'Lost' && <Alert severity="warning" sx={{ mt: 2 }}>Lost: {q.lost_reason}</Alert>}
          {err && <Alert severity="error" sx={{ mt: 2 }}>{err}</Alert>}
        </DialogContent>
        <DialogActions>
          {q.quote_id && q.stage === 'Draft' && <Button disabled={['Pending', 'Refused'].includes(q.approval)} onClick={() => stage('Sent')}>Mark sent</Button>}
          {q.quote_id && q.stage === 'Sent' && <Button onClick={() => stage('Draft')}>Back to draft</Button>}
          {q.quote_id && editable && <Button color="error" onClick={() => setLostOpen(true)}>Lost…</Button>}
          {q.stage === 'Lost' && <Button onClick={() => stage('Draft')}>Reopen</Button>}
          <Box sx={{ flex: 1 }} />
          <Button onClick={onClose}>Close</Button>
          {editable && <Button variant="outlined" disabled={busy} onClick={save}>Save</Button>}
          {editable && <Button variant="contained" color="success" disabled={busy || ['Pending', 'Refused'].includes(q.approval)} onClick={confirm}>Confirm (create trips)</Button>}
        </DialogActions>
        {lostOpen && <ReasonDialog title="Why was the quote lost?" onClose={() => setLostOpen(false)} onOk={(r) => { setLostOpen(false); stage('Lost', { lost_reason: r }); }} />}
        {addCust && <QuickCustomer onClose={() => setAddCust(false)} onSaved={(c) => { setAddCust(false); reloadOptions(); set({ brand_id: c.brand_id }); notify(`Added ${c.brand_name} (${c.customer_code})`, true); }} />}
      </Dialog>
    );
  };

export const ReasonDialog: React.FC<{ title: string; onClose: () => void; onOk: (reason: string) => void; okLabel?: string }> =
  ({ title, onClose, onOk, okLabel = 'OK' }) => {
    const [r, setR] = useState('');
    return (
      <Dialog open onClose={onClose} maxWidth="xs" fullWidth>
        <DialogTitle>{title}</DialogTitle>
        <DialogContent><TextField autoFocus fullWidth multiline minRows={2} sx={{ mt: 1 }} value={r} onChange={(e) => setR(e.target.value)} label="Reason" /></DialogContent>
        <DialogActions><Button onClick={onClose}>Cancel</Button><Button variant="contained" disabled={!r.trim()} onClick={() => onOk(r.trim())}>{okLabel}</Button></DialogActions>
      </Dialog>
    );
  };

const QuickCustomer: React.FC<{ onClose: () => void; onSaved: (c: Row) => void }> = ({ onClose, onSaved }) => {
  const [v, setV] = useState<Row>({});
  const [err, setErr] = useState('');
  return (
    <Dialog open onClose={onClose} maxWidth="xs" fullWidth>
      <DialogTitle>Quick add customer</DialogTitle>
      <DialogContent>
        <Stack spacing={1.5} sx={{ mt: 1 }}>
          <TextField size="small" label="Name" autoFocus value={v.brand_name || ''} onChange={(e) => setV({ ...v, brand_name: e.target.value })} />
          <TextField size="small" label="Billing GSTIN (optional)" value={v.billing_gstin || ''} onChange={(e) => setV({ ...v, billing_gstin: e.target.value })} />
          <TextField size="small" label="Address (optional)" multiline minRows={2} value={v.address || ''} onChange={(e) => setV({ ...v, address: e.target.value })} />
          <Typography variant="caption" color="text.secondary">Gets the next customer code; complete it later in Admin › Customers.</Typography>
          {err && <Alert severity="error">{err}</Alert>}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" disabled={!v.brand_name} onClick={async () => { try { onSaved(await tapi('post', '/customers', v)); } catch (e) { setErr(errMsg(e)); } }}>Add</Button>
      </DialogActions>
    </Dialog>
  );
};

export { route };
export default QuotesPage;
