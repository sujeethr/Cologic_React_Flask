"""Numeric statuses (inventory.status_codes) — the app works on status_id, never on status text.

    Secondary order: 10 Uploaded → 20 Accepted → 30 Planned → 40 Loaded out → 50 Delivered → 60 Completed
                     (90 Cancelled)
    Primary order:   10 Uploaded → 20 Accepted → 60 Completed (90 Cancelled)
    Trip:            30 Planned → 40 Loaded out → 50 Delivered (all orders delivered) → 60 Completed
                     (only when a user completes it) (90 Cancelled)

Rules compare numbers: `status_id >= DELIVERED` = delivered or later; use is_cancelled() /
category for cancelled, which is not "after" Completed.

When the app changes a status it writes status_id AND the live text column (the status's
live_text) so reports and live-compatible code keep working. Syncs copy live's text only;
sync/common.refresh_from_text() then sets status_id from the text, keeping a finer local status (e.g.
Loaded out, whose text is still 'Planned') when the text still matches it.
"""
from sqlalchemy import text

# --- secondary orders
UPLOADED, ACCEPTED, PLANNED, LOADED_OUT, DELIVERED, COMPLETED, CANCELLED = 10, 20, 30, 40, 50, 60, 90

CODES = {
    'secondary': {10: ('Uploaded', 'Accepted'), 20: ('Accepted', 'Accepted'), 30: ('Planned', 'Planned'),
                  40: ('Loaded out', 'Planned'), 50: ('Delivered', 'Delivered'), 60: ('Completed', 'Completed'),
                  90: ('Cancelled', 'Cancelled')},
    'primary': {10: ('Uploaded', 'Accepted'), 20: ('Accepted', 'Accepted'), 60: ('Completed', 'Completed'),
                90: ('Cancelled', 'Cancelled')},
    'trip': {30: ('Planned', None), 40: ('Loaded out', None), 50: ('Delivered', None), 60: ('Completed', None),
             90: ('Cancelled', None)},
}
TEXT_TO_ID = {
    'secondary': {'accepted': 20, 'pending': 20, 'planned': 30, 'in progress': 30, 'delivered': 50,
                  'completed': 60, 'closed': 60, 'cancelled': 90},
    'primary': {'accepted': 20, 'pending': 20, 'completed': 60, 'closed': 60, 'cancelled': 90},
}

# Orders that still need delivering (open work for planning / trips)
PLANNABLE = (ACCEPTED,)                     # can be put on a trip
ON_TRIP_OPEN = (PLANNED, LOADED_OUT)        # on a trip, not delivered yet


def label(entity, status_id, fallback=None):
    c = CODES[entity].get(status_id)
    return c[0] if c else (fallback or (str(status_id) if status_id is not None else None))


def live_text(entity, status_id):
    c = CODES[entity].get(status_id)
    return c[1] if c else None


def from_text(entity, value, default=None):
    if value is None or str(value).strip() == '':
        return default
    return TEXT_TO_ID[entity].get(str(value).strip().lower(), default)


def id_for_label(entity, value):
    """Status filter from a screen: accepts a label ('Loaded out'), a code or a number."""
    if value in (None, '', 'All'):
        return None
    s = str(value).strip()
    if s.isdigit():
        return int(s)
    for sid, (lbl, _t) in CODES[entity].items():
        if lbl.lower() == s.lower() or lbl.lower().replace(' ', '_') == s.lower():
            return sid
    return from_text(entity, s)


def is_cancelled(status_id):
    return status_id == CANCELLED


def options(entity):
    return [{'status_id': sid, 'label': lbl} for sid, (lbl, _t) in sorted(CODES[entity].items())]


# --- writing statuses from the app (SQLAlchemy objects) -------------------------------------
def set_secondary(order, status_id):
    order.status_id = status_id
    order.order_status = live_text('secondary', status_id)


def set_primary(order, status_id):
    order.status_id = status_id
    order.primary_order_status = live_text('primary', status_id)


def current_secondary(order):
    """status_id of an order object, falling back to its text (rows a sync has not refreshed yet)."""
    if getattr(order, 'status_id', None) is not None:
        return order.status_id
    return from_text('secondary', order.order_status, ACCEPTED)


def current_primary(order):
    if getattr(order, 'status_id', None) is not None:
        return order.status_id
    return from_text('primary', order.primary_order_status, ACCEPTED)


from services.colo_trips import TRIP_DERIVED as _TRIP_DERIVED   # the one trips table (040)


def usage_for_trip(session, trip_id):
    """Rebuild the trip's usage (delivered customers charged per trip, services/distribution_pricing.py) in a savepoint:
    pricing never blocks operations."""
    from services import usage
    from services.colo_trips import cursor_of
    try:
        with session.begin_nested():
            usage.build_for_trip(cursor_of(session), trip_id, 'trip status')
    except Exception as e:                                       # noqa: BLE001
        print(f'usage for trip {trip_id} not rebuilt: {e}')


def sync_trip(session, trip_id):
    """Move a trip forward from its orders (Planned → Loaded out → Delivered). Never completes
    it (a user does that) and never moves it back past a user's Completed / Cancelled."""
    if not trip_id:
        return None
    row = session.execute(text(_TRIP_DERIVED + " WHERE t.trip_id = :t GROUP BY t.trip_id, t.status_id"),
                          {'t': trip_id}).fetchone()
    if not row:
        return None
    current, derived = row.status_id, min(row.derived, DELIVERED)
    if current in (COMPLETED, CANCELLED):
        return current
    new = derived if current is None else max(current, derived)
    if new != current:
        session.execute(text("UPDATE inventory.colo_trips SET status_id = :s WHERE trip_id = :t"), {'s': new, 't': trip_id})
    usage_for_trip(session, trip_id)          # a customer is charged once all its orders on the trip are delivered
    return new
