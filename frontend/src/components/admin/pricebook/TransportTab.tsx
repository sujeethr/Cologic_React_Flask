import React, { useState } from 'react';
import { Alert, Box, Button, Chip, MenuItem, Stack, TextField, Typography } from '@mui/material';
import {
  AddRow, api, Col, EditTable, errMsg, lookupOpts, nameOf, Opt, Options, Row, Section, tableSaver, useLoad, useNotice, useOptions,
} from './kit';

const PRICING: Opt[] = [['rate', 'Rate (city card)'], ['market', 'Market (at actuals)']];

/** The small component lists (price_lookups) shown as cards: services, durations, temperatures, included km / hours. */
export const LookupCard: React.FC<{
  title: string; kind: string; applies?: string; lookups: Row[]; setLookups: (f: (rs: Row[]) => Row[]) => void; reload: () => void;
  notify: (m: string, ok?: boolean) => void; withValue?: boolean; withRank?: boolean; hint?: string;
}> = ({ title, kind, applies, lookups, setLookups, reload, notify, withValue, withRank, hint }) => {
  const rows = lookups.filter((l) => l.kind === kind && (!applies || !l.applies_to || l.applies_to.includes(applies)));
  const cols: Col[] = [
    { field: 'code', label: 'Code', type: 'readonly', width: 60 },
    { field: 'name', label: 'Name', width: 120 },
    ...(withValue ? [{ field: 'value', label: 'Value', type: 'number' as const, width: 80 },
      { field: 'per', label: 'Per', type: 'select' as const, options: [['day', 'day'], ['month', 'month']] as Opt[], blank: '', width: 90 }] : []),
    ...(withRank ? [{ field: 'rank', label: 'Order', type: 'number' as const, width: 60 }] : []),
    ...(kind === 'duration' ? [{ field: 'needs_contract', label: 'Booked ahead', type: 'bool' as const, width: 60,
      tip: 'Booked in advance: only under a contract' }] : []),
    { field: 'is_active', label: 'Active', type: 'bool', width: 50 },
  ];
  return (
    <Box sx={{ flex: '1 1 340px', minWidth: 320 }}>
      <Typography variant="subtitle2" sx={{ mb: 0.5 }}>{title}</Typography>
      {hint && <Typography variant="caption" color="text.secondary" component="div" sx={{ mb: 0.5 }}>{hint}</Typography>}
      <EditTable cols={cols} rows={rows} rowKey="lookup_id" onSave={tableSaver('lookups', 'lookup_id', setLookups, notify)} dim={(r) => !r.is_active} />
      <AddRow cols={[{ field: 'name', label: 'Name', width: 110 }, ...(withValue ? [{ field: 'value', label: 'Value', width: 70 },
        { field: 'per', label: 'Per', type: 'select' as const, options: [['day', 'day'], ['month', 'month']] as Opt[], width: 90 }] : [])]}
        required={['name']} label="+ Add"
        onAdd={async (v) => {
          try {
            await api('post', '/t/lookups', { ...v, kind, applies_to: applies ? [applies] : null });
            notify('Added', true); reload();
          } catch (e) { notify(errMsg(e)); throw e; }
        }} />
    </Box>
  );
};

/** Create-a-bundle row: pick each component; the code follows (Service-Duration-Vehicle-Temperature). */
export const BundleMaker: React.FC<{ parts: [string, string, Opt[]][]; code: (v: Row) => string; onCreate: (v: Row) => Promise<void>; dupOf: (v: Row) => string | null }> =
  ({ parts, code, onCreate, dupOf }) => {
    const [v, setV] = useState<Row>({});
    const ready = parts.every(([f]) => v[f]);
    const dup = ready ? dupOf(v) : null;
    return (
      <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 1.5, p: 1, bgcolor: 'grey.50', borderRadius: 1, flexWrap: 'wrap', rowGap: 1 }}>
        <Typography variant="body2" sx={{ fontWeight: 600, minWidth: 130 }}>{ready ? code(v) : 'New bundle'}</Typography>
        {parts.map(([f, label, opts]) => (
          <TextField key={f} select size="small" value={v[f] || ''} onChange={(e) => setV({ ...v, [f]: e.target.value })} sx={{ width: 150 }}
            SelectProps={{ displayEmpty: true }}>
            <MenuItem value=""><em>{label}…</em></MenuItem>
            {opts.map(([k, l]) => <MenuItem key={String(k)} value={k as any}>{l}</MenuItem>)}
          </TextField>
        ))}
        {dup ? <Chip color="warning" size="small" label={`Already exists: ${dup}`} />
          : <Button size="small" variant="contained" disabled={!ready} onClick={async () => { await onCreate(v); setV({}); }}>Create bundle</Button>}
      </Stack>
    );
  };

export const temperatureLetter = (o: Options, code: string) => (nameOf(lookupOpts(o, 'temperature'), code) || '?')[0];

const shortVehicle = (name: string) => (/ace/i.test(name) ? 'Ace' : (name.match(/^\s*(\d+)/) || [null, name.replace(/\W/g, '').slice(0, 5)])[1]);

/** Form tab 4 · Transport: bundles, service terms, components (vehicles, services, durations, temperatures, included km / hours), add-ons. */
const TransportTab: React.FC = () => {
  const opts = useOptions();
  const o = opts.data;
  const bundles = useLoad<Row[]>('/bundles/transport', []);
  const res = useLoad<Row[]>('/t/transport_resources', []);
  const addons = useLoad<Row[]>('/t/transport_addons', []);
  const terms = useLoad<Row[]>('/t/service_terms', []);
  const lookups = useLoad<Row[]>('/t/lookups', []);
  const [notice, notify] = useNotice();
  const reloadAll = () => { opts.reload(); lookups.reload(); res.reload(); bundles.reload(); };

  const svc = lookupOpts(o, 'service', 'T');
  const dur = lookupOpts(o, 'duration', 'T');
  const temps = lookupOpts(o, 'temperature');
  const kms = lookupOpts(o, 'included_km', 'T');
  const hrs = lookupOpts(o, 'included_hours', 'T');
  const veh: Opt[] = o.transport_resources.filter((r) => r.is_active).map((r) => [r.code, r.name]);
  const term = (b: Row) => terms.data.find((t) => t.service === b.components.service && t.duration === b.components.duration);

  const bundleCols: Col[] = [
    { field: 'code', label: 'Bundle', type: 'readonly', width: 130, render: (r) => <b>{r.code}</b> },
    { field: 'service', label: 'Service', render: (r) => nameOf(svc, r.components.service) },
    { field: 'duration', label: 'Duration', render: (r) => nameOf(dur, r.components.duration) },
    { field: 'vehicle', label: 'Vehicle', render: (r) => nameOf(veh, r.components.resource) || r.components.resource },
    { field: 'temperature', label: 'Temperature', render: (r) => nameOf(temps, r.components.temperature) },
    { field: 'km', label: 'Included km', render: (r) => nameOf(kms, term(r)?.incl_km) || '—' },
    { field: 'hours', label: 'Included hours', render: (r) => nameOf(hrs, term(r)?.incl_hours) || '—' },
    { field: 'agreements', label: 'Agreements', type: 'readonly', width: 90, align: 'right' },
    { field: 'note', label: 'Note', width: 220 },
    { field: 'is_active', label: 'Active', type: 'bool', width: 50 },
  ];
  const saveBundle = async (row: Row, field: string, value: any) => {
    try {
      await api('put', `/bundles/transport/${row.bundle_id}`, { [field]: value });
      bundles.setData((rs) => rs.map((r) => (r.bundle_id === row.bundle_id ? { ...r, [field]: value } : r)));
      notify('Saved', true);
    } catch (e) { notify(errMsg(e)); }
  };

  const vehCols: Col[] = [
    { field: 'code', label: 'Code', type: 'readonly', width: 55 },
    { field: 'rank', label: 'Order', type: 'number', width: 60, tip: '1 = smallest. A booking can be served by any vehicle at least as big and as cold' },
    { field: 'name', label: 'Vehicle', width: 120 },
    { field: 'payload_kg', label: 'Payload kg', type: 'number', width: 90 },
    { field: 'inside', label: 'Inside L × B × H', width: 120 },
    { field: 'per_km', label: '₹ per km', type: 'number', width: 80, tip: 'Extra km, inter-city trips (both ways) and monthly hire = its included km × this' },
    { field: 'per_hour', label: '₹ per hour', type: 'number', width: 80, tip: 'Extra hours' },
    { field: 'durations', label: 'Can be booked for', type: 'chips', options: dur, width: 200 },
    { field: 'note', label: 'Note', width: 200 },
    { field: 'is_active', label: 'Active', type: 'bool', width: 50 },
  ];
  const addonCols: Col[] = [
    { field: 'code', label: 'Code', type: 'readonly', width: 55 },
    { field: 'name', label: 'Add-on', width: 200 },
    { field: 'unit', label: 'Unit', width: 100, placeholder: 'at actuals', tip: 'What its quantity counts (km, hours, persons…); blank = at actuals' },
    { field: 'pricing_type', label: 'Pricing', type: 'select', options: PRICING, width: 150 },
    { field: 'own_line', label: 'Own line', type: 'bool', width: 60, tip: 'Billed as its own line under the item' },
    { field: 'needs_contract', label: 'Needs a contract', type: 'bool', width: 70 },
    { field: 'only_duration', label: 'Only with', type: 'select', options: dur, blank: 'Any', width: 110, tip: 'Allowed only on that duration' },
    { field: 'is_common', label: 'Common', type: 'bool', width: 60, tip: 'Shared with warehousing (same code): per trip at actuals here' },
    { field: 'note', label: 'Note', width: 260 },
    { field: 'is_active', label: 'Active', type: 'bool', width: 50 },
  ];
  const termCols: Col[] = [
    { field: 'service', label: 'Service', type: 'select', options: svc, editable: () => false, width: 110 },
    { field: 'duration', label: 'Duration', type: 'select', options: dur, editable: () => false, width: 90 },
    { field: 'incl_km', label: 'Included km', type: 'select', options: kms, width: 150 },
    { field: 'incl_hours', label: 'Included hours', type: 'select', options: hrs, width: 150 },
    { field: 'note', label: 'Meaning', width: 520 },
  ];
  const err = [opts, bundles, res, addons, terms, lookups].map((x) => x.error).find(Boolean);

  return (
    <>
      {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}
      <Section title={`Transport bundles (${bundles.data.filter((b) => b.is_active).length})`} hint={<>A transport <b>bundle</b> is named
        <b> Service-Duration-Vehicle-Temperature</b>: Intra / Inter, <b>T</b>rip / <b>M</b>onth, the vehicle (Ace, 8, 10, 14 … ft) and
        <b> F</b>rozen / <b>C</b>hilled / <b>A</b>mbient, e.g. <b>Intra-T-8-C</b> = an intra-city trip in an 8 FT chilled vehicle. Km and hours
        follow the service terms. Fixed once created: a bundle is not edited (deactivate it instead). Inter-city trips are charged both
        ways (billed km = 2 × the one-way km); a monthly hire is its included km × the vehicle's per km rate.</>}>
        <EditTable cols={bundleCols} rows={bundles.data} rowKey="bundle_id" onSave={saveBundle} dim={(r) => !r.is_active} />
        <BundleMaker parts={[['service', 'Service', svc], ['duration', 'Duration', dur], ['resource', 'Vehicle', veh], ['temperature', 'Temperature', temps]]}
          code={(v) => `${nameOf(svc, v.service).split('-')[0]}-${nameOf(dur, v.duration)[0]}-${shortVehicle(nameOf(veh, v.resource))}-${temperatureLetter(o, v.temperature)}`}
          dupOf={(v) => (bundles.data.find((b) => ['service', 'duration', 'resource', 'temperature'].every((f) => b.components[f] === v[f])) || {}).code || null}
          onCreate={async (v) => {
            try { const r = await api<Row>('post', '/bundles/transport', v); notify(`Created ${r.code}`, true); reloadAll(); } catch (e) { notify(errMsg(e)); }
          }} />
      </Section>

      <Section title="Service terms: what a service and duration include" hint={<>Included km and hours follow the <b>service and duration</b>,
        the same for every vehicle and customer. <b>NA</b> = nothing stated as included: every extra km / hour can be charged. <b>Variable</b> =
        the billed km already include everything (no extra km). Extra km and hours are billed from actual usage at the vehicle's rates;
        customers can also pre-book them on their agreement at a better rate.</>}>
        <EditTable cols={termCols} rows={terms.data} rowKey="service_term_id" onSave={tableSaver('service_terms', 'service_term_id', terms.setData, notify)} />
      </Section>

      <Section title="Vehicles" hint="Vehicle sizes with their standard per km and per hour rates (also used for extra km / hours).">
        <EditTable cols={vehCols} rows={res.data} rowKey="resource_id" onSave={tableSaver('transport_resources', 'resource_id', res.setData, notify)}
          dim={(r) => !r.is_active} />
        <AddRow cols={[{ field: 'name', label: 'Vehicle (e.g. 40 FT)', width: 160 }, { field: 'per_km', label: '₹ per km', width: 90 },
          { field: 'per_hour', label: '₹ per hour', width: 90 }]} required={['name']} label="+ Add a vehicle"
          onAdd={async (v) => { try { await api('post', '/t/transport_resources', { ...v, durations: ['P1', 'P4'] }); notify('Added', true); reloadAll(); } catch (e) { notify(errMsg(e)); throw e; } }} />
      </Section>

      <Section title="Components" hint="The building blocks of bundles and a-la-carte agreements. A value in use can be deactivated, not removed.">
        <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 3 }}>
          <LookupCard title="Service" kind="service" applies="T" lookups={lookups.data} setLookups={lookups.setData} reload={reloadAll} notify={notify} />
          <LookupCard title="Duration" kind="duration" applies="T" lookups={lookups.data} setLookups={lookups.setData} reload={reloadAll} notify={notify} />
          <LookupCard title="Temperature (shared with storage)" kind="temperature" lookups={lookups.data} setLookups={lookups.setData} reload={reloadAll}
            notify={notify} withRank hint="Ordered from warmest: a booking can be served by a vehicle at least as cold." />
          <LookupCard title="Included km" kind="included_km" applies="T" lookups={lookups.data} setLookups={lookups.setData} reload={reloadAll} notify={notify} withValue />
          <LookupCard title="Included hours" kind="included_hours" applies="T" lookups={lookups.data} setLookups={lookups.setData} reload={reloadAll} notify={notify} withValue />
        </Stack>
      </Section>

      <Section title="Add-ons" hint={<><b>Unit</b>: what its quantity counts (blank = at actuals). <b>Own line</b>: billed as its own line under
        the item. <b>Only with</b>: allowed only on that duration. <b>Common</b> add-ons (inward, outward, mathadi) are shared with warehousing and
        billed per trip at actuals on transport.</>}>
        <EditTable cols={addonCols} rows={addons.data} rowKey="addon_id" onSave={tableSaver('transport_addons', 'addon_id', addons.setData, notify)}
          dim={(r) => !r.is_active} />
        <AddRow cols={[{ field: 'name', label: 'Add-on', width: 200 }, { field: 'unit', label: 'Unit', width: 100 },
          { field: 'pricing_type', label: 'Pricing', type: 'select', options: PRICING, width: 150 }]} required={['name']} label="+ Add an add-on"
          onAdd={async (v) => { try { await api('post', '/t/transport_addons', v); notify('Added', true); addons.reload(); opts.reload(); } catch (e) { notify(errMsg(e)); throw e; } }} />
      </Section>
      {notice}
    </>
  );
};

export default TransportTab;
