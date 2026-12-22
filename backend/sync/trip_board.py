"""The trip sheet replayed on the Trip Board (decided 2026-12-22): every sheet row goes through the Board's own endpoints, as if
someone did it on the screen: quote -> (floor approval) -> send -> confirm -> assign -> (rate approval) -> start -> end, or drop.
Temporary sync code (sync/__init__.py): nothing here is used by the app; delete it with the folder at go-live.

Sheet -> Board (one row = one quote with one trip; the trip remembers its row in colo_trips.sheet_row_id, source 'sheet'):
* quote: customer, From, To, Vehicle size, Frozen/Chilled/Ambient, Inter/Intra, Date, TripCharge (the quoted rate).
  Below the Rate Card floor -> approved "agreed in the sheet".
* assign: Supplier (vendor), Cost (vendor rate), truck 'NOTRECORDED', driver 'NOT RECORDED' (the sheet has neither). No cost or
  supplier -> stays in Needs vendor. A vendor rate over the limit -> approved "agreed in the sheet".
* start 09:00 / end 18:00 IST on the trip date ("next day" in the status = end the next day; never later than now); status
  in transit / point done -> started; completed -> ended with Mathadi -> mathadi, Loading/Unloading -> loading (other extras are
  added by hand on the Board). Cancelled / rejected -> dropped with the sheet's words.
* A re-run moves trips forward only. A changed row whose quote is already confirmed is reported, not rewritten (vendor / cost are
  re-assigned while the trip has not started; the extras are corrected at End while it is not invoiced). A row gone from the
  sheet: dropped if not started, else reported.

All of it runs in one database transaction (the app's commits become savepoints, as in tools/transport_check.py), committed only
with --apply.
"""
import json
import os
import re
import sys
from datetime import date, datetime, timedelta

from sync import trip_sheet

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGREED = 'agreed in the sheet'
EXTRAS = [(r'mathadi', 'mathadi_amount'), (r'loading|unloading', 'loading_amount')]
QUOTE_FIELDS = ('brand', 'from', 'to', 'vehicle', 'temperature', 'type', 'amount', 'date')


def _target(r):
    s = (r['status'] or '').lower()
    if re.search(r'cancel|reject', s):
        return 'Lost'
    if re.search(r'complet', s):
        return 'Ended'
    if re.search(r'transit|halting|point done', s):
        return 'Started'
    return 'Confirmed'


def _ist(d, hh, s):
    t = datetime(d.year, d.month, d.day, hh)
    if 'next day' in (s or '').lower():
        t += timedelta(days=1)
    return min(t, datetime.now() - timedelta(minutes=1)).strftime('%Y-%m-%dT%H:%M')


def _extras(r):
    out = {}
    for x in r['extras'] or []:
        for pat, field in EXTRAS:
            if x.get('amount') and re.search(pat, x.get('name') or '', re.I):
                out[field] = out.get(field, 0) + float(x['amount'])
                break
    return out


def run(rows, batch, apply=False, fresh=False, login=2):
    sys.path.insert(0, BACKEND)
    os.chdir(BACKEND)
    import app as appmod
    from flask_jwt_extended import create_access_token
    from models import db

    app = appmod.app
    with app.app_context():
        conn = db.engine.connect()
        outer = conn.begin()
        factory = db.session.session_factory
        real = factory.class_

        class Bound(real):
            def get_bind(self, *a, **k):
                return conn
        db.session.remove()
        factory.class_ = Bound
        factory.configure(bind=conn, join_transaction_mode='create_savepoint')
        try:
            client = app.test_client()
            hdr = {'Authorization': 'Bearer ' + create_access_token(identity=str(login))}
            cur = conn.connection.cursor()
            if fresh:
                _wipe(cur)
            rep = _replay(cur, client, hdr, rows, batch, db.session.remove)
            db.session.remove()
            (outer.commit if apply else outer.rollback)()
            return rep
        except Exception:
            db.session.remove()
            outer.rollback()
            raise
        finally:
            conn.close()
            factory.class_ = real
            factory.kw.pop('bind', None)
            factory.kw.pop('join_transaction_mode', None)


def _wipe(cur):
    """--fresh: every sheet trip goes, with its quote, approvals and usage (stops, charges, alerts, usage cascade); invoices or vendor
    bills holding that usage go too (dev data)."""
    cur.execute("SELECT trip_id, quote_line_id FROM inventory.colo_trips WHERE source = 'sheet'")
    trips = cur.fetchall()
    tids, lines = [t for t, _ in trips], [ln for _, ln in trips if ln]
    cur.execute("SELECT DISTINCT quote_id FROM inventory.quote_lines WHERE line_id = ANY(%s)", (lines,))
    qids = [r[0] for r in cur.fetchall()]
    cur.execute("""DELETE FROM inventory.invoices WHERE invoice_id IN (SELECT l.invoice_id FROM inventory.invoice_lines l
                    JOIN inventory.usage u ON u.invoice_line_id = l.line_id WHERE u.trip_id = ANY(%s))""", (tids,))
    cur.execute("""DELETE FROM inventory.vendor_bills WHERE bill_id IN (SELECT l.bill_id FROM inventory.vendor_bill_lines l
                    JOIN inventory.usage u ON u.vendor_bill_line_id = l.line_id WHERE u.trip_id = ANY(%s))""", (tids,))
    cur.execute("DELETE FROM inventory.approvals WHERE (object_type = 'trip_vendor_rate' AND object_id = ANY(%s)) "
                "OR (object_type = 'quote' AND object_id = ANY(%s))", (tids, qids))
    cur.execute("DELETE FROM inventory.colo_trips WHERE trip_id = ANY(%s)", (tids,))
    cur.execute("DELETE FROM inventory.quotes WHERE quote_id = ANY(%s)", (qids,))


class Refused(Exception):
    pass


def _replay(cur, client, hdr, rows, batch, reset):
    def call(method, path, body=None):
        r = getattr(client, method)('/api/v1/transport' + path, json=body, headers=hdr)
        reset()                                          # the app's session must not outlive the call (savepoints)
        j = r.get_json(silent=True) or {}
        if r.status_code != 200:
            raise Refused(f"{method.upper()} {path}: {j.get('message') or r.status_code}")
        return j.get('data')

    ctx = trip_sheet._Ctx(cur, batch)
    cur.execute("""SELECT sheet_row_id, trip_id, stage, import_row FROM inventory.colo_trips
                    WHERE source = 'sheet' AND sheet_row_id IS NOT NULL""")
    have = {r[0]: {'trip_id': r[1], 'stage': r[2], 'row': r[3] or {}} for r in cur.fetchall()}
    cur.execute("SELECT driver_id FROM inventory.drivers WHERE name = 'NOT RECORDED' ORDER BY driver_id LIMIT 1")
    driver = (cur.fetchone() or [None])[0]
    rep = {'rows read': len(rows), 'new trips': 0, 'unchanged': 0, 'moved on': 0, 'held': [], 'refused': [],
           'changed after confirm (not applied)': [], 'short of the sheet': [], 'dropped (gone from the sheet)': 0, 'approved as agreed': 0}
    seen = set()

    for r in sorted(rows, key=lambda x: (x['date'] or date.max, x['row'])):
        rid = r['row_id']
        if not rid or rid in seen:
            rep['held'].append({'row': r['row'], 'why': 'no Row_ID' if not rid else f'Row_ID {rid} appears twice'})
            continue
        seen.add(rid)
        old = have.get(rid)
        fp = trip_sheet._fingerprint(r)
        if old and old['row'].get('fingerprint') == fp:
            rep['unchanged'] += 1
            continue
        v, why, _slip = trip_sheet._values(ctx, r)
        if not why and not v['vt']:
            why = 'no vehicle size'
        if not why and not r['amount']:
            why = 'no TripCharge'
        if why:
            rep['held'].append({'row': r['row'], 'brand': r['brand'], 'date': str(r['date']), 'why': why})
            continue
        row = {k: (x.isoformat() if hasattr(x, 'isoformat') else x) for k, x in r.items()}
        row.update(fingerprint=fp, status_text=r['status'])
        cur.execute('SAVEPOINT sheet_row')
        try:
            if old:
                tid, stage = old['trip_id'], old['stage']
                changed = [k for k in QUOTE_FIELDS if str(old['row'].get(k)) != str(row.get(k))]
                if changed:
                    rep['changed after confirm (not applied)'].append({'row': r['row'], 'trip': tid, 'fields': ', '.join(changed)})
            else:
                body = {'brand_id': v['b'], 'note': f"from trip sheet row {r['row']} ({r['sheet_source'] or '?'})",
                        'lines': [{'from_location_id': v['f'], 'to_location_id': v['t'], 'vehicle_type_id': v['vt'],
                                   'temperature': v['temp'], 'service': v['kind'], 'pickup_date': v['d'].isoformat(),
                                   'quoted_rate': r['amount'], 'price_basis': 'manual'}]}
                qt = call('post', '/quotes', body)
                if qt.get('approval') == 'Pending':
                    call('post', '/approvals/decide', {'quote_id': qt['quote_id'], 'decision': 'Approved', 'note': AGREED})
                    rep['approved as agreed'] += 1
                call('post', f"/quotes/{qt['quote_id']}/stage", {'stage': 'Sent'})
                call('post', f"/quotes/{qt['quote_id']}/confirm")
                cur.execute('SELECT trip_id FROM inventory.quote_lines WHERE quote_id = %s', (qt['quote_id'],))
                tid, stage = cur.fetchone()[0], 'Confirmed'
                rep['new trips'] += 1
            cur.execute("""UPDATE inventory.colo_trips SET source = 'sheet', sheet_row_id = %s, sheet_source = %s, import_row = %s,
                                  import_batch = %s WHERE trip_id = %s""", (rid, r['sheet_source'], json.dumps(row, default=str), batch, tid))
            moved = _advance(call, cur, tid, stage, r, v, driver, rep)
            if moved and old:
                rep['moved on'] += 1
            cur.execute("SELECT driver_id FROM inventory.colo_trips WHERE trip_id = %s", (tid,))
            driver = driver or (cur.fetchone() or [None])[0]
            cur.execute('RELEASE SAVEPOINT sheet_row')
        except Refused as e:
            cur.execute('ROLLBACK TO SAVEPOINT sheet_row')
            rep['refused'].append({'row': r['row'], 'brand': r['brand'], 'why': str(e)})

    for rid, o in have.items():
        if rid in seen or not rows:
            continue
        if o['stage'] == 'Confirmed':
            try:
                call('post', f"/trips/{o['trip_id']}/drop", {'reason': 'Row removed from the trip sheet'})
                rep['dropped (gone from the sheet)'] += 1
            except Refused as e:
                rep['refused'].append({'trip': o['trip_id'], 'why': str(e)})
        elif o['stage'] in ('Started', 'Ended'):
            rep['refused'].append({'trip': o['trip_id'], 'why': f"row {rid} gone from the sheet but the trip is {o['stage']}"})
    rep['created'] = ctx.created
    cur.execute("""SELECT stage, rate_approval, count(*) FROM inventory.colo_trips WHERE source = 'sheet' GROUP BY 1, 2""")
    from services.transport.rules import bucket
    tabs = {}
    for st, ap, n in cur.fetchall():
        b = bucket(st, ap)
        tabs[b] = tabs.get(b, 0) + n
    rep['trip board tabs'] = tabs
    return rep


def _advance(call, cur, tid, stage, r, v, driver, rep):
    """Move one trip forward to where the sheet says it is. -> True when something was done."""
    target, done = _target(r), False
    cur.execute('SELECT vendor_id, vendor_rate, rate_approval FROM inventory.colo_trips WHERE trip_id = %s', (tid,))
    vendor, vrate, appr = cur.fetchone()
    if stage == 'Confirmed':
        if target == 'Lost':
            call('post', f'/trips/{tid}/drop', {'reason': f"Trip sheet: {r['status']}"})
            return True
        if v['v'] and r['cost'] and (vendor != v['v'] or float(vrate or 0) != float(r['cost'])):
            body = {'vendor_id': v['v'], 'regn_no': 'NOTRECORDED', 'vendor_rate': r['cost'], 'note': 'from the trip sheet'}
            body.update({'driver_id': driver} if driver else {'driver_name': 'NOT RECORDED'})
            res = call('post', f'/trips/{tid}/assign', body)
            appr, done = res['approval'], True
            if appr == 'Pending':
                call('post', '/approvals/decide', {'trip_id': tid, 'decision': 'Approved', 'note': AGREED})
                rep['approved as agreed'] += 1
                appr = 'Approved'
        if target in ('Started', 'Ended') and appr in ('Auto', 'Approved', 'NotNeeded'):
            call('post', f'/trips/{tid}/start', {'started_at': _ist(v['d'], 9, ''), 'note': 'from the trip sheet'})
            stage, done = 'Started', True
    elif target == 'Lost':
        rep['refused'].append({'row': r['row'], 'trip': tid, 'why': f'cancelled in the sheet but the trip is {stage}'})
    if target == 'Ended' and stage in ('Started', 'Ended'):
        call('post', f'/trips/{tid}/end', {'ended_at': _ist(v['d'], 18, r['status']), 'note': 'from the trip sheet', **_extras(r)})
        stage, done = 'Ended', True
    if target in ('Started', 'Ended') and stage == 'Confirmed':
        rep['short of the sheet'].append({'row': r['row'], 'brand': r['brand'], 'sheet': r['status'],
                                          'why': 'no supplier' if not v['v'] else 'no cost' if not r['cost'] else 'not assigned'})
    return done
