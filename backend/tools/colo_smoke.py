"""Smoke test for CoLo after each master-data import: calls the main read APIs on the running backend (port 8000).

    backend\\venv\\Scripts\\python.exe -X utf8 backend\\tools\\colo_smoke.py            # local APIs only
    backend\\venv\\Scripts\\python.exe -X utf8 backend\\tools\\colo_smoke.py --live     # + Catch-up preview (dry run; one live connection)

Signs its own token with JWT_SECRET_KEY (identity "2", the admin login), so no password is needed. Read-only, except that showing
secondary orders recomputes their estimated charges (as the app always does). Prints status, row count and time per call.
"""
import argparse
import datetime
import json
import os
import sys
import time
import urllib.request

from dotenv import load_dotenv

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
load_dotenv(os.path.join(ROOT, 'backend', '.env'))
BASE = 'http://127.0.0.1:8000/api/v1'


def token():
    import jwt   # PyJWT (installed with flask-jwt-extended)
    now = datetime.datetime.now(datetime.timezone.utc)
    return jwt.encode({'sub': '2', 'iat': now, 'nbf': now, 'exp': now + datetime.timedelta(minutes=10), 'type': 'access',
                       'fresh': False, 'jti': str(time.time())}, os.getenv('JWT_SECRET_KEY'), algorithm='HS256')


def size(body):
    if isinstance(body, list):
        return len(body)
    if isinstance(body, dict):
        for k in ('data', 'orders', 'trips', 'items', 'results', 'rules', 'cities', 'warehouses', 'brands', 'contracts', 'secondary_orders', 'primary_orders'):
            v = body.get(k)
            if isinstance(v, list):
                return len(v)
            if isinstance(v, dict):
                return size(v)
    return ''


def call(tok, method, path, body=None):
    req = urllib.request.Request(BASE + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Authorization': 'Bearer ' + tok, 'Content-Type': 'application/json'})
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            code, data = r.status, r.read()
    except urllib.error.HTTPError as e:
        code, data = e.code, e.read()
    except Exception as e:   # noqa: BLE001
        return 'ERR', str(e)[:80], time.time() - t
    try:
        parsed = json.loads(data)
    except ValueError:
        parsed = None
    return code, size(parsed) if code == 200 else (data[:120].decode('utf8', 'replace')), time.time() - t


CHECKS = [
    ('GET', '/orders/dropdown/cities'), ('GET', '/orders/cities'), ('GET', '/orders/dropdown/brands'),
    ('GET', '/orders/dropdown/warehouses'), ('GET', '/loadout/cities'), ('GET', '/loadout/warehouses'),
    ('GET', '/orders/secondary-orders?per_page=50'), ('GET', '/primary-orders/primary-orders'),
    ('GET', '/orders/trip-planning/pending-orders?city_id=4'), ('GET', '/orders/trip-planning/available-vehicles?city_id=4'),
    ('GET', '/trips'), ('GET', '/planning/rules'), ('GET', '/loadout/warehouse-orders'),
    ('GET', '/trips?kind=distribution'), ('POST', '/trips/plan-charges', {'date': '2026-12-07', 'vehicles': {}}),
    ('GET', '/sync/status'),
    # Admin Operations and contracting v2
    ('GET', '/admin/options'), ('GET', '/admin/t/customers'), ('GET', '/admin/t/contacts'), ('GET', '/admin/fleet/vehicles'),
    ('GET', '/admin/fleet/registrations'), ('GET', '/admin/fleet/vendors'), ('GET', '/admin/catalogue/items'), ('GET', '/admin/catalogue/rate-card'),
    ('GET', '/admin/agmt/agreements?category=T'), ('GET', '/admin/agmt/agreements?category=T&side=buy'), ('GET', '/admin/usage/'),
    ('GET', '/admin/invoicing/invoices'), ('GET', '/admin/invoicing/receipts'), ('GET', '/admin/payables/bills'), ('GET', '/admin/payables/payments'),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--live', action='store_true', help='also run a Catch-up preview (dry run) from today')
    a = ap.parse_args()
    tok = token(); bad = 0
    checks = CHECKS + ([('POST', '/sync/catch-up', {'from_date': datetime.date.today().isoformat(), 'dry_run': True})] if a.live else [])
    for c in checks:
        code, info, secs = call(tok, *c)
        ok = code == 200; bad += not ok
        print(f"{'ok ' if ok else 'BAD'} {code} {c[0]:4} {c[1][:60]:60} {str(info)[:60]:>8}  {secs:.1f}s")
    print(f'\n{len(checks) - bad}/{len(checks)} ok')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
