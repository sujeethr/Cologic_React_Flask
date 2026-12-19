"""Price calculator: what Cologic charges a brand, from Contract Management.

One set of rules used everywhere (order screens, trip planning, CoLo, later billing):

  quote_item(brand, city, item, date, qty)  – any item
  quote_drop(brand, city, date, vehicle)    – one secondary delivery
  quote_secondary_orders(order_nos)         – secondary orders, grouped into drops

Rules
-----
* Contract item  – billed under the brand's active contract line in that city (agreed
                   rate). No contract → not billable: warn, and price the item's
                   "over the allowance" ad-hoc item if it has one.
* Ad-hoc item    – city rate on the date × (1 − brand's rate-contract discount).
                   No city rate → not offered there: warn (never block).
* Market item    – billed at actuals; no price.
* A drop         – one store, on one trip, for one brand (several invoices = one drop).
                   On a vehicle dedicated to the brand by an active contract line →
                   included in the contract. Otherwise the per-drop item for the
                   vehicle's type (serviceitems.vehicle_types), priced as ad-hoc. Before a
                   vehicle is chosen the estimate assumes a 4W.

Results are plain dicts; `basis` says where the price came from:
  included | contract | rate_contract | city_rate | market | not_offered | no_contract | no_item
"""
from datetime import date, datetime

from sqlalchemy import text

from models import db
from services import statuses

DEFAULT_VEHICLE_TYPE = '4W'   # estimate before a vehicle is assigned

BASIS_LABEL = {
    'included': 'Included in contract',
    'contract': 'Contract rate',
    'rate_contract': 'Rate contract',
    'city_rate': 'City rate',
    'market': 'Market rate (at actuals)',
    'not_offered': 'Not offered in this city',
    'no_contract': 'Needs a contract',
    'no_item': 'No per-drop item for this vehicle',
}


def _d(value):
    if value is None:
        return date.today()
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return datetime.strptime(str(value)[:10], '%Y-%m-%d').date()


def _f(v):
    return float(v) if v is not None else None


def _q(sql, **params):
    return db.session.execute(text(sql), params)


# ---------------------------------------------------------------------------
# lookups
# ---------------------------------------------------------------------------
def _item(item_id):
    return _q("""SELECT service_item_id, service_item_name, pricing_type, unit, overflow_item_id
                 FROM inventory.serviceitems WHERE service_item_id = :id""", id=item_id).fetchone()


def _city_rate(city_id, item_id, on):
    return _q("""
        SELECT city_price_list_id, rate FROM inventory.citypricelist
        WHERE city_id = :city AND service_item_id = :item AND is_active
          AND from_date <= :on AND (to_date IS NULL OR to_date >= :on)
        ORDER BY from_date DESC LIMIT 1
    """, city=city_id, item=item_id, on=on).fetchone()


def _discount(brand_id, item_id, on):
    return _q("""
        SELECT brand_price_list_id, discount_perc, contract_reference FROM inventory.brandpricelist
        WHERE brand_id = :brand AND service_item_id = :item AND is_active
          AND from_date <= :on AND (to_date IS NULL OR to_date >= :on)
        ORDER BY from_date DESC LIMIT 1
    """, brand=brand_id, item=item_id, on=on).fetchone()


def _contract_lines(brand_id, city_id, item_id, on):
    return _q("""
        SELECT bc.contract_id, bc.contract_reference, l.line_id, l.monthly_qty, l.rate, l.vehicle_id
        FROM inventory.brand_contracts bc
        JOIN inventory.brand_contract_lines l ON l.contract_id = bc.contract_id
        WHERE bc.brand_id = :brand AND bc.city_id = :city AND l.service_item_id = :item
          AND bc.status = 'active' AND bc.from_date <= :on AND (bc.to_date IS NULL OR bc.to_date >= :on)
        ORDER BY bc.from_date, l.line_id
    """, brand=brand_id, city=city_id, item=item_id, on=on).fetchall()


def dedicated_contract(vehicle_id, on):
    """The active contract line that dedicates this vehicle on that date (any brand), or None."""
    if not vehicle_id:
        return None
    return _q("""
        SELECT bc.contract_id, bc.brand_id, b.brand_name, bc.contract_reference, l.line_id,
               l.rate, si.service_item_name
        FROM inventory.brand_contract_lines l
        JOIN inventory.brand_contracts bc ON bc.contract_id = l.contract_id
        JOIN inventory.brands b ON b.brand_id = bc.brand_id
        JOIN inventory.serviceitems si ON si.service_item_id = l.service_item_id
        WHERE l.vehicle_id = :v AND bc.status = 'active'
          AND bc.from_date <= :on AND (bc.to_date IS NULL OR bc.to_date >= :on)
        ORDER BY bc.from_date LIMIT 1
    """, v=vehicle_id, on=on).fetchone()


def per_drop_item(vehicle_type):
    """The active ad-hoc item billed for a drop by this vehicle type."""
    return _q("""
        SELECT service_item_id FROM inventory.serviceitems
        WHERE is_active AND pricing_type = 'rate' AND :vt = ANY(vehicle_types)
          AND unit = 'per drop'
        ORDER BY service_item_id LIMIT 1
    """, vt=vehicle_type).scalar()


# ---------------------------------------------------------------------------
# quotes
# ---------------------------------------------------------------------------
def _result(item, basis, qty, rate=None, **extra):
    r = {
        'service_item_id': item.service_item_id if item else None,
        'service_name': item.service_item_name if item else None,
        'unit': item.unit if item else None,
        'pricing_type': item.pricing_type if item else None,
        'basis': basis,
        'basis_label': BASIS_LABEL[basis],
        'qty': qty,
        'rate': round(rate, 2) if rate is not None else None,
        'amount': round(rate * qty, 2) if rate is not None else None,
        'city_rate': None,
        'discount_perc': None,
        'contract_id': None,
        'warning': None,
    }
    r.update(extra)
    return r


def _quote_adhoc(item, brand_id, city_id, on, qty, warning=None):
    cr = _city_rate(city_id, item.service_item_id, on)
    if not cr:
        return _result(item, 'not_offered', qty,
                       warning=warning or f'{item.service_item_name} has no rate in this city on {on:%d %b %Y}.')
    city_rate = float(cr.rate)
    disc = _discount(brand_id, item.service_item_id, on)
    pct = float(disc.discount_perc) if disc else 0.0
    rate = city_rate * (1 - pct / 100)
    return _result(item, 'rate_contract' if disc and pct else 'city_rate', qty, rate,
                   city_rate=city_rate, discount_perc=pct,
                   rate_contract_reference=disc.contract_reference if disc else None, warning=warning)


def quote_item(brand_id, city_id, service_item_id, on_date=None, qty=1):
    """Price `qty` units of an item for a brand in a city on a date."""
    on = _d(on_date)
    item = _item(service_item_id)
    if not item:
        raise ValueError('Service item not found')

    if item.pricing_type == 'market':
        return _result(item, 'market', qty)

    if item.pricing_type == 'contract':
        lines = _contract_lines(brand_id, city_id, item.service_item_id, on)
        if lines:
            ln = lines[0]
            allowance = sum(float(l.monthly_qty) for l in lines)
            return _result(item, 'contract', qty, float(ln.rate), contract_id=ln.contract_id,
                           contract_reference=ln.contract_reference, monthly_allowance=allowance)
        # no contract → can't be billed as such; fall back to the ad-hoc item if any
        warning = f'No active contract for {item.service_item_name} in this city.'
        if item.overflow_item_id:
            over = _item(item.overflow_item_id)
            res = _quote_adhoc(over, brand_id, city_id, on, qty,
                               warning=f'{warning} Priced as {over.service_item_name}.')
            res['requested_item'] = item.service_item_name
            return res
        return _result(item, 'no_contract', qty, warning=warning)

    return _quote_adhoc(item, brand_id, city_id, on, qty)


def quote_drop(brand_id, city_id, on_date=None, vehicle_id=None):
    """Price one drop (one store, one trip, one brand)."""
    on = _d(on_date)
    vehicle = None
    if vehicle_id:
        vehicle = _q("SELECT vehicleid, vehiclename, vehicletype FROM inventory.vehicles WHERE vehicleid = :v",
                     v=vehicle_id).fetchone()

    base = {
        'vehicle_id': vehicle.vehicleid if vehicle else vehicle_id,
        'vehicle_name': vehicle.vehiclename if vehicle else None,
        'vehicle_type': vehicle.vehicletype if vehicle else None,
        'estimate': vehicle is None,
    }

    if vehicle:
        ded = dedicated_contract(vehicle.vehicleid, on)
        if ded and ded.brand_id == brand_id:
            res = _result(None, 'included', 1, 0.0, contract_id=ded.contract_id,
                          contract_reference=ded.contract_reference,
                          service_name=f'{ded.service_item_name} (dedicated vehicle)', unit='per drop')
            return {**res, **base}
        vehicle_type = vehicle.vehicletype or DEFAULT_VEHICLE_TYPE
        other_brand = ded.brand_name if ded else None
    else:
        vehicle_type = DEFAULT_VEHICLE_TYPE
        other_brand = None

    item_id = per_drop_item(vehicle_type)
    if not item_id:
        res = _result(None, 'no_item', 1,
                      warning=f'No per-drop item is set up for {vehicle_type} vehicles (Items tab).')
        return {**res, **base}

    res = quote_item(brand_id, city_id, item_id, on, 1)
    if not vehicle:
        note = f'Estimate: assumes a {vehicle_type} until a vehicle is assigned.'
        res['note'] = note
    if other_brand:
        res['note'] = f'Vehicle is dedicated to {other_brand}; this drop is billed per drop.'
    return {**res, **base}


def quote_secondary_orders(order_nos):
    """Price secondary orders. Orders for the same brand and store on the same trip share one drop:
    the first (lowest order number) carries the charge, the others are marked as part of it."""
    if not order_nos:
        return []
    rows = _q("""
        SELECT so.order_no, so.order_number, so.status_id, so.order_brand, b.brand_name,
               so.store_id, st.store_name, so.order_city_id, c.city_name, so.trip_assigned,
               COALESCE(t.trip_vehicle_id, so.vehicle_id) AS vehicle_id,
               COALESCE(t.trip_date::date, so.delivery_reqd_date, so.booking_date::date) AS on_date
        FROM inventory.secondaryorders so
        LEFT JOIN inventory.colo_trips t ON t.trip_id = so.trip_assigned
        LEFT JOIN inventory.brands b ON b.brand_id = so.order_brand
        LEFT JOIN inventory.stores st ON st.store_id = so.store_id
        LEFT JOIN inventory.cities c ON c.city_id = so.order_city_id
        WHERE so.order_no = ANY(:nos)
        ORDER BY so.order_no
    """, nos=[int(n) for n in order_nos]).fetchall()

    out, drops = [], {}
    for r in rows:
        head = {
            'order_no': r.order_no, 'order_number': r.order_number, 'status_id': r.status_id,
            'order_status': statuses.label('secondary', r.status_id),
            'brand_id': r.order_brand, 'brand_name': r.brand_name, 'store_id': r.store_id,
            'store_name': r.store_name, 'city_id': r.order_city_id, 'city_name': r.city_name,
            'trip_id': r.trip_assigned, 'on_date': r.on_date.isoformat() if r.on_date else None,
        }
        key = (r.trip_assigned, r.order_brand, r.store_id) if r.trip_assigned else None
        if key and key in drops:
            first = drops[key]
            out.append({**head, **{k: v for k, v in first.items() if k not in head},
                        'amount': 0.0 if first.get('amount') is not None else None,
                        'same_drop_as': first['order_number']})
            continue
        if not r.order_city_id:
            q = _result(None, 'not_offered', 1, warning='Order has no city.')
        else:
            q = quote_drop(r.order_brand, r.order_city_id, r.on_date, r.vehicle_id)
        rec = {**head, **q, 'same_drop_as': None}
        if key:
            drops[key] = rec
        out.append(rec)
    return out
