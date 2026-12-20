#!/usr/bin/env python3
"""Batch job: find coordinates for stores (see services/store_geocoding.py for the method).

    backend\\venv\\Scripts\\python.exe -X utf8 backend\\geocode_stores.py            # stores without coordinates, not done yet
    ... geocode_stores.py --delivered 90                                            # only stores delivered to in the last 90 days
    ... geocode_stores.py --dry-run --limit 20 --active                             # try, write nothing
    ... geocode_stores.py --check 15                                                # accuracy test on stores live already has coordinates for
    ... geocode_stores.py --apply                                                   # only copy results into inventory.stores (after a Total Sync)
    ... geocode_stores.py --redo --store 100780,100433                             # redo given stores

Results go to inventory.store_geocodes (migrations/archive/004_store_geocodes.sql) and usable ones are
copied into inventory.stores.latitude/longitude. Stores that live gave coordinates are skipped.
"""
import argparse
import logging
import math
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
load_dotenv(os.path.join(HERE, '.env'))

from services import store_geocoding as sg  # noqa: E402

logging.basicConfig(level=logging.WARNING, format='%(levelname)s %(name)s: %(message)s')
logging.getLogger('services.store_geocoding').setLevel(logging.INFO)


def connect():
    return psycopg2.connect(host=os.getenv('DB_HOST'), port=os.getenv('DB_PORT', '5432'),
                            dbname=os.getenv('DB_NAME'), user=os.getenv('DB_USER'),
                            password=os.getenv('DB_PASSWORD'))


ACTIVE = ("EXISTS (SELECT 1 FROM inventory.secondaryorders o WHERE o.store_id = s.store_id "
          "AND o.booking_date > now() - interval '180 days')")
DELIVERED = ("EXISTS (SELECT 1 FROM inventory.secondaryorders o WHERE o.store_id = s.store_id "
             "AND o.status_id IN (50, 60) "
             "AND COALESCE(o.delivered_time, o.delivery_reqd_date::timestamp) > now() - make_interval(days => %(days)s))")
ORDERED = "EXISTS (SELECT 1 FROM inventory.secondaryorders o WHERE o.store_id = s.store_id)"


def pick_stores(cur, args):
    where = ["s.location_type_id = 3"]   # stores only, not warehouse locations (027)
    if args.store:
        where.append('s.store_id = ANY(%(ids)s)')
    elif args.check:
        where.append('COALESCE(s.latitude, 0) <> 0 AND NOT EXISTS (SELECT 1 FROM inventory.store_geocodes g '
                     'WHERE g.store_id = s.store_id AND g.applied_latitude = s.latitude)')
        where.append(ORDERED)
    else:
        # no coordinates, or only the ones we applied (so --redo can improve them)
        where.append('(COALESCE(s.latitude, 0) = 0 OR EXISTS (SELECT 1 FROM inventory.store_geocodes g '
                     'WHERE g.store_id = s.store_id AND g.applied_latitude = s.latitude))')
        if not args.redo:
            where.append('NOT EXISTS (SELECT 1 FROM inventory.store_geocodes g WHERE g.store_id = s.store_id)')
    if args.delivered:
        where.append(DELIVERED)
    elif args.active:
        where.append(ACTIVE)
    elif args.ordered:
        where.append(ORDERED)
    order = 'random()' if args.check else f'({ACTIVE}) DESC, ({ORDERED}) DESC, s.store_id'
    limit = args.check or args.limit
    cur.execute(f"""SELECT s.store_id, s.store_name, s.store_locality, s.locality_1, s.address,
                           s.latitude, s.longitude, ci.city_name
                    FROM inventory.stores s LEFT JOIN inventory.cities ci ON ci.city_id = s.city_id
                    WHERE {' AND '.join(where)} ORDER BY {order}
                    {'LIMIT %(limit)s' if limit else ''}""",
                {'ids': [int(i) for i in (args.store or '').split(',') if i.strip()], 'limit': limit, 'days': args.delivered or 0})
    return cur.fetchall()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dry-run', action='store_true', help='find coordinates but write nothing')
    ap.add_argument('--limit', type=int)
    ap.add_argument('--store', help='comma-separated store ids')
    ap.add_argument('--active', action='store_true', help='only stores with orders in the last 180 days')
    ap.add_argument('--delivered', type=int, metavar='DAYS',
                    help='only stores delivered to in the last DAYS days (e.g. 90)')
    ap.add_argument('--ordered', action='store_true', help='only stores that have ever had an order')
    ap.add_argument('--redo', action='store_true', help='also redo stores already in store_geocodes')
    ap.add_argument('--check', type=int, metavar='N',
                    help='accuracy test: N random stores that live has coordinates for (writes nothing)')
    ap.add_argument('--apply', action='store_true', help='only copy saved results into inventory.stores')
    ap.add_argument('--no-invoices', action='store_true')
    ap.add_argument('--no-places', action='store_true')
    ap.add_argument('--workers', type=int, default=3)
    args = ap.parse_args()
    if args.check:
        args.dry_run = True

    conn = connect()
    conn.autocommit = True
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    if args.apply:
        print(f'Copied coordinates into {sg.apply_to_stores(cur)} stores.')
        return 0

    stores = pick_stores(cur, args)
    print(f'{len(stores)} stores to do' + (' (dry run, nothing is written)' if args.dry_run else ''))
    if not stores:
        return 0

    geocoder = sg.StoreGeocoder(use_invoices=not args.no_invoices, use_places=not args.no_places)
    local = threading.local()
    lock = threading.Lock()
    tally, errors_km = {}, []

    def work(store):
        if not hasattr(local, 'conn'):
            local.conn = connect()
            local.conn.autocommit = True
        with local.conn.cursor() as c:
            try:
                res = geocoder.resolve(c, store)
            except Exception as e:  # keep the batch going
                res = dict(confidence='failed', error=f'{type(e).__name__}: {e}')
            if not args.dry_run:
                try:
                    sg.save(c, store['store_id'], res)
                except Exception as e:
                    res = dict(res, confidence='failed', error=f'not saved: {type(e).__name__}: {e}')
        return store, res

    results = {}

    def report(n, total, store, res, note=''):
        key = f"{res.get('source') or '-'}/{res['confidence']}"
        extra = ''
        if args.check and res.get('latitude') is not None:
            e = sg._km(float(store['latitude']), float(store['longitude']), res['latitude'], res['longitude'])
            extra = f' | off by {e:.2f} km'
        with lock:
            print(f"[{n}/{total}] {store['store_id']} {(store['store_name'] or '')[:34]:34} "
                  f"{key:22} {(res.get('formatted_address') or res.get('error') or '')[:70]}{extra}{note}", flush=True)

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = [pool.submit(work, s) for s in stores]
        for n, fut in enumerate(as_completed(futures), 1):
            store, res = fut.result()
            results[store['store_id']] = (store, res)
            report(n, len(stores), store, res)

    # Head offices: an invoice address shared by 3+ stores is the customer's billing office,
    # not the store. Redo those stores without invoices.
    points = {}
    for sid, (store, res) in results.items():
        if res.get('source') == 'invoice' and res.get('latitude') is not None:
            points.setdefault((round(res['latitude'], 4), round(res['longitude'], 4)), set()).add(sid)
    if not args.dry_run:
        cur.execute("""SELECT store_id, round(latitude, 4) la, round(longitude, 4) lo FROM inventory.store_geocodes
                       WHERE source = 'invoice' AND latitude IS NOT NULL""")
        for r in cur.fetchall():
            points.setdefault((float(r['la']), float(r['lo'])), set()).add(r['store_id'])
    shared = sorted({sid for ids in points.values() if len(ids) >= 3 for sid in ids})
    if shared:
        print(f'\n{len(shared)} stores share an invoice address with 2+ other stores (a head office); '
              'redoing them without invoices')
        cur.execute("""SELECT s.store_id, s.store_name, s.store_locality, s.locality_1, s.address,
                              s.latitude, s.longitude, ci.city_name
                       FROM inventory.stores s LEFT JOIN inventory.cities ci ON ci.city_id = s.city_id
                       WHERE s.store_id = ANY(%s)""", (shared,))
        redo = sg.StoreGeocoder(use_invoices=False, use_places=not args.no_places)
        for n, store in enumerate(cur.fetchall(), 1):
            if store['store_id'] in results:          # keep the row we started with (--check compares to it)
                store = results[store['store_id']][0]
            with conn.cursor() as c:
                try:
                    res = redo.resolve(c, store)
                except Exception as e:
                    res = dict(confidence='failed', error=f'{type(e).__name__}: {e}')
                if not args.dry_run:
                    sg.save(c, store['store_id'], res)
            results[store['store_id']] = (store, res)
            report(n, len(shared), store, res, ' (redone)')
        for k, v in redo.calls.items():
            geocoder.calls[k] += v

    for sid, (store, res) in results.items():
        key = f"{res.get('source') or '-'}/{res['confidence']}"
        tally[key] = tally.get(key, 0) + 1
        if args.check and res.get('latitude') is not None:
            e = sg._km(float(store['latitude']), float(store['longitude']), res['latitude'], res['longitude'])
            errors_km.append((e, res['source'], res['confidence']))

    print('\nResults:', ', '.join(f'{k}: {v}' for k, v in sorted(tally.items(), key=lambda kv: -kv[1])))
    print('API calls:', geocoder.calls)
    if errors_km:
        errs = sorted(e for e, _, _ in errors_km)
        med = errs[len(errs) // 2]
        print(f'Accuracy vs live: median {med:.2f} km, within 1 km {sum(e <= 1 for e in errs)}/{len(errs)}, '
              f'within 3 km {sum(e <= 3 for e in errs)}/{len(errs)}, worst {errs[-1]:.1f} km')
        for e, src, conf in sorted(errors_km, reverse=True)[:5]:
            print(f'   {e:8.2f} km  {src}/{conf}')
    if not args.dry_run:
        print(f'Copied coordinates into {sg.apply_to_stores(cur)} stores.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
