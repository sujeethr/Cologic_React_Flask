import React, { useEffect, useState } from 'react';
import {
  Alert, Autocomplete, Box, Button, Card, Chip, Dialog, DialogActions, DialogContent, DialogTitle, Divider, Drawer, MenuItem,
  Stack, Tab, Table, TableBody, TableCell, TableHead, TableRow, Tabs, TextField, Typography,
} from '@mui/material';
import VehiclePicker from '../admin/pricebook/VehiclePicker';
import LocationPicker from './LocationPicker';
import TripMap from './TripMap';
import { ReasonDialog } from './QuotesPage';
import {
  BUCKETS, BucketChip, dateText, errMsg, istNowInput, istText, PageTitle, route, Row, rupees, tapi, TEMP_NAME, TOptions,
  useNotice, useT, useTOptions,
} from './tkit';

/** Transport › Trip Board: every transport trip by what has to happen next (brief §4 buckets). */
const TripBoardPage: React.FC = () => {
  const [tab, setTab] = useState('Needs vendor');
  const [search, setSearch] = useState('');
  const board = useT<{ items: Row[]; counts: Record<string, number> }>(`/trips?bucket=${encodeURIComponent(tab)}&search=${encodeURIComponent(search)}`, { items: [], counts: {} });
  const opts = useTOptions();
  const [openId, setOpenId] = useState<number | null>(null);
  const [hail, setHail] = useState(false);
  const [notice, notify] = useNotice();

  return (
    <Box>
      <PageTitle title="Trip Board" hint="Point-to-point trucks for customers (primary transport). Each trip shows what to do next: find a vendor, wait for rate approval, start, end with the extras, bill.">
        <Button variant="outlined" onClick={() => setHail(true)}>Trip without a quote…</Button>
      </PageTitle>
      <Stack direction="row" spacing={2} alignItems="center" sx={{ mb: 1 }}>
        <Tabs value={tab} onChange={(_, v) => setTab(v)} variant="scrollable">
          {BUCKETS.map((b) => <Tab key={b} value={b} label={`${b} (${board.data.counts[b] ?? 0})`} sx={{ textTransform: 'none' }} />)}
        </Tabs>
        <TextField size="small" placeholder="Search trip, brand, quote, truck, place, vendor" value={search} onChange={(e) => setSearch(e.target.value)} sx={{ width: 340 }} />
      </Stack>
      {board.error && <Alert severity="error" sx={{ mb: 1 }}>{board.error}</Alert>}
      <Card>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Trip</TableCell><TableCell>Customer</TableCell><TableCell>Route</TableCell><TableCell>Pickup</TableCell>
              <TableCell>Truck</TableCell><TableCell align="right">Quoted</TableCell><TableCell align="right">Vendor</TableCell>
              <TableCell>Vendor / truck</TableCell><TableCell>What to do</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {board.data.items.map((r) => (
              <TableRow key={r.trip_id} hover sx={{ cursor: 'pointer' }} onClick={() => setOpenId(r.trip_id)}>
                <TableCell><b>{r.trip_no}</b><Typography variant="caption" display="block" color="text.secondary">{r.quote_no || (r.booked_via === 'hail' ? 'no quote (hailed)' : '')}</Typography></TableCell>
                <TableCell>{r.brand_name}</TableCell>
                <TableCell>{route(r)}<Typography variant="caption" display="block" color="text.secondary">{r.city_name}{r.cologic_warehouse ? ` · ${r.cologic_warehouse}` : ''} · {r.service}</Typography></TableCell>
                <TableCell>{dateText(r.pickup_date)}{r.pickup_time ? ` ${String(r.pickup_time).slice(0, 5)}` : ''}</TableCell>
                <TableCell>{r.size_name} {TEMP_NAME[r.temperature] || ''}</TableCell>
                <TableCell align="right">{rupees(r.quoted_rate)}</TableCell>
                <TableCell align="right">{rupees(r.vendor_rate)}{r.rate_gap_pct != null && <Typography variant="caption" display="block" color={r.rate_gap_pct > 0 ? 'warning.main' : 'text.secondary'}>{r.rate_gap_pct > 0 ? '+' : ''}{r.rate_gap_pct}%</Typography>}</TableCell>
                <TableCell>{r.vendor_name || '—'}<Typography variant="caption" display="block" color="text.secondary">{r.regn_no}</Typography></TableCell>
                <TableCell sx={{ maxWidth: 280 }}><Typography variant="body2">{r.what_to_do}</Typography></TableCell>
              </TableRow>
            ))}
            {!board.loading && !board.data.items.length && (
              <TableRow><TableCell colSpan={9}><Typography color="text.secondary" sx={{ py: 2 }}>No trips in “{tab}”.</Typography></TableCell></TableRow>
            )}
          </TableBody>
        </Table>
      </Card>
      {openId && <TripDrawer id={openId} options={opts.data} onClose={() => { setOpenId(null); board.reload(); }} notify={notify} onChanged={board.reload} />}
      {hail && <HailDialog options={opts.data} onClose={() => setHail(false)} onSaved={(t) => { setHail(false); board.reload(); setOpenId(t.trip_id); notify(`${t.trip_no} created`, true); }} />}
      {notice}
    </Box>
  );
};

const Line: React.FC<{ k: string; children?: React.ReactNode }> = ({ k, children }) => (
  <Stack direction="row" spacing={1} sx={{ py: 0.25 }}>
    <Typography variant="body2" color="text.secondary" sx={{ width: 120, flexShrink: 0 }}>{k}</Typography>
    <Typography variant="body2" component="div">{children ?? '—'}</Typography>
  </Stack>
);

const TripDrawer: React.FC<{ id: number; options: TOptions; onClose: () => void; notify: (m: string, ok?: boolean) => void; onChanged: () => void }> =
  ({ id, options, onClose, notify, onChanged }) => {
    const [t, setT] = useState<Row | null>(null);
    const [err, setErr] = useState('');
    const [dlg, setDlg] = useState<'' | 'assign' | 'start' | 'end' | 'drop' | 'eway'>('');
    const load = () => tapi('get', `/trips/${id}`).then(setT).catch((e) => setErr(errMsg(e)));
    useEffect(() => { load(); }, [id]); // eslint-disable-line react-hooks/exhaustive-deps
    const done = (r: Row, msg: string) => { setT({ ...t, ...(r.trip || r) }); setDlg(''); setErr(''); notify(msg, true); onChanged(); load(); };

    return (
      <Drawer anchor="right" open onClose={onClose} PaperProps={{ sx: { width: { xs: '100%', md: 980 } } }}>
        {!t ? <Box sx={{ p: 3 }}>{err ? <Alert severity="error">{err}</Alert> : 'Loading…'}</Box> : (
          <Box sx={{ p: 2.5 }}>
            <Stack direction="row" spacing={1.5} alignItems="center">
              <Typography variant="h5">{t.trip_no}</Typography>
              <BucketChip bucket={t.bucket} />
              {t.rate_approval && <Chip size="small" variant="outlined" label={`rate: ${t.rate_approval}`} />}
              <Box sx={{ flex: 1 }} />
              <Button onClick={onClose}>Close</Button>
            </Stack>
            <Alert severity="info" sx={{ my: 1.5 }}>{t.what_to_do}</Alert>
            <Stack direction="row" spacing={1} sx={{ mb: 2 }} flexWrap="wrap" useFlexGap>
              {t.stage === 'Confirmed' && <Button variant={t.bucket === 'Needs vendor' ? 'contained' : 'outlined'} onClick={() => setDlg('assign')}>{t.vendor_id ? 'Change vendor / rate' : 'Assign vendor'}</Button>}
              {t.stage === 'Confirmed' && <Button variant={t.bucket === 'Ready to start' ? 'contained' : 'outlined'} disabled={t.bucket !== 'Ready to start'} onClick={() => setDlg('start')}>Start</Button>}
              {['Started', 'Ended'].includes(t.stage) && <Button variant={t.stage === 'Started' ? 'contained' : 'outlined'} onClick={() => setDlg('end')}>{t.stage === 'Ended' ? 'Correct the end / extras' : 'End trip'}</Button>}
              {!['Lost', 'Billed'].includes(t.stage) && <Button variant="outlined" onClick={() => setDlg('eway')}>E-way bill</Button>}
              {t.stage === 'Confirmed' && <Button color="error" onClick={() => setDlg('drop')}>Drop…</Button>}
            </Stack>
            {err && <Alert severity="error" sx={{ mb: 1 }}>{err}</Alert>}
            <Stack direction={{ xs: 'column', md: 'row' }} spacing={3}>
              <Box sx={{ flex: 1 }}>
                <Typography variant="overline">Customer</Typography>
                <Line k="Customer">{t.brand_name} ({t.customer_code})</Line>
                <Line k="Quote">{t.quote_no || (t.booked_via === 'hail' ? 'none (truck hailed)' : '—')}</Line>
                <Line k="Route">{(t.stops || []).map((s: Row) => `${s.name}${s.city_name ? ' (' + s.city_name + ')' : ''}`).join(' → ')}</Line>
                <Line k="City">{t.city_name} · {t.service === 'inter' ? 'inter-city' : 'within the city'}{t.cologic_warehouse ? ` · via ${t.cologic_warehouse}` : ''}</Line>
                <Line k="Pickup">{dateText(t.pickup_date)} {t.pickup_time ? String(t.pickup_time).slice(0, 5) : ''}</Line>
                <Line k="Truck asked">{t.size_name} · {TEMP_NAME[t.temperature] || t.temperature || '—'}</Line>
                <Line k="Billed as">{t.item_name ? `${t.item_code} · ${t.item_name}` : 'no Price Book item'}</Line>
                <Line k="Goods">{[t.product_type, t.quantity].filter(Boolean).join(' · ') || '—'}</Line>
                <Line k="Km (est.)">{t.est_km ?? '—'}</Line>
                <Line k="Quoted rate">{rupees(t.quoted_rate)}{t.all_inclusive ? ' (all-inclusive)' : ''}</Line>
                <Line k="Extras billed">{rupees(t.extras_billed)}</Line>
                <Line k="Bill value">{rupees(t.bill_value)}</Line>
                {t.invoice_no && <Line k="Invoice">{t.invoice_no} · {dateText(t.billed_date)}</Line>}
                {t.lost_reason && <Line k="Dropped">{t.lost_reason}</Line>}
              </Box>
              <Box sx={{ flex: 1 }}>
                <Typography variant="overline">Vendor</Typography>
                <Line k="Vendor">{t.vendor_name}</Line>
                <Line k="Truck">{[t.regn_no, t.vehicle_name].filter(Boolean).join(' · ') || '—'}</Line>
                <Line k="Driver">{t.driver_name ? `${t.driver_name} · ${t.driver_phone || ''}` : '—'}</Line>
                <Line k="Vendor rate">{rupees(t.vendor_rate)}{t.rate_gap_pct != null ? ` (${t.rate_gap_pct > 0 ? '+' : ''}${t.rate_gap_pct}%, limit ${t.limit_pct}%)` : ''}</Line>
                <Line k="Rate check">{t.rate_reason}</Line>
                <Line k="Advance">{rupees(t.advance_paid)}</Line>
                <Line k="Cost">{rupees(t.cost)}</Line>
                <Line k="Margin"><b>{rupees(t.margin)}</b></Line>
                <Line k="Started">{t.started_at ? `${istText(t.started_at)} · km ${t.start_km ?? '—'}` : '—'}</Line>
                <Line k="Ended">{t.ended_at ? `${istText(t.ended_at)} · km ${t.end_km ?? '—'}` : '—'}</Line>
                <Line k="LR no">{t.lr_no}</Line>
                <Line k="E-way bill">{t.eway_bill_no ? `${t.eway_bill_no} · valid until ${istText(t.eway_valid_until)} · ${t.eway_status}` : '—'}</Line>
              </Box>
            </Stack>
            {t.txn && (
              <Alert severity={t.txn.status === 'completed' ? 'success' : 'info'} sx={{ mt: 2 }}>
                Billing: <b>{t.txn.txn_no}</b> · {t.txn.status === 'draft' ? 'in progress' : t.txn.status} · {rupees(t.txn.amount)}
                {t.txn.source === 'contract_month' ? ' (on the customer’s monthly contract)' : ''} — open it in Billing › Transactions.
              </Alert>
            )}
            {['Started', 'Ended', 'Billed'].includes(t.stage) && (
              <>
                <Divider sx={{ my: 2 }} />
                <TripMap key={`${t.trip_id}-${t.stage}`} tripId={t.trip_id} stage={t.stage}
                  onArrived={() => notify('Truck reached the drop: end the trip with the closing km and any extras', true)} />
              </>
            )}
            {!!t.charges?.length && (
              <>
                <Divider sx={{ my: 2 }} />
                <Typography variant="overline">Extras (priced from the price book)</Typography>
                <ChargesTable charges={t.charges} />
              </>
            )}
            {!!t.decisions?.length && (
              <>
                <Divider sx={{ my: 2 }} />
                <Typography variant="overline">Rate decisions</Typography>
                <Table size="small">
                  <TableBody>
                    {t.decisions.map((d: Row) => (
                      <TableRow key={d.decision_id}>
                        <TableCell>{istText(d.decided_at)}</TableCell><TableCell>{d.decision}</TableCell>
                        <TableCell>{rupees(d.vendor_rate)} vs {rupees(d.quoted_rate)} ({d.gap_pct}%)</TableCell>
                        <TableCell>{d.decided_by}</TableCell><TableCell>{d.note}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </>
            )}
            {!!t.alerts?.length && (
              <>
                <Divider sx={{ my: 2 }} />
                <Typography variant="overline">History</Typography>
                {t.alerts.map((a: Row) => (
                  <Typography key={a.alert_id} variant="body2">{istText(a.created_at)} · {a.stage} · {a.headline} · {a.acted_by}</Typography>
                ))}
              </>
            )}
          </Box>
        )}
        {t && dlg === 'assign' && <AssignDialog trip={t} options={options} onClose={() => setDlg('')} onDone={(r) => done(r, r.message)} />}
        {t && dlg === 'start' && <StartDialog trip={t} onClose={() => setDlg('')} onDone={(r) => done(r, 'Trip started')} />}
        {t && dlg === 'end' && <EndDialog trip={t} onClose={() => setDlg('')} onDone={(r) => done(r, `Ended: bill ${rupees(r.bill_value)}, margin ${rupees(r.margin)}`)} />}
        {t && dlg === 'eway' && <EwayDialog trip={t} ready={options.eway_ready} onClose={() => setDlg('')} onDone={(r) => done(r, 'E-way bill saved')} />}
        {t && dlg === 'drop' && (
          <ReasonDialog title={`Drop ${t.trip_no}?`} okLabel="Drop trip" onClose={() => setDlg('')}
            onOk={async (reason) => { try { done(await tapi('post', `/trips/${t.trip_id}/drop`, { reason }), 'Trip dropped'); } catch (e) { setDlg(''); setErr(errMsg(e)); } }} />
        )}
      </Drawer>
    );
  };

export const ChargesTable: React.FC<{ charges: Row[] }> = ({ charges }) => (
  <Table size="small">
    <TableHead>
      <TableRow><TableCell>Extra</TableCell><TableCell align="right">Qty</TableCell><TableCell align="right">Rate</TableCell>
        <TableCell align="right">Billed</TableCell><TableCell align="right">We paid</TableCell><TableCell>Decided by / why</TableCell></TableRow>
    </TableHead>
    <TableBody>
      {charges.map((c, i) => (
        <TableRow key={i} sx={{ opacity: c.billable ? 1 : 0.6 }}>
          <TableCell>{c.name}</TableCell>
          <TableCell align="right">{c.qty} {c.unit || ''}</TableCell>
          <TableCell align="right">{c.rate != null ? rupees(c.rate) : '—'}</TableCell>
          <TableCell align="right">{c.billable ? rupees(c.amount) : 'not billed'}</TableCell>
          <TableCell align="right">{c.paid_amount ? rupees(c.paid_amount) : '—'}</TableCell>
          <TableCell><Typography variant="caption">{c.why}</Typography></TableCell>
        </TableRow>
      ))}
    </TableBody>
  </Table>
);

const AssignDialog: React.FC<{ trip: Row; options: TOptions; onClose: () => void; onDone: (r: Row) => void }> = ({ trip, options, onClose, onDone }) => {
  const [v, setV] = useState<Row>({ vendor_id: trip.vendor_id || '', vehicleid: trip.vehicleid || null, regn_no: trip.regn_no || '', driver_id: trip.driver_id || null,
    vendor_rate: trip.vendor_rate || '', advance_paid: trip.advance_paid || 0 });
  const [err, setErr] = useState('');
  const set = (p: Row) => setV((x) => ({ ...x, ...p }));
  const gap = trip.quoted_rate > 0 && Number(v.vendor_rate) > 0 ? Math.round(((Number(v.vendor_rate) - trip.quoted_rate) / trip.quoted_rate) * 10000) / 100 : null;
  const driver = options.drivers.find((d) => d.driver_id === v.driver_id) || null;
  return (
    <Dialog open onClose={onClose} maxWidth="sm" fullWidth>
      <DialogTitle>Vendor, truck and rate · {trip.trip_no}</DialogTitle>
      <DialogContent>
        <Stack spacing={1.5} sx={{ mt: 1 }}>
          <VehiclePicker value={v.vehicleid} on={trip.pickup_date || undefined} width="100%" label="Vehicle from our list (optional)"
            onChange={(id, row) => set({ vehicleid: id, ...(row ? { regn_no: row.regn_no || v.regn_no } : {}),
              ...(row?.vendor_name ? { vendor_id: options.vendors.find((x) => x.name === row.vendor_name)?.vendor_id || v.vendor_id } : {}) })} />
          <Stack direction="row" spacing={1}>
            <TextField size="small" label="Vehicle number" value={v.regn_no} onChange={(e) => set({ regn_no: e.target.value.toUpperCase() })} sx={{ flex: 1 }}
              helperText="Free text: vendor trucks are often not in our list" />
            <TextField select size="small" label="Vendor" value={v.vendor_id} onChange={(e) => set({ vendor_id: e.target.value })} sx={{ flex: 1 }}>
              {options.vendors.map((x) => <MenuItem key={x.vendor_id} value={x.vendor_id}>{x.name}</MenuItem>)}
            </TextField>
          </Stack>
          <Autocomplete size="small" options={options.drivers} value={driver} getOptionLabel={(d) => `${d.name} · ${d.phone}`}
            isOptionEqualToValue={(a, b) => a.driver_id === b.driver_id} onChange={(_, d) => set({ driver_id: d?.driver_id || null })}
            renderInput={(p) => <TextField {...p} label="Driver (pick, or type a new one below)" />} />
          {!v.driver_id && (
            <Stack direction="row" spacing={1}>
              <TextField size="small" label="New driver name" value={v.driver_name || ''} onChange={(e) => set({ driver_name: e.target.value })} sx={{ flex: 1 }} />
              <TextField size="small" label="Mobile" value={v.driver_phone || ''} onChange={(e) => set({ driver_phone: e.target.value })} sx={{ flex: 1 }} />
            </Stack>
          )}
          <Stack direction="row" spacing={1} alignItems="center">
            <TextField size="small" label="Vendor rate ₹" value={v.vendor_rate} onChange={(e) => set({ vendor_rate: e.target.value })} sx={{ width: 160 }} />
            <TextField size="small" label="Advance ₹" value={v.advance_paid} onChange={(e) => set({ advance_paid: e.target.value })} sx={{ width: 140 }} />
            <Typography variant="body2" color={gap != null && gap > options.limit_pct ? 'warning.main' : 'text.secondary'}>
              Quote {rupees(trip.quoted_rate)}{gap != null ? ` · ${gap > 0 ? '+' : ''}${gap}% (limit ${options.limit_pct}%)` : ''}
            </Typography>
          </Stack>
          {gap != null && gap > options.limit_pct && <Alert severity="warning">Above the limit: the rate will wait for an approver in Rate Approvals.</Alert>}
          {trip.booked_via === 'hail' && <Alert severity="info">This truck was hailed before a confirmed quote, so its rate needs approval.</Alert>}
          <TextField size="small" label="Note" value={v.note || ''} onChange={(e) => set({ note: e.target.value })} />
          {err && <Alert severity="error">{err}</Alert>}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" onClick={async () => { try { onDone(await tapi('post', `/trips/${trip.trip_id}/assign`, v)); } catch (e) { setErr(errMsg(e)); } }}>Save</Button>
      </DialogActions>
    </Dialog>
  );
};

const StartDialog: React.FC<{ trip: Row; onClose: () => void; onDone: (r: Row) => void }> = ({ trip, onClose, onDone }) => {
  const [v, setV] = useState<Row>({ started_at: istNowInput(), start_km: '', lr_no: trip.lr_no || '' });
  const [err, setErr] = useState('');
  return (
    <Dialog open onClose={onClose} maxWidth="xs" fullWidth>
      <DialogTitle>Start {trip.trip_no}</DialogTitle>
      <DialogContent>
        <Stack spacing={1.5} sx={{ mt: 1 }}>
          <TextField size="small" type="datetime-local" label="Left the pickup at (IST)" InputLabelProps={{ shrink: true }} value={v.started_at} onChange={(e) => setV({ ...v, started_at: e.target.value })} />
          <TextField size="small" label="Start km (odometer)" value={v.start_km} onChange={(e) => setV({ ...v, start_km: e.target.value })} />
          <TextField size="small" label="LR no" value={v.lr_no} onChange={(e) => setV({ ...v, lr_no: e.target.value })} />
          <TextField size="small" label="Note" value={v.note || ''} onChange={(e) => setV({ ...v, note: e.target.value })} />
          {err && <Alert severity="error">{err}</Alert>}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" onClick={async () => { try { onDone(await tapi('post', `/trips/${trip.trip_id}/start`, v)); } catch (e) { setErr(errMsg(e)); } }}>Start</Button>
      </DialogActions>
    </Dialog>
  );
};

const EXTRA_FIELDS: [string, string][] = [['waiting_hours', 'Waiting (hours)'], ['extra_km', 'Extra km'], ['extra_drops', 'Extra drop points'],
  ['toll_amount', 'Toll paid ₹'], ['unloading_amount', 'Unloading paid ₹'], ['loading_amount', 'Loading paid ₹'], ['mathadi_amount', 'Mathadi paid ₹']];

const EndDialog: React.FC<{ trip: Row; onClose: () => void; onDone: (r: Row) => void }> = ({ trip, onClose, onDone }) => {
  const prev: Record<string, Row> = {};
  (trip.charges || []).forEach((c: Row) => { prev[c.addon_code] = c; });
  const [v, setV] = useState<Row>({
    ended_at: istNowInput(), end_km: trip.end_km ?? '',
    waiting_hours: prev.A05?.qty ?? '', extra_km: prev.A04?.qty ?? '', extra_drops: prev.A01?.qty ?? '',
    toll_amount: prev.A03?.paid_amount || '', unloading_amount: prev.A07?.paid_amount || '', loading_amount: prev.A08?.paid_amount || '',
    mathadi_amount: prev.A10?.paid_amount || '',
  });
  const [preview, setPreview] = useState<Row | null>(null);
  const [err, setErr] = useState('');
  useEffect(() => {
    const t = setTimeout(() => {
      tapi('post', `/trips/${trip.trip_id}/price-extras`, v).then((r) => { setPreview(r); setErr(''); }).catch((e) => setErr(errMsg(e)));
    }, 300);
    return () => clearTimeout(t);
  }, [v, trip.trip_id]);
  return (
    <Dialog open onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle>{trip.stage === 'Ended' ? 'Correct' : 'End'} {trip.trip_no}</DialogTitle>
      <DialogContent>
        <Stack spacing={1.5} sx={{ mt: 1 }}>
          <Stack direction="row" spacing={1}>
            <TextField size="small" type="datetime-local" label="Delivered at (IST)" InputLabelProps={{ shrink: true }} value={v.ended_at} onChange={(e) => setV({ ...v, ended_at: e.target.value })} />
            <TextField size="small" label={`End km${trip.start_km != null ? ` (start ${trip.start_km})` : ''}`} value={v.end_km} onChange={(e) => setV({ ...v, end_km: e.target.value })} />
          </Stack>
          <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
            {EXTRA_FIELDS.map(([f, l]) => <TextField key={f} size="small" label={l} value={v[f]} onChange={(e) => setV({ ...v, [f]: e.target.value })} sx={{ width: 160 }} />)}
          </Stack>
          {trip.all_inclusive && <Alert severity="info">The quote is all-inclusive: extras are recorded (and what we paid counts as cost) but not billed.</Alert>}
          {preview && (
            <>
              {!!preview.charges.length && <ChargesTable charges={preview.charges} />}
              <Typography variant="body2">
                Bill {rupees(preview.bill_value)} (quote {rupees(trip.quoted_rate)} + extras {rupees(preview.extras_billed)}) · cost {rupees(preview.cost)} · <b>margin {rupees(preview.margin)}</b>
              </Typography>
            </>
          )}
          <TextField size="small" label="Note" value={v.note || ''} onChange={(e) => setV({ ...v, note: e.target.value })} />
          {err && <Alert severity="error">{err}</Alert>}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" onClick={async () => { try { onDone(await tapi('post', `/trips/${trip.trip_id}/end`, v)); } catch (e) { setErr(errMsg(e)); } }}>
          {trip.stage === 'Ended' ? 'Save correction' : 'End trip'}
        </Button>
      </DialogActions>
    </Dialog>
  );
};

const EwayDialog: React.FC<{ trip: Row; ready: boolean; onClose: () => void; onDone: (r: Row) => void }> = ({ trip, ready, onClose, onDone }) => {
  const [v, setV] = useState<Row>({ eway_bill_no: trip.eway_bill_no || '', eway_valid_until: '' });
  const [err, setErr] = useState('');
  const go = async (action: string) => { try { onDone(await tapi('post', `/trips/${trip.trip_id}/eway`, { ...v, action })); } catch (e) { setErr(errMsg(e)); } };
  return (
    <Dialog open onClose={onClose} maxWidth="sm" fullWidth>
      <DialogTitle>E-way bill · {trip.trip_no}</DialogTitle>
      <DialogContent>
        <Stack spacing={1.5} sx={{ mt: 1 }}>
          {!ready && <Alert severity="info">The e-way bill API is not set up yet (Transport Settings). Generate it on the portal and record the number here; validity is estimated from the km if you leave it empty.</Alert>}
          <TextField size="small" label="E-way bill no (12 digits)" value={v.eway_bill_no} onChange={(e) => setV({ ...v, eway_bill_no: e.target.value })} />
          <TextField size="small" type="datetime-local" label="Valid until (IST, optional)" InputLabelProps={{ shrink: true }} value={v.eway_valid_until} onChange={(e) => setV({ ...v, eway_valid_until: e.target.value })} />
          {err && <Alert severity="error">{err}</Alert>}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button disabled={!ready} onClick={() => go('verify')}>Verify</Button>
        <Button disabled={!ready} onClick={() => go('generate')}>Generate</Button>
        <Button variant="contained" onClick={() => go('record')}>Record</Button>
      </DialogActions>
    </Dialog>
  );
};

const HailDialog: React.FC<{ options: TOptions; onClose: () => void; onSaved: (t: Row) => void }> = ({ options, onClose, onSaved }) => {
  const [v, setV] = useState<Row>({ temperature: 'TF' });
  const [err, setErr] = useState('');
  const set = (p: Row) => setV((x) => ({ ...x, ...p }));
  const cust = options.customers.find((c) => c.brand_id === v.brand_id) || null;
  return (
    <Dialog open onClose={onClose} maxWidth="md" fullWidth>
      <DialogTitle>Trip without a confirmed quote</DialogTitle>
      <DialogContent>
        <Stack spacing={1.5} sx={{ mt: 1 }}>
          <Alert severity="info">For a truck hailed before the customer confirms. Its vendor rate always needs approval while the setting “hailed trucks need approval” is on.</Alert>
          <Autocomplete size="small" options={options.customers} value={cust} getOptionLabel={(c) => `${c.brand_name} · ${c.customer_code}`}
            isOptionEqualToValue={(a, b) => a.brand_id === b.brand_id} onChange={(_, c) => set({ brand_id: c?.brand_id || null })}
            renderInput={(p) => <TextField {...p} label="Customer" />} />
          <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
            <LocationPicker label="Pickup" value={v.from_location_id || null} brandId={v.brand_id} options={options} onChange={(id) => set({ from_location_id: id })} />
            <LocationPicker label="Drop" value={v.to_location_id || null} brandId={v.brand_id} options={options} onChange={(id) => set({ to_location_id: id })} />
          </Stack>
          <Stack direction="row" spacing={1}>
            <TextField select size="small" label="Truck size" value={v.vehicle_type_id || ''} onChange={(e) => set({ vehicle_type_id: e.target.value })} sx={{ width: 140 }}>
              {options.sizes.map((s) => <MenuItem key={s.vehicle_type_id} value={s.vehicle_type_id}>{s.name}</MenuItem>)}
            </TextField>
            <TextField select size="small" label="Temp." value={v.temperature} onChange={(e) => set({ temperature: e.target.value })} sx={{ width: 120 }}>
              {options.temperatures.map((t) => <MenuItem key={t.code} value={t.code}>{t.name}</MenuItem>)}
            </TextField>
            <TextField size="small" type="date" label="Pickup date" InputLabelProps={{ shrink: true }} value={v.pickup_date || ''} onChange={(e) => set({ pickup_date: e.target.value })} />
            <TextField size="small" label="Expected rate ₹" value={v.quoted_rate || ''} onChange={(e) => set({ quoted_rate: e.target.value })} sx={{ width: 150 }} />
          </Stack>
          {err && <Alert severity="error">{err}</Alert>}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" onClick={async () => { try { onSaved(await tapi('post', '/trips/hail', v)); } catch (e) { setErr(errMsg(e)); } }}>Create trip</Button>
      </DialogActions>
    </Dialog>
  );
};

export default TripBoardPage;
