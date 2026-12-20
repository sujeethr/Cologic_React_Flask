import React, { useState } from 'react';
import {
  Alert, Box, Button, Chip, Collapse, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, MenuItem, Stack, Table, TableBody,
  TableCell, TableContainer, TableHead, TableRow, TextField, ToggleButton, ToggleButtonGroup, Tooltip, Typography,
} from '@mui/material';
import { Build, DeleteOutline, KeyboardArrowDown, KeyboardArrowRight, Print, Settings } from '@mui/icons-material';
import { api, errMsg, PageTitle, Row, rupees, useLoad, useNotice } from '../admin/pricebook/kit';

const thisMonth = () => new Date().toISOString().slice(0, 7);
const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const CAT: Record<string, string> = { T: 'Transport', WH: 'Warehousing', C: 'Consumables', TR: 'Train' };
const STATUS_COLOR: Record<string, 'default' | 'success' | 'error'> = { draft: 'default', issued: 'success', cancelled: 'error' };
const esc = (s: any) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c] as string));

/** A printable tax invoice in a new window (the browser's Print / Save as PDF). */
const printInvoice = (h: Row) => {
  const co = h.company || {};
  const cu = h.customer || {};
  const intra = !h.igst;
  const rows = h.lines.map((l: Row) => `<tr><td>${l.line_no}</td><td>${esc(l.description)}</td><td>${esc(l.hsn_sac)}</td>
    <td class="r">${l.qty ?? ''}</td><td class="r">${l.rate != null ? rupees(l.rate) : ''}</td><td class="r">${rupees(l.amount)}</td>
    <td class="r">${l.gst_rate}%</td></tr>`).join('');
  const w = window.open('', '_blank');
  if (!w) return;
  w.document.write(`<html><head><title>${esc(h.invoice_no || 'Draft invoice')}</title><style>
    body{font-family:Arial,sans-serif;font-size:12px;margin:28px;color:#111} h1{font-size:18px;margin:0 0 4px}
    table{border-collapse:collapse;width:100%;margin-top:12px} td,th{border:1px solid #999;padding:5px;vertical-align:top}
    th{background:#eee;text-align:left} .r{text-align:right} .grid{display:flex;gap:24px;margin-top:12px} .grid>div{flex:1}
    .muted{color:#555} .tot td{border:none;padding:2px 5px} .draft{color:#b00;font-weight:bold}</style></head><body>
    <h1>${h.status === 'draft' ? '<span class="draft">DRAFT</span> ' : ''}Tax invoice ${esc(h.invoice_no || '')}</h1>
    <div class="muted">Date ${esc(h.invoice_date)} · Period ${esc(h.period_from)} to ${esc(h.period_to)}${h.due_date ? ` · Due ${esc(h.due_date)}` : ''}</div>
    <div class="grid"><div><b>${esc(co.COMPANY_LEGAL_NAME || 'Cologic')}</b><br>${esc(co.COMPANY_ADDRESS).replace(/\n/g, '<br>')}<br>
      GSTIN ${esc(h.supplier_gstin || '—')} · State ${esc(h.supplier_state || '—')}${co.COMPANY_PAN ? `<br>PAN ${esc(co.COMPANY_PAN)}` : ''}</div>
      <div><b>Bill to</b><br>${esc(cu.legal_entity || cu.name)}<br>${esc(cu.address || '').replace(/\n/g, '<br>')}<br>
      GSTIN ${esc(h.customer_gstin || 'unregistered')} · Place of supply ${esc(h.place_of_supply || '—')}</div></div>
    <table><tr><th>#</th><th>Description</th><th>HSN/SAC</th><th class="r">Qty</th><th class="r">Rate ₹</th><th class="r">Taxable ₹</th><th class="r">GST</th></tr>${rows}</table>
    <table class="tot" style="width:auto;margin-left:auto"><tr><td>Taxable</td><td class="r">${rupees(h.taxable)}</td></tr>
      ${intra ? `<tr><td>CGST</td><td class="r">${rupees(h.cgst)}</td></tr><tr><td>SGST</td><td class="r">${rupees(h.sgst)}</td></tr>`
    : `<tr><td>IGST</td><td class="r">${rupees(h.igst)}</td></tr>`}
      <tr><td>Round off</td><td class="r">${h.round_off}</td></tr><tr><td><b>Total</b></td><td class="r"><b>${rupees(h.total)}</b></td></tr></table>
    ${co.INVOICE_BANK_DETAILS ? `<p><b>Bank</b><br>${esc(co.INVOICE_BANK_DETAILS).replace(/\n/g, '<br>')}</p>` : ''}
    ${h.note ? `<p>${esc(h.note)}</p>` : ''}<script>window.print()</script></body></html>`);
  w.document.close();
};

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
        <TableCell>{l.hsn_sac}</TableCell>
        <TableCell align="right">{l.qty ?? ''}</TableCell>
        <TableCell align="right">{l.rate != null ? rupees(l.rate) : ''}</TableCell>
        <TableCell align="right">{rupees(l.amount)}</TableCell>
        <TableCell align="right">{l.gst_rate}%</TableCell>
        <TableCell>{draft && <Tooltip title="Remove this line (its usage goes back to unbilled)">
          <IconButton size="small" onClick={onDelete}><DeleteOutline fontSize="small" /></IconButton></Tooltip>}</TableCell>
      </TableRow>
      {l.usage.length > 0 && <TableRow><TableCell colSpan={10} sx={{ py: 0, border: open ? undefined : 0 }}>
        <Collapse in={open} unmountOnExit>
          <Table size="small" sx={{ ml: 6, width: 'auto', mb: 1 }}><TableBody>{l.usage.map((u: Row) => (
            <TableRow key={u.usage_id}><TableCell>{u.usage_date}</TableCell><TableCell>{u.trip_no || ''}</TableCell>
              <TableCell>{u.description}</TableCell><TableCell align="right">{u.sell_amount != null ? rupees(u.sell_amount) : ''}</TableCell>
              <TableCell><Typography variant="caption" color="text.secondary">{u.rate_source}</Typography></TableCell></TableRow>))}
          </TableBody></Table>
        </Collapse>
      </TableCell></TableRow>}
    </>
  );
};

const InvoiceDialog: React.FC<{ id: number | null; onClose: () => void; onChanged: () => void; notify: (m: string, ok?: boolean) => void }> =
  ({ id, onClose, onChanged, notify }) => {
    const inv = useLoad<Row | null>(id ? `/invoicing/invoices/${id}` : '/invoicing/company', null);
    const [busy, setBusy] = useState(false);
    const [date, setDate] = useState('');
    const [other, setOther] = useState<Row>({});
    const [cn, setCn] = useState<Row | null>(null);
    const [err, setErr] = useState('');
    if (!id) return null;
    const h = inv.data && inv.data.lines ? inv.data : null;
    const act = async (fn: () => Promise<any>, msg?: string) => {
      setBusy(true);
      try { await fn(); if (msg) notify(msg, true); setErr(''); onChanged(); await inv.reload(); } catch (e) { setErr(errMsg(e)); } finally { setBusy(false); }
    };
    const draft = h?.status === 'draft';
    return (
      <Dialog open onClose={onClose} maxWidth="lg" fullWidth>
        <DialogTitle>{h ? <>{h.invoice_no || 'Draft invoice'} · {h.party_name} · {CAT[h.category_code]}{h.agreement_code ? ` · ${h.agreement_code}` : ' · ad-hoc'}
          <Chip size="small" sx={{ ml: 1 }} color={STATUS_COLOR[h.status]} label={h.status} /></> : 'Invoice'}</DialogTitle>
        <DialogContent>
          {(inv.error || err) && <Alert severity="error" sx={{ mb: 1 }}>{inv.error || err}</Alert>}
          {h && <>
            <Stack direction="row" spacing={3} sx={{ mb: 1, flexWrap: 'wrap' }}>
              <Typography variant="body2">Period <b>{h.period_from}</b> to <b>{h.period_to}</b></Typography>
              <Typography variant="body2">Date <b>{h.invoice_date}</b>{h.due_date ? <> · due <b>{h.due_date}</b></> : ''}</Typography>
              <Typography variant="body2">From GSTIN {h.supplier_gstin || <i>not set (state {h.supplier_state || '?'})</i>} · customer {h.customer_gstin || 'unregistered'}
                {' '}· place of supply {h.place_of_supply || '—'}</Typography>
              {h.status === 'cancelled' && <Typography variant="body2" color="error">Cancelled: {h.cancel_reason}</Typography>}
            </Stack>
            <TableContainer sx={{ border: 1, borderColor: 'divider', borderRadius: 1 }}>
              <Table size="small">
                <TableHead><TableRow><TableCell padding="checkbox" /><TableCell>#</TableCell><TableCell>Kind</TableCell><TableCell>Description</TableCell>
                  <TableCell>HSN/SAC</TableCell><TableCell align="right">Qty</TableCell><TableCell align="right">Rate</TableCell>
                  <TableCell align="right">Taxable</TableCell><TableCell align="right">GST</TableCell><TableCell /></TableRow></TableHead>
                <TableBody>{h.lines.map((l: Row) => <LineRow key={l.line_id} l={l} draft={draft}
                  onDelete={() => act(() => api('delete', `/invoicing/invoice-lines/${l.line_id}`), 'Line removed')} />)}</TableBody>
              </Table>
            </TableContainer>
            <Stack direction="row" spacing={3} sx={{ mt: 1.5 }} justifyContent="flex-end">
              <Typography variant="body2">Taxable {rupees(h.taxable)}</Typography>
              {h.igst ? <Typography variant="body2">IGST {rupees(h.igst)}</Typography>
                : <Typography variant="body2">CGST {rupees(h.cgst)} · SGST {rupees(h.sgst)}</Typography>}
              <Typography variant="body2">Round off {h.round_off}</Typography>
              <Typography variant="body1"><b>Total {rupees(h.total)}</b></Typography>
              {h.status === 'issued' && <Typography variant="body1" color={h.balance > 0 ? 'warning.main' : 'success.main'}>Balance {rupees(h.balance)}</Typography>}
            </Stack>
            {draft && <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 2, flexWrap: 'wrap', rowGap: 1 }}>
              <Typography variant="subtitle2">Other line</Typography>
              <TextField size="small" label="Description" value={other.description || ''} onChange={(e) => setOther({ ...other, description: e.target.value })} sx={{ width: 280 }} />
              <TextField size="small" label="Taxable ₹" value={other.amount || ''} onChange={(e) => setOther({ ...other, amount: e.target.value })} sx={{ width: 120 }} />
              <TextField size="small" label="GST %" value={other.gst_rate ?? '18'} onChange={(e) => setOther({ ...other, gst_rate: e.target.value })} sx={{ width: 80 }} />
              <TextField size="small" label="HSN/SAC" value={other.hsn_sac ?? '996511'} onChange={(e) => setOther({ ...other, hsn_sac: e.target.value })} sx={{ width: 110 }} />
              <Button size="small" disabled={busy || !other.description || !other.amount}
                onClick={() => act(async () => { await api('post', `/invoicing/invoices/${id}/lines`, { gst_rate: 18, hsn_sac: '996511', ...other }); setOther({}); }, 'Line added')}>Add</Button>
            </Stack>}
            {(h.allocations.length > 0 || h.credit_notes.length > 0) && <Box sx={{ mt: 2 }}>
              <Typography variant="subtitle2">Knocked off</Typography>
              {h.allocations.map((a: Row) => <Typography key={a.allocation_id} variant="body2">
                {a.receipt_no ? `Receipt ${a.receipt_no} (${a.receipt_date})` : `Credit note ${a.cn_no}`}: {rupees(a.amount)}
                {(a.receipt_status === 'cancelled' || a.cn_status === 'cancelled') ? ' (cancelled)' : ''}</Typography>)}
              {h.credit_notes.map((c: Row) => <Stack key={c.credit_note_id} direction="row" spacing={1} alignItems="center">
                <Typography variant="body2">{c.cn_no} · {c.cn_date} · {c.reason} · {rupees(c.total)} {c.status === 'cancelled' ? '(cancelled)' : ''}</Typography>
                {c.status === 'issued' && <Button size="small" color="error" disabled={busy}
                  onClick={() => window.confirm(`Cancel credit note ${c.cn_no}?`) && act(() => api('post', `/invoicing/credit-notes/${c.credit_note_id}/cancel`), 'Credit note cancelled')}>Cancel</Button>}
              </Stack>)}
            </Box>}
            {cn && <Box sx={{ mt: 2, p: 1.5, border: 1, borderColor: 'divider', borderRadius: 1 }}>
              <Typography variant="subtitle2" sx={{ mb: 1 }}>Credit note against {h.invoice_no}</Typography>
              <Stack direction="row" spacing={1} sx={{ flexWrap: 'wrap', rowGap: 1 }}>
                <TextField size="small" type="date" label="Date" InputLabelProps={{ shrink: true }} value={cn.cn_date} onChange={(e) => setCn({ ...cn, cn_date: e.target.value })} />
                <TextField size="small" label="Reason" value={cn.reason || ''} onChange={(e) => setCn({ ...cn, reason: e.target.value })} sx={{ width: 240 }} />
                <TextField size="small" label="Line description" value={cn.description || ''} onChange={(e) => setCn({ ...cn, description: e.target.value })} sx={{ width: 220 }} />
                <TextField size="small" label="Taxable ₹" value={cn.amount || ''} onChange={(e) => setCn({ ...cn, amount: e.target.value })} sx={{ width: 120 }} />
                <Button variant="contained" size="small" disabled={busy || !cn.reason || !cn.amount}
                  onClick={() => act(async () => {
                    await api('post', '/invoicing/credit-notes', { invoice_id: id, cn_date: cn.cn_date, reason: cn.reason,
                      lines: [{ description: cn.description || cn.reason, amount: cn.amount }] });
                    setCn(null);
                  }, 'Credit note issued')}>Issue credit note</Button>
                <Button size="small" onClick={() => setCn(null)}>Close</Button>
              </Stack>
              <Typography variant="caption" color="text.secondary">GST is added at the invoice's rate and split as on the invoice.</Typography>
            </Box>}
          </>}
        </DialogContent>
        <DialogActions>
          {h && <Button startIcon={<Print />} onClick={() => printInvoice(h)}>{draft ? 'Print draft' : 'Print'}</Button>}
          {draft && <>
            <TextField size="small" type="date" label="Invoice date" InputLabelProps={{ shrink: true }} value={date || h?.invoice_date || ''}
              onChange={(e) => setDate(e.target.value)} sx={{ width: 170 }} />
            <Button variant="contained" disabled={busy} onClick={() => window.confirm('Issue this invoice? It gets its number and can then only be cancelled or credited.')
              && act(() => api('post', `/invoicing/invoices/${id}/issue`, { invoice_date: date || h?.invoice_date }), 'Issued')}>Issue</Button>
          </>}
          {h?.status === 'issued' && <>
            <Button disabled={busy || !!cn} onClick={() => setCn({ cn_date: today() })}>Credit note</Button>
            <Button color="error" disabled={busy} onClick={() => {
              const reason = window.prompt('Why is this invoice cancelled?');
              if (reason) act(() => api('post', `/invoicing/invoices/${id}/cancel`, { reason }), 'Invoice cancelled');
            }}>Cancel invoice</Button>
          </>}
          <Button onClick={onClose}>Close</Button>
        </DialogActions>
      </Dialog>
    );
  };

const CompanyDialog: React.FC<{ open: boolean; onClose: () => void; notify: (m: string, ok?: boolean) => void }> = ({ open, onClose, notify }) => {
  const co = useLoad<Row>('/invoicing/company', {});
  const [v, setV] = useState<Row | null>(null);
  if (!open) return null;
  const val = v || co.data;
  const F: [string, string, boolean?][] = [['COMPANY_LEGAL_NAME', 'Legal name'], ['COMPANY_GSTIN', 'GSTIN (one registration for all; a warehouse GSTIN wins)'],
    ['COMPANY_PAN', 'PAN'], ['COMPANY_ADDRESS', 'Address', true], ['INVOICE_DEFAULT_TERMS_DAYS', 'Payment days (when the customer / agreement has none)'],
    ['INVOICE_BANK_DETAILS', 'Bank details on the invoice', true]];
  return (
    <Dialog open onClose={onClose} maxWidth="sm" fullWidth>
      <DialogTitle>Company details on invoices</DialogTitle>
      <DialogContent><Stack spacing={1.5} sx={{ mt: 1 }}>
        {F.map(([k, l, multi]) => <TextField key={k} size="small" label={l} multiline={!!multi} minRows={multi ? 2 : undefined}
          value={val[k] || ''} onChange={(e) => setV({ ...val, [k]: e.target.value })} />)}
      </Stack></DialogContent>
      <DialogActions><Button onClick={onClose}>Close</Button>
        <Button variant="contained" onClick={async () => {
          try { await api('put', '/invoicing/company', val); notify('Saved', true); await co.reload(); setV(null); onClose(); } catch (e) { notify(errMsg(e)); }
        }}>Save</Button></DialogActions>
    </Dialog>
  );
};

/** Billing › Invoices (contracting v2, migration 045): drafts built from agreements + usage per customer x category x period,
 * issued with a number per financial year (CL/26-27/0001), cancelled or credited. invoicing_api.py at /admin/invoicing. */
const InvoicesPage: React.FC = () => {
  const [month, setMonth] = useState(thisMonth());
  const [status, setStatus] = useState('');
  const [party, setParty] = useState('');
  const [open, setOpen] = useState<number | null>(null);
  const [company, setCompany] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, notify] = useNotice();
  const list = useLoad<Row[]>(`/invoicing/invoices?month=${month}${status ? `&status=${status}` : ''}`, []);
  const parties = Array.from(new Map(list.data.map((i) => [i.party_id, i.party_name])).entries());
  const shown = list.data.filter((i) => !party || String(i.party_id) === party);
  const sum = (k: string, st?: string) => shown.filter((i) => !st || i.status === st).reduce((a, i) => a + (i[k] || 0), 0);
  return (
    <>
      <PageTitle title="Invoices" hint={<>Drafts are built from the month's agreements and usage: one invoice per customer, category and billing
        period (an agreement's cycle: monthly or the three 10-day bills; ad-hoc trips on the customer's monthly invoice). Contract fees are
        billed in full; trips on a per-trip contract are included up to its quantity and charged beyond it. Building again replaces the
        month's drafts (issued invoices are never touched). Issue gives the number; after that only a credit note or cancelling changes it.</>} />
      <Stack direction="row" spacing={2} alignItems="center" sx={{ mb: 2, flexWrap: 'wrap', rowGap: 1 }}>
        <TextField type="month" size="small" label="Month" value={month} onChange={(e) => setMonth(e.target.value || thisMonth())} InputLabelProps={{ shrink: true }} sx={{ width: 170 }} />
        <ToggleButtonGroup size="small" exclusive value={status} onChange={(_, v) => v !== null && setStatus(v)}>
          {[['', 'All'], ['draft', 'Drafts'], ['issued', 'Issued'], ['cancelled', 'Cancelled']].map(([k, l]) => <ToggleButton key={k} value={k}>{l}</ToggleButton>)}
        </ToggleButtonGroup>
        <TextField select size="small" label="Customer" value={party} onChange={(e) => setParty(e.target.value)} sx={{ width: 240 }}>
          <MenuItem value="">All customers</MenuItem>
          {parties.map(([id, n]) => <MenuItem key={id} value={String(id)}>{n}</MenuItem>)}
        </TextField>
        <Button variant="contained" startIcon={<Build />} disabled={busy} onClick={async () => {
          if (!window.confirm(`Build the draft invoices of ${month}${party ? ' for this customer' : ''}? Existing drafts of the month are replaced.`)) return;
          setBusy(true);
          try {
            const r = await api<Row>('post', '/invoicing/build', { month, party_id: party || null });
            notify(`${r.invoices} draft invoices, ${r['usage rows']} usage rows${r['left out (no amount)'] ? `, ${r['left out (no amount)']} left out (no amount)` : ''}`, true);
            await list.reload();
          } catch (e) { notify(errMsg(e)); } finally { setBusy(false); }
        }}>Build drafts</Button>
        <Tooltip title="Company details on invoices"><IconButton onClick={() => setCompany(true)}><Settings /></IconButton></Tooltip>
        <Box sx={{ flex: 1 }} />
        <Typography variant="body2">Drafts {rupees(sum('total', 'draft'))} · issued {rupees(sum('total', 'issued'))} · owed {rupees(sum('balance', 'issued'))}</Typography>
      </Stack>
      {list.error && <Alert severity="error" sx={{ mb: 2 }}>{list.error}</Alert>}
      <TableContainer sx={{ border: 1, borderColor: 'divider', borderRadius: 1 }}>
        <Table size="small" stickyHeader>
          <TableHead><TableRow><TableCell>Number</TableCell><TableCell>Customer</TableCell><TableCell>Category</TableCell><TableCell>Agreement</TableCell>
            <TableCell>Period</TableCell><TableCell>Date</TableCell><TableCell align="right">Lines</TableCell><TableCell align="right">Taxable ₹</TableCell>
            <TableCell align="right">GST ₹</TableCell><TableCell align="right">Total ₹</TableCell><TableCell align="right">Balance ₹</TableCell><TableCell>Status</TableCell></TableRow></TableHead>
          <TableBody>
            {shown.map((i) => (
              <TableRow key={i.invoice_id} hover sx={{ cursor: 'pointer' }} onClick={() => setOpen(i.invoice_id)}>
                <TableCell>{i.invoice_no || <Typography variant="caption" color="text.secondary">draft</Typography>}</TableCell>
                <TableCell>{i.party_name}</TableCell><TableCell>{CAT[i.category_code]}</TableCell>
                <TableCell>{i.agreement_code || <Typography variant="caption" color="text.secondary">ad-hoc</Typography>}</TableCell>
                <TableCell sx={{ whiteSpace: 'nowrap' }}>{i.period_from.slice(8)}–{i.period_to.slice(8)} {i.period_to.slice(0, 7)}</TableCell>
                <TableCell sx={{ whiteSpace: 'nowrap' }}>{i.invoice_date}</TableCell>
                <TableCell align="right">{i.lines}</TableCell><TableCell align="right">{rupees(i.taxable)}</TableCell>
                <TableCell align="right">{rupees(i.cgst + i.sgst + i.igst)}</TableCell><TableCell align="right"><b>{rupees(i.total)}</b></TableCell>
                <TableCell align="right">{i.status === 'issued' ? rupees(i.balance) : ''}</TableCell>
                <TableCell><Chip size="small" color={STATUS_COLOR[i.status]} label={i.status} /></TableCell>
              </TableRow>))}
            {!shown.length && <TableRow><TableCell colSpan={12}><Typography variant="body2" color="text.secondary">No invoices for {month}. Build the drafts.</Typography></TableCell></TableRow>}
          </TableBody>
        </Table>
      </TableContainer>
      <InvoiceDialog id={open} onClose={() => setOpen(null)} onChanged={list.reload} notify={notify} />
      <CompanyDialog open={company} onClose={() => setCompany(false)} notify={notify} />
      {notice}
    </>
  );
};

export default InvoicesPage;
