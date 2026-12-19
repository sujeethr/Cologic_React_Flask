"""
Catch up to live from date: make everything that happened from date D onward identical to
live's current state, without a full Total Sync. Local practice from D onward is discarded.

What counts as "from D onward" (taken from BOTH local and live, so local practice is
removed and live's real activity comes in):
 * secondary orders booked >= D, journaled >= D, or on a trip dated >= D
   (an order booked before D but delivered after D is included)
 * primary orders booked >= D, received >= D, journaled >= D, or on a trip dated >= D
 * trips dated >= D
 * warehouse orders dated >= D, linked to one of those orders, or on one of those trips
 * inventoryjournal / orderjournal rows dated >= D

Steps (one transaction, FK triggers off; dry_run rolls back and just reports):
 1. Master data (cities, warehouses, vehicles, products, stores) upserted from live (brands are CoLo's own).
 2. The in-scope local rows above are deleted (with their details and attachments, and the
    local-only trip_assignments rows of removed trips).
 3. Live's in-scope rows are copied in exactly as they are on live (statuses, trips,
    vehicles, quantities). Older trips that in-scope orders still point at are refreshed,
    keeping their locally assigned driver.
 4. Current-state tables (inventories, order_counter, city_trip_dates, tripplannigs) are
    mirrored from live, so stock equals live's stock.
Local-only tables are never touched (apart from trip_assignments of removed trips).
"""
from datetime import date

import psycopg2.extras
from services import statuses, master_etl, colo_trips
from psycopg2 import sql

from services import total_sync
from services.total_sync import SCHEMA

MASTER_TABLES = ['cities', 'warehouses', 'vehicles', 'products', 'stores']   # brands are CoLo's own (total_sync.LOCAL_OWNED_TABLES)
STATE_TABLES = ['inventories', 'order_counter', 'city_trip_dates', 'tripplannigs']


def _q(name):
    return sql.SQL('{}.{}').format(sql.Identifier(SCHEMA), sql.Identifier(name))


def _ids(cur, query, params):
    cur.execute(query.format(s=SCHEMA), params)
    return {r[0] for r in cur.fetchall() if r[0] is not None}


# Local trips: the one trips table (040; live's trips and the ones planned in CoLo) plus the local copy of live's trips.
LOCAL_TRIPS = """(SELECT trip_id, trip_date FROM {s}.colo_trips WHERE kind = 'distribution' AND source IN ('live', 'colo')
                  UNION SELECT trip_id, trip_date FROM {s}.trips)"""


def _scope_on(cur, d, local=False):
    """In-scope keys on one side (local or live)."""
    p = {'d': d}
    tt = LOCAL_TRIPS if local else '{s}.trips'
    trips = _ids(cur, 'SELECT trip_id FROM ' + tt + ' t WHERE trip_date >= %(d)s', p)
    so = _ids(cur, """
        SELECT order_no FROM {s}.secondaryorders WHERE booking_date >= %(d)s
           OR trip_assigned IN (SELECT trip_id FROM """ + tt + """ t WHERE trip_date >= %(d)s)
        UNION SELECT order_no FROM {s}.orderjournal WHERE date_time >= %(d)s AND ordertype = 'Secondary'
        """, p)
    po = _ids(cur, """
        SELECT primary_order_id FROM {s}.primaryorders WHERE primary_order_booking_date >= %(d)s
           OR primary_order_actual_date >= %(d)s
           OR trip_assigned IN (SELECT trip_id FROM """ + tt + """ t WHERE trip_date >= %(d)s)
        UNION SELECT order_no FROM {s}.orderjournal WHERE date_time >= %(d)s AND ordertype = 'Primary'
        """, p)
    return trips, so, po


def _wo_scope(cur, d, so, po, trips):
    return _ids(cur, """
        SELECT wh_order_id FROM {s}.warehouseorders WHERE wh_current_date >= %(d)s
           OR linked_secondary_order_id = ANY(%(so)s) OR linked_primary_order_id = ANY(%(po)s)
           OR trip_id = ANY(%(tr)s)""", {'d': d, 'so': list(so), 'po': list(po), 'tr': list(trips)})


def _delete(lc, table, col, keys):
    if not keys:
        return 0
    lc.execute(sql.SQL('DELETE FROM {} WHERE {} = ANY(%s)').format(_q(table), sql.Identifier(col)),
               (list(keys),))
    return lc.rowcount


def _copy(lc, live_conn, table, where, params):
    """Upsert live rows matching `where` into local (common columns; local-managed columns kept)."""
    rc = live_conn.cursor()
    plan = total_sync._table_plan(lc, rc, table)
    cols, pk = plan['common'], plan['pk']
    managed = total_sync.LOCAL_MANAGED_COLUMNS.get(table, set())
    col_list = sql.SQL(', ').join(sql.Identifier(c) for c in cols)
    rc.execute(sql.SQL('SELECT {} FROM {} WHERE ' + where).format(col_list, _q(table)), params)
    rows = rc.fetchall()
    if managed:
        mi = {i for i, c in enumerate(cols) if c in managed}
        rows = [tuple(None if i in mi else v for i, v in enumerate(r)) for r in rows]
    rows = master_etl.map_rows(table, cols, rows)   # live ids taken by CoLo's own rows -> CoLo ids
    if rows:
        upd = [c for c in cols if c != pk and c not in managed]
        conflict = sql.SQL('ON CONFLICT ({}) DO UPDATE SET {}').format(
            sql.Identifier(pk),
            sql.SQL(', ').join(sql.SQL('{0} = EXCLUDED.{0}').format(sql.Identifier(c)) for c in upd))
        stmt = sql.SQL('INSERT INTO {} ({}) VALUES %s {}').format(_q(table), col_list, conflict)
        psycopg2.extras.execute_values(lc, stmt.as_string(lc), rows, page_size=1000)
    return len(rows)


def _status_counts(cur, table, status_col, key, keys):
    if not keys:
        return {}
    cur.execute(sql.SQL('SELECT COALESCE({}, \'(none)\'), COUNT(*) FROM {} WHERE {} = ANY(%s) GROUP BY 1 ORDER BY 2 DESC')
                .format(sql.Identifier(status_col), _q(table), sql.Identifier(key)), (list(keys),))
    return {k: n for k, n in cur.fetchall()}


def run(local_conn, live_conn, d_from: date, dry_run=True, log=print):
    colo_trips.check_sync_date(d_from)          # never before 1 Dec 2026
    lc, rc = local_conn.cursor(), live_conn.cursor()
    try:
        lc.execute('SET LOCAL session_replication_role = replica')
        lc.execute('SET LOCAL statement_timeout = 0')

        master_etl.begin(lc, live_conn, log)   # CoLo ids for live rows colliding with CoLo's own
        # 1. masters
        masters = []
        for t in MASTER_TABLES:
            plan = total_sync._table_plan(lc, rc, t)
            before = total_sync._count(lc, t)
            n, _ = total_sync._sync_table(lc, live_conn, t, plan, log, delete_missing=False)
            masters.append({'table': t, 'from_live': n, 'added': total_sync._count(lc, t) - before})

        # scope = union of local and live
        l_tr, l_so, l_po = _scope_on(lc, d_from, local=True)
        r_tr, r_so, r_po = _scope_on(rc, d_from)
        trips, so, po = l_tr | r_tr, l_so | r_so, l_po | r_po
        wo = _wo_scope(lc, d_from, so, po, trips) | _wo_scope(rc, d_from, so, po, trips)
        local_status_before = _status_counts(lc, 'secondaryorders', 'order_status', 'order_no', so)

        # 2. remove local in-scope rows
        removed = {
            'warehouseattachmentmaps': _delete(lc, 'warehouseattachmentmaps', 'wh_order_id', wo),
            'warehouseorderdetails': _delete(lc, 'warehouseorderdetails', 'wh_order_id', wo),
            'warehouseorders': _delete(lc, 'warehouseorders', 'wh_order_id', wo),
            'secondaryattachmentmaps': _delete(lc, 'secondaryattachmentmaps', 'secondary_order_no', so),
            'secondaryorderdetails': _delete(lc, 'secondaryorderdetails', 'order_no', so),
            'secondaryorders': _delete(lc, 'secondaryorders', 'order_no', so),
            'primaryattachmentmaps': _delete(lc, 'primaryattachmentmaps', 'primary_order_id', po),
            'primaryorderdetails': _delete(lc, 'primaryorderdetails', 'primary_order_id', po),
            'primaryorders': _delete(lc, 'primaryorders', 'primary_order_id', po),
            'trip_assignments (local-only)': _delete(lc, 'trip_assignments', 'trip_id', trips),
            'trips': _delete(lc, 'trips', 'trip_id', trips),
        }
        # the one trips table: distribution trips in scope (live's and those planned in CoLo); Excel / intra / inter stay
        if trips:
            lc.execute("""DELETE FROM inventory.colo_trips WHERE trip_id = ANY(%s) AND kind = 'distribution'
                            AND source IN ('live', 'colo')""", (list(trips),))
        removed['colo_trips (distribution)'] = lc.rowcount if trips else 0
        lc.execute(sql.SQL('DELETE FROM {} WHERE date_time >= %s').format(_q('inventoryjournal')), (d_from,))
        removed['inventoryjournal'] = lc.rowcount
        # Order journal: everything dated from D, plus every entry of the orders being reset
        # (practice entries are stamped in UTC, so a local morning can carry the previous day's date)
        lc.execute(sql.SQL("""DELETE FROM {} WHERE date_time >= %(d)s
                                 OR (ordertype = 'Secondary' AND order_no = ANY(%(so)s))
                                 OR (ordertype = 'Primary' AND order_no = ANY(%(po)s))""").format(_q('orderjournal')),
                   {'d': d_from, 'so': list(so), 'po': list(po)})
        removed['orderjournal'] = lc.rowcount

        # 3. copy live's in-scope rows as they are
        P = {'so': list(so), 'po': list(po), 'wo': list(wo), 'tr': list(trips), 'd': d_from}
        copied = {
            'trips': _copy(lc, live_conn, 'trips', 'trip_id = ANY(%(tr)s)', P),
            'secondaryorders': _copy(lc, live_conn, 'secondaryorders', 'order_no = ANY(%(so)s)', P),
            'secondaryorderdetails': _copy(lc, live_conn, 'secondaryorderdetails', 'order_no = ANY(%(so)s)', P),
            'secondaryattachmentmaps': _copy(lc, live_conn, 'secondaryattachmentmaps',
                                             'secondary_order_no = ANY(%(so)s)', P),
            'primaryorders': _copy(lc, live_conn, 'primaryorders', 'primary_order_id = ANY(%(po)s)', P),
            'primaryorderdetails': _copy(lc, live_conn, 'primaryorderdetails', 'primary_order_id = ANY(%(po)s)', P),
            'primaryattachmentmaps': _copy(lc, live_conn, 'primaryattachmentmaps', 'primary_order_id = ANY(%(po)s)', P),
            'warehouseorders': _copy(lc, live_conn, 'warehouseorders', 'wh_order_id = ANY(%(wo)s)', P),
            'warehouseorderdetails': _copy(lc, live_conn, 'warehouseorderdetails', 'wh_order_id = ANY(%(wo)s)', P),
            'warehouseattachmentmaps': _copy(lc, live_conn, 'warehouseattachmentmaps', 'wh_order_id = ANY(%(wo)s)', P),
            'inventoryjournal': _copy(lc, live_conn, 'inventoryjournal', 'date_time >= %(d)s', P),
            'orderjournal': _copy(lc, live_conn, 'orderjournal',
                                  "date_time >= %(d)s OR (ordertype = 'Secondary' AND order_no = ANY(%(so)s))"
                                  " OR (ordertype = 'Primary' AND order_no = ANY(%(po)s))", P),
        }
        # older trips that in-scope rows point at (refreshed, driver kept)
        lc.execute(sql.SQL("""
            SELECT DISTINCT x FROM (
              SELECT trip_assigned AS x FROM {so} WHERE order_no = ANY(%(so)s)
              UNION SELECT trip_assigned FROM {po} WHERE primary_order_id = ANY(%(po)s)
              UNION SELECT trip_id FROM {wo} WHERE wh_order_id = ANY(%(wo)s)) r
            WHERE x IS NOT NULL AND NOT (x = ANY(%(tr)s))""").format(
            so=_q('secondaryorders'), po=_q('primaryorders'), wo=_q('warehouseorders')), P)
        older = [r[0] for r in lc.fetchall()]
        copied['trips (older, referenced)'] = _copy(lc, live_conn, 'trips', 'trip_id = ANY(%(o)s)', {'o': older})

        # 4. current-state tables mirrored
        state = {}
        for t in STATE_TABLES:
            plan = total_sync._table_plan(lc, rc, t)
            n, deleted = total_sync._sync_table(lc, live_conn, t, plan, log)
            state[t] = {'from_live': n, 'removed': deleted}

        total_sync._bump_sequences(lc, log)
        orphans = total_sync._orphan_report(lc)
        result = {
            'from_date': d_from.isoformat(), 'dry_run': dry_run,
            'masters': masters,
            'scope': {'secondary_orders': len(so), 'primary_orders': len(po),
                      'warehouse_orders': len(wo), 'trips': len(trips),
                      'secondary_booked_before_date': len(so) - _count_where(
                          lc, 'secondaryorders', 'order_no', so, 'booking_date >= %s', d_from)},
            'secondary_status_before': local_status_before,
            'secondary_status_after': _status_counts(lc, 'secondaryorders', 'order_status', 'order_no', so),
            'primary_status_after': _status_counts(lc, 'primaryorders', 'primary_order_status', 'primary_order_id', po),
            'removed': removed, 'copied': copied, 'state_tables': state,
            'orphan_references': orphans,
        }
        result['master_etl'] = master_etl.run(lc, log)   # CoLo's corrections to live's master data
        result['trips'] = colo_trips.load_live_trips(lc, d_from)   # live's trips into the one trips table (040)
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


def _count_where(lc, table, key, keys, cond, arg):
    if not keys:
        return 0
    lc.execute(sql.SQL('SELECT COUNT(*) FROM {} WHERE {} = ANY(%s) AND ' + cond).format(
        _q(table), sql.Identifier(key)), (list(keys), arg))
    return lc.fetchone()[0]
