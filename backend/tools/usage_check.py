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

from services import usage  # noqa: E402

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
        # a trip sheet row replayed on the Trip Board and ended: sell = the quoted rate (the sheet's TripCharge), cost = the vendor rate
        tid, amount, cost = one("""SELECT trip_id, (import_row->>'amount')::numeric, (import_row->>'cost')::numeric FROM inventory.colo_trips
                                    WHERE source = 'sheet' AND stage = 'Ended' AND import_row->>'cost' IS NOT NULL
                                    ORDER BY trip_id LIMIT 1""")
        check(usage.build_for_trip(cur, tid) == 1, 'an ended sheet trip -> one main usage row')
        sell, buy, src = one('SELECT sell_amount, buy_amount, rate_source FROM inventory.usage WHERE trip_id = %s AND parent_usage_id IS NULL', tid)
        check((sell, buy, src) == (amount, cost, 'quote'), f'sell {sell} = TripCharge {amount}, cost {buy} = Cost {cost}, source {src}')
        check(usage.build_for_trip(cur, tid) == 1, 'rebuilding replaces, never doubles')
        check(one('SELECT count(*) FROM inventory.usage WHERE trip_id = %s AND parent_usage_id IS NULL', tid)[0] == 1,
              'still one main row after a rebuild')
        x = one("""SELECT count(*) FROM inventory.usage u JOIN inventory.items i ON i.item_id = u.item_id
                    WHERE u.parent_usage_id IS NOT NULL AND i.code = 'T-A10'""")[0]
        check(x >= 1, f'sheet "Mathadi" / "Loading Unloading" -> a T-A10 extra under its trip ({x})')
        # invoiced rows are never rebuilt
        cur.execute("UPDATE inventory.usage SET status = 'confirmed' WHERE trip_id = %s", (tid,))
        check(usage.build_for_trip(cur, tid) is None, 'a trip whose usage is invoiced / confirmed is left alone')
        # dropped and not-ended trips: none
        for stage in ('Lost', 'Confirmed', 'Started'):
            t2 = one("SELECT trip_id FROM inventory.colo_trips WHERE source = 'sheet' AND stage = %s LIMIT 1", stage)
            check(t2 is None or usage.build_for_trip(cur, t2[0]) == 0, f'a {stage} sheet trip has no usage')
    finally:
        c.rollback()
        c.close()
    print('\nALL OK' if not fails else f'\n{len(fails)} FAILED')
    return not fails


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
