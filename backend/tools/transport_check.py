"""The transport brief's acceptance tests (§8), adapted, run against /api/v1/transport without changing data.

    backend\\venv\\Scripts\\python.exe -X utf8 backend\\tools\\transport_check.py

Everything runs inside one outer transaction that is rolled back at the end; the app's own commits and rollbacks become
savepoints (join_transaction_mode='create_savepoint'), so a refused action rolls back only itself, as in real use.
"""
import os
import sys
from datetime import timedelta

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, BACKEND)
os.chdir(BACKEND)
import app as appmod  # noqa: E402
from flask_jwt_extended import create_access_token  # noqa: E402
from sqlalchemy import text  # noqa: E402

from models import db  # noqa: E402
from services.transport.rules import IST, now_utc, rate_check  # noqa: E402

app = appmod.app
FAILS = []
N = [0]


def check(cond, what):
    N[0] += 1
    print(f"{'ok  ' if cond else 'FAIL'} {what}")
    if not cond:
        FAILS.append(what)


def main():
    with app.app_context():
        conn = db.engine.connect()
        outer = conn.begin()
        factory = db.session.session_factory
        real_class = factory.class_

        class Bound(real_class):            # Flask-SQLAlchemy's get_bind ignores bind=; force the test connection
            def get_bind(self, *a, **k):
                return conn
        db.session.remove()
        factory.class_ = Bound
        factory.configure(bind=conn, join_transaction_mode='create_savepoint')
        try:
            isolation_guard()
            run()
        finally:
            db.session.remove()
            outer.rollback()
            conn.close()
            factory.class_ = real_class
            factory.kw.pop('bind', None)
            factory.kw.pop('join_transaction_mode', None)
    print(f'\n{N[0]} checks, ' + ('ALL OK' if not FAILS else f'{len(FAILS)} FAILED: {FAILS}'))
    return not FAILS


def isolation_guard():
    """Commit a marker through the app's session and make sure another connection cannot see it; abort if it can."""
    sql("INSERT INTO inventory.settings (setting_code, setting_value) VALUES ('TRANSPORT_CHECK_MARKER', 'x')")
    db.session.commit()
    with db.engine.connect() as other:
        seen = other.execute(text("SELECT COUNT(*) FROM inventory.settings WHERE setting_code = 'TRANSPORT_CHECK_MARKER'")).scalar()
        if seen:
            other.execute(text("DELETE FROM inventory.settings WHERE setting_code = 'TRANSPORT_CHECK_MARKER'"))
            other.commit()
            raise SystemExit('ABORT: writes are not isolated (they would be committed). Nothing else was run.')
    print('ok   writes are isolated (rolled back at the end)')


def client(login):
    c = app.test_client()
    h = {'Authorization': 'Bearer ' + create_access_token(identity=str(login))}

    def call(method, path, body=None, expect=200, raw=False):
        r = getattr(c, method)('/api/v1/transport' + path, json=body, headers=h)
        if raw:
            return r
        j = r.get_json(silent=True) or {}
        ok = r.status_code == expect
        print(f"{'ok  ' if ok else 'FAIL'} {r.status_code} {method.upper():4} {path:42} {(j.get('message') or '')[:100]}")
        N[0] += 1
        if not ok:
            FAILS.append(f'{method} {path} -> {r.status_code} {j.get("message")}')
        return j.get('data')
    return call


def sql(s, **p):
    return db.session.execute(text(s), p)


def run():
    admin = client(2)          # admin + transport_approver (migration 027)
    other = client(3)          # a login with no CoLo roles

    print('--- rules (brief §5.1 worked examples)')
    check(rate_check(100000, 105000, 10)[0] == 'Auto', '+5% Auto')
    check(rate_check(100000, 120000, 10)[:2] == ('Pending', 20), '+20% Pending')
    check(rate_check(100000, 80000, 10)[0] == 'Auto', '-20% Auto with low rates off')
    check(rate_check(100000, 75000, 10, True, 20)[0] == 'Pending', '-25% Pending with low rates on (20%)')

    print('--- 1. settings, customer, locations, extras rates')
    admin('post', '/settings', {'TRANSPORT_RATE_APPROVAL_LIMIT_PCT': 10, 'TRANSPORT_APPROVE_LOW_RATES': False,
                                'TRANSPORT_RATE_APPROVER_ROLES': 'transport_approver', 'TRANSPORT_ENFORCE_SCREEN_ROLES': False})
    admin('post', '/settings', {'TRANSPORT_RATE_APPROVAL_LIMIT_PCT': 150}, 400)
    opts = admin('get', '/options')
    check('transport_approver' in opts['my_roles'] and opts['can_decide'], 'login 2 can decide')
    cust = admin('post', '/customers', {'brand_name': 'Check Transport Foods'})
    admin('post', '/customers', {'brand_name': 'check transport foods'}, 400)
    bid = cust['brand_id']
    city = sql("SELECT city_id FROM inventory.cities WHERE city_name = 'Mumbai'").scalar()
    a = admin('post', '/locations', {'name': 'Check Factory', 'location_type_id': 2, 'city_id': city, 'brand_id': bid})
    b = admin('post', '/locations', {'name': 'Check Depot', 'location_type_id': 4, 'city_id': city})
    admin('post', '/locations', {'name': 'Check Depot', 'city_id': city}, 400)
    admin('post', '/locations', {'name': 'A store', 'location_type_id': 3, 'city_id': city}, 400)
    found = admin('get', f'/locations?q=Check&brand_id={bid}')
    check(found and found[0]['location_id'] == a['location_id'], "the customer's own place is listed first")
    # a v2 agreement (043): a parent line (Tata Ace ambient month, so it does not change the 14 FT frozen suggestion below)
    # and the extras under it, each with a price row
    ag = sql("""INSERT INTO inventory.agreements (code, party_id, category_code, warehouse_id, city_id, start_date)
                VALUES ('CHK1', :b, 'T', 1, :c, CURRENT_DATE - 30) RETURNING agreement_id""", b=bid, c=city).scalar()
    item = lambda code: sql('SELECT item_id FROM inventory.items WHERE code = :c', c=code).scalar()

    def agline(code, rate, parent=None):
        lid = sql("""INSERT INTO inventory.agreement_lines (agreement_id, item_id, parent_line_id) VALUES (:a, :i, :p)
                     RETURNING line_id""", a=ag, i=item(code), p=parent).scalar()
        sql("""INSERT INTO inventory.agreement_line_prices (line_id, from_date, unit_rate) VALUES (:l, CURRENT_DATE - 30, :r)""",
            l=lid, r=rate)
        return lid
    parent = agline('T-INTRA-M-ACE-A', 30000)
    for code, rate in (('T-A05', 200), ('T-A04', 15), ('T-A07', 300)):
        agline(code, rate, parent)
    db.session.commit()      # into the savepoint, so a later refused call (which rolls back) keeps it
    sug = admin('post', '/suggest-rate', {'brand_id': bid, 'vehicle_type_id': 4, 'temperature': 'TF',     # 14 FT
                                          'from_location_id': a['location_id'], 'to_location_id': b['location_id']})
    check(sug['service'] == 'intra' and sug['price_basis'] == 'rate_card' and sug['rate'] == 9000 and sug['rate_card_id'],
          f"intra-city 14 FT frozen suggests the Mumbai Rate Card 9000 ({sug['note']})")
    none = admin('post', '/suggest-rate', {'brand_id': bid, 'vehicle_type_id': 9, 'temperature': 'TA',
                                           'from_location_id': a['location_id'], 'to_location_id': b['location_id']})
    check(none['price_basis'] == 'manual' and none['rate'] is None, f"no item -> typed by hand ({none['note']})")
    l14 = agline('T-INTRA-T-14FT-F', 8500)
    db.session.commit()
    sug2 = admin('post', '/suggest-rate', {'brand_id': bid, 'vehicle_type_id': 4, 'temperature': 'TF',
                                           'from_location_id': a['location_id'], 'to_location_id': b['location_id']})
    check(sug2['price_basis'] == 'agreement' and sug2['rate'] == 8500 and sug2['agreement_line_id'] == l14,
          f"the customer's agreement line beats the Rate Card ({sug2['note']})")
    sql('UPDATE inventory.agreement_lines SET is_active = false WHERE line_id = :l', l=l14)

    print('--- 2. quote with 2 trips, edit once, Send, Confirm')
    tomorrow = (now_utc().astimezone(IST).date() + timedelta(days=1)).isoformat()
    line = {'from_location_id': a['location_id'], 'to_location_id': b['location_id'], 'vehicle_type_id': 4,
            'temperature': 'TF', 'pickup_date': tomorrow, 'quoted_rate': 100000}
    admin('post', '/quotes', {'brand_id': bid, 'lines': []}, 400)
    admin('post', '/quotes', {'brand_id': bid, 'lines': [dict(line, quoted_rate=0)]}, 400)
    qt = admin('post', '/quotes', {'brand_id': bid, 'contact_name': 'Ravi', 'lines': [line, line],
                                   'followup_date': (now_utc().date() - timedelta(days=2)).isoformat()})
    qid = qt['quote_id']
    qt = admin('post', '/quotes', {'quote_id': qid, 'brand_id': bid, 'lines': [line, dict(line, quantity='20 pallets')],
                                   'change_note': 'qty', 'followup_date': (now_utc().date() - timedelta(days=2)).isoformat()})
    check(len(qt['history']) == 1 and qt['history'][0]['version_no'] == 1, 'history shows version 1')
    check(qt['approval'] is None and qt['party_id'] == bid, 'well above the floor: no approval needed; v2 quote (party_id)')
    admin('post', f'/quotes/{qid}/stage', {'stage': 'Sent'})
    admin('post', f'/quotes/{qid}/stage', {'stage': 'Lost'}, 400)
    conf = admin('post', f'/quotes/{qid}/confirm')
    check(len(conf['trip_nos']) == 2 and all(n.startswith('TRP-') for n in conf['trip_nos']), f"2 trips {conf['trip_nos']}")
    trips = sql("""SELECT t.trip_id FROM inventory.colo_trips t JOIN inventory.quote_lines l ON l.line_id = t.quote_line_id
                    WHERE l.quote_id = :q ORDER BY t.trip_id""", q=qid).scalars().all()
    t1, t2 = trips
    board = admin('get', '/trips?bucket=Needs%20vendor')
    check(sum(1 for x in board['items'] if x['trip_id'] in trips) == 2, 'both trips in Needs vendor')
    n_conf = sql("SELECT COUNT(*) FROM inventory.transport_alerts WHERE stage = 'Confirmed' AND trip_id = ANY(:t)", t=trips).scalar()
    check(n_conf == 2, '2 Confirmed alerts')
    check(admin('get', f'/trips/{t1}')['city_name'] == 'Mumbai', "trip city = the pickup's city")
    check(admin('get', f'/trips/{t1}')['item_code'] == 'T-INTRA-T-14FT-F', 'the trip is billed as the v2 trip item')

    print('--- 2b. quote below the Rate Card floor (v2 approvals)')
    sql("""UPDATE inventory.rate_card SET floor_rate = 8000 WHERE item_id = :i AND city_id = :c AND vehicle_type_id IS NULL
            AND CURRENT_DATE BETWEEN from_date AND COALESCE(to_date, '9999-12-31')""", i=item('T-INTRA-T-14FT-F'), c=city)
    db.session.commit()
    low = dict(line, quoted_rate=7500, price_basis='rate_card')
    fq = admin('post', '/quotes', {'brand_id': bid, 'lines': [low]})
    fid = fq['quote_id']
    check(fq['approval'] == 'Pending' and fq['lines'][0]['floor_rate'] == 8000 and 'floor' in fq['approval_reason'],
          f"7500 below the 8000 floor -> Pending ({fq['approval_reason']})")
    admin('post', f'/quotes/{fid}/stage', {'stage': 'Sent'}, 400)                          # not before approval
    admin('post', f'/quotes/{fid}/confirm', None, 400)
    check(any(x['quote_id'] == fid for x in admin('get', '/approvals')['quotes']), 'listed in Rate Approvals')
    other('post', '/approvals/decide', {'quote_id': fid, 'decision': 'Approved'}, 403)
    admin('post', '/approvals/decide', {'quote_id': fid, 'decision': 'Refused'}, 400)      # reason needed
    rf = admin('post', '/approvals/decide', {'quote_id': fid, 'decision': 'Refused', 'note': 'too low'})
    check(rf['approval'] == 'Refused', 'refused')
    admin('post', f'/quotes/{fid}/stage', {'stage': 'Sent'}, 400)                          # refused: change it first
    fq = admin('post', '/quotes', {'quote_id': fid, 'brand_id': bid, 'lines': [dict(low, quoted_rate=7800)]})
    check(fq['approval'] == 'Pending', 'edited -> asks again')
    ok = admin('post', '/approvals/decide', {'quote_id': fid, 'decision': 'Approved'})
    check(ok['approval'] == 'Approved', 'approved')
    fq = admin('post', '/quotes', {'quote_id': fid, 'brand_id': bid, 'lines': [dict(low, quoted_rate=7800)], 'change_note': 'same'})
    check(fq['approval'] == 'Approved', 'saved again unchanged: stays approved')
    admin('post', f'/quotes/{fid}/stage', {'stage': 'Sent'})
    ag_q = admin('post', '/quotes', {'brand_id': bid, 'lines': [dict(low, price_basis='agreement')]})
    check(ag_q['approval'] is None, 'a line priced on the customer agreement needs no floor approval')
    check(sql("SELECT count(*) FROM inventory.approvals WHERE object_type = 'quote' AND object_id = :q", q=fid).scalar() == 2,
          'approvals log: the refused request and the approved one')

    print('--- 3. rates')
    vendor = sql('SELECT vendor_id FROM inventory.vendors WHERE active ORDER BY vendor_id LIMIT 1').scalar()
    asg = {'vendor_id': vendor, 'regn_no': 'MH01AB1234', 'driver_name': 'Check Driver', 'driver_phone': '9000000001'}
    admin('post', f'/trips/{t1}/assign', dict(asg, vendor_rate=105000, advance_paid=200000), 400)
    r1 = admin('post', f'/trips/{t1}/assign', dict(asg, vendor_rate=105000, advance_paid=10000))
    check(r1['approval'] == 'Auto' and r1['gap_pct'] == 5 and r1['trip']['bucket'] == 'Ready to start', f"trip 1 Auto +5% ({r1['message']})")
    r2 = admin('post', f'/trips/{t2}/assign', dict(asg, vendor_rate=120000))
    check(r2['approval'] == 'Pending' and r2['trip']['bucket'] == 'Pending approval', f"trip 2 Pending ({r2['message']})")
    check(sql("SELECT COUNT(*) FROM inventory.transport_alerts WHERE stage = 'Rate' AND trip_id = :t", t=t2).scalar() == 1, 'Rate alert')
    check(sql('SELECT COUNT(*) FROM inventory.drivers WHERE phone = :p', p='9000000001').scalar() == 1, 'driver quick-added once')

    print('--- 4. approvals')
    ap = other('get', '/approvals')
    check(ap['can_decide'] is False and 'roles' in ap['message'], 'login without the role sees why it cannot decide')
    other('post', '/approvals/decide', {'trip_id': t2, 'decision': 'Approved'}, 403)
    admin('post', '/approvals/decide', {'trip_id': t2, 'decision': 'Renegotiate'}, 400)
    rn = admin('post', '/approvals/decide', {'trip_id': t2, 'decision': 'Renegotiate', 'note': 'too high'})
    check(rn['bucket'] == 'Needs vendor' and rn['vendor_rate'] is None, 'renegotiated -> Needs vendor, vendor rate cleared')
    admin('post', '/approvals/decide', {'trip_id': t2, 'decision': 'Approved'}, 400)      # no longer pending
    admin('post', f'/trips/{t2}/assign', dict(asg, vendor_rate=118000))
    pend = admin('get', '/approvals')
    row = next(x for x in pend['pending'] if x['trip_id'] == t2)
    check(row['renegotiations'] == 1 and row['last_refused_rate'] == 120000, 'renegotiations and last refused rate shown')
    print('--- 5. start')
    admin('post', f'/trips/{t2}/start', {}, 400)                                           # still pending
    ok = admin('post', '/approvals/decide', {'trip_id': t2, 'decision': 'Approved'})
    check(ok['bucket'] == 'Ready to start', 'approved -> Ready to start')
    future = (now_utc() + timedelta(hours=3)).astimezone(IST).strftime('%Y-%m-%dT%H:%M')
    admin('post', f'/trips/{t1}/start', {'started_at': future}, 400)
    st = admin('post', f'/trips/{t1}/start', {'start_km': 1000})
    check(st['bucket'] == 'On road', 'started -> On road')
    check(sql("SELECT COUNT(*) FROM inventory.transport_alerts WHERE stage = 'Started' AND trip_id = :t", t=t1).scalar() == 1,
          'Started alert')
    admin('post', f'/trips/{t1}/assign', dict(asg, vendor_rate=100000), 400)             # change vendor after start
    admin('post', f'/trips/{t1}/drop', {'reason': 'x'}, 400)                             # drop a started trip

    print('--- 6. end with extras')
    ext = {'waiting_hours': 3, 'extra_km': 20, 'toll_amount': 500, 'unloading_amount': 300, 'extra_drops': 1, 'end_km': 1100}
    admin('post', f'/trips/{t1}/end', dict(ext, end_km=900), 400)                        # end km < start km
    admin('post', f'/trips/{t1}/end', dict(ext, waiting_hours=800), 400)
    e = admin('post', f'/trips/{t1}/end', ext)
    by = {c['addon_code']: c for c in e['extras']}
    for c in e['extras']:
        print(f"     {c['addon_code']} qty {c['qty']} rate {c['rate']} amount {c['amount']} billable {c['billable']} paid {c['paid_amount']} · {c['why']}")
    check(by['A05']['amount'] == 600 and by['A04']['amount'] == 300 and by['A07']['amount'] == 300, 'waiting 600, extra km 300, unloading 300')
    toll_billed = by['A03']['amount'] if by['A03']['billable'] else 0
    drops = by['A01']
    exp_extra = 600 + 300 + 300 + toll_billed + (drops['amount'] if drops['billable'] else 0)
    check(toll_billed == 500 and by['A03']['decided_by'] == 'at actuals', f"toll billed at actuals 500 ({by['A03']['why']})")
    print(f"     extra drop: billable={drops['billable']} · {drops['why']}")
    check(e['billed'] == exp_extra and e['bill_value'] == 100000 + exp_extra, f"extras {e['billed']}, bill value {e['bill_value']}")
    check(e['cost'] == 105800 and e['margin'] == round(100000 + exp_extra - 105800, 2), f"cost 105800, margin {e['margin']}")
    e2 = admin('post', f'/trips/{t1}/end', dict(ext, waiting_hours=4))
    check(e2['billed'] == exp_extra + 200 and e2['margin'] == e['margin'] + 200, 'correction (waiting 4 h) recomputes')
    if not drops['billable']:
        check(any(c['addon_code'] == 'A01' and not c['billable'] for c in e2['trip']['charges']), 'unbilled extra still shown')
    # usage (044): the ended trip at its quoted rate + extras under it, rebuilt by the correction
    u = sql("""SELECT count(*) FILTER (WHERE parent_usage_id IS NULL), count(*) FILTER (WHERE parent_usage_id IS NOT NULL),
                      sum(sell_amount), max(rate_source) FILTER (WHERE parent_usage_id IS NULL),
                      max(buy_amount) FILTER (WHERE parent_usage_id IS NULL)
                 FROM inventory.usage WHERE trip_id = :t""", t=t1).one()
    check(u[0] == 1 and u[3] == 'quote' and float(u[2]) == e2['bill_value'] and float(u[4]) == 105000,
          f'usage at End: 1 trip + {u[1]} extras, sell {u[2]} = bill value, cost 105000, priced by quote')
    check(sql("SELECT count(*) FROM inventory.usage WHERE trip_id = :t AND item_id IS NULL AND parent_usage_id IS NULL", t=t1).scalar() == 0,
          'usage carries the trip item')
    pv = admin('post', f'/trips/{t1}/price-extras', {'waiting_hours': 1})
    check(pv['charges'][0]['amount'] == 200, 'End preview prices without saving')

    print('--- e-way bill')
    admin('post', f'/trips/{t2}/eway', {'action': 'record', 'eway_bill_no': '12345'}, 400)
    ew = admin('post', f'/trips/{t2}/eway', {'action': 'record', 'eway_bill_no': '3410 1234 5678'})
    check(ew['eway_bill_no'] == '341012345678' and ew['eway_valid_until'], f"recorded, valid until {ew['eway_valid_until']}")
    admin('post', f'/trips/{t2}/eway', {'action': 'verify'}, 400)                         # API not set up: plain refusal

    print('--- 7. billed through the customer invoice (v2)')
    from services import invoicing
    month = sql('SELECT to_char(trip_date, \'YYYY-MM\') FROM inventory.colo_trips WHERE trip_id = :t', t=t1).scalar()
    invoicing.build_month(month, bid, 'check')
    iid = sql("""SELECT DISTINCT il.invoice_id FROM inventory.usage u JOIN inventory.invoice_lines il ON il.line_id = u.invoice_line_id
                  WHERE u.trip_id = :t AND u.parent_usage_id IS NULL""", t=t1).scalar()
    check(iid is not None, 'the ended trip is on the draft invoice')
    tb = admin('get', f'/trips/{t1}')
    check(tb['bucket'] == 'Delivered' and not tb['billed'] and tb['bill_value'] == e2['bill_value'],
          f"draft invoice: still Delivered; bill value {tb['bill_value']} from usage")
    invoicing.issue(iid, now_utc().astimezone(IST).date(), 'check')
    db.session.commit()
    tb = admin('get', f'/trips/{t1}')
    check(tb['bucket'] == 'Billed' and tb['invoice_no'] and tb['invoice_no'].startswith('CL/'), f"issued -> Billed on {tb['invoice_no']}")
    check(tb['margin'] == round(tb['bill_value'] - tb['cost'], 2), f"margin {tb['margin']} = bill - cost (usage)")
    admin('post', f'/trips/{t1}/end', dict(ext, waiting_hours=5), 400)                        # billed: no more corrections
    admin('post', f'/trips/{t1}/eway', {'action': 'record', 'eway_bill_no': '341012345679'}, 400)

    print('--- 8. dashboard')
    dash = admin('get', '/dashboard?days=30')
    for k, f in dash['figures'].items():
        d = admin('get', f'/dashboard/drill?kind={k.replace(" ", "%20")}&days=30')
        tot = round(sum((x.get('margin') if k == 'margin' else x.get('bill_value') if k == 'billed' else
                         x.get('total_rate') if d['unit'] == 'quotes' else x.get('quoted_rate')) or 0 for x in d['rows']), 2)
        check(d['count'] == f['count'] and tot == f['total'], f'{k}: {f["count"]} rows, total {f["total"]} = sum of its rows')
    mine = other('get', '/dashboard?days=30&mine=true')
    check(mine['figures']['open_quotes']['count'] == 0 and mine['figures']['margin']['count'] == 0, 'mine only: login 3 sees none')

    print('--- 9. wrong state')
    admin('post', '/quotes', {'quote_id': qid, 'brand_id': bid, 'lines': [line]}, 400)          # edit a Confirmed quote
    admin('post', f'/quotes/{qid}/stage', {'stage': 'Draft'}, 400)
    q2 = admin('post', '/quotes', {'brand_id': bid, 'lines': [line]})
    t3 = admin('post', f"/quotes/{q2['quote_id']}/confirm")
    t3id = sql("SELECT trip_id FROM inventory.colo_trips WHERE trip_no = :n", n=t3['trip_nos'][0]).scalar()
    admin('post', f'/trips/{t3id}/drop', {}, 400)
    admin('post', f'/trips/{t3id}/drop', {'reason': 'customer cancelled'})
    admin('post', f'/trips/{t3id}/start', {}, 400)                                             # start a Lost trip
    admin('post', f'/quotes/{q2["quote_id"]}/confirm', None, 400)                              # confirm twice
    hl = admin('post', '/trips/hail', dict(line, brand_id=bid, quoted_rate=50000))
    h = admin('post', f"/trips/{hl['trip_id']}/assign", dict(asg, vendor_rate=50000))
    check(h['approval'] == 'Pending' and 'hailed' in h['message'], 'hailed truck needs approval even at the quoted rate')

    print('--- 10. access')
    admin('post', '/settings', {'TRANSPORT_ENFORCE_SCREEN_ROLES': True})
    for path in ('/quotes', '/trips', '/approvals', '/dashboard', '/settings'):
        other('get', path, expect=403)
    admin('get', '/quotes')
    admin('post', '/settings/roles', {'login_id': 3, 'role_code': 'sales'})
    other('get', '/quotes')
    other('get', '/trips', expect=403)
    admin('post', '/settings/roles', {'login_id': 2, 'role_code': 'admin', 'grant': False}, 400)


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
