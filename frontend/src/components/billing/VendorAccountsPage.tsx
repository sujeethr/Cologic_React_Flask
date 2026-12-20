import React, { useState } from 'react';
import {
  Alert, Box, Button, Chip, MenuItem, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TextField, Typography,
} from '@mui/material';
import { api, errMsg, PageTitle, Row, rupees, Section, useLoad, useNotice, useOptions } from '../admin/pricebook/kit';

const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const MODES = ['bank', 'upi', 'cheque', 'cash', 'other'];

/** Billing › Vendor accounts (contracting v2, migration 046): what we owe each vendor on approved bills (ageing by due date), payments
 * knocked off against bills (oldest due first) and the vendor's ledger. payables_api.py at /admin/payables. */
const VendorAccountsPage: React.FC = () => {
  const opts = useOptions();
  const out = useLoad<Row[]>('/payables/outstanding', []);
  const [party, setParty] = useState('');
  const led = useLoad<Row[]>(party ? `/payables/ledger?party_id=${party}` : '/payables/outstanding', []);
  const pays = useLoad<Row[]>(`/payables/payments${party ? `?party_id=${party}` : ''}`, []);
  const [np, setNp] = useState<Row>({ payment_date: today(), mode: 'bank' });
  const [busy, setBusy] = useState(false);
  const [notice, notify] = useNotice();
  const vendors = opts.data.parties.filter((p) => p.party_type !== 'customer');
  const reload = async () => { await Promise.all([out.reload(), led.reload(), pays.reload()]); };
  const tot = out.data.reduce((a, o) => ({ owed: a.owed + o.owed, over: a.over + o.d1_30 + o.d31_60 + o.d60_plus }), { owed: 0, over: 0 });
  return (
    <>
      <PageTitle title="Vendor accounts" hint={<>What we owe each vendor on approved bills, aged by due date; payments knocked off against
        bills, oldest due first. Pick a vendor for their ledger. No TDS yet: amounts are gross.</>} />
      {(out.error || pays.error) && <Alert severity="error" sx={{ mb: 2 }}>{out.error || pays.error}</Alert>}
      <Section title="To pay" action={<Typography variant="body2">Owed {rupees(tot.owed)} · overdue {rupees(tot.over)}</Typography>}>
        <TableContainer><Table size="small">
          <TableHead><TableRow><TableCell>Vendor</TableCell><TableCell align="right">Owed ₹</TableCell><TableCell align="right">Not due</TableCell>
            <TableCell align="right">1–30</TableCell><TableCell align="right">31–60</TableCell><TableCell align="right">60+</TableCell>
            <TableCell align="right">Paid, not knocked off</TableCell></TableRow></TableHead>
          <TableBody>
            {out.data.map((o) => (
              <TableRow key={o.party_id} hover selected={String(o.party_id) === party} sx={{ cursor: 'pointer' }} onClick={() => setParty(String(o.party_id))}>
                <TableCell>{o.party_name}</TableCell><TableCell align="right"><b>{rupees(o.owed)}</b></TableCell>
                <TableCell align="right">{rupees(o.not_due)}</TableCell><TableCell align="right">{rupees(o.d1_30)}</TableCell>
                <TableCell align="right">{rupees(o.d31_60)}</TableCell>
                <TableCell align="right" sx={{ color: o.d60_plus ? 'error.main' : undefined }}>{rupees(o.d60_plus)}</TableCell>
                <TableCell align="right">{o.unallocated ? rupees(o.unallocated) : ''}</TableCell>
              </TableRow>))}
            {!out.data.length && <TableRow><TableCell colSpan={7}><Typography variant="body2" color="text.secondary">Nothing to pay: no approved bills open.</Typography></TableCell></TableRow>}
          </TableBody>
        </Table></TableContainer>
      </Section>

      <Stack direction="row" spacing={2} alignItems="center" sx={{ my: 2 }}>
        <TextField select size="small" label="Vendor" value={party} onChange={(e) => setParty(e.target.value)} sx={{ width: 300 }}>
          <MenuItem value="">All vendors (payments)</MenuItem>
          {vendors.map((p) => <MenuItem key={p.party_id} value={String(p.party_id)}>{p.name}</MenuItem>)}
        </TextField>
      </Stack>

      {party && <Section title="New payment" hint="Knocked off against this vendor's oldest due bills; the rest stays as an advance.">
        <Stack direction="row" spacing={1} sx={{ flexWrap: 'wrap', rowGap: 1 }}>
          <TextField size="small" type="date" label="Date" InputLabelProps={{ shrink: true }} value={np.payment_date} onChange={(e) => setNp({ ...np, payment_date: e.target.value })} />
          <TextField size="small" label="Amount paid ₹" value={np.amount || ''} onChange={(e) => setNp({ ...np, amount: e.target.value })} sx={{ width: 150 }} />
          <TextField select size="small" label="Mode" value={np.mode} onChange={(e) => setNp({ ...np, mode: e.target.value })} sx={{ width: 110 }}>
            {MODES.map((m) => <MenuItem key={m} value={m}>{m}</MenuItem>)}
          </TextField>
          <TextField size="small" label="Reference (UTR / cheque)" value={np.reference || ''} onChange={(e) => setNp({ ...np, reference: e.target.value })} sx={{ width: 200 }} />
          <TextField size="small" label="Note" value={np.note || ''} onChange={(e) => setNp({ ...np, note: e.target.value })} sx={{ width: 180 }} />
          <Button variant="contained" disabled={busy || !np.amount} onClick={async () => {
            setBusy(true);
            try {
              const r = await api<Row>('post', '/payables/payments', { ...np, party_id: party });
              notify(`Payment ${r.payment_no}`, true); setNp({ payment_date: today(), mode: 'bank' }); await reload();
            } catch (e) { notify(errMsg(e)); } finally { setBusy(false); }
          }}>Save payment</Button>
        </Stack>
      </Section>}

      <Section title="Payments">
        <TableContainer><Table size="small">
          <TableHead><TableRow><TableCell>Number</TableCell><TableCell>Date</TableCell><TableCell>Vendor</TableCell><TableCell align="right">Paid ₹</TableCell>
            <TableCell>Mode · ref</TableCell><TableCell>Knocked off</TableCell><TableCell align="right">Advance ₹</TableCell><TableCell /></TableRow></TableHead>
          <TableBody>
            {pays.data.map((r) => (
              <TableRow key={r.payment_id} sx={{ opacity: r.status === 'cancelled' ? 0.5 : 1 }}>
                <TableCell>{r.payment_no}</TableCell><TableCell>{r.payment_date}</TableCell><TableCell>{r.party_name}</TableCell>
                <TableCell align="right">{rupees(r.amount)}</TableCell><TableCell>{r.mode}{r.reference ? ` · ${r.reference}` : ''}</TableCell>
                <TableCell>{(r.allocations || []).map((a: Row) => (
                  <Chip key={a.allocation_id} size="small" variant="outlined" sx={{ mr: 0.5, mb: 0.5 }} label={`${a.bill_no} ${rupees(a.amount)}`}
                    onDelete={r.status === 'active' ? async () => {
                      try { await api('delete', `/payables/bill-allocations/${a.allocation_id}`); await reload(); } catch (e) { notify(errMsg(e)); }
                    } : undefined} />))}</TableCell>
                <TableCell align="right">{r.unallocated ? rupees(r.unallocated) : ''}</TableCell>
                <TableCell sx={{ whiteSpace: 'nowrap' }}>
                  {r.status === 'active' && r.unallocated > 0 && <Button size="small" onClick={async () => {
                    try { await api('post', `/payables/payments/${r.payment_id}/allocate`, { auto: true }); await reload(); } catch (e) { notify(errMsg(e)); }
                  }}>Knock off</Button>}
                  {r.status === 'active' ? <Button size="small" color="error" onClick={async () => {
                    if (!window.confirm(`Cancel payment ${r.payment_no}? Its knock-offs are removed.`)) return;
                    try { await api('post', `/payables/payments/${r.payment_id}/cancel`); notify('Payment cancelled', true); await reload(); } catch (e) { notify(errMsg(e)); }
                  }}>Cancel</Button> : <Chip size="small" label="cancelled" />}
                </TableCell>
              </TableRow>))}
            {!pays.data.length && <TableRow><TableCell colSpan={8}><Typography variant="body2" color="text.secondary">No payments.</Typography></TableCell></TableRow>}
          </TableBody>
        </Table></TableContainer>
      </Section>

      {party && <Section title="Ledger" hint="Credit = a bill we owe; debit = a payment; balance = what we still owe.">
        <TableContainer><Table size="small">
          <TableHead><TableRow><TableCell>Date</TableCell><TableCell>Document</TableCell><TableCell>Number</TableCell><TableCell>Vendor's ref</TableCell>
            <TableCell>Due</TableCell><TableCell align="right">Debit ₹</TableCell><TableCell align="right">Credit ₹</TableCell><TableCell align="right">Balance ₹</TableCell></TableRow></TableHead>
          <TableBody>
            {led.data.map((r) => (
              <TableRow key={`${r.doc_type}-${r.doc_id}`}>
                <TableCell>{r.doc_date}</TableCell><TableCell>{r.doc_type === 'bill' ? 'Bill' : 'Payment'}</TableCell><TableCell>{r.doc_no}</TableCell>
                <TableCell>{r.ref || ''}</TableCell><TableCell>{r.due_date || ''}</TableCell>
                <TableCell align="right">{r.debit ? rupees(r.debit) : ''}</TableCell><TableCell align="right">{r.credit ? rupees(r.credit) : ''}</TableCell>
                <TableCell align="right"><b>{rupees(r.balance)}</b></TableCell>
              </TableRow>))}
            {!led.data.length && <TableRow><TableCell colSpan={8}><Typography variant="body2" color="text.secondary">No approved bills or payments yet.</Typography></TableCell></TableRow>}
          </TableBody>
        </Table></TableContainer>
      </Section>}
      <Box sx={{ height: 8 }} />
      {notice}
    </>
  );
};

export default VendorAccountsPage;
