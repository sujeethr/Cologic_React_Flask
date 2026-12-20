import React, { useState } from 'react';
import {
  Alert, Box, Button, Chip, Collapse, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, MenuItem, Stack, Table, TableBody,
  TableCell, TableContainer, TableHead, TableRow, TextField, ToggleButton, ToggleButtonGroup, Tooltip, Typography,
} from '@mui/material';
import { Build, DeleteOutline, KeyboardArrowDown, KeyboardArrowRight } from '@mui/icons-material';
import { api, errMsg, PageTitle, Row, rupees, useLoad, useNotice } from '../admin/pricebook/kit';

const thisMonth = () => new Date().toISOString().slice(0, 7);
const STATUS_COLOR: Record<string, 'default' | 'success' | 'error'> = { draft: 'default', approved: 'success', cancelled: 'error' };
const SOURCE: Record<string, string> = { typed: 'typed', agreement: 'vendor rate', included: 'in the hire', overage: 'beyond minimum', none: 'no cost' };

const LineRow: React.FC<{ l: Row; draft: boolean; onDelete: () => void }> = ({ l, draft, onDelete }) => {
  const [open, setOpen] = useState(false);
  return (
    <>
      <TableRow>
        <TableCell padding="checkbox">{l.usage.length > 0 && <IconButton size="small" onClick={() => setOpen(!open)}>
          {open ? <KeyboardArrowDown fontSize="small" /> : <KeyboardArrowRight fontSize="small" />}</IconButton>}</TableCell>
        <TableCell>{l.line_no}</TableCell>
        <TableCell><Chip size="small" variant="outlined" label={l.kind} /></TableCell>
        <TableCell sx={{ minWidth: 280 }}>{l.description}</TableCell>
        <TableCell align="right">{l.qty ?? ''}</TableCell>
        <TableCell align="right">{l.rate != null ? rupees(l.rate) : ''}</TableCell>
        <TableCell align="right" sx={{ color: l.amount < 0 ? 'error.main' : undefined }}>{rupees(l.amount)}</TableCell>
        <TableCell>{draft && <Tooltip title="Remove this line (its trips go back to unbilled)">
          <IconButton size="small" onClick={onDelete}><DeleteOutline fontSize="small" /></IconButton></Tooltip>}</TableCell>
      </TableRow>
      {l.usage.length > 0 && <TableRow><TableCell colSpan={8} sx={{ py: 0, border: open ? undefined : 0 }}>
        <Collapse in={open} unmountOnExit>
          <Table size="small" sx={{ ml: 6, width: 'auto', mb: 1 }}>
            <TableHead><TableRow><TableCell>Date</TableCell><TableCell>Trip</TableCell><TableCell>Customer</TableCell><TableCell>Trip</TableCell>
              <TableCell align="right">Cost</TableCell><TableCell>From</TableCell><TableCell align="right">Billed to customer</TableCell></TableRow></TableHead>
            <TableBody>{l.usage.map((u: Row) => (
              <TableRow key={u.usage_id}><TableCell>{u.usage_date}</TableCell><TableCell>{u.trip_no || ''}</TableCell><TableCell>{u.customer}</TableCell>
                <TableCell>{u.description}</TableCell><TableCell align="right">{u.buy_amount != null ? rupees(u.buy_amount) : ''}</TableCell>
                <TableCell><Typography variant="caption" color="text.secondary">{SOURCE[u.buy_source] || u.buy_source}</Typography></TableCell>
                <TableCell align="right">{u.sell_amount != null ? rupees(u.sell_amount) : ''}</TableCell></TableRow>))}
            </TableBody>
          </Table>
        </Collapse>
      </TableCell></TableRow>}
    </>
  );
};

const BillDialog: React.FC<{ id: number | null; onClose: () => void; onChanged: () => void; notify: (m: string, ok?: boolean) => void }> =
  ({ id, onClose, onChanged, notify }) => {
    const bill = useLoad<Row | null>(id ? `/payables/bills/${id}` : '/payables/outstanding', null);
    const [busy, setBusy] = useState(false);
    const [err, setErr] = useState('');
    const [other, setOther] = useState<Row>({});
    const [vend, setVend] = useState<Row | null>(null);
    if (!id) return null;
    const h = bill.data && bill.data.lines ? bill.data : null;
    const act = async (fn: () => Promise<any>, msg?: string) => {
      setBusy(true);
      try { await fn(); if (msg) notify(msg, true); setErr(''); onChanged(); await bill.reload(); } catch (e) { setErr(errMsg(e)); } finally { setBusy(false); }
    };
    const draft = h?.status === 'draft';
    const v = vend || (h ? { vendor_bill_no: h.vendor_bill_no || '', vendor_bill_date: h.vendor_bill_date || '', vendor_amount: h.vendor_amount ?? '', bill_date: h.bill_date } : {});
    return (
      <Dialog open onClose={onClose} maxWidth="lg" fullWidth>
        <DialogTitle>{h ? <>{h.bill_no || 'Draft bill'} · {h.party_name}{h.agreement_code ? ` · ${h.agreement_code}` : ''}
          <Chip size="small" sx={{ ml: 1 }} color={STATUS_COLOR[h.status]} label={h.status} /></> : 'Vendor bill'}</DialogTitle>
        <DialogContent>
          {(bill.error || err) && <Alert severity="error" sx={{ mb: 1 }}>{bill.error || err}</Alert>}
          {h && <>
            <Stack direction="row" spacing={3} sx={{ mb: 1, flexWrap: 'wrap' }}>
              <Typography variant="body2">Period <b>{h.period_from}</b> to <b>{h.period_to}</b></Typography>
              <Typography variant="body2">Bill date <b>{h.bill_date}</b>{h.due_date ? <> · pay by <b>{h.due_date}</b></> : ''}</Typography>
              {h.status === 'cancelled' && <Typography variant="body2" color="error">Cancelled: {h.cancel_reason}</Typography>}
            </Stack>
            <TableContainer sx={{ border: 1, borderColor: 'divider', borderRadius: 1 }}>
              <Table size="small">
                <TableHead><TableRow><TableCell padding="checkbox" /><TableCell>#</TableCell><TableCell>Kind</TableCell><TableCell>Description</TableCell>
                  <TableCell align="right">Qty</TableCell><TableCell align="right">Rate</TableCell><TableCell align="right">Amount</TableCell><TableCell /></TableRow></TableHead>
                <TableBody>{h.lines.map((l: Row) => <LineRow key={l.line_id} l={l} draft={draft}
                  onDelete={() => act(() => api('delete', `/payables/bill-lines/${l.line_id}`), 'Line removed')} />)}</TableBody>
              </Table>
            </TableContainer>
            <Stack direction="row" spacing={3} sx={{ mt: 1.5 }} justifyContent="flex-end">
              <Typography variant="body1"><b>Total {rupees(h.total)}</b></Typography>
              {h.difference != null && h.difference !== 0 && <Typography variant="body1" color="warning.main">
                Vendor claims {rupees(h.vendor_amount)} ({h.difference > 0 ? '+' : ''}{rupees(h.difference)})</Typography>}
              {h.status === 'approved' && <Typography variant="body1" color={h.balance > 0 ? 'warning.main' : 'success.main'}>To pay {rupees(h.balance)}</Typography>}
            </Stack>
            {h.status !== 'cancelled' && <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 2, flexWrap: 'wrap', rowGap: 1 }}>
              <Typography variant="subtitle2">Vendor's own bill</Typography>
              <TextField size="small" label="Their bill no." value={v.vendor_bill_no} onChange={(e) => setVend({ ...v, vendor_bill_no: e.target.value })} sx={{ width: 150 }} />
              <TextField size="small" type="date" label="Their date" InputLabelProps={{ shrink: true }} value={v.vendor_bill_date}
                onChange={(e) => setVend({ ...v, vendor_bill_date: e.target.value })} />
              <TextField size="small" label="Their amount ₹" value={v.vendor_amount} onChange={(e) => setVend({ ...v, vendor_amount: e.target.value })} sx={{ width: 140 }} />
              {draft && <TextField size="small" type="date" label="Our bill date" InputLabelProps={{ shrink: true }} value={v.bill_date}
                onChange={(e) => setVend({ ...v, bill_date: e.target.value })} />}
              <Button size="small" disabled={busy || !vend} onClick={() => act(async () => {
                const body: Row = { vendor_bill_no: v.vendor_bill_no, vendor_bill_date: v.vendor_bill_date || null, vendor_amount: v.vendor_amount === '' ? null : v.vendor_amount };
                if (draft) body.bill_date = v.bill_date;
                await api('put', `/payables/bills/${id}`, body); setVend(null);
              }, 'Saved')}>Save</Button>
            </Stack>}
            {draft && <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 1.5 }}>
              <Typography variant="subtitle2">Other line</Typography>
              <TextField size="small" label="Description (e.g. damage deduction)" value={other.description || ''} onChange={(e) => setOther({ ...other, description: e.target.value })} sx={{ width: 300 }} />
              <TextField size="small" label="Amount ₹ (− = deduct)" value={other.amount || ''} onChange={(e) => setOther({ ...other, amount: e.target.value })} sx={{ width: 160 }} />
              <Button size="small" disabled={busy || !other.description || !other.amount}
                onClick={() => act(async () => { await api('post', `/payables/bills/${id}/lines`, other); setOther({}); }, 'Line added')}>Add</Button>
            </Stack>}
            {h.allocations.length > 0 && <Box sx={{ mt: 2 }}>
              <Typography variant="subtitle2">Paid</Typography>
              {h.allocations.map((a: Row) => <Typography key={a.allocation_id} variant="body2">
                {a.payment_no} ({a.payment_date}): {rupees(a.amount)}{a.payment_status === 'cancelled' ? ' (cancelled)' : ''}</Typography>)}
            </Box>}
          </>}
        </DialogContent>
        <DialogActions>
          {draft && <Button variant="contained" disabled={busy} onClick={() => window.confirm('Approve this bill for payment? It gets its number and can then only be cancelled.')
            && act(() => api('post', `/payables/bills/${id}/approve`), 'Approved')}>Approve</Button>}
          {h?.status === 'approved' && <Button color="error" disabled={busy} onClick={() => {
            const reason = window.prompt('Why is this bill cancelled?');
            if (reason) act(() => api('post', `/payables/bills/${id}/cancel`, { reason }), 'Bill cancelled');
          }}>Cancel bill</Button>}
          <Button onClick={onClose}>Close</Button>
        </DialogActions>
      </Dialog>
    );
  };

/** Billing › Vendor bills (contracting v2, migration 046): what we owe each vendor per billing period, built from the trips they ran
 * (costs typed on the sheet / Trip Board, else priced from the vendor's agreement) and their monthly hires; approved with a number
 * (VB/26-27/0001), the vendor's own bill recorded against it. payables_api.py at /admin/payables. */
const VendorBillsPage: React.FC = () => {
  const [month, setMonth] = useState(thisMonth());
  const [status, setStatus] = useState('');
  const [party, setParty] = useState('');
  const [open, setOpen] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, notify] = useNotice();
  const list = useLoad<Row[]>(`/payables/bills?month=${month}${status ? `&status=${status}` : ''}`, []);
  const vendors = Array.from(new Map(list.data.map((b) => [b.party_id, b.party_name])).entries());
  const shown = list.data.filter((b) => !party || String(b.party_id) === party);
  const sum = (k: string, st?: string) => shown.filter((b) => !st || b.status === st).reduce((a, b) => a + (b[k] || 0), 0);
  return (
    <>
      <PageTitle title="Vendor bills" hint={<>Built from the month's trips per vendor and billing period: a trip's cost as typed on the trip sheet
        or Trip Board, else from the vendor's agreement (Agmt & Contracts › Vendors); a monthly hire is billed as a fee and covers that vehicle's
        trips. Cologic's own trucks get no bill; trips with no cost are left out. Building again replaces the month's drafts (approved bills are
        never touched). Record the vendor's own bill against ours: a difference shows before you approve. No TDS / GST yet.</>} />
      <Stack direction="row" spacing={2} alignItems="center" sx={{ mb: 2, flexWrap: 'wrap', rowGap: 1 }}>
        <TextField type="month" size="small" label="Month" value={month} onChange={(e) => setMonth(e.target.value || thisMonth())} InputLabelProps={{ shrink: true }} sx={{ width: 170 }} />
        <ToggleButtonGroup size="small" exclusive value={status} onChange={(_, v) => v !== null && setStatus(v)}>
          {[['', 'All'], ['draft', 'Drafts'], ['approved', 'Approved'], ['cancelled', 'Cancelled']].map(([k, l]) => <ToggleButton key={k} value={k}>{l}</ToggleButton>)}
        </ToggleButtonGroup>
        <TextField select size="small" label="Vendor" value={party} onChange={(e) => setParty(e.target.value)} sx={{ width: 220 }}>
          <MenuItem value="">All vendors</MenuItem>
          {vendors.map(([id, n]) => <MenuItem key={id} value={String(id)}>{n}</MenuItem>)}
        </TextField>
        <Button variant="contained" startIcon={<Build />} disabled={busy} onClick={async () => {
          if (!window.confirm(`Build the draft vendor bills of ${month}${party ? ' for this vendor' : ''}? Existing drafts of the month are replaced.`)) return;
          setBusy(true);
          try {
            const r = await api<Row>('post', '/payables/build', { month, party_id: party || null });
            notify(`${r.bills} draft bills, ${r['usage rows']} trips${r['trips with no cost'] ? `, ${r['trips with no cost']} with no cost left out` : ''}`, true);
            await list.reload();
          } catch (e) { notify(errMsg(e)); } finally { setBusy(false); }
        }}>Build drafts</Button>
        <Box sx={{ flex: 1 }} />
        <Typography variant="body2">Drafts {rupees(sum('total', 'draft'))} · approved {rupees(sum('total', 'approved'))} · to pay {rupees(sum('balance', 'approved'))}</Typography>
      </Stack>
      {list.error && <Alert severity="error" sx={{ mb: 2 }}>{list.error}</Alert>}
      <TableContainer sx={{ border: 1, borderColor: 'divider', borderRadius: 1 }}>
        <Table size="small" stickyHeader>
          <TableHead><TableRow><TableCell>Number</TableCell><TableCell>Vendor</TableCell><TableCell>Agreement</TableCell><TableCell>Period</TableCell>
            <TableCell>Date</TableCell><TableCell align="right">Lines</TableCell><TableCell align="right">Total ₹</TableCell><TableCell>Vendor's bill</TableCell>
            <TableCell align="right">To pay ₹</TableCell><TableCell>Status</TableCell></TableRow></TableHead>
          <TableBody>
            {shown.map((b) => (
              <TableRow key={b.bill_id} hover sx={{ cursor: 'pointer' }} onClick={() => setOpen(b.bill_id)}>
                <TableCell>{b.bill_no || <Typography variant="caption" color="text.secondary">draft</Typography>}</TableCell>
                <TableCell>{b.party_name}</TableCell>
                <TableCell>{b.agreement_code || <Typography variant="caption" color="text.secondary">trips</Typography>}</TableCell>
                <TableCell sx={{ whiteSpace: 'nowrap' }}>{b.period_from.slice(8)}–{b.period_to.slice(8)} {b.period_to.slice(0, 7)}</TableCell>
                <TableCell sx={{ whiteSpace: 'nowrap' }}>{b.bill_date}</TableCell>
                <TableCell align="right">{b.lines}</TableCell><TableCell align="right"><b>{rupees(b.total)}</b></TableCell>
                <TableCell>{b.vendor_bill_no || ''}{b.difference ? <Typography component="span" variant="caption" color="warning.main"> ({b.difference > 0 ? '+' : ''}{rupees(b.difference)})</Typography> : ''}</TableCell>
                <TableCell align="right">{b.status === 'approved' ? rupees(b.balance) : ''}</TableCell>
                <TableCell><Chip size="small" color={STATUS_COLOR[b.status]} label={b.status} /></TableCell>
              </TableRow>))}
            {!shown.length && <TableRow><TableCell colSpan={10}><Typography variant="body2" color="text.secondary">No vendor bills for {month}. Build the drafts.</Typography></TableCell></TableRow>}
          </TableBody>
        </Table>
      </TableContainer>
      <BillDialog id={open} onClose={() => setOpen(null)} onChanged={list.reload} notify={notify} />
      {notice}
    </>
  );
};

export default VendorBillsPage;
