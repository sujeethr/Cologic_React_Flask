"""Load a trip sheet (Excel) into the one trips table (inventory.colo_trips, source 'excel'). Rules: services/trip_import.py.

    backend\\venv\\Scripts\\python.exe -X utf8 backend\\tools\\import_trips_excel.py <file.xlsx> [--sheet AdHoc] [--batch NAME] [--apply]

Without --apply it is a dry run (everything rolled back) that prints what would load, what is held and why, the vendors and
locations it would create and the possible duplicates. Re-running adds only rows not imported before under the same batch name
(default: file name + sheet). Duplicates are decided on the Trips screen.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.env'))
import psycopg2  # noqa: E402

from services import trip_import  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('file')
    ap.add_argument('--sheet', default='AdHoc')
    ap.add_argument('--batch')
    ap.add_argument('--apply', action='store_true')
    a = ap.parse_args()
    batch = a.batch or f'{os.path.splitext(os.path.basename(a.file))[0]}:{a.sheet}'
    rows = trip_import.read_sheet(a.file, a.sheet)
    c = psycopg2.connect(host=os.environ['DB_HOST'], port=os.environ.get('DB_PORT', 5432), dbname=os.environ['DB_NAME'],
                         user=os.environ['DB_USER'], password=os.environ['DB_PASSWORD'])
    try:
        cur = c.cursor()
        rep = trip_import.import_rows(cur, rows, batch)
        cur.execute("""SELECT count(*), count(*) FILTER (WHERE dup_status = 'open') FROM inventory.colo_trips
                        WHERE source = 'excel' AND import_batch = %s""", (batch,))
        total, open_dups = cur.fetchone()
        print(f'Sheet rows: {len(rows)} · batch {batch!r}')
        print(f"Loaded {rep['loaded']} · already imported {rep['skipped_already_imported']} · held {len(rep['held'])}")
        for h in rep['held']:
            print(f"  held row {h['row']}: {h['why']}")
        for x in rep['dates_corrected']:
            print(f"  row {x['row']}: date {x['written']} read as {x['read_as']}")
        print(f"New vendors ({len(rep['created']['vendors'])}): " + ', '.join(rep['created']['vendors']))
        print(f"New locations ({len(rep['created']['locations'])}): " + ', '.join(rep['created']['locations']))
        print(f'Trips of this batch: {total} · possible duplicates to decide: {open_dups}')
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
