"""
Replay from date: rewind the local DB to a date D and bring live's orders from D onward
back in as fresh practice orders.

Steps (one transaction; dry_run rolls everything back and just reports the numbers):
 1. Master data (cities, warehouses, vehicles, products, stores; brands are CoLo's own) is upserted from
    live, so every store/product a replayed order needs exists locally. Nothing is deleted
    and local-only columns are kept.
 2. Stock is rewound to D: every inventoryjournal movement dated >= D is reversed in
    inventories (inward taken back off the destination, outward put back on the origin),
    then those journal rows are deleted. orderjournal rows dated >= D are deleted too.
 3. Transactions from D onward are removed: secondary orders booked >= D, primary orders
    booked >= D, warehouse orders dated >= D or linked to a removed order, their details
    and attachments, and trips dated >= D that nothing remaining still uses (plus their
    rows in the local-only trip_assignments table).
 4. Live's secondary orders booked D..to_date come back as 'Accepted' (booked, as when first entered on
    live) with no trip, no vehicle and actual_qty 0; live's primary orders booked D..to_date
    also come back as 'Accepted', with no trip, no vehicle, no actual date and no
    actual_qty. Their attachments (invoices) come along.

Choosing D after the last local order gives a pure incremental top-up (step 3 removes
nothing). Local-only tables other than trip_assignments are never touched.
"""
from datetime import date, timedelta

import psycopg2.extras
from services import statuses, master_etl, colo_trips
from psycopg2 import sql

from services import total_sync
from services.total_sync import SCHEMA

MASTER_TABLES = ['cities', 'warehouses', 'vehicles', 'products', 'stores']   # brands are CoLo's own (total_sync.LOCAL_OWNED_TABLES)

_NORM_BATCH = "CASE WHEN COALESCE({c}, '') IN ('', 'NO-BATCH') THEN 'NO-BATCH' ELSE {c} END"


def _q(name):
    return sql.SQL('{}.{}').format(sql.Identifier(SCHEMA), sql.Identifier(name))


def _rewind_stock(lc, d_from):
    jb = sql.SQL(_NORM_BATCH.format(c='batch_code'))
    lc.execute(sql.SQL("""
        CREATE TEMP TABLE _stock_delta ON COMMIT DROP AS
        SELECT wh, product_id, b, SUM(delta) AS delta, COUNT(*) AS n FROM (
            SELECT destination_wh_id AS wh, product_id, {jb} AS b, -COALESCE(inward_quantity, 0) AS delta
            FROM {j} WHERE date_time >= %(d)s AND COALESCE(inward_quantity, 0) <> 0
            UNION ALL
            SELECT origin_wh_id, product_id, {jb}, COALESCE(outward_quantity, 0)
            FROM {j} WHERE date_time >= %(d)s AND COALESCE(outward_quantity, 0) <> 0
        ) m GROUP BY 1, 2, 3""").format(jb=jb, j=_q('inventoryjournal')), {'d': d_from})

    ib = sql.SQL(_NORM_BATCH.format(c='i.batch_code'))
    lc.execute(sql.SQL("""
        UPDATE {inv} i SET quantity_available = COALESCE(i.quantity_available, 0) + s.delta
        FROM _stock_delta s
        WHERE i.warehouse_id = s.wh AND i.product_id = s.product_id AND {ib} = s.b""").format(
        inv=_q('inventories'), ib=ib))
    updated = lc.rowcount
    lc.execute(sql.SQL("""
        SELECT COUNT(*), COALESCE(SUM(n), 0) FROM _stock_delta s WHERE NOT EXISTS (
          SELECT 1 FROM {inv} i WHERE i.warehouse_id = s.wh AND i.product_id = s.product_id AND {ib} = s.b)""").format(
        inv=_q('inventories'), ib=ib))
    unmatched_keys, unmatched_rows = lc.fetchone()
    lc.execute(sql.SQL("""
        SELECT COUNT(*) FROM {inv} i JOIN _stock_delta s
          ON i.warehouse_id = s.wh AND i.product_id = s.product_id AND {ib} = s.b
        WHERE i.quantity_available < 0""").format(inv=_q('inventories'), ib=ib))
    negative = lc.fetchone()[0]

    lc.execute(sql.SQL('DELETE FROM {} WHERE date_time >= %s').format(_q('inventoryjournal')), (d_from,))
    journal_deleted = lc.rowcount
    lc.execute(sql.SQL('DELETE FROM {} WHERE date_time >= %s').format(_q('orderjournal')), (d_from,))
    orderjournal_deleted = lc.rowcount
    return {
        'inventory_records_adjusted': updated,
        'unmatched_stock_keys': int(unmatched_keys),
        'unmatched_journal_rows': int(unmatched_rows),
        'inventory_records_negative_after_rewind': negative,
        'inventoryjournal_rows_reversed': journal_deleted,
        'orderjournal_rows_removed': orderjournal_deleted,
    }


def _remove_from_date(lc, d_from):
    out = {}
    lc.execute(sql.SQL("""CREATE TEMP TABLE _so ON COMMIT DROP AS
        SELECT order_no FROM {} WHERE booking_date >= %s""").format(_q('secondaryorders')), (d_from,))
    lc.execute(sql.SQL("""CREATE TEMP TABLE _po ON COMMIT DROP AS
        SELECT primary_order_id FROM {} WHERE primary_order_booking_date >= %s""").format(
        _q('primaryorders')), (d_from,))
    lc.execute(sql.SQL("""CREATE TEMP TABLE _wo ON COMMIT DROP AS
        SELECT wh_order_id FROM {} WHERE wh_current_date >= %s
           OR linked_secondary_order_id IN (SELECT order_no FROM _so)
           OR linked_primary_order_id IN (SELECT primary_order_id FROM _po)""").format(
        _q('warehouseorders')), (d_from,))

    # Order journal entries of the orders being removed, whatever their date (practice entries
    # are stamped in UTC, so a local morning can carry the previous day's date)
    lc.execute(sql.SQL("""DELETE FROM {} WHERE
                            (ordertype = 'Secondary' AND order_no IN (SELECT order_no FROM _so))
                         OR (ordertype = 'Primary' AND order_no IN (SELECT primary_order_id FROM _po))""").format(
        _q('orderjournal')))
    out['orderjournal (of removed orders)'] = lc.rowcount

    steps = [
        ('warehouseattachmentmaps', 'wh_order_id IN (SELECT wh_order_id FROM _wo)'),
        ('warehouseorderdetails', 'wh_order_id IN (SELECT wh_order_id FROM _wo)'),
        ('warehouseorders', 'wh_order_id IN (SELECT wh_order_id FROM _wo)'),
        ('secondaryattachmentmaps', 'secondary_order_no IN (SELECT order_no FROM _so)'),
        ('secondaryorderdetails', 'order_no IN (SELECT order_no FROM _so)'),
        ('secondaryorders', 'order_no IN (SELECT order_no FROM _so)'),
        ('primaryattachmentmaps', 'primary_order_id IN (SELECT primary_order_id FROM _po)'),
        ('primaryorderdetails', 'primary_order_id IN (SELECT primary_order_id FROM _po)'),
        ('primaryorders', 'primary_order_id IN (SELECT primary_order_id FROM _po)'),
    ]
    for table, where in steps:
        lc.execute(sql.SQL('DELETE FROM {} WHERE ' + where).format(_q(table)))
        out[table] = lc.rowcount

    # trips from D onward that nothing remaining refers to
    lc.execute(sql.SQL("""CREATE TEMP TABLE _tr ON COMMIT DROP AS
        SELECT t.trip_id FROM {trips} t WHERE t.trip_date >= %s
          AND NOT EXISTS (SELECT 1 FROM {so} s WHERE s.trip_assigned = t.trip_id)
          AND NOT EXISTS (SELECT 1 FROM {po} p WHERE p.trip_assigned = t.trip_id)
          AND NOT EXISTS (SELECT 1 FROM {wo} w WHERE w.trip_id = t.trip_id)""").format(
        trips=_q('trips'), so=_q('secondaryorders'), po=_q('primaryorders'), wo=_q('warehouseorders')),
        (d_from,))
    lc.execute(sql.SQL('DELETE FROM {} WHERE trip_id IN (SELECT trip_id FROM _tr)').format(
        _q('trip_assignments')))
    out['trip_assignments (local-only)'] = lc.rowcount
    lc.execute(sql.SQL('DELETE FROM {} WHERE trip_id IN (SELECT trip_id FROM _tr)').format(_q('trips')))
    out['trips'] = lc.rowcount
    lc.execute(sql.SQL('SELECT COUNT(*) FROM {} WHERE trip_date >= %s').format(_q('trips')), (d_from,))
    out['trips kept (still used by earlier orders)'] = lc.fetchone()[0]
    return out


def _copy_rows(lc, live_conn, table, where, params, overrides):
    """Copy rows from live matching `where` into local (common columns), applying overrides."""
    rc = live_conn.cursor()
    plan = total_sync._table_plan(lc, rc, table)
    cols = plan['common']
    for col in overrides:
        if col not in cols:
            raise RuntimeError(f'{table}.{col} missing on live or local')
    col_list = sql.SQL(', ').join(sql.Identifier(c) for c in cols)
    rc.execute(sql.SQL('SELECT {} FROM {} WHERE ' + where).format(col_list, _q(table)), params)
    rows = rc.fetchall()
    idx = {c: i for i, c in enumerate(cols)}
    if overrides:
        fixed = []
        for r in rows:
            r = list(r)
            for col, val in overrides.items():
                r[idx[col]] = val
            fixed.append(tuple(r))
        rows = fixed
    rows = master_etl.map_rows(table, cols, rows)   # live ids taken by CoLo's own rows -> CoLo ids
    inserted = 0
    if rows:
        conflict = (sql.SQL('ON CONFLICT ({}) DO NOTHING').format(sql.Identifier(plan['pk']))
                    if plan['pk'] else sql.SQL(''))
        stmt = sql.SQL('INSERT INTO {} ({}) VALUES %s {}').format(_q(table), col_list, conflict)
        before = _count(lc, table)
        psycopg2.extras.execute_values(lc, stmt.as_string(lc), rows, page_size=1000)
        inserted = _count(lc, table) - before
    return {'from_live': len(rows), 'inserted': inserted, 'skipped_existing': len(rows) - inserted}


def _count(lc, table):
    lc.execute(sql.SQL('SELECT COUNT(*) FROM {}').format(_q(table)))
    return lc.fetchone()[0]


def _replay(lc, live_conn, d_from, d_to):
    end = d_to + timedelta(days=1)
    p = {'f': d_from, 'e': end}
    so_where = 'booking_date >= %(f)s AND booking_date < %(e)s'
    po_where = 'primary_order_booking_date >= %(f)s AND primary_order_booking_date < %(e)s'
    out = {}
    out['secondaryorders'] = _copy_rows(lc, live_conn, 'secondaryorders', so_where, p, {
        'order_status': 'Accepted', 'trip_assigned': None, 'trip_number': None, 'vehicle_id': None})
    out['secondaryorderdetails'] = _copy_rows(lc, live_conn, 'secondaryorderdetails',
        f'order_no IN (SELECT order_no FROM {SCHEMA}.secondaryorders WHERE {so_where})', p,
        {'actual_qty': 0})
    out['secondaryattachmentmaps'] = _copy_rows(lc, live_conn, 'secondaryattachmentmaps',
        f'secondary_order_no IN (SELECT order_no FROM {SCHEMA}.secondaryorders WHERE {so_where})', p, {})
    out['primaryorders'] = _copy_rows(lc, live_conn, 'primaryorders', po_where, p, {
        'primary_order_status': 'Accepted', 'primary_order_actual_date': None,
        'trip_assigned': None, 'vehicle_id': None})
    out['primaryorderdetails'] = _copy_rows(lc, live_conn, 'primaryorderdetails',
        f'primary_order_id IN (SELECT primary_order_id FROM {SCHEMA}.primaryorders WHERE {po_where})', p,
        {'actual_qty': None})
    out['primaryattachmentmaps'] = _copy_rows(lc, live_conn, 'primaryattachmentmaps',
        f'primary_order_id IN (SELECT primary_order_id FROM {SCHEMA}.primaryorders WHERE {po_where})', p, {})
    # Order journal: only the "booked" entry of each replayed order (the rest is for you to practise)
    out['orderjournal (booked entries)'] = _copy_rows(lc, live_conn, 'orderjournal', f"""
        description_text LIKE '%% booked from %%' AND (
           (ordertype = 'Secondary' AND order_no IN (SELECT order_no FROM {SCHEMA}.secondaryorders WHERE {so_where}))
        OR (ordertype = 'Primary' AND order_no IN (SELECT primary_order_id FROM {SCHEMA}.primaryorders WHERE {po_where})))""",
        p, {})
    return out


def run(local_conn, live_conn, d_from: date, d_to: date, dry_run=True, log=print):
    colo_trips.check_sync_date(d_from)          # never before 1 Dec 2026
    if d_from > d_to:
        raise ValueError('from_date must be on or before to_date')
    lc = local_conn.cursor()
    try:
        lc.execute('SET LOCAL statement_timeout = 0')
        master_etl.begin(lc, live_conn, log)   # CoLo ids for live rows colliding with CoLo's own
        masters = []
        for t in MASTER_TABLES:
            plan = total_sync._table_plan(lc, live_conn.cursor(), t)
            before = _count(lc, t)
            n, _ = total_sync._sync_table(lc, live_conn, t, plan, log, delete_missing=False)
            masters.append({'table': t, 'from_live': n, 'added': _count(lc, t) - before})
        stock = _rewind_stock(lc, d_from)
        removed = _remove_from_date(lc, d_from)
        replayed = _replay(lc, live_conn, d_from, d_to)
        lc.execute(sql.SQL("""SELECT COUNT(*) FROM {so} s JOIN {t} t ON t.trip_id = s.trip_assigned
                               WHERE s.booking_date < %s AND t.trip_date >= %s""").format(
            so=_q('secondaryorders'), t=_q('colo_trips')), (d_from, d_from))
        earlier_on_later_trips = lc.fetchone()[0]
        total_sync._bump_sequences(lc, log)
        orphans = total_sync._orphan_report(lc)
        result = {
            'from_date': d_from.isoformat(), 'to_date': d_to.isoformat(), 'dry_run': dry_run,
            'masters': masters, 'stock_rewind': stock, 'removed': removed, 'replayed': replayed,
            'earlier_orders_on_kept_trips': earlier_on_later_trips,
            'orphan_references': orphans,
        }
        result['master_etl'] = master_etl.run(lc, log)   # CoLo's corrections to live's master data
        result['trips'] = colo_trips.load_live_trips(lc, d_from)   # unused trips from D go; live's earlier trips stay (040)
        result['status_refresh'] = statuses.refresh_from_text(lc)   # numeric statuses from live's text
        if dry_run:
            local_conn.rollback()
        else:
            local_conn.commit()
        return result
    except Exception:
        local_conn.rollback()
        raise
    finally:
        live_conn.rollback()
