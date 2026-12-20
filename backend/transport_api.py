"""Transport: quote -> trip -> bill (primary transport). Mounted at /api/v1/transport.

Quotes are the contracting v2 quotes (049: quotes, quote_lines, quote_versions, approvals); a trip is billed through usage and the
customer's invoice (bill value / cost / margin / invoice no. are worked out from usage and issued invoices, never stored).
Rules: primary-transport-quote-to-bill-react-brief.md (copied as is) + docs/transport_trips_design.md +
docs/transport_decisions.md. Pickup / drop places are locations (inventory.locations over inventory.stores, 027).
Every state change locks the row FOR UPDATE, re-checks the stage and commits once; refusals are 400 with a plain message,
access refusals 403. Times are stored UTC and entered / shown in IST.

  GET  /options                          customers, cities, sizes, temperatures, vendors, drivers, my roles
  POST /customers                        quick add a customer (next C## code)
  GET  /locations?q=&city_id=&brand_id=  location picker (the customer's own places and recently used first)
  POST /locations                        new customer warehouse / other address
  POST /suggest-rate                     the price-book rate for a quote line
  GET  /quotes, GET /quotes/<id>, POST /quotes (save), POST /quotes/<id>/stage, POST /quotes/<id>/confirm
  GET  /trips?bucket=&search=, GET /trips/<id>, POST /trips/hail
  POST /trips/<id>/assign|start|end|drop|eway, POST /trips/<id>/price-extras (End preview, nothing saved)
  GET|POST /drivers, PUT /drivers/<id>
  GET  /approvals, POST /approvals/decide (vendor rates: trip_id; quotes below the Rate Card floor: quote_id)
  GET  /dashboard, GET /dashboard/drill?kind=, GET /alerts, POST /alerts/<id>/read
  GET|POST /settings, POST /settings/roles
"""
import json
import re
from datetime import date, timedelta
from decimal import Decimal

from flask import Blueprint, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from admin_api import ApiError, _ok, clean, db, handled, jsonable, next_code, parse, q, rows
from models import user_label
from services.transport import eway, pricing
from services.transport.rules import (BUCKETS, MAX_RATE, bucket, ist, money, now_utc, parse_ist, rate_check,
                                      round2, today_ist, what_to_do)

transport_bp = Blueprint('transport', __name__)

TEMPERATURES = [('TF', 'Frozen'), ('TC', 'Chilled'), ('TA', 'Ambient')]
SETTING_DEFAULTS = {
    'TRANSPORT_RATE_APPROVAL_LIMIT_PCT': '10', 'TRANSPORT_APPROVE_LOW_RATES': 'false', 'TRANSPORT_LOW_RATE_LIMIT_PCT': '20',
    'TRANSPORT_RATE_APPROVER_ROLES': 'transport_approver', 'TRANSPORT_HAIL_NEEDS_APPROVAL': 'true',
    'TRANSPORT_ALERT_EMAIL_ENABLED': 'false', 'TRANSPORT_ALERT_STAGES': 'Confirmed,Started,Ended',
    'TRANSPORT_ENFORCE_SCREEN_ROLES': 'false', 'EWAY_PROVIDER': '', 'EWAY_GSTIN': '',
}
# who may open each screen when TRANSPORT_ENFORCE_SCREEN_ROLES is on (admin always may)
SCREEN_ROLES = {'quotes': {'sales'}, 'trips': {'operations'}, 'approvals': {'transport_approver', 'operations'},
                'dashboard': {'sales'}, 'settings': set()}
SCREEN_NAMES = {'quotes': 'Quotes', 'trips': 'Trip Board', 'approvals': 'Rate Approvals',
                'dashboard': 'Sales Dashboard', 'settings': 'Transport Settings'}


# ---------------------------------------------------------------- who / settings / access
def me():
    ident = get_jwt_identity()
    try:
        return int(ident)
    except (TypeError, ValueError):
        r = q('SELECT "LoginIID" FROM admin."Logins" WHERE "LoginEmailID" = :e', e=str(ident)).first()
        return int(r[0]) if r else None


def me_label():
    return user_label(get_jwt_identity())


def settings():
    s = dict(SETTING_DEFAULTS)
    for code, val in q("SELECT setting_code, setting_value FROM inventory.settings WHERE setting_code = ANY(:c)",
                       c=list(SETTING_DEFAULTS)):
        s[code] = val if val is not None else ''
    return s


def flag(s, code):
    return str(s.get(code, '')).strip().lower() in ('true', '1', 'yes', 'on')


def my_roles(login=None):
    login = login if login is not None else me()
    return {r[0] for r in q('SELECT role_code FROM inventory.colo_login_roles WHERE login_id = :l', l=login)}


def approver_roles(s=None):
    s = s or settings()
    return [r.strip() for r in (s['TRANSPORT_RATE_APPROVER_ROLES'] or '').split(',') if r.strip()]


def can_decide(s=None):
    return bool(set(approver_roles(s)) & my_roles())


def need(screen):
    """Screen access (brief §6 claims). Open to every login unless TRANSPORT_ENFORCE_SCREEN_ROLES is on."""
    s = settings()
    if not flag(s, 'TRANSPORT_ENFORCE_SCREEN_ROLES'):
        return
    roles = my_roles()
    if 'admin' in roles or roles & SCREEN_ROLES[screen]:
        return
    want = ', '.join(sorted(SCREEN_ROLES[screen] | {'admin'}))
    raise ApiError(f'You do not have access to {SCREEN_NAMES[screen]} (needs one of these roles: {want}). '
                   'Ask an admin to give you a role in Transport Settings.', 403)


def one(sql, **p):
    r = rows(sql, **p)
    return r[0] if r else None


def num(v, field, lo=None, hi=None, required=False):
    x = parse('num', v, field)
    if x is None:
        if required:
            raise ApiError(f'{field} is required')
        return None
    if (lo is not None and x < lo) or (hi is not None and x > hi):
        raise ApiError(f'{field} must be between {lo:,} and {hi:,}' if hi is not None else f'{field} must be at least {lo:,}')
    return x


def jsonrow(r):
    return {k: jsonable(v) for k, v in r.items()} if r else r


# ---------------------------------------------------------------- options, customers, locations
@transport_bp.route('/options', methods=['GET'])
@jwt_required()
@handled
def options():
    s = settings()
    return _ok({
        'customers': clean(rows("""SELECT brand_id, brand_name, customer_code, colo_created FROM inventory.brands
                                    WHERE COALESCE(active, true) AND customer_code IS NOT NULL
                                    ORDER BY brand_name""")),
        'cities': clean(rows('SELECT city_id, city_name FROM inventory.cities ORDER BY city_name')),
        'sizes': clean(rows("""SELECT vehicle_type_id, code, name FROM inventory.vehicle_types
                                WHERE is_active ORDER BY rank NULLS LAST, vehicle_type_id""")),      # v2 (043)
        'temperatures': [{'code': c, 'name': n} for c, n in TEMPERATURES],
        'vendors': clean(rows('SELECT vendor_id, vendor_code, name, phone FROM inventory.vendors WHERE active ORDER BY name')),
        'drivers': clean(rows("""SELECT d.driver_id, d.name, d.phone, d.vendor_id, v.name AS vendor_name
                                   FROM inventory.drivers d LEFT JOIN inventory.vendors v ON v.vendor_id = d.vendor_id
                                  WHERE d.active ORDER BY d.name""")),
        'location_types': clean(rows('SELECT location_type_id, code, name FROM inventory.location_types ORDER BY 1')),
        'logins': clean(rows('SELECT "LoginIID" AS login_id, "LoginEmailID" AS email FROM admin."Logins" ORDER BY 1')),
        'me': me(), 'my_roles': sorted(my_roles()), 'can_decide': can_decide(s),
        'limit_pct': float(s['TRANSPORT_RATE_APPROVAL_LIMIT_PCT'] or 0),
        'eway_ready': bool((s['EWAY_PROVIDER'] or '').strip()),
    })


@transport_bp.route('/customers', methods=['POST'])
@jwt_required()
@handled
def quick_add_customer():
    """Quick add (design §3): name + next customer code + billing contact; completed later in Admin › Customers."""
    need('quotes')
    d = request.get_json() or {}
    name = (d.get('brand_name') or '').strip()
    if not name:
        raise ApiError('customer name is required')
    if q('SELECT 1 FROM inventory.brands WHERE lower(trim(brand_name)) = lower(:n)', n=name).first():
        raise ApiError(f'A customer called "{name}" already exists; pick it from the list.')
    q('SELECT pg_advisory_xact_lock(hashtext(\'inventory.brands\'))')
    bid = q('SELECT COALESCE(MAX(brand_id), 0) + 1 FROM inventory.brands').scalar()
    code = next_code('BR', [('inventory.brands', 'customer_code')])
    q("""INSERT INTO inventory.brands (brand_id, brand_name, customer_code, billing_gstin, address, active, colo_created)
         VALUES (:i, :n, :c, :g, :a, true, true)""",
      i=bid, n=name, c=code, g=(d.get('billing_gstin') or '').strip() or None, a=(d.get('address') or '').strip() or None)
    db.session.commit()
    return _ok({'brand_id': bid, 'brand_name': name, 'customer_code': code, 'colo_created': True})


LOC_COLS = """location_id, location_type_id, location_type, name, address, pincode, city_id, city_name, locality, latitude,
              longitude, warehouse_id, brand_id, contact_name, contact_phone, active, colo_created, last_used"""


@transport_bp.route('/locations', methods=['GET'])
@jwt_required()
@handled
def search_locations():
    s = (request.args.get('q') or '').strip()
    s = re.sub(r'([\\%_])', r'\\\1', s)   # typed text is literal (WH_Mum is not a LIKE pattern)
    brand = parse('int', request.args.get('brand_id'), 'brand_id')
    city = parse('int', request.args.get('city_id'), 'city_id')
    ids = [int(x) for x in (request.args.get('ids') or '').split(',') if x.strip().isdigit()]
    if ids:
        return _ok(clean(rows(f'SELECT {LOC_COLS} FROM inventory.locations WHERE location_id = ANY(:ids)', ids=ids)))
    found = rows(f"""
        SELECT {LOC_COLS} FROM inventory.locations l
         WHERE l.active AND (:s = '' OR l.name ILIKE '%' || :s || '%' OR l.address ILIKE '%' || :s || '%'
                OR l.city_name ILIKE :s || '%' OR l.locality ILIKE '%' || :s || '%' OR l.pincode = :s)
           AND (CAST(:city AS int) IS NULL OR l.city_id = :city)
         ORDER BY (l.brand_id = :brand) DESC NULLS LAST, (l.location_type_id IN (1, 2, 4)) DESC,
                  l.last_used DESC NULLS LAST, l.name
         LIMIT 40""", s=s, city=city, brand=brand or 0)
    return _ok(clean(found))


@transport_bp.route('/locations', methods=['POST'])
@jwt_required()
@handled
def create_location():
    """A new pickup / drop place: customer warehouse (2) or other address (4). Stores stay live's (3) and Cologic
    warehouses come from Admin › Cities & Warehouses (1)."""
    d = request.get_json() or {}
    t = parse('int', d.get('location_type_id'), 'location_type_id') or 4
    if t not in (2, 4):
        raise ApiError('only a customer warehouse or another address can be added here')
    name = (d.get('name') or '').strip()
    city = parse('int', d.get('city_id'), 'city_id')
    if not name or not city:
        raise ApiError('name and city are required')
    pin = (d.get('pincode') or '').strip() or None
    if pin and not pin.isdigit() or (pin and len(pin) != 6):
        raise ApiError('pincode must be 6 digits')
    dup = one("""SELECT location_id, name FROM inventory.locations WHERE lower(trim(name)) = lower(:n) AND city_id = :c""",
              n=name, c=city)
    if dup:
        raise ApiError(f'"{dup["name"]}" already exists in this city (location {dup["location_id"]}); pick it from the list.')
    q('SELECT pg_advisory_xact_lock(hashtext(\'inventory.stores\'))')
    lid = q('SELECT COALESCE(MAX(store_id), 0) + 1 FROM inventory.stores').scalar()
    q("""INSERT INTO inventory.stores (store_id, store_name, address, pincode, city_id, latitude, longitude, location_type_id,
                                       brand_id, contact_name, contact_phone, active, colo_created)
         VALUES (:i, :n, :a, :p, :c, :la, :lo, :t, :b, :cn, :cp, true, true)""",
      i=lid, n=name, a=(d.get('address') or '').strip() or None, p=pin, c=city,
      la=parse('num', d.get('latitude'), 'latitude'), lo=parse('num', d.get('longitude'), 'longitude'), t=t,
      b=parse('int', d.get('brand_id'), 'brand_id'), cn=(d.get('contact_name') or '').strip() or None,
      cp=(d.get('contact_phone') or '').strip() or None)
    db.session.commit()
    return _ok(clean(rows(f'SELECT {LOC_COLS} FROM inventory.locations WHERE location_id = :i', i=lid))[0])


def service_for(from_id, to_id):
    a, b = pricing.location(from_id), pricing.location(to_id)
    if not a or not b:
        raise ApiError('pickup or drop location not found')
    return 'intra' if (a['city_id'] and a['city_id'] == b['city_id']) else 'inter'


@transport_bp.route('/suggest-rate', methods=['POST'])
@jwt_required()
@handled
def suggest_rate():
    d = request.get_json() or {}
    f, t = parse('int', d.get('from_location_id'), 'from'), parse('int', d.get('to_location_id'), 'to')
    service = d.get('service') or (service_for(f, t) if f and t else None)
    out = pricing.suggest_rate(parse('int', d.get('brand_id'), 'brand_id'), service, parse('int', d.get('vehicle_type_id'), 'size'),
                               d.get('temperature') or None, f, t, est_km=parse('num', d.get('est_km'), 'est_km'),
                               on=parse('date', d.get('pickup_date'), 'pickup_date'))
    out['service'] = service
    fl = pricing.floor_for(out.get('item_id'), f, parse('date', d.get('pickup_date'), 'pickup_date'), out.get('est_km'))
    out['floor_rate'] = float(fl) if fl is not None else None
    return _ok(out)


# ---------------------------------------------------------------- quotes
QUOTE_SQL = """
    SELECT qt.*, qt.party_id AS brand_id, b.brand_name, b.customer_code, lg."LoginEmailID" AS sales_owner_email,
           (SELECT COUNT(*) FROM inventory.quote_lines l WHERE l.quote_id = qt.quote_id) AS lines,
           (SELECT COALESCE(MAX(version_no), 0) FROM inventory.quote_versions h WHERE h.quote_id = qt.quote_id) AS version
      FROM inventory.quotes qt
      JOIN inventory.brands b ON b.brand_id = qt.party_id
      LEFT JOIN admin."Logins" lg ON lg."LoginIID" = qt.sales_owner"""

LINE_SQL = """
    SELECT l.*, fl.name AS from_name, fl.city_name AS from_city, fl.location_type AS from_type,
           tl.name AS to_name, tl.city_name AS to_city, tl.location_type AS to_type, vt.name AS size_name, it.code AS item_code, it.name AS item_name, t.trip_no
      FROM inventory.quote_lines l
      JOIN inventory.locations fl ON fl.location_id = l.from_location_id
      JOIN inventory.locations tl ON tl.location_id = l.to_location_id
      LEFT JOIN inventory.vehicle_types vt ON vt.vehicle_type_id = l.vehicle_type_id
      LEFT JOIN inventory.items it ON it.item_id = l.item_id
      LEFT JOIN inventory.colo_trips t ON t.trip_id = l.trip_id"""


@transport_bp.route('/quotes', methods=['GET'])
@jwt_required()
@handled
def list_quotes():
    need('quotes')
    stage = request.args.get('stage') or ''
    s = (request.args.get('search') or '').strip()
    mine = request.args.get('mine') in ('1', 'true')
    out = rows(QUOTE_SQL + """
        WHERE (:stage = '' OR qt.stage = :stage OR (:stage = 'Open' AND qt.stage IN ('Draft', 'Sent'))
               OR (:stage = 'Followup' AND qt.stage IN ('Draft', 'Sent') AND qt.followup_date <= :today))
          AND (:s = '' OR qt.quote_no ILIKE '%' || :s || '%' OR b.brand_name ILIKE '%' || :s || '%'
               OR qt.contact_name ILIKE '%' || :s || '%')
          AND (NOT :mine OR qt.sales_owner = :me)
        ORDER BY (qt.stage IN ('Draft', 'Sent')) DESC, qt.followup_date NULLS LAST, qt.quote_id DESC LIMIT 300""",
               stage=stage, s=s, mine=mine, me=me() or 0, today=today_ist())
    return _ok(clean(out))


def _quote(qid):
    h = one(QUOTE_SQL + ' WHERE qt.quote_id = :i', i=qid)
    if not h:
        raise ApiError('quote not found', 404)
    h = jsonrow(h)
    h['lines'] = [jsonrow(r) for r in rows(LINE_SQL + ' WHERE l.quote_id = :i ORDER BY l.line_no', i=qid)]
    h['history'] = [jsonrow(r) for r in rows("""SELECT history_id, version_no, total_rate, snapshot, note, changed_by, changed_at
                                                  FROM inventory.quote_versions WHERE quote_id = :i
                                                 ORDER BY version_no DESC""", i=qid)]
    h['approvals'] = [jsonrow(r) for r in rows("""SELECT * FROM inventory.approvals WHERE object_type = 'quote' AND object_id = :i
                                                   ORDER BY approval_id DESC""", i=qid)]
    return h


@transport_bp.route('/quotes/<int:qid>', methods=['GET'])
@jwt_required()
@handled
def get_quote(qid):
    need('quotes')
    return _ok(_quote(qid))


def _line_values(i, ln, brand_id):
    f = parse('int', ln.get('from_location_id'), 'from')
    t = parse('int', ln.get('to_location_id'), 'to')
    n = f'Trip {i}'
    if not f or not t:
        raise ApiError(f'{n}: pickup and drop are required')
    if f == t:
        raise ApiError(f'{n}: pickup and drop are the same place')
    vt = parse('int', ln.get('vehicle_type_id'), 'truck size')
    if not vt:
        raise ApiError(f'{n}: truck size is required')
    rate = parse('num', ln.get('quoted_rate'), 'quoted rate')
    if rate is None or rate <= 0 or rate > float(MAX_RATE):
        raise ApiError(f'{n}: the quoted rate must be more than 0 and at most 100,000,000')
    stops = [int(x) for x in (ln.get('stops') or []) if str(x).strip().isdigit()]
    service = ln.get('service') or service_for(f, t)
    if service not in ('intra', 'inter'):
        raise ApiError(f'{n}: service must be intra or inter')
    km = num(ln.get('est_km'), f'{n}: km', 0, 100000)
    temp = ln.get('temperature') or None
    item = pricing.trip_item(service, vt, temp)            # the v2 trip item it is billed as (none = not in the Price Book)
    on = parse('date', ln.get('pickup_date'), 'pickup date')
    floor = pricing.floor_for(item['item_id'], f, on, km) if item else None
    return {'line_no': i, 'service': service, 'from_location_id': f, 'to_location_id': t, 'stops': stops,
            'vehicle_type_id': vt, 'temperature': temp, 'item_id': item['item_id'] if item else None,
            'product_type': (ln.get('product_type') or '').strip() or None, 'quantity': (str(ln.get('quantity') or '')).strip() or None,
            'pickup_date': parse('date', ln.get('pickup_date'), 'pickup date'),
            'pickup_time': (ln.get('pickup_time') or None), 'est_km': km,
            'price_basis': ln.get('price_basis') if ln.get('price_basis') in ('agreement', 'rate_card') else 'manual',
            'agreement_line_id': parse('int', ln.get('agreement_line_id'), 'agreement line'),
            'rate_card_id': parse('int', ln.get('rate_card_id'), 'rate card row'),
            'suggested_rate': parse('num', ln.get('suggested_rate'), 'suggested rate'),
            'price_note': ln.get('price_note') or None, 'quoted_rate': round2(rate),
            'all_inclusive': bool(ln.get('all_inclusive')), 'floor_rate': floor}


def _below_floor(lines):
    """Lines quoted below the Rate Card floor (a line priced on the customer's agreement is already agreed)."""
    return [{'line_no': ln['line_no'], 'quoted': float(ln['quoted_rate']), 'floor': float(ln['floor_rate'])} for ln in lines
            if ln['floor_rate'] is not None and ln['price_basis'] != 'agreement' and Decimal(str(ln['quoted_rate'])) < ln['floor_rate']]


def _quote_approval(qid, lines):
    """After a save: a quote with a line below the floor needs approval (one Pending row in approvals); unchanged lines keep an
    earlier approval. Returns the quote's approval (None = not needed)."""
    below = _below_floor(lines)
    last = one("""SELECT approval_id, status, details FROM inventory.approvals WHERE object_type = 'quote' AND object_id = :i
                  ORDER BY approval_id DESC LIMIT 1""", i=qid)
    q("""UPDATE inventory.approvals SET status = 'Withdrawn', decided_by = :by, decided_at = now(), note = 'Quote edited'
         WHERE object_type = 'quote' AND object_id = :i AND status = 'Pending'""", i=qid, by=me_label())
    if not below:
        q('UPDATE inventory.quotes SET approval = NULL, approval_reason = NULL WHERE quote_id = :i', i=qid)
        return None
    if last and last['status'] == 'Approved' and (last['details'] or {}).get('lines') == below:
        q("UPDATE inventory.quotes SET approval = 'Approved' WHERE quote_id = :i", i=qid)
        return 'Approved'
    why = '; '.join(f"trip {b['line_no']}: quoted {b['quoted']:,.2f} is below the Rate Card floor {b['floor']:,.2f}" for b in below)
    why = why[0].upper() + why[1:] + '.'
    q("""INSERT INTO inventory.approvals (object_type, object_id, reason, details, requested_by)
         VALUES ('quote', :i, :r, CAST(:d AS jsonb), :by)""", i=qid, r=why, d=json.dumps({'lines': below}), by=me_label())
    q("UPDATE inventory.quotes SET approval = 'Pending', approval_reason = :r WHERE quote_id = :i", r=why, i=qid)
    _alert(None, qid, 'Rate', 'Quote below the Rate Card floor needs approval.', why=why, todo='An approver decides it in Rate Approvals.')
    return 'Pending'


def _approval_block(cur, doing):
    if cur.get('approval') == 'Pending':
        raise ApiError(f'This quote is below the Rate Card floor and waits for approval (Rate Approvals) before you can {doing} it.')
    if cur.get('approval') == 'Refused':
        raise ApiError(f'The price below the floor was refused. Change the rates (Edit) before you {doing} it.')


@transport_bp.route('/quotes', methods=['POST'])
@jwt_required()
@handled
def save_quote():
    """Create or edit (Draft / Sent only). An edit first writes a history row (version n+1, old total, old lines)."""
    need('quotes')
    d = request.get_json() or {}
    qid = parse('int', d.get('quote_id'), 'quote_id')
    brand = parse('int', d.get('brand_id'), 'customer')
    if not brand:
        raise ApiError('customer is required')
    lines_in = d.get('lines') or []
    if not 1 <= len(lines_in) <= 50:
        raise ApiError('a quote needs 1 to 50 trips')
    lines = [_line_values(i, ln, brand) for i, ln in enumerate(lines_in, 1)]
    total = round2(sum(Decimal(str(ln['quoted_rate'])) for ln in lines))
    head = {'party_id': brand, 'contact_name': (d.get('contact_name') or '').strip() or None,
            'contact_phone': (d.get('contact_phone') or '').strip() or None,
            'sales_owner': parse('int', d.get('sales_owner'), 'sales owner') or me(),
            'followup_date': parse('date', d.get('followup_date'), 'follow-up date'),
            'note': (d.get('note') or '').strip() or None, 'total_rate': total}
    if qid:
        cur = one('SELECT quote_id, stage, total_rate FROM inventory.quotes WHERE quote_id = :i FOR UPDATE', i=qid)
        if not cur:
            raise ApiError('quote not found', 404)
        if cur['stage'] not in ('Draft', 'Sent'):
            raise ApiError(f'This quote is {cur["stage"]}. Only a Draft or Sent quote can be edited.')
        old = [jsonrow(r) for r in rows('SELECT * FROM inventory.quote_lines WHERE quote_id = :i ORDER BY line_no', i=qid)]
        ver = q('SELECT COALESCE(MAX(version_no), 0) + 1 FROM inventory.quote_versions WHERE quote_id = :i', i=qid).scalar()
        q("""INSERT INTO inventory.quote_versions (quote_id, version_no, total_rate, snapshot, note, changed_by)
             VALUES (:i, :v, :t, CAST(:s AS jsonb), :n, :by)""",
          i=qid, v=ver, t=cur['total_rate'], s=json.dumps(old, default=str), n=(d.get('change_note') or '').strip() or None,
          by=me_label())
        q(f"""UPDATE inventory.quotes SET {', '.join(f'{k} = :{k}' for k in head)}, updated_at = now()
              WHERE quote_id = :i""", i=qid, **head)
        q('DELETE FROM inventory.quote_lines WHERE quote_id = :i', i=qid)
    else:
        qid = q(f"""INSERT INTO inventory.quotes ({', '.join(head)}, created_by)
                    VALUES ({', '.join(':' + k for k in head)}, :by) RETURNING quote_id""", by=me_label(), **head).scalar()
        q("UPDATE inventory.quotes SET quote_no = 'TQ-' || lpad(quote_id::text, 5, '0') WHERE quote_id = :i", i=qid)
    for ln in lines:
        q(f"""INSERT INTO inventory.quote_lines (quote_id, {', '.join(ln)})
              VALUES (:quote_id, {', '.join(':' + k for k in ln)})""", quote_id=qid, **ln)
    _quote_approval(qid, lines)
    db.session.commit()
    return _ok(_quote(qid))


@transport_bp.route('/quotes/<int:qid>/stage', methods=['POST'])
@jwt_required()
@handled
def set_quote_stage(qid):
    """Draft <-> Sent; Draft / Sent -> Lost (reason); Lost -> Draft (reopen). Confirmed is frozen."""
    need('quotes')
    d = request.get_json() or {}
    to = d.get('stage')
    if to not in ('Draft', 'Sent', 'Lost'):
        raise ApiError('stage must be Draft, Sent or Lost (use Confirm to confirm)')
    cur = one('SELECT stage, approval FROM inventory.quotes WHERE quote_id = :i FOR UPDATE', i=qid)
    if not cur:
        raise ApiError('quote not found', 404)
    st = cur['stage']
    if st == 'Confirmed':
        raise ApiError('This quote is Confirmed. A confirmed quote cannot change; drop its trips on the Trip Board instead.')
    if st == 'Lost' and to != 'Draft':
        raise ApiError('This quote is Lost. Reopen it (back to Draft) first.')
    if to == 'Sent':
        _approval_block(cur, 'send')
    reason = (d.get('lost_reason') or '').strip()
    if to == 'Lost' and not reason:
        raise ApiError('Say why the quote was lost.')
    fu = parse('date', d.get('followup_date'), 'follow-up date')
    q("""UPDATE inventory.quotes SET stage = :to, lost_reason = CASE WHEN :to = 'Lost' THEN :r ELSE NULL END,
             followup_date = COALESCE(:fu, followup_date), updated_at = now() WHERE quote_id = :i""", to=to, r=reason, fu=fu, i=qid)
    if to == 'Lost':
        _alert(None, qid, 'Lost', f'Quote lost: {reason}', why=reason, todo='Nothing, unless the customer comes back (Reopen).')
    db.session.commit()
    return _ok(_quote(qid))


@transport_bp.route('/quotes/<int:qid>/confirm', methods=['POST'])
@jwt_required()
@handled
def confirm_quote(qid):
    """One transaction: lock the quote, one trip per line (Confirmed, Needs vendor), link back, quote Confirmed, alerts."""
    need('quotes')
    cur = one('SELECT * FROM inventory.quotes WHERE quote_id = :i FOR UPDATE', i=qid)
    if not cur:
        raise ApiError('quote not found', 404)
    if cur['stage'] == 'Confirmed':
        raise ApiError('This quote is already Confirmed.')
    if cur['stage'] == 'Lost':
        raise ApiError('This quote is Lost. Reopen it before confirming.')
    _approval_block(cur, 'confirm')
    lines = rows('SELECT * FROM inventory.quote_lines WHERE quote_id = :i ORDER BY line_no', i=qid)
    if not lines:
        raise ApiError('A quote needs at least one trip to be confirmed.')
    nos = []
    for ln in lines:
        tid = _create_trip({**{k: ln[k] for k in ('service', 'from_location_id', 'to_location_id', 'vehicle_type_id', 'item_id', 'temperature',
                                                  'product_type', 'quantity', 'pickup_date', 'pickup_time', 'est_km',
                                                  'quoted_rate', 'all_inclusive', 'agreement_line_id')},
                            'source': 'quote', 'quote_line_id': ln['line_id'], 'brand_id': cur['party_id']}, ln['stops'] or [])
        q('UPDATE inventory.quote_lines SET trip_id = :t WHERE line_id = :l', t=tid, l=ln['line_id'])
        nos.append(q('SELECT trip_no FROM inventory.colo_trips WHERE trip_id = :t', t=tid).scalar())
        _alert(tid, qid, 'Confirmed', 'Customer confirmed; the trip needs a vendor.', why='The quote was confirmed.',
               todo='Operations: find a vendor and truck (Trip Board › Needs vendor).')
    q("UPDATE inventory.quotes SET stage = 'Confirmed', confirmed_at = now(), updated_at = now() WHERE quote_id = :i", i=qid)
    db.session.commit()
    return _ok({'trip_nos': nos, 'quote': _quote(qid)})


def _create_trip(v, stops):
    a = pricing.location(v['from_location_id'])
    v = dict(v)
    v['trip_date'] = v.pop('pickup_date', None)            # one trips table (040): live's column names
    v['booked_via'] = v.pop('source', None)                # quote / hail / contract_run
    vals = dict(v, city_id=a['city_id'] if a else None, created_by=me_label(), stage='Confirmed', source='colo',
                kind='inter' if v.get('service') == 'inter' else 'intra')
    tid = q(f"""INSERT INTO inventory.colo_trips ({', '.join(vals)}) VALUES ({', '.join(':' + k for k in vals)})
                RETURNING trip_id""", **vals).scalar()
    q("UPDATE inventory.colo_trips SET trip_no = 'TRP-' || lpad((trip_id - 1000000)::text, 5, '0') WHERE trip_id = :t", t=tid)
    seq = [(v['from_location_id'], 'pickup')] + [(s, 'drop') for s in stops] + [(v['to_location_id'], 'drop')]
    for i, (loc, kind) in enumerate(seq, 1):
        q('INSERT INTO inventory.colo_trip_stops (trip_id, seq, location_id, kind) VALUES (:t, :s, :l, :k)',
          t=tid, s=i, l=loc, k=kind)
    q('UPDATE inventory.stores SET last_used = now() WHERE store_id = ANY(:ids)', ids=[x for x, _ in seq])
    return tid


# ---------------------------------------------------------------- alerts
def _alert(trip_id, quote_id, stage, headline, why='', todo=''):
    """One alert row for the sales owner (brief §5.6). Email is off until mail is set up (TRANSPORT_ALERT_EMAIL_ENABLED)."""
    t = _trip_row(trip_id) if trip_id else None
    qid = quote_id or (t and t.get('quote_id'))
    owner = q('SELECT sales_owner FROM inventory.quotes WHERE quote_id = :i', i=qid).scalar() if qid else None
    lines = []
    if t:
        lines += [f"Trip {t['trip_no']}" + (f" (quote {t['quote_no']})" if t.get('quote_no') else ''),
                  f"Customer: {t['brand_name']}",
                  f"Route: {t['from_name']} → {t['to_name']}, pickup {t['pickup_date'] or 'not set'}",
                  f"Vehicle / driver / vendor: {t['regn_no'] or '-'} / {t['driver_name'] or '-'} / {t['vendor_name'] or '-'}",
                  f"Quoted {t['quoted_rate'] or 0:,.2f} · vendor {t['vendor_rate'] or 0:,.2f} · bill {t['bill_value'] or 0:,.2f}"]
    elif qid:
        h = one(QUOTE_SQL + ' WHERE qt.quote_id = :i', i=qid)
        lines += [f"Quote {h['quote_no']}", f"Customer: {h['brand_name']}", f"Total {h['total_rate']:,.2f}"]
    lines += [f'By {me_label()} at {ist(now_utc())} IST', f'Why: {why}', f'What to do: {todo}']
    q("""INSERT INTO inventory.transport_alerts (trip_id, quote_id, stage, recipient, headline, details, acted_by)
         VALUES (:t, :q, :s, :r, :h, :d, :by)""",
      t=trip_id, q=qid, s=stage, r=owner or me(), h=(f"{t['trip_no']}: " if t else '') + headline, d='\n'.join(lines),
      by=me_label())


# ---------------------------------------------------------------- trips
TRIP_SQL = """
    SELECT t.*, t.trip_date::date AS pickup_date, t.trip_vehicle_id AS vehicleid,
           b.brand_name, b.customer_code, ci.city_name, fl.name AS from_name, fl.city_name AS from_city,
           tl.name AS to_name, tl.city_name AS to_city, vt.name AS size_name, it.code AS item_code, it.name AS item_name, vd.name AS vendor_name, dr.name AS driver_name,
           dr.phone AS driver_phone, v.vehicle_name, ql.quote_id, qt.quote_no, qt.sales_owner,
           lg."LoginEmailID" AS sales_owner_email,
           uv.extras_billed, uv.bill_value, uv.cost, uv.bill_value - uv.cost AS margin, inv.invoice_no, inv.invoice_date AS billed_date,
           inv.invoice_no IS NOT NULL AS billed,
           (fl.location_type_id = 1 OR tl.location_type_id = 1) AS touches_cologic_wh,
           COALESCE((SELECT w.warehouse_name FROM inventory.warehouses w WHERE w.warehouse_id = fl.warehouse_id AND fl.location_type_id = 1),
                    (SELECT w.warehouse_name FROM inventory.warehouses w WHERE w.warehouse_id = tl.warehouse_id AND tl.location_type_id = 1))
               AS cologic_warehouse
      FROM inventory.colo_trips t
      JOIN inventory.brands b ON b.brand_id = t.brand_id
      LEFT JOIN inventory.cities ci ON ci.city_id = t.city_id
      JOIN inventory.locations fl ON fl.location_id = t.from_location_id
      JOIN inventory.locations tl ON tl.location_id = t.to_location_id
      LEFT JOIN inventory.vehicle_types vt ON vt.vehicle_type_id = t.vehicle_type_id
      LEFT JOIN inventory.items it ON it.item_id = t.item_id
      LEFT JOIN inventory.vendors vd ON vd.vendor_id = t.vendor_id
      LEFT JOIN inventory.drivers dr ON dr.driver_id = t.driver_id
      LEFT JOIN inventory.vehicles v ON v.vehicleid = t.trip_vehicle_id
      LEFT JOIN inventory.quote_lines ql ON ql.line_id = t.quote_line_id
      LEFT JOIN inventory.quotes qt ON qt.quote_id = ql.quote_id
      LEFT JOIN admin."Logins" lg ON lg."LoginIID" = qt.sales_owner
      LEFT JOIN LATERAL (                                   -- what the trip bills and costs (usage, 044); NULL until it ends
            SELECT SUM(u.sell_amount) AS bill_value, SUM(u.sell_amount) FILTER (WHERE u.parent_usage_id IS NOT NULL) AS extras_billed,
                   SUM(COALESCE(u.buy_amount, 0)) AS cost
              FROM inventory.usage u WHERE u.trip_id = t.trip_id AND u.status <> 'cancelled' HAVING COUNT(*) > 0) uv ON true
      LEFT JOIN LATERAL (                                   -- billed = its usage is on an issued invoice (045)
            SELECT i.invoice_no, i.invoice_date FROM inventory.usage u
              JOIN inventory.invoice_lines il ON il.line_id = u.invoice_line_id
              JOIN inventory.invoices i ON i.invoice_id = il.invoice_id AND i.status = 'issued'
             WHERE u.trip_id = t.trip_id AND u.parent_usage_id IS NULL ORDER BY i.invoice_date DESC LIMIT 1) inv ON true"""


def _trip_row(tid):
    return one(TRIP_SQL + ' WHERE t.trip_id = :t', t=tid)


def _with_bucket(r):
    r = jsonrow(r)
    r['bucket'] = bucket(r['stage'], r['rate_approval'], r.get('billed'))
    r['what_to_do'] = what_to_do(r['bucket'], r['rate_approval'])
    r['started_ist'], r['ended_ist'] = ist_s(r.get('started_at')), ist_s(r.get('ended_at'))
    return r


def ist_s(v):
    if not v:
        return None
    from datetime import datetime
    return ist(datetime.fromisoformat(v) if isinstance(v, str) else v)


def _lock(tid):
    t = one('SELECT * FROM inventory.colo_trips WHERE trip_id = :t FOR UPDATE', t=tid)
    if not t:
        raise ApiError('trip not found', 404)
    return t


@transport_bp.route('/trips', methods=['GET'])
@jwt_required()
@handled
def list_trips():
    need('trips')
    b = request.args.get('bucket') or ''
    s = (request.args.get('search') or '').strip()
    found = [_with_bucket(r) for r in rows(TRIP_SQL + """
        WHERE t.stage IS NOT NULL   -- Trip Board trips (imported / distribution trips are on the Trips screen)
          AND (:s = '' OR t.trip_no ILIKE '%' || :s || '%' OR b.brand_name ILIKE '%' || :s || '%'
               OR qt.quote_no ILIKE '%' || :s || '%' OR t.regn_no ILIKE '%' || :s || '%' OR fl.name ILIKE '%' || :s || '%'
               OR tl.name ILIKE '%' || :s || '%' OR vd.name ILIKE '%' || :s || '%')
        ORDER BY t.trip_date NULLS LAST, t.trip_id""", s=s)]
    counts = {k: 0 for k in BUCKETS}
    for r in found:
        counts[r['bucket']] += 1
    return _ok({'items': [r for r in found if not b or r['bucket'] == b], 'counts': counts})


def _trip_full(tid):
    t = _trip_row(tid)
    if not t:
        raise ApiError('trip not found', 404)
    out = _with_bucket(t)
    s = settings()
    out['limit_pct'] = float(s['TRANSPORT_RATE_APPROVAL_LIMIT_PCT'] or 0)
    out['stops'] = clean(rows("""SELECT st.seq, st.kind, st.location_id, l.name, l.city_name, l.location_type
                                   FROM inventory.colo_trip_stops st JOIN inventory.locations l ON l.location_id = st.location_id
                                  WHERE st.trip_id = :t ORDER BY st.seq""", t=tid))
    out['charges'] = clean(rows('SELECT * FROM inventory.transport_trip_charges WHERE trip_id = :t ORDER BY charge_id', t=tid))
    out['decisions'] = [jsonrow(r) for r in rows("""SELECT * FROM inventory.approvals WHERE object_type = 'trip_vendor_rate'
                                                       AND object_id = :t ORDER BY approval_id DESC""", t=tid)]
    out['alerts'] = [jsonrow(r) for r in rows("""SELECT alert_id, stage, headline, acted_by, created_at FROM inventory.transport_alerts
                                                  WHERE trip_id = :t ORDER BY created_at DESC""", t=tid)]
    return out


@transport_bp.route('/trips/<int:tid>', methods=['GET'])
@jwt_required()
@handled
def get_trip(tid):
    need('trips')
    out = _trip_full(tid)
    out['txn'] = None   # v1 billing transactions retired (040)
    return _ok(out)


@transport_bp.route('/trips/<int:tid>/track', methods=['GET'])
@jwt_required()
@handled
def track(tid):
    """Map view: pickup, drop and the GPS positions so far (device, driver app or simulated)."""
    need('trips')
    t = one("""SELECT t.trip_id, t.trip_no, t.stage, t.started_at, t.ended_at, t.est_km,
                      f.name AS from_name, f.latitude AS from_lat, f.longitude AS from_lng, f.address AS from_address, f.city_name AS from_city,
                      d.name AS to_name, d.latitude AS to_lat, d.longitude AS to_lng, d.address AS to_address, d.city_name AS to_city
                 FROM inventory.colo_trips t JOIN inventory.locations f ON f.location_id = t.from_location_id
                 JOIN inventory.locations d ON d.location_id = t.to_location_id WHERE t.trip_id = :t""", t=tid)
    if not t:
        raise ApiError('trip not found', 404)
    pos = rows("""SELECT lat, lng, speed_kmh, at, source FROM inventory.transport_trip_positions WHERE trip_id = :t ORDER BY at, position_id""",
               t=tid)
    return _ok({**jsonrow(t), 'positions': [jsonrow(p) for p in pos]})


@transport_bp.route('/trips/<int:tid>/positions', methods=['POST'])
@jwt_required()
@handled
def add_position(tid):
    """A GPS fix for a trip on the road (device / driver app later; the Trip Board's simulator now)."""
    need('trips')
    d = request.get_json() or {}
    lat, lng = num(d.get('lat'), 'latitude', -90, 90, True), num(d.get('lng'), 'longitude', -180, 180, True)
    t = one('SELECT stage FROM inventory.colo_trips WHERE trip_id = :t', t=tid)
    if not t:
        raise ApiError('trip not found', 404)
    if t['stage'] != 'Started':
        raise ApiError('Positions are recorded only while the trip is on the road.')
    src = d.get('source') if d.get('source') in ('device', 'driver_app', 'simulated') else 'simulated'
    q("""INSERT INTO inventory.transport_trip_positions (trip_id, lat, lng, speed_kmh, source) VALUES (:t, :la, :ln, :s, :src)""",
      t=tid, la=lat, ln=lng, s=num(d.get('speed_kmh'), 'speed', 0, 200), src=src)
    db.session.commit()
    return _ok()


@transport_bp.route('/trips/hail', methods=['POST'])
@jwt_required()
@handled
def hail():
    """A trip without a confirmed quote (truck hailed first). Its vendor rate always needs approval while
    TRANSPORT_HAIL_NEEDS_APPROVAL is on."""
    need('trips')
    d = request.get_json() or {}
    brand = parse('int', d.get('brand_id'), 'customer')
    if not brand:
        raise ApiError('customer is required')
    ln = _line_values(1, d, brand)
    tid = _create_trip({k: ln[k] for k in ('service', 'from_location_id', 'to_location_id', 'vehicle_type_id', 'item_id', 'temperature',
                                           'product_type', 'quantity', 'pickup_date', 'pickup_time', 'est_km', 'quoted_rate',
                                           'all_inclusive')} | {'source': 'hail', 'brand_id': brand}, ln['stops'])
    _alert(tid, None, 'Confirmed', 'Truck hailed before a confirmed quote.', why='Created on the Trip Board without a quote.',
           todo='Get the customer to confirm; the vendor rate needs approval.')
    db.session.commit()
    return _ok(_trip_full(tid))


def _driver_id(d):
    did = parse('int', d.get('driver_id'), 'driver')
    if did:
        return did
    name, phone = (d.get('driver_name') or '').strip(), ''.join(ch for ch in str(d.get('driver_phone') or '') if ch.isdigit())
    if not name:
        raise ApiError('driver name is required')
    if phone and len(phone) not in (10, 12):
        raise ApiError('driver mobile must be 10 digits')
    phone = phone[-10:] if phone else ''
    if phone:
        ex = one('SELECT driver_id FROM inventory.drivers WHERE phone = :p', p=phone)
        if ex:
            return ex['driver_id']
    return q("""INSERT INTO inventory.drivers (name, phone, vendor_id, created_by) VALUES (:n, :p, :v, :by) RETURNING driver_id""",
             n=name, p=phone or f'unknown-{now_utc().timestamp():.0f}', v=parse('int', d.get('vendor_id'), 'vendor'),
             by=me_label()).scalar()


@transport_bp.route('/trips/<int:tid>/assign', methods=['POST'])
@jwt_required()
@handled
def assign(tid):
    """Vendor, truck, driver, vendor rate -> rate check (Auto / Pending). Allowed again while the trip is Confirmed."""
    need('trips')
    d = request.get_json() or {}
    t = _lock(tid)
    if t['stage'] != 'Confirmed':
        raise ApiError(f'This trip is {t["stage"]}. Vendor and rate can only be changed before it starts.')
    vehicleid = (d.get('vehicleid') or '').strip() or None
    regn_no = (d.get('regn_no') or '').strip().upper().replace(' ', '') or None
    vendor = parse('int', d.get('vendor_id'), 'vendor')
    size_warn = []
    if vehicleid:
        veh = one("""SELECT v.vehicleid, p.regn_no, r.owner_vendor_id, r.vehicle_type_id, rt.name AS size_name, r.temperature,
                          (SELECT name FROM inventory.vehicle_types WHERE vehicle_type_id = :vt) AS asked_name
                     FROM inventory.vehicles v
                      LEFT JOIN inventory.vehicle_regn_periods p ON p.vehicleid = v.vehicleid
                            AND COALESCE(CAST(:d AS date), CURRENT_DATE) BETWEEN p.from_date AND COALESCE(p.to_date, '9999-12-31')
                      LEFT JOIN inventory.registrations r ON r.regn_no = p.regn_no
                      LEFT JOIN inventory.vehicle_types rt ON rt.vehicle_type_id = r.vehicle_type_id
                     WHERE v.vehicleid = :v""", v=vehicleid, d=t['trip_date'], vt=t['vehicle_type_id'])
        if not veh:
            raise ApiError('vehicle not found')
        regn_no = regn_no or veh['regn_no']
        vendor = vendor or veh['owner_vendor_id']
        if veh['vehicle_type_id'] and t['vehicle_type_id'] and veh['vehicle_type_id'] != t['vehicle_type_id']:
            size_warn.append(f"the truck is {veh['size_name']}, the trip asks for {veh['asked_name']}")
        if veh['temperature'] and t['temperature'] and veh['temperature'] != t['temperature']:
            size_warn.append(f"the truck is {veh['temperature']}, the trip needs {t['temperature']}")
    if not vendor:
        raise ApiError('vendor is required')
    if not regn_no:
        raise ApiError('vehicle number is required')
    rate = parse('num', d.get('vendor_rate'), 'vendor rate')
    if rate is None or rate <= 0 or rate > float(MAX_RATE):
        raise ApiError('the vendor rate must be more than 0 and at most 100,000,000')
    adv = parse('num', d.get('advance_paid'), 'advance') or 0
    if adv < 0 or adv > rate:
        raise ApiError('the advance must be between 0 and the vendor rate')
    driver = _driver_id(dict(d, vendor_id=vendor))
    s = settings()
    decision, gap, why = rate_check(t['quoted_rate'], rate, s['TRANSPORT_RATE_APPROVAL_LIMIT_PCT'] or 0,
                                    flag(s, 'TRANSPORT_APPROVE_LOW_RATES'), s['TRANSPORT_LOW_RATE_LIMIT_PCT'] or 0)
    if t['booked_via'] == 'hail' and flag(s, 'TRANSPORT_HAIL_NEEDS_APPROVAL'):
        decision, why = 'Pending', 'Truck hailed before the customer confirmed, so the rate needs approval. ' + why
    if size_warn:
        why += ' Note: ' + '; '.join(size_warn) + '.'
    q("""UPDATE inventory.colo_trips SET trip_vehicle_id = :vid, regn_no = :rn, vendor_id = :vd, driver_id = :dr, vendor_rate = :rate,
             advance_paid = :adv, rate_gap_pct = :gap, rate_approval = :dec, rate_reason = :why, assigned_by = :by,
             assigned_at = now(), updated_at = now() WHERE trip_id = :t""",
      vid=vehicleid, rn=regn_no, vd=vendor, dr=driver, rate=rate, adv=adv, gap=gap, dec=decision, why=why, by=me_label(), t=tid)
    q("""UPDATE inventory.approvals SET status = 'Withdrawn', decided_by = :by, decided_at = now(), note = 'Assigned again'
         WHERE object_type = 'trip_vendor_rate' AND object_id = :t AND status = 'Pending'""", t=tid, by=me_label())
    if decision == 'Pending':
        q("""INSERT INTO inventory.approvals (object_type, object_id, reason, details, requested_by, note)
             VALUES ('trip_vendor_rate', :t, :why, CAST(:d AS jsonb), :by, :n)""", t=tid, why=why, by=me_label(),
          d=json.dumps({'quoted_rate': float(t['quoted_rate'] or 0), 'vendor_rate': float(rate), 'gap_pct': float(gap),
                        'limit_pct': float(s['TRANSPORT_RATE_APPROVAL_LIMIT_PCT'] or 0)}), n=(d.get('note') or '').strip() or None)
        _alert(tid, None, 'Rate', 'Vendor rate needs approval.', why=why, todo='An approver decides it in Rate Approvals.')
    db.session.commit()
    return _ok({'approval': decision, 'gap_pct': float(gap), 'message': why, 'trip': _trip_full(tid)})


@transport_bp.route('/trips/<int:tid>/start', methods=['POST'])
@jwt_required()
@handled
def start(tid):
    need('trips')
    d = request.get_json() or {}
    t = _lock(tid)
    if t['stage'] != 'Confirmed':
        raise ApiError(f'This trip is {t["stage"]}. Only a trip that is ready to start can be started.')
    if t['rate_approval'] == 'Pending':
        raise ApiError('The vendor rate is waiting for approval. Ask an approver to use Rate Approvals first.')
    if t['rate_approval'] not in ('Auto', 'Approved', 'NotNeeded'):
        raise ApiError('Assign a vendor, truck and rate first.')
    try:
        at = parse_ist(d.get('started_at'), 'start time') or now_utc()
    except ValueError as e:
        raise ApiError(str(e))
    if at > now_utc() + timedelta(hours=1):
        raise ApiError('The start time cannot be more than 1 hour in the future.')
    km = num(d.get('start_km'), 'start km', 0, 10000000)
    q("""UPDATE inventory.colo_trips SET stage = 'Started', started_at = :at, start_km = :km, start_note = :n,
             lr_no = COALESCE(:lr, lr_no), updated_at = now() WHERE trip_id = :t""",
      at=at, km=km, n=(d.get('note') or '').strip() or None, lr=(d.get('lr_no') or '').strip() or None, t=tid)
    _alert(tid, None, 'Started', 'Trip started (on road).', why=f'Started at {ist(at)} IST.',
           todo='Operations ends it on delivery with the extras.')
    db.session.commit()                                    # usage is written at End (services/usage.py)
    return _ok(_trip_full(tid))


def _end_values(t, d):
    try:
        at = parse_ist(d.get('ended_at'), 'end time') or now_utc()
    except ValueError as e:
        raise ApiError(str(e))
    if at > now_utc() + timedelta(hours=1):
        raise ApiError('The end time cannot be more than 1 hour in the future.')
    if t['started_at'] and at < t['started_at']:
        raise ApiError('The end time cannot be before the start time.')
    km = num(d.get('end_km'), 'end km', 0, 10000000)
    if km is not None and t['start_km'] is not None and km < float(t['start_km']):
        raise ApiError('The end km cannot be less than the start km.')
    try:
        charges = pricing.price_end_extras(t, d)
    except ValueError as e:
        raise ApiError(str(e))
    return at, km, charges, money(t['quoted_rate'], t['vendor_rate'], charges)


@transport_bp.route('/trips/<int:tid>/price-extras', methods=['POST'])
@jwt_required()
@handled
def price_extras(tid):
    """End Trip preview: the extras priced and the money, nothing saved."""
    need('trips')
    t = one('SELECT * FROM inventory.colo_trips WHERE trip_id = :t', t=tid)
    if not t:
        raise ApiError('trip not found', 404)
    _at, _km, charges, m = _end_values(dict(t, started_at=None), request.get_json() or {})
    return _ok({'charges': charges, **{k: float(v) for k, v in m.items()}})


@transport_bp.route('/trips/<int:tid>/end', methods=['POST'])
@jwt_required()
@handled
def end(tid):
    """Started -> Ended, or a correction while Ended (until billed): extras priced, money recomputed each time."""
    need('trips')
    d = request.get_json() or {}
    t = _lock(tid)
    if t['stage'] not in ('Started', 'Ended'):
        raise ApiError(f'This trip is {t["stage"]}. Only a trip on the road (or an ended one, to correct it) can be ended.')
    if _trip_row(tid)['billed']:
        raise ApiError('This trip is on an issued invoice; it can no longer be corrected (raise a credit note instead).')
    at, km, charges, m = _end_values(t, d)
    q('DELETE FROM inventory.transport_trip_charges WHERE trip_id = :t', t=tid)
    for c in charges:
        q("""INSERT INTO inventory.transport_trip_charges (trip_id, addon_code, item_id, name, qty, unit, rate, amount, billable, paid_amount,
                                                           decided_by, why)
             VALUES (:t, :addon_code, :item_id, :name, :qty, :unit, :rate, :amount, :billable, :paid_amount, :decided_by, :why)""", t=tid, **c)
    first = t['stage'] == 'Started'
    q("""UPDATE inventory.colo_trips SET stage = 'Ended', ended_at = :at, end_km = :km, end_note = :n, updated_at = now()
          WHERE trip_id = :t""", at=at, km=km, n=(d.get('note') or '').strip() or None, t=tid)
    if first:
        _alert(tid, None, 'Ended', 'Trip delivered.', why=f'Ended at {ist(at)} IST; bill {m["bill_value"]:,.2f}, margin {m["margin"]:,.2f}.',
               todo='It goes on the customer\'s invoice (Billing › Invoices).')
    from services import colo_trips, usage                 # contracting v2 usage (044): the trip + its extras, rebuilt each time
    usage.build_for_trip(colo_trips.cursor_of(db.session), tid, me_label())
    db.session.commit()
    return _ok({'billed': float(m['extras_billed']), 'bill_value': float(m['bill_value']), 'cost': float(m['cost']),
                'margin': float(m['margin']), 'extras': charges, 'trip': _trip_full(tid)})


@transport_bp.route('/trips/<int:tid>/drop', methods=['POST'])
@jwt_required()
@handled
def drop(tid):
    need('trips')
    d = request.get_json() or {}
    reason = (d.get('reason') or '').strip()
    if not reason:
        raise ApiError('Say why the trip is dropped.')
    t = _lock(tid)
    if t['stage'] != 'Confirmed':
        raise ApiError(f'This trip is {t["stage"]}. Only a trip that has not started can be dropped.')
    q("""UPDATE inventory.colo_trips SET stage = 'Lost', lost_reason = :r, updated_at = now() WHERE trip_id = :t""", r=reason, t=tid)
    _alert(tid, None, 'Lost', 'Trip dropped.', why=reason, todo='Tell the customer if they were expecting it.')
    db.session.commit()
    return _ok(_trip_full(tid))


@transport_bp.route('/trips/<int:tid>/eway', methods=['POST'])
@jwt_required()
@handled
def eway_bill(tid):
    """action record (number typed from the portal) | generate | verify (through the provider, when set up)."""
    need('trips')
    d = request.get_json() or {}
    action = d.get('action') or 'record'
    t = _lock(tid)
    if t['stage'] == 'Lost' or _trip_row(tid)['billed']:
        raise ApiError(f'This trip is {"Lost" if t["stage"] == "Lost" else "billed"}; its e-way bill can no longer change.')
    s = settings()
    try:
        if action == 'record':
            no = eway.check_number(d.get('eway_bill_no'))
            valid = parse_ist(d.get('eway_valid_until'), 'valid until') if d.get('eway_valid_until') else \
                eway.validity(now_utc(), t['est_km'] or 0)
            status = 'Recorded by hand' + ('' if d.get('eway_valid_until') else ' (validity estimated from the km)')
        elif action in ('generate', 'verify'):
            p = eway.provider(s)
            res = p.generate(_trip_row(tid), d) if action == 'generate' else p.verify(eway.check_number(d.get('eway_bill_no') or t['eway_bill_no']))
            no, valid, status = res['eway_bill_no'], res.get('valid_until'), res.get('status', action.title() + 'd')
        else:
            raise ApiError('action must be record, generate or verify')
    except eway.EwayError as e:
        raise ApiError(str(e))
    except ValueError as e:
        raise ApiError(str(e))
    q("""UPDATE inventory.colo_trips SET eway_bill_no = :n, eway_valid_until = :v, eway_status = :s, updated_at = now()
          WHERE trip_id = :t""", n=no, v=valid, s=status, t=tid)
    db.session.commit()
    return _ok(_trip_full(tid))


# ---------------------------------------------------------------- drivers
DRIVER_COLS = {'name': 'text', 'phone': 'text', 'vendor_id': 'int', 'licence_no': 'text', 'licence_valid_until': 'date',
               'aadhaar_last4': 'text', 'active': 'bool', 'note': 'text'}


def _driver_vals(d):
    out = {k: parse(t, d[k], k) for k, t in DRIVER_COLS.items() if k in d}
    if 'phone' in out:
        p = ''.join(ch for ch in str(out['phone'] or '') if ch.isdigit())
        if len(p) not in (10, 12):
            raise ApiError('mobile must be 10 digits')
        out['phone'] = p[-10:]
    if out.get('aadhaar_last4'):
        a = ''.join(ch for ch in out['aadhaar_last4'] if ch.isdigit())
        if len(a) < 4:
            raise ApiError('Aadhaar: give the last 4 digits (only those are kept)')
        out['aadhaar_last4'] = a[-4:]
    if 'name' in out and not out['name']:
        raise ApiError('name is required')
    return out


@transport_bp.route('/drivers', methods=['GET'])
@jwt_required()
@handled
def list_drivers():
    return _ok(clean(rows("""SELECT d.*, v.name AS vendor_name,
                                   (SELECT COUNT(*) FROM inventory.colo_trips t WHERE t.driver_id = d.driver_id) AS trips
                              FROM inventory.drivers d LEFT JOIN inventory.vendors v ON v.vendor_id = d.vendor_id
                             ORDER BY d.active DESC, d.name""")))


@transport_bp.route('/drivers', methods=['POST'])
@jwt_required()
@handled
def create_driver():
    vals = _driver_vals(request.get_json() or {})
    if not vals.get('name') or not vals.get('phone'):
        raise ApiError('name and mobile are required')
    vals['created_by'] = me_label()
    did = q(f"INSERT INTO inventory.drivers ({', '.join(vals)}) VALUES ({', '.join(':' + k for k in vals)}) RETURNING driver_id",
            **vals).scalar()
    db.session.commit()
    return _ok({'driver_id': did})


@transport_bp.route('/drivers/<int:did>', methods=['PUT'])
@jwt_required()
@handled
def update_driver(did):
    vals = _driver_vals(request.get_json() or {})
    if vals:
        q(f"UPDATE inventory.drivers SET {', '.join(f'{k} = :{k}' for k in vals)} WHERE driver_id = :i", i=did, **vals)
    db.session.commit()
    return _ok({'driver_id': did})


# ---------------------------------------------------------------- approvals (v2 generic log, 049)
@transport_bp.route('/approvals', methods=['GET'])
@jwt_required()
@handled
def approvals():
    """Pending: vendor rates above the quote (trips) and quotes below the Rate Card floor; history: the last decisions."""
    need('approvals')
    s = settings()
    pending = []
    for r in rows(TRIP_SQL + " WHERE t.stage = 'Confirmed' AND t.rate_approval = 'Pending' ORDER BY t.assigned_at"):
        r = _with_bucket(r)
        r['days_waiting'] = (today_ist() - date.fromisoformat(r['assigned_at'][:10])).days if r.get('assigned_at') else None
        r['renegotiations'] = q("""SELECT COUNT(*) FROM inventory.approvals WHERE object_type = 'trip_vendor_rate' AND object_id = :t
                                     AND status = 'Renegotiate'""", t=r['trip_id']).scalar()
        r['last_refused_rate'] = jsonable(q("""SELECT (details->>'vendor_rate')::numeric FROM inventory.approvals
                                                WHERE object_type = 'trip_vendor_rate' AND object_id = :t AND status = 'Renegotiate'
                                                ORDER BY decided_at DESC LIMIT 1""", t=r['trip_id']).scalar())
        r['route_history'] = clean(rows("""
            SELECT t2.trip_no, t2.trip_date::date AS pickup_date, t2.vendor_rate, t2.quoted_rate, vd.name AS vendor_name
              FROM inventory.colo_trips t2 LEFT JOIN inventory.vendors vd ON vd.vendor_id = t2.vendor_id
             WHERE t2.trip_id <> :t AND t2.vehicle_type_id = :vt AND t2.rate_approval IN ('Auto', 'Approved')
               AND t2.from_location_id IN (SELECT store_id FROM inventory.stores WHERE city_id = (SELECT city_id FROM inventory.stores WHERE store_id = :f))
               AND t2.to_location_id IN (SELECT store_id FROM inventory.stores WHERE city_id = (SELECT city_id FROM inventory.stores WHERE store_id = :to))
             ORDER BY t2.assigned_at DESC NULLS LAST LIMIT 5""",
            t=r['trip_id'], vt=r['vehicle_type_id'], f=r['from_location_id'], to=r['to_location_id']))
        pending.append(r)
    quotes = []
    for r in rows(QUOTE_SQL + """ CROSS JOIN LATERAL (SELECT a.approval_id, a.reason, a.details, a.requested_by, a.requested_at
                                              FROM inventory.approvals a WHERE a.object_type = 'quote' AND a.object_id = qt.quote_id
                                               AND a.status = 'Pending') ap ORDER BY ap.requested_at"""):
        r = jsonrow(r)
        r['days_waiting'] = (today_ist() - date.fromisoformat(r['requested_at'][:10])).days if r.get('requested_at') else None
        quotes.append(r)
    history = [jsonrow(r) for r in rows("""
        SELECT a.*, COALESCE(t.trip_no, qt.quote_no) AS ref, b.brand_name,
               (a.details->>'quoted_rate')::numeric AS quoted_rate, (a.details->>'vendor_rate')::numeric AS vendor_rate,
               (a.details->>'gap_pct')::numeric AS gap_pct, a.status AS decision, t.trip_no, qt.quote_no
          FROM inventory.approvals a
          LEFT JOIN inventory.colo_trips t ON a.object_type = 'trip_vendor_rate' AND t.trip_id = a.object_id
          LEFT JOIN inventory.quotes qt ON a.object_type = 'quote' AND qt.quote_id = a.object_id
          LEFT JOIN inventory.brands b ON b.brand_id = COALESCE(t.brand_id, qt.party_id)
         WHERE a.object_type IN ('trip_vendor_rate', 'quote') AND a.status IN ('Approved', 'Refused', 'Renegotiate', 'Dropped')
         ORDER BY a.decided_at DESC LIMIT 50""")]
    roles = approver_roles(s)
    ok = can_decide(s)
    msg = '' if ok else (f'You can see what is pending but not decide it: deciding needs one of these roles: '
                         f'{", ".join(roles) or "(none chosen, so nobody)"}. Ask an admin to give you one in Transport Settings.')
    return _ok({'pending': pending, 'quotes': quotes, 'history': history, 'can_decide': ok, 'approver_roles': roles,
                'limit_pct': float(s['TRANSPORT_RATE_APPROVAL_LIMIT_PCT'] or 0), 'message': msg})


def _decide_row(object_type, object_id, status, note):
    n = q("""UPDATE inventory.approvals SET status = :st, decided_by = :by, decided_at = now(), note = COALESCE(:n, note)
              WHERE object_type = :ot AND object_id = :oi AND status = 'Pending'""",
          st=status, by=me_label(), n=note or None, ot=object_type, oi=object_id).rowcount
    if not n:
        raise ApiError('This is no longer waiting for approval. Refresh the list.')


@transport_bp.route('/approvals/decide', methods=['POST'])
@jwt_required()
@handled
def decide():
    """{trip_id, decision Approved | Renegotiate | Dropped} for a vendor rate, or {quote_id, decision Approved | Refused} for a
    quote below the Rate Card floor; a reason is needed for anything but Approved."""
    need('approvals')
    d = request.get_json() or {}
    s = settings()
    if not can_decide(s):
        raise ApiError('Deciding needs one of these roles: ' + (', '.join(approver_roles(s)) or '(none chosen)') + '.', 403)
    dec = d.get('decision')
    note = (d.get('note') or '').strip()
    if d.get('quote_id'):
        qid = parse('int', d.get('quote_id'), 'quote')
        if dec not in ('Approved', 'Refused'):
            raise ApiError('decision must be Approved or Refused')
        if dec == 'Refused' and not note:
            raise ApiError('Give a reason to refuse.')
        cur = one('SELECT quote_id, approval FROM inventory.quotes WHERE quote_id = :i FOR UPDATE', i=qid)
        if not cur or cur['approval'] != 'Pending':
            raise ApiError('This quote is no longer waiting for approval. Refresh the list.')
        _decide_row('quote', qid, dec, note)
        q('UPDATE inventory.quotes SET approval = :a, updated_at = now() WHERE quote_id = :i', a=dec, i=qid)
        _alert(None, qid, 'Rate', f'Quote price {"approved" if dec == "Approved" else "refused"}.', why=note or dec + '.',
               todo='Send it to the customer.' if dec == 'Approved' else 'Change the rates and save the quote again.')
        db.session.commit()
        return _ok(_quote(qid))
    tid = parse('int', d.get('trip_id'), 'trip')
    if dec not in ('Approved', 'Renegotiate', 'Dropped'):
        raise ApiError('decision must be Approved, Renegotiate or Dropped')
    if dec != 'Approved' and not note:
        raise ApiError('Give a reason to renegotiate or drop.')
    t = _lock(tid)
    if t['stage'] != 'Confirmed' or t['rate_approval'] != 'Pending':
        raise ApiError('This trip is no longer waiting for approval. Refresh the list.')
    _decide_row('trip_vendor_rate', tid, dec, note)
    if dec == 'Approved':
        q("UPDATE inventory.colo_trips SET rate_approval = 'Approved', updated_at = now() WHERE trip_id = :t", t=tid)
        _alert(tid, None, 'Rate', 'Vendor rate approved.', why=note or 'Approved.', todo='Start the trip when the truck leaves.')
    elif dec == 'Renegotiate':
        q("""UPDATE inventory.colo_trips SET rate_approval = 'Renegotiate', vendor_rate = NULL, rate_gap_pct = NULL,
                 rate_reason = :n, updated_at = now() WHERE trip_id = :t""", n=f'Renegotiate: {note}', t=tid)
        _alert(tid, None, 'Rate', 'Renegotiate the vendor rate.', why=note, todo='Agree a lower rate (or another vendor) and Assign again.')
    else:
        q("""UPDATE inventory.colo_trips SET stage = 'Lost', rate_approval = 'Dropped', lost_reason = :n, updated_at = now()
              WHERE trip_id = :t""", n=note, t=tid)
        _alert(tid, None, 'Lost', 'Trip dropped at approval.', why=note, todo='Tell the customer.')
    db.session.commit()
    return _ok(_trip_full(tid))


# ---------------------------------------------------------------- dashboard + alerts
DRILLS = {
    'open_quotes': ('Open quotes', 'Draft or Sent quotes.', 'Follow up and confirm, or mark Lost with the reason.'),
    'overdue': ('Follow-ups overdue', 'Draft / Sent quotes whose follow-up date has passed.', 'Call the customer today.'),
    'confirmed': ('Confirmed quotes', 'Quotes the customer confirmed (trips created).', 'Nothing; operations runs the trips.'),
    'lost': ('Lost quotes', 'Quotes marked Lost, with the reason.', 'Learn from the reasons.'),
    'billed': ('Billed trips', 'Trips on an issued customer invoice.', 'Follow the payment (Billing › Customer accounts).'),
    'margin': ('Margin', 'Margin on delivered trips: what they bill minus what they cost (usage).', 'Look at the trips with a negative margin.'),
}
for _b in ('Needs vendor', 'Pending approval', 'Ready to start', 'On road', 'Delivered'):
    DRILLS[_b] = (f'Trips: {_b}', f'Trips in "{_b}".', what_to_do(_b))


def _drill(kind, days, mine):
    if kind not in DRILLS:
        raise ApiError('unknown figure')
    title, why, todo = DRILLS[kind]
    since = today_ist() - timedelta(days=days)
    owner = me() if mine else None
    if kind in ('open_quotes', 'overdue', 'confirmed', 'lost'):
        cond = {'open_quotes': "qt.stage IN ('Draft', 'Sent')",
                'overdue': "qt.stage IN ('Draft', 'Sent') AND qt.followup_date < :today",
                'confirmed': "qt.stage = 'Confirmed' AND qt.confirmed_at >= :since",
                'lost': "qt.stage = 'Lost' AND qt.updated_at >= :since"}[kind]
        rs = clean(rows(QUOTE_SQL + f' WHERE {cond} AND (CAST(:o AS int) IS NULL OR qt.sales_owner = :o) ORDER BY qt.quote_id DESC',
                        today=today_ist(), since=since, o=owner))
        return {'kind': kind, 'title': title, 'why': why, 'what_to_do': todo, 'rows': rs, 'count': len(rs),
                'total': float(sum(r['total_rate'] or 0 for r in rs)), 'unit': 'quotes'}
    trips = [_with_bucket(r) for r in rows(TRIP_SQL + """ WHERE t.stage IS NOT NULL AND t.created_at >= :since   -- Trip Board trips only (not trip sheets)
                 AND (CAST(:o AS int) IS NULL OR qt.sales_owner = :o OR (qt.sales_owner IS NULL AND t.created_by = :lbl))
               ORDER BY t.trip_id DESC""", since=since, o=owner, lbl=me_label())]
    if kind == 'billed':
        rs = [r for r in trips if r['billed']]
        total = sum(r['bill_value'] or 0 for r in rs)
    elif kind == 'margin':
        rs = [r for r in trips if r['stage'] == 'Ended']
        total = sum(r['margin'] or 0 for r in rs)
    else:
        rs = [r for r in trips if r['bucket'] == kind]
        total = sum(r['quoted_rate'] or 0 for r in rs)
    return {'kind': kind, 'title': title, 'why': why, 'what_to_do': todo, 'rows': rs, 'count': len(rs),
            'total': float(round2(total)), 'unit': 'trips'}


@transport_bp.route('/dashboard', methods=['GET'])
@jwt_required()
@handled
def dashboard():
    need('dashboard')
    days = parse('int', request.args.get('days'), 'days') or 30
    mine = request.args.get('mine') in ('1', 'true')
    figs = {}
    for k in DRILLS:
        d = _drill(k, days, mine)
        figs[k] = {'title': d['title'], 'count': d['count'], 'total': d['total'], 'unit': d['unit']}
    c, lo = figs['confirmed']['count'], figs['lost']['count']
    won = round(c * 100 / (c + lo), 1) if c + lo else None
    unread = q("""SELECT COUNT(*) FROM inventory.transport_alerts WHERE read_at IS NULL
                   AND (NOT :mine OR recipient = :me)""", mine=mine, me=me() or 0).scalar()
    return _ok({'figures': figs, 'won_pct': won, 'days': days, 'mine': mine, 'unread_alerts': unread})


@transport_bp.route('/dashboard/drill', methods=['GET'])
@jwt_required()
@handled
def drill():
    need('dashboard')
    return _ok(_drill(request.args.get('kind'), parse('int', request.args.get('days'), 'days') or 30,
                      request.args.get('mine') in ('1', 'true')))


@transport_bp.route('/alerts', methods=['GET'])
@jwt_required()
@handled
def alerts():
    mine = request.args.get('mine') in ('1', 'true')
    return _ok([jsonrow(r) for r in rows("""
        SELECT a.*, t.trip_no, qt.quote_no FROM inventory.transport_alerts a
          LEFT JOIN inventory.colo_trips t ON t.trip_id = a.trip_id
          LEFT JOIN inventory.quotes qt ON qt.quote_id = a.quote_id
         WHERE (NOT :mine OR a.recipient = :me) ORDER BY a.created_at DESC LIMIT 100""", mine=mine, me=me() or 0)])


@transport_bp.route('/alerts/<int:aid>/read', methods=['POST'])
@jwt_required()
@handled
def mark_read(aid):
    q('UPDATE inventory.transport_alerts SET read_at = now(), read_by = :by WHERE alert_id = :a AND read_at IS NULL', a=aid, by=me_label())
    db.session.commit()
    return _ok({'alert_id': aid})


# ---------------------------------------------------------------- settings + roles
@transport_bp.route('/settings', methods=['GET'])
@jwt_required()
@handled
def get_settings():
    need('settings')
    return _ok({'settings': settings(),
                'roles': clean(rows('SELECT * FROM inventory.colo_roles ORDER BY role_code')),
                'logins': clean(rows("""SELECT l."LoginIID" AS login_id, l."LoginEmailID" AS email,
                                               COALESCE(array_agg(r.role_code ORDER BY r.role_code) FILTER (WHERE r.role_code IS NOT NULL), '{}') AS roles
                                          FROM admin."Logins" l LEFT JOIN inventory.colo_login_roles r ON r.login_id = l."LoginIID"
                                         GROUP BY 1, 2 ORDER BY 1""")),
                'eway_providers': [p for p in eway.PROVIDERS if p]})


@transport_bp.route('/settings', methods=['POST'])
@jwt_required()
@handled
def save_settings():
    need('settings')
    d = request.get_json() or {}
    out = {}
    for k in ('TRANSPORT_RATE_APPROVAL_LIMIT_PCT', 'TRANSPORT_LOW_RATE_LIMIT_PCT'):
        if k in d:
            out[k] = f"{num(d[k], k.replace('TRANSPORT_', '').replace('_', ' ').lower(), 0, 100, required=True):g}"
    for k in ('TRANSPORT_APPROVE_LOW_RATES', 'TRANSPORT_HAIL_NEEDS_APPROVAL', 'TRANSPORT_ALERT_EMAIL_ENABLED',
              'TRANSPORT_ENFORCE_SCREEN_ROLES'):
        if k in d:
            out[k] = 'true' if d[k] in (True, 'true', '1', 1) else 'false'
    if 'TRANSPORT_RATE_APPROVER_ROLES' in d:
        roles = parse('list', d['TRANSPORT_RATE_APPROVER_ROLES'], 'roles') or []
        known = {r[0] for r in q('SELECT role_code FROM inventory.colo_roles')}
        bad = [r for r in roles if r not in known]
        if bad:
            raise ApiError('unknown role: ' + ', '.join(bad))
        out['TRANSPORT_RATE_APPROVER_ROLES'] = ','.join(roles)
    if 'TRANSPORT_ALERT_STAGES' in d:
        st = parse('list', d['TRANSPORT_ALERT_STAGES'], 'stages') or []
        bad = [x for x in st if x not in ('Confirmed', 'Started', 'Ended', 'Billed', 'Rate', 'Lost')]
        if bad:
            raise ApiError('unknown stage: ' + ', '.join(bad))
        out['TRANSPORT_ALERT_STAGES'] = ','.join(st)
    if 'EWAY_PROVIDER' in d:
        p = (d['EWAY_PROVIDER'] or '').strip()
        if p not in eway.PROVIDERS:
            raise ApiError(f'e-way bill provider "{p}" is not supported yet')
        out['EWAY_PROVIDER'] = p
    if 'EWAY_GSTIN' in d:
        g = (d['EWAY_GSTIN'] or '').strip().upper()
        if g and len(g) != 15:
            raise ApiError('GSTIN must be 15 characters')
        out['EWAY_GSTIN'] = g
    for k, v in out.items():
        q("""INSERT INTO inventory.settings (setting_code, setting_value) VALUES (:k, :v)
             ON CONFLICT (setting_code) DO UPDATE SET setting_value = EXCLUDED.setting_value""", k=k, v=v)
    db.session.commit()
    return _ok(settings())


@transport_bp.route('/settings/roles', methods=['POST'])
@jwt_required()
@handled
def set_role():
    need('settings')
    d = request.get_json() or {}
    login, role = parse('int', d.get('login_id'), 'login'), d.get('role_code')
    if not login or not role:
        raise ApiError('login and role are required')
    if not q('SELECT 1 FROM inventory.colo_roles WHERE role_code = :r', r=role).first():
        raise ApiError('unknown role')
    if d.get('grant', True) in (True, 'true', 1):
        q("""INSERT INTO inventory.colo_login_roles (login_id, role_code, granted_by) VALUES (:l, :r, :by)
             ON CONFLICT DO NOTHING""", l=login, r=role, by=me_label())
    else:
        if role == 'admin' and login == me():
            raise ApiError('You cannot take the admin role away from yourself.')
        q('DELETE FROM inventory.colo_login_roles WHERE login_id = :l AND role_code = :r', l=login, r=role)
    db.session.commit()
    return _ok({'login_id': login, 'roles': sorted(my_roles(login))})
