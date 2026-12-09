r"""Save one brand's agreement book and billing (and the price-book rows it needs) to a JSON file, and put it back later.

    venv\Scripts\python.exe -X utf8 tools\brand_extract.py export 38 C:\Cologic_Skien\db_backups\desifarm_20261209.json
    venv\Scripts\python.exe -X utf8 tools\brand_extract.py restore C:\Cologic_Skien\db_backups\desifarm_20261209.json            dry run
    venv\Scripts\python.exe -X utf8 tools\brand_extract.py restore C:\Cologic_Skien\db_backups\desifarm_20261209.json --apply

What is saved for the brand: transport / storage agreement headers and lines (all versions), its confirmed-book row, its transport /
storage transactions and their lines, its billed_reference rows; and the shared price-book rows its lines use (add-ons, resources,
lookups, bundles) so they can be put back if missing. Restore replaces the brand's rows with the saved ones (same ids); shared rows
are only added when missing (never changed). Refused when a saved row's id is now taken by another brand. Columns added since the
export get their defaults; columns dropped since are left out.
A whole-database copy is in C:\Cologic_Skien\db_backups (pg_restore ... --clean --if-exists) when the design changes too much for this.
"""
import contextlib
import io
import json
import sys
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
with contextlib.redirect_stdout(io.StringIO()):
    import app as appmod
from sqlalchemy import text

from models import db

S = 'inventory'
# (table, primary key, how to find the brand's rows)
BRAND_TABLES = [
    ('transport_agreements', 'agreement_id', 'brand_id = :b'),
    ('warehouse_agreements', 'agreement_id', 'brand_id = :b'),
    ('transport_agreement_lines', 'line_id', f'agreement_id IN (SELECT agreement_id FROM {S}.transport_agreements WHERE brand_id = :b)'),
    ('warehouse_agreement_lines', 'line_id', f'agreement_id IN (SELECT agreement_id FROM {S}.warehouse_agreements WHERE brand_id = :b)'),
    ('agreement_books', 'brand_id', 'brand_id = :b'),
    ('transport_txns', 'txn_id', 'brand_id = :b'),
    ('transport_txn_lines', 'line_id', f'txn_id IN (SELECT txn_id FROM {S}.transport_txns WHERE brand_id = :b)'),
    ('storage_txns', 'txn_id', 'brand_id = :b'),
    ('storage_txn_lines', 'line_id', f'txn_id IN (SELECT txn_id FROM {S}.storage_txns WHERE brand_id = :b)'),
    ('billed_reference', 'ref_id', 'brand_id = :b'),
]
# shared rows the brand's lines point at (added back only when missing)
SHARED = [
    ('price_lookups', 'code', f"""code IN (SELECT incl_km FROM {S}.transport_agreement_lines UNION SELECT incl_hours FROM {S}.transport_agreement_lines
                                  UNION SELECT service FROM {S}.transport_agreement_lines UNION SELECT duration FROM {S}.transport_agreement_lines)"""),
    ('transport_resources', 'code', f'code IN (SELECT resource_code FROM {S}.transport_agreement_lines)'),
    ('transport_addons', 'code', f'code IN (SELECT addon_code FROM {S}.transport_agreement_lines)'),
    ('warehouse_addons', 'code', f'code IN (SELECT addon_code FROM {S}.warehouse_agreement_lines)'),
]
SELF_REFS = {'transport_agreement_lines': ('parent_line_id', 'prev_line_id'), 'warehouse_agreement_lines': ('parent_line_id', 'prev_line_id'),
             'transport_txn_lines': ('covered_by_line_id',), 'storage_txn_lines': ('covered_by_line_id',)}
# other tables pointing at agreement lines: cleared before the brand's lines are replaced
LINE_REFS = [('fleet_vehicles', 'agreement_line_id'), ('vehicles', 'agreement_line_id'), ('transport_trips', 'agreement_line_id'),
             ('transport_quote_lines', 'agreement_line_id'), ('transport_trips', 'txn_id')]


def x(sql, **p):
    return db.session.execute(text(sql), p).mappings().all()


def cols(table):
    return [r['column_name'] for r in x("""SELECT column_name FROM information_schema.columns WHERE table_schema = :s AND table_name = :t
                                           AND is_generated = 'NEVER' ORDER BY ordinal_position""", s=S, t=table)]


def enc(v):
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    return v


def export(brand_id, path):
    out = {'brand_id': brand_id, 'exported_at': datetime.now().isoformat(timespec='seconds'),
           'brand': dict(x(f'SELECT brand_id, brand_name, customer_code FROM {S}.brands WHERE brand_id = :b', b=brand_id)[0]),
           'tables': {}, 'shared': {}}
    for t, pk, where in BRAND_TABLES:
        out['tables'][t] = [{k: enc(v) for k, v in r.items()} for r in x(f'SELECT {", ".join(cols(t))} FROM {S}.{t} WHERE {where} ORDER BY {pk}', b=brand_id)]
    for t, key, where in SHARED:
        out['shared'][t] = [{k: enc(v) for k, v in r.items()} for r in x(f'SELECT {", ".join(cols(t))} FROM {S}.{t} WHERE {where} ORDER BY 1')]
    out['shared']['transport_bundles'] = [{k: enc(v) for k, v in r.items()} for r in x(
        f'SELECT {", ".join(cols("transport_bundles"))} FROM {S}.transport_bundles WHERE code IN (SELECT bundle_code FROM {S}.transport_agreement_lines)')]
    Path(path).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding='utf-8')
    for t, rws in {**out['tables'], **out['shared']}.items():
        print(f'  {t:28} {len(rws):5}')
    print(f"Saved {out['brand']['brand_name']} to {path}")


def restore(path, apply):
    d = json.loads(Path(path).read_text(encoding='utf-8'))
    b = d['brand_id']
    print(f"{d['brand']['brand_name']} as exported {d['exported_at']}")
    try:
        # shared rows: only when missing
        for t, rws in d['shared'].items():
            have = set(cols(t))
            key = 'code'
            added = 0
            for r in rws:
                if x(f'SELECT 1 FROM {S}.{t} WHERE {key} = :k', k=r[key]):
                    continue
                r = {k: v for k, v in r.items() if k in have}
                x(f"INSERT INTO {S}.{t} ({', '.join(r)}) VALUES ({', '.join(':' + k for k in r)}) RETURNING 1", **r)
                added += 1
            print(f'  {t:28} {added:5} added (missing)')
        # the saved ids must be free or the brand's own
        for t, pk, where in BRAND_TABLES:
            ids = [r[pk] for r in d['tables'][t]]
            if ids and pk != 'brand_id':
                other = x(f'SELECT count(*) n FROM {S}.{t} WHERE {pk} = ANY(:i) AND NOT ({where})', i=ids, b=b)[0]['n']
                if other:
                    raise SystemExit(f'{t}: {other} saved id(s) now belong to another brand: restore refused')
        # clear what points at the brand's current lines / txns, then remove the brand's rows (children first)
        lines = [r['line_id'] for r in x(f'SELECT line_id FROM {S}.transport_agreement_lines WHERE {BRAND_TABLES[2][2]}', b=b)]
        txns = [r['txn_id'] for r in x(f'SELECT txn_id FROM {S}.transport_txns WHERE brand_id = :b', b=b)]
        for t, c in LINE_REFS:
            if not x("SELECT 1 FROM information_schema.columns WHERE table_schema = :s AND table_name = :t AND column_name = :c", s=S, t=t, c=c):
                continue
            ids = txns if c == 'txn_id' else lines
            if ids:
                x(f'UPDATE {S}.{t} SET {c} = NULL WHERE {c} = ANY(:i) RETURNING 1', i=ids)
        if x("SELECT 1 FROM information_schema.columns WHERE table_schema = :s AND table_name = 'trips' AND column_name = 'txn_ids'", s=S):
            x(f'UPDATE {S}.trips SET txn_ids = NULL WHERE txn_ids && CAST(:i AS integer[]) RETURNING 1', i=txns)
        for t, pk, where in reversed(BRAND_TABLES):
            n = len(x(f'DELETE FROM {S}.{t} WHERE {where} RETURNING 1', b=b))
            print(f'  {t:28} {n:5} removed')
        for t, pk, where in BRAND_TABLES:
            have = set(cols(t))
            refs = [c for c in SELF_REFS.get(t, ()) if c in have]   # rows point at rows of the same table: those go in first
            todo, done = list(d['tables'][t]), set()
            ids = {r[pk] for r in todo}
            while todo:
                ready = [r for r in todo if all(r.get(c) is None or r[c] not in ids or r[c] in done for c in refs)]
                if not ready:
                    raise SystemExit(f'{t}: rows point at each other in a loop')
                for r in ready:
                    row = {k: v for k, v in r.items() if k in have}
                    x(f"INSERT INTO {S}.{t} ({', '.join(row)}) VALUES ({', '.join(':' + k for k in row)}) RETURNING 1", **row)
                    done.add(r[pk])
                todo = [r for r in todo if r[pk] not in done]
            if pk != 'brand_id':
                x(f"SELECT setval(pg_get_serial_sequence('{S}.{t}', '{pk}'), GREATEST((SELECT COALESCE(max({pk}), 1) FROM {S}.{t}), 1))")
            print(f"  {t:28} {len(d['tables'][t]):5} restored")
        if apply:
            db.session.commit(); print('Restored.')
        else:
            db.session.rollback(); print('Dry run: rolled back.')
    except BaseException:
        db.session.rollback()
        raise


def main():
    a = sys.argv[1:]
    with appmod.app.app_context():
        if a[:1] == ['export'] and len(a) >= 3:
            export(int(a[1]), a[2])
        elif a[:1] == ['restore'] and len(a) >= 2:
            restore(a[1], '--apply' in a)
        else:
            print(__doc__)


if __name__ == '__main__':
    main()
