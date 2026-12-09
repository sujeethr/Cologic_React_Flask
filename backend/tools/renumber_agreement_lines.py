"""Renumber agreement lines in one sequence, brand by brand (A1, A2, C3 ...).

Order: brand code (BR01 first), transport then storage, city, header, then each line followed by its add-ons. Versions of a line
keep sharing its number; the letter (C contract / A rate agreement) is kept. Refused once any billing transaction exists (their
lines quote the numbers). The old -> new numbers are saved to db_backups/agreement_renumber_<time>.json.

    backend\\venv\\Scripts\\python.exe -X utf8 backend\\tools\\renumber_agreement_lines.py [--apply]
"""
import contextlib
import io
import json
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
with contextlib.redirect_stdout(io.StringIO()):
    from app import app
from models import db
from sqlalchemy import text

APPLY = '--apply' in sys.argv
BACKUPS = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', 'db_backups'))


def rows(sql, **p):
    return [dict(r._mapping) for r in db.session.execute(text(sql), p)]


def main():
    n = rows("SELECT (SELECT count(*) FROM inventory.transport_txns) + (SELECT count(*) FROM inventory.storage_txns) AS n")[0]['n']
    if n:
        sys.exit(f'{n} billing transaction(s) exist: their lines quote the line numbers, so renumbering is refused.')
    groups = []   # one per line number (all its versions), in the new order
    for mi, m in enumerate(('transport', 'warehouse')):
        ls = rows(f"""SELECT l.line_id, l.line_no, l.agreement_no, l.parent_line_id, l.line_type, b.customer_code, a.code AS header,
                             COALESCE(c.city_name, '') AS city
                        FROM inventory.{m}_agreement_lines l JOIN inventory.{m}_agreements a ON a.agreement_id = l.agreement_id
                        JOIN inventory.brands b ON b.brand_id = a.brand_id JOIN inventory.warehouses w ON w.warehouse_id = a.warehouse_id
                        LEFT JOIN inventory.cities c ON c.city_id = w.warehouse_parent_city_id""")
        by_id = {r['line_id']: r for r in ls}
        by_no = {}
        for r in ls:
            by_no.setdefault(r['line_no'], []).append(r)
        for no, vs in by_no.items():
            v = vs[0]
            parent = by_id.get(v['parent_line_id']) if v['line_type'] == 'addon' else None
            main_no = parent['line_no'] if parent else no
            code = v['customer_code'] or 'ZZ'
            key = (int(''.join(ch for ch in code if ch.isdigit()) or 9999), code, mi, v['city'], v['header'], main_no, 1 if parent else 0, no)
            groups.append((key, m, no, vs))
    groups.sort(key=lambda g: g[0])
    plan = []
    for i, (_k, m, no, vs) in enumerate(groups, start=1):
        for v in vs:
            new = v['agreement_no'][0] + str(i)
            plan.append({'model': m, 'line_id': v['line_id'], 'brand': v['customer_code'], 'header': v['header'], 'from': v['agreement_no'], 'to': new})
    for p in plan:
        print(f"{p['brand']:5} {p['header']:6} {p['from']:6} -> {p['to']}")
    changed = [p for p in plan if p['from'] != p['to']]
    print(f'{len(plan)} line rows, {len(changed)} renumbered')
    if not APPLY:
        print('dry run: nothing changed (--apply to renumber)')
        return
    os.makedirs(BACKUPS, exist_ok=True)
    out = os.path.join(BACKUPS, f'agreement_renumber_{datetime.now():%Y%m%d_%H%M%S}.json')
    json.dump(plan, open(out, 'w', encoding='utf-8'), indent=1)
    for p in changed:   # through a temporary number first: the unique index is on (agreement_no, from_date)
        db.session.execute(text(f"UPDATE inventory.{p['model']}_agreement_lines SET agreement_no = :n WHERE line_id = :i"),
                           {'n': 'TMP' + p['to'], 'i': p['line_id']})
    for p in changed:
        db.session.execute(text(f"UPDATE inventory.{p['model']}_agreement_lines SET agreement_no = :n, updated_at = now() WHERE line_id = :i"),
                           {'n': p['to'], 'i': p['line_id']})
    db.session.commit()
    print('renumbered; old -> new saved to', out)


with app.app_context():
    try:
        main()
    finally:
        db.session.rollback()
