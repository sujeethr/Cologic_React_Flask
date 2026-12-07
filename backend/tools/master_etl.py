"""Run the master-data ETL transforms (services/master_etl.py) on the local DB outside a sync.

    backend\\venv\\Scripts\\python.exe -X utf8 backend\\tools\\master_etl.py          # dry run: report, roll back
    backend\\venv\\Scripts\\python.exe -X utf8 backend\\tools\\master_etl.py --apply  # commit

Catch-up, Replay and Total Sync run the same transforms at the end of every run.
"""
import os
import sys

import psycopg2
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
load_dotenv(os.path.join(os.path.dirname(HERE), '.env'))

from services import master_etl  # noqa: E402


def main():
    apply = '--apply' in sys.argv
    conn = psycopg2.connect(host=os.environ['DB_HOST'], port=os.environ.get('DB_PORT', 5432),
                            dbname=os.environ['DB_NAME'], user=os.environ['DB_USER'], password=os.environ['DB_PASSWORD'])
    try:
        master_etl.run(conn.cursor())
        if apply:
            conn.commit()
            print('Committed.')
        else:
            conn.rollback()
            print('Dry run: rolled back (use --apply to commit).')
    finally:
        conn.close()


if __name__ == '__main__':
    main()
