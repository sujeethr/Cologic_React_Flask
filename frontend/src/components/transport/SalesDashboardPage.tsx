import React, { useState } from 'react';
import {
  Alert, Badge, Box, Button, Card, CardActionArea, Dialog, DialogContent, DialogTitle, FormControlLabel, MenuItem, Stack, Switch,
  Table, TableBody, TableCell, TableHead, TableRow, TextField, Typography,
} from '@mui/material';
import { dateText, istText, PageTitle, route, Row, rupees, Section, tapi, useT } from './tkit';

const ORDER = ['open_quotes', 'overdue', 'confirmed', 'lost', 'Needs vendor', 'Pending approval', 'Ready to start', 'On road', 'Delivered', 'billed', 'margin'];

/** Transport › Sales Dashboard: the brief's figures, each opening its records (their total is the figure), plus alerts. */
const SalesDashboardPage: React.FC = () => {
  const [days, setDays] = useState(30);
  const [mine, setMine] = useState(false);
  const dash = useT<Row>(`/dashboard?days=${days}&mine=${mine}`, { figures: {}, won_pct: null, unread_alerts: 0 });
  const alerts = useT<Row[]>(`/alerts?mine=${mine}`, []);
  const [drill, setDrill] = useState<string | null>(null);
  const f = dash.data.figures || {};
  return (
    <Box>
      <PageTitle title="Sales Dashboard" hint="Click a figure to see its records. Quotes and trips from the chosen period; open quotes and follow-ups are always current.">
        <TextField select size="small" value={days} onChange={(e) => setDays(Number(e.target.value))} sx={{ width: 140 }}>
          {[7, 30, 90, 365].map((d) => <MenuItem key={d} value={d}>Last {d} days</MenuItem>)}
        </TextField>
        <FormControlLabel control={<Switch checked={mine} onChange={(e) => setMine(e.target.checked)} />} label="Mine only" />
      </PageTitle>
      {dash.error && <Alert severity="error" sx={{ mb: 1 }}>{dash.error}</Alert>}
      <Box sx={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(190px, 1fr))', gap: 1.5, mb: 2 }}>
        {ORDER.filter((k) => f[k]).map((k) => (
          <Card key={k}>
            <CardActionArea onClick={() => setDrill(k)} sx={{ p: 1.5 }}>
              <Typography variant="caption" color="text.secondary">{f[k].title}</Typography>
              <Typography variant="h5">{k === 'margin' ? rupees(f[k].total) : f[k].count}</Typography>
              <Typography variant="caption" color="text.secondary">{k === 'margin' ? `${f[k].count} trips` : rupees(f[k].total)}</Typography>
            </CardActionArea>
          </Card>
        ))}
        <Card sx={{ p: 1.5 }}>
          <Typography variant="caption" color="text.secondary">Quotes won</Typography>
          <Typography variant="h5">{dash.data.won_pct == null ? '—' : `${dash.data.won_pct}%`}</Typography>
          <Typography variant="caption" color="text.secondary">confirmed ÷ (confirmed + lost)</Typography>
        </Card>
      </Box>
      <Section title={<Badge color="error" badgeContent={dash.data.unread_alerts}><span>Alerts&nbsp;&nbsp;</span></Badge> as any}
        hint="Every stage change of your quotes and trips. Email is off until mail is set up.">
        <Table size="small">
          <TableBody>
            {alerts.data.map((a) => (
              <TableRow key={a.alert_id} sx={{ fontWeight: a.read_at ? 400 : 600, bgcolor: a.read_at ? undefined : 'action.hover' }}>
                <TableCell sx={{ whiteSpace: 'nowrap' }}>{istText(a.created_at)}</TableCell>
                <TableCell>{a.stage}</TableCell>
                <TableCell><b>{a.headline}</b><Typography variant="caption" component="pre" sx={{ m: 0, whiteSpace: 'pre-wrap', fontFamily: 'inherit' }} color="text.secondary">{a.details}</Typography></TableCell>
                <TableCell>{!a.read_at && <Button size="small" onClick={async () => { await tapi('post', `/alerts/${a.alert_id}/read`); alerts.reload(); dash.reload(); }}>Mark read</Button>}</TableCell>
              </TableRow>
            ))}
            {!alerts.data.length && <TableRow><TableCell><Typography color="text.secondary">No alerts.</Typography></TableCell></TableRow>}
          </TableBody>
        </Table>
      </Section>
      {drill && <Drill kind={drill} days={days} mine={mine} onClose={() => setDrill(null)} />}
    </Box>
  );
};

const Drill: React.FC<{ kind: string; days: number; mine: boolean; onClose: () => void }> = ({ kind, days, mine, onClose }) => {
  const d = useT<Row>(`/dashboard/drill?kind=${encodeURIComponent(kind)}&days=${days}&mine=${mine}`, { rows: [] });
  const r = d.data;
  return (
    <Dialog open onClose={onClose} maxWidth="lg" fullWidth>
      <DialogTitle>{r.title} · {r.count ?? ''} · total {rupees(r.total)}</DialogTitle>
      <DialogContent dividers>
        {r.why && <Typography variant="body2"><b>Why:</b> {r.why} <b>What to do:</b> {r.what_to_do}</Typography>}
        <Table size="small" sx={{ mt: 1 }}>
          <TableHead>
            {r.unit === 'quotes'
              ? <TableRow><TableCell>Quote</TableCell><TableCell>Customer</TableCell><TableCell>Stage</TableCell><TableCell>Follow-up</TableCell><TableCell align="right">Total</TableCell><TableCell>Lost reason</TableCell></TableRow>
              : <TableRow><TableCell>Trip</TableCell><TableCell>Customer</TableCell><TableCell>Route</TableCell><TableCell>Stage</TableCell><TableCell align="right">Quoted</TableCell><TableCell align="right">Bill</TableCell><TableCell align="right">Margin</TableCell></TableRow>}
          </TableHead>
          <TableBody>
            {(r.rows || []).map((x: Row) => (r.unit === 'quotes'
              ? <TableRow key={x.quote_id}><TableCell>{x.quote_no}</TableCell><TableCell>{x.brand_name}</TableCell><TableCell>{x.stage}</TableCell><TableCell>{dateText(x.followup_date)}</TableCell><TableCell align="right">{rupees(x.total_rate)}</TableCell><TableCell>{x.lost_reason}</TableCell></TableRow>
              : <TableRow key={x.trip_id}><TableCell>{x.trip_no}</TableCell><TableCell>{x.brand_name}</TableCell><TableCell>{route(x)}</TableCell><TableCell>{x.bucket}</TableCell><TableCell align="right">{rupees(x.quoted_rate)}</TableCell><TableCell align="right">{rupees(x.bill_value)}</TableCell><TableCell align="right">{rupees(x.margin)}</TableCell></TableRow>))}
          </TableBody>
        </Table>
        {!d.loading && !(r.rows || []).length && <Typography color="text.secondary" sx={{ py: 2 }}>No records.</Typography>}
        <Stack direction="row" justifyContent="flex-end" sx={{ mt: 1 }}><Button onClick={onClose}>Close</Button></Stack>
      </DialogContent>
    </Dialog>
  );
};

export default SalesDashboardPage;
