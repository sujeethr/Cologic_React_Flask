"""
Agreements on contracting v2 (migration 042; docs/contracting_model_v2.md §2 Agreements). Mounted at /api/v1/admin/agmt.
Screen: Admin › Agmt & Contracts (AgreementsPage.tsx).

GET    /agreements?category=T|WH&side=sell|buy&party_id=&on=YYYY-MM-DD   headers with their lines and each line's price on the date
POST   /agreements                                          new header (code TH### / ST### customers, VT### / VW### vendors, next free)
PUT    /agreements/<id>                                     header fields
POST   /agreements/<id>/lines                               new line (an add-on: parent_line_id) with its first price
PUT    /lines/<id>                                          line fields, corrected in place
DELETE /lines/<id>                                          a line (and its add-ons); refused while vehicles are dedicated to it
GET    /lines/<id>/prices                                   the line's price history
POST   /lines/<id>/prices                                   price change from a date: the price in force is closed the day before,
                                                            a later scheduled price keeps its date; same start date = correction
PUT    /prices/<id>                                         correct a price row in place
DELETE /prices/<id>                                         remove a price row (not the line's only one)

A contract line has min_qty (monthly fee = min_qty × unit rate; above it the overage rate, empty = unit rate); a rate agreement
line has none. A line with a route (route_km) is priced per trip for that route. Add-ons sit under their main line.
Vendor agreements (side 'buy', migration 046) are the same with a vendor as party; a buy line may name the vehicle ID it hires
(vehicleid): a monthly hire then covers that vehicle's trips (services/payables.py prices trip costs from them).
"""
from datetime import date, timedelta

from flask import Blueprint, request
from flask_jwt_extended import jwt_required

from admin_api import ApiError, _ok, clean, handled, next_code, parse, q, rows
from models import db

agmt_bp = Blueprint('agmt', __name__)

HEAD_COLS = {'party_id': 'int', 'warehouse_id': 'int', 'start_date': 'date', 'end_date': 'date', 'billing_cycle': 'text',
             'payment_terms_days': 'int', 'status': 'text', 'note': 'text'}
LINE_COLS = {'item_id': 'int', 'min_qty': 'num', 'route_from': 'text', 'route_to': 'text', 'route_km': 'num', 'included_km': 'num',
             'included_hours': 'num', 'included_drops': 'int', 'from_date': 'date', 'to_date': 'date', 'note': 'text', 'is_active': 'bool',
             'vehicleid': 'text'}
PRICE_COLS = {'unit_rate': 'num', 'overage_rate': 'num', 'extra_km_rate': 'num', 'extra_hour_rate': 'num', 'extra_drop_rate': 'num',
              'note': 'text'}
PREFIX = {('sell', 'T'): 'TH', ('sell', 'WH'): 'ST', ('buy', 'T'): 'VT', ('buy', 'WH'): 'VW'}


def _vals(cols, data):
    return {k: parse(t, data[k], k) for k, t in cols.items() if k in data}


def _head_checks(v):
    if v.get('billing_cycle') not in (None, 'monthly', '10-day'):
        raise ApiError('billing cycle must be monthly or 10-day')
    if v.get('status') not in (None, 'draft', 'active', 'closed'):
        raise ApiError('status must be draft, active or closed')
    if v.get('warehouse_id') and not q("SELECT 1 FROM inventory.warehouses WHERE warehouse_id = :w AND wh_type = 'own'",
                                      w=v['warehouse_id']).first():
        raise ApiError('the warehouse must be a Cologic warehouse')


def _price_checks(v):
    for k in ('unit_rate', 'overage_rate'):
        if v.get(k) is not None and v[k] < 0:
            raise ApiError(f'{k.replace("_", " ")} cannot be negative')


# ---------------------------------------------------------------- list
_LINES_SQL = '''
SELECT l.*, i.code AS item_code, i.name AS item_name, i.kind AS item_kind, i.unit AS item_unit, i.category_code AS item_category,
       i.billing_basis, i.vehicle_type_id, vt.name AS vehicle_type_name,
       p.price_id, p.from_date AS price_from, p.to_date AS price_to, p.unit_rate, p.overage_rate, p.extra_km_rate, p.extra_hour_rate,
       p.extra_drop_rate, p.note AS price_note,
       (SELECT COUNT(*) FROM inventory.agreement_line_prices x WHERE x.line_id = l.line_id) AS price_rows,
       (SELECT json_agg(json_build_object('from_date', x.from_date, 'unit_rate', x.unit_rate) ORDER BY x.from_date)
          FROM inventory.agreement_line_prices x WHERE x.line_id = l.line_id AND x.from_date > :on) AS scheduled,
       (SELECT COUNT(*) FROM inventory.vehicles v WHERE v.agreement_line_id = l.line_id AND v.active) AS vehicles,
       (SELECT r.rate FROM inventory.rate_card r WHERE r.item_id = l.item_id AND r.city_id = a.city_id AND r.vehicle_type_id IS NULL
           AND :on BETWEEN r.from_date AND COALESCE(r.to_date, '9999-12-31') LIMIT 1) AS card_rate
  FROM inventory.agreement_lines l
  JOIN inventory.agreements a ON a.agreement_id = l.agreement_id
  JOIN inventory.items i ON i.item_id = l.item_id
  LEFT JOIN inventory.vehicle_types vt ON vt.vehicle_type_id = i.vehicle_type_id
  LEFT JOIN LATERAL (SELECT * FROM inventory.agreement_line_prices x WHERE x.line_id = l.line_id
                      AND :on BETWEEN x.from_date AND COALESCE(x.to_date, '9999-12-31') LIMIT 1) p ON true
 WHERE l.agreement_id = ANY(:ids)
 ORDER BY l.agreement_id, COALESCE(l.parent_line_id, l.line_id), l.parent_line_id NULLS FIRST, l.line_no
'''


@agmt_bp.route('/agreements', methods=['GET'])
@jwt_required()
@handled
def list_agreements():
    a = request.args
    on = parse('date', a.get('on'), 'on') or date.today()
    where, p = ['TRUE'], {}
    where.append('a.side = :side')
    p['side'] = 'buy' if a.get('side') == 'buy' else 'sell'
    if a.get('category'):
        where.append('a.category_code = :cat')
        p['cat'] = a['category']
    if a.get('party_id'):
        where.append('a.party_id = :party')
        p['party'] = int(a['party_id'])
    heads = rows(f'''
        SELECT a.*, pt.name AS party_name, pt.code AS party_code, w.warehouse_name, c.city_name
          FROM inventory.agreements a
          JOIN inventory.parties pt ON pt.party_id = a.party_id
          LEFT JOIN inventory.warehouses w ON w.warehouse_id = a.warehouse_id
          LEFT JOIN inventory.cities c ON c.city_id = a.city_id
         WHERE {' AND '.join(where)}
         ORDER BY pt.name, c.city_name, a.code''', **p)
    lines = clean(rows(_LINES_SQL, ids=[h['agreement_id'] for h in heads] or [0], on=on)) if heads else []
    by = {}
    for ln in lines:
        rate, card = ln.get('unit_rate'), ln.get('card_rate')
        ln['monthly_fee'] = round(ln['min_qty'] * rate, 2) if ln.get('min_qty') and rate is not None else None
        ln['vs_card_pct'] = round((rate - card) / card * 100, 1) if rate is not None and card and not ln.get('route_km') else None
        ln['rate_per'] = 'TRIP' if ln.get('route_km') else ln['item_unit']
        by.setdefault(ln['agreement_id'], []).append(ln)
    out = clean(heads)
    for h in out:
        h['lines'] = by.get(h['agreement_id'], [])
        h['monthly_committed'] = round(sum(ln['monthly_fee'] or 0 for ln in h['lines'] if ln['is_active']), 2)
    return _ok(out, on=on.isoformat())


# ---------------------------------------------------------------- headers
@agmt_bp.route('/agreements', methods=['POST'])
@jwt_required()
@handled
def create_agreement():
    d = request.get_json() or {}
    v = _vals(HEAD_COLS, d)
    cat = d.get('category_code')
    side = 'buy' if d.get('side') == 'buy' else 'sell'
    if cat not in ('T', 'WH'):
        raise ApiError('category must be T (transport) or WH (warehousing)')
    kinds = ('vendor', 'both') if side == 'buy' else ('customer', 'both')
    if not v.get('party_id') or not q("SELECT 1 FROM inventory.parties WHERE party_id = :p AND party_type = ANY(:k)",
                                      p=v['party_id'], k=list(kinds)).first():
        raise ApiError('pick a vendor' if side == 'buy' else 'pick a customer')
    if not v.get('warehouse_id'):
        raise ApiError('pick the Cologic warehouse the agreement is for')
    v.setdefault('start_date', date.today())
    _head_checks(v)
    q("SELECT pg_advisory_xact_lock(hashtext('inventory.agreements.code'))")
    v.update(category_code=cat, side=side, code=next_code(PREFIX[(side, cat)], [('inventory.agreements', 'code')], width=3),
             city_id=q('SELECT warehouse_parent_city_id FROM inventory.warehouses WHERE warehouse_id = :w', w=v['warehouse_id']).scalar())
    aid = q(f"INSERT INTO inventory.agreements ({', '.join(v)}) VALUES ({', '.join(':' + k for k in v)}) RETURNING agreement_id",
            **v).scalar()
    db.session.commit()
    return _ok({'agreement_id': aid, 'code': v['code']})


@agmt_bp.route('/agreements/<int:agreement_id>', methods=['PUT'])
@jwt_required()
@handled
def update_agreement(agreement_id):
    v = _vals(HEAD_COLS, request.get_json() or {})
    if not v:
        raise ApiError('nothing to change')
    if 'start_date' in v and not v['start_date']:
        raise ApiError('start date cannot be empty')
    if 'party_id' in v and not v['party_id']:
        raise ApiError('customer cannot be empty')
    _head_checks(v)
    if v.get('warehouse_id'):
        v['city_id'] = q('SELECT warehouse_parent_city_id FROM inventory.warehouses WHERE warehouse_id = :w', w=v['warehouse_id']).scalar()
    n = q(f"UPDATE inventory.agreements SET {', '.join(f'{k} = :{k}' for k in v)}, updated_at = now() WHERE agreement_id = :_a",
          _a=agreement_id, **v).rowcount
    if not n:
        raise ApiError('agreement not found', 404)
    db.session.commit()
    return _ok({'agreement_id': agreement_id})


# ---------------------------------------------------------------- lines
def _line_checks(v, head, parent=None, item=None):
    if v.get('min_qty') is not None and v['min_qty'] <= 0:
        raise ApiError('min qty must be more than 0 (empty = rate agreement)')
    if item:
        if parent is None and item['kind'] != 'main':
            raise ApiError(f"{item['code']} is an add-on: add it under a main line")
        if parent is not None and item['kind'] != 'addon':
            raise ApiError(f"{item['code']} is a main item, not an add-on")
        ok = ('T', 'TR') if head['category_code'] == 'T' else ('WH',)
        if item['category_code'] not in ok:
            raise ApiError(f"{item['code']} is not a {'transport' if head['category_code'] == 'T' else 'warehousing'} item")
    if v.get('route_km') is not None and v['route_km'] <= 0:
        raise ApiError('route km must be more than 0')
    if v.get('vehicleid'):
        if head.get('side') != 'buy':
            raise ApiError('only a vendor agreement line names the vehicle it hires (customer dedicated vehicles: Admin › Vehicles)')
        if not q('SELECT 1 FROM inventory.vehicles WHERE vehicleid = :v', v=v['vehicleid']).first():
            raise ApiError(f"vehicle ID {v['vehicleid']} not found")


@agmt_bp.route('/agreements/<int:agreement_id>/lines', methods=['POST'])
@jwt_required()
@handled
def add_line(agreement_id):
    d = request.get_json() or {}
    head = (rows('SELECT * FROM inventory.agreements WHERE agreement_id = :a', a=agreement_id) or [None])[0]
    if not head:
        raise ApiError('agreement not found', 404)
    v = _vals(LINE_COLS, d)
    if not v.get('item_id'):
        raise ApiError('pick an item')
    item = rows('SELECT item_id, code, kind, category_code FROM inventory.items WHERE item_id = :i', i=v['item_id'])
    if not item:
        raise ApiError('item not found')
    parent = None
    if d.get('parent_line_id'):
        parent = (rows('SELECT line_id, agreement_id FROM inventory.agreement_lines WHERE line_id = :l', l=int(d['parent_line_id'])) or [None])[0]
        if not parent or parent['agreement_id'] != agreement_id:
            raise ApiError('the main line is not on this agreement')
        v['parent_line_id'] = parent['line_id']
    _line_checks(v, head, parent, item[0])
    price = _vals(PRICE_COLS, d)
    _price_checks(price)
    v['agreement_id'] = agreement_id
    lid, code = q(f"INSERT INTO inventory.agreement_lines ({', '.join(v)}) VALUES ({', '.join(':' + k for k in v)}) RETURNING line_id, code",
                  **v).first()
    start = parse('date', d.get('price_from'), 'price from') or v.get('from_date') or head['start_date']
    q(f'''INSERT INTO inventory.agreement_line_prices (line_id, from_date, {', '.join(price) or 'note'})
          VALUES (:l, :f, {', '.join(':' + k for k in price) or 'NULL'})''', l=lid, f=start, **price)
    db.session.commit()
    return _ok({'line_id': lid, 'code': code})


@agmt_bp.route('/lines/<int:line_id>', methods=['PUT'])
@jwt_required()
@handled
def update_line(line_id):
    d = request.get_json() or {}
    v = _vals(LINE_COLS, d)
    if not v:
        raise ApiError('nothing to change')
    cur = (rows('''SELECT l.*, a.category_code, a.side FROM inventory.agreement_lines l JOIN inventory.agreements a USING (agreement_id)
                    WHERE l.line_id = :l''', l=line_id) or [None])[0]
    if not cur:
        raise ApiError('line not found', 404)
    if 'item_id' in v:
        if not v['item_id']:
            raise ApiError('item cannot be empty')
        item = rows('SELECT item_id, code, kind, category_code FROM inventory.items WHERE item_id = :i', i=v['item_id'])
        if not item:
            raise ApiError('item not found')
        _line_checks(v, cur, cur['parent_line_id'], item[0])
    else:
        _line_checks(v, cur)
    q(f"UPDATE inventory.agreement_lines SET {', '.join(f'{k} = :{k}' for k in v)}, updated_at = now() WHERE line_id = :_l",
      _l=line_id, **v)
    db.session.commit()
    return _ok({'line_id': line_id, 'code': q('SELECT code FROM inventory.agreement_lines WHERE line_id = :l', l=line_id).scalar()})


@agmt_bp.route('/lines/<int:line_id>', methods=['DELETE'])
@jwt_required()
@handled
def delete_line(line_id):
    used = q('''SELECT string_agg(vehicleid, ', ') FROM inventory.vehicles WHERE agreement_line_id IN
                 (SELECT line_id FROM inventory.agreement_lines WHERE line_id = :l OR parent_line_id = :l)''', l=line_id).scalar()
    if used:
        raise ApiError(f'Vehicles are dedicated to this line ({used}): change them on Admin › Vehicles first')
    n = q('DELETE FROM inventory.agreement_lines WHERE line_id = :l', l=line_id).rowcount
    if not n:
        raise ApiError('line not found', 404)
    db.session.commit()
    return _ok({'deleted': line_id})


# ---------------------------------------------------------------- prices
@agmt_bp.route('/lines/<int:line_id>/prices', methods=['GET'])
@jwt_required()
@handled
def list_prices(line_id):
    return _ok(clean(rows('SELECT * FROM inventory.agreement_line_prices WHERE line_id = :l ORDER BY from_date', l=line_id)))


@agmt_bp.route('/lines/<int:line_id>/prices', methods=['POST'])
@jwt_required()
@handled
def change_price(line_id):
    d = request.get_json() or {}
    start = parse('date', d.get('from_date'), 'from date')
    if not start:
        raise ApiError('say from which date the new price applies')
    new = _vals(PRICE_COLS, d)
    _price_checks(new)
    if not q('SELECT 1 FROM inventory.agreement_lines WHERE line_id = :l', l=line_id).first():
        raise ApiError('line not found', 404)
    cur = rows('''SELECT * FROM inventory.agreement_line_prices WHERE line_id = :l
                   AND :d BETWEEN from_date AND COALESCE(to_date, '9999-12-31')''', l=line_id, d=start)
    if cur and cur[0]['from_date'] == start:                       # same start date: a correction
        if new:
            q(f"UPDATE inventory.agreement_line_prices SET {', '.join(f'{k} = :{k}' for k in new)}, updated_at = now() WHERE price_id = :p",
              p=cur[0]['price_id'], **new)
        db.session.commit()
        return _ok({'corrected': cur[0]['price_id']})
    later = q('SELECT MIN(from_date) FROM inventory.agreement_line_prices WHERE line_id = :l AND from_date > :d', l=line_id, d=start).scalar()
    vals = {k: (cur[0][k] if cur else None) for k in PRICE_COLS if k != 'note'}   # unchanged terms carry on
    vals.update(new)
    if cur:
        q('UPDATE inventory.agreement_line_prices SET to_date = :e, updated_at = now() WHERE price_id = :p',
          e=start - timedelta(days=1), p=cur[0]['price_id'])
    pid = q(f'''INSERT INTO inventory.agreement_line_prices (line_id, from_date, to_date, {', '.join(vals)})
                VALUES (:l, :d, :e, {', '.join(':' + k for k in vals)}) RETURNING price_id''',
            l=line_id, d=start, e=later - timedelta(days=1) if later else None, **vals).scalar()
    db.session.commit()
    return _ok({'price_id': pid, 'closed': cur[0]['price_id'] if cur else None})


@agmt_bp.route('/prices/<int:price_id>', methods=['PUT'])
@jwt_required()
@handled
def correct_price(price_id):
    d = request.get_json() or {}
    v = _vals(dict(PRICE_COLS, from_date='date', to_date='date'), d)
    if not v:
        raise ApiError('nothing to change')
    if 'from_date' in v and not v['from_date']:
        raise ApiError('from date cannot be empty')
    _price_checks(v)
    n = q(f"UPDATE inventory.agreement_line_prices SET {', '.join(f'{k} = :{k}' for k in v)}, updated_at = now() WHERE price_id = :p",
          p=price_id, **v).rowcount
    if not n:
        raise ApiError('price not found', 404)
    db.session.commit()
    return _ok({'price_id': price_id})


@agmt_bp.route('/prices/<int:price_id>', methods=['DELETE'])
@jwt_required()
@handled
def delete_price(price_id):
    r = (rows('SELECT line_id, from_date FROM inventory.agreement_line_prices WHERE price_id = :p', p=price_id) or [None])[0]
    if not r:
        raise ApiError('price not found', 404)
    if q('SELECT COUNT(*) FROM inventory.agreement_line_prices WHERE line_id = :l', l=r['line_id']).scalar() < 2:
        raise ApiError("This is the line's only price: change it, or delete the line")
    q('DELETE FROM inventory.agreement_line_prices WHERE price_id = :p', p=price_id)
    # the price before it now runs on to the next one
    q('''UPDATE inventory.agreement_line_prices p SET to_date = (SELECT MIN(x.from_date) - 1 FROM inventory.agreement_line_prices x
                                                               WHERE x.line_id = p.line_id AND x.from_date > p.from_date), updated_at = now()
          WHERE p.line_id = :l AND p.from_date = (SELECT MAX(from_date) FROM inventory.agreement_line_prices
                                                   WHERE line_id = :l AND from_date < :d)''', l=r['line_id'], d=r['from_date'])
    db.session.commit()
    return _ok({'deleted': price_id})
