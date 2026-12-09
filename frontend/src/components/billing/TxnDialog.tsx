/** One billing transaction: header, lines, add an add-on or other line, status, and share (UPI QR, WhatsApp, email). */
import React, { useEffect, useState } from 'react';
import {
  Alert, Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle, Divider, IconButton, MenuItem, Stack, Table, TableBody,
  TableCell, TableHead, TableRow, TextField, Tooltip, Typography,
} from '@mui/material';
import { Close, DeleteOutline, Email, QrCode2, WhatsApp } from '@mui/icons-material';
import { bapi, dayText, errMsg, monthText, Row, rupees, SourceChip, StatusChip } from './bkit';

const SRC: Record<string, string> = {
  agreement: 'agreement', city_card: 'city card', truck_rate: 'truck rate', actuals: 'at actuals', contract: 'contract', quote: 'quoted',
  manual: 'typed', included: 'on the contract', overage: 'over the contract',
};
const num = (v: any) => Number(v || 0).toLocaleString('en-IN');

const TxnDialog: React.FC<{ type: string; id: number | null; onClose: () => void; onChanged?: () => void; addons: Row[] }> =
  ({ type, id: shownId, onClose, onChanged, addons }) => {
    const [jump, setJump] = useState<number | null>(null);   // a transaction opened from a line (its contract month / a trip on it)
    useEffect(() => { setJump(null); }, [shownId]);
    const id = jump ?? shownId;
    const [t, setT] = useState<Row | null>(null);
    const [err, setErr] = useState('');
    const [add, setAdd] = useState<Row>({ addon_code: '', qty: '1' });
    const [other, setOther] = useState<Row>({ description: '', qty: '1', rate: '' });
    const [share, setShare] = useState<Row | null>(null);
    const load = async () => {
      if (!id) return;
      try { setT(await bapi('get', `/txns/${type}/${id}`)); setErr(''); } catch (e) { setErr(errMsg(e)); }
    };
    useEffect(() => { setT(null); setShare(null); load(); }, [type, id]); // eslint-disable-line react-hooks/exhaustive-deps
    const act = async (fn: () => Promise<any>) => {
      try { setT(await fn()); setErr(''); onChanged?.(); } catch (e) { setErr(errMsg(e)); }
    };
    const openShare = async () => { try { setShare(await bapi('get', `/txns/${type}/${id}/share`)); } catch (e) { setErr(errMsg(e)); } };
    const locked = t?.status === 'cancelled';
    return (
      <Dialog open={!!id} onClose={onClose} maxWidth="lg" fullWidth>
        <DialogTitle sx={{ display: 'flex', alignItems: 'center', gap: 1.5 }}>
          <span>{t?.txn_no || 'Transaction'}</span>
          {t && <SourceChip source={t.source} />}
          {t && <StatusChip status={t.status} source={t.source} />}
          {t?.card_rate && <Chip size="small" color="info" variant="outlined" label="Card rate" />}
          <Box sx={{ flex: 1 }} />
          <IconButton onClick={onClose}><Close /></IconButton>
        </DialogTitle>
        <DialogContent dividers>
          {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}
          {t && <>
            <Stack direction="row" spacing={4} sx={{ mb: 2, flexWrap: 'wrap', rowGap: 1 }}>
              <Info label="Customer" value={`${t.brand_name}${t.customer_code ? ' · ' + t.customer_code : ''}`} />
              <Info label="Agreement" value={`${t.agreement_code}${t.agreement_no ? ' · ' + t.agreement_no : ''}${t.is_standard ? ' (standard, card rates)' : ''}`} />
              <Info label="Warehouse" value={`${t.warehouse_name || '—'}${t.city_name ? ' · ' + t.city_name : ''}`} />
              <Info label="Month" value={monthText(t.period_month)} />
              <Info label={type === 'storage' ? 'In store' : 'Date'} value={type === 'storage' ? `${dayText(t.on_date)} – ${t.end_date ? dayText(t.end_date) : 'still in'}` : dayText(t.on_date)} />
              <Info label="Amount" value={rupees(t.amount)} big />
            </Stack>
            {t.note && <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>{t.note}</Typography>}
            {t.payment_terms && <Typography variant="body2" sx={{ mb: 1 }}>Payment terms: {t.payment_terms}</Typography>}
            <Table size="small">
              <TableHead><TableRow>
                {['Line', 'Qty', 'Unit', 'Days', 'Rate', 'Rate from', 'Amount', ''].map((h) => <TableCell key={h} sx={{ fontWeight: 600 }}>{h}</TableCell>)}
              </TableRow></TableHead>
              <TableBody>
                {(t.lines as Row[]).map((l) => (
                  <TableRow key={l.line_id}>
                    <TableCell>{l.description}
                      {l.covered_by_txn_no && (
                        <Tooltip title={l.rate_source === 'overage'
                          ? `Beyond the committed ${num(l.covered_by_committed)} of ${l.covered_by_ref}: charged at the contract rate. Open the month`
                          : `Uses ${num(l.covered_qty)} of ${l.covered_by_ref}'s committed ${num(l.covered_by_committed)} (already in the month's charge). Open the month`}>
                          <Chip size="small" variant="outlined" color={l.rate_source === 'overage' ? 'warning' : 'success'} sx={{ ml: 1, height: 20 }}
                            label={`${l.rate_source === 'overage' ? 'over' : 'on'} ${l.covered_by_ref} · ${l.covered_by_txn_no}`} onClick={() => setJump(l.covered_by_txn_id)} />
                        </Tooltip>)}
                      {l.rate_source === 'contract' && Number(l.used_lines) > 0 && (
                        <Chip size="small" variant="outlined" color={Number(l.used_qty) >= Number(l.qty) ? 'warning' : 'primary'} sx={{ ml: 1, height: 20 }}
                          label={`used ${num(l.used_qty)} of ${num(l.qty)} · ${l.used_lines} line${Number(l.used_lines) === 1 ? '' : 's'}`} />)}
                    </TableCell>
                    <TableCell align="right">{Number(l.qty).toLocaleString('en-IN')}</TableCell>
                    <TableCell>{l.unit || ''}</TableCell>
                    <TableCell align="right">{l.days ?? ''}</TableCell>
                    <TableCell align="right">{rupees(l.rate)}</TableCell>
                    <TableCell><Typography variant="caption" color="text.secondary">{SRC[l.rate_source] || l.rate_source}</Typography></TableCell>
                    <TableCell align="right" sx={{ fontWeight: 600 }}>{rupees(l.amount)}</TableCell>
                    <TableCell padding="none">{['addon', 'other'].includes(l.line_kind) && !locked &&
                      <Tooltip title="Remove this line"><IconButton size="small" onClick={() => act(() => bapi('delete', `/txns/${type}/${id}/lines/${l.line_id}`))}><DeleteOutline fontSize="small" /></IconButton></Tooltip>}</TableCell>
                  </TableRow>
                ))}
                <TableRow><TableCell colSpan={6} sx={{ fontWeight: 700 }}>Total</TableCell><TableCell align="right" sx={{ fontWeight: 700 }}>{rupees(t.amount)}</TableCell><TableCell /></TableRow>
              </TableBody>
            </Table>
            {(t.covering as Row[])?.length > 0 && <>
              <Divider sx={{ my: 2 }} />
              <Typography variant="subtitle2" sx={{ mb: 1 }}>Charged against this month ({(t.covering as Row[]).length})</Typography>
              <Table size="small">
                <TableHead><TableRow>{['Transaction', 'Line', 'Qty', 'Uses', 'Charged', ''].map((h) => <TableCell key={h} sx={{ fontWeight: 600 }}>{h}</TableCell>)}</TableRow></TableHead>
                <TableBody>
                  {(t.covering as Row[]).map((u) => (
                    <TableRow key={u.line_id}>
                      <TableCell><Chip size="small" clickable label={u.txn_no} onClick={() => setJump(u.txn_id)} /></TableCell>
                      <TableCell>{u.description}</TableCell>
                      <TableCell align="right">{num(u.qty)}</TableCell>
                      <TableCell align="right">{num(u.covered_qty)}</TableCell>
                      <TableCell align="right">{rupees(u.amount)}</TableCell>
                      <TableCell><Typography variant="caption" color="text.secondary">{SRC[u.rate_source] || u.rate_source}</Typography></TableCell>
                    </TableRow>))}
                </TableBody>
              </Table>
            </>}
            {jump && <Button size="small" sx={{ mt: 1 }} onClick={() => setJump(null)}>← Back</Button>}
            {!locked && <>
              <Divider sx={{ my: 2 }} />
              <Typography variant="subtitle2" sx={{ mb: 1 }}>Add a service performed</Typography>
              <Stack direction="row" spacing={1} alignItems="center" sx={{ flexWrap: 'wrap', rowGap: 1 }}>
                <TextField select size="small" label="Add-on" value={add.addon_code} onChange={(e) => setAdd({ ...add, addon_code: e.target.value })} sx={{ width: 260 }}>
                  {addons.map((a) => <MenuItem key={a.code} value={a.code}>{a.code} · {a.name}{a.unit ? ` (${a.unit})` : ''}</MenuItem>)}
                </TextField>
                <TextField size="small" label="Qty" value={add.qty} onChange={(e) => setAdd({ ...add, qty: e.target.value })} sx={{ width: 80 }} />
                <TextField size="small" label="Rate (blank = agreement / card)" value={add.rate || ''} onChange={(e) => setAdd({ ...add, rate: e.target.value })} sx={{ width: 220 }} />
                <TextField size="small" label="Note" value={add.note || ''} onChange={(e) => setAdd({ ...add, note: e.target.value })} sx={{ width: 200 }} />
                <Button variant="contained" size="small" disabled={!add.addon_code}
                  onClick={() => act(async () => { const r = await bapi('post', `/txns/${type}/${id}/lines`, add); setAdd({ addon_code: '', qty: '1' }); return r; })}>Add add-on</Button>
              </Stack>
              <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 1.5, flexWrap: 'wrap', rowGap: 1 }}>
                <TextField size="small" label="Other line (what for)" value={other.description} onChange={(e) => setOther({ ...other, description: e.target.value })} sx={{ width: 300 }} />
                <TextField size="small" label="Qty" value={other.qty} onChange={(e) => setOther({ ...other, qty: e.target.value })} sx={{ width: 80 }} />
                <TextField size="small" label="Rate ₹" value={other.rate} onChange={(e) => setOther({ ...other, rate: e.target.value })} sx={{ width: 120 }} />
                <Button variant="outlined" size="small" disabled={!other.description || !other.rate}
                  onClick={() => act(async () => { const r = await bapi('post', `/txns/${type}/${id}/lines`, other); setOther({ description: '', qty: '1', rate: '' }); return r; })}>Add line</Button>
              </Stack>
            </>}
            {type === 'storage' && (t.movements as Row[])?.length > 0 && <>
              <Divider sx={{ my: 2 }} />
              <Typography variant="subtitle2" sx={{ mb: 1 }}>Inward / outward booked here</Typography>
              {(t.movements as Row[]).map((m) => (
                <Typography key={m.movement_id} variant="body2">
                  {dayText(m.movement_date)} · {m.direction === 'in' ? 'In' : 'Out'} · {m.kind === 'bulk' ? `bulk, ${m.full_loads} full load(s)` : 'itemised'}
                  {m.lr_no ? ` · LR ${m.lr_no}` : ''}{m.pallets ? ` · ${m.pallets} pallets` : ''}{m.boxes ? ` · ${m.boxes} boxes` : ''} · {m.warehouse_name}
                </Typography>
              ))}
            </>}
            {type === 'transport' && (t.transport_trips as Row[])?.length > 0 && <>
              <Divider sx={{ my: 2 }} />
              <Typography variant="subtitle2" sx={{ mb: 1 }}>Trips on this transaction</Typography>
              {(t.transport_trips as Row[]).map((r) => (
                <Typography key={r.trip_id} variant="body2">{r.trip_no} · {r.from_name} → {r.to_name} · {r.stage}{r.regn_no ? ` · ${r.regn_no}` : ''}</Typography>
              ))}
            </>}
            {share && (
              <Box sx={{ mt: 2, p: 2, border: '1px solid', borderColor: 'grey.300', borderRadius: 2, display: 'flex', gap: 3, alignItems: 'center', flexWrap: 'wrap' }}>
                <Box dangerouslySetInnerHTML={{ __html: share.qr_svg }} />
                <Box sx={{ flex: 1, minWidth: 260 }}>
                  <Typography variant="subtitle2">Pay {rupees(share.amount)} by UPI to {share.upi_id}</Typography>
                  {share.sample_upi && <Alert severity="warning" sx={{ my: 1 }}>Sample UPI ID: the real one goes in setting BILLING_UPI_ID.</Alert>}
                  <Typography variant="body2" sx={{ whiteSpace: 'pre-line', color: 'text.secondary', my: 1 }}>{share.message}</Typography>
                  <Stack direction="row" spacing={1}>
                    <Button size="small" variant="contained" color="success" startIcon={<WhatsApp />} href={share.whatsapp_url} target="_blank">WhatsApp</Button>
                    <Button size="small" variant="outlined" startIcon={<Email />} href={share.mailto}>Email</Button>
                  </Stack>
                </Box>
              </Box>
            )}
          </>}
        </DialogContent>
        <DialogActions sx={{ justifyContent: 'space-between' }}>
          <Stack direction="row" spacing={1}>
            <Button startIcon={<QrCode2 />} onClick={openShare} disabled={!t}>Send / UPI QR</Button>
          </Stack>
          <Stack direction="row" spacing={1}>
            {t?.status === 'draft' && <Button color="success" onClick={() => act(() => bapi('post', `/txns/${type}/${id}/status`, { status: 'completed' }))}>Mark completed</Button>}
            {t?.status !== 'draft' && t && <Button onClick={() => act(() => bapi('post', `/txns/${type}/${id}/status`, { status: 'draft' }))}>Reopen</Button>}
            {t?.status !== 'cancelled' && t && <Button color="error" onClick={() => act(() => bapi('post', `/txns/${type}/${id}/status`, { status: 'cancelled' }))}>Cancel transaction</Button>}
            <Button variant="outlined" onClick={onClose}>Close</Button>
          </Stack>
        </DialogActions>
      </Dialog>
    );
  };

const Info: React.FC<{ label: string; value: string; big?: boolean }> = ({ label, value, big }) => (
  <Box>
    <Typography variant="caption" color="text.secondary">{label}</Typography>
    <Typography variant={big ? 'h6' : 'body2'} sx={{ fontWeight: big ? 700 : 500 }}>{value}</Typography>
  </Box>
);

export default TxnDialog;
