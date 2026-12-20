import React, { useState } from 'react';
import {
  Alert, Box, Button, Chip, MenuItem, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TextField, Typography,
} from '@mui/material';
import { api, errMsg, PageTitle, Row, rupees, Section, useLoad, useNotice, useOptions } from '../admin/pricebook/kit';

const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const DOC: Record<string, string> = { invoice: 'Invoice', receipt: 'Receipt', credit_note: 'Credit note' };
const MODES = ['bank', 'upi', 'cheque', 'cash', 'other'];

/** Billing › Customer accounts (contracting v2, migration 045): what each customer owes (ageing by due date), receipts knocked off
 * against invoices (oldest due first unless split by hand), and the customer's ledger. invoicing_api.py at /admin/invoicing. */
const AccountsPage: React.FC = () => {
  const opts = useOptions();
  const out = useLoad<Row[]>('/invoicing/outstanding', []);
  const [party, setParty] = useState('');
  const led = useLoad<Row[]>(party ? `/invoicing/ledger?party_id=${party}` : '/invoicing/outstanding', []);
  const rcs = useLoad<Row[]>(`/invoicing/receipts${party ? `?party_id=${party}` : ''}`, []);
  const [nr, setNr] = useState<Row>({ receipt_date: today(), mode: 'bank' });
  const [busy, setBusy] = useState(false);
  const [notice, notify] = useNotice();
  const customers = opts.data.parties.filter((p) => p.party_type !== 'vendor');
  const reload = async () => { await Promise.all([out.reload(), led.reload(), rcs.reload()]); };
  const tot = out.data.reduce((a, o) => ({ owed: a.owed + o.owed, over: a.over + o.d1_30 + o.d31_60 + o.d61_90 + o.d90_plus }), { owed: 0, over: 0 });
  return (
    <>
      <PageTitle title="Customer accounts" hint={<>What each customer owes on issued invoices, aged by due date; receipts (with TDS the
        customer deducted) knocked off against invoices, oldest due first; credit notes reduce the invoice they are against. Pick a customer
        for their ledger.</>} />
      {(out.error || rcs.error) && <Alert severity="error" sx={{ mb: 2 }}>{out.error || rcs.error}</Alert>}
      <Section title="Outstanding" action={<Typography variant="body2">Owed {rupees(tot.owed)} · overdue {rupees(tot.over)}</Typography>}>
        <TableContainer><Table size="small">
          <TableHead><TableRow><TableCell>Customer</TableCell><TableCell align="right">Owed ₹</TableCell><TableCell align="right">Not due</TableCell>
            <TableCell align="right">1–30</TableCell><TableCell align="right">31–60</TableCell><TableCell align="right">61–90</TableCell>
            <TableCell align="right">90+</TableCell><TableCell align="right">Not knocked off</TableCell></TableRow></TableHead>
          <TableBody>
            {out.data.map((o) => (
              <TableRow key={o.party_id} hover selected={String(o.party_id) === party} sx={{ cursor: 'pointer' }} onClick={() => setParty(String(o.party_id))}>
                <TableCell>{o.party_name}</TableCell><TableCell align="right"><b>{rupees(o.owed)}</b></TableCell>
                <TableCell align="right">{rupees(o.not_due)}</TableCell><TableCell align="right">{rupees(o.d1_30)}</TableCell>
                <TableCell align="right">{rupees(o.d31_60)}</TableCell><TableCell align="right">{rupees(o.d61_90)}</TableCell>
                <TableCell align="right" sx={{ color: o.d90_plus ? 'error.main' : undefined }}>{rupees(o.d90_plus)}</TableCell>
                <TableCell align="right">{o.unallocated ? rupees(o.unallocated) : ''}</TableCell>
              </TableRow>))}
            {!out.data.length && <TableRow><TableCell colSpan={8}><Typography variant="body2" color="text.secondary">Nothing owed: no issued invoices open.</Typography></TableCell></TableRow>}
          </TableBody>
        </Table></TableContainer>
      </Section>

      <Stack direction="row" spacing={2} alignItems="center" sx={{ my: 2 }}>
        <TextField select size="small" label="Customer" value={party} onChange={(e) => setParty(e.target.value)} sx={{ width: 300 }}>
          <MenuItem value="">All customers (receipts)</MenuItem>
          {customers.map((p) => <MenuItem key={p.party_id} value={String(p.party_id)}>{p.name}</MenuItem>)}
        </TextField>
      </Stack>

      {party && <Section title="New receipt" hint="Knocked off against this customer's oldest due invoices; the rest stays on account.">
        <Stack direction="row" spacing={1} sx={{ flexWrap: 'wrap', rowGap: 1 }}>
          <TextField size="small" type="date" label="Date" InputLabelProps={{ shrink: true }} value={nr.receipt_date} onChange={(e) => setNr({ ...nr, receipt_date: e.target.value })} />
          <TextField size="small" label="Amount received ₹" value={nr.amount || ''} onChange={(e) => setNr({ ...nr, amount: e.target.value })} sx={{ width: 150 }} />
          <TextField size="small" label="TDS deducted ₹" value={nr.tds_amount || ''} onChange={(e) => setNr({ ...nr, tds_amount: e.target.value })} sx={{ width: 140 }} />
          <TextField select size="small" label="Mode" value={nr.mode} onChange={(e) => setNr({ ...nr, mode: e.target.value })} sx={{ width: 110 }}>
            {MODES.map((m) => <MenuItem key={m} value={m}>{m}</MenuItem>)}
          </TextField>
          <TextField size="small" label="Reference (UTR / cheque)" value={nr.reference || ''} onChange={(e) => setNr({ ...nr, reference: e.target.value })} sx={{ width: 200 }} />
          <TextField size="small" label="Note" value={nr.note || ''} onChange={(e) => setNr({ ...nr, note: e.target.value })} sx={{ width: 180 }} />
          <Button variant="contained" disabled={busy || !(nr.amount || nr.tds_amount)} onClick={async () => {
            setBusy(true);
            try {
              const r = await api<Row>('post', '/invoicing/receipts', { ...nr, party_id: party });
              notify(`Receipt ${r.receipt_no}`, true); setNr({ receipt_date: today(), mode: 'bank' }); await reload();
            } catch (e) { notify(errMsg(e)); } finally { setBusy(false); }
          }}>Save receipt</Button>
        </Stack>
      </Section>}

      <Section title="Receipts">
        <TableContainer><Table size="small">
          <TableHead><TableRow><TableCell>Number</TableCell><TableCell>Date</TableCell><TableCell>Customer</TableCell><TableCell align="right">Received ₹</TableCell>
            <TableCell align="right">TDS ₹</TableCell><TableCell>Mode · ref</TableCell><TableCell>Knocked off</TableCell><TableCell align="right">On account ₹</TableCell><TableCell /></TableRow></TableHead>
          <TableBody>
            {rcs.data.map((r) => (
              <TableRow key={r.receipt_id} sx={{ opacity: r.status === 'cancelled' ? 0.5 : 1 }}>
                <TableCell>{r.receipt_no}</TableCell><TableCell>{r.receipt_date}</TableCell><TableCell>{r.party_name}</TableCell>
                <TableCell align="right">{rupees(r.amount)}</TableCell><TableCell align="right">{r.tds_amount ? rupees(r.tds_amount) : ''}</TableCell>
                <TableCell>{r.mode}{r.reference ? ` · ${r.reference}` : ''}</TableCell>
                <TableCell>{(r.allocations || []).map((a: Row) => (
                  <Chip key={a.allocation_id} size="small" variant="outlined" sx={{ mr: 0.5, mb: 0.5 }} label={`${a.invoice_no} ${rupees(a.amount)}`}
                    onDelete={r.status === 'active' ? async () => {
                      try { await api('delete', `/invoicing/allocations/${a.allocation_id}`); await reload(); } catch (e) { notify(errMsg(e)); }
                    } : undefined} />))}</TableCell>
                <TableCell align="right">{r.unallocated ? rupees(r.unallocated) : ''}</TableCell>
                <TableCell sx={{ whiteSpace: 'nowrap' }}>
                  {r.status === 'active' && r.unallocated > 0 && <Button size="small" onClick={async () => {
                    try { await api('post', `/invoicing/receipts/${r.receipt_id}/allocate`, { auto: true }); await reload(); } catch (e) { notify(errMsg(e)); }
                  }}>Knock off</Button>}
                  {r.status === 'active' ? <Button size="small" color="error" onClick={async () => {
                    if (!window.confirm(`Cancel receipt ${r.receipt_no}? Its knock-offs are removed.`)) return;
                    try { await api('post', `/invoicing/receipts/${r.receipt_id}/cancel`); notify('Receipt cancelled', true); await reload(); } catch (e) { notify(errMsg(e)); }
                  }}>Cancel</Button> : <Chip size="small" label="cancelled" />}
                </TableCell>
              </TableRow>))}
            {!rcs.data.length && <TableRow><TableCell colSpan={9}><Typography variant="body2" color="text.secondary">No receipts.</Typography></TableCell></TableRow>}
          </TableBody>
        </Table></TableContainer>
      </Section>

      {party && <Section title="Ledger">
        <TableContainer><Table size="small">
          <TableHead><TableRow><TableCell>Date</TableCell><TableCell>Document</TableCell><TableCell>Number</TableCell><TableCell>Due</TableCell>
            <TableCell align="right">Debit ₹</TableCell><TableCell align="right">Credit ₹</TableCell><TableCell align="right">Balance ₹</TableCell></TableRow></TableHead>
          <TableBody>
            {led.data.map((r) => (
              <TableRow key={`${r.doc_type}-${r.doc_id}`}>
                <TableCell>{r.doc_date}</TableCell><TableCell>{DOC[r.doc_type]}</TableCell><TableCell>{r.doc_no}</TableCell><TableCell>{r.due_date || ''}</TableCell>
                <TableCell align="right">{r.debit ? rupees(r.debit) : ''}</TableCell><TableCell align="right">{r.credit ? rupees(r.credit) : ''}</TableCell>
                <TableCell align="right"><b>{rupees(r.balance)}</b></TableCell>
              </TableRow>))}
            {!led.data.length && <TableRow><TableCell colSpan={7}><Typography variant="body2" color="text.secondary">No issued invoices, receipts or credit notes yet.</Typography></TableCell></TableRow>}
          </TableBody>
        </Table></TableContainer>
      </Section>}
      <Box sx={{ height: 8 }} />
      {notice}
    </>
  );
};

export default AccountsPage;
