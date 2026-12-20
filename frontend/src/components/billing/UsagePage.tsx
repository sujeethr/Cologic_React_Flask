import React, { useState } from 'react';
import {
  Alert, Box, Chip, Collapse, IconButton, MenuItem, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TextField,
  ToggleButton, ToggleButtonGroup, Tooltip, Typography,
} from '@mui/material';
import { KeyboardArrowDown, KeyboardArrowRight } from '@mui/icons-material';
import { PageTitle, Row, rupees, useLoad } from '../admin/pricebook/kit';

const SOURCE: Record<string, [string, 'default' | 'primary' | 'secondary' | 'info' | 'success' | 'warning']> = {
  sheet: ['sheet', 'default'], agreement: ['agreement', 'success'], quote: ['quote', 'primary'], rate_card: ['Rate Card', 'info'],
  actuals: ['actuals', 'secondary'], manual: ['typed', 'warning'], none: ['no amount', 'warning'],
};
const FLAGS: [string, string][] = [['', 'All'], ['diff', 'Differs from book'], ['noitem', 'No item'], ['nocost', 'No cost'], ['noamount', 'No amount']];
const thisMonth = () => new Date().toISOString().slice(0, 7);
const money = (n: any) => (n == null ? '—' : rupees(n));

const UsageRow: React.FC<{ r: Row }> = ({ r }) => {
  const [open, setOpen] = useState(false);
  const [label, color] = SOURCE[r.rate_source] || [r.rate_source, 'default'];
  const sell = (r.sell_amount || 0) + r.extras_sell;
  const cost = (r.buy_amount || 0) + r.extras_buy;
  const diff = r.book_amount != null && r.sell_amount != null && r.book_amount !== r.sell_amount;
  return (
    <>
      <TableRow hover>
        <TableCell padding="checkbox">{r.extras.length > 0 && (
          <IconButton size="small" onClick={() => setOpen(!open)}>{open ? <KeyboardArrowDown fontSize="small" /> : <KeyboardArrowRight fontSize="small" />}</IconButton>)}
        </TableCell>
        <TableCell sx={{ whiteSpace: 'nowrap' }}>{r.usage_date}</TableCell>
        <TableCell>{r.party_name}</TableCell>
        <TableCell sx={{ whiteSpace: 'nowrap' }}>{r.trip_no || '—'}</TableCell>
        <TableCell>{r.item_code ? <Tooltip title={r.item_name}><span>{r.item_code}</span></Tooltip>
          : <Chip size="small" color="warning" variant="outlined" label="no Price Book item" />}</TableCell>
        <TableCell sx={{ maxWidth: 320 }}>
          <Typography variant="body2" noWrap title={r.description}>{r.description}</Typography>
          {r.note && <Typography variant="caption" color="text.secondary">{r.note}</Typography>}
        </TableCell>
        <TableCell align="right">{money(r.sell_amount)}</TableCell>
        <TableCell><Chip size="small" color={color} variant="outlined" label={r.sell_line_code ? `${label} ${r.sell_line_code}` : label} /></TableCell>
        <TableCell align="right">
          {r.book_amount == null ? <Tooltip title={r.book_note || ''}><Typography variant="caption" color="text.secondary">—</Typography></Tooltip>
            : <Tooltip title={r.book_note || ''}><Typography variant="body2" color={diff ? 'warning.main' : 'text.secondary'}>{rupees(r.book_amount)}</Typography></Tooltip>}
        </TableCell>
        <TableCell align="right">{r.extras.length ? money(r.extras_sell) : ''}</TableCell>
        <TableCell align="right">{money(r.buy_amount == null && !r.extras_buy ? null : cost)}</TableCell>
        <TableCell align="right">{r.buy_amount == null ? '—' : rupees(sell - cost)}</TableCell>
        <TableCell>{r.vendor_name || '—'}</TableCell>
      </TableRow>
      {r.extras.length > 0 && (
        <TableRow><TableCell colSpan={13} sx={{ py: 0, border: open ? undefined : 0 }}>
          <Collapse in={open} unmountOnExit>
            <Table size="small" sx={{ ml: 6, width: 'auto', mb: 1 }}>
              <TableBody>{r.extras.map((x: Row) => (
                <TableRow key={x.usage_id}>
                  <TableCell>↳ {x.item_code || <Chip size="small" color="warning" variant="outlined" label="no item" />}</TableCell>
                  <TableCell>{x.description}</TableCell>
                  <TableCell align="right">{x.qty != null ? `${x.qty} ${x.unit || ''}` : ''}</TableCell>
                  <TableCell align="right">{money(x.sell_amount)}</TableCell>
                  <TableCell><Chip size="small" variant="outlined" label={(SOURCE[x.rate_source] || [x.rate_source])[0]} /></TableCell>
                  <TableCell align="right">{x.buy_amount ? `cost ${rupees(x.buy_amount)}` : ''}</TableCell>
                  <TableCell><Typography variant="caption" color="text.secondary">{x.note}</Typography></TableCell>
                </TableRow>))}
              </TableBody>
            </Table>
          </Collapse>
        </TableCell></TableRow>
      )}
    </>
  );
};

/** Billing › Usage (contracting v2, migration 044): what each customer used in a month, priced, from trips (Trip Board End, trip
 * sheets, duplicate decisions). Read-only; usage_api.py at /admin/usage, built by services/usage.py. */
const UsagePage: React.FC = () => {
  const [month, setMonth] = useState(thisMonth());
  const [party, setParty] = useState('');
  const [flag, setFlag] = useState('');
  const sum = useLoad<Row[]>(`/usage/summary?month=${month}`, []);
  const list = useLoad<Row[]>(`/usage?month=${month}${party ? `&party_id=${party}` : ''}${flag ? `&flag=${flag}` : ''}`, []);
  const tot = sum.data.reduce((a, s) => ({ trips: a.trips + s.trips, sell: a.sell + s.sell, cost: a.cost + s.cost }), { trips: 0, sell: 0, cost: 0 });
  return (
    <>
      <PageTitle title="Usage" hint={<>What each customer used, priced: one row per trip with its extras under it. Built from the trips
        themselves (a Trip Board trip when it ends; a trip-sheet row as written in the sheet, with the price book's amount next to it).
        Sheet trips that may duplicate a distribution trip get usage once decided on the Trips screen. Contract allowances are applied
        on the invoice.</>} />
      <Stack direction="row" spacing={2} alignItems="center" sx={{ mb: 2, flexWrap: 'wrap', rowGap: 1 }}>
        <TextField type="month" size="small" label="Month" value={month} onChange={(e) => setMonth(e.target.value || thisMonth())}
          InputLabelProps={{ shrink: true }} sx={{ width: 170 }} />
        <TextField select size="small" label="Customer" value={party} onChange={(e) => setParty(e.target.value)} sx={{ width: 260 }}>
          <MenuItem value="">All customers</MenuItem>
          {sum.data.map((s) => <MenuItem key={s.party_id} value={String(s.party_id)}>{s.party_name} ({s.trips})</MenuItem>)}
        </TextField>
        <ToggleButtonGroup size="small" exclusive value={flag} onChange={(_, v) => v !== null && setFlag(v)}>
          {FLAGS.map(([k, l]) => <ToggleButton key={k} value={k}>{l}</ToggleButton>)}
        </ToggleButtonGroup>
        <Box sx={{ flex: 1 }} />
        <Typography variant="body2">{tot.trips} trips · sell <b>{rupees(tot.sell)}</b> · cost {rupees(tot.cost)} · margin <b>{rupees(tot.sell - tot.cost)}</b></Typography>
      </Stack>
      {(sum.error || list.error) && <Alert severity="error" sx={{ mb: 2 }}>{sum.error || list.error}</Alert>}
      {sum.data.length > 0 && (
        <Stack direction="row" spacing={1} sx={{ mb: 2, flexWrap: 'wrap', rowGap: 1 }}>
          {sum.data.map((s) => (
            <Tooltip key={s.party_id} title={`${s.trips} trips, ${s.extras} extras · cost ${rupees(s.cost)} · margin ${rupees(s.margin)}`
              + (s.diff ? ` · ${s.diff} differ from the book` : '') + (s.noitem ? ` · ${s.noitem} without item` : '') + (s.nocost ? ` · ${s.nocost} without cost` : '')}>
              <Chip size="small" variant={String(s.party_id) === party ? 'filled' : 'outlined'} color={String(s.party_id) === party ? 'primary' : 'default'}
                label={`${s.party_name}: ${rupees(s.sell)}`} onClick={() => setParty(String(s.party_id) === party ? '' : String(s.party_id))} />
            </Tooltip>))}
        </Stack>
      )}
      <TableContainer sx={{ border: 1, borderColor: 'divider', borderRadius: 1 }}>
        <Table size="small" stickyHeader>
          <TableHead>
            <TableRow>
              <TableCell padding="checkbox" /><TableCell>Date</TableCell><TableCell>Customer</TableCell><TableCell>Trip</TableCell>
              <TableCell>Item</TableCell><TableCell>Route / what</TableCell><TableCell align="right">Sell ₹</TableCell><TableCell>Priced by</TableCell>
              <TableCell align="right">Book ₹</TableCell><TableCell align="right">Extras ₹</TableCell><TableCell align="right">Cost ₹</TableCell>
              <TableCell align="right">Margin ₹</TableCell><TableCell>Vendor</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {list.data.map((r) => <UsageRow key={r.usage_id} r={r} />)}
            {!list.data.length && <TableRow><TableCell colSpan={13}><Typography variant="body2" color="text.secondary">No usage here.</Typography></TableCell></TableRow>}
          </TableBody>
        </Table>
      </TableContainer>
    </>
  );
};

export default UsagePage;
