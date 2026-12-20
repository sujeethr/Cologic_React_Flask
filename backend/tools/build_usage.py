"""Rebuild usage (contracting v2, migration 044) from trips: every trip carrying sheet rows, and every Ended / Billed Trip Board trip.

    backend\\venv\\Scripts\\python.exe -X utf8 backend\\tools\\build_usage.py [--apply]

Without --apply it is a dry run (rolled back) that prints what usage would be: rows, sell / cost / margin, sheet amounts that differ
from the price book, trips with no amount. Normally not needed: End, the duplicate decision, the trip import and every sync rebuild
usage themselves (services/usage.py). Rows already on an invoice are never touched.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.env'))
import psycopg2  # noqa: E402

from services import usage  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    a = ap.parse_args()
    c = psycopg2.connect(host=os.environ['DB_HOST'], port=os.environ.get('DB_PORT', 5432), dbname=os.environ['DB_NAME'],
                         user=os.environ['DB_USER'], password=os.environ['DB_PASSWORD'])
    try:
        cur = c.cursor()
        print('Sheet trips:', usage.build_sheet_trips(cur, 'build_usage tool'))
        cur.execute("SELECT trip_id FROM inventory.colo_trips WHERE stage IN ('Ended', 'Billed')")
        tb = [usage.build_for_trip(cur, t, 'build_usage tool') for (t,) in cur.fetchall()]
        print(f'Trip Board trips: {len(tb)}')
        cur.execute("""SELECT count(*) FILTER (WHERE parent_usage_id IS NULL), count(*) FILTER (WHERE parent_usage_id IS NOT NULL),
                              COALESCE(sum(sell_amount), 0), COALESCE(sum(buy_amount), 0),
                              count(*) FILTER (WHERE parent_usage_id IS NULL AND sell_amount IS NULL),
                              count(*) FILTER (WHERE parent_usage_id IS NULL AND buy_amount IS NULL),
                              count(*) FILTER (WHERE parent_usage_id IS NULL AND item_id IS NULL),
                              count(*) FILTER (WHERE parent_usage_id IS NOT NULL AND item_id IS NULL)
                         FROM inventory.usage""")
        mains, extras, sell, buy, unpriced, nocost, noitem, xnoitem = cur.fetchone()
        print(f'Usage: {mains} trips + {extras} extras · sell ₹{sell:,.0f} · cost ₹{buy:,.0f} · margin ₹{sell - buy:,.0f}')
        print(f'  no amount {unpriced} · no cost {nocost} · no Price Book item: {noitem} trips, {xnoitem} extras')
        cur.execute("""SELECT count(*), count(*) FILTER (WHERE book_amount IS NOT NULL),
                              count(*) FILTER (WHERE book_amount IS NOT NULL AND sell_amount <> book_amount)
                         FROM inventory.usage WHERE parent_usage_id IS NULL AND rate_source = 'sheet'""")
        n, booked, diff = cur.fetchone()
        print(f'  sheet amounts: {n} · price book has a rate for {booked} · differs from it: {diff}')
        cur.execute("""SELECT p.name, count(*), sum(u.sell_amount), sum(u.buy_amount) FROM inventory.usage u
                         JOIN inventory.parties p ON p.party_id = u.party_id WHERE u.parent_usage_id IS NULL
                        GROUP BY 1 ORDER BY 3 DESC NULLS LAST""")
        for r in cur.fetchall():
            print(f'    {r[0]:<34} {r[1]:>4} trips  sell ₹{r[2] or 0:>10,.0f}  cost ₹{r[3] or 0:>10,.0f}')
        if a.apply:
            c.commit()
            print('COMMITTED')
        else:
            c.rollback()
            print('dry run: rolled back (add --apply to commit)')
    finally:
        c.close()


if __name__ == '__main__':
    main()
