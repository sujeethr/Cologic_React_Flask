"""Distribution trips priced on contracting v2 (2026-12-20; replaces the per-drop price book, services/pricing.py + order_charges).

A distribution trip (colo_trips kind 'distribution': a vehicle run with secondary orders) is charged PER TRIP BY VEHICLE SIZE, one
charge per customer on it (drops are not counted):
  * the vehicle is dedicated to the customer by an agreement line (vehicles.agreement_line_id, the customer's sell line in force)
    -> included, Rs 0 (the monthly hire bills it);
  * else the intra-city trip item for the truck on the vehicle that day (vehicle_regn_periods -> registrations: size + temperature),
    priced from the customer's agreement line for the item > the Rate Card of the trip's city > no rate (warned, never blocked);
  * no truck recorded on the vehicle ID that day -> no size, no price (record it on Admin > Vehicles).
Everything takes a DB-API cursor (services.colo_trips.cursor_of(db.session) from Flask code).
"""
import re
from datetime import date
from decimal import Decimal

from services import statuses
from services.transport import pricing as tp

TEMP_NAME = {'TF': 'Frozen', 'TC': 'Chilled', 'TA': 'Ambient'}
BASIS_LABEL = {'included': 'Included (dedicated vehicle)', 'agreement': 'Agreement rate', 'rate_card': 'Rate Card',
               'no_rate': 'No rate in the Price Book', 'no_item': 'No Price Book trip item for this truck',
               'no_truck': 'No truck recorded on the vehicle', 'no_vehicle': 'No vehicle yet'}


def _named(sql):
    return re.sub(r'(?<![:\w]):(\w+)', r'%(\1)s', sql)


def _one(cur, sql, **p):
    cur.execute(_named(sql), p)
    r = cur.fetchone()
    return dict(zip([d[0] for d in cur.description], r)) if r else None


def _all(cur, sql, **p):
    cur.execute(_named(sql), p)
    return [dict(zip([d[0] for d in cur.description], r)) for r in cur.fetchall()]


def _day(d):
    if d is None:
        return date.today()
    if hasattr(d, 'date') and callable(d.date):
        return d.date()
    return date.fromisoformat(str(d)[:10]) if isinstance(d, str) else d


def plain(v):
    """Decimals -> floats, dates -> ISO, for JSON."""
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    if isinstance(v, list):
        return [plain(x) for x in v]
    if isinstance(v, Decimal):
        return float(v)
    return v.isoformat() if hasattr(v, 'isoformat') else v


def truck(cur, vehicleid, on):
    """The truck on the vehicle ID that day: {regn_no, vehicle_type_id, size_name, temperature, owner_vendor_id} or None."""
    if not vehicleid:
        return None
    return _one(cur, """SELECT r.regn_no, r.vehicle_type_id, vt.name AS size_name, r.temperature, r.owner_vendor_id
                          FROM inventory.vehicle_regn_periods p JOIN inventory.registrations r ON r.regn_no = p.regn_no
                          LEFT JOIN inventory.vehicle_types vt ON vt.vehicle_type_id = r.vehicle_type_id
                         WHERE p.vehicleid = :v AND :d BETWEEN p.from_date AND COALESCE(p.to_date, '9999-12-31')
                         ORDER BY p.from_date DESC LIMIT 1""", v=vehicleid, d=on)


def dedicated_line(cur, vehicleid, party_id, on):
    """The customer's agreement line (in force) the vehicle is dedicated to, or None."""
    if not vehicleid:
        return None
    return _one(cur, """SELECT l.line_id, l.code, a.code AS agreement_code FROM inventory.vehicles v
                          JOIN inventory.agreement_lines l ON l.line_id = v.agreement_line_id
                          JOIN inventory.agreements a ON a.agreement_id = l.agreement_id
                         WHERE v.vehicleid = :v AND a.party_id = :p AND a.side = 'sell' AND a.status <> 'closed' AND l.is_active
                           AND :d BETWEEN a.start_date AND COALESCE(a.end_date, '9999-12-31')
                           AND :d BETWEEN COALESCE(l.from_date, a.start_date) AND COALESCE(l.to_date, a.end_date, '9999-12-31')""",
                v=vehicleid, p=party_id, d=on)


def quote(cur, party_id, city_id, vehicleid, on):
    """One customer's charge for one distribution trip -> {basis, basis_label, item_id, item_name, rate, amount, sell_line_id,
    rate_card_id, truck, warning}. amount None = not priced."""
    on = _day(on)
    out = {'basis': None, 'item_id': None, 'item_name': None, 'rate': None, 'amount': None, 'sell_line_id': None, 'rate_card_id': None,
           'truck': None, 'warning': None}

    def done(basis, warning=None, **kw):
        out.update(kw, basis=basis, basis_label=BASIS_LABEL[basis], warning=warning)
        return out
    if not vehicleid:
        return done('no_vehicle', 'Priced once a vehicle is assigned.')
    ded = dedicated_line(cur, vehicleid, party_id, on)
    if ded:
        return done('included', None, rate=Decimal(0), amount=Decimal(0), sell_line_id=ded['line_id'],
                    item_name=f"Dedicated vehicle ({ded['agreement_code']} {ded['code']})")
    t = truck(cur, vehicleid, on)
    if not t or not t['vehicle_type_id']:
        return done('no_truck', f'No truck (size) recorded on {vehicleid} on {on:%d %b}: add it on Admin › Vehicles.')
    out['truck'] = f"{t['regn_no']} · {t['size_name'] or '?'}{' ' + TEMP_NAME.get(t['temperature'], t['temperature']) if t['temperature'] else ''}"
    item = _one(cur, tp.TRIP_ITEM_SQL, service='intra', vt=t['vehicle_type_id'], temp=t['temperature'])
    if not item:
        return done('no_item', f"No intra-city trip item for {t['size_name']} {t['temperature'] or ''} in the Price Book.".replace('  ', ' '))
    out.update(item_id=item['item_id'], item_name=item['name'])
    city = _one(cur, 'SELECT city_name FROM inventory.cities WHERE city_id = :c', c=city_id) or {}
    line = _one(cur, tp.AGREEMENT_SQL, party=party_id, item=item['item_id'], d=on, fc=city.get('city_name') or '',
                tc=city.get('city_name') or '')
    if line:
        return done('agreement', None, rate=line['unit_rate'], amount=line['unit_rate'], sell_line_id=line['line_id'])
    rc = _one(cur, tp.RATE_CARD_SQL, item=item['item_id'], city=city_id, d=on) if city_id else None
    if rc:
        return done('rate_card', None, rate=rc['rate'], amount=rc['rate'], rate_card_id=rc['rate_card_id'])
    return done('no_rate', f"{item['name']} has no rate for this customer or on the Rate Card in {city.get('city_name') or 'this city'}.")


TRIP_SQL = """
    SELECT t.trip_id, t.trip_no, t.trip_date, t.trip_vehicle_id, t.status_id, t.import_row,
           COALESCE(t.city_id, w.warehouse_parent_city_id) AS city_id
      FROM inventory.colo_trips t LEFT JOIN inventory.warehouses w ON w.warehouse_id = t.warehouse_id
     WHERE t.trip_id = :t"""


def trip_customers(cur, trip_id):
    """Customers on a distribution trip: [{party_id, name, orders, drops, delivered}] (cancelled orders left out)."""
    return _all(cur, """SELECT so.order_brand AS party_id, p.name, count(*) AS orders, count(DISTINCT so.store_id) AS drops,
                               bool_and(COALESCE(so.status_id, 0) >= :dl) AS delivered, bool_or(COALESCE(so.status_id, 0) >= :dl) AS any_delivered
                          FROM inventory.secondaryorders so LEFT JOIN inventory.parties p ON p.party_id = so.order_brand
                         WHERE so.trip_assigned = :t AND COALESCE(so.status_id, 0) <> :cx
                         GROUP BY 1, 2 ORDER BY 2""", t=trip_id, dl=statuses.DELIVERED, cx=statuses.CANCELLED)


def trip_charges(cur, trip_id):
    """-> {trip_id, vehicle, truck, customers: [{party_id, name, orders, drops, delivered, ...quote}], amount, unpriced}."""
    t = _one(cur, TRIP_SQL, t=trip_id)
    if not t:
        return None
    custs = []
    for c in trip_customers(cur, trip_id):
        q = quote(cur, c['party_id'], t['city_id'], t['trip_vehicle_id'], t['trip_date'])
        custs.append({**c, **q})
    return {'trip_id': trip_id, 'vehicle_id': t['trip_vehicle_id'], 'customers': custs,
            'truck': next((c['truck'] for c in custs if c['truck']), None),
            'amount': float(sum(c['amount'] for c in custs if c['amount'] is not None)),
            'unpriced': sum(1 for c in custs if c['amount'] is None), 'included': sum(1 for c in custs if c['basis'] == 'included')}


def trip_totals(cur, trip_ids):
    """{trip_id: {amount, customers, unpriced, included}} for trip lists."""
    out = {}
    for tid in {int(t) for t in trip_ids if t}:
        c = trip_charges(cur, tid)
        if c:
            out[tid] = {'amount': c['amount'], 'customers': len(c['customers']), 'unpriced': c['unpriced'], 'included': c['included'],
                        'truck': c['truck']}
    return out


def plan_charges(cur, vehicle_id, on, order_numbers):
    """A staged plan (not committed): the orders as if they went on vehicle_id on `on` -> one charge per customer."""
    rows = _all(cur, """SELECT so.order_brand AS party_id, p.name, count(*) AS orders, count(DISTINCT so.store_id) AS drops,
                               min(w.warehouse_parent_city_id) AS city_id, min(so.order_city_id) AS order_city_id
                          FROM inventory.secondaryorders so LEFT JOIN inventory.parties p ON p.party_id = so.order_brand
                          LEFT JOIN inventory.warehouses w ON w.warehouse_id = so.origin_warehouse_id
                         WHERE so.order_number = ANY(:n) GROUP BY 1, 2 ORDER BY 2""", n=list(order_numbers))
    custs = [{**r, **quote(cur, r['party_id'], r['city_id'] or r['order_city_id'], vehicle_id, on)} for r in rows]
    return {'vehicle_id': vehicle_id, 'customers': custs, 'amount': float(sum(c['amount'] for c in custs if c['amount'] is not None)),
            'unpriced': sum(1 for c in custs if c['amount'] is None), 'included': sum(1 for c in custs if c['basis'] == 'included'),
            'truck': next((c['truck'] for c in custs if c['truck']), None)}
