"""
Master-data ETL: CoLo's own corrections to the master data that Sync from Live brings in.

Live's master data (cities, warehouses, vehicles, products, stores; brands are no longer synced) is upserted by every
Catch-up / Replay, so a fix made directly in CoLo would be undone by the next sync. Each fix is
written here once, as a transform, and the syncs run them all at the end of their transaction
(after live's orders are copied in, so those are transformed too). A dry run reports what the
transforms would change.

Rules for a transform:
 * idempotent: running it again on transformed data changes nothing (returns zero counts);
 * guarded: it checks that the rows still look as expected (e.g. the city's name) and skips
   with a note otherwise, so an id that live reuses for something else is never touched;
 * returns {'<table.column>': rows changed, ...} plus an optional 'note'.

Ids of rows created in CoLo (ID_MAPS): CoLo's own master rows (colo_created) keep their ids and new ones continue from the
table's highest id. Before a sync writes anything, begin() gives every live row whose id is taken by one of ours the next free
id (remembered in inventory.etl_id_map); the copy functions call map_rows() so that row and every live row pointing at it
(orders, products, stock ...) use the CoLo id. Rows flagged colo_created are never deleted as "missing on live".

Run on its own (e.g. after adding a transform): `python -X utf8 tools/master_etl.py [--apply]`.
"""
from psycopg2 import sql

SCHEMA = 'inventory'

# city_id columns without a foreign key to cities (local-only or untyped) that also need remapping
_CITY_COLUMNS_WITHOUT_FK = [('appusers', 'city_id')]


def _city_name(cur, city_id):
    cur.execute(f'SELECT city_name FROM {SCHEMA}.cities WHERE city_id = %s', (city_id,))
    r = cur.fetchone()
    return r[0] if r else None


def _city_columns(cur):
    """Every (table, column) holding a city id: the foreign keys to cities plus the known others."""
    cur.execute("""
        SELECT cl.relname, a.attname
          FROM pg_constraint c
          JOIN pg_class cl ON cl.oid = c.conrelid
          JOIN pg_namespace n ON n.oid = cl.relnamespace
          JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY (c.conkey)
         WHERE c.contype = 'f' AND c.confrelid = %s::regclass AND n.nspname = %s""",
                (f'{SCHEMA}.cities', SCHEMA))
    cols = {(t, c) for t, c in cur.fetchall()}
    for t, c in _CITY_COLUMNS_WITHOUT_FK:
        cur.execute("""SELECT 1 FROM information_schema.columns
                        WHERE table_schema = %s AND table_name = %s AND column_name = %s""", (SCHEMA, t, c))
        if cur.fetchone():
            cols.add((t, c))
    return sorted(cols)


def merge_city(cur, from_id, from_name, into_id, into_name):
    """Point everything at city `from_id` to `into_id`, then delete `from_id`."""
    out = {}
    name = _city_name(cur, from_id)
    if name is None:
        return {'note': f'city {from_id} not present'}
    if name != from_name:
        return {'note': f'skipped: city {from_id} is now "{name}", expected "{from_name}"'}
    if _city_name(cur, into_id) != into_name:
        return {'note': f'skipped: city {into_id} is not "{into_name}"'}
    for t, c in _city_columns(cur):
        cur.execute(sql.SQL('UPDATE {}.{} SET {} = %s WHERE {} = %s').format(
            sql.Identifier(SCHEMA), sql.Identifier(t), sql.Identifier(c), sql.Identifier(c)), (into_id, from_id))
        if cur.rowcount:
            out[f'{t}.{c}'] = cur.rowcount
    cur.execute(f'DELETE FROM {SCHEMA}.cities WHERE city_id = %s', (from_id,))
    out['cities (deleted)'] = cur.rowcount
    return out


def set_warehouse_city(cur, warehouse_id, warehouse_name, city_id):
    cur.execute(f'SELECT warehouse_name, warehouse_parent_city_id FROM {SCHEMA}.warehouses WHERE warehouse_id = %s',
                (warehouse_id,))
    r = cur.fetchone()
    if not r:
        return {'note': f'warehouse {warehouse_id} not present'}
    if r[0] != warehouse_name:
        return {'note': f'skipped: warehouse {warehouse_id} is now "{r[0]}", expected "{warehouse_name}"'}
    if r[1] == city_id:
        return {}
    cur.execute(f'UPDATE {SCHEMA}.warehouses SET warehouse_parent_city_id = %s WHERE warehouse_id = %s',
                (city_id, warehouse_id))
    return {'warehouses.warehouse_parent_city_id': cur.rowcount}


# ---- ids: live rows whose id is taken by a row created in CoLo
ID_MAPS = {'cities': {'pk': 'city_id', 'name': 'city_name'},           # entity table -> primary key, name column
           'brands': {'pk': 'brand_id', 'name': 'brand_name'},
           'warehouses': {'pk': 'warehouse_id', 'name': 'warehouse_name'},
           'stores': {'pk': 'store_id', 'name': 'store_name'}}     # = locations (027): warehouses added as CoLo rows

_mapper = {}          # set by begin(): {(table, column): {live_id: colo_id}}
_new_maps = []        # mappings begin() added in this run (for the report)


def _fk_columns(cur, table):
    table = {'brands': 'parties'}.get(table, table)     # brands is a view over parties since 037: the foreign keys point at parties
    cur.execute("""SELECT cl.relname, a.attname FROM pg_constraint c
                     JOIN pg_class cl ON cl.oid = c.conrelid JOIN pg_namespace n ON n.oid = cl.relnamespace
                     JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY (c.conkey)
                    WHERE c.contype = 'f' AND c.confrelid = %s::regclass AND n.nspname = %s""", (f'{SCHEMA}.{table}', SCHEMA))
    return cur.fetchall()


def begin(lc, live_conn, log=print):
    """Call at the start of a sync, inside its transaction: allocate CoLo ids for live rows that collide with CoLo's own."""
    global _mapper, _new_maps
    _mapper, _new_maps = {}, []
    rc = live_conn.cursor()
    for table, m in ID_MAPS.items():
        pk, name = m['pk'], m['name']
        lc.execute(f'SELECT live_id, colo_id FROM {SCHEMA}.etl_id_map WHERE entity = %s', (table,))
        known = dict(lc.fetchall())
        # ids in CoLo that are not live's own row with that id: our rows, and the targets of earlier mappings
        lc.execute(f'SELECT {pk} FROM {SCHEMA}.{table} WHERE colo_created')
        taken = {r[0] for r in lc.fetchall()} | {c for l, c in known.items() if l != c}
        rc.execute(f'SELECT {pk}, {name} FROM {SCHEMA}.{table} ORDER BY {pk}')
        lc.execute(f'SELECT COALESCE(MAX({pk}), 0) FROM {SCHEMA}.{table}')
        top = max([lc.fetchone()[0]] + list(known.values()))
        for live_id, live_name in rc.fetchall():
            if live_id in known or live_id not in taken:
                continue
            top += 1
            known[live_id] = top
            lc.execute(f'INSERT INTO {SCHEMA}.etl_id_map (entity, live_id, colo_id, live_name) VALUES (%s, %s, %s, %s)',
                       (table, live_id, top, live_name))
            _new_maps.append({'entity': table, 'live_id': live_id, 'colo_id': top, 'live_name': live_name})
            log(f'🔧 {table}: live {live_id} "{live_name}" collides with a CoLo row -> CoLo id {top}')
        mapping = {l: c for l, c in known.items() if l != c}
        if mapping:
            _mapper[(table, pk)] = mapping
            for t, col in _fk_columns(lc, table):
                _mapper[(t, col)] = mapping
    return _new_maps


def map_rows(table, cols, rows):
    """Rows read from live -> rows with CoLo ids (pass-through when nothing is mapped)."""
    idx = [(i, _mapper[(table, c)]) for i, c in enumerate(cols) if (table, c) in _mapper]
    if not idx:
        return rows
    out = []
    for r in rows:
        r = list(r)
        for i, m in idx:
            if r[i] in m:
                r[i] = m[r[i]]
        out.append(tuple(r))
    return out


def deactivate(cur, table, pk, names):
    """Mark rows inactive ({id: expected name}); local `active` column, so live never sets it back, but kept as a rule."""
    out, notes = 0, []
    for i, name in names.items():
        cur.execute(f'SELECT {ID_MAPS[table]["name"]}, active FROM {SCHEMA}.{table} WHERE {pk} = %s', (i,))
        r = cur.fetchone()
        if not r:
            continue
        if r[0] != name:
            notes.append(f'{i} is now "{r[0]}"')
            continue
        if r[1] is not False:
            cur.execute(f'UPDATE {SCHEMA}.{table} SET active = false WHERE {pk} = %s', (i,))
            out += 1
    res = {f'{table}.active': out} if out else {}
    if notes:
        res['note'] = 'skipped: ' + '; '.join(notes)
    return res


# A customer (partner) warehouse is needed only when Cologic picked up from it into our warehouses (a primary order from it)
# or did an intercity delivery for it (intercity bookings: to come). Live creates one per brand per city; the idle ones are kept
# but inactive. Warehouses added in CoLo are left alone (Active is set by hand there). Inactive brands' warehouses are inactive.
CUSTOMER_WAREHOUSE_USED = f"""EXISTS (SELECT 1 FROM {SCHEMA}.primaryorders p WHERE p.origin_wh_id = w.warehouse_id)"""


def customer_warehouses_active_when_used(cur):
    want = f"({CUSTOMER_WAREHOUSE_USED} AND COALESCE(b.active, true))"
    cur.execute(f"""UPDATE {SCHEMA}.warehouses w SET active = {want}
                      FROM {SCHEMA}.warehouses x LEFT JOIN {SCHEMA}.brands b ON b.brand_id = x.brand_id
                     WHERE x.warehouse_id = w.warehouse_id AND w.wh_type = 'partner' AND NOT w.colo_created
                       AND w.active IS DISTINCT FROM {want}
                 RETURNING w.active""")
    flips = [r[0] for r in cur.fetchall()]
    return {'warehouses made active': flips.count(True), 'warehouses made inactive': flips.count(False)}


def trim_names(cur, table, pk, name):
    cur.execute(f"UPDATE {SCHEMA}.{table} SET {name} = btrim({name}, E' \t\r\n') "
                f"WHERE {name} <> btrim({name}, E' \t\r\n')")
    return {f'{table}.{name}': cur.rowcount}


def new_live_vehicles(cur):
    cur.execute(f"""UPDATE {SCHEMA}.vehicles SET vehicle_name = vehicleid, use_type = COALESCE(use_type, 'pool')
                     WHERE vehicle_name IS NULL RETURNING vehicleid""")
    new = [r[0] for r in cur.fetchall()]
    return {'new vehicle IDs from live': len(new), **({'note': 'new: ' + ', '.join(new)} if new else {})}


def operating_warehouses(cur):
    """Trips, vehicles and planning rules belong to a Cologic warehouse (the city comes from it). Fills the local
    columns where empty and makes city text follow city ids (live still sends the old 'MumbaiB2B' text)."""
    S = SCHEMA
    out = {}
    cur.execute(f"""UPDATE {S}.secondaryorders s SET order_city = c.city_name FROM {S}.cities c
                     WHERE c.city_id = s.order_city_id AND s.order_city IS DISTINCT FROM c.city_name""")
    out['order city text fixed'] = cur.rowcount
    cur.execute(f"""UPDATE {S}.vehicles v SET city = c.city_name FROM {S}.cities c
                     WHERE c.city_id = v.city_id AND v.city IS DISTINCT FROM c.city_name""")
    out['vehicle city text fixed'] = cur.rowcount
    # a trip leaves from the warehouse most of its orders ship from
    cur.execute(f"""UPDATE {S}.colo_trips t SET warehouse_id = x.wh FROM (
                       SELECT DISTINCT ON (trip_assigned) trip_assigned AS trip_id, origin_warehouse_id AS wh
                         FROM {S}.secondaryorders WHERE trip_assigned IS NOT NULL AND origin_warehouse_id IS NOT NULL
                        GROUP BY trip_assigned, origin_warehouse_id ORDER BY trip_assigned, count(*) DESC, origin_warehouse_id) x
                     WHERE t.trip_id = x.trip_id AND t.warehouse_id IS NULL""")
    out['trips given a warehouse (from orders)'] = cur.rowcount
    # a vehicle works from the warehouse of most of its trips, else its city's main warehouse (where that city's orders ship from)
    cur.execute(f"""UPDATE {S}.vehicles v SET home_warehouse_id = x.wh FROM (
                       SELECT DISTINCT ON (trip_vehicle_id) trip_vehicle_id AS vid, warehouse_id AS wh FROM {S}.colo_trips
                        WHERE warehouse_id IS NOT NULL AND trip_vehicle_id IS NOT NULL GROUP BY trip_vehicle_id, warehouse_id
                        ORDER BY trip_vehicle_id, count(*) DESC, warehouse_id) x
                     WHERE v.vehicleid = x.vid AND v.home_warehouse_id IS NULL""")
    n = cur.rowcount
    city_main = f"""(SELECT DISTINCT ON (order_city_id) order_city_id AS city_id, origin_warehouse_id AS wh FROM {S}.secondaryorders
                      WHERE origin_warehouse_id IS NOT NULL GROUP BY order_city_id, origin_warehouse_id
                      ORDER BY order_city_id, count(*) DESC, origin_warehouse_id)"""
    cur.execute(f"""UPDATE {S}.vehicles v SET home_warehouse_id = m.wh FROM {city_main} m
                     WHERE m.city_id = v.city_id AND v.home_warehouse_id IS NULL""")
    out['vehicles given a home warehouse'] = n + cur.rowcount
    cur.execute(f"""UPDATE {S}.colo_trips t SET warehouse_id = v.home_warehouse_id FROM {S}.vehicles v
                     WHERE v.vehicleid = t.trip_vehicle_id AND t.warehouse_id IS NULL AND v.home_warehouse_id IS NOT NULL""")
    out['trips given a warehouse (from vehicle)'] = cur.rowcount
    cur.execute(f"""UPDATE {S}.planning_rules r SET warehouse_id = m.wh FROM {city_main} m JOIN {S}.cities c ON c.city_id = m.city_id
                     WHERE r.warehouse_id IS NULL AND r.city = c.city_name""")
    out['planning rules given a warehouse'] = cur.rowcount
    return out


def warehouses_as_locations(cur):
    """Locations (inventory.stores, 027): every Cologic (own) and customer (partner) warehouse is also a location, kept in
    step with the warehouse (name, address, city, coordinates, customer, active)."""
    S = SCHEMA
    cur.execute(f"""INSERT INTO {S}.stores (store_id, store_name, address, city_id, latitude, longitude, location_type_id,
                                            warehouse_id, brand_id, active, colo_created)
                    SELECT (SELECT COALESCE(MAX(store_id), 0) FROM {S}.stores) + row_number() OVER (ORDER BY w.warehouse_id),
                           w.warehouse_name, w.address, w.warehouse_parent_city_id, w.latitude, w.longitude,
                           CASE w.wh_type WHEN 'own' THEN 1 ELSE 2 END, w.warehouse_id, w.brand_id, COALESCE(w.active, true), true
                      FROM {S}.warehouses w
                     WHERE w.wh_type IN ('own', 'partner')
                       AND NOT EXISTS (SELECT 1 FROM {S}.stores s WHERE s.warehouse_id = w.warehouse_id)""")
    added = cur.rowcount
    cur.execute(f"""UPDATE {S}.stores s SET store_name = w.warehouse_name, address = COALESCE(w.address, s.address),
                           city_id = w.warehouse_parent_city_id, latitude = COALESCE(w.latitude, s.latitude),
                           longitude = COALESCE(w.longitude, s.longitude), brand_id = w.brand_id,
                           active = COALESCE(w.active, true), location_type_id = CASE w.wh_type WHEN 'own' THEN 1 ELSE 2 END
                      FROM {S}.warehouses w
                     WHERE s.warehouse_id = w.warehouse_id AND w.wh_type IN ('own', 'partner')
                       AND (s.store_name, s.address, s.city_id, s.latitude, s.longitude, s.brand_id, s.active, s.location_type_id)
                           IS DISTINCT FROM (w.warehouse_name, COALESCE(w.address, s.address), w.warehouse_parent_city_id,
                                             COALESCE(w.latitude, s.latitude), COALESCE(w.longitude, s.longitude), w.brand_id,
                                             COALESCE(w.active, true), CASE w.wh_type WHEN 'own' THEN 1 ELSE 2 END)""")
    return {'warehouse locations added': added, 'warehouse locations updated': cur.rowcount}


# In order. Each: (code, what it does, function(cur) -> counts). Added one at a time with the user (2026-12-06 →).
TRANSFORMS = [
    ('ETL01', 'Remove city MumbaiB2B (6): everything on it moves to Mumbai (4)',
     lambda cur: merge_city(cur, 6, 'MumbaiB2B', 4, 'Mumbai')),
    ('ETL02', 'Warehouse 113 (Bhiwandi Warehouse) belongs to Mumbai (4)',
     lambda cur: set_warehouse_city(cur, 113, 'Bhiwandi Warehouse', 4)),
    ('ETL03', 'Cities, brands and warehouses created in CoLo keep their ids; a live row arriving on one gets the next free id',
     lambda cur: {f'{t} mapped (live -> CoLo)': len([m for m in _new_maps if m['entity'] == t]) for t in ID_MAPS}),
    ('ETL04', 'Test / dummy brands are inactive: 1 Papa Cream, 2 Amore, 4 cologic, 5 Maiyard, 13 Test Brand',
     lambda cur: deactivate(cur, 'brands', 'brand_id', {1: 'Papa Cream', 2: 'Amore', 4: 'cologic', 5: 'Maiyard', 13: 'Test Brand'})),
    ('ETL05', 'Customer warehouses from live are active only when used (a pickup into our warehouses; intercity deliveries to come)',
     customer_warehouses_active_when_used),
    ('ETL06', 'Warehouse names without leading / trailing spaces or line breaks (0 Inventory Adjustment Warehouse)',
     lambda cur: trim_names(cur, 'warehouses', 'warehouse_id', 'warehouse_name')),
    ('ETL07', 'Unused vehicle-type warehouses are inactive (291 duplicate of DEL-01; 6 that never held stock)',
     lambda cur: deactivate(cur, 'warehouses', 'warehouse_id', {
         291: 'del-01 (vehicle)', 9: 'PUN-01', 10: 'MUM-02', 20: 'MUM-PUN-01', 110: 'Hyd2', 21: 'JOYCO-MUM-1', 22: 'JOYCO-MUM-2'})),
    ('ETL08', 'New vehicle IDs from live are listed and named after their ID (pool) until set up on the Vehicles screen',
     new_live_vehicles),
    ('ETL09', 'Trips, vehicles and planning rules belong to a Cologic warehouse (city derived from it); city text follows city ids',
     operating_warehouses),
    ('ETL10', 'Cologic and customer warehouses are also locations (inventory.locations = stores, type 1 / 2), kept in step',
     warehouses_as_locations),
]


def run(cur, log=print):
    """Apply every transform on `cur` (inside the caller's transaction). Returns one entry per transform."""
    results = []
    for code, what, fn in TRANSFORMS:
        counts = {k: v for k, v in fn(cur).items() if v}
        note = counts.pop('note', None)
        results.append({'code': code, 'transform': what, 'changed': counts, 'rows': sum(counts.values()), 'note': note})
        log(f'🔧 {code} {what}: ' + (', '.join(f'{k} {v}' for k, v in counts.items()) or 'nothing to change')
            + (f' ({note})' if note else ''))
    return results
