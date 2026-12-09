/** Billing › Transactions: every transport and storage transaction of a month; open one to add services, send, change status. */
import React, { useMemo, useState } from 'react';
import {
  Alert, Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, MenuItem, Stack, Table, TableBody, TableCell, TableContainer,
  TableHead, TableRow, TextField, ToggleButton, ToggleButtonGroup, Typography,
} from '@mui/material';
import { Add, Sync } from '@mui/icons-material';
import { bapi, dayText, errMsg, PageTitle, Row, rupees, Section, SourceChip, StatusChip, thisMonth, useB, useNotice } from './bkit';
import TxnDialog from './TxnDialog';

const BillingTransactionsPage: React.FC = () => {
  const [month, setMonth] = useState(thisMonth());
  const [type, setType] = useState('');
  const [status, setStatus] = useState('');
  const [source, setSource] = useState('');
  const [search, setSearch] = useState('');
  const path = `/txns?month=${month}${type ? '&type=' + type : ''}${status ? '&status=' + status : ''}${source ? '&source=' + source : ''}`;
  const list = useB<Row[]>(path, []);
  const opts = useB<Row>('/options', { customers: [], warehouses: [], transport_addons: [], storage_addons: [] });
  const [open, setOpen] = useState<{ type: string; id: number } | null>(null);
  const [notice, notify] = useNotice();
  const [busy, setBusy] = useState(false);
  const [newT, setNewT] = useState<Row | null>(null);
  const shown = useMemo(() => {
    const s = search.trim().toLowerCase();
    return s ? list.data.filter((r) => [r.txn_no, r.brand_name, r.customer_code, r.agreement_code, r.agreement_no, r.note].join(' ').toLowerCase().includes(s)) : list.data;
  }, [list.data, search]);
  const total = shown.filter((r) => r.status !== 'cancelled').reduce((a, r) => a + Number(r.amount || 0), 0);
  const capture = async () => {
    setBusy(true);
    try { const r = await bapi('post', '/capture-trips'); notify(`${r.trips} distribution trip(s) brought up to date`, true); list.reload(); } catch (e) { notify(errMsg(e)); }
    setBusy(false);
  };
  return (
    <>
      <PageTitle title="Transactions" hint={<>Every service we give is a transaction on the customer's agreement: <b>contract months</b> (seeded before the month),
        <b> trips</b> (in progress when started, completed when they end) and <b>storage</b> (per day without a contract). Open one to add an add-on we
        performed, send it, or share a UPI QR.</>}>
        <Button variant="outlined" startIcon={<Sync />} onClick={capture} disabled={busy}>Capture distribution trips</Button>
        <Button variant="contained" startIcon={<Add />} onClick={() => setNewT({ type: 'transport', date: new Date().toISOString().slice(0, 10) })}>New transaction</Button>
      </PageTitle>
      {list.error && <Alert severity="error" sx={{ mb: 2 }}>{list.error}</Alert>}
      <Section title={`${shown.length} transactions`} action={<Typography variant="body2" color="text.secondary">Total (not cancelled): <b>{rupees(total)}</b></Typography>}>
        <Stack direction="row" spacing={1.5} alignItems="center" sx={{ mb: 1.5, flexWrap: 'wrap', rowGap: 1 }}>
          <TextField size="small" type="month" label="Month" value={month} onChange={(e) => setMonth(e.target.value)} InputLabelProps={{ shrink: true }} />
          <ToggleButtonGroup size="small" exclusive value={type} onChange={(_, v) => setType(v ?? '')}>
            <ToggleButton value="">All</ToggleButton><ToggleButton value="transport">Transport</ToggleButton><ToggleButton value="storage">Storage</ToggleButton>
          </ToggleButtonGroup>
          <TextField select size="small" value={source} onChange={(e) => setSource(e.target.value)} sx={{ width: 190 }} SelectProps={{ displayEmpty: true }}>
            <MenuItem value=""><em>Every kind</em></MenuItem>
            <MenuItem value="contract_month">Contract months</MenuItem><MenuItem value="transport_trip">Transport trips</MenuItem>
            <MenuItem value="distribution_trip">Distribution trips</MenuItem><MenuItem value="inward">Storage per day</MenuItem><MenuItem value="manual">Other</MenuItem>
          </TextField>
          <TextField select size="small" value={status} onChange={(e) => setStatus(e.target.value)} sx={{ width: 160 }} SelectProps={{ displayEmpty: true }}>
            <MenuItem value=""><em>Any status</em></MenuItem><MenuItem value="draft">In progress</MenuItem><MenuItem value="completed">Completed</MenuItem><MenuItem value="cancelled">Cancelled</MenuItem>
          </TextField>
          <TextField size="small" placeholder="Search TT-2612-0001, brand, C153 …" value={search} onChange={(e) => setSearch(e.target.value)} sx={{ width: 300 }} />
        </Stack>
        <TableContainer sx={{ border: '1px solid', borderColor: 'grey.200', borderRadius: 1, maxHeight: 640 }}>
          <Table size="small" stickyHeader>
            <TableHead><TableRow>
              {['No.', 'Kind', 'Customer', 'Agreement', 'What', 'Date', 'Status', 'Amount'].map((h) => <TableCell key={h} sx={{ fontWeight: 600, bgcolor: 'grey.50' }}>{h}</TableCell>)}
            </TableRow></TableHead>
            <TableBody>
              {shown.map((r) => (
                <TableRow key={r.type + r.txn_id} hover sx={{ cursor: 'pointer', opacity: r.status === 'cancelled' ? 0.5 : 1 }} onClick={() => setOpen({ type: r.type, id: r.txn_id })}>
                  <TableCell sx={{ fontWeight: 600, whiteSpace: 'nowrap' }}>{r.txn_no}</TableCell>
                  <TableCell><SourceChip source={r.source} /></TableCell>
                  <TableCell>{r.brand_name}</TableCell>
                  <TableCell sx={{ whiteSpace: 'nowrap' }}>{r.agreement_no || r.agreement_code}{r.is_standard ? ' · card' : ''}</TableCell>
                  <TableCell sx={{ maxWidth: 360 }}><Typography variant="body2" noWrap title={r.note}>{r.note}</Typography></TableCell>
                  <TableCell sx={{ whiteSpace: 'nowrap' }}>{dayText(r.on_date)}</TableCell>
                  <TableCell><StatusChip status={r.status} source={r.source} /></TableCell>
                  <TableCell align="right" sx={{ fontWeight: 600, whiteSpace: 'nowrap' }}>{rupees(r.amount)}</TableCell>
                </TableRow>
              ))}
              {!shown.length && !list.loading && <TableRow><TableCell colSpan={8}><Typography variant="body2" color="text.secondary">
                No transactions this month yet: seed contract lines from Admin › Agreements, or they appear as trips start and goods come in.</Typography></TableCell></TableRow>}
            </TableBody>
          </Table>
        </TableContainer>
      </Section>
      <TxnDialog type={open?.type || 'transport'} id={open?.id ?? null} onClose={() => setOpen(null)} onChanged={list.reload}
        addons={open?.type === 'storage' ? opts.data.storage_addons : opts.data.transport_addons} />
      <Dialog open={!!newT} onClose={() => setNewT(null)} maxWidth="sm" fullWidth>
        <DialogTitle>New transaction</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ mt: 1 }}>
            <ToggleButtonGroup size="small" exclusive value={newT?.type} onChange={(_, v) => v && setNewT({ ...newT, type: v })}>
              <ToggleButton value="transport">Transport</ToggleButton><ToggleButton value="storage">Storage</ToggleButton>
            </ToggleButtonGroup>
            <TextField select size="small" label="Customer" value={newT?.brand_id || ''} onChange={(e) => setNewT({ ...newT, brand_id: e.target.value })}>
              {(opts.data.customers as Row[]).map((c) => <MenuItem key={c.brand_id} value={c.brand_id}>{c.brand_name}{c.customer_code ? ` · ${c.customer_code}` : ''}</MenuItem>)}
            </TextField>
            <TextField select size="small" label="Cologic warehouse" value={newT?.warehouse_id || ''} onChange={(e) => setNewT({ ...newT, warehouse_id: e.target.value })}>
              {(opts.data.warehouses as Row[]).map((w) => <MenuItem key={w.warehouse_id} value={w.warehouse_id}>{w.warehouse_name} · {w.city_name}</MenuItem>)}
            </TextField>
            <TextField size="small" type="date" label="Date" value={newT?.date || ''} onChange={(e) => setNewT({ ...newT, date: e.target.value })} InputLabelProps={{ shrink: true }} />
            <TextField size="small" label="What for" value={newT?.note || ''} onChange={(e) => setNewT({ ...newT, note: e.target.value })} />
            <Typography variant="caption" color="text.secondary">It goes on the customer's agreement at that warehouse; a customer without one gets a standard (card-rate) agreement.</Typography>
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setNewT(null)}>Cancel</Button>
          <Button variant="contained" disabled={!newT?.brand_id || !newT?.warehouse_id} onClick={async () => {
            try { const r = await bapi('post', `/txns/${newT!.type}`, newT); setNewT(null); list.reload(); setOpen({ type: r.type, id: r.txn_id }); } catch (e) { notify(errMsg(e)); }
          }}>Create</Button>
        </DialogActions>
      </Dialog>
      {notice}
      <Box />
    </>
  );
};

export default BillingTransactionsPage;
