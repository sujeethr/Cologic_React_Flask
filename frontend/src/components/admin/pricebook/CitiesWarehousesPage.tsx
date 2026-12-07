import React from 'react';
import { Alert } from '@mui/material';
import { AddRow, api, Col, EditTable, errMsg, PageTitle, Row, Section, tableSaver, useLoad, useNotice } from './kit';

/** Form tab 1 · Cities and Cologic's own warehouses. Customers' warehouses: Distribution – Warehouses; stores: Distribution – Stores. */
const CitiesWarehousesPage: React.FC = () => {
  const cities = useLoad<Row[]>('/t/cities', []);
  const whs = useLoad<Row[]>('/t/warehouses', []);
  const [notice, notify] = useNotice();
  const cityOpts = cities.data.map((c) => [c.city_id, c.city_name] as [number, string]);
  const count = (id: number) => whs.data.filter((w) => w.warehouse_parent_city_id === id).length;

  const cityCols: Col[] = [
    { field: 'city_id', label: 'ID', type: 'readonly', width: 50 },
    { field: 'city_name', label: 'City', width: 200 },
    { field: 'state', label: 'State', width: 160 },
    { field: 'country', label: 'Country', width: 120 },
    { field: 'warehouses', label: 'Own warehouses', render: (r) => count(r.city_id) || '—', width: 120 },
    { field: 'is_active', label: 'Active', type: 'bool', width: 60 },
  ];
  const whCols: Col[] = [
    { field: 'warehouse_id', label: 'ID', type: 'readonly', width: 50 },
    { field: 'warehouse_name', label: 'Warehouse', width: 200 },
    { field: 'warehouse_parent_city_id', label: 'City', type: 'select', options: cityOpts, width: 170 },
    { field: 'latitude', label: 'Latitude', type: 'number', width: 120 },
    { field: 'longitude', label: 'Longitude', type: 'number', width: 120 },
  ];
  const add = (table: string, reload: () => void) => async (v: Row) => {
    try {
      await api('post', `/t/${table}`, v);
      notify('Added', true);
      reload();
    } catch (e) {
      notify(errMsg(e));
      throw e;
    }
  };

  return (
    <>
      <PageTitle title="Cities & Warehouses" hint="Where Cologic operates. New ids continue from the highest in CoLo." />
      {(cities.error || whs.error) && <Alert severity="error" sx={{ mb: 2 }}>{cities.error || whs.error}</Alert>}
      <Section title="Cities" hint={<>A city's rates are set on <b>City Rates & Capacity</b>; an inactive city is hidden from new agreements and rates.</>}>
        <EditTable cols={cityCols} rows={cities.data} rowKey="city_id" onSave={tableSaver('cities', 'city_id', cities.setData, notify)}
          dim={(r) => !r.is_active} />
        <AddRow cols={[{ field: 'city_name', label: 'City', width: 200 }, { field: 'state', label: 'State', width: 160 }]}
          required={['city_name']} onAdd={add('cities', cities.reload)} label="+ Add a city" />
      </Section>
      <Section title="Warehouses" hint={<>Cologic's own warehouses: a city can have more than one (Mumbai: WH_Mum 01 and Bhiwandi, live's former
        "MumbaiB2B"). An agreement says which warehouse it is for; storage capacity is per warehouse. Customers' warehouses and vehicle
        stock locations are on <b>Distribution – Warehouses</b>.</>}>
        <EditTable cols={whCols} rows={whs.data} rowKey="warehouse_id" onSave={tableSaver('warehouses', 'warehouse_id', whs.setData, notify)} />
        <AddRow cols={[{ field: 'warehouse_name', label: 'Warehouse', width: 200, placeholder: 'WH_Xyz 01' },
          { field: 'warehouse_parent_city_id', label: 'City', type: 'select', options: cityOpts, width: 170 }]}
          required={['warehouse_name', 'warehouse_parent_city_id']} onAdd={add('warehouses', whs.reload)} label="+ Add a warehouse" />
      </Section>
      {notice}
    </>
  );
};

export default CitiesWarehousesPage;
