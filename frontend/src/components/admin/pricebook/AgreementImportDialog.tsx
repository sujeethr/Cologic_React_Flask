/** Import the agreement / contract book as on 30 Sep 2026 from the price book form, one brand at a time.
 *  Left: brands (form lines, October bills, what CoLo has). Right: one proposed CoLo line per form line, with the October evidence
 *  and how it compares with CoLo; pick, adjust the rate / committed quantity, Dry run, Import. */
import React, { useEffect, useMemo, useState } from 'react';
import {
  Alert, Box, Button, Checkbox, Chip, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, List, ListItemButton, ListItemText,
  Stack, Table, TableBody, TableCell, TableHead, TableRow, TextField, Tooltip, Typography,
} from '@mui/material';
import { Close } from '@mui/icons-material';
import { api, errMsg, Row, rupees } from './kit';

const STATUS: Record<string, [string, 'default' | 'success' | 'warning' | 'info' | 'error']> = {
  new: ['new', 'info'], same: ['in CoLo', 'success'], differs: ['rate differs', 'warning'], cannot: ['cannot import', 'default'],
};
const n = (v: any) => (v === null || v === undefined || v === '' ? '' : Number(v).toLocaleString('en-IN', { maximumFractionDigits: 2 }));

type Pick = { on: boolean; rate: string; commit_qty: string; update_rate: boolean };

const AgreementImportDialog: React.FC<{ open: boolean; onClose: () => void; onDone: () => void }> = ({ open, onClose, onDone }) => {
  const [brands, setBrands] = useState<Row[]>([]);
  const [brand, setBrand] = useState<number | null>(null);
  const [prop, setProp] = useState<Row | null>(null);
  const [picks, setPicks] = useState<Record<string, Pick>>({});
  const [err, setErr] = useState('');
  const [result, setResult] = useState<Row | null>(null);
  const [busy, setBusy] = useState(false);

  const loadBrands = async () => { try { setBrands(await api('get', '/agreement-import/brands')); } catch (e) { setErr(errMsg(e)); } };
  useEffect(() => { if (open) { loadBrands(); } }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  const loadBrand = async (b: number) => {
    setBrand(b); setProp(null); setResult(null); setErr('');
    try {
      const p: Row = await api('get', `/agreement-import/${b}`);
      setProp(p);
      const init: Record<string, Pick> = {};
      (p.lines as Row[]).forEach((l) => {
        init[l.key] = { on: l.status === 'new', rate: l.rate == null ? '' : String(l.rate), commit_qty: '', update_rate: false };
      });
      setPicks(init);
    } catch (e) { setErr(errMsg(e)); }
  };
  const set = (k: string, v: Partial<Pick>) => { setPicks((p) => ({ ...p, [k]: { ...p[k], ...v } })); setResult(null); };
  const lines: Row[] = (prop?.lines as Row[]) || [];
  const chosen = useMemo(() => lines.filter((l) => picks[l.key]?.on), [lines, picks]);

  const run = async (dry: boolean) => {
    setBusy(true); setErr('');
    try {
      const body = { dry_run: dry, lines: chosen.map((l) => ({ key: l.key, rate: picks[l.key].rate, commit_qty: picks[l.key].commit_qty, update_rate: picks[l.key].update_rate })) };
      const r: Row = await api('post', `/agreement-import/${brand}`, body);
      setResult(r);
      if (!dry) { onDone(); await loadBrands(); await loadBrand(brand as number); setResult(r); }
    } catch (e) { setErr(errMsg(e)); }
    setBusy(false);
  };

  const b = brands.find((x) => x.brand_id === brand);
  return (
    <Dialog open={open} onClose={onClose} maxWidth={false} fullWidth PaperProps={{ sx: { height: '92vh' } }}>
      <DialogTitle sx={{ display: 'flex', alignItems: 'center', gap: 1 }}>
        <span>Import the agreement book as on 30 Sep 2026</span>
        <Typography variant="body2" color="text.secondary">from the price book form (the sheet + October bills) · one brand at a time · lines start 1 Oct 2026</Typography>
        <Box sx={{ flex: 1 }} /><IconButton onClick={onClose}><Close /></IconButton>
      </DialogTitle>
      <DialogContent dividers sx={{ display: 'flex', gap: 2, p: 0 }}>
        <Box sx={{ width: 300, borderRight: 1, borderColor: 'divider', overflowY: 'auto', flexShrink: 0 }}>
          <List dense>
            {brands.map((x) => (
              <ListItemButton key={x.brand_id} selected={x.brand_id === brand} onClick={() => loadBrand(x.brand_id)}>
                <ListItemText primary={<>{x.brand_name} <Typography component="span" variant="caption" color="text.secondary">{x.customer_code}</Typography></>}
                  secondary={`${x.form_lines} form line(s) · Oct ${rupees(x.oct_amount)} (${x.oct_trips} itemised) · CoLo ${x.colo_lines} line(s)`} />
                {x.colo_lines > 0 && <Chip size="small" color="success" variant="outlined" label="in CoLo" />}
              </ListItemButton>))}
          </List>
        </Box>
        <Box sx={{ flex: 1, overflow: 'auto', p: 2 }}>
          {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}
          {!prop && !err && <Typography color="text.secondary">Pick a brand on the left.</Typography>}
          {prop && <>
            <Typography variant="h6">{b?.brand_name} <Typography component="span" color="text.secondary">({prop.form_name} in the form)</Typography></Typography>
            <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
              Rate = CoLo's rate on 1 Oct when the line is already there, else the form's. Leave <b>Committed</b> empty for a rate agreement (A);
              a committed quantity makes a contract (C). Add-ons go under their line (pick the line too if it is new).
            </Typography>
            <Table size="small" stickyHeader>
              <TableHead><TableRow>
                {['', 'Form', 'City · warehouse', 'Line', 'Status', 'CoLo', 'Form rate', 'October (bills / itemised, 1–15 Oct)', 'Rate to import', 'Committed', 'Correct 1 Oct rate'].map((h) =>
                  <TableCell key={h} sx={{ fontWeight: 600 }}>{h}</TableCell>)}
              </TableRow></TableHead>
              <TableBody>
                {lines.map((l) => {
                  const p = picks[l.key] || { on: false, rate: '', commit_qty: '', update_rate: false };
                  const e = l.evidence || {};
                  const [st, color] = STATUS[l.status] || [l.status, 'default'];
                  const m = l.match;
                  return (
                    <TableRow key={l.key} sx={{ opacity: l.status === 'cannot' ? 0.6 : 1, bgcolor: l.parent_key ? 'action.hover' : undefined }}>
                      <TableCell padding="checkbox"><Checkbox size="small" disabled={l.status === 'cannot'} checked={p.on} onChange={(ev) => set(l.key, { on: ev.target.checked })} /></TableCell>
                      <TableCell><Tooltip title={l.note || ''}><span>{l.key}</span></Tooltip></TableCell>
                      <TableCell>{l.city}{l.warehouse_name ? ` · ${l.warehouse_name}` : ''}{l.header ? <Typography variant="caption" color="text.secondary"> {l.header}</Typography> : ''}</TableCell>
                      <TableCell sx={{ pl: l.parent_key ? 3 : undefined }}>{l.what}
                        {l.model && <Typography variant="caption" color="text.secondary" display="block">
                          {l.cols?.bundle_code || (l.cols?.line_type === 'addon' ? `add-on ${l.cols.addon_code} under ${l.parent_key}` : 'a-la-carte')}
                          {l.cols?.to_city ? ` · ${l.cols.from_city} → ${l.cols.to_city}` : ''}{l.cols?.trip_km ? ` · ${n(l.cols.trip_km)} km` : ''}
                        </Typography>}
                        {l.problem && <Typography variant="caption" color="error" display="block">{l.problem}</Typography>}
                      </TableCell>
                      <TableCell><Chip size="small" color={color} variant="outlined" label={st} /></TableCell>
                      <TableCell>{m ? <Tooltip title={(m.versions as Row[]).map((v) => `${v.agreement_no} ${rupees(v.rate)} ${v.from || '…'} – ${v.to || 'open'}`).join(' · ')}>
                        <span>{m.agreement_no} · {m.rate_1oct == null ? 'not in force 1 Oct' : rupees(m.rate_1oct)}{m.versions.length > 1 ? ` (v1/${m.versions.length})` : ''}</span></Tooltip> : '—'}</TableCell>
                      <TableCell align="right">{rupees(l.form_rate)}{l.form_commit ? <Typography variant="caption" color="text.secondary" display="block">form: committed {n(l.form_commit)}</Typography> : ''}</TableCell>
                      <TableCell>
                        <Tooltip title={e.bill_text || ''}><span>
                          {e.bill_lines ? `bills ${rupees(e.bill_amount)} (qty ${n(e.bill_qty)})` : ''}
                          {e.bill_lines && e.trips ? ' · ' : ''}
                          {e.trips ? `${e.trips} itemised ${rupees(e.amount)} · 1–15: ${e.h1_trips} ${rupees(e.h1_amount)}` : ''}
                          {!e.bill_lines && !e.trips ? <Typography variant="caption" color="text.secondary">none</Typography> : ''}
                        </span></Tooltip>
                      </TableCell>
                      <TableCell><TextField size="small" value={p.rate} disabled={l.status === 'cannot'} onChange={(ev) => set(l.key, { rate: ev.target.value })} sx={{ width: 110 }} /></TableCell>
                      <TableCell><TextField size="small" value={p.commit_qty} placeholder="—" disabled={l.status === 'cannot' || !!m || !!l.parent_key}
                        onChange={(ev) => set(l.key, { commit_qty: ev.target.value })} sx={{ width: 80 }} /></TableCell>
                      <TableCell padding="checkbox">{m && m.rate_1oct != null &&
                        <Tooltip title="Change the rate of CoLo's 1 Oct version to the rate in this row (refused once that version is billed)">
                          <Checkbox size="small" checked={p.update_rate} onChange={(ev) => set(l.key, { update_rate: ev.target.checked, on: ev.target.checked || p.on })} /></Tooltip>}</TableCell>
                    </TableRow>);
                })}
              </TableBody>
            </Table>
            {(prop.only_in_colo as Row[]).length > 0 && <Alert severity="info" sx={{ mt: 2 }}>
              Only in CoLo (no form line): {(prop.only_in_colo as Row[]).map((x) => `${x.agreement_no} ${x.what} ${rupees(x.rate)} (${x.header})`).join(' · ')}. Left as they are.
            </Alert>}
            {result && <Alert severity={result.dry_run ? 'info' : 'success'} sx={{ mt: 2 }}>
              <b>{result.dry_run ? 'Dry run (nothing saved)' : 'Imported'}:</b> {result.created} line(s) created, {result.corrected} rate(s) corrected.
              <Box component="ul" sx={{ m: 0, pl: 2 }}>
                {(result.report as Row[]).map((r, i) => <li key={i}>{r.key}: {r.action}{r.header ? ` ${r.header}` : ''}{r.agreement_no ? ` ${r.agreement_no}` : ''}
                  {r.what ? ` · ${r.what}` : ''}{r.rate != null ? ` · ${rupees(r.rate)}` : ''}{r.commit_qty ? ` · committed ${n(r.commit_qty)}` : ''}
                  {r.to != null ? ` · ${rupees(r.from)} → ${rupees(r.to)}` : ''}{r.warehouse ? ` (${r.warehouse})` : ''}</li>)}
              </Box>
            </Alert>}
          </>}
        </Box>
      </DialogContent>
      <DialogActions>
        <Typography variant="body2" color="text.secondary" sx={{ mr: 'auto', ml: 2 }}>{prop ? `${chosen.length} line(s) picked` : ''}</Typography>
        <Button disabled={!chosen.length || busy} onClick={() => run(true)}>Dry run</Button>
        <Button variant="contained" disabled={!chosen.length || busy || !result?.dry_run} onClick={() => run(false)}>Import</Button>
      </DialogActions>
    </Dialog>
  );
};

export default AgreementImportDialog;
