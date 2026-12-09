r"""Confirm a brand's agreement book (set-up done): from then on its changes from a date are versions and main lines can't be deleted.

    venv\Scripts\python.exe -X utf8 tools\confirm_agreement_book.py 38          confirm brand 38 (Desi farm)
    venv\Scripts\python.exe -X utf8 tools\confirm_agreement_book.py 38 --undo   back to set-up (refused once a line has a version)
    venv\Scripts\python.exe -X utf8 tools\confirm_agreement_book.py             list confirmed brands
A one-time step per brand, run on the user's word (kept out of the screens).
"""
import contextlib
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
with contextlib.redirect_stdout(io.StringIO()):
    import app as appmod
from sqlalchemy import text

from models import db


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    with appmod.app.app_context():
        x = lambda sql, **p: db.session.execute(text(sql), p).fetchall()
        if not args:
            for r in x('SELECT a.brand_id, b.brand_name, a.confirmed_at FROM inventory.agreement_books a JOIN inventory.brands b USING (brand_id) ORDER BY 1'):
                print(*r)
            return
        b = int(args[0])
        name = x('SELECT brand_name FROM inventory.brands WHERE brand_id = :b', b=b)
        if not name:
            raise SystemExit(f'no brand {b}')
        if '--undo' in sys.argv:
            if x("""SELECT 1 FROM inventory.transport_agreement_lines l JOIN inventory.transport_agreements a USING (agreement_id)
                    WHERE a.brand_id = :b AND l.prev_line_id IS NOT NULL UNION ALL
                    SELECT 1 FROM inventory.warehouse_agreement_lines l JOIN inventory.warehouse_agreements a USING (agreement_id)
                    WHERE a.brand_id = :b AND l.prev_line_id IS NOT NULL""", b=b):
                raise SystemExit('This book already has versions: it stays confirmed.')
            x('DELETE FROM inventory.agreement_books WHERE brand_id = :b RETURNING 1', b=b)
            print(f'{name[0][0]}: back to set-up')
        else:
            x("INSERT INTO inventory.agreement_books (brand_id, confirmed_by) VALUES (:b, 'tools/confirm_agreement_book.py') "
              "ON CONFLICT (brand_id) DO NOTHING RETURNING 1", b=b)
            print(f'{name[0][0]}: book confirmed (changes from a date are versions from now on)')
        db.session.commit()


if __name__ == '__main__':
    main()
