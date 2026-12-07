import React, { useState } from 'react';
import {
  Alert, Box, Button, Card, Checkbox, Dialog, DialogActions, DialogContent, DialogTitle, Stack, Table, TableBody, TableCell,
  TableHead, TableRow, TextField, ToggleButton, ToggleButtonGroup, Typography,
} from '@mui/material';
import { dateText, downloadCsv, errMsg, istText, PageTitle, route, Row, rupees, tapi, useNotice, useT } from './tkit';

/** Transport › Billing: delivered trips to bill, the CSV export for invoicing, and Mark billed with the invoice number. */
const TransportBillingPage: React.FC = () => {
  const [show, setShow] = useState<'ToBill' | 'Billed'>('ToBill');
  const [search, setSearch] = useState('');
  const [from, setFrom] = useState('');
  const [to, setTo] = useState('');
  const qs = `show=${show}&search=${encodeURIComponent(search)}&from=${from}&to=${to}`;
  const list = useT<Row[]>(`/billing?${qs}`, []);
  const [ticked, setTicked] = useState<number[]>([]);
  const [markOpen, setMarkOpen] = useState(false);
  const [notice, notify] = useNotice();
  const tick = (id: number) => setTicked((t) => (t.includes(id) ? t.filter((x) => x !== id) : [...t, id]));
  const sel = list.data.filter((r) => ticked.includes(r.trip_id));
  const total = (sel.length ? sel : list.data).reduce((s, r) => s + (Number(r.bill_value) || 0), 0);

  const exportCsv = async () => {
    try { await downloadCsv(`/billing/export?${qs}&trip_ids=${ticked.join(',')}`, 'transport.csv'); } catch (e) { notify(errMsg(e)); }
  };
  return (
    <Box>
      <PageTitle title="Transport Billing" hint="Delivered (ended) trips wait here to be billed. Export the CSV for the invoice (ticked trips, or all shown), then Mark billed with the invoice number." />
      <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 1.5 }} flexWrap="wrap" useFlexGap>
        <ToggleButtonGroup size="small" exclusive value={show} onChange={(_, v) => { if (v) { setShow(v); setTicked([]); } }}>
          <ToggleButton value="ToBill">To bill</ToggleButton><ToggleButton value="Billed">Billed</ToggleButton>
        </ToggleButtonGroup>
        <TextField size="small" placeholder="Trip, customer, quote, invoice" value={search} onChange={(e) => setSearch(e.target.value)} sx={{ width: 260 }} />
        <TextField size="small" type="date" label="Ended from" InputLabelProps={{ shrink: true }} value={from} onChange={(e) => setFrom(e.target.value)} />
        <TextField size="small" type="date" label="to" InputLabelProps={{ shrink: true }} value={to} onChange={(e) => setTo(e.target.value)} />
        <Box sx={{ flex: 1 }} />
        <Typography variant="body2">{sel.length ? `${sel.length} ticked` : `${list.data.length} trips`} · {rupees(total)}</Typography>
        <Button variant="outlined" onClick={exportCsv} disabled={!list.data.length}>Export CSV</Button>
        {show === 'ToBill' && <Button variant="contained" disabled={!sel.length} onClick={() => setMarkOpen(true)}>Mark billed…</Button>}
      </Stack>
      {list.error && <Alert severity="error" sx={{ mb: 1 }}>{list.error}</Alert>}
      <Card>
        <Table size="small">
          <TableHead>
            <TableRow>
              {show === 'ToBill' && <TableCell padding="checkbox"><Checkbox size="small" checked={!!list.data.length && ticked.length === list.data.length}
                onChange={(e) => setTicked(e.target.checked ? list.data.map((r) => r.trip_id) : [])} /></TableCell>}
              <TableCell>Trip</TableCell><TableCell>Customer</TableCell><TableCell>Route</TableCell><TableCell>Ended</TableCell>
              <TableCell align="right">Quoted</TableCell><TableCell align="right">Extras</TableCell><TableCell align="right">Bill value</TableCell>
              <TableCell align="right">Margin</TableCell>
              <TableCell>{show === 'ToBill' ? 'Days unbilled' : 'Invoice'}</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {list.data.map((r) => (
              <TableRow key={r.trip_id} hover onClick={() => show === 'ToBill' && tick(r.trip_id)} sx={{ cursor: show === 'ToBill' ? 'pointer' : undefined }}>
                {show === 'ToBill' && <TableCell padding="checkbox"><Checkbox size="small" checked={ticked.includes(r.trip_id)} /></TableCell>}
                <TableCell><b>{r.trip_no}</b><Typography variant="caption" display="block" color="text.secondary">{r.quote_no}</Typography></TableCell>
                <TableCell>{r.brand_name}</TableCell>
                <TableCell>{route(r)}</TableCell>
                <TableCell>{istText(r.ended_at)}</TableCell>
                <TableCell align="right">{rupees(r.quoted_rate)}</TableCell>
                <TableCell align="right">{rupees(r.extras_billed)}</TableCell>
                <TableCell align="right"><b>{rupees(r.bill_value)}</b></TableCell>
                <TableCell align="right" sx={{ color: Number(r.margin) < 0 ? 'error.main' : undefined }}>{rupees(r.margin)}</TableCell>
                <TableCell>{show === 'ToBill' ? (r.days_unbilled ?? '—') : `${r.invoice_no} · ${dateText(r.billed_date)}`}</TableCell>
              </TableRow>
            ))}
            {!list.loading && !list.data.length && <TableRow><TableCell colSpan={10}><Typography color="text.secondary" sx={{ py: 2 }}>Nothing here.</Typography></TableCell></TableRow>}
          </TableBody>
        </Table>
      </Card>
      {markOpen && <MarkBilled tripIds={ticked} onClose={() => setMarkOpen(false)} onDone={(n) => { setMarkOpen(false); setTicked([]); list.reload(); notify(`${n} trip(s) billed`, true); }} />}
      {notice}
    </Box>
  );
};

const MarkBilled: React.FC<{ tripIds: number[]; onClose: () => void; onDone: (n: number) => void }> = ({ tripIds, onClose, onDone }) => {
  const [v, setV] = useState<Row>({ invoice_no: '', invoice_date: new Date(Date.now() + 330 * 60000).toISOString().slice(0, 10) });
  const [err, setErr] = useState('');
  return (
    <Dialog open onClose={onClose} maxWidth="xs" fullWidth>
      <DialogTitle>Mark {tripIds.length} trip(s) billed</DialogTitle>
      <DialogContent>
        <Stack spacing={1.5} sx={{ mt: 1 }}>
          <TextField size="small" label="Invoice no" autoFocus value={v.invoice_no} onChange={(e) => setV({ ...v, invoice_no: e.target.value })} />
          <TextField size="small" type="date" label="Invoice date" InputLabelProps={{ shrink: true }} value={v.invoice_date} onChange={(e) => setV({ ...v, invoice_date: e.target.value })} />
          <TextField size="small" label="Note" value={v.note || ''} onChange={(e) => setV({ ...v, note: e.target.value })} />
          <Typography variant="caption" color="text.secondary">All or nothing: if any trip is no longer waiting to be billed, none is marked.</Typography>
          {err && <Alert severity="error">{err}</Alert>}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" disabled={!v.invoice_no.trim()} onClick={async () => {
          try { const r = await tapi('post', '/billing/mark-billed', { ...v, trip_ids: tripIds }); onDone(r.billed); } catch (e) { setErr(errMsg(e)); }
        }}>Mark billed</Button>
      </DialogActions>
    </Dialog>
  );
};

export default TransportBillingPage;
