"""Charges per secondary order (drop), stored in inventory.order_charges (local-only).

charges_for(order_nos) returns {order_no: charge dict} and keeps the table up to date:

* an order's charge is recomputed with services/pricing.py unless it is frozen;
* frozen = order Delivered/Completed AND priced AND nothing about it changed
  (same order_number, status, trip) — later rate changes don't alter what was delivered;
* orders on the same trip for the same brand and store are one drop: all orders of the
  trips involved are priced together so the drop is charged once.

Stage: estimate (no vehicle yet, 4W assumed) → planned (vehicle known) → final (delivered).
Syncs never touch the table; a reset or replaced order is detected and recomputed.
"""
from sqlalchemy import text

from models import db
from services import pricing, statuses

FINAL_STATUSES = (statuses.DELIVERED, statuses.COMPLETED)   # status_id
PRICED_BASES = ('included', 'contract', 'rate_contract', 'city_rate')

_COLS = ['order_no', 'order_number', 'order_status', 'brand_id', 'city_id', 'trip_id', 'vehicle_id', 'on_date',
         'stage', 'service_item_id', 'service_name', 'unit', 'basis', 'basis_label', 'qty', 'rate', 'amount',
         'city_rate', 'discount_perc', 'contract_id', 'same_drop_as', 'warning', 'note']


def _public(row):
    """Charge dict sent to the screens."""
    def f(v):
        return float(v) if v is not None else None
    return {
        'stage': row['stage'], 'basis': row['basis'], 'basis_label': row['basis_label'],
        'service_name': row['service_name'], 'unit': row['unit'], 'qty': f(row['qty']),
        'rate': f(row['rate']), 'amount': f(row['amount']), 'city_rate': f(row['city_rate']),
        'discount_perc': f(row['discount_perc']), 'contract_id': row['contract_id'],
        'vehicle_id': row['vehicle_id'], 'trip_id': row['trip_id'],
        'on_date': row['on_date'].isoformat() if hasattr(row['on_date'], 'isoformat') else row['on_date'],
        'same_drop_as': row['same_drop_as'], 'warning': row['warning'], 'note': row['note'],
    }


def charges_for(order_nos, commit=True):
    order_nos = sorted({int(n) for n in order_nos if n is not None})
    if not order_nos:
        return {}

    current = {r.order_no: r for r in db.session.execute(text("""
        SELECT order_no, order_number, status_id, trip_assigned FROM inventory.secondaryorders
        WHERE order_no = ANY(:nos)
    """), {'nos': order_nos}).fetchall()}
    stored = {r['order_no']: r for r in db.session.execute(text("""
        SELECT * FROM inventory.order_charges WHERE order_no = ANY(:nos)
    """), {'nos': order_nos}).mappings().fetchall()}

    def frozen(no):
        s, c = stored.get(no), current.get(no)
        return bool(s and c and s['stage'] == 'final' and s['basis'] in PRICED_BASES
                    and c.status_id in FINAL_STATUSES
                    and s['order_status'] == statuses.label('secondary', c.status_id)
                    and s['order_number'] == c.order_number and s['trip_id'] == c.trip_assigned)

    stale = [no for no in order_nos if no in current and not frozen(no)]
    result = {no: _public(stored[no]) for no in order_nos if no in current and frozen(no)}

    if stale:
        # price whole trips together so a drop shared by several orders is charged once
        trips = sorted({current[no].trip_assigned for no in stale if current[no].trip_assigned})
        to_price = set(stale)
        if trips:
            to_price |= {r[0] for r in db.session.execute(text("""
                SELECT order_no FROM inventory.secondaryorders WHERE trip_assigned = ANY(:t)
            """), {'t': trips}).fetchall()}
        quotes = pricing.quote_secondary_orders(sorted(to_price))
        for q in quotes:
            no = q['order_no']
            if no not in stale:   # trip-mates are priced only so a shared drop is charged once
                continue
            final = q['status_id'] in FINAL_STATUSES
            row = {
                'order_no': no, 'order_number': q['order_number'], 'order_status': q['order_status'],
                'brand_id': q['brand_id'], 'city_id': q['city_id'], 'trip_id': q['trip_id'],
                'vehicle_id': q.get('vehicle_id'), 'on_date': q['on_date'],
                'stage': 'final' if final else ('planned' if q.get('vehicle_id') else 'estimate'),
                'service_item_id': q.get('service_item_id'), 'service_name': q.get('service_name'),
                'unit': q.get('unit'), 'basis': q['basis'], 'basis_label': q['basis_label'],
                'qty': q.get('qty'), 'rate': q.get('rate'), 'amount': q.get('amount'),
                'city_rate': q.get('city_rate'), 'discount_perc': q.get('discount_perc'),
                'contract_id': q.get('contract_id'), 'same_drop_as': q.get('same_drop_as'),
                'warning': q.get('warning'), 'note': q.get('note'),
            }
            db.session.execute(text(f"""
                INSERT INTO inventory.order_charges ({', '.join(_COLS)}, computed_at)
                VALUES ({', '.join(':' + c for c in _COLS)}, CURRENT_TIMESTAMP)
                ON CONFLICT (order_no) DO UPDATE SET
                {', '.join(f'{c} = EXCLUDED.{c}' for c in _COLS if c != 'order_no')},
                computed_at = CURRENT_TIMESTAMP
            """), row)
            if no in current:
                result[no] = _public(row)
        if commit:
            db.session.commit()
    return result


def trip_totals(trip_ids):
    """{trip_id: {'amount': total priced, 'drops': n drops, 'unpriced': n drops without a price}}"""
    trip_ids = [int(t) for t in trip_ids if t]
    if not trip_ids:
        return {}
    nos = [r[0] for r in db.session.execute(text(
        "SELECT order_no FROM inventory.secondaryorders WHERE trip_assigned = ANY(:t)"), {'t': trip_ids}).fetchall()]
    charges = charges_for(nos)
    out = {t: {'amount': 0.0, 'drops': 0, 'unpriced': 0, 'included': 0} for t in trip_ids}
    for c in charges.values():
        t = c['trip_id']
        if t not in out or c['same_drop_as']:
            continue
        out[t]['drops'] += 1
        if c['amount'] is None:
            out[t]['unpriced'] += 1
        else:
            out[t]['amount'] += c['amount']
        if c['basis'] == 'included':
            out[t]['included'] += 1
    for v in out.values():
        v['amount'] = round(v['amount'], 2)
    return out


def quote_plan(vehicle_id, on_date, order_numbers):
    """Price orders as if they went on `vehicle_id` on `on_date` (staged, not saved):
    one drop per brand + store."""
    rows = db.session.execute(text("""
        SELECT order_no, order_number, order_brand, store_id, order_city_id
        FROM inventory.secondaryorders WHERE order_number = ANY(:n) ORDER BY order_no
    """), {'n': list(order_numbers)}).fetchall()
    seen, orders, total, drops, unpriced = {}, [], 0.0, 0, 0
    for r in rows:
        key = (r.order_brand, r.store_id)
        if key in seen:
            orders.append({'order_number': r.order_number, 'amount': 0.0, 'same_drop_as': seen[key]})
            continue
        q = pricing.quote_drop(r.order_brand, r.order_city_id, on_date, vehicle_id)
        seen[key] = r.order_number
        drops += 1
        if q['amount'] is None:
            unpriced += 1
        else:
            total += q['amount']
        orders.append({'order_number': r.order_number, 'amount': q['amount'], 'basis': q['basis'],
                       'basis_label': q['basis_label'], 'service_name': q['service_name'],
                       'warning': q['warning'], 'same_drop_as': None})
    return {'vehicle_id': vehicle_id, 'amount': round(total, 2), 'drops': drops, 'unpriced': unpriced,
            'orders': orders}
