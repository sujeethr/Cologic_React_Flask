import React, { useMemo, useState } from 'react';
import { Alert, Stack, TextField, Tooltip, Typography } from '@mui/material';
import { AddRow, api, Col, EditTable, errMsg, lookupOpts, nameOf, Opt, Options, Row, Section, useLoad, useNotice, useOptions } from './kit';

const isoToday = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const BASIS: Opt[] = [['unit', 'per unit'], ['per_km', 'per km']];

/** What a rate row prices, in words: a bundle's components or an add-on. */
const describe = (o: Options, r: Row, model: 'transport' | 'warehouse') => {
  if (r.addon_code) {
    const a = (model === 'transport' ? o.transport_addons : o.warehouse_addons).find((x) => x.code === r.addon_code);
    return `Add-on · ${a ? a.name : r.addon_code}`;
  }
  const res = ((model === 'transport' ? o.transport_resources : o.warehouse_resources) as { code: string; name: string }[]).find((x) => x.code === r.resource_code);
  return [r.service && nameOf(lookupOpts(o, 'service'), r.service), res ? res.name : r.resource_code,
    r.temperature && nameOf(lookupOpts(o, 'temperature'), r.temperature), r.duration && nameOf(lookupOpts(o, 'duration'), r.duration)]
    .filter(Boolean).join(' · ');
};

const RatesTable: React.FC<{ model: 'transport' | 'warehouse'; o: Options; from: string; notify: (m: string, ok?: boolean) => void }> = ({ model, o, from, notify }) => {
  const rates = useLoad<Row[]>(`/city-rates/${model}`, []);
  const T = model === 'transport';
  const rows = useMemo(() => rates.data.map((r) => {
    const flat: Row = { ...r };
    Object.entries(r.cities as Record<string, Row>).forEach(([c, v]) => { flat['c_' + c] = v.amount ?? null; });
    return flat;
  }), [rates.data]);
  const cityCell = (cityId: number) => (r: Row) => {
    const cell: Row | undefined = r.cities[String(cityId)];
    const sch = cell?.scheduled as Row[] | undefined;
    return sch && sch.length ? (
      <Tooltip title={sch.map((s) => `₹${Number(s.amount).toLocaleString('en-IN')} from ${s.from_date}`).join(', ')}>
        <Typography variant="caption" color="info.main" component="div">then {sch.map((s) => '₹' + Number(s.amount).toLocaleString('en-IN')).join(', ')}</Typography>
      </Tooltip>
    ) : null;
  };
  const cols: Col[] = [
    { field: 'rate_code', label: 'Rate', type: 'readonly', width: 55 },
    { field: 'what', label: 'Item / add-on', render: (r) => describe(o, r, model), width: 260 },
    { field: 'unit', label: 'Unit', width: 150 },
    ...(T ? [{ field: 'rate_basis', label: 'Basis', type: 'select' as const, options: BASIS, width: 100, editable: (r: Row) => !r.addon_code,
      tip: 'Inter-city trips are per km (a trip = estimated km × the From city\'s rate)' }] : []),
    ...o.cities.map((c) => ({ field: 'c_' + c.city_id, label: c.city_name, type: 'number' as const, width: 95, placeholder: '—',
      tip: `Blank = not offered in ${c.city_name}` })),
    ...(T ? [{ field: 'extra_km_rate', label: 'Extra km ₹', type: 'number' as const, width: 80, editable: (r: Row) => !r.addon_code },
      { field: 'extra_hour_rate', label: 'Extra hour ₹', type: 'number' as const, width: 80, editable: (r: Row) => !r.addon_code }] : []),
    { field: 'note', label: 'Note', width: 180 },
  ];
  const save = async (row: Row, field: string, value: any) => {
    try {
      if (field.startsWith('c_')) {
        await api('put', `/city-rates/${model}/${row.rate_code}/${field.slice(2)}`, { amount: value, from_date: from });
        notify(from > isoToday() ? `Scheduled from ${from}` : 'Saved', true);
      } else {
        await api('put', `/city-rates/${model}/${row.rate_code}`, { [field]: value });
        notify('Saved', true);
      }
      await rates.reload();
    } catch (e) { notify(errMsg(e)); await rates.reload(); }
  };
  const svc = lookupOpts(o, 'service', 'T'); const dur = lookupOpts(o, 'duration', T ? 'T' : 'WH'); const temps = lookupOpts(o, 'temperature');
  const res: Opt[] = ((T ? o.transport_resources : o.warehouse_resources) as { code: string; name: string; is_active: boolean }[]).filter((x) => x.is_active).map((x) => [x.code, x.name]);
  const adds: Opt[] = (T ? o.transport_addons : o.warehouse_addons).filter((x) => x.is_active).map((x) => [x.code, x.name]);
  const cities: Opt[] = o.cities.map((c) => [c.city_id, c.city_name]);
  return (
    <>
      {rates.error && <Alert severity="error">{rates.error}</Alert>}
      <EditTable cols={cols} rows={rows} rowKey="rate_code" onSave={save} maxHeight={560}
        extra={(r) => <Stack>{o.cities.map((c) => <React.Fragment key={c.city_id}>{cityCell(c.city_id)(r)}</React.Fragment>)}</Stack>} />
      <AddRow label="+ Add a rate" required={['unit', 'city_id', 'amount']}
        cols={[...(T ? [{ field: 'service', label: 'Service', type: 'select' as const, options: svc, width: 120 }] : []),
          { field: 'duration', label: 'Duration', type: 'select', options: dur, width: 110 },
          { field: 'resource_code', label: T ? 'Vehicle' : 'Measure', type: 'select', options: res, width: 120 },
          { field: 'temperature', label: 'Temperature', type: 'select', options: temps, width: 120 },
          { field: 'addon_code', label: 'or add-on', type: 'select', options: adds, width: 150 },
          { field: 'unit', label: 'Unit', width: 150, placeholder: T ? 'per vehicle per month' : 'per pallet per month' },
          { field: 'city_id', label: 'City', type: 'select', options: cities, width: 120 },
          { field: 'amount', label: '₹', width: 90 }]}
        onAdd={async (v) => {
          const { city_id: cityId, amount, ...rest } = v;
          try {
            const r = await api<Row>('post', `/city-rates/${model}`, { ...rest, from_date: from, amounts: { [cityId]: amount } });
            notify(`Added ${r.rate_code}: enter the other cities in the table`, true); rates.reload();
          } catch (e) { notify(errMsg(e)); throw e; }
        }} />
    </>
  );
};

/** Booked storage capacity: measure × temperature rows, one column per own warehouse. */
const CapacityTable: React.FC<{ o: Options; from: string; notify: (m: string, ok?: boolean) => void }> = ({ o, from, notify }) => {
  const cap = useLoad<Row[]>('/capacity', []);
  const temps = lookupOpts(o, 'temperature');
  const rows: Row[] = [];
  o.warehouse_resources.filter((m) => m.is_active).forEach((m) => temps.forEach(([t, tn]) => {
    const r: Row = { key: `${m.code}|${t}`, resource_code: m.code, temperature: t, label: `${m.name} · ${tn}` };
    cap.data.filter((c) => c.resource_code === m.code && c.temperature === t).forEach((c) => { r['w_' + c.warehouse_id] = c.amount; });
    rows.push(r);
  }));
  const cols: Col[] = [
    { field: 'label', label: 'Measure · temperature', type: 'readonly', width: 180 },
    ...o.warehouses.map((w) => ({ field: 'w_' + w.warehouse_id, label: `${w.warehouse_name}`, type: 'number' as const, width: 105,
      placeholder: '—', tip: w.city_name })),
  ];
  return (
    <>
      {cap.error && <Alert severity="error">{cap.error}</Alert>}
      <EditTable cols={cols} rows={rows} rowKey="key" onSave={async (row, field, value) => {
        try {
          await api('put', '/capacity', { warehouse_id: Number(field.slice(2)), resource_code: row.resource_code, temperature: row.temperature,
            amount: value, from_date: from });
          notify('Saved', true); await cap.reload();
        } catch (e) { notify(errMsg(e)); await cap.reload(); }
      }} />
    </>
  );
};

/** Form tab 12 · City rates (transport, warehouse) and storage capacity. Amounts are dated: a change applies from the date above. */
const CityRatesTab: React.FC = () => {
  const opts = useOptions();
  const [from, setFrom] = useState(isoToday());
  const [notice, notify] = useNotice();
  return (
    <>
      {opts.error && <Alert severity="error" sx={{ mb: 2 }}>{opts.error}</Alert>}
      <Stack direction="row" alignItems="center" spacing={2} sx={{ mb: 2 }}>
        <TextField type="date" size="small" label="Changes apply from" value={from} onChange={(e) => setFrom(e.target.value || isoToday())}
          InputLabelProps={{ shrink: true }} sx={{ width: 190 }} />
        <Typography variant="body2" color="text.secondary">A new amount closes the current one the day before (history is kept); a future date
          schedules it. Blank = no longer offered from that date.</Typography>
      </Stack>
      <Section title="Transport city rates" hint={<>One row per <b>rate</b> (service · vehicle · temperature · duration) or <b>add-on</b>, with its
        rate in each city; a blank city = not offered there. Inter-city trips are per km (the From city's). Above the included km / hours the extra
        km / hour rates apply. Agreements are compared with these rates to work out each discount.</>}>
        {!opts.loading && <RatesTable model="transport" o={opts.data} from={from} notify={notify} />}
      </Section>
      <Section title="Warehouse city rates" hint="Storage (measure · temperature · duration) and storage add-ons, per city.">
        {!opts.loading && <RatesTable model="warehouse" o={opts.data} from={from} notify={notify} />}
      </Section>
      <Section title="Storage capacity booked per warehouse" hint={<>The storage Cologic has booked from the market in each warehouse (in the
        measure's unit, e.g. 50,000 CFT): the minimum we commit to our warehouse supplier. A storage item can only be sold where there is capacity.</>}>
        {!opts.loading && <CapacityTable o={opts.data} from={from} notify={notify} />}
      </Section>
      {notice}
    </>
  );
};

export default CityRatesTab;
