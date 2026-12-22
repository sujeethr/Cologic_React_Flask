"""Run a sync from the command line (backend/): dry run by default, --apply commits; real runs go into inventory.sync_history.

  venv\\Scripts\\python.exe -X utf8 -m sync.run trips [--apply] [--file sheet.xlsx] [--sheet-id ID]   trips from the Google Sheet
  venv\\Scripts\\python.exe -X utf8 -m sync.run catchup --from 2026-12-20 [--apply]   orders / stock from live = live's state
  venv\\Scripts\\python.exe -X utf8 -m sync.run replay --from 2026-12-20 [--to 2026-12-21] [--apply]   live's orders as practice
  venv\\Scripts\\python.exe -X utf8 -m sync.run etl [--apply]      master-data corrections (sync/master_etl.py) on their own
  venv\\Scripts\\python.exe -X utf8 -m sync.run status             the replay in progress, last runs
"""
import argparse
import json
import os
import sys
from datetime import date

import psycopg2
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(HERE, '.env'))


def local_conn():
    return psycopg2.connect(host=os.getenv('DB_HOST'), port=os.getenv('DB_PORT', '5432'), dbname=os.getenv('DB_NAME'),
                            user=os.getenv('DB_USER'), password=os.getenv('DB_PASSWORD'), application_name='Cologic_Sync')


def live_conn():
    missing = [k for k in ('LIVE_DB_HOST', 'LIVE_DB_NAME', 'LIVE_DB_USER', 'LIVE_DB_PASSWORD') if not os.getenv(k)]
    if missing:
        raise SystemExit(f'Live DB not configured: set {", ".join(missing)} in backend/.env')
    c = psycopg2.connect(host=os.getenv('LIVE_DB_HOST'), port=os.getenv('LIVE_DB_PORT', '5432'), dbname=os.getenv('LIVE_DB_NAME'),
                         user=os.getenv('LIVE_DB_USER'), password=os.getenv('LIVE_DB_PASSWORD'), connect_timeout=30,
                         application_name='Cologic_Sync_Client')
    c.set_session(readonly=True)
    return c


def record(kind, d_from=None, d_to=None, summary=None):
    """Log a real run (never fails the sync)."""
    try:
        with local_conn() as c, c.cursor() as cur:
            cur.execute("""INSERT INTO inventory.sync_history (kind, from_date, to_date, run_by, summary)
                           VALUES (%s, %s, %s, 'claude (sync.run)', %s)""", (kind, d_from, d_to, json.dumps(summary or {}, default=str)))
    except Exception as e:                                                   # noqa: BLE001
        print(f'could not record the run in sync_history: {e}')


def show(report, indent=0):
    pad = ' ' * indent
    for k, v in report.items():
        if isinstance(v, dict):
            print(f'{pad}{k}:')
            show(v, indent + 2)
        elif isinstance(v, list) and v and isinstance(v[0], dict):
            print(f'{pad}{k}: {len(v)}')
            for x in v[:60]:
                print(f'{pad}  - ' + ', '.join(f'{a}={b}' for a, b in x.items()))
        elif isinstance(v, list):
            print(f'{pad}{k}: {len(v)}' + (f' ({", ".join(map(str, v[:15]))}{" …" if len(v) > 15 else ""})' if v else ''))
        else:
            print(f'{pad}{k}: {v}')


def main(argv=None):
    ap = argparse.ArgumentParser(prog='sync.run', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('what', choices=['trips', 'catchup', 'replay', 'etl', 'status'])
    ap.add_argument('--from', dest='d_from', type=date.fromisoformat)
    ap.add_argument('--to', dest='d_to', type=date.fromisoformat)
    ap.add_argument('--file', help='a downloaded copy of the sheet (xlsx) instead of fetching it')
    ap.add_argument('--sheet-id', help='Google Sheet id (default TRIP_SHEET_ID in .env)')
    ap.add_argument('--tab', default='AdHoc')
    ap.add_argument('--apply', action='store_true', help='commit (default: dry run, rolled back)')
    a = ap.parse_args(argv)
    sys.path.insert(0, HERE)

    if a.what == 'status':
        with local_conn() as c, c.cursor() as cur:
            cur.execute("SELECT run_at, kind, from_date, to_date, run_by FROM inventory.sync_history ORDER BY id DESC LIMIT 10")
            for r in cur.fetchall():
                print(*[x if x is not None else '' for x in r], sep='  ')
        return 0

    if a.what == 'trips':
        from sync import trip_sheet
        path = a.file or trip_sheet.fetch(a.sheet_id)
        rows = trip_sheet.read_sheet(path, a.tab)
        conn = local_conn()
        try:
            rep = trip_sheet.sync_rows(conn.cursor(), rows, f'Google Sheet {date.today():%d %b %Y}')
            rep['touched'] = len(rep['touched'])
            show(rep)
            if a.apply:
                conn.commit()
                record('trip_sheet', summary=rep)
                print('COMMITTED')
            else:
                conn.rollback()
                print('dry run: rolled back (add --apply to commit)')
        finally:
            conn.close()
        return 0

    if a.what == 'etl':
        from sync import master_etl
        conn = local_conn()
        try:
            show(master_etl.run(conn.cursor()))
            (conn.commit if a.apply else conn.rollback)()
            print('COMMITTED' if a.apply else 'dry run: rolled back (add --apply to commit)')
        finally:
            conn.close()
        return 0

    if not a.d_from:
        raise SystemExit('--from is needed')
    lc, rc = local_conn(), live_conn()
    try:
        if a.what == 'catchup':
            from sync import catchup
            rep = catchup.run(lc, rc, a.d_from, dry_run=not a.apply)
            if a.apply:
                record('catch_up', a.d_from, summary=rep)
        else:
            from sync import replay
            d_to = a.d_to or date.today()
            rep = replay.run(lc, rc, a.d_from, d_to, dry_run=not a.apply)
            if a.apply:
                record('replay', a.d_from, d_to, summary=rep)
        show(rep)
        print('COMMITTED' if a.apply else 'dry run: rolled back (add --apply to commit)')
    finally:
        lc.close()
        rc.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
