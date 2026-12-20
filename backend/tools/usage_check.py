"""Checks of usage (contracting v2, migration 044; services/usage.py), all in one transaction that is rolled back.

    backend\\venv\\Scripts\\python.exe -X utf8 backend\\tools\\usage_check.py

Trip Board usage at End is checked by tools/transport_check.py (section 6).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.env'))
import psycopg2  # noqa: E402

from services import trip_import, usage  # noqa: E402

fails = []


def check(ok, what):
    print(('ok   ' if ok else 'FAIL ') + what)
    if not ok:
        fails.append(what)


def main():
    c = psycopg2.connect(host=os.environ['DB_HOST'], port=os.environ.get('DB_PORT', 5432), dbname=os.environ['DB_NAME'],
                         user=os.environ['DB_USER'], password=os.environ['DB_PASSWORD'])
    cur = c.cursor()
    try:
        one = lambda sql, *p: (cur.execute(sql, p), cur.fetchone())[1]
        # a sheet trip: usage as written, extras under it, book amount alongside
        tid, amount, cost = one("""SELECT trip_id, (import_row->>'amount')::numeric, (import_row->>'cost')::numeric FROM inventory.colo_trips
                                    WHERE source = 'excel' AND status_id IS DISTINCT FROM 90 AND dup_status IS DISTINCT FROM 'open'
                                      AND import_row->>'cost' IS NOT NULL ORDER BY trip_id LIMIT 1""")
        check(usage.build_for_trip(cur, tid) == 1, 'a sheet trip -> one main usage row')
        sell, buy, src = one('SELECT sell_amount, buy_amount, rate_source FROM inventory.usage WHERE trip_id = %s AND parent_usage_id IS NULL', tid)
        check((sell, buy, src) == (amount, cost, 'sheet'), f'billed as written: sell {sell} = {amount}, cost {buy} = {cost}')
        check(usage.build_for_trip(cur, tid) == 1 and one('SELECT count(*) FROM inventory.usage WHERE trip_id = %s', tid)[0] >= 1,
              'rebuilding replaces, never doubles')
        n = one('SELECT count(*) FROM inventory.usage WHERE trip_id = %s AND parent_usage_id IS NULL', tid)[0]
        check(n == 1, 'still one main row after a rebuild')
        x = one("""SELECT t.trip_id, count(u.*) FROM inventory.colo_trips t JOIN inventory.usage u ON u.trip_id = t.trip_id
                    WHERE u.parent_usage_id IS NOT NULL GROUP BY 1 LIMIT 1""")
        check(bool(x), 'sheet extras become add-on rows under their trip')
        m = one("SELECT count(*) FROM inventory.usage u JOIN inventory.items i ON i.item_id = u.item_id WHERE i.code = 'T-A10'")[0]
        check(m >= 1, f'"Mathadi" / "Loading Unloading" -> T-A10 ({m})')
        # invoiced rows are never rebuilt
        cur.execute("UPDATE inventory.usage SET status = 'confirmed' WHERE trip_id = %s", (tid,))
        check(usage.build_for_trip(cur, tid) is None, 'a trip whose usage is invoiced / confirmed is left alone')
        # cancelled and open-duplicate sheet trips: none
        cx = one("SELECT trip_id FROM inventory.colo_trips WHERE source = 'excel' AND status_id = 90 LIMIT 1")
        check(cx is None or usage.build_for_trip(cur, cx[0]) == 0, 'a cancelled sheet trip has no usage')
        d1, d2 = cur.execute("""SELECT trip_id, dup_of FROM inventory.colo_trips WHERE dup_status = 'open' ORDER BY trip_id LIMIT 2""") \
            or cur.fetchall()
        check(usage.build_for_trip(cur, d1[0]) == 0, 'an open possible duplicate has no usage yet')
        trip_import.decide_duplicate(cur, d1[0], 'different')
        check(usage.build_for_trip(cur, d1[0]) == 1, "'different' -> the sheet trip gets its usage")
        before = one("SELECT count(*) FROM inventory.usage WHERE trip_id = %s AND source_type = 'sheet_row' AND parent_usage_id IS NULL", d2[1])[0]
        trip_import.decide_duplicate(cur, d2[0], 'same_trip')
        usage.build_for_trip(cur, d2[0])
        usage.build_for_trip(cur, d2[1])
        check(one('SELECT count(*) FROM inventory.usage WHERE trip_id = %s', d2[0])[0] == 0, "'same trip' -> none on the cancelled sheet trip")
        check(one("SELECT count(*) FROM inventory.usage WHERE trip_id = %s AND source_type = 'sheet_row' AND parent_usage_id IS NULL",
                  d2[1])[0] == before + 1, '... and the sheet row is usage on the distribution trip')
        out = usage.build_sheet_trips(cur)
        check(out['trips'] == 212 and out['left alone (invoiced)'] == 1, f'build_sheet_trips {out}')
    finally:
        c.rollback()
        c.close()
    print('\nALL OK' if not fails else f'\n{len(fails)} FAILED')
    return not fails


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
