import React, { useMemo, useState } from 'react';
import { Alert, Checkbox, Stack, TextField, Tooltip, Typography } from '@mui/material';
import { Col, EditTable, errMsg, Row, Section, useNotice, useOptions } from './kit';
import { cat, useCat } from './ItemsTab';

const isoToday = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const money = (n: number) => '₹' + Number(n).toLocaleString('en-IN');

/** Price Book › Rate Card (contracting v2): the standard (adhoc) price of each item in each city, dated. */
const RateCardTab: React.FC = () => {
  const opts = useOptions();
  const [on, setOn] = useState(isoToday());
  const card = useCat<Row[]>(`/rate-card?on=${on}`, []);
  const cats = useCat<Row[]>('/categories', []);
  const [notice, notify] = useNotice();
  const [catFilter, setCatFilter] = useState('All');
  const [pricedOnly, setPricedOnly] = useState(false);
  const cities = opts.data.cities;
  const rows = useMemo(() => card.data
    .filter((r) => (catFilter === 'All' || r.category_code === catFilter) && (!pricedOnly || Object.keys(r.cities).length))
    .map((r) => {
      const flat: Row = { ...r };
      Object.entries(r.cities as Record<string, Row>).forEach(([c, v]) => { flat['c_' + c] = v.rate; });
      return flat;
    }), [card.data, catFilter, pricedOnly]);

  const save = async (row: Row, field: string, value: any) => {
    try {
      if (field.startsWith('c_')) {
        await cat('put', `/rate-card/${row.item_id}/${field.slice(2)}`, { rate: value, from_date: on, vehicle_type_id: row.vehicle_type_id });
        notify(value === null ? `No longer offered from ${on}` : on > isoToday() ? `Scheduled from ${on}` : 'Saved', true);
      } else {
        await cat('put', `/rate-card/${row.item_id}/terms`, { [field]: value, on, vehicle_type_id: row.vehicle_type_id });
        notify('Saved on every city\'s rate', true);
      }
    } catch (e) { notify(errMsg(e)); }
    await card.reload();
  };
  const scheduled = (r: Row) => {
    const s = cities.flatMap((c) => ((r.cities[String(c.city_id)]?.scheduled || []) as Row[]).map((x) => `${c.city_name} ${money(x.rate)} from ${x.from_date}`));
    return s.length ? (
      <Tooltip title={s.join(' · ')}><Typography variant="caption" color="info.main">{s.length} scheduled</Typography></Tooltip>
    ) : null;
  };
  const hasTerms = (r: Row) => r.kind === 'main' && Object.keys(r.cities).length > 0;
  const cols: Col[] = [
    { field: 'code', label: 'Item', width: 230, render: (r) => (
      <Tooltip title={r.code}>
        <span>{r.name}{r.vehicle_type_name ? <Typography component="span" variant="caption" color="text.secondary"> · {r.vehicle_type_name}</Typography> : null}</span>
      </Tooltip>) },
    { field: 'unit', label: 'Per', type: 'readonly', width: 70 },
    ...cities.map((c) => ({ field: 'c_' + c.city_id, label: c.city_name, type: 'number' as const, width: 92, placeholder: '—',
      tip: `Blank = not offered in ${c.city_name}. A new amount applies from the date above.` })),
    { field: 'included_km', label: 'Incl. km', type: 'number', width: 75, placeholder: '—', editable: hasTerms },
    { field: 'included_hours', label: 'Incl. hrs', type: 'number', width: 70, placeholder: '—', editable: hasTerms },
    { field: 'extra_km_rate', label: 'Extra km ₹', type: 'number', width: 80, placeholder: '—', editable: hasTerms },
    { field: 'extra_hour_rate', label: 'Extra hr ₹', type: 'number', width: 80, placeholder: '—', editable: hasTerms },
    { field: 'included_drops', label: 'Incl. drops', type: 'number', width: 80, placeholder: '—', editable: hasTerms },
    { field: 'extra_drop_rate', label: 'Extra drop ₹', type: 'number', width: 85, placeholder: '—', editable: hasTerms,
      tip: 'Blank or 0 = extra drops are not charged' },
    { field: 'floor_rate', label: 'Floor ₹', type: 'number', width: 80, placeholder: '—', editable: (r) => Object.keys(r.cities).length > 0,
      tip: 'A quote below this needs approval' },
    { field: 'note', label: 'Note', width: 200, editable: (r) => Object.keys(r.cities).length > 0 },
  ];
  const catOpts = cats.data.map((c) => [c.category_code, `${c.category_code} · ${c.name}`]);
  return (
    <>
      {(card.error || opts.error) && <Alert severity="error" sx={{ mb: 2 }}>{card.error || opts.error}</Alert>}
      <Stack direction="row" alignItems="center" spacing={2} sx={{ mb: 2, flexWrap: 'wrap', rowGap: 1 }}>
        <TextField type="date" size="small" label="Rates on / changes from" value={on} onChange={(e) => setOn(e.target.value || isoToday())}
          InputLabelProps={{ shrink: true }} sx={{ width: 200 }} />
        <TextField select size="small" label="Category" value={catFilter} onChange={(e) => setCatFilter(e.target.value)} sx={{ width: 220 }}
          SelectProps={{ native: true }}>
          <option value="All">All categories</option>
          {catOpts.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </TextField>
        <Stack direction="row" alignItems="center">
          <Checkbox size="small" checked={pricedOnly} onChange={(e) => setPricedOnly(e.target.checked)} />
          <Typography variant="body2">Priced items only</Typography>
        </Stack>
        <Typography variant="body2" color="text.secondary" sx={{ maxWidth: 560 }}>
          Shows the rates in force on the date. A new amount in a city closes the current one the day before (history kept); a future date
          schedules it; blank = no longer offered from that date. The terms columns correct every city's rate in force.
        </Typography>
      </Stack>
      <Section title="Rate card" hint={<>The standard price of each item per city, used for adhoc trips and quotes and as the reference for agreement
        discounts. An inter-city trip is priced per km (the pickup city's rate). Above the included km / hours / drops the extra rates apply.
        Add-ons priced by vehicle size have one row per size.</>}>
        {!opts.loading && (
          <EditTable cols={cols} rows={rows} rowKey="key" onSave={save} maxHeight={620} dim={(r) => !r.item_active}
            group={(r) => `${catOpts.find(([k]) => k === r.category_code)?.[1] || r.category_code} · ${r.kind === 'main' ? 'main items' : 'add-ons'}`}
            extra={scheduled} />
        )}
      </Section>
      {notice}
    </>
  );
};

export default RateCardTab;
