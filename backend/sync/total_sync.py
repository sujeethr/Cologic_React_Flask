"""
Table copy helpers for the syncs from live (Catch-up / Replay, sync/catchup.py, sync/replay.py). Total Sync itself is retired
(2026-12-11); this module keeps its rules and helpers:
* Only tables in SYNC_TABLES are copied from live. Everything else is left exactly as it is.
* Live wins on a copied row (upsert by primary key); columns that exist only locally are never overwritten; columns that exist
  only on live are ignored. LOCAL_MANAGED_COLUMNS are kept as-is on existing rows and set to NULL on new rows.
* Live's trips are not copied (2026-12-22): CoLo's trips come from the Google Sheet (sync/trip_sheet.py). Orders keep live's
  trip number as a plain reference.
* Afterwards sequences are bumped past the copied ids, and references from other tables to rows that disappeared are reported.
"""
import re

import psycopg2

from sync import master_etl
import psycopg2.extras
from psycopg2 import sql
from psycopg2.extensions import register_adapter
from psycopg2.extras import Json

register_adapter(dict, Json)

SCHEMA = 'inventory'

# Parents before children (not required with FK triggers off, but keeps the log readable)
SYNC_TABLES = [
    # master data
    'cities', 'warehouses', 'vehicles', 'products', 'stores',
    # state (live's trips are not copied: trips come from the Google Sheet)
    'city_trip_dates', 'order_counter',
    'inventories', 'inventoryjournal', 'orderjournal',
    # transactions
    'primaryorders', 'primaryorderdetails', 'primaryattachmentmaps',
    'secondaryorders', 'secondaryorderdetails', 'secondaryattachmentmaps',
    'warehouseorders', 'warehouseorderdetails', 'warehouseattachmentmaps',
]

# Tables live has but CoLo owns (2026-12-11): no sync reads or writes them. Customers (brands) are kept in CoLo
# (Admin › Brands); a live row pointing at a brand CoLo doesn't have shows in the orphan report, to be added by hand.
LOCAL_OWNED_TABLES = ['brands']

# Live columns whose local value must be kept (they point at local-only data)
LOCAL_MANAGED_COLUMNS = {}

BATCH = 5000


# --------------------------------------------------------------------------- helpers

def _columns(cur, table):
    cur.execute(
        """SELECT column_name FROM information_schema.columns
           WHERE table_schema = %s AND table_name = %s ORDER BY ordinal_position""",
        (SCHEMA, table))
    return [r[0] for r in cur.fetchall()]


def _primary_key(cur, table):
    cur.execute(
        """SELECT a.attname, format_type(a.atttypid, a.atttypmod)
           FROM pg_index i
           JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey)
           WHERE i.indrelid = %s::regclass AND i.indisprimary""",
        (f'{SCHEMA}.{table}',))
    rows = cur.fetchall()
    if len(rows) == 1:
        return rows[0]
    return None, None  # no PK (or composite) -> full replace


def _pk_set(cur, table, pk):
    cur.execute(sql.SQL('SELECT {} FROM {}.{}').format(
        sql.Identifier(pk), sql.Identifier(SCHEMA), sql.Identifier(table)))
    return {r[0] for r in cur.fetchall()}


def _count(cur, table):
    cur.execute(sql.SQL('SELECT COUNT(*) FROM {}.{}').format(
        sql.Identifier(SCHEMA), sql.Identifier(table)))
    return cur.fetchone()[0]


def _table_plan(local_cur, live_cur, table):
    """Work out columns/keys for one table."""
    local_cols = _columns(local_cur, table)
    live_cols = _columns(live_cur, table)
    if not local_cols:
        raise RuntimeError(f'table {SCHEMA}.{table} does not exist locally')
    if not live_cols:
        raise RuntimeError(f'table {SCHEMA}.{table} does not exist on live')
    common = [c for c in live_cols if c in local_cols]
    pk, pk_type = _primary_key(local_cur, table)
    if pk and pk not in common:
        raise RuntimeError(f'primary key {pk} of {table} missing on live')
    return {
        'common': common,
        'local_only_cols': [c for c in local_cols if c not in live_cols],
        'live_only_cols': [c for c in live_cols if c not in local_cols],
        'pk': pk,
        'pk_type': pk_type,
    }


# --------------------------------------------------------------------------- copy one table

def _sync_table(lc, live_conn, table, plan, log, delete_missing=True):
    cols = plan['common']
    pk = plan['pk']
    if not pk and not delete_missing:
        raise RuntimeError(f'{table} has no primary key; cannot upsert without replacing')
    managed = LOCAL_MANAGED_COLUMNS.get(table, set())
    tbl = sql.SQL('{}.{}').format(sql.Identifier(SCHEMA), sql.Identifier(table))
    col_list = sql.SQL(', ').join(sql.Identifier(c) for c in cols)

    if pk:
        update_cols = [c for c in cols if c != pk and c not in managed]
        if update_cols:
            conflict = sql.SQL('ON CONFLICT ({}) DO UPDATE SET {}').format(
                sql.Identifier(pk),
                sql.SQL(', ').join(sql.SQL('{0} = EXCLUDED.{0}').format(sql.Identifier(c))
                                   for c in update_cols))
        else:
            conflict = sql.SQL('ON CONFLICT ({}) DO NOTHING').format(sql.Identifier(pk))
        insert = sql.SQL('INSERT INTO {} ({}) VALUES %s {}').format(tbl, col_list, conflict)
        if delete_missing:
            # temp table of live keys, used to remove rows that no longer exist on live
            lc.execute(sql.SQL('CREATE TEMP TABLE _live_keys (k {}) ON COMMIT DROP').format(
                sql.SQL(plan['pk_type'])))
    else:
        lc.execute(sql.SQL('DELETE FROM {}').format(tbl))
        insert = sql.SQL('INSERT INTO {} ({}) VALUES %s').format(tbl, col_list)

    managed_idx = [i for i, c in enumerate(cols) if c in managed]
    pk_idx = cols.index(pk) if pk else None

    rc = live_conn.cursor(name=f'sync_{table}')  # server-side cursor, streams rows
    rc.itersize = BATCH
    rc.execute(sql.SQL('SELECT {} FROM {}').format(col_list, tbl))
    n = 0
    insert_str = insert.as_string(lc)
    while True:
        rows = rc.fetchmany(BATCH)
        if not rows:
            break
        if managed_idx:
            rows = [tuple(None if i in managed_idx else v for i, v in enumerate(r)) for r in rows]
        rows = master_etl.map_rows(table, cols, rows)   # live ids taken by CoLo's own rows -> CoLo ids
        psycopg2.extras.execute_values(lc, insert_str, rows, page_size=1000)
        if pk and delete_missing:
            psycopg2.extras.execute_values(lc, 'INSERT INTO _live_keys (k) VALUES %s',
                                           [(r[pk_idx],) for r in rows], page_size=5000)
        n += len(rows)
    rc.close()

    deleted = 0
    if pk and delete_missing:
        lc.execute(sql.SQL('SELECT 1 FROM information_schema.columns WHERE table_schema = %s AND table_name = %s '
                           "AND column_name = 'colo_created'"), (SCHEMA, table))
        keep_colo = sql.SQL(' AND NOT t.colo_created') if lc.fetchone() else sql.SQL('')   # rows created in CoLo stay
        lc.execute(sql.SQL('DELETE FROM {} t WHERE NOT EXISTS '
                           '(SELECT 1 FROM _live_keys k WHERE k.k = t.{}){}').format(
            tbl, sql.Identifier(pk), keep_colo))
        deleted = lc.rowcount
        lc.execute('DROP TABLE _live_keys')
    log(f'  {table}: {n} rows from live, {deleted} local rows removed')
    return n, deleted


def _bump_sequences(lc, log):
    lc.execute(
        """SELECT table_name, column_name, column_default, is_identity
           FROM information_schema.columns
           WHERE table_schema = %s AND table_name = ANY(%s)
             AND (column_default LIKE 'nextval%%' OR is_identity = 'YES')""",
        (SCHEMA, SYNC_TABLES))
    for table, col, default, is_identity in lc.fetchall():
        if is_identity == 'YES':
            lc.execute('SELECT pg_get_serial_sequence(%s, %s)', (f'{SCHEMA}.{table}', col))
            seq = lc.fetchone()[0]
        else:
            m = re.search(r"nextval\('([^']+)'", default or '')
            seq = m.group(1) if m else None
        if not seq:
            continue
        lc.execute(sql.SQL('SELECT COALESCE(MAX({}), 0) FROM {}.{}').format(
            sql.Identifier(col), sql.Identifier(SCHEMA), sql.Identifier(table)))
        mx = lc.fetchone()[0] or 0
        if mx > 0:
            lc.execute('SELECT setval(%s::regclass, %s, true)', (seq, mx))
            log(f'  sequence {seq} -> {mx}')


def _orphan_report(lc):
    """References from tables outside the sync list to synced rows that are now gone, and from synced (live) rows to
    rows of a CoLo-owned table that CoLo doesn't have (e.g. an order of a brand that is new on live)."""
    lc.execute(
        """SELECT cn.nspname, cl.relname, ca.attname, pl.relname, pa.attname, k.conname
           FROM pg_constraint k
           JOIN pg_class cl ON cl.oid = k.conrelid
           JOIN pg_namespace cn ON cn.oid = cl.relnamespace
           JOIN pg_class pl ON pl.oid = k.confrelid
           JOIN pg_namespace pn ON pn.oid = pl.relnamespace
           JOIN pg_attribute ca ON ca.attrelid = k.conrelid AND ca.attnum = k.conkey[1]
           JOIN pg_attribute pa ON pa.attrelid = k.confrelid AND pa.attnum = k.confkey[1]
           WHERE k.contype = 'f' AND array_length(k.conkey, 1) = 1
             AND pn.nspname = %s AND pl.relname = ANY(%s)""",
        (SCHEMA, SYNC_TABLES + LOCAL_OWNED_TABLES))
    report = []
    for c_schema, child, ccol, parent, pcol, name in lc.fetchall():
        if c_schema == SCHEMA and child in SYNC_TABLES and parent in SYNC_TABLES:
            continue  # both sides come from live; live's own integrity
        if parent in LOCAL_OWNED_TABLES and not (c_schema == SCHEMA and child in SYNC_TABLES):
            continue  # CoLo's own rows pointing at CoLo's own table
        lc.execute(sql.SQL(
            'SELECT COUNT(*) FROM {}.{} c WHERE c.{} IS NOT NULL AND NOT EXISTS '
            '(SELECT 1 FROM {}.{} p WHERE p.{} = c.{})').format(
            sql.Identifier(c_schema), sql.Identifier(child), sql.Identifier(ccol),
            sql.Identifier(SCHEMA), sql.Identifier(parent), sql.Identifier(pcol),
            sql.Identifier(ccol)))
        n = lc.fetchone()[0]
        if n:
            report.append({'table': f'{c_schema}.{child}', 'column': ccol,
                           'references': f'{parent}.{pcol}', 'missing_rows': n})
    return report
