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
refresh_from_text() then sets status_id from the text, keeping a finer local status (e.g.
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


_TRIP_DERIVED = """
    SELECT t.trip_id, t.status_id,
           CASE WHEN COUNT(o.order_no) FILTER (WHERE o.status_id <> 90) = 0 THEN 30
                WHEN MIN(o.status_id) FILTER (WHERE o.status_id <> 90) >= 60 THEN 60
                WHEN MIN(o.status_id) FILTER (WHERE o.status_id <> 90) >= 50 THEN 50
                WHEN MIN(o.status_id) FILTER (WHERE o.status_id <> 90) >= 40
                  OR MAX(o.status_id) FILTER (WHERE o.status_id <> 90) >= 50
                  OR EXISTS (SELECT 1 FROM inventory.warehouseorders w WHERE w.trip_id = t.trip_id
                             AND LOWER(COALESCE(w.wh_order_status, '')) IN ('completed', 'partially_loaded'))
                THEN 40
                ELSE 30 END AS derived
    FROM inventory.trips t
    LEFT JOIN inventory.secondaryorders o ON o.trip_assigned = t.trip_id
"""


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
        session.execute(text("UPDATE inventory.trips SET status_id = :s WHERE trip_id = :t"), {'s': new, 't': trip_id})
        if new >= LOADED_OUT:   # loaded out -> draft billing transaction(s); delivered -> completed (services/billing.py)
            from services import billing
            billing.safe(billing.capture_distribution_trip, trip_id)
    return new


# --- after a sync (psycopg2 cursor, inside the sync's transaction) --------------------------
def refresh_from_text(cur):
    """Set status_id from live's text where it is missing or no longer matches the text.
    Returns counts and any status text we don't know."""
    out = {}
    for entity, table, col in (('secondary', 'secondaryorders', 'order_status'),
                               ('primary', 'primaryorders', 'primary_order_status')):
        cur.execute(f"""
            UPDATE inventory.{table} o SET status_id = m.status_id
            FROM inventory.status_text_map m
            WHERE m.entity = %(e)s AND m.text_value = LOWER(TRIM(o.{col}))
              AND (o.status_id IS NULL OR NOT EXISTS (
                    SELECT 1 FROM inventory.status_codes c
                    WHERE c.entity = %(e)s AND c.status_id = o.status_id AND LOWER(c.live_text) = m.text_value))
        """, {'e': entity})
        changed = cur.rowcount
        cur.execute(f"""UPDATE inventory.{table} SET status_id = 20
                        WHERE status_id IS NULL AND COALESCE(TRIM({col}), '') = ''""")
        changed += cur.rowcount
        cur.execute(f"""SELECT {col}, COUNT(*) FROM inventory.{table} WHERE status_id IS NULL GROUP BY 1""")
        out[entity] = {'updated': changed, 'unknown_text': {r[0]: r[1] for r in cur.fetchall()}}

    # trips: from their orders; synced trips whose orders are all Completed count as completed
    cur.execute(f"""
        WITH d AS ({_TRIP_DERIVED} GROUP BY t.trip_id, t.status_id)
        UPDATE inventory.trips t SET status_id = d.derived
        FROM d
        WHERE d.trip_id = t.trip_id
          AND (t.status_id IS NULL OR (t.status_id NOT IN (60, 90) AND d.derived > t.status_id))
    """)
    out['trip'] = {'updated': cur.rowcount}
    return out
