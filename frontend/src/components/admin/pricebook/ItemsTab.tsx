import React, { useMemo, useState } from 'react';
import { Alert, Autocomplete, Box, Checkbox, Chip, ClickAwayListener, Stack, TextField, Tooltip, Typography } from '@mui/material';
import { AddRow, Col, EditTable, errMsg, Opt, Row, Section, useLoad, useNotice, useOptions } from './kit';
import apiService from '../../../services/api';

/** v2 catalogue API (backend/catalogue_api.py) */
export async function cat<T = any>(method: 'get' | 'post' | 'put', path: string, body?: any): Promise<T> {
  const r: any = method === 'get' ? await apiService.get(`/admin/catalogue${path}`) : await (apiService as any)[method](`/admin/catalogue${path}`, body);
  return r?.data as T;
}
export const useCat = <T,>(path: string, initial: T) => useLoad<T>(`/catalogue${path}`, initial);

export const KIND: Opt[] = [['main', 'Main item'], ['addon', 'Add-on']];
export const TRIP: Opt[] = [['INTRA', 'Intra-city'], ['INTER', 'Inter-city']];
export const TEMP: Opt[] = [['TA', 'Ambient'], ['TC', 'Chilled'], ['TF', 'Frozen']];
export const DURATION: Opt[] = [['MONTH', 'Month'], ['WEEK', 'Week'], ['DAY', 'Day'], ['TRIP', 'Trip']];
export const BASIS: Opt[] = [['fixed', 'Fixed fee'], ['per_unit', 'Per unit'], ['actuals', 'At actuals']];
export const UNITS: Opt[] = ['TRIP', 'MONTH', 'WEEK', 'DAY', 'KM', 'HOUR', 'DROP', 'PERSON', 'PICKUP', 'CONSIGNMENT', 'PALLET', 'BOX', 'CFT',
  'UNIT_DAY', 'ACTUALS'].map((u) => [u, u.toLowerCase().replace('_', '-')]);

/** The add-ons that may go with a main item; a ticked one is offered by default on a new agreement line. */
const AddonPicker: React.FC<{ row: Row; addons: Row[]; onSave: (list: { addon_item_id: number; is_default: boolean }[]) => Promise<void> }> =
  ({ row, addons, onSave }) => {
    const cur: { addon_item_id: number; is_default: boolean }[] = row.addons || [];
    const byId = useMemo(() => Object.fromEntries(addons.map((a) => [a.item_id, a])), [addons]);
    const opts = addons.filter((a) => a.category_code === row.category_code);   // add-ons of the item's own category
    return (
      <Autocomplete multiple size="small" disableClearable options={opts.map((a) => a.item_id as number)} value={cur.map((a) => a.addon_item_id)}
        getOptionLabel={(id) => byId[id]?.name || String(id)}
        onChange={(_, ids) => onSave(ids.map((id) => ({ addon_item_id: id, is_default: !!cur.find((c) => c.addon_item_id === id)?.is_default })))}
        renderTags={(ids, getTagProps) => ids.map((id, i) => {
          const c = cur.find((x) => x.addon_item_id === id);
          const { key: _k, ...tagProps } = getTagProps({ index: i });
          return (
            <Tooltip key={id} title={c?.is_default ? 'Offered by default (untick to make it optional)' : 'Optional (tick to offer it by default)'}>
              <Chip size="small" {...tagProps} variant={c?.is_default ? 'filled' : 'outlined'}
                label={byId[id]?.code?.replace(/^(T|WH|TR)-/, '') || id}
                icon={<Checkbox size="small" checked={!!c?.is_default} sx={{ p: 0 }} onMouseDown={(e) => e.stopPropagation()}
                  onClick={(e) => { e.stopPropagation(); onSave(cur.map((x) => (x.addon_item_id === id ? { ...x, is_default: !x.is_default } : x))); }} />} />
            </Tooltip>
          );
        })}
        renderInput={(p) => <TextField {...p} autoFocus placeholder={cur.length ? '' : '+ add-on'} sx={{ '& .MuiInputBase-root': { py: 0.25 } }} />} />
    );
  };

/** One line of add-on codes (default ones in bold); click to edit them. Keeps the table rows one line high. */
const AddonCell: React.FC<{ row: Row; addons: Row[]; onSave: (list: { addon_item_id: number; is_default: boolean }[]) => Promise<void> }> =
  ({ row, addons, onSave }) => {
    const [open, setOpen] = useState(false);
    const byId = useMemo(() => Object.fromEntries(addons.map((a) => [a.item_id, a])), [addons]);
    const cur: { addon_item_id: number; is_default: boolean }[] = row.addons || [];
    if (open) {
      return (
        <ClickAwayListener onClickAway={() => setOpen(false)}>
          <Box sx={{ minWidth: 320 }}><AddonPicker row={row} addons={addons} onSave={onSave} /></Box>
        </ClickAwayListener>
      );
    }
    const label = (id: number) => (byId[id]?.code || String(id)).replace(/^(T|WH|TR)-/, '');
    return (
      <Tooltip title={cur.map((a) => `${byId[a.addon_item_id]?.name || a.addon_item_id}${a.is_default ? ' (default)' : ''}`).join(' · ') || 'No add-ons'}>
        <Box tabIndex={0} role="button" onClick={() => setOpen(true)} onFocus={() => setOpen(true)}
          sx={{ minHeight: 31, px: 1, display: 'flex', alignItems: 'center', gap: 0.75, border: '1px solid', borderColor: 'grey.200', borderRadius: 1,
            cursor: 'pointer', fontSize: '0.8125rem', whiteSpace: 'nowrap', overflow: 'hidden', '&:hover': { borderColor: 'grey.500' } }}>
          {cur.length ? cur.map((a) => (
            <span key={a.addon_item_id} style={{ fontWeight: a.is_default ? 700 : 400 }}>{label(a.addon_item_id)}</span>
          )) : <span style={{ color: '#9e9e9e' }}>+ add-on</span>}
        </Box>
      </Tooltip>
    );
  };

/** Price Book › Items: one list of every billable thing (main items and add-ons), contracting v2. */
const ItemsTab: React.FC = () => {
  const list = useCat<Row[]>('/items', []);
  const cats = useCat<Row[]>('/categories', []);
  const opts = useOptions();
  const [notice, notify] = useNotice();
  const [catFilter, setCatFilter] = useState('All');
  const [showInactive, setShowInactive] = useState(false);
  const catOpts: Opt[] = cats.data.map((c) => [c.category_code, `${c.category_code} · ${c.name}`]);
  const vtOpts: Opt[] = opts.data.vehicle_types.filter((v) => v.is_active).map((v) => [v.vehicle_type_id, v.name]);
  const addons = list.data.filter((i) => i.kind === 'addon' && i.is_active);
  const save = async (row: Row, field: string, value: any) => {
    try {
      const fresh = field === 'addons'
        ? await cat<Row>('put', `/items/${row.item_id}/addons`, { addons: value })
        : await cat<Row>('put', `/items/${row.item_id}`, { [field]: value });
      list.setData((rs) => rs.map((r) => (r.item_id === row.item_id ? fresh : r)));
      notify('Saved', true);
    } catch (e) { notify(errMsg(e)); list.setData((rs) => [...rs]); }
  };
  const isMain = (r: Row) => r.kind === 'main';
  const cols: Col[] = [
    { field: 'code', label: 'Code', width: 150 },
    { field: 'name', label: 'Item', width: 260 },
    { field: 'kind', label: 'Kind', type: 'select', options: KIND, width: 105 },
    { field: 'trip_type', label: 'Trip', type: 'select', options: TRIP, blank: '', width: 105, editable: isMain },
    { field: 'vehicle_type_id', label: 'Vehicle', type: 'select', options: vtOpts, blank: '', width: 110, editable: isMain },
    { field: 'temperature', label: 'Temp.', type: 'select', options: TEMP, blank: '', width: 95 },
    { field: 'duration', label: 'Duration', type: 'select', options: DURATION, blank: '', width: 95 },
    { field: 'unit', label: 'Unit', type: 'select', options: UNITS, width: 105, tip: 'What the rate is per (an inter-city trip is per km)' },
    { field: 'billing_basis', label: 'Billing', type: 'select', options: BASIS, width: 110,
      tip: 'Fixed fee = a set amount per period; per unit = rate × quantity; at actuals = the cost as incurred' },
    { field: 'addons', label: 'Add-ons (bold = by default)', width: 300,
      render: (r) => (isMain(r) ? <AddonCell row={r} addons={addons} onSave={(v) => save(r, 'addons', v)} />
        : <Typography variant="caption" color="text.secondary">{r.used_on ? `on ${r.used_on} main item(s)` : 'not on any main item'}</Typography>) },
    { field: 'hsn_sac', label: 'SAC', width: 85, placeholder: '—' },
    { field: 'gst_rate', label: 'GST %', type: 'number', width: 70, placeholder: '—' },
    { field: 'cities_priced', label: 'Cities', type: 'readonly', width: 55, tip: 'Cities with a rate on the rate card today' },
    { field: 'is_active', label: 'Active', type: 'bool', width: 60 },
  ];
  const rows = list.data.filter((r) => (catFilter === 'All' || r.category_code === catFilter) && (showInactive || r.is_active));
  return (
    <>
      <Section title="Items" hint={<>Every billable thing Cologic sells, in one list. A <b>main item</b> is what an agreement line or a quote sells (e.g.
        <i> 8 FT Chilled · Intra-city month</i>); an <b>add-on</b> goes with main items (extra km, drops, inward per pallet …). Each add-on a main item
        allows is listed on it; a bold one is offered by default (click the list to change it). Prices are on the <b>Rate Card</b>.</>}
        action={
          <Stack direction="row" spacing={1} alignItems="center">
            <TextField select size="small" label="Category" value={catFilter} onChange={(e) => setCatFilter(e.target.value)} sx={{ width: 220 }}
              SelectProps={{ native: true }}>
              <option value="All">All categories</option>
              {catOpts.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
            </TextField>
            <Stack direction="row" alignItems="center">
              <Checkbox size="small" checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)} />
              <Typography variant="body2">Show inactive</Typography>
            </Stack>
          </Stack>
        }>
        {(list.error || opts.error) && <Alert severity="error">{list.error || opts.error}</Alert>}
        <EditTable cols={cols} rows={rows} rowKey="item_id" onSave={save} maxHeight={600} dim={(r) => !r.is_active}
          group={(r) => `${catOpts.find(([k]) => k === r.category_code)?.[1] || r.category_code} · ${r.kind === 'main' ? 'main items' : 'add-ons'}`} />
        <Box sx={{ mt: 1 }}>
          <AddRow label="+ Add an item" required={['name', 'category_code', 'unit']} initial={{ kind: 'main', billing_basis: 'per_unit' }}
            cols={[{ field: 'category_code', label: 'Category', type: 'select', options: catOpts, width: 150 },
              { field: 'kind', label: 'Kind', type: 'select', options: KIND, width: 110 },
              { field: 'name', label: 'Name', width: 240 },
              { field: 'trip_type', label: 'Trip', type: 'select', options: TRIP, width: 110 },
              { field: 'vehicle_type_id', label: 'Vehicle', type: 'select', options: vtOpts, width: 110 },
              { field: 'temperature', label: 'Temp.', type: 'select', options: TEMP, width: 100 },
              { field: 'duration', label: 'Duration', type: 'select', options: DURATION, width: 100 },
              { field: 'unit', label: 'Unit', type: 'select', options: UNITS, width: 100 },
              { field: 'billing_basis', label: 'Billing', type: 'select', options: BASIS, width: 110 },
              { field: 'code', label: 'Code (auto)', width: 130 }]}
            onAdd={async (v) => {
              try {
                const r = await cat<Row>('post', '/items', v);
                notify(`Added ${r.code}`, true); list.reload();
              } catch (e) { notify(errMsg(e)); throw e; }
            }} />
        </Box>
      </Section>
      {notice}
    </>
  );
};

export default ItemsTab;
