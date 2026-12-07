import React from 'react';
import { Alert, Stack } from '@mui/material';
import { AddRow, api, Col, EditTable, errMsg, lookupOpts, nameOf, Opt, Row, Section, tableSaver, useLoad, useNotice, useOptions } from './kit';
import { BundleMaker, LookupCard, temperatureLetter } from './TransportTab';

const PRICING: Opt[] = [['rate', 'Rate (city card)'], ['market', 'Market (at actuals)']];

/** Form tab 5 · Warehouse (storage): bundles, measures, durations, add-ons. Temperatures are shared with transport. */
const WarehouseTab: React.FC = () => {
  const opts = useOptions();
  const o = opts.data;
  const bundles = useLoad<Row[]>('/bundles/warehouse', []);
  const res = useLoad<Row[]>('/t/warehouse_resources', []);
  const addons = useLoad<Row[]>('/t/warehouse_addons', []);
  const lookups = useLoad<Row[]>('/t/lookups', []);
  const [notice, notify] = useNotice();
  const reloadAll = () => { opts.reload(); lookups.reload(); res.reload(); bundles.reload(); };

  const dur = lookupOpts(o, 'duration', 'WH');
  const temps = lookupOpts(o, 'temperature');
  const meas: Opt[] = o.warehouse_resources.filter((r) => r.is_active).map((r) => [r.code, r.name]);

  const bundleCols: Col[] = [
    { field: 'code', label: 'Bundle', type: 'readonly', width: 140, render: (r) => <b>{r.code}</b> },
    { field: 'duration', label: 'Duration', render: (r) => nameOf(dur, r.components.duration) },
    { field: 'measure', label: 'Measure', render: (r) => nameOf(meas, r.components.resource) || r.components.resource },
    { field: 'temperature', label: 'Temperature', render: (r) => nameOf(temps, r.components.temperature) },
    { field: 'agreements', label: 'Agreements', type: 'readonly', width: 90, align: 'right' },
    { field: 'note', label: 'Note', width: 260 },
    { field: 'is_active', label: 'Active', type: 'bool', width: 50 },
  ];
  const saveBundle = async (row: Row, field: string, value: any) => {
    try {
      await api('put', `/bundles/warehouse/${row.bundle_id}`, { [field]: value });
      bundles.setData((rs) => rs.map((r) => (r.bundle_id === row.bundle_id ? { ...r, [field]: value } : r)));
      notify('Saved', true);
    } catch (e) { notify(errMsg(e)); }
  };
  const resCols: Col[] = [
    { field: 'code', label: 'Code', type: 'readonly', width: 55 },
    { field: 'rank', label: 'Order', type: 'number', width: 60 },
    { field: 'name', label: 'Measure', width: 120 },
    { field: 'counted_in', label: 'Counted in', width: 110 },
    { field: 'per_cft', label: 'CFT each', type: 'number', width: 80, tip: 'Size in CFT (e.g. a pallet), to compare rates' },
    { field: 'uses_temperature', label: 'Uses temperature', type: 'bool', width: 70 },
    { field: 'durations', label: 'Can be booked for', type: 'chips', options: dur, width: 220 },
    { field: 'note', label: 'Note', width: 200 },
    { field: 'is_active', label: 'Active', type: 'bool', width: 50 },
  ];
  const addonCols: Col[] = [
    { field: 'code', label: 'Code', type: 'readonly', width: 55 },
    { field: 'name', label: 'Add-on', width: 220 },
    { field: 'unit', label: 'Unit', width: 120, placeholder: 'at actuals' },
    { field: 'pricing_type', label: 'Pricing', type: 'select', options: PRICING, width: 150 },
    { field: 'own_line', label: 'Own line', type: 'bool', width: 60 },
    { field: 'needs_contract', label: 'Needs a contract', type: 'bool', width: 70 },
    { field: 'only_duration', label: 'Only with', type: 'select', options: dur, blank: 'Any', width: 110 },
    { field: 'is_common', label: 'Common', type: 'bool', width: 60, tip: 'Shared with transport (same code): per pallet / box here' },
    { field: 'note', label: 'Note', width: 220 },
    { field: 'is_active', label: 'Active', type: 'bool', width: 50 },
  ];
  const err = [opts, bundles, res, addons, lookups].map((x) => x.error).find(Boolean);

  return (
    <>
      {err && <Alert severity="error" sx={{ mb: 2 }}>{err}</Alert>}
      <Section title={`Storage bundles (${bundles.data.filter((b) => b.is_active).length})`} hint={<>A storage bundle is named
        <b> WH-Duration-Measure-Temperature</b>: <b>M</b>onth / <b>W</b>eek / <b>D</b>ay, the measure (CFT, Sq Ft, Pallet) and <b>F</b>rozen /
        <b> C</b>hilled / <b>A</b>mbient, e.g. <b>WH-M-CFT-F</b> = frozen storage per CFT per month. Month books a capacity in advance (contract);
        use above it is an Overage line. The temperature must match exactly (no upgrades). Fixed once created.</>}>
        <EditTable cols={bundleCols} rows={bundles.data} rowKey="bundle_id" onSave={saveBundle} dim={(r) => !r.is_active} />
        <BundleMaker parts={[['duration', 'Duration', dur], ['resource', 'Measure', meas], ['temperature', 'Temperature', temps]]}
          code={(v) => `WH-${nameOf(dur, v.duration)[0]}-${nameOf(meas, v.resource).replace(/[^A-Za-z]/g, '')}-${temperatureLetter(o, v.temperature)}`}
          dupOf={(v) => (bundles.data.find((b) => ['duration', 'resource', 'temperature'].every((f) => b.components[f] === v[f])) || {}).code || null}
          onCreate={async (v) => {
            try { const r = await api<Row>('post', '/bundles/warehouse', v); notify(`Created ${r.code}`, true); reloadAll(); } catch (e) { notify(errMsg(e)); }
          }} />
      </Section>

      <Section title="Measures" hint="What storage is counted in. Storage capacity per warehouse is entered on City Rates & Capacity.">
        <EditTable cols={resCols} rows={res.data} rowKey="resource_id" onSave={tableSaver('warehouse_resources', 'resource_id', res.setData, notify)}
          dim={(r) => !r.is_active} />
        <AddRow cols={[{ field: 'name', label: 'Measure', width: 140 }, { field: 'counted_in', label: 'Counted in', width: 120 }]}
          required={['name']} label="+ Add a measure"
          onAdd={async (v) => { try { await api('post', '/t/warehouse_resources', { ...v, durations: ['P1'] }); notify('Added', true); reloadAll(); } catch (e) { notify(errMsg(e)); throw e; } }} />
      </Section>

      <Section title="Components" hint="Temperatures are shared with transport (edit them on the Transport tab).">
        <Stack direction="row" sx={{ flexWrap: 'wrap', gap: 3 }}>
          <LookupCard title="Duration" kind="duration" applies="WH" lookups={lookups.data} setLookups={lookups.setData} reload={reloadAll} notify={notify} />
        </Stack>
      </Section>

      <Section title="Add-ons" hint={<>Inventory management and handling are add-ons billed as their own lines. <b>Common</b> add-ons keep the
        transport code and are priced per pallet or per box here.</>}>
        <EditTable cols={addonCols} rows={addons.data} rowKey="addon_id" onSave={tableSaver('warehouse_addons', 'addon_id', addons.setData, notify)}
          dim={(r) => !r.is_active} />
        <AddRow cols={[{ field: 'name', label: 'Add-on', width: 220 }, { field: 'unit', label: 'Unit', width: 120 },
          { field: 'is_common', label: 'Common', type: 'bool', width: 100 }]} required={['name']} label="+ Add an add-on"
          onAdd={async (v) => { try { await api('post', '/t/warehouse_addons', v); notify('Added', true); addons.reload(); opts.reload(); } catch (e) { notify(errMsg(e)); throw e; } }} />
      </Section>
      {notice}
    </>
  );
};

export default WarehouseTab;
