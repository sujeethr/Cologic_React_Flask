"""
Trips (read-only review).

GET /api/v1/trips?start_date=&end_date=&city=&state=&search=&attention=1
GET /api/v1/trips/<trip_id>

POST /api/v1/trips/<trip_id>/complete

A trip's status is trips.status_id (services/statuses.py): Planned 30 -> Loaded out 40 ->
Delivered 50 (all its orders delivered) -> Completed 60, which only a user sets ("Complete trip").
Live's trips.trip_status text is never updated (always 'planned') and is not used. The screen
state adds "On route" (Loaded out with some orders delivered) and "Empty" (nothing on it).
"""
from datetime import date, datetime, timedelta

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required, get_jwt_identity
from sqlalchemy import text

from models import db, user_label
from services import statuses
from services import operating_warehouses

trips_bp = Blueprint('trips', __name__)

_SEARCH_MATCH = '''(
    t.trip_id = :tid
    OR t.trip_vehicle_id ILIKE :like
    OR v.vehicle_name ILIKE :like
    OR EXISTS (SELECT 1 FROM inventory.vehicle_regn_periods rp WHERE rp.vehicleid = t.trip_vehicle_id
               AND rp.regn_no ILIKE replace(upper(:like), ' ', '')
               AND t.trip_date::date BETWEEN rp.from_date AND COALESCE(rp.to_date, '9999-12-31'))
    OR COALESCE(wc.city_name, NULLIF(t.trip_city, ''), v.city) ILIKE :like
    OR tw.warehouse_name ILIKE :like
    OR u.name ILIKE :like
    OR EXISTS (SELECT 1 FROM inventory.secondaryorders o
               LEFT JOIN inventory.stores s ON s.store_id = o.store_id
               LEFT JOIN inventory.brands b ON b.brand_id = o.order_brand
               WHERE o.trip_assigned = t.trip_id
                 AND (o.order_number ILIKE :like OR o.invoice_id ILIKE :like OR s.store_name ILIKE :like
                      OR b.brand_name ILIKE :like OR s.store_locality ILIKE :like OR o.order_locality ILIKE :like))
    OR EXISTS (SELECT 1 FROM inventory.primaryorders p WHERE p.trip_assigned = t.trip_id AND p.order_number ILIKE :like)
)'''

# What a search matched on, per trip (first matching field wins)
_MATCH_SQL = '''
SELECT t.trip_id,
  CASE
    WHEN t.trip_id = :tid THEN 'Trip number'
    WHEN t.trip_vehicle_id ILIKE :like THEN 'Vehicle ' || t.trip_vehicle_id
    WHEN v.vehicle_name ILIKE :like THEN 'Vehicle ' || v.vehicle_name
    WHEN (SELECT p.regn_no FROM inventory.vehicle_regn_periods p WHERE p.vehicleid = t.trip_vehicle_id AND t.trip_date::date BETWEEN p.from_date AND COALESCE(p.to_date, '9999-12-31') LIMIT 1) ILIKE replace(upper(:like), ' ', '') THEN 'Truck ' || (SELECT p.regn_no FROM inventory.vehicle_regn_periods p WHERE p.vehicleid = t.trip_vehicle_id AND t.trip_date::date BETWEEN p.from_date AND COALESCE(p.to_date, '9999-12-31') LIMIT 1)
    WHEN u.name ILIKE :like THEN 'Driver ' || u.name
    ELSE (SELECT CASE
                   WHEN o.order_number ILIKE :like THEN 'Order ' || o.order_number
                   WHEN o.invoice_id ILIKE :like THEN 'Invoice ' || o.invoice_id || ' (' || o.order_number || ')'
                   WHEN s.store_name ILIKE :like THEN 'Store ' || s.store_name
                   WHEN b.brand_name ILIKE :like THEN 'Brand ' || b.brand_name
                   ELSE 'Locality ' || COALESCE(NULLIF(s.store_locality, ''), o.order_locality)
                 END
          FROM inventory.secondaryorders o
          LEFT JOIN inventory.stores s ON s.store_id = o.store_id
          LEFT JOIN inventory.brands b ON b.brand_id = o.order_brand
          WHERE o.trip_assigned = t.trip_id
            AND (o.order_number ILIKE :like OR o.invoice_id ILIKE :like OR s.store_name ILIKE :like
                 OR b.brand_name ILIKE :like OR s.store_locality ILIKE :like OR o.order_locality ILIKE :like)
          ORDER BY o.order_number ILIKE :like DESC, o.invoice_id ILIKE :like DESC
          LIMIT 1)
  END
FROM inventory.trips t
LEFT JOIN inventory.vehicles v ON v.vehicleid = t.trip_vehicle_id
LEFT JOIN inventory.appusers u ON u.user_id = t.assigned_driver
WHERE t.trip_id = ANY(:ids)
'''

FAR_FUTURE_DAYS = 30      # trip dated more than this far ahead
DATE_GAP_DAYS = 30        # trip date this far from its orders' booking dates

_LIST_SQL = '''
WITH t AS (
    SELECT t.trip_id, t.trip_date, t.trip_city, t.trip_type, t.trip_vehicle_id, t.status_id AS trip_status, t.assigned_driver,
           COALESCE(wc.city_name, NULLIF(t.trip_city, ''), v.city) AS city, u.name AS driver_name, t.warehouse_id, tw.warehouse_name,
           v.vehicle_name, (SELECT p.regn_no FROM inventory.vehicle_regn_periods p WHERE p.vehicleid = t.trip_vehicle_id AND t.trip_date::date BETWEEN p.from_date AND COALESCE(p.to_date, '9999-12-31') LIMIT 1) AS regn_no
    FROM inventory.trips t
    LEFT JOIN inventory.vehicles v ON v.vehicleid = t.trip_vehicle_id
    LEFT JOIN inventory.appusers u ON u.user_id = t.assigned_driver
    LEFT JOIN inventory.warehouses tw ON tw.warehouse_id = t.warehouse_id      -- the trip's Cologic warehouse (026)
    LEFT JOIN inventory.cities wc ON wc.city_id = tw.warehouse_parent_city_id  -- city derived from it
    WHERE {where}
),
so AS (
    SELECT o.trip_assigned AS trip_id, COUNT(*) AS n, COALESCE(SUM(o.order_qty), 0) AS qty,
           COUNT(*) FILTER (WHERE o.status_id = 60) AS completed,
           COUNT(*) FILTER (WHERE o.status_id = 50) AS delivered,
           MIN(o.booking_date) AS first_booked, MAX(o.booking_date) AS last_booked,
           COUNT(DISTINCT o.order_brand) AS brands, COUNT(DISTINCT o.store_id) AS stores
    FROM inventory.secondaryorders o JOIN t ON t.trip_id = o.trip_assigned
    GROUP BY 1
),
po AS (
    SELECT p.trip_assigned AS trip_id, COUNT(*) AS n, COALESCE(SUM(p.primary_order_total_qty), 0) AS qty
    FROM inventory.primaryorders p JOIN t ON t.trip_id = p.trip_assigned
    GROUP BY 1
),
wo AS (
    SELECT w.trip_id, COUNT(*) AS n,
           COUNT(*) FILTER (WHERE LOWER(COALESCE(w.wh_order_status, '')) IN ('completed', 'partially_loaded')) AS loaded
    FROM inventory.warehouseorders w JOIN t ON t.trip_id = w.trip_id
    GROUP BY 1
)
SELECT t.trip_id, t.trip_date, t.city, t.trip_type, t.trip_vehicle_id, t.trip_status, t.driver_name,
       COALESCE(so.n, 0), COALESCE(so.qty, 0), COALESCE(so.completed, 0), COALESCE(so.delivered, 0),
       so.first_booked, so.last_booked, COALESCE(so.brands, 0), COALESCE(so.stores, 0),
       COALESCE(po.n, 0), COALESCE(po.qty, 0), COALESCE(wo.n, 0), COALESCE(wo.loaded, 0), t.vehicle_name, t.regn_no,
       t.warehouse_id, t.warehouse_name
FROM t
LEFT JOIN so ON so.trip_id = t.trip_id
LEFT JOIN po ON po.trip_id = t.trip_id
LEFT JOIN wo ON wo.trip_id = t.trip_id
ORDER BY t.trip_date DESC NULLS LAST, t.trip_id DESC
LIMIT 1000
'''


def _state(so_n, completed, delivered, po_n, wo_loaded, trip_status_id=None):
    if so_n == 0 and po_n == 0:
        return 'Empty'
    if trip_status_id is not None:
        if trip_status_id == statuses.LOADED_OUT and completed + delivered > 0:
            return 'On route'
        return statuses.label('trip', trip_status_id)
    if so_n and completed == so_n:
        return 'Completed'
    if so_n and completed + delivered == so_n:
        return 'Delivered'
    if completed + delivered > 0:
        return 'On route'
    if wo_loaded > 0:
        return 'Loaded'
    return 'Planned'


def _attention(trip_date, city, so_n, po_n, wo_n, first_booked, last_booked):
    flags = []
    today = date.today()
    d = trip_date.date() if trip_date else None
    if not d:
        flags.append('No trip date')
    else:
        if d > today + timedelta(days=FAR_FUTURE_DAYS):
            flags.append(f'Dated {d.isoformat()}, far in the future')
        if first_booked and last_booked:
            if d > last_booked.date() + timedelta(days=DATE_GAP_DAYS) or d < first_booked.date() - timedelta(days=DATE_GAP_DAYS):
                flags.append(f"Trip date is far from its orders' booking dates ({first_booked.date().isoformat()})")
    if so_n == 0 and po_n == 0:
        flags.append('No orders on it' + (f' but {wo_n} warehouse order(s)' if wo_n else ''))
    if not city:
        flags.append('No city')
    return flags


@trips_bp.route('', methods=['GET'])
@jwt_required()
def list_trips():
    a = request.args
    search = (a.get('search') or '').strip()
    params, where = {}, []
    if search:
        # A search ignores every filter (dates, city, state), so any trip can be found: by trip
        # number, vehicle, driver or city, or by anything on its orders (order or invoice number,
        # store, brand, locality).
        params.update(like=f'%{search}%', tid=int(search) if search.isdigit() else -1)
        where.append(_SEARCH_MATCH)
    else:
        try:
            start = datetime.strptime(a.get('start_date') or (date.today() - timedelta(days=7)).isoformat(), '%Y-%m-%d').date()
            end = datetime.strptime(a.get('end_date') or (date.today() + timedelta(days=7)).isoformat(), '%Y-%m-%d').date()
        except ValueError:
            return jsonify({'isSuccess': False, 'message': 'Dates must be YYYY-MM-DD'}), 400
        where.append('t.trip_date >= :start AND t.trip_date < :end_excl')
        params.update(start=start, end_excl=end + timedelta(days=1))
    wh = operating_warehouses.arg(a)
    if not search and wh:
        where.append('t.warehouse_id = :wh')
        params['wh'] = wh
    elif not search and a.get('city') and a.get('city') != 'All':
        where.append("COALESCE(wc.city_name, NULLIF(t.trip_city, ''), v.city) = :city")
        params['city'] = a['city']
    try:
        rows = db.session.execute(text(_LIST_SQL.format(where=' AND '.join(where) or 'TRUE')), params).fetchall()
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': f'Could not load trips: {e}'}), 500

    trips = []
    for r in rows:
        (trip_id, tdate, city, ttype, vehicle, tstatus, driver, so_n, so_qty, completed, delivered,
         first_b, last_b, brands, stores, po_n, po_qty, wo_n, wo_loaded, vehicle_name, regn_no, wh_id, wh_name) = r
        state = _state(so_n, completed, delivered, po_n, wo_loaded, tstatus)
        flags = _attention(tdate, city, so_n, po_n, wo_n, first_b, last_b)
        trips.append({
            'trip_id': trip_id, 'trip_date': tdate.isoformat() if tdate else None, 'city': city,
            'warehouse_id': wh_id, 'warehouse_name': wh_name,
            'trip_type': ttype, 'vehicle_id': vehicle, 'vehicle_name': vehicle_name, 'regn_no': regn_no,
            'status_id': tstatus, 'driver': driver,
            'state': state, 'secondary_orders': so_n, 'secondary_qty': int(so_qty), 'completed': completed,
            'delivered': delivered, 'brands': brands, 'stores': stores, 'primary_orders': po_n,
            'primary_qty': int(po_qty), 'warehouse_orders': wo_n, 'warehouse_loaded': wo_loaded,
            'attention': flags,
        })
    if search:
        if trips:
            matched = dict(db.session.execute(text(_MATCH_SQL), {
                'ids': [t['trip_id'] for t in trips], 'like': params['like'], 'tid': params['tid']}).fetchall())
            for t in trips:
                t['matched_on'] = matched.get(t['trip_id'])
        # an exact trip number first
        trips.sort(key=lambda t: t['trip_id'] != params['tid'])
    else:
        if a.get('state') and a.get('state') != 'All':
            trips = [t for t in trips if t['state'] == a['state']]
        if a.get('attention') in ('1', 'true'):
            trips = [t for t in trips if t['attention']]
    return jsonify({'isSuccess': True, 'data': trips, 'count': len(trips)})


@trips_bp.route('/<int:trip_id>', methods=['GET'])
@jwt_required()
def trip_detail(trip_id):
    q = lambda sql, **p: db.session.execute(text(sql), {'t': trip_id, **p}).fetchall()  # noqa: E731
    head = q('''SELECT t.trip_id, t.trip_date, COALESCE(wc.city_name, NULLIF(t.trip_city, ''), v.city), t.trip_type, t.trip_vehicle_id,
                       COALESCE(v.vehicle_name, v.vehiclename), v.vehicletype, v.vehiclecapacity, t.status_id, u.name, u.phone,
                       (SELECT p.regn_no FROM inventory.vehicle_regn_periods p WHERE p.vehicleid = t.trip_vehicle_id AND t.trip_date::date BETWEEN p.from_date AND COALESCE(p.to_date, '9999-12-31') LIMIT 1),
                       t.warehouse_id, tw.warehouse_name
                FROM inventory.trips t
                LEFT JOIN inventory.vehicles v ON v.vehicleid = t.trip_vehicle_id
                LEFT JOIN inventory.appusers u ON u.user_id = t.assigned_driver
                LEFT JOIN inventory.warehouses tw ON tw.warehouse_id = t.warehouse_id
                LEFT JOIN inventory.cities wc ON wc.city_id = tw.warehouse_parent_city_id
                WHERE t.trip_id = :t''')
    if not head:
        return jsonify({'isSuccess': False, 'message': f'Trip {trip_id} not found'}), 404
    h = head[0]
    secondary = [dict(zip(['order_no', 'order_number', 'status', 'booking_date', 'brand', 'store', 'locality',
                           'quantity', 'invoice_id', 'invoice_amount', 'delivered_time'], r)) for r in q('''
        SELECT o.order_no, o.order_number, o.status_id, o.booking_date, b.brand_name, s.store_name,
               COALESCE(NULLIF(s.store_locality, ''), o.order_locality), o.order_qty, o.invoice_id,
               o.invoice_amount, o.delivered_time
        FROM inventory.secondaryorders o
        LEFT JOIN inventory.brands b ON b.brand_id = o.order_brand
        LEFT JOIN inventory.stores s ON s.store_id = o.store_id
        WHERE o.trip_assigned = :t ORDER BY o.order_no''')]
    primary = [dict(zip(['primary_order_id', 'order_number', 'status', 'booking_date', 'brand', 'origin',
                         'destination', 'quantity'], r)) for r in q('''
        SELECT p.primary_order_id, p.order_number, p.primary_order_status, p.primary_order_booking_date, b.brand_name,
               ow.warehouse_name, dw.warehouse_name, p.primary_order_total_qty
        FROM inventory.primaryorders p
        LEFT JOIN inventory.brands b ON b.brand_id = p.primary_order_brand_id
        LEFT JOIN inventory.warehouses ow ON ow.warehouse_id = p.origin_wh_id
        LEFT JOIN inventory.warehouses dw ON dw.warehouse_id = p.destination_wh_id
        WHERE p.trip_assigned = :t ORDER BY p.primary_order_id''')]
    warehouse = [dict(zip(['wh_order_id', 'status', 'movement', 'origin', 'destination', 'planned_qty', 'actual_qty',
                           'planned_date', 'actual_date', 'linked_secondary_order'], r)) for r in q('''
        SELECT w.wh_order_id, w.wh_order_status, w.wh_movement_type, ow.warehouse_name, dw.warehouse_name,
               COALESCE(w.wh_order_total_qty, (SELECT SUM(d.planned_qty) FROM inventory.warehouseorderdetails d WHERE d.wh_order_id = w.wh_order_id)),
               (SELECT SUM(d.actual_qty) FROM inventory.warehouseorderdetails d WHERE d.wh_order_id = w.wh_order_id),
               w.wh_order_planned_date, w.wh_order_actual_date, w.linked_secondary_order_id
        FROM inventory.warehouseorders w
        LEFT JOIN inventory.warehouses ow ON ow.warehouse_id = w.origin_wh_id
        LEFT JOIN inventory.warehouses dw ON dw.warehouse_id = w.destination_wh_id
        WHERE w.trip_id = :t ORDER BY w.wh_order_id''')]
    route = [dict(zip(['sequence', 'store', 'invoice_id', 'status'], r)) for r in q('''
        SELECT a.delivery_sequence, s.store_name, a.invoice_id, a.assignment_status
        FROM inventory.trip_assignments a LEFT JOIN inventory.stores s ON s.store_id = a.store_id
        WHERE a.trip_id = :t ORDER BY a.delivery_sequence, a.assignment_id''')]

    so_n = len(secondary)
    for o in secondary:
        o['status_id'] = o['status']
        o['status'] = statuses.label('secondary', o['status_id'], 'Accepted')
    completed = sum(1 for o in secondary if o['status_id'] == statuses.COMPLETED)
    delivered = sum(1 for o in secondary if o['status_id'] == statuses.DELIVERED)
    loaded = sum(1 for w in warehouse if (w['status'] or '').lower() in ('completed', 'partially_loaded'))
    booked = [o['booking_date'] for o in secondary if o['booking_date']]
    state = _state(so_n, completed, delivered, len(primary), loaded, h[8])
    flags = _attention(h[1], h[2], so_n, len(primary), len(warehouse), min(booked) if booked else None,
                       max(booked) if booked else None)

    def iso(v):
        return v.isoformat() if hasattr(v, 'isoformat') else v

    # what the brands are charged for this trip's drops (Contract Management pricing)
    charge_total = None
    try:
        from services import order_charges
        charges = order_charges.charges_for([o['order_no'] for o in secondary])
        for o in secondary:
            o['charge'] = charges.get(o['order_no'])
        charge_total = order_charges.trip_totals([trip_id]).get(trip_id)
    except Exception as e:
        db.session.rollback()
        print(f"⚠️ Could not price trip {trip_id}: {e}")

    for coll in (secondary, primary, warehouse):
        for row in coll:
            for k, v in row.items():
                if k != 'charge':
                    row[k] = float(v) if v is not None and type(v).__name__ == 'Decimal' else iso(v)
    return jsonify({'isSuccess': True, 'data': {
        'trip_id': h[0], 'trip_date': iso(h[1]), 'city': h[2], 'trip_type': h[3], 'vehicle_id': h[4],
        'vehicle_name': h[5], 'vehicle_type': h[6], 'vehicle_capacity': h[7], 'status_id': h[8], 'regn_no': h[11],
        'warehouse_id': h[12], 'warehouse_name': h[13],
        'can_complete': h[8] not in (statuses.COMPLETED, statuses.CANCELLED) and so_n > 0
                        and all((o['status_id'] or 0) >= statuses.DELIVERED for o in secondary
                                if o['status_id'] != statuses.CANCELLED),
        'driver': h[9], 'driver_phone': h[10], 'state': state, 'attention': flags,
        'secondary_orders': secondary, 'primary_orders': primary, 'warehouse_orders': warehouse, 'route': route,
        'totals': {'secondary_qty': sum(int(o['quantity'] or 0) for o in secondary),
                   'primary_qty': sum(int(o['quantity'] or 0) for o in primary),
                   'charges': charge_total},
    }})


@trips_bp.route('/<int:trip_id>/complete', methods=['POST'])
@jwt_required()
def complete_trip(trip_id):
    """A user closes the trip (vehicle back): every order must be delivered; its Delivered
    orders become Completed and the trip Completed."""
    try:
        trip = db.session.execute(text('SELECT trip_id, status_id FROM inventory.trips WHERE trip_id = :t'),
                                  {'t': trip_id}).fetchone()
        if not trip:
            return jsonify({'isSuccess': False, 'message': f'Trip {trip_id} not found'}), 404
        if trip.status_id in (statuses.COMPLETED, statuses.CANCELLED):
            return jsonify({'isSuccess': False,
                            'message': f'Trip {trip_id} is already {statuses.label("trip", trip.status_id)}.'}), 400
        orders = db.session.execute(text("""
            SELECT order_number, status_id FROM inventory.secondaryorders
            WHERE trip_assigned = :t AND COALESCE(status_id, 0) <> :c ORDER BY order_no"""),
            {'t': trip_id, 'c': statuses.CANCELLED}).fetchall()
        if not orders:
            return jsonify({'isSuccess': False, 'message': f'Trip {trip_id} has no orders to complete.'}), 400
        pending = [o.order_number for o in orders if (o.status_id or 0) < statuses.DELIVERED]
        if pending:
            return jsonify({'isSuccess': False,
                            'message': f'{len(pending)} order(s) on trip {trip_id} are not delivered yet: '
                                       + ', '.join(pending[:10]) + (' ...' if len(pending) > 10 else '')}), 400
        db.session.execute(text("""
            UPDATE inventory.secondaryorders SET status_id = :done, order_status = :txt
            WHERE trip_assigned = :t AND status_id = :delivered"""),
            {'done': statuses.COMPLETED, 'txt': statuses.live_text('secondary', statuses.COMPLETED),
             't': trip_id, 'delivered': statuses.DELIVERED})
        db.session.execute(text('UPDATE inventory.trips SET status_id = :s WHERE trip_id = :t'),
                           {'s': statuses.COMPLETED, 't': trip_id})
        from services import billing   # the trip's billing transactions follow it (never blocks the completion)
        billing.safe(billing.capture_distribution_trip, trip_id, user_label(get_jwt_identity()))
        db.session.commit()
        print(f"Trip {trip_id} completed by {user_label(get_jwt_identity())}")
        return jsonify({'isSuccess': True, 'message': f'Trip {trip_id} completed',
                        'data': {'trip_id': trip_id, 'status_id': statuses.COMPLETED}})
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': f'Could not complete trip: {e}'}), 500
