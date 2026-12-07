"""Import the price book master data (forms/Cologic_Master_Data.xlsx) into the local CoLo DB, one table at a time.

    backend\\venv\\Scripts\\python.exe -X utf8 backend\\tools\\master_import.py <table>            # dry run (default)
    backend\\venv\\Scripts\\python.exe -X utf8 backend\\tools\\master_import.py <table> --apply    # backup, import, write app ids back

Tables, in foreign-key order (docs/price_book_schema.md §3): cities_warehouses, categories, lookups, customers, transport_resources, transport_addons, service_terms, transport_bundles, transport_city_rates, transport_agreements, warehouse_resources, warehouse_addons, warehouse_bundles, warehouse_city_rates, storage_capacity, warehouse_agreements, ...
New rows get the next id after the table's highest (user, 2026-12-06: no more Total Sync). Catch-up / Replay still upsert
cities, brands, warehouses and vehicles from live by id, so a row live later creates with the same id would overwrite ours.
"""
import argparse
import datetime
import decimal
import os
import shutil
import subprocess
import sys

import openpyxl
import psycopg2
from dotenv import load_dotenv

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
XLSX = os.path.join(ROOT, 'forms', 'Cologic_Master_Data.xlsx')
BACKUPS = r'C:\Cologic_Skien\db_backups'
PG_DUMP = r'C:\Program Files\PostgreSQL\17\bin\pg_dump.exe'
GO_LIVE = datetime.date(2026, 11, 1)   # from_date of the imported rates and agreements (user, 2026-12-06)

load_dotenv(os.path.join(ROOT, 'backend', '.env'))


def connect():
    return psycopg2.connect(host=os.getenv('DB_HOST'), port=os.getenv('DB_PORT') or 5432, dbname=os.getenv('DB_NAME'),
                            user=os.getenv('DB_USER'), password=os.getenv('DB_PASSWORD'))


def sheet(wb, title):
    ws = wb[title]
    rows = list(ws.iter_rows(values_only=True))
    head = list(rows[0])
    return ws, head, [dict(zip(head, r)) for r in rows[1:] if any(v not in (None, '') for v in r)]


def backup(tables):
    cn = connect(); cur = cn.cursor()
    tables = [t for t in tables if (cur.execute('SELECT to_regclass(%s)', (t,)) or cur.fetchone()[0])]
    cn.close()
    if not tables:
        print('backup: nothing to back up (new tables)'); return
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    out = os.path.join(BACKUPS, f"before_master_{'_'.join(t.split('.')[-1] for t in tables)}_{stamp}.dump")
    env = dict(os.environ, PGPASSWORD=os.getenv('DB_PASSWORD') or '')
    args = [PG_DUMP, '-h', os.getenv('DB_HOST'), '-p', str(os.getenv('DB_PORT') or 5432), '-U', os.getenv('DB_USER'), '-Fc', '-f', out]
    for t in tables:
        args += ['-t', t]
    subprocess.run(args + [os.getenv('DB_NAME')], check=True, env=env)
    print('backup:', out)


def next_local_id(cur, table, col):
    cur.execute(f'SELECT COALESCE(MAX({col}), 0) + 1 FROM {table}')
    return cur.fetchone()[0]


# ------------------------------------------------------------------ 1. cities + warehouses
def cities_warehouses(cur, wb, report):
    """Cities and Cologic's own warehouses: the mapped ones must match the app; new ones are inserted (next id after the table's highest)."""
    _ws, _h, cities = sheet(wb, 'Shared · Cities')
    _ws2, _h2, whs = sheet(wb, 'Shared · Warehouses')
    cur.execute('SELECT city_id, city_name FROM inventory.cities')
    app_c = dict(cur.fetchall())
    cur.execute("SELECT warehouse_id, warehouse_name, warehouse_parent_city_id, wh_type FROM inventory.warehouses")
    app_w = {r[0]: r[1:] for r in cur.fetchall()}
    city_id = {}
    for c in cities:
        cid = c['app_city_id']
        if isinstance(cid, int):
            if cid not in app_c:
                report.append(('cities', c['city'], 'NOT MAPPED: app city %s missing' % cid)); continue
            city_id[c['city']] = cid
            report.append(('cities', c['city'], 'unchanged (app %s %s)' % (cid, app_c[cid])))
        else:
            hit = [k for k, v in app_c.items() if (v or '').strip().lower() == c['city'].lower()]
            if hit:
                city_id[c['city']] = hit[0]; report.append(('cities', c['city'], 'already in the app as %s' % hit[0])); continue
            new = next_local_id(cur, 'inventory.cities', 'city_id')
            cur.execute("INSERT INTO inventory.cities (city_id, city_name, country, is_active) VALUES (%s, %s, 'India', true)", (new, c['city']))
            city_id[c['city']] = new; app_c[new] = c['city']
            report.append(('cities', c['city'], 'INSERT id %s' % new, ('app_city_id', c, new)))
    for w in whs:
        wid = w['app_warehouse_id']
        if isinstance(wid, int):
            a = app_w.get(wid)
            if not a:
                report.append(('warehouses', w['warehouse'], 'NOT MAPPED: app warehouse %s missing' % wid)); continue
            ok = (a[0] or '').strip() == (w['name'] or '').strip() and a[1] == w['app_city_id'] and a[2] == 'own'
            report.append(('warehouses', w['warehouse'], ('unchanged' if ok else 'DIFFERS: app has %r' % (a,)) + ' (app %s)' % wid))
        else:
            cid = city_id.get(w['city'])
            if not cid:
                report.append(('warehouses', w['warehouse'], 'SKIPPED: city %s not in the app' % w['city'])); continue
            hit = [k for k, v in app_w.items() if (v[0] or '').strip().lower() == (w['name'] or '').strip().lower() and v[2] == 'own']
            if hit:
                report.append(('warehouses', w['warehouse'], 'already in the app as %s' % hit[0], ('app_warehouse_id', w, hit[0]), ('app_city_id', w, cid))); continue
            new = next_local_id(cur, 'inventory.warehouses', 'warehouse_id')
            cur.execute("INSERT INTO inventory.warehouses (warehouse_id, warehouse_name, wh_type, warehouse_parent_city_id) VALUES (%s, %s, 'own', %s)",
                        (new, w['name'], cid))
            report.append(('warehouses', w['warehouse'], 'INSERT id %s (city %s)' % (new, cid), ('app_warehouse_id', w, new), ('app_city_id', w, cid)))
    return {'Shared · Cities': ('city', cities), 'Shared · Warehouses': ('warehouse', whs)}


def run_migration(cur, name):
    """Apply a migrations/*.sql file inside the import's transaction (they are written to be re-runnable)."""
    cur.execute(open(os.path.join(ROOT, 'migrations', name), encoding='utf8').read())


# ------------------------------------------------------------------ 2. categories
CATEGORY_ALIASES = {'WH': ['warehousing', 'storage'], 'T': ['transportation', 'transport']}


def categories(cur, wb, report):
    """Service categories get a code (T / WH) and the sheet's name; matched by code, else by name (WH = the old "Storage")."""
    _ws, _h, cats = sheet(wb, 'Shared · Categories')
    run_migration(cur, '006_master_categories.sql')
    cur.execute('SELECT service_cat_id, service_cat_name, code FROM inventory.servicecategories')
    app = cur.fetchall()
    for c in cats:
        hit = [r for r in app if r[2] == c['category']] or               [r for r in app if (r[1] or '').strip().lower() in CATEGORY_ALIASES.get(c['category'], [c['name'].lower()])]
        if len(hit) > 1:
            report.append(('categories', c['category'], 'NOT MAPPED: several app categories match %r' % [h[1] for h in hit])); continue
        if hit:
            cid, name, code = hit[0]
            if name == c['name'] and code == c['category']:
                report.append(('categories', c['category'], 'unchanged (app %s)' % cid)); continue
            cur.execute('UPDATE inventory.servicecategories SET code = %s, service_cat_name = %s WHERE service_cat_id = %s', (c['category'], c['name'], cid))
            report.append(('categories', c['category'], 'UPDATE app %s: %r -> %r, code %s' % (cid, name, c['name'], c['category'])))
        else:
            cur.execute("SELECT pg_advisory_xact_lock(hashtext('servicecategories_id'))")
            new = next_local_id(cur, 'inventory.servicecategories', 'service_cat_id')
            cur.execute('INSERT INTO inventory.servicecategories (service_cat_id, service_cat_name, code, is_active) VALUES (%s, %s, %s, true)', (new, c['name'], c['category']))
            report.append(('categories', c['category'], 'INSERT id %s' % new))
    for r in app:
        if r[2] is None and not any(r in [h for h in app if (h[1] or '').strip().lower() in CATEGORY_ALIASES.get(c['category'], [])] for c in cats):
            report.append(('categories', '-', 'left as is: app %s %s (old items)' % (r[0], r[1])))
    return {}


# ------------------------------------------------------------------ 3. lookups
def lookups(cur, wb, report):
    """price_lookups (new): upsert by code; rows no longer in the sheet are deactivated (kept for references)."""
    _ws, _h, rows = sheet(wb, 'Shared · Lookups')
    run_migration(cur, '007_price_lookups.sql')
    cols = ['kind', 'name', 'value', 'per', 'applies_to', 'needs_contract', 'rank', 'note', 'is_active']
    cur.execute(f"SELECT code, {', '.join(cols)} FROM inventory.price_lookups")
    app = {r[0]: dict(zip(cols, r[1:])) for r in cur.fetchall()}
    seen = set()
    for r in rows:
        code = str(r['code']).strip(); seen.add(code)
        want = {'kind': r['kind'], 'name': str(r['name']).strip(), 'value': r['value'] if r['value'] not in ('', None) else None,
                'per': r['per'] or None, 'applies_to': [x.strip() for x in str(r['applies_to']).split(',')] if r['applies_to'] else None,
                'needs_contract': str(r['needs_contract'] or '').strip().lower() in ('yes', 'true', '1'), 'rank': r['rank'],
                'note': r['note'] or None, 'is_active': True}
        have = app.get(code)
        if have is None:
            cur.execute(f"INSERT INTO inventory.price_lookups (code, {', '.join(cols)}) VALUES (%s{', %s' * len(cols)}) RETURNING lookup_id",
                        [code] + [want[c] for c in cols])
            report.append(('lookups', code, 'INSERT id %s (%s %s)' % (cur.fetchone()[0], want['kind'], want['name'])))
            continue
        diff = [c for c in cols if (float(have[c]) if c == 'value' and have[c] is not None else have[c]) != (float(want[c]) if c == 'value' and want[c] is not None else want[c])]
        if not diff:
            report.append(('lookups', code, 'unchanged')); continue
        cur.execute(f"UPDATE inventory.price_lookups SET {', '.join(c + ' = %s' for c in diff)}, updated_at = now() WHERE code = %s", [want[c] for c in diff] + [code])
        report.append(('lookups', code, 'UPDATE ' + ', '.join(diff)))
    for code, have in app.items():
        if code not in seen and have['is_active']:
            cur.execute('UPDATE inventory.price_lookups SET is_active = false, updated_at = now() WHERE code = %s', (code,))
            report.append(('lookups', code, 'DEACTIVATE (not in the sheet)'))
    return {}


# ------------------------------------------------------------------ 4. customers
def customers(cur, wb, report):
    """Customers = brands: linked ones get their code / GSTIN / accounts; new ones become brands (next id after the highest)."""
    _ws, _h, rows = sheet(wb, 'Shared · Customers')
    run_migration(cur, '008_brand_billing.sql')
    cur.execute('SELECT brand_id, brand_name, customer_code, billing_gstin, billing_accounts FROM inventory.brands')
    app = {r[0]: r[1:] for r in cur.fetchall()}
    by_code = {v[1]: k for k, v in app.items() if v[1]}
    for r in rows:
        code = r['customer']; name = (r['name'] or '').strip()
        gst = (r['gstin'] or '').strip() or None
        acc = [x.strip() for x in str(r['accounts']).split(';') if x.strip()] if r['accounts'] else None
        bid = r['app_brand_id'] if isinstance(r['app_brand_id'], int) else by_code.get(code)
        if bid is None:
            hit = [k for k, v in app.items() if (v[0] or '').strip().lower() == name.lower()]
            if len(hit) == 1:
                bid = hit[0]
        if bid is not None:
            if bid not in app:
                report.append(('customers', code, 'NOT MAPPED: brand %s missing' % bid)); continue
            have = app[bid]
            if (have[0] or '').strip().lower() != name.lower():
                report.append(('customers', code, 'name differs: app %r, sheet %r (app name kept)' % (have[0], name)))
            other = by_code.get(code)
            if other is not None and other != bid:
                report.append(('customers', code, 'NOT MAPPED: code already on brand %s' % other)); continue
            want = (code, gst, acc)
            if tuple(have[1:]) == want:
                report.append(('customers', code, 'unchanged (brand %s)' % bid)); continue
            cur.execute('UPDATE inventory.brands SET customer_code = %s, billing_gstin = %s, billing_accounts = %s WHERE brand_id = %s', want + (bid,))
            report.append(('customers', code, 'UPDATE brand %s %s' % (bid, have[0]), ('app_brand_id', r, bid)))
        else:
            new = next_local_id(cur, 'inventory.brands', 'brand_id')
            cur.execute('INSERT INTO inventory.brands (brand_id, brand_name, active, customer_code, billing_gstin, billing_accounts) VALUES (%s, %s, true, %s, %s, %s)',
                        (new, name, code, gst, acc))
            app[new] = (name, code, gst, acc); by_code[code] = new
            report.append(('customers', code, 'INSERT brand %s %s' % (new, name), ('app_brand_id', r, new), ('status', r, 'linked')))
    return {'Shared · Customers': ('customer', rows)}


# ------------------------------------------------------------------ generic upsert by code (new local tables)
def upsert_by_code(cur, table, rows, cols, report, label):
    """rows: [(code, {col: value})]. Insert / update by code; codes no longer in the sheet are deactivated."""
    cur.execute(f"SELECT code, {', '.join(cols)}, is_active FROM {table}")
    app = {r[0]: dict(zip(cols + ['is_active'], r[1:])) for r in cur.fetchall()}
    norm = same
    seen = set()
    for code, want in rows:
        seen.add(code); have = app.get(code)
        if have is None:
            cur.execute(f"INSERT INTO {table} (code, {', '.join(cols)}) VALUES (%s{', %s' * len(cols)})", [code] + [want[c] for c in cols])
            report.append((label, code, 'INSERT')); continue
        diff = [c for c in cols if norm(have[c]) != norm(want[c])] + (['is_active'] if not have['is_active'] else [])
        if not diff:
            report.append((label, code, 'unchanged')); continue
        sets = [c + ' = %s' for c in diff if c != 'is_active'] + (['is_active = true'] if 'is_active' in diff else [])
        cur.execute(f"UPDATE {table} SET {', '.join(sets)}, updated_at = now() WHERE code = %s", [want[c] for c in diff if c != 'is_active'] + [code])
        report.append((label, code, 'UPDATE ' + ', '.join(diff)))
    for code, have in app.items():
        if code not in seen and have['is_active']:
            cur.execute(f'UPDATE {table} SET is_active = false, updated_at = now() WHERE code = %s', (code,))
            report.append((label, code, 'DEACTIVATE (not in the sheet)'))


def same(v):
    """Comparable value: numbers (int / float / Decimal from the DB) rounded, dates as text."""
    if isinstance(v, bool) or v is None:
        return v
    if isinstance(v, (int, float, decimal.Decimal)):
        return round(float(v), 6)
    return v.isoformat() if hasattr(v, 'isoformat') else v


def codes(v):
    return [x.strip() for x in str(v).replace(';', ',').split(',') if x.strip()] if v not in (None, '') else None


def blank(v):
    return None if v in (None, '') else v


def check_lookups(cur, wanted, kind, report, label):
    """Every code must be an active price_lookups row of that kind."""
    cur.execute('SELECT code FROM inventory.price_lookups WHERE kind = %s AND is_active', (kind,))
    have = {r[0] for r in cur.fetchall()}
    for owner, cs in wanted:
        for c in cs or []:
            if c not in have:
                report.append((label, owner, f'NOT MAPPED: {kind} {c} is not in price_lookups'))


# ------------------------------------------------------------------ 5a. transport resources
def transport_resources(cur, wb, report):
    """Vehicle sizes. "Not stated" (a placeholder for bills that name no vehicle) is left out."""
    _ws, _h, rows = sheet(wb, 'Transport · Resources')
    run_migration(cur, '009_transport_resources.sql')
    cols = ['name', 'counted_in', 'uses_temperature', 'durations', 'payload_kg', 'inside', 'per_km', 'per_hour', 'rank', 'note']
    out = []
    for r in rows:
        if str(r['name']).strip().lower() == 'not stated':
            report.append(('t_resources', r['resource'], 'left out: placeholder "Not stated"')); continue
        out.append((r['resource'], {'name': str(r['name']).strip(), 'counted_in': r['counted_in'] or 'vehicles',
                                    'uses_temperature': str(r['uses_temperature'] or '').lower() in ('yes', 'true', '1'),
                                    'durations': codes(r['durations']), 'payload_kg': blank(r['payload_kg']), 'inside': blank(r['inside']),
                                    'per_km': blank(r['per_km']), 'per_hour': blank(r['per_hour']), 'rank': blank(r['rank']), 'note': blank(r['note'])}))
    check_lookups(cur, [(c, w['durations']) for c, w in out], 'duration', report, 't_resources')
    upsert_by_code(cur, 'inventory.transport_resources', out, cols, report, 't_resources')
    return {}


# ------------------------------------------------------------------ 5b. transport add-ons (6b: warehouse add-ons use the same shape)
ADDON_COLS = ['name', 'unit', 'pricing_type', 'own_line', 'needs_contract', 'only_duration', 'is_common', 'note']


def addon_rows(cur, rows, report, label):
    yes = lambda v: str(v or '').strip().lower() in ('yes', 'true', '1')   # noqa: E731
    out = [(r['addon'], {'name': str(r['name']).strip(), 'unit': None if not r['unit'] or str(r['unit']).startswith('(') else str(r['unit']).strip(),
                         'pricing_type': r['pricing_type'], 'own_line': yes(r['own_line']), 'needs_contract': yes(r['needs_contract']),
                         'only_duration': blank(r['only_duration']), 'is_common': yes(r['is_common']), 'note': blank(r['note'])}) for r in rows]
    check_lookups(cur, [(c, [w['only_duration']] if w['only_duration'] else []) for c, w in out], 'duration', report, label)
    for c, w in out:
        if w['pricing_type'] not in ('rate', 'market'):
            report.append((label, c, 'NOT MAPPED: pricing_type %r' % w['pricing_type']))
    return out


def transport_addons(cur, wb, report):
    _ws, _h, rows = sheet(wb, 'Transport · Add-ons')
    run_migration(cur, '010_transport_addons.sql')
    upsert_by_code(cur, 'inventory.transport_addons', addon_rows(cur, rows, report, 't_addons'), ADDON_COLS, report, 't_addons')
    return {}


# ------------------------------------------------------------------ 5c. service terms
def service_terms(cur, wb, report):
    """Keyed on service × duration; each code is checked against its lookup kind."""
    _ws, _h, rows = sheet(wb, 'Transport · Service terms')
    run_migration(cur, '011_service_terms.sql')
    for col, kind in [('service', 'service'), ('duration', 'duration'), ('incl_km', 'included_km'), ('incl_hours', 'included_hours')]:
        check_lookups(cur, [(f"{r['service']}×{r['duration']}", [r[col]]) for r in rows], kind, report, 'svc_terms')
    if any(x[2].startswith('NOT MAPPED') for x in report):
        return {}
    cur.execute('SELECT service, duration, incl_km, incl_hours, note, is_active FROM inventory.service_terms')
    app = {(r[0], r[1]): r[2:] for r in cur.fetchall()}
    seen = set()
    for r in rows:
        k = (r['service'], r['duration']); seen.add(k); want = (r['incl_km'], r['incl_hours'], blank(r['note']), True)
        if k not in app:
            cur.execute('INSERT INTO inventory.service_terms (service, duration, incl_km, incl_hours, note) VALUES (%s, %s, %s, %s, %s)', k + want[:3])
            report.append(('svc_terms', '×'.join(k), 'INSERT %s / %s' % want[:2]))
        elif tuple(app[k]) != want:
            cur.execute('UPDATE inventory.service_terms SET incl_km = %s, incl_hours = %s, note = %s, is_active = true, updated_at = now() WHERE service = %s AND duration = %s', want[:3] + k)
            report.append(('svc_terms', '×'.join(k), 'UPDATE %s / %s' % want[:2]))
        else:
            report.append(('svc_terms', '×'.join(k), 'unchanged'))
    for k, v in app.items():
        if k not in seen and v[3]:
            cur.execute('UPDATE inventory.service_terms SET is_active = false, updated_at = now() WHERE service = %s AND duration = %s', k)
            report.append(('svc_terms', '×'.join(k), 'DEACTIVATE (not in the sheet)'))
    return {}


# ------------------------------------------------------------------ 5d. transport bundles + components
def bundles(cur, wb, report, group, table, comp_table, components, resource_table, label):
    """Bundles by code, components replaced per bundle. Checks: every component present, codes exist (right lookup kind),
    no two bundles with the same combination. 'October: …' notes are working history and are not imported."""
    _ws, _h, brows = sheet(wb, f'{group} · Bundles')
    _ws2, _h2, crows = sheet(wb, f'{group} · Bundle components')
    kinds = {'service': 'service', 'duration': 'duration', 'temperature': 'temperature'}
    cur.execute('SELECT code, kind FROM inventory.price_lookups WHERE is_active'); lk = dict(cur.fetchall())
    cur.execute(f'SELECT code FROM {resource_table} WHERE is_active'); res = {r[0] for r in cur.fetchall()}
    comp = {}
    for c in crows:
        comp.setdefault(c['bundle'], {})[c['component']] = str(c['code']).strip()
    combos = {}
    for b in brows:
        cs = comp.get(b['bundle'], {})
        missing = [k for k in components if k not in cs]
        if missing:
            report.append((label, b['bundle'], 'NOT MAPPED: missing ' + ', '.join(missing)))
        for k, v in cs.items():
            if k not in components:
                report.append((label, b['bundle'], f'NOT MAPPED: unknown component {k}'))
            elif k == 'resource' and v not in res:
                report.append((label, b['bundle'], f'NOT MAPPED: resource {v} not imported'))
            elif k != 'resource' and lk.get(v) != kinds[k]:
                report.append((label, b['bundle'], f'NOT MAPPED: {k} {v} is not a {kinds[k]} lookup'))
        key = tuple(cs.get(k) for k in components)
        if key in combos:
            report.append((label, b['bundle'], f'NOT MAPPED: same combination as {combos[key]}'))
        combos[key] = b['bundle']
    for x in set(comp) - {b['bundle'] for b in brows}:
        report.append((label, x, 'NOT MAPPED: components for a bundle not in the Bundles sheet'))
    if any(x[2].startswith('NOT MAPPED') for x in report):
        return {}
    note = lambda n: None if not n or str(n).startswith('October:') else n   # noqa: E731
    upsert_by_code(cur, table, [(b['bundle'], {'name': str(b['name']).strip(), 'note': note(b['note'])}) for b in brows], ['name', 'note'], report, label)
    cur.execute(f'SELECT code, bundle_id FROM {table}'); ids = dict(cur.fetchall())
    for b in brows:
        bid = ids[b['bundle']]
        cur.execute(f'SELECT component, COALESCE(resource_code, lookup_code) FROM {comp_table} WHERE bundle_id = %s', (bid,))
        have = dict(cur.fetchall()); want = comp[b['bundle']]
        if have == want:
            continue
        cur.execute(f'DELETE FROM {comp_table} WHERE bundle_id = %s', (bid,))
        for k, v in want.items():
            cur.execute(f'INSERT INTO {comp_table} (bundle_id, component, lookup_code, resource_code) VALUES (%s, %s, %s, %s)',
                        (bid, k, None if k == 'resource' else v, v if k == 'resource' else None))
        report.append((label, b['bundle'], 'components ' + ('set' if not have else 'replaced') + ': ' + ' '.join(want[k] for k in components)))
    return {}


def transport_bundles(cur, wb, report):
    run_migration(cur, '012_transport_bundles.sql')
    return bundles(cur, wb, report, 'Transport', 'inventory.transport_bundles', 'inventory.transport_bundle_components',
                   ['service', 'duration', 'resource', 'temperature'], 'inventory.transport_resources', 't_bundles')


# ------------------------------------------------------------------ 5e. transport city rates
def city_ids(cur):
    cur.execute('SELECT city_id, city_name FROM inventory.cities')
    return {(n or '').strip().lower(): i for i, n in cur.fetchall()}


def clean_note(n):
    """Drop the form's working warnings (after a ⚠); keep the business note."""
    if not n:
        return None
    n = str(n).split('⚠')[0].strip(' ·')
    return n or None


def transport_city_rates(cur, wb, report):
    """One dated row per rate x city, from GO_LIVE, open-ended. Rows still on their first from_date (= GO_LIVE) are updated in
    place on a re-run (initial load); later changes are made in CoLo as new dated rows. Empty amounts are skipped."""
    _ws, _h, rows = sheet(wb, 'Transport · City rates')
    run_migration(cur, '013_transport_city_rates.sql')
    cities = city_ids(cur)
    name = {v: k for k, v in cities.items()}
    proper = {}
    for r in rows:
        if str(r['city']).strip().lower() in cities:
            proper[cities[str(r['city']).strip().lower()]] = str(r['city']).strip()
    cur.execute('SELECT code, kind FROM inventory.price_lookups WHERE is_active'); lk = dict(cur.fetchall())
    cur.execute('SELECT code FROM inventory.transport_resources WHERE is_active'); res = {r[0] for r in cur.fetchall()}
    cur.execute('SELECT code FROM inventory.transport_addons WHERE is_active'); add = {r[0] for r in cur.fetchall()}
    cols = ['service', 'duration', 'resource_code', 'temperature', 'addon_code', 'amount', 'unit', 'rate_basis', 'extra_km_rate', 'extra_hour_rate', 'note']
    want, defn = {}, {}
    for r in rows:
        tag = f"{r['rate']} {r['city']}"
        if r['amount'] in (None, ''):
            report.append(('t_rates', tag, 'skipped: no rate in this city')); continue
        cid = cities.get(str(r['city']).strip().lower())
        if not cid:
            report.append(('t_rates', tag, 'NOT MAPPED: city')); continue
        w = {'service': blank(r['service']), 'duration': blank(r['duration']), 'resource_code': blank(r['resource']),
             'temperature': blank(r['temperature']), 'addon_code': blank(r['addon']), 'amount': r['amount'], 'unit': blank(r['unit']),
             'rate_basis': r['rate_basis'], 'extra_km_rate': blank(r['extra_km_rate']), 'extra_hour_rate': blank(r['extra_hour_rate']),
             'note': clean_note(r['note'])}
        for col in ('service', 'duration', 'temperature'):
            if w[col] and lk.get(w[col]) != col:
                report.append(('t_rates', r['rate'], f'NOT MAPPED: {col} {w[col]}'))
        if w['resource_code'] and w['resource_code'] not in res:
            report.append(('t_rates', r['rate'], f"NOT MAPPED: resource {w['resource_code']}"))
        if w['addon_code'] and w['addon_code'] not in add:
            report.append(('t_rates', r['rate'], f"NOT MAPPED: add-on {w['addon_code']}"))
        if w['rate_basis'] not in ('unit', 'per_km'):
            report.append(('t_rates', r['rate'], f"NOT MAPPED: rate_basis {w['rate_basis']}"))
        d = tuple(w[c] for c in ('service', 'duration', 'resource_code', 'temperature', 'addon_code'))
        if defn.setdefault(r['rate'], d) != d:
            report.append(('t_rates', r['rate'], 'NOT MAPPED: the same rate code describes different things'))
        if (r['rate'], cid) in want:
            report.append(('t_rates', tag, 'NOT MAPPED: twice in the sheet'))
        want[(r['rate'], cid)] = w
    if any(x[2].startswith('NOT MAPPED') for x in report):
        return {}
    cur.execute(f"SELECT city_rate_id, rate_code, city_id, from_date, {', '.join(cols)} FROM inventory.transport_city_rates WHERE to_date IS NULL")
    have = {(r[1], r[2]): (r[0], r[3], dict(zip(cols, r[4:]))) for r in cur.fetchall()}
    norm = same
    for (code, cid), w in want.items():
        tag = f'{code} {proper.get(cid, cid)}'
        h = have.get((code, cid))
        if not h:
            cur.execute(f"INSERT INTO inventory.transport_city_rates (rate_code, city_id, from_date, {', '.join(cols)}) "
                        f"VALUES (%s, %s, %s{', %s' * len(cols)})", [code, cid, GO_LIVE] + [w[c] for c in cols])
            report.append(('t_rates', tag, f"INSERT {w['amount']} from {GO_LIVE}")); continue
        diff = [c for c in cols if norm(h[2][c]) != norm(w[c])]
        if not diff:
            report.append(('t_rates', tag, 'unchanged')); continue
        if h[1] != GO_LIVE:
            report.append(('t_rates', tag, f"NOT MAPPED: differs ({', '.join(diff)}) but was changed in CoLo since go-live: change it there")); continue
        cur.execute(f"UPDATE inventory.transport_city_rates SET {', '.join(c + ' = %s' for c in diff)}, updated_at = now() WHERE city_rate_id = %s",
                    [w[c] for c in diff] + [h[0]])
        report.append(('t_rates', tag, 'UPDATE ' + ', '.join(diff)))
    for k, h in have.items():
        if k not in want and h[1] == GO_LIVE:
            cur.execute('DELETE FROM inventory.transport_city_rates WHERE city_rate_id = %s', (h[0],))
            report.append(('t_rates', f'{k[0]} {name.get(k[1], k[1])}', 'DELETE (no longer in the sheet; initial load)'))
    # bundles without a city rate somewhere: a note only (agreements may carry an agreed rate)
    cur.execute("SELECT b.code, c.component, COALESCE(c.resource_code, c.lookup_code) FROM inventory.transport_bundles b "
                "JOIN inventory.transport_bundle_components c USING (bundle_id) WHERE b.is_active")
    comp = {}
    for code, k, v in cur.fetchall():
        comp.setdefault(code, {})[k] = v
    for code, d in sorted(comp.items()):
        key = (d.get('service'), d.get('duration'), d.get('resource'), d.get('temperature'), None)
        cs = sorted(proper[cid] for (rc, cid) in want if defn.get(rc) == key)
        if len(cs) < len({cid for _rc, cid in want}):
            report.append(('t_rates', code, 'note: bundle has a city rate in ' + (', '.join(cs) if cs else 'no city')))
    return {}


# ------------------------------------------------------------------ 5f. transport agreements (headers + lines)
def number(v, report, label, owner):
    """A number, or a plain arithmetic formula typed in the form (=10000/21.67)."""
    if v in (None, ''):
        return None
    if isinstance(v, (int, float)):
        return v
    t = str(v).strip().lstrip('=').replace(',', '')
    if t and all(ch in '0123456789.+-*/() ' for ch in t):
        try:
            val = round(eval(t, {'__builtins__': {}}, {}), 4)   # noqa: S307 (digits and operators only)
            report.append((label, owner, f'note: formula {v} -> {val}'))
            return val
        except Exception:   # noqa: BLE001
            pass
    report.append((label, owner, f'NOT MAPPED: not a number {v!r}'))
    return None


def place(v):
    v = blank(v)
    return v if v is None else (str(v).strip()[:1].upper() + str(v).strip()[1:])


def agreement_headers(cur, rows, report, label, table):
    """Headers by code: customer code -> brand, form warehouse key -> app warehouse. Returns {header code: agreement_id}."""
    cur.execute('SELECT customer_code, brand_id FROM inventory.brands WHERE customer_code IS NOT NULL'); brand = dict(cur.fetchall())
    whs = WAREHOUSES.get('map') or {}
    out = []
    for h in rows:
        b, w = brand.get(h['customer']), whs.get(h['warehouse'])
        if not b or not w:
            report.append((label, h['header'], f"NOT MAPPED: {'customer ' + str(h['customer']) if not b else ''} {'warehouse ' + str(h['warehouse']) if not w else ''}".strip())); continue
        out.append((h['header'], {'brand_id': b, 'warehouse_id': w, 'start_date': blank(h['start']), 'end_date': blank(h['end']), 'penalty': blank(h['penalty'])}))
    if any(x[2].startswith('NOT MAPPED') for x in report):
        return None
    upsert_by_code(cur, table, out, ['brand_id', 'warehouse_id', 'start_date', 'end_date', 'penalty'], report, label)
    cur.execute(f'SELECT code, agreement_id FROM {table}')
    return dict(cur.fetchall())


WAREHOUSES = {}


def load_warehouse_map(wb):
    """Form warehouse key (W01 ...) -> app warehouse id, from the Shared sheet."""
    _ws, _h, whs = sheet(wb, 'Shared · Warehouses')
    WAREHOUSES['map'] = {w['warehouse']: w['app_warehouse_id'] for w in whs if isinstance(w['app_warehouse_id'], int)}


AGREEMENT_MODELS = {
    'Transport': {'label': 't_agree', 'migration': '014_transport_agreements.sql', 'prefix': 'transport', 'other': 'warehouse',
                  'extra': ['service', 'trip_km', 'from_city', 'to_city', 'incl_km', 'incl_hours'],
                  'lookups': [('service', 'service'), ('duration', 'duration'), ('temperature', 'temperature'),
                              ('incl_km', 'included_km'), ('incl_hours', 'included_hours')]},
    'Warehouse': {'label': 'w_agree', 'migration': '020_warehouse_agreements.sql', 'prefix': 'warehouse', 'other': 'transport',
                  'extra': ['per'],
                  'lookups': [('duration', 'duration'), ('temperature', 'temperature')]},
}


def agreements(cur, wb, report, group):
    """Headers by code; lines by agreement_no (main lines first, then add-ons with their parent). An agreement number may not
    also be used in the other model. Lines gone from the sheet are deactivated."""
    m = AGREEMENT_MODELS[group]
    label, pre = m['label'], m['prefix']
    _ws, _h, hrows = sheet(wb, f'{group} · Agreement headers')
    _ws2, _h2, lrows = sheet(wb, f'{group} · Agreement lines')
    run_migration(cur, m['migration'])
    load_warehouse_map(wb)
    ids = agreement_headers(cur, hrows, report, label, f'inventory.{pre}_agreements')
    if ids is None:
        return {}
    cur.execute('SELECT code, kind FROM inventory.price_lookups WHERE is_active')
    lk = dict(cur.fetchall())
    known = {}
    for col, t in [('bundle_code', 'bundles'), ('resource_code', 'resources'), ('addon_code', 'addons')]:
        cur.execute(f'SELECT code FROM inventory.{pre}_{t} WHERE is_active')
        known[col] = {r[0] for r in cur.fetchall()}
    other = set()
    cur.execute('SELECT to_regclass(%s)', (f"inventory.{m['other']}_agreement_lines",))
    if cur.fetchone()[0]:
        cur.execute(f"SELECT agreement_no FROM inventory.{m['other']}_agreement_lines")
        other = {r[0] for r in cur.fetchall()}
    header_of = {ln['agreement_no']: ln['header'] for ln in lrows}
    cols = ['agreement_id', 'kind', 'line_type', 'bundle_code', 'duration', 'resource_code', 'temperature', 'addon_code',
            'commit_qty', 'rate', 'billing_cycle', 'discount_perc', 'discount_ref_rate', 'note'] + m['extra']
    out = []
    for ln in lrows:
        no = ln['agreement_no']
        if ln['header'] not in ids:
            report.append((label, no, f"NOT MAPPED: header {ln['header']}"))
            continue
        if no in other:
            report.append((label, no, f"NOT MAPPED: {no} is also a {m['other']} agreement"))
            continue
        w = {'agreement_id': ids[ln['header']], 'kind': ln['kind'], 'line_type': ln['line_type'], 'bundle_code': blank(ln['bundle']),
             'duration': blank(ln['duration']), 'resource_code': blank(ln['resource']), 'temperature': blank(ln['temperature']),
             'addon_code': blank(ln['addon']), 'commit_qty': number(ln['commit_qty'], report, label, no),
             'rate': number(ln['rate'], report, label, no), 'billing_cycle': ln['billing_cycle'],
             'discount_perc': number(ln['discount_perc'], report, label, no),
             'discount_ref_rate': number(ln['discount_ref_rate'], report, label, no), 'note': blank(ln['note'])}
        for c in m['extra']:
            v = ln.get(c)
            w[c] = number(v, report, label, no) if c == 'trip_km' else place(v) if c in ('from_city', 'to_city') else blank(v)
        for col, kind in m['lookups']:
            if w[col] and lk.get(w[col]) != kind:
                report.append((label, no, f'NOT MAPPED: {col} {w[col]}'))
        for col, codeset in known.items():
            if w[col] and w[col] not in codeset:
                report.append((label, no, f'NOT MAPPED: {col} {w[col]}'))
        if ln['line_type'] == 'addon':
            if not ln['parent'] or header_of.get(ln['parent']) != ln['header']:
                report.append((label, no, f"NOT MAPPED: parent {ln['parent']} is not a line of {ln['header']}"))
        elif ln['parent']:
            report.append((label, no, 'NOT MAPPED: only add-ons have a parent'))
        out.append((no, w, ln['parent']))
    if any(x[2].startswith('NOT MAPPED') for x in report):
        return {}
    table = f'inventory.{pre}_agreement_lines'
    cur.execute(f"SELECT agreement_no, line_id, is_active, {', '.join(cols)}, parent_line_id FROM {table}")
    have = {r[0]: (r[1], r[2], dict(zip(cols, r[3:-1])), r[-1]) for r in cur.fetchall()}
    line_id = {k: v[0] for k, v in have.items()}
    for no, w, parent in sorted(out, key=lambda x: x[1]['line_type'] == 'addon'):
        pid = line_id.get(parent) if parent else None
        h = have.get(no)
        if h is None:
            cur.execute(f"INSERT INTO {table} (agreement_no, parent_line_id, {', '.join(cols)}) "
                        f"VALUES (%s, %s{', %s' * len(cols)}) RETURNING line_id", [no, pid] + [w[c] for c in cols])
            line_id[no] = cur.fetchone()[0]
            what = w['bundle_code'] or w['addon_code'] or ' '.join(str(w.get(c)) for c in ('service', 'duration', 'resource_code', 'temperature') if w.get(c))
            report.append((label, no, 'INSERT ' + what))
            continue
        diff = [c for c in cols if same(h[2][c]) != same(w[c])]
        sets = [c + ' = %s' for c in diff]
        vals = [w[c] for c in diff]
        if h[3] != pid:
            sets.append('parent_line_id = %s'); vals.append(pid); diff.append('parent')
        if not h[1]:
            sets.append('is_active = true'); diff.append('is_active')
        if not diff:
            report.append((label, no, 'unchanged'))
            continue
        cur.execute(f"UPDATE {table} SET {', '.join(sets)}, updated_at = now() WHERE line_id = %s", vals + [h[0]])
        report.append((label, no, 'UPDATE ' + ', '.join(diff)))
    seen = {no for no, _w, _p in out}
    for no, h in have.items():
        if no not in seen and h[1]:
            cur.execute(f'UPDATE {table} SET is_active = false, updated_at = now() WHERE line_id = %s', (h[0],))
            report.append((label, no, 'DEACTIVATE (not in the sheet)'))
    return {}


def transport_agreements(cur, wb, report):
    return agreements(cur, wb, report, 'Transport')


def warehouse_agreements(cur, wb, report):
    return agreements(cur, wb, report, 'Warehouse')


# ------------------------------------------------------------------ 6a-c. warehouse resources, add-ons, bundles
def warehouse_resources(cur, wb, report):
    _ws, _h, rows = sheet(wb, 'Warehouse · Resources')
    run_migration(cur, '015_warehouse_resources.sql')
    yes = lambda v: str(v or '').strip().lower() in ('yes', 'true', '1')   # noqa: E731
    out = [(r['resource'], {'name': str(r['name']).strip(), 'counted_in': r['counted_in'], 'uses_temperature': yes(r['uses_temperature']),
                            'durations': codes(r['durations']), 'per_cft': blank(r['per_cft']), 'rank': blank(r['rank']), 'note': blank(r['note'])})
           for r in rows]
    check_lookups(cur, [(c, w['durations']) for c, w in out], 'duration', report, 'w_resources')
    if not any(x[2].startswith('NOT MAPPED') for x in report):
        upsert_by_code(cur, 'inventory.warehouse_resources', out, ['name', 'counted_in', 'uses_temperature', 'durations', 'per_cft', 'rank', 'note'],
                       report, 'w_resources')
    return {}


def warehouse_addons(cur, wb, report):
    _ws, _h, rows = sheet(wb, 'Warehouse · Add-ons')
    run_migration(cur, '016_warehouse_addons.sql')
    out = addon_rows(cur, rows, report, 'w_addons')
    cur.execute('SELECT code, name FROM inventory.transport_addons WHERE is_common')
    t_common = dict(cur.fetchall())
    for c, w in out:   # a common add-on must be the same add-on in both tables
        if w['is_common'] and t_common.get(c) != w['name']:
            report.append(('w_addons', c, f'NOT MAPPED: common add-on not in transport_addons under the same code and name'))
    if not any(x[2].startswith('NOT MAPPED') for x in report):
        upsert_by_code(cur, 'inventory.warehouse_addons', out, ADDON_COLS, report, 'w_addons')
    return {}


def warehouse_bundles(cur, wb, report):
    run_migration(cur, '017_warehouse_bundles.sql')
    return bundles(cur, wb, report, 'Warehouse', 'inventory.warehouse_bundles', 'inventory.warehouse_bundle_components',
                   ['duration', 'resource', 'temperature'], 'inventory.warehouse_resources', 'w_bundles')


# ------------------------------------------------------------------ 6d-e. warehouse city rates, storage capacity (dated)
def dated_upsert(cur, table, id_col, key_cols, want, cols, report, label, tag):
    """want: {key tuple: {col: value}} for open rows (to_date empty). New keys start at GO_LIVE; rows still on GO_LIVE are updated
    in place (initial load); a row changed in CoLo since go-live is refused; rows gone from the sheet and still on GO_LIVE are deleted."""
    cur.execute(f"SELECT {id_col}, {', '.join(key_cols)}, from_date, {', '.join(cols)} FROM {table} WHERE to_date IS NULL")
    n = len(key_cols)
    have = {tuple(r[1:1 + n]): (r[0], r[1 + n], dict(zip(cols, r[2 + n:]))) for r in cur.fetchall()}
    for k, w in want.items():
        h = have.get(k)
        if not h:
            cur.execute(f"INSERT INTO {table} ({', '.join(key_cols)}, from_date, {', '.join(cols)}) VALUES ({', '.join(['%s'] * (n + 1 + len(cols)))})",
                        list(k) + [GO_LIVE] + [w[c] for c in cols])
            report.append((label, tag(k), f"INSERT {w.get('amount')} from {GO_LIVE}")); continue
        diff = [c for c in cols if same(h[2][c]) != same(w[c])]
        if not diff:
            report.append((label, tag(k), 'unchanged')); continue
        if h[1] != GO_LIVE:
            report.append((label, tag(k), f"NOT MAPPED: differs ({', '.join(diff)}) but was changed in CoLo since go-live: change it there")); continue
        cur.execute(f"UPDATE {table} SET {', '.join(c + ' = %s' for c in diff)}, updated_at = now() WHERE {id_col} = %s", [w[c] for c in diff] + [h[0]])
        report.append((label, tag(k), 'UPDATE ' + ', '.join(diff)))
    for k, h in have.items():
        if k not in want and h[1] == GO_LIVE:
            cur.execute(f'DELETE FROM {table} WHERE {id_col} = %s', (h[0],))
            report.append((label, tag(k), 'DELETE (no longer in the sheet; initial load)'))


def warehouse_note(n):
    """Keep the business part of the form's ⚠ notes (box-weight slabs), without the sheet reference."""
    if not n:
        return None
    n = str(n).replace('⚠', '').strip()
    if n.lower().startswith('service category tab:'):
        n = n.split(':', 1)[1].strip()
    return (n[:1].upper() + n[1:]) if n else None


def warehouse_city_rates(cur, wb, report):
    _ws, _h, rows = sheet(wb, 'Warehouse · City rates')
    run_migration(cur, '018_warehouse_city_rates.sql')
    cities = city_ids(cur)
    proper = {cities[str(r['city']).strip().lower()]: str(r['city']).strip() for r in rows if str(r['city']).strip().lower() in cities}
    cur.execute('SELECT code, kind FROM inventory.price_lookups WHERE is_active'); lk = dict(cur.fetchall())
    cur.execute('SELECT code FROM inventory.warehouse_resources WHERE is_active'); res = {r[0] for r in cur.fetchall()}
    cur.execute('SELECT code FROM inventory.warehouse_addons WHERE is_active'); add = {r[0] for r in cur.fetchall()}
    cols = ['duration', 'resource_code', 'temperature', 'addon_code', 'amount', 'unit', 'note']
    want, defn = {}, {}
    for r in rows:
        t = f"{r['rate']} {r['city']}"
        if r['amount'] in (None, ''):
            report.append(('w_rates', t, 'skipped: no rate in this city')); continue
        cid = cities.get(str(r['city']).strip().lower())
        if not cid:
            report.append(('w_rates', t, 'NOT MAPPED: city')); continue
        w = {'duration': blank(r['duration']), 'resource_code': blank(r['resource']), 'temperature': blank(r['temperature']),
             'addon_code': blank(r['addon']), 'amount': r['amount'], 'unit': blank(r['unit']), 'note': warehouse_note(r['note'])}
        for col in ('duration', 'temperature'):
            if w[col] and lk.get(w[col]) != col:
                report.append(('w_rates', r['rate'], f'NOT MAPPED: {col} {w[col]}'))
        if w['resource_code'] and w['resource_code'] not in res:
            report.append(('w_rates', r['rate'], f"NOT MAPPED: resource {w['resource_code']}"))
        if w['addon_code'] and w['addon_code'] not in add:
            report.append(('w_rates', r['rate'], f"NOT MAPPED: add-on {w['addon_code']}"))
        d = (w['duration'], w['resource_code'], w['temperature'], w['addon_code'], w['unit'])
        if defn.setdefault(r['rate'], d) != d:
            report.append(('w_rates', r['rate'], 'NOT MAPPED: the same rate code describes different things'))
        if (r['rate'], cid) in want:
            report.append(('w_rates', t, 'NOT MAPPED: twice in the sheet'))
        want[(r['rate'], cid)] = w
    if any(x[2].startswith('NOT MAPPED') for x in report):
        return {}
    dated_upsert(cur, 'inventory.warehouse_city_rates', 'city_rate_id', ['rate_code', 'city_id'], want, cols, report, 'w_rates',
                 lambda k: f'{k[0]} {proper.get(k[1], k[1])}')
    return {}


def storage_capacity(cur, wb, report):
    """Booked capacity per warehouse x measure x temperature; empty amounts = not filled in yet (skipped)."""
    _ws, _h, rows = sheet(wb, 'Warehouse · Storage capacity')
    run_migration(cur, '019_storage_capacity.sql')
    load_warehouse_map(wb)
    whs = WAREHOUSES['map']
    cur.execute('SELECT code, kind FROM inventory.price_lookups WHERE is_active'); lk = dict(cur.fetchall())
    cur.execute('SELECT code FROM inventory.warehouse_resources WHERE is_active'); res = {r[0] for r in cur.fetchall()}
    want, empty = {}, []
    for r in rows:
        t = f"{r['capacity']} {r['warehouse']}"
        if r['warehouse'] not in whs:
            report.append(('capacity', t, 'NOT MAPPED: warehouse')); continue
        if r['resource'] not in res or lk.get(r['temperature']) != 'temperature':
            report.append(('capacity', t, f"NOT MAPPED: {r['resource']} / {r['temperature']}")); continue
        if r['amount'] in (None, ''):
            empty.append(t); continue
        want[(whs[r['warehouse']], r['resource'], r['temperature'])] = {'capacity_code': r['capacity'], 'amount': r['amount'], 'note': blank(r['note'])}
    if empty:
        report.append(('capacity', f'{len(empty)} slots', 'skipped: no capacity entered yet (' + ', '.join(empty) + ')'))
    if any(x[2].startswith('NOT MAPPED') for x in report):
        return {}
    dated_upsert(cur, 'inventory.storage_capacity', 'capacity_id', ['warehouse_id', 'resource_code', 'temperature'], want,
                 ['capacity_code', 'amount', 'note'], report, 'capacity', lambda k: f'wh {k[0]} {k[1]} {k[2]}')
    return {}


TABLES = {
    'cities_warehouses': (cities_warehouses, ['inventory.cities', 'inventory.warehouses']),
    'categories': (categories, ['inventory.servicecategories']),
    'lookups': (lookups, ['inventory.price_lookups']),
    'customers': (customers, ['inventory.brands']),
    'transport_resources': (transport_resources, ['inventory.transport_resources']),
    'transport_addons': (transport_addons, ['inventory.transport_addons']),
    'service_terms': (service_terms, ['inventory.service_terms']),
    'transport_bundles': (transport_bundles, ['inventory.transport_bundles', 'inventory.transport_bundle_components']),
    'transport_city_rates': (transport_city_rates, ['inventory.transport_city_rates']),
    'transport_agreements': (transport_agreements, ['inventory.transport_agreements', 'inventory.transport_agreement_lines']),
    'warehouse_resources': (warehouse_resources, ['inventory.warehouse_resources']),
    'warehouse_addons': (warehouse_addons, ['inventory.warehouse_addons']),
    'warehouse_bundles': (warehouse_bundles, ['inventory.warehouse_bundles', 'inventory.warehouse_bundle_components']),
    'warehouse_city_rates': (warehouse_city_rates, ['inventory.warehouse_city_rates']),
    'storage_capacity': (storage_capacity, ['inventory.storage_capacity']),
    'warehouse_agreements': (warehouse_agreements, ['inventory.warehouse_agreements', 'inventory.warehouse_agreement_lines']),
}


def write_back(wb, report, sheets):
    """Put the new app ids into the sheet (the 'new' cells), after a real run."""
    changed = False
    for title, (key, _rows) in sheets.items():
        ws, head, _ = sheet(wb, title)
        keycol = head.index(key)
        for item in report:
            for col, row, val in [x for x in item[3:] if isinstance(x, tuple)]:
                if col not in head or row not in _rows:
                    continue
                for r in ws.iter_rows(min_row=2):
                    if r[keycol].value == row[key] and r[head.index(col)].value != val:
                        r[head.index(col)].value = val; changed = True
    if changed:
        bdir = os.path.join(ROOT, 'forms', 'edit_backups'); os.makedirs(bdir, exist_ok=True)
        shutil.copy2(XLSX, os.path.join(bdir, 'Cologic_Master_Data_%s.xlsx' % datetime.datetime.now().strftime('%Y%m%d_%H%M%S')))
        wb.save(XLSX); print('app ids written back to', XLSX)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('table', choices=list(TABLES))
    ap.add_argument('--apply', action='store_true', help='back up, import and commit (default: dry run, rolled back)')
    ap.add_argument('--force', action='store_true', help='import even though the tables are now edited in CoLo Admin')
    a = ap.parse_args()
    if a.apply and not a.force:
        # 2026-12-06: the form's tabs were rebuilt in CoLo (Admin Operations); CoLo is the source of truth and re-importing the
        # form's Excel would overwrite edits made there. Dry runs still work (to compare); --force to import anyway.
        sys.exit('These tables are edited in CoLo now (Admin Operations: Customers, Cities & Warehouses, Price Book, Agreements). '
                 'An import would overwrite edits made there. Dry run to compare, or add --force.')
    fn, targets = TABLES[a.table]
    wb = openpyxl.load_workbook(XLSX)
    if a.apply:
        backup(targets)
    cn = connect(); cur = cn.cursor(); report = []
    try:
        sheets = fn(cur, wb, report)
        for t, k, msg, *_ in report:
            print(f'{t:12} {str(k):10} {msg}')
        bad = [r for r in report if r[2].startswith(('NOT MAPPED', 'DIFFERS', 'SKIPPED'))]
        if bad:
            print(f'\n{len(bad)} problem(s): nothing committed.'); cn.rollback(); return 1
        if a.apply:
            cn.commit(); print('\ncommitted.'); write_back(wb, report, sheets)
        else:
            cn.rollback(); print('\ndry run: rolled back. Run with --apply to import.')
    finally:
        cn.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
