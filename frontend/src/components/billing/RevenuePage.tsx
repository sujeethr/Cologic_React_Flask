/** Billing › Revenue Dashboard: revenue accrued in a month, day by day (contracts in full on the 1st, then each day's services). */
import React, { useState } from 'react';
import { Alert, Box, Card, CardContent, Stack, Table, TableBody, TableCell, TableRow, TextField, Typography } from '@mui/material';
import { dayText, monthText, PageTitle, Row, rupees, Section, thisMonth, useB } from './bkit';

const W = 900, H = 260, P = { l: 70, r: 20, t: 16, b: 30 };

const Chart: React.FC<{ cur: Row[]; prev: Row[]; asOf: string }> = ({ cur, prev, asOf }) => {
  const shown = cur.filter((d) => d.day <= asOf);
  const max = Math.max(1, ...shown.map((d) => d.total), ...prev.map((d) => d.total));
  const n = Math.max(cur.length, prev.length, 28);
  const x = (i: number) => P.l + (i / (n - 1)) * (W - P.l - P.r);
  const y = (v: number) => H - P.b - (v / max) * (H - P.t - P.b);
  const path = (ds: Row[]) => ds.map((d, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(d.total).toFixed(1)}`).join(' ');
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => f * max);
  return (
    <Box sx={{ width: '100%', overflowX: 'auto' }}>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', minWidth: 600 }} role="img" aria-label="Revenue accrued this month and last month">
        {ticks.map((v) => <g key={v}><line x1={P.l} x2={W - P.r} y1={y(v)} y2={y(v)} stroke="#e2e8f0" />
          <text x={P.l - 8} y={y(v) + 4} fontSize="11" textAnchor="end" fill="#64748b">{v >= 100000 ? `₹${(v / 100000).toFixed(1)} L` : `₹${Math.round(v / 1000)}k`}</text></g>)}
        {[1, 8, 15, 22, 29].filter((d) => d <= n).map((d) => <text key={d} x={x(d - 1)} y={H - 10} fontSize="11" textAnchor="middle" fill="#64748b">{d}</text>)}
        <path d={path(prev)} fill="none" stroke="#94a3b8" strokeWidth={2} strokeDasharray="5 4" />
        <path d={path(shown)} fill="none" stroke="#2563eb" strokeWidth={3} />
        {shown.length > 0 && <circle cx={x(shown.length - 1)} cy={y(shown[shown.length - 1].total)} r={5} fill="#2563eb" />}
      </svg>
      <Stack direction="row" spacing={3} sx={{ pl: 8 }}>
        <Typography variant="caption"><span style={{ color: '#2563eb', fontWeight: 700 }}>━</span> this month (to date)</Typography>
        <Typography variant="caption"><span style={{ color: '#94a3b8', fontWeight: 700 }}>┅</span> last month</Typography>
      </Stack>
    </Box>
  );
};

const Tile: React.FC<{ label: string; value: string; sub?: string }> = ({ label, value, sub }) => (
  <Card sx={{ flex: 1, minWidth: 200 }}><CardContent>
    <Typography variant="caption" color="text.secondary">{label}</Typography>
    <Typography variant="h5" sx={{ fontWeight: 700 }}>{value}</Typography>
    {sub && <Typography variant="caption" color="text.secondary">{sub}</Typography>}
  </CardContent></Card>
);

const Breakdown: React.FC<{ title: string; rows: Row[]; total: number }> = ({ title, rows, total }) => (
  <Section title={title}>
    <Table size="small"><TableBody>
      {rows.map((r) => (
        <TableRow key={r.name}>
          <TableCell>{r.name}</TableCell>
          <TableCell sx={{ width: '40%' }}><Box sx={{ height: 8, borderRadius: 4, bgcolor: '#2563eb', width: `${total ? (100 * r.amount) / total : 0}%`, minWidth: 2 }} /></TableCell>
          <TableCell align="right" sx={{ fontWeight: 600, whiteSpace: 'nowrap' }}>{rupees(r.amount)}</TableCell>
        </TableRow>
      ))}
      {!rows.length && <TableRow><TableCell><Typography variant="body2" color="text.secondary">Nothing yet.</Typography></TableCell></TableRow>}
    </TableBody></Table>
  </Section>
);

const RevenuePage: React.FC = () => {
  const [month, setMonth] = useState(thisMonth());
  const d = useB<Row>(`/revenue?month=${month}`, { current: { days: [], by_customer: [], by_type: [], by_basis: [], in_progress: [] }, previous: { days: [] } });
  const c = d.data.current, p = d.data.previous;
  const today = c.days.find((x: Row) => x.day === c.as_of);
  const prevSame = p.days[Math.min(p.days.length - 1, Math.max(0, c.days.findIndex((x: Row) => x.day === c.as_of)))];
  return (
    <>
      <PageTitle title="Revenue Dashboard" hint={<>Revenue accrued in {monthText(month)}: every contracted service counts in full on the 1st; trips add on the day they
        are completed, storage per day adds day by day, add-ons on the day they are recorded. Trips still on the road are shown as in progress.</>}>
        <TextField size="small" type="month" label="Month" value={month} onChange={(e) => setMonth(e.target.value)} InputLabelProps={{ shrink: true }} />
      </PageTitle>
      {d.error && <Alert severity="error" sx={{ mb: 2 }}>{d.error}</Alert>}
      <Stack direction="row" spacing={2} sx={{ mb: 3, flexWrap: 'wrap', rowGap: 2 }}>
        <Tile label={`Accrued to ${dayText(c.as_of)}`} value={rupees(c.total || 0)} sub={prevSame ? `Last month by the same day: ${rupees(prevSame.total)}` : undefined} />
        <Tile label="Added today" value={rupees(today?.added || 0)} />
        <Tile label="In progress (not yet accrued)" value={rupees(c.in_progress_total || 0)} sub={`${(c.in_progress || []).length} trip(s) on the road`} />
        <Tile label={`Last month (${p.month ? monthText(p.month) : ''})`} value={rupees(p.total || 0)} />
      </Stack>
      <Section title="Revenue accrued, day by day"><Chart cur={c.days} prev={p.days} asOf={c.as_of || ''} /></Section>
      <Stack direction={{ xs: 'column', lg: 'row' }} spacing={2}>
        <Box sx={{ flex: 1 }}><Breakdown title="By kind of service" rows={c.by_type} total={c.total} /></Box>
        <Box sx={{ flex: 1 }}><Breakdown title="Contract vs agreement rate vs card rate" rows={c.by_basis} total={c.total} /></Box>
      </Stack>
      <Breakdown title="By customer" rows={c.by_customer} total={c.total} />
    </>
  );
};

export default RevenuePage;
