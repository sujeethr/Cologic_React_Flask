/** Billing › Seed Contract Month: every active contract line, ticked; untick those that do not carry forward, then seed. */
import React, { useEffect, useMemo, useState } from 'react';
import {
  Alert, Button, Checkbox, Chip, Dialog, DialogActions, DialogContent, DialogTitle, Stack, Table, TableBody, TableCell, TableContainer,
  TableHead, TableRow, TextField, Typography,
} from '@mui/material';
import { bapi, errMsg, monthText, PageTitle, Row, rupees, Section, useB, useNotice } from './bkit';

const nextMonth = (): string => { const d = new Date(); d.setMonth(d.getMonth() + 1); return d.toISOString().slice(0, 7); };

const SeedMonthPage: React.FC = () => {
  const [month, setMonth] = useState(nextMonth());
  const data = useB<Row>(`/seed?month=${month}`, { lines: [] });
  const [ticked, setTicked] = useState<Record<string, boolean>>({});
  const [confirm, setConfirm] = useState(false);
  const [notice, notify] = useNotice();
  const lines: Row[] = data.data.lines;
  const key = (r: Row) => `${r.type}:${r.line_id}`;
  useEffect(() => {
    const t: Record<string, boolean> = {};
    lines.forEach((r) => { t[key(r)] = false; });   // nothing pre-ticked: pick the contracts that carry forward
    setTicked(t);
  }, [data.data]); // eslint-disable-line react-hooks/exhaustive-deps
  const picks = lines.filter((r) => ticked[key(r)] && !r.txn_id);
  const value = picks.reduce((a, r) => a + Number(r.month_value || 0), 0);
  const seeded = lines.filter((r) => r.txn_id);
  const groups = useMemo(() => ['transport', 'storage'].map((t) => [t, lines.filter((r) => r.type === t)] as [string, Row[]]), [lines]);
  const seed = async () => {
    setConfirm(false);
    try {
      const r = await bapi('post', '/seed', { month, picks: picks.map((p) => ({ type: p.type, line_id: p.line_id })) });
      notify(`${r.created.length} contract month(s) seeded for ${monthText(month)}`, true);
      data.reload();
    } catch (e) { notify(errMsg(e)); }
  };
  return (
    <>
      <PageTitle title="Seed contract month" hint={<>Every contracted service goes into the month before it starts, at its full month value (committed
        quantity × agreed rate, with its committed add-ons). Tick the contracts that carry forward (or use <b>Seed</b> on each contract in Admin › Agreements). A month can be seeded again later: lines
        already seeded are skipped. (Seeding a month that has started is allowed while we move to CoLo.)</>}>
        <TextField size="small" type="month" label="Month" value={month} onChange={(e) => setMonth(e.target.value)} InputLabelProps={{ shrink: true }} />
        <Button variant="contained" disabled={!picks.length} onClick={() => setConfirm(true)}>Seed {picks.length} contract(s) · {rupees(value)}</Button>
      </PageTitle>
      {data.error && <Alert severity="error" sx={{ mb: 2 }}>{data.error}</Alert>}
      {seeded.length > 0 && <Alert severity="info" sx={{ mb: 2 }}>{seeded.length} contract(s) already seeded for {monthText(month)}.</Alert>}
      {groups.map(([t, rs]) => (
        <Section key={t} title={`${t === 'transport' ? 'Transport' : 'Storage'} contracts · ${rs.length}`}>
          <TableContainer sx={{ border: '1px solid', borderColor: 'grey.200', borderRadius: 1 }}>
            <Table size="small">
              <TableHead><TableRow>
                <TableCell padding="checkbox"><Checkbox size="small" checked={rs.filter((r) => !r.txn_id).every((r) => ticked[key(r)])}
                  onChange={(e) => setTicked({ ...ticked, ...Object.fromEntries(rs.filter((r) => !r.txn_id).map((r) => [key(r), e.target.checked])) })} /></TableCell>
                {['Contract', 'Customer', 'Warehouse', 'Service', 'Committed', 'Rate', 'Add-ons', 'Month value', ''].map((h) => <TableCell key={h} sx={{ fontWeight: 600 }}>{h}</TableCell>)}
              </TableRow></TableHead>
              <TableBody>
                {rs.map((r) => (
                  <TableRow key={key(r)} sx={{ opacity: r.in_force ? 1 : 0.5 }}>
                    <TableCell padding="checkbox"><Checkbox size="small" disabled={!!r.txn_id} checked={!!r.txn_id || !!ticked[key(r)]}
                      onChange={(e) => setTicked({ ...ticked, [key(r)]: e.target.checked })} /></TableCell>
                    <TableCell sx={{ fontWeight: 600 }}>{r.agreement_no}</TableCell>
                    <TableCell>{r.brand_name}</TableCell>
                    <TableCell>{r.warehouse_name}</TableCell>
                    <TableCell>{r.description}</TableCell>
                    <TableCell align="right">{r.commit_qty ?? '—'}</TableCell>
                    <TableCell align="right">{rupees(r.rate)}</TableCell>
                    <TableCell align="right">{r.addons || ''}</TableCell>
                    <TableCell align="right" sx={{ fontWeight: 600 }}>{rupees(r.month_value)}</TableCell>
                    <TableCell>{r.txn_no ? <Chip size="small" color="success" label={r.txn_no} /> : !r.in_force ? <Chip size="small" label="outside contract dates" /> : null}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </TableContainer>
        </Section>
      ))}
      <Dialog open={confirm} onClose={() => setConfirm(false)}>
        <DialogTitle>Seed {monthText(month)}?</DialogTitle>
        <DialogContent><Typography>{picks.length} contract month(s) worth {rupees(value)} will be created as transactions. Cancel any later on the Transactions screen.</Typography></DialogContent>
        <DialogActions><Button onClick={() => setConfirm(false)}>Back</Button><Button variant="contained" onClick={seed}>Seed</Button></DialogActions>
      </Dialog>
      {notice}
      <Stack />
    </>
  );
};

export default SeedMonthPage;
