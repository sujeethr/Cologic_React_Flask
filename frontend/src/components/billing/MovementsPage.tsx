/** Billing › Inward / Outward: material into and out of our warehouses, booked on the customer's storage transaction. */
import React, { useState } from 'react';
import {
  Alert, Button, MenuItem, Stack, Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TextField, ToggleButton,
  ToggleButtonGroup, Typography,
} from '@mui/material';
import { bapi, dayText, errMsg, PageTitle, Row, Section, thisMonth, useB, useNotice } from './bkit';
import TxnDialog from './TxnDialog';

const blank = (): Row => ({ direction: 'in', kind: 'bulk', movement_date: new Date().toISOString().slice(0, 10), full_loads: '1', storage_txn_id: '' });

const MovementsPage: React.FC = () => {
  const [month, setMonth] = useState(thisMonth());
  const list = useB<Row[]>(`/movements?month=${month}`, []);
  const opts = useB<Row>('/options', { customers: [], warehouses: [], storage_addons: [], pallets_per_full_load: 12 });
  const [v, setV] = useState<Row>(blank());
  const openTx = useB<Row[]>(v.brand_id && v.warehouse_id ? `/storage-open?brand_id=${v.brand_id}&warehouse_id=${v.warehouse_id}` : null, []);
  const [open, setOpen] = useState<number | null>(null);
  const [notice, notify] = useNotice();
  const set = (k: string, x: any) => setV({ ...v, [k]: x });
  const bulk = v.kind === 'bulk';
  const ready = v.brand_id && v.warehouse_id && (!bulk || v.lr_no);
  const save = async () => {
    try {
      const r = await bapi('post', '/movements', v);
      notify(`${v.direction === 'in' ? 'Inward' : 'Outward'} booked on ${r.txn.txn_no}${r.new_txn ? ' (new storage transaction, per day)' : ''}`, true);
      setV({ ...blank(), brand_id: v.brand_id, warehouse_id: v.warehouse_id });
      list.reload(); openTx.reload();
      setOpen(r.storage_txn_id);
    } catch (e) { notify(errMsg(e)); }
  };
  return (
    <>
      <PageTitle title="Inward / Outward" hint={<>Material we receive or send out. <b>Itemised</b>: an order says what it is. <b>Bulk</b>: a full load where only the LR is
        known (counted in full loads; {opts.data.pallets_per_full_load} pallets each for handling and storage). It is booked on the customer's storage contract for the
        month, else their open per-day storage; with neither, a new per-day storage transaction starts on the customer's agreement.</>} />
      <Section title="Record a movement">
        <Stack direction="row" spacing={1.5} sx={{ flexWrap: 'wrap', rowGap: 1.5 }} alignItems="center">
          <ToggleButtonGroup size="small" exclusive value={v.direction} onChange={(_, x) => x && set('direction', x)}>
            <ToggleButton value="in">Inward</ToggleButton><ToggleButton value="out">Outward</ToggleButton>
          </ToggleButtonGroup>
          <ToggleButtonGroup size="small" exclusive value={v.kind} onChange={(_, x) => x && set('kind', x)}>
            <ToggleButton value="bulk">Bulk (LR only)</ToggleButton><ToggleButton value="itemised">Itemised</ToggleButton>
          </ToggleButtonGroup>
          <TextField select size="small" label="Customer" value={v.brand_id || ''} onChange={(e) => setV({ ...v, brand_id: e.target.value, storage_txn_id: '' })} sx={{ width: 240 }}>
            {(opts.data.customers as Row[]).map((c) => <MenuItem key={c.brand_id} value={c.brand_id}>{c.brand_name}{c.customer_code ? ` · ${c.customer_code}` : ''}</MenuItem>)}
          </TextField>
          <TextField select size="small" label="Our warehouse" value={v.warehouse_id || ''} onChange={(e) => setV({ ...v, warehouse_id: e.target.value, storage_txn_id: '' })} sx={{ width: 220 }}>
            {(opts.data.warehouses as Row[]).map((w) => <MenuItem key={w.warehouse_id} value={w.warehouse_id}>{w.warehouse_name} · {w.city_name}</MenuItem>)}
          </TextField>
          <TextField size="small" type="date" label="Date" value={v.movement_date} onChange={(e) => set('movement_date', e.target.value)} InputLabelProps={{ shrink: true }} />
          <TextField size="small" label={bulk ? 'LR No (required)' : 'LR No'} value={v.lr_no || ''} onChange={(e) => set('lr_no', e.target.value)} sx={{ width: 150 }} />
          {bulk && <TextField size="small" label="Full loads" value={v.full_loads || ''} onChange={(e) => set('full_loads', e.target.value)} sx={{ width: 100 }} />}
          <TextField size="small" label="Pallets" value={v.pallets || ''} onChange={(e) => set('pallets', e.target.value)} sx={{ width: 90 }} />
          {!bulk && <TextField size="small" label="Boxes" value={v.boxes || ''} onChange={(e) => set('boxes', e.target.value)} sx={{ width: 90 }} />}
          <TextField size="small" label="Packages (LR)" value={v.packages || ''} onChange={(e) => set('packages', e.target.value)} sx={{ width: 120 }} />
          {!bulk && <TextField size="small" label="Primary order id" value={v.primary_order_id || ''} onChange={(e) => set('primary_order_id', e.target.value)} sx={{ width: 140 }} />}
          <TextField select size="small" label="Book on" value={v.storage_txn_id} onChange={(e) => set('storage_txn_id', e.target.value)} sx={{ width: 300 }}
            SelectProps={{ displayEmpty: true }} InputLabelProps={{ shrink: true }}>
            <MenuItem value=""><em>Automatic (contract month, else per-day storage)</em></MenuItem>
            {openTx.data.map((t) => <MenuItem key={t.txn_id} value={t.txn_id}>{t.txn_no} · {t.agreement_no || (t.source === 'inward' ? 'per day' : t.source)} · {t.status}</MenuItem>)}
          </TextField>
          <TextField size="small" label="Note" value={v.note || ''} onChange={(e) => set('note', e.target.value)} sx={{ width: 220 }} />
          <Button variant="contained" disabled={!ready} onClick={save}>Book {v.direction === 'in' ? 'inward' : 'outward'}</Button>
        </Stack>
      </Section>
      <Section title={`Movements · ${list.data.length}`} action={<TextField size="small" type="month" value={month} onChange={(e) => setMonth(e.target.value)} />}>
        {list.error && <Alert severity="error">{list.error}</Alert>}
        <TableContainer sx={{ border: '1px solid', borderColor: 'grey.200', borderRadius: 1 }}>
          <Table size="small">
            <TableHead><TableRow>{['Date', 'In / out', 'Kind', 'Customer', 'Warehouse', 'LR', 'Loads', 'Pallets', 'Boxes', 'Booked on'].map((h) => <TableCell key={h} sx={{ fontWeight: 600 }}>{h}</TableCell>)}</TableRow></TableHead>
            <TableBody>
              {list.data.map((m) => (
                <TableRow key={m.movement_id} hover sx={{ cursor: 'pointer' }} onClick={() => setOpen(m.storage_txn_id)}>
                  <TableCell>{dayText(m.movement_date)}</TableCell><TableCell>{m.direction === 'in' ? 'Inward' : 'Outward'}</TableCell>
                  <TableCell>{m.kind === 'bulk' ? 'Bulk' : 'Itemised'}</TableCell><TableCell>{m.brand_name}</TableCell><TableCell>{m.warehouse_name}</TableCell>
                  <TableCell>{m.lr_no || ''}</TableCell><TableCell>{m.full_loads ?? ''}</TableCell><TableCell>{m.pallets ?? ''}</TableCell><TableCell>{m.boxes ?? ''}</TableCell>
                  <TableCell sx={{ fontWeight: 600 }}>{m.txn_no}</TableCell>
                </TableRow>
              ))}
              {!list.data.length && <TableRow><TableCell colSpan={10}><Typography variant="body2" color="text.secondary">Nothing recorded this month.</Typography></TableCell></TableRow>}
            </TableBody>
          </Table>
        </TableContainer>
      </Section>
      <TxnDialog type="storage" id={open} onClose={() => setOpen(null)} onChanged={list.reload} addons={opts.data.storage_addons} />
      {notice}
    </>
  );
};

export default MovementsPage;
