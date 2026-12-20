"""Check the Admin › Price Book API (backend/admin_api.py) end to end without changing data.

    backend\\venv\\Scripts\\python.exe -X utf8 backend\\tools\\admin_check.py [screen ...]

Runs the Flask app in-process with a test client; every write goes into one transaction that is rolled back at the end
(db.session.commit is replaced by flush). Screens: cities customers categories transport warehouse rates agreements vehicles distribution catalogue agmt usage invoicing payables
(catalogue = the v2 Price Book: catalogue_api.py at /admin/catalogue; agmt = v2 agreements: agreements_api.py at /admin/agmt).
"""
import os
import sys

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, BACKEND)
os.chdir(BACKEND)
import app as appmod  # noqa: E402
from flask_jwt_extended import create_access_token  # noqa: E402
from models import db  # noqa: E402

app = appmod.app
FAILS = []


def run(screens):
    with app.app_context():
        real_commit = db.session.commit
        db.session.commit = db.session.flush
        try:
            c = app.test_client()
            h = {'Authorization': 'Bearer ' + create_access_token(identity='2')}

            def call(method, path, body=None, expect=200):
                r = getattr(c, method)('/api/v1/admin' + path, json=body, headers=h)
                ok = r.status_code == expect
                j = r.get_json(silent=True) or {}
                msg = j.get('message', '')
                n = len(j['data']) if isinstance(j.get('data'), (list, dict)) else ''
                print(f"{'ok  ' if ok else 'FAIL'} {r.status_code} {method.upper():4} {path:55} {n} {msg[:90]}")
                if not ok:
                    FAILS.append(f'{method} {path}')
                return j.get('data')

            call('get', '/options')
            for s in screens:
                print(f'--- {s}')
                try:
                    CHECKS[s](call)
                except AssertionError as e:
                    print('FAIL assertion', e)
                    FAILS.append(f'{s}: assertion {e}')
                    db.session.rollback()
        finally:
            db.session.rollback()
            db.session.commit = real_commit
    print('\nALL OK' if not FAILS else f'\n{len(FAILS)} FAILED: {FAILS}')
    return not FAILS


def cities(call):
    call('get', '/t/cities')
    ws = call('get', '/t/warehouses')
    assert all(x.get('wh_type') == 'own' for x in ws)
    new = call('post', '/t/cities', {'city_name': 'Testpur', 'state': 'X'})
    call('put', f"/t/cities/{new['city_id']}", {'state': 'Y'})
    w = call('post', '/t/warehouses', {'warehouse_name': 'WH_Tst 01', 'warehouse_parent_city_id': new['city_id']})
    call('put', f"/t/warehouses/{w['warehouse_id']}", {'warehouse_name': 'WH_Tst 02'})
    call('post', '/t/warehouses', {'warehouse_name': 'no city'}, 400)


def customers(call):
    # customers = parties of type customer (037): party_id below 100000, code BR##
    rs = call('get', '/t/customers')
    new = call('post', '/t/customers', {'name': 'Test Foods', 'billing_accounts': 'Acc 1, Acc 2', 'pan': 'abcde1234f'})
    assert new['code'].startswith('BR') and new['billing_accounts'] == ['Acc 1', 'Acc 2'], new
    assert new['party_type'] == 'customer' and new['party_id'] < 100000 and new['pan'] == 'ABCDE1234F', new
    u = call('put', f"/t/customers/{new['party_id']}", {'gstin': '29aaaaa0000a1z5'})
    assert u['gstin'] == '29AAAAA0000A1Z5' and u['state_code'] == '29', u
    call('put', f"/t/customers/{new['party_id']}", {'payment_terms_days': 30, 'credit_limit': 500000, 'tds_rate': 2})
    k = call('post', '/t/contacts', {'party_id': new['party_id'], 'name': 'Asha', 'role': 'accounts', 'email': 'a@x.in'})
    call('put', f"/t/contacts/{k['contact_id']}", {'receives_invoices': True})
    assert any(c['contact_id'] == k['contact_id'] for c in call('get', '/t/contacts'))
    assert any(v['code'] == '8FT' for v in call('get', '/options')['vehicle_types'])
    # refusals last
    call('post', '/t/contacts', {'name': 'No party'}, 400)
    call('put', f"/t/customers/{new['party_id']}", {'gstin': 'bad'}, 400)
    call('put', f"/t/customers/{new['party_id']}", {'name': ''}, 400)
    call('post', '/t/customers', {'name': 'Dup', 'code': rs[0]['code']}, 400)


def categories(call):
    rs = call('get', '/t/categories')
    call('put', f"/t/categories/{rs[0]['service_cat_id']}", {'description': 'test'})
    call('post', '/t/categories', {'service_cat_name': 'Train', 'code': 'TR'})


def transport(call):
    for t in ('lookups', 'transport_resources', 'transport_addons', 'service_terms'):
        call('get', f'/t/{t}')
    call('get', '/bundles/transport')
    lk = call('post', '/t/lookups', {'kind': 'included_km', 'name': '7500', 'value': 7500, 'per': 'month', 'applies_to': ['T']})
    assert lk['code'].startswith('KM'), lk
    r = call('post', '/t/transport_resources', {'name': '40 FT', 'per_km': 80, 'durations': ['P1', 'P4']})
    assert r['code'].startswith('B'), r
    call('put', f"/t/transport_resources/{r['resource_id']}", {'per_hour': 400})
    a = call('post', '/t/transport_addons', {'name': 'Test add-on', 'unit': 'trips'})
    call('put', f"/t/transport_addons/{a['addon_id']}", {'note': 'x'})
    st = call('get', '/t/service_terms')
    call('put', f"/t/service_terms/{st[0]['service_term_id']}", {'note': st[0]['note']})
    b = call('post', '/bundles/transport', {'service': 'inter', 'duration': 'P4', 'resource': r['code'], 'temperature': 'TF'})
    assert b['code'] == 'Inter-T-40-F', b
    call('post', '/bundles/transport', {'service': 'intra', 'duration': 'P4', 'resource': 'B02', 'temperature': 'TC'}, 400)   # exists
    bs = call('get', '/bundles/transport')
    call('put', f"/bundles/transport/{bs[0]['bundle_id']}", {'note': 'n'})


def warehouse(call):
    for t in ('warehouse_resources', 'warehouse_addons'):
        call('get', f'/t/{t}')
    call('get', '/bundles/warehouse')
    r = call('post', '/t/warehouse_resources', {'name': 'Rack', 'counted_in': 'racks', 'durations': ['P1']})
    b = call('post', '/bundles/warehouse', {'duration': 'P1', 'resource': r['code'], 'temperature': 'TC'})
    assert b['code'] == 'WH-M-Rack-C', b


def rates(call):
    tr = call('get', '/city-rates/transport')
    call('get', '/city-rates/warehouse')
    call('get', '/capacity')
    rc = tr[0]['rate_code']
    city = next(iter(tr[0]['cities']))
    call('put', f'/city-rates/transport/{rc}/{city}', {'amount': 99, 'from_date': '2027-01-01'})
    after = {r['rate_code']: r for r in call('get', '/city-rates/transport?on=2027-01-02')}
    assert after[rc]['cities'][city]['amount'] == 99, after[rc]
    before = {r['rate_code']: r for r in call('get', '/city-rates/transport')}
    assert before[rc]['cities'][city]['amount'] != 99 and before[rc]['cities'][city]['scheduled'], before[rc]
    call('put', f'/city-rates/transport/{rc}', {'note': 'checked'})
    new = call('post', '/city-rates/warehouse', {'duration': 'P1', 'resource_code': 'B09', 'temperature': 'TF',
                                               'unit': 'per Sq Ft per month', 'amounts': {'1': 60}})
    assert new['rate_code'].startswith('R')
    call('post', '/city-rates/transport', {'unit': 'x', 'amounts': {}}, 400)
    call('put', '/capacity', {'warehouse_id': 1, 'resource_code': 'B10', 'temperature': 'TF', 'amount': 500})
    cap = call('get', '/capacity')
    assert any(x['amount'] == 500 for x in cap)
    call('put', '/capacity', {'warehouse_id': 1, 'resource_code': 'B10', 'temperature': 'TF', 'amount': ''})


def agreements(call):
    for m in ('transport', 'warehouse'):
        hs = call('get', f'/agreements/{m}')
        h = hs[0]
        call('put', f"/agreements/{m}/{h['agreement_id']}", {'penalty': '1 month', 'start_date': '2026-11-01'})
        bundle = 'Intra-T-8-C' if m == 'transport' else 'WH-M-CFT-F'
        ln = call('post', f"/agreements/{m}/{h['agreement_id']}/lines",
                  {'line_type': 'bundle', 'kind': 'contract', 'bundle_code': bundle, 'rate': 1000, 'commit_qty': 1})
        assert ln['agreement_no'].startswith('C'), ln
        addon = 'A01' if m == 'transport' else 'A07'
        call('post', f"/agreements/{m}/{h['agreement_id']}/lines",
             {'line_type': 'addon', 'addon_code': addon, 'parent_line_id': ln['line_id'], 'rate': 100})
        call('put', f"/agreement-lines/{m}/{ln['line_id']}", {'rate': 1100, 'note': 'x'})
        call('put', f"/agreement-lines/{m}/{ln['line_id']}", {'is_active': False})
        call('post', f"/agreements/{m}/{hs[1]['agreement_id']}/lines",
             {'line_type': 'addon', 'addon_code': addon, 'parent_line_id': ln['line_id']}, 400)
    call('post', '/agreements/transport', {'brand_id': 38, 'warehouse_id': 1}, 400)   # customer × warehouse exists (TH004)


def vehicles(call):
    vs = call('get', '/fleet/vehicles')
    assert any(v['vehicleid'] == 'VH-0009' and v['regn_no'] == 'MH48CB3164' for v in vs)
    call('get', '/fleet/registrations')
    call('get', '/fleet/vendors')
    hit = call('get', '/fleet/search?q=3164')
    assert hit and hit[0]['regn_no'] == 'MH48CB3164', hit
    assert call('get', '/fleet/search?q=desi%20farm%2014')
    ven = call('post', '/fleet/vendors', {'name': 'Test Transport', 'kind': 'transporter', 'pan': 'abcde1234f'})
    assert ven['vendor_code'].startswith('V') and ven['vendor_code'] != 'V999' and ven['vendor_id'] > 100000, ven
    ven2 = call('put', f"/fleet/vendors/{ven['vendor_id']}", {'gps_login': 'tt1', 'gstin': '27aaaaa0000a1z5', 'tds_rate': 1})
    assert ven2['gps_login'] == 'tt1' and ven2['state_code'] == '27', ven2
    call('put', f"/fleet/vendors/{ven['vendor_id']}/gps-password", {'password': 's3cret'})
    assert call('get', f"/fleet/vendors/{ven['vendor_id']}/gps-password")['password'] == 's3cret'
    call('post', '/fleet/registrations', {'regn_no': 'mh 12 ab 1234', 'owner_vendor_id': ven['vendor_id'], 'vehicle_type_id': 2, 'temperature': 'TC'})
    call('post', '/fleet/registrations', {'regn_no': 'MH12AB1235', 'owner_vendor_id': ven['vendor_id'], 'size': 'B04', 'temperature': 'TC'})
    df_line = next(ln['line_id'] for h in call('get', '/agmt/agreements?category=T') if h['party_id'] == 38
                   for ln in h['lines'] if not ln['parent_line_id'])                                 # a Desi Farm v2 line (042)
    v = call('post', '/fleet/vehicles', {'vehicle_name': 'Test 8ft', 'home_warehouse_id': 1, 'use_type': 'dedicated', 'agreement_line_id': df_line,
                                         'regn_no': 'MH12AB1234', 'from_date': '2026-11-01'})
    assert v['size'] == 'B02' and v['vehicle_type_id'] == 2 and v['size_name'] == '8 FT', v      # size follows the type (038)
    assert v['regn_no'] == 'MH12AB1234' and v['brand_id'] == 38 and v['vehicleid'].startswith('VH-'), v
    vid = v['vehicleid']
    v = call('post', f'/fleet/vehicles/{vid}/swap', {'regn_no': 'MH12AB1235', 'from_date': '2026-12-01'})
    assert v['regn_no'] == 'MH12AB1235'
    ps = call('get', f'/fleet/vehicles/{vid}/periods')
    assert len(ps) == 2 and ps[1]['to_date'] == '2026-11-30', ps
    call('put', f'/fleet/vehicles/{vid}', {'vehicle_name': 'Test 14ft'})
    call('post', f'/fleet/vehicles/{vid}/release', {'to_date': '2026-12-31'})
    h = call('post', '/fleet/vehicles/hire', {'regn_no': 'KA01AB0001', 'owner_vendor_id': ven['vendor_id'], 'size': 'B02', 'home_warehouse_id': 3})
    assert h['use_type'] == 'ad-hoc' and h['regn_no'] == 'KA01AB0001', h
    call('put', '/fleet/vehicles/MUM-01', {'use_type': 'pool'})
    # refusals last (each failed call rolls the check's earlier writes back)
    call('post', f'/fleet/vehicles/{vid}/swap', {'regn_no': 'MH12AB1234', 'from_date': '2026-11-15'}, 400)   # vehicle had a truck then
    call('post', '/fleet/registrations', {'regn_no': 'mh48 cb 3164', 'owner_vendor_id': 1}, 400)               # exists
    call('post', '/fleet/vehicles/VH-0001/swap', {'regn_no': 'MH48CB3164', 'from_date': '2026-12-01'}, 400)   # on VH-0009
    call('post', '/fleet/vehicles/VH-0001/swap', {'regn_no': 'MH00XX0000', 'from_date': '2026-12-01'}, 400)   # unknown truck
    call('put', '/fleet/vendors/100004', {'gstin': 'bad'}, 400)


def distribution(call):
    ps = call('get', '/t/partner_warehouses')
    assert ps and all(x['wh_type'] == 'partner' for x in ps)
    live = next(x for x in ps if not x['colo_created'])
    call('put', f"/t/partner_warehouses/{live['warehouse_id']}", {'address': 'Test road', 'latitude': 19.1, 'longitude': 72.9})
    call('put', f"/t/partner_warehouses/{live['warehouse_id']}", {'warehouse_name': 'renamed'}, 400)   # comes from live
    call('put', f"/t/partner_warehouses/{live['warehouse_id']}", {'active': True}, 400)              # live: active = used (ETL05)
    call('put', '/t/partner_warehouses/1', {'address': 'x'}, 404)                                      # 1 is an own warehouse
    n = call('post', '/t/partner_warehouses', {'warehouse_name': 'Test-WH-Pune', 'brand_id': 40, 'warehouse_parent_city_id': 3})
    assert n['colo_created'] and n['wh_type'] == 'partner', n
    call('put', f"/t/partner_warehouses/{n['warehouse_id']}", {'warehouse_name': 'Test-WH-Pune 2'})
    vs = call('get', '/t/vehicle_warehouses')
    assert vs and all(x['wh_type'] == 'vehicle' for x in vs)
    call('put', f"/t/vehicle_warehouses/{vs[0]['warehouse_id']}", {'active': False})


def catalogue(call):
    from datetime import date, timedelta
    cats = call('get', '/catalogue/categories')
    assert {c['category_code'] for c in cats} >= {'T', 'WH', 'C', 'TR'}, cats
    call('put', '/catalogue/categories/C', {'name': 'Consumables (packing)'})
    items = call('get', '/catalogue/items')
    assert len(items) >= 45, len(items)
    vt8 = next(v['vehicle_type_id'] for v in call('get', '/options')['vehicle_types'] if v['code'] == '8FT')
    new = call('post', '/catalogue/items', {'name': '8 FT Chilled · Intra-city week', 'category_code': 'T', 'kind': 'main', 'trip_type': 'INTRA',
                                            'vehicle_type_id': vt8, 'temperature': 'TC', 'duration': 'WEEK', 'unit': 'WEEK',
                                            'billing_basis': 'fixed'})
    assert new['code'] == 'T-INTRA-W-8FT-C', new['code']
    addon = next(i for i in items if i['code'] == 'T-A01')
    u = call('put', f"/catalogue/items/{new['item_id']}/addons", {'addons': [{'addon_item_id': addon['item_id'], 'is_default': True}]})
    assert u['addons'] == [{'addon_item_id': addon['item_id'], 'is_default': True}], u['addons']
    call('put', f"/catalogue/items/{new['item_id']}", {'hsn_sac': '996511', 'gst_rate': 18})
    today, nxt = date.today(), date.today() + timedelta(days=10)
    rc = call('get', f'/catalogue/rate-card?on={today}')
    assert any(r['item_id'] == new['item_id'] and not r['cities'] for r in rc), 'new item listed without rates'
    # first rate in Mumbai (4), then a dated change from 10 days on: the first closes the day before
    call('put', f"/catalogue/rate-card/{new['item_id']}/4", {'rate': 20000, 'from_date': str(today)})
    call('put', f"/catalogue/rate-card/{new['item_id']}/terms", {'included_km': 500, 'extra_km_rate': 20, 'on': str(today)})
    call('put', f"/catalogue/rate-card/{new['item_id']}/4", {'rate': 22000, 'from_date': str(nxt)})
    row = next(r for r in call('get', f'/catalogue/rate-card?on={today}') if r['item_id'] == new['item_id'])
    cell = row['cities']['4']
    assert cell['rate'] == 20000 and cell['to_date'] == str(nxt - timedelta(days=1)) and cell['scheduled'] == [{'rate': 22000, 'from_date': str(nxt)}], cell
    assert row['included_km'] == 500 and row['extra_km_rate'] == 20, row
    row2 = next(r for r in call('get', f'/catalogue/rate-card?on={nxt}') if r['item_id'] == new['item_id'])
    assert row2['cities']['4']['rate'] == 22000 and row2['included_km'] == 500, row2     # terms copied to the new row
    call('put', f"/catalogue/rate-card/{new['item_id']}/4", {'rate': 21000, 'from_date': str(nxt)})   # same start date = correction
    call('put', f"/catalogue/rate-card/{new['item_id']}/1", {'rate': 18000, 'from_date': str(today)})  # Delhi copies the terms
    d = next(r for r in call('get', f'/catalogue/rate-card?on={today}') if r['item_id'] == new['item_id'])
    assert d['cities']['1']['rate'] == 18000, d
    # an existing add-on priced by vehicle size keeps one row per size
    assert any(r['vehicle_type_id'] for r in rc), 'add-ons by vehicle size'
    # refusals last (a refusal rolls back the flushed work above)
    call('put', f"/catalogue/rate-card/{new['item_id']}/4", {'rate': -5, 'from_date': str(today)}, 400)
    call('put', f"/catalogue/items/{addon['item_id']}", {'vehicle_type_id': vt8}, 400)
    m = next(i for i in items if i["kind"] == "main")
    call("put", f"/catalogue/items/{m['item_id']}/addons", {"addons": [{"addon_item_id": m["item_id"]}]}, 400)   # a main item is not an add-on
    call('post', '/catalogue/items', {'name': 'x', 'category_code': 'T', 'unit': 'TRIP', 'temperature': 'XX'}, 400)
    call('post', '/catalogue/items', {'name': 'no unit', 'category_code': 'T'}, 400)


def agmt(call):
    heads = call('get', '/agmt/agreements?category=T&on=2026-10-10')
    th035 = next(h for h in heads if h['code'] == 'TH035')
    c9 = next(ln for ln in th035['lines'] if ln['code'] == 'C009')
    assert c9['unit_rate'] == 53000 and c9['rate_per'] == 'TRIP' and c9['route_km'] == 1120, c9     # before 21 Oct
    later = next(h for h in call('get', '/agmt/agreements?category=T&on=2026-11-01') if h['code'] == 'TH035')
    assert next(ln for ln in later['lines'] if ln['code'] == 'C009')['unit_rate'] == 52500
    assert next(ln for ln in later['lines'] if ln['code'] == 'C004')['monthly_fee'] == 4 * 319500
    items = {i['code']: i['item_id'] for i in call('get', '/catalogue/items')}
    new = call('post', '/agmt/agreements', {'party_id': 38, 'category_code': 'T', 'warehouse_id': 1, 'start_date': '2027-01-01'})
    assert new['code'].startswith('TH') and int(new['code'][2:]) > 40, new
    call('put', f"/agmt/agreements/{new['agreement_id']}", {'billing_cycle': '10-day', 'payment_terms_days': 30})
    main = call('post', f"/agmt/agreements/{new['agreement_id']}/lines",
                {'item_id': items['T-INTRA-M-8FT-C'], 'min_qty': 2, 'unit_rate': 100000, 'included_km': 3000, 'extra_km_rate': 20})
    assert main['code'].startswith('C'), main
    add = call('post', f"/agmt/agreements/{new['agreement_id']}/lines", {'item_id': items['T-A02'], 'parent_line_id': main['line_id'], 'unit_rate': 15000})
    assert add['code'].startswith('A'), add
    call('put', f"/agmt/lines/{main['line_id']}", {'note': 'test line'})
    call('post', f"/agmt/lines/{main['line_id']}/prices", {'from_date': '2027-03-01', 'unit_rate': 110000})
    ps = call('get', f"/agmt/lines/{main['line_id']}/prices")
    assert [(p['from_date'], p['to_date'], p['unit_rate'], p['extra_km_rate']) for p in ps] == [
        ('2027-01-01', '2027-02-28', 100000, 20), ('2027-03-01', None, 110000, 20)], ps            # extra km rate carried on
    call('post', f"/agmt/lines/{main['line_id']}/prices", {'from_date': '2027-03-01', 'unit_rate': 108000})   # same date = correction
    call('post', f"/agmt/lines/{main['line_id']}/prices", {'from_date': '2027-02-01', 'unit_rate': 105000})   # between two prices
    ps = call('get', f"/agmt/lines/{main['line_id']}/prices")
    assert [(p['from_date'], p['to_date'], p['unit_rate']) for p in ps] == [
        ('2027-01-01', '2027-01-31', 100000), ('2027-02-01', '2027-02-28', 105000), ('2027-03-01', None, 108000)], ps
    call('delete', f"/agmt/prices/{ps[1]['price_id']}")
    ps = call('get', f"/agmt/lines/{main['line_id']}/prices")
    assert ps[0]['to_date'] == '2027-02-28' and len(ps) == 2, ps
    h = next(x for x in call('get', '/agmt/agreements?category=T&on=2027-01-15') if x['agreement_id'] == new['agreement_id'])
    assert h['monthly_committed'] == 200000 and len(h['lines']) == 2 and h['billing_cycle'] == '10-day', h
    route = call('post', f"/agmt/agreements/{new['agreement_id']}/lines",
                 {'item_id': items['T-INTER-T-8FT-F'], 'route_from': 'Delhi', 'route_to': 'Jaipur', 'route_km': 440, 'unit_rate': 12000})
    call('delete', f"/agmt/lines/{main['line_id']}")                                              # its add-on goes with it
    left = next(x for x in call('get', '/agmt/agreements?category=T&on=2027-01-15') if x['agreement_id'] == new['agreement_id'])
    assert [ln['line_id'] for ln in left['lines']] == [route['line_id']], left['lines']
    # vehicles screen reads v2 lines
    vs = [v for v in call('get', '/fleet/vehicles') if v['agreement_line_id']]
    assert vs and all(v['agreement_no'] in ('C004', 'C007') for v in vs), vs[:2]
    # refusals last (a refusal rolls back the flushed work above)
    c4 = next(ln for ln in later['lines'] if ln['code'] == 'C004')
    call('delete', f"/agmt/lines/{c4['line_id']}", None, 400)                                   # dedicated vehicles
    call('post', f"/agmt/agreements/{th035['agreement_id']}/lines", {'item_id': items['T-A02']}, 400)          # add-on without main
    call('post', f"/agmt/agreements/{th035['agreement_id']}/lines", {'item_id': items['WH-CFT-M-F']}, 400)     # not transport
    call('post', f"/agmt/agreements/{th035['agreement_id']}/lines", {'item_id': items['T-INTRA-T-8FT-C'], 'min_qty': 0}, 400)
    call('post', f"/agmt/lines/{c4['line_id']}/prices", {'unit_rate': 1}, 400)                   # no date
    call('post', '/agmt/agreements', {'party_id': 38, 'category_code': 'X', 'warehouse_id': 1}, 400)
    call('post', '/agmt/agreements', {'party_id': 100001, 'category_code': 'T', 'warehouse_id': 1}, 400)      # a vendor
    only = next(ln for ln in th035['lines'] if ln['price_rows'] == 1)
    call('delete', f"/agmt/prices/{only['price_id']}", None, 400)



def usage(call):
    summ = call('get', '/usage/summary?month=2026-12')
    assert summ and sum(x['trips'] for x in summ) >= 211, summ[:2]
    rows_ = call('get', '/usage?month=2026-12')
    assert len(rows_) == sum(x['trips'] for x in summ) and all('extras' in r for r in rows_)
    assert any(r['extras'] for r in rows_), 'sheet extras under their trip'
    desi = next(x for x in summ if x['party_id'] == 38)
    assert len(call('get', '/usage?month=2026-12&party_id=38')) == desi['trips']
    for f in ('diff', 'noitem', 'nocost', 'noamount'):
        assert len(call('get', f'/usage?month=2026-12&flag={f}')) == sum(x[f] for x in summ), f
    assert call('get', '/usage?month=2026-11') == []
    call('get', '/usage?month=2026-12&flag=bad', None, 400)
    call('get', '/usage?month=dec', None, 400)



def invoicing(call):
    from sqlalchemy import text
    x = lambda sql, **p: db.session.execute(text(sql), p)
    # 11 trips on the per-trip contract C009 (9 a month) in December: 9 included, 2 beyond at the rate
    c9 = x("SELECT l.line_id, a.party_id FROM inventory.agreement_lines l JOIN inventory.agreements a USING (agreement_id) WHERE l.code = 'C009'").one()
    for dday in range(1, 12):
        x("""INSERT INTO inventory.usage (usage_date, category_code, party_id, item_id, qty, unit, source_type, sell_line_id, sell_rate,
                 sell_amount, rate_source, description)
             SELECT make_date(2026, 12, :d), 'T', :p, item_id, 1, 'TRIP', 'manual', line_id, 52500, 52500, 'agreement', 'check trip'
               FROM inventory.agreement_lines WHERE line_id = :l""", d=dday * 2, p=c9[1], l=c9[0])
    out = call('post', '/invoicing/build', {'month': '2026-12'})
    assert out['invoices'] >= 29 and out['usage rows'] >= 228, out
    invs = call('get', '/invoicing/invoices?month=2026-12')
    th35 = [i for i in invs if i['agreement_code'] == 'TH035']
    assert len(th35) == 3 and [i['period_to'] for i in th35] == ['2026-12-10', '2026-12-20', '2026-12-31'], th35
    kinds = x("""SELECT l.kind, sum(l.qty), sum(l.amount) FROM inventory.invoice_lines l JOIN inventory.invoices i USING (invoice_id)
                  WHERE l.agreement_line_id = :l AND l.kind IN ('included', 'overage') GROUP BY 1 ORDER BY 1""", l=c9[0]).all()
    assert [(k, float(q_), float(a)) for k, q_, a in kinds] == [('included', 9, 0), ('overage', 2, 105000)], kinds
    fee = x("SELECT amount FROM inventory.invoice_lines l JOIN inventory.agreement_lines al ON al.line_id = l.agreement_line_id "
            "WHERE al.code = 'C004' AND l.kind = 'fee'").scalars().all()
    assert [float(f) for f in fee] == [426000.0] * 3, fee                       # 4 x 3,19,500 a month, a third per 10-day bill
    adhoc = next(i for i in invs if not i['agreement_id'] and i['party_name'].startswith('Tova'))
    full = call('get', f"/invoicing/invoices/{adhoc['invoice_id']}")
    assert full['lines'][0]['usage'] and full['status'] == 'draft'
    assert full['total'] == round(full['taxable'] * 1.18) and full['cgst'] + full['sgst'] + full['igst'] == round(full['taxable'] * 0.18, 2)
    # a draft: other line in and out, date
    full = call('post', f"/invoicing/invoices/{adhoc['invoice_id']}/lines", {'description': 'Check charge', 'amount': 1000})
    other = next(ln for ln in full['lines'] if ln['kind'] == 'other')
    assert full['taxable'] == adhoc['taxable'] + 1000
    full = call('delete', f"/invoicing/invoice-lines/{other['line_id']}")
    assert full['taxable'] == adhoc['taxable']
    call('put', f"/invoicing/invoices/{adhoc['invoice_id']}", {'invoice_date': '2026-12-19'})
    # issue: number, due date, usage confirmed; a rebuild keeps it
    iss = call('post', f"/invoicing/invoices/{adhoc['invoice_id']}/issue", {})
    assert iss['invoice_no'].startswith('CL/26-27/') and iss['status'] == 'issued' and iss['due_date'], iss['invoice_no']
    assert x("SELECT count(*) FROM inventory.usage u JOIN inventory.invoice_lines l ON l.line_id = u.invoice_line_id "
             "WHERE l.invoice_id = :i AND u.status <> 'confirmed'", i=adhoc['invoice_id']).scalar() == 0
    again = call('post', '/invoicing/build', {'month': '2026-12'})
    assert again['invoices'] == out['invoices'] - 1, again
    assert call('get', f"/invoicing/invoices/{adhoc['invoice_id']}")['invoice_no'] == iss['invoice_no']
    th4 = next(i for i in call('get', '/invoicing/invoices?month=2026-12&status=draft') if i['agreement_code'] == 'TH004')
    call('post', f"/invoicing/invoices/{th4['invoice_id']}/issue", {'invoice_date': '2026-12-20'})
    call('post', '/invoicing/build', {'month': '2026-12'})
    assert not x("SELECT 1 FROM inventory.invoice_lines l JOIN inventory.invoices i USING (invoice_id) WHERE i.agreement_id = :a "
                 "AND i.status = 'draft' AND l.kind = 'fee'", a=th4['agreement_id']).first()
    # receipt with TDS, knocked off; credit note; ledger and outstanding
    total = iss['total']
    rc = call('post', '/invoicing/receipts', {'party_id': iss['party_id'], 'receipt_date': '2026-12-20', 'amount': 100000,
                                               'tds_amount': 2000, 'mode': 'bank', 'reference': 'UTR1'})
    assert rc['receipt_no'].startswith('RC/26-27/')
    assert call('get', f"/invoicing/invoices/{adhoc['invoice_id']}")['balance'] == round(total - 102000, 2)
    cn = call('post', '/invoicing/credit-notes', {'invoice_id': adhoc['invoice_id'], 'cn_date': '2026-12-20', 'reason': 'check',
                                                   'lines': [{'description': 'Rate correction', 'amount': 1000}]})
    assert cn['credit_notes'][0]['cn_no'].startswith('CN/26-27/') and cn['credit_notes'][0]['total'] == 1180
    assert cn['balance'] == round(total - 102000 - 1180, 2), cn['balance']
    led = call('get', f"/invoicing/ledger?party_id={iss['party_id']}")
    assert [r['doc_type'] for r in led] == ['invoice', 'receipt', 'credit_note'] and led[-1]['balance'] == cn['balance'], led
    own = next(o for o in call('get', '/invoicing/outstanding') if o['party_id'] == iss['party_id'])
    assert own['owed'] == cn['balance'], own
    rs = call('get', f"/invoicing/receipts?party_id={iss['party_id']}")
    assert rs[0]['allocated'] == 102000 and rs[0]['unallocated'] == 0
    call('put', '/invoicing/company', {'COMPANY_LEGAL_NAME': 'Cologic Check Pvt Ltd', 'INVOICE_DEFAULT_TERMS_DAYS': '15'})
    assert call('get', '/invoicing/company')['COMPANY_LEGAL_NAME'] == 'Cologic Check Pvt Ltd'
    # cancel an issued invoice with nothing knocked off: its usage is free to bill again
    other_inv = next(i for i in call('get', '/invoicing/invoices?month=2026-12&status=draft') if not i['agreement_id'])
    call('post', f"/invoicing/invoices/{other_inv['invoice_id']}/issue", {'invoice_date': '2026-12-20'})
    gone = call('post', f"/invoicing/invoices/{other_inv['invoice_id']}/cancel", {'reason': 'check'})
    assert gone['status'] == 'cancelled' and all(not ln['usage'] for ln in gone['lines'])
    assert x("SELECT count(*) FROM inventory.usage WHERE party_id = :p AND status = 'draft' AND invoice_line_id IS NULL",
             p=other_inv['party_id']).scalar() > 0
    # refusals last (a refusal rolls back the flushed work above)
    call('post', f"/invoicing/invoices/{adhoc['invoice_id']}/cancel", {'reason': 'x'}, 400)          # knocked off
    call('post', f"/invoicing/invoices/{adhoc['invoice_id']}/issue", {}, 400)                         # already issued
    call('post', '/invoicing/credit-notes', {'invoice_id': adhoc['invoice_id'], 'reason': 'too much', 'lines': [{'description': 'x', 'amount': 10 ** 8}]}, 400)
    call('post', '/invoicing/receipts', {'party_id': iss['party_id'], 'amount': 0}, 400)
    call('post', '/invoicing/build', {'month': '2026-13'}, 400)
    call('put', '/invoicing/company', {'COMPANY_GSTIN': 'short'}, 400)



def payables(call):
    from sqlalchemy import text
    x = lambda sql, **p: db.session.execute(text(sql), p)
    opts = call('get', '/options')
    wh = opts['warehouses'][0]['warehouse_id']
    vid = x("SELECT party_id FROM inventory.parties WHERE name = 'Vijay'").scalar()
    veh = x("SELECT vehicleid FROM inventory.vehicles ORDER BY vehicleid LIMIT 1").scalar()
    month_item = x("SELECT item_id FROM inventory.items WHERE category_code = 'T' AND kind = 'main' AND duration = 'MONTH' LIMIT 1").scalar()
    trip_item = x("""SELECT item_id FROM inventory.usage WHERE vendor_id = :v AND item_id IS NOT NULL GROUP BY 1 ORDER BY count(*) DESC LIMIT 1""",
                  v=vid).scalar()
    # a vendor agreement (VT###): monthly hire of a vehicle + a per-trip rate line
    a = call('post', '/agmt/agreements', {'side': 'buy', 'category_code': 'T', 'party_id': vid, 'warehouse_id': wh, 'start_date': '2026-12-01'})
    assert a['code'].startswith('VT'), a
    assert any(h['code'] == a['code'] for h in call('get', '/agmt/agreements?category=T&side=buy'))
    assert not any(h['code'] == a['code'] for h in call('get', '/agmt/agreements?category=T'))
    hire = call('post', f"/agmt/agreements/{a['agreement_id']}/lines", {'item_id': month_item, 'min_qty': 1, 'unit_rate': 60000, 'vehicleid': veh})
    call('post', f"/agmt/agreements/{a['agreement_id']}/lines", {'item_id': trip_item, 'unit_rate': 2000})
    # Vijay's sheet trips keep their typed cost; a Trip-Board-like row on the hired vehicle with no cost is covered by the hire,
    # one on the trip item with no cost gets the agreement's rate
    for d, item, vh in ((3, month_item, veh), (4, trip_item, None)):
        x("""INSERT INTO inventory.usage (usage_date, category_code, party_id, item_id, qty, unit, source_type, vendor_id, vehicleid,
                 sell_amount, rate_source, description)
             VALUES (make_date(2026, 12, :d), 'T', (SELECT party_id FROM inventory.parties WHERE party_type = 'customer' LIMIT 1),
                 :i, 1, 'TRIP', 'manual', :v, :vh, 1000, 'manual', 'check trip')""", d=d, i=item, v=vid, vh=vh)
    out = call('post', '/payables/build', {'month': '2026-12'})
    assert out['bills'] >= 20 and out['costed from agreements'] >= 2, out
    srcs = dict(x("SELECT buy_source, count(*) FROM inventory.usage WHERE description = 'check trip' GROUP BY 1").all())
    assert srcs == {'included': 1, 'agreement': 1}, srcs
    bills = call('get', '/payables/bills?month=2026-12')
    vb = next(b for b in bills if b['agreement_code'] == a['code'])
    full = call('get', f"/payables/bills/{vb['bill_id']}")
    kinds = {ln['kind'] for ln in full['lines']}
    assert {'fee', 'included', 'trip'} <= kinds, kinds
    fee = next(ln for ln in full['lines'] if ln['kind'] == 'fee')
    assert fee['amount'] == 60000 and fee['vehicleid'] == veh, fee
    assert not any(b['party_name'] == 'Cologic (own)' for b in bills)          # own trucks get no bill
    # draft edits, vendor's bill, approve
    full = call('post', f"/payables/bills/{vb['bill_id']}/lines", {'description': 'Damage deduction', 'amount': -500})
    assert full['total'] == vb['total'] - 500
    full = call('put', f"/payables/bills/{vb['bill_id']}", {'bill_date': '2026-12-19', 'vendor_bill_no': 'VJ-12', 'vendor_bill_date': '2026-12-19',
                                                          'vendor_amount': full['total'] + 1000})
    assert full['difference'] == 1000
    ok = call('post', f"/payables/bills/{vb['bill_id']}/approve", {})
    assert ok['bill_no'].startswith('VB/26-27/') and ok['due_date'] and ok['status'] == 'approved'
    again = call('post', '/payables/build', {'month': '2026-12'})
    assert again['bills'] == out['bills'] - 1, (out, again)                   # the approved agreement period: no second fee
    assert not x("SELECT 1 FROM inventory.vendor_bill_lines l JOIN inventory.vendor_bills b USING (bill_id) WHERE b.agreement_id = :a "
                 "AND b.status = 'draft'", a=a['agreement_id']).first()
    # payment, ledger, outstanding
    pm = call('post', '/payables/payments', {'party_id': vid, 'payment_date': '2026-12-20', 'amount': 50000, 'mode': 'upi', 'reference': 'UTR9'})
    assert pm['payment_no'].startswith('PV/26-27/')
    assert call('get', f"/payables/bills/{vb['bill_id']}")['balance'] == round(ok['total'] - 50000, 2)
    led = call('get', f'/payables/ledger?party_id={vid}')
    assert [r['doc_type'] for r in led] == ['bill', 'payment'] and led[-1]['balance'] == round(ok['total'] - 50000, 2), led
    assert next(o for o in call('get', '/payables/outstanding') if o['party_id'] == vid)['owed'] == round(ok['total'] - 50000, 2)
    pays = call('get', f'/payables/payments?party_id={vid}')
    call('delete', f"/payables/bill-allocations/{pays[0]['allocations'][0]['allocation_id']}")
    assert call('post', f"/payables/payments/{pm['payment_id']}/allocate", {'auto': True})['unallocated'] == 0
    # cancel another approved bill with nothing paid: its trips are free again
    other = next(b for b in call('get', '/payables/bills?month=2026-12&status=draft'))
    call('put', f"/payables/bills/{other['bill_id']}", {'bill_date': '2026-12-20'})
    call('post', f"/payables/bills/{other['bill_id']}/approve", {})
    gone = call('post', f"/payables/bills/{other['bill_id']}/cancel", {'reason': 'check'})
    assert gone['status'] == 'cancelled' and all(not ln['usage'] for ln in gone['lines'])
    assert hire['code'].startswith('C')
    # refusals last (the first one rolls back the work above, so the others only check the answer)
    late = next(b for b in call('get', '/payables/bills?month=2026-12&status=draft'))
    call('post', f"/payables/bills/{late['bill_id']}/approve", {}, 400)      # dated 31 Dec: in the future
    call('post', f"/payables/bills/{vb['bill_id']}/cancel", {'reason': 'x'}, 400)
    call('post', f"/payables/bills/{vb['bill_id']}/approve", {}, 400)
    call('post', '/payables/payments', {'party_id': vid, 'amount': 0}, 400)
    sell = x("SELECT agreement_id FROM inventory.agreements WHERE side = 'sell' ORDER BY code LIMIT 1").scalar()
    call('post', f"/agmt/agreements/{sell}/lines", {'item_id': trip_item, 'vehicleid': veh}, 400)   # vehicle only on a vendor line
    call('post', '/agmt/agreements', {'side': 'buy', 'category_code': 'T', 'party_id': opts['parties'][0]['party_id'] if opts['parties'][0]['party_type'] == 'customer' else 1,
                                      'warehouse_id': wh}, 400)


CHECKS = {f.__name__: f for f in (cities, customers, categories, transport, warehouse, rates, agreements, vehicles, distribution, catalogue, agmt, usage, invoicing, payables)}

if __name__ == '__main__':
    sys.exit(0 if run(sys.argv[1:] or list(CHECKS)) else 1)
