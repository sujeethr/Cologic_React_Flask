"""
One trip (inventory.colo_trips): the detail popup the order screens open, Complete trip, and staged plan charges. The list of
all trips was the Trips screen (removed 2026-12-22: transport trips live on the Trip Board, distribution runs on Trip Planning).

GET  /api/v1/trips/<trip_id>
POST /api/v1/trips/<trip_id>/complete
POST /api/v1/trips/plan-charges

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

trips_bp = Blueprint('trips', __name__)

FAR_FUTURE_DAYS = 30      # trip dated more than this far ahead
DATE_GAP_DAYS = 30        # trip date this far from its orders' booking dates

def _state(so_n, completed, delivered, po_n, wo_loaded, trip_status_id=None, kind='distribution'):
    if kind != 'distribution':            # black-box trip: its own status
        return statuses.label('trip', trip_status_id or statuses.PLANNED)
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


def _attention(trip_date, city, so_n, po_n, wo_n, first_booked, last_booked, kind='distribution'):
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
    if so_n == 0 and po_n == 0 and kind == 'distribution':
        flags.append('No orders on it' + (f' but {wo_n} warehouse order(s)' if wo_n else ''))
    if not city:
        flags.append('No city')
    return flags


@trips_bp.route('/<int:trip_id>', methods=['GET'])
@jwt_required()
def trip_detail(trip_id):
    q = lambda sql, **p: db.session.execute(text(sql), {'t': trip_id, **p}).fetchall()  # noqa: E731
    head = q('''SELECT t.trip_id, t.trip_date, COALESCE(wc.city_name, NULLIF(t.trip_city, ''), v.city), t.trip_type, t.trip_vehicle_id,
                       COALESCE(v.vehicle_name, v.vehiclename), v.vehicletype, v.vehiclecapacity, t.status_id, u.name, u.phone,
                       (SELECT p.regn_no FROM inventory.vehicle_regn_periods p WHERE p.vehicleid = t.trip_vehicle_id AND t.trip_date::date BETWEEN p.from_date AND COALESCE(p.to_date, '9999-12-31') LIMIT 1),
                       t.warehouse_id, tw.warehouse_name, t.kind, t.source, t.trip_no, tb.name, COALESCE(vp.name, t.vendor_name),
                       vt.name, t.import_row, t.import_batch, t.sheet_row_id
                FROM inventory.colo_trips t
                LEFT JOIN inventory.vehicles v ON v.vehicleid = t.trip_vehicle_id
                LEFT JOIN inventory.appusers u ON u.user_id = t.assigned_driver
                LEFT JOIN inventory.warehouses tw ON tw.warehouse_id = t.warehouse_id
                LEFT JOIN inventory.cities wc ON wc.city_id = COALESCE(tw.warehouse_parent_city_id, t.city_id)
                LEFT JOIN inventory.parties tb ON tb.party_id = t.brand_id
                LEFT JOIN inventory.parties vp ON vp.party_id = t.vendor_id
                LEFT JOIN inventory.vehicle_types vt ON vt.vehicle_type_id = t.vehicle_type_id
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
    route = []                                          # route plans were dropped (migration 050)

    so_n = len(secondary)
    for o in secondary:
        o['status_id'] = o['status']
        o['status'] = statuses.label('secondary', o['status_id'], 'Accepted')
    completed = sum(1 for o in secondary if o['status_id'] == statuses.COMPLETED)
    delivered = sum(1 for o in secondary if o['status_id'] == statuses.DELIVERED)
    loaded = sum(1 for w in warehouse if (w['status'] or '').lower() in ('completed', 'partially_loaded'))
    booked = [o['booking_date'] for o in secondary if o['booking_date']]
    kind = h[14]
    state = _state(so_n, completed, delivered, len(primary), loaded, h[8], kind)
    flags = _attention(h[1], h[2], so_n, len(primary), len(warehouse), min(booked) if booked else None,
                       max(booked) if booked else None, kind, h[21], h[22])
    stops = [dict(zip(['seq', 'kind', 'place', 'place_as_written', 'order_no', 'brand'], r)) for r in q('''
        SELECT st.seq, st.kind, s.store_name, st.place_text, st.order_no, b.name
        FROM inventory.colo_trip_stops st LEFT JOIN inventory.stores s ON s.store_id = st.location_id
        LEFT JOIN inventory.parties b ON b.party_id = st.brand_id
        WHERE st.trip_id = :t ORDER BY st.seq''')]

    def iso(v):
        return v.isoformat() if hasattr(v, 'isoformat') else v

    charge_total = None   # distribution trips: per trip by the truck's size, one charge per customer (distribution_pricing, v2)
    if kind == 'distribution':
        try:
            from services import distribution_pricing
            from services.colo_trips import cursor_of
            charge_total = distribution_pricing.plain(distribution_pricing.trip_charges(cursor_of(db.session), trip_id))
        except Exception as e:                                   # noqa: BLE001
            db.session.rollback()
            print(f'⚠️ Could not price trip {trip_id}: {e}')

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
        'kind': kind, 'source': h[15], 'trip_no': h[16], 'brand_name': h[17], 'vendor_name': h[18], 'size_name': h[19],
        'import_row': h[20], 'import_batch': h[21], 'sheet_row_id': h[22], 'stops': stops,
        'totals': {'secondary_qty': sum(int(o['quantity'] or 0) for o in secondary),
                   'primary_qty': sum(int(o['quantity'] or 0) for o in primary),
                   'charges': charge_total},
    }})


@trips_bp.route('/plan-charges', methods=['POST'])
@jwt_required()
def plan_charges():
    """Staged trip plan: {"date": "YYYY-MM-DD", "vehicles": {"<vehicle_id>": ["S-11-2026-1", ...]}} -> per vehicle: one charge per
    customer, per trip by the truck's size, as if those orders went on it (services/distribution_pricing.py; nothing saved)."""
    try:
        from services import distribution_pricing
        from services.colo_trips import cursor_of
        data = request.get_json(silent=True) or {}
        on = datetime.strptime(str(data['date'])[:10], '%Y-%m-%d').date() if data.get('date') else date.today()
        cur = cursor_of(db.session)
        out = {v: distribution_pricing.plain(distribution_pricing.plan_charges(cur, v, on, nums))
               for v, nums in (data.get('vehicles') or {}).items() if nums}
        return jsonify({'isSuccess': True, 'data': out})
    except ValueError:
        return jsonify({'isSuccess': False, 'message': 'date must be YYYY-MM-DD'}), 400
    except Exception as e:                                       # noqa: BLE001
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': str(e)}), 500


@trips_bp.route('/<int:trip_id>/complete', methods=['POST'])
@jwt_required()
def complete_trip(trip_id):
    """A user closes the trip (vehicle back): every order must be delivered; its Delivered
    orders become Completed and the trip Completed."""
    try:
        trip = db.session.execute(text('SELECT trip_id, status_id FROM inventory.colo_trips WHERE trip_id = :t'),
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
        db.session.execute(text('UPDATE inventory.colo_trips SET status_id = :s WHERE trip_id = :t'),
                           {'s': statuses.COMPLETED, 't': trip_id})
        statuses.usage_for_trip(db.session, trip_id)
        db.session.commit()
        print(f"Trip {trip_id} completed by {user_label(get_jwt_identity())}")
        return jsonify({'isSuccess': True, 'message': f'Trip {trip_id} completed',
                        'data': {'trip_id': trip_id, 'status_id': statuses.COMPLETED}})
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': f'Could not complete trip: {e}'}), 500
