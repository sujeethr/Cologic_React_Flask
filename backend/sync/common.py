"""Shared by the syncs (temporary migration scaffolding, see sync/__init__.py)."""
from datetime import date

from services.colo_trips import TRIP_DERIVED as _TRIP_DERIVED, refresh_stops

SYNC_START = date(2026, 12, 1)       # live's orders and the sheet's trips are read from this date on


def check_sync_date(d):
    """Catch-up / Replay never go before SYNC_START."""
    if d is not None and d < SYNC_START:
        raise ValueError(f'Syncs start on {SYNC_START:%d %b %Y}: choose that date or later')


def after_orders(cur, d_from=None):
    """After live's orders came in (Catch-up / Replay): CoLo-planned distribution trips from d_from that nothing points at any
    more go (the sync has just reset the practice on them), the rest follow their orders (drops, status, per-customer usage).
    Live's own trips are not loaded (2026-12-22): orders keep live's trip number only as a reference."""
    out = {}
    if d_from is not None:
        cur.execute("""DELETE FROM inventory.colo_trips t
                        WHERE t.kind = 'distribution' AND t.source = 'colo' AND t.trip_date >= %(d)s
                          AND NOT EXISTS (SELECT 1 FROM inventory.secondaryorders o WHERE o.trip_assigned = t.trip_id)
                          AND NOT EXISTS (SELECT 1 FROM inventory.primaryorders o WHERE o.trip_assigned = t.trip_id)
                          AND NOT EXISTS (SELECT 1 FROM inventory.warehouseorders w WHERE w.trip_id = t.trip_id)""",
                    {'d': d_from})
        out['CoLo distribution trips removed (nothing on them)'] = cur.rowcount
    out['statuses'] = refresh_from_text(cur)
    out['drops refreshed'] = refresh_stops(cur)
    from services import usage
    out['distribution usage rebuilt'] = usage.build_distribution_trips(cur, SYNC_START, 'sync')['usage rows']
    return out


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
        UPDATE inventory.colo_trips t SET status_id = d.derived
        FROM d
        WHERE d.trip_id = t.trip_id
          AND (t.status_id IS NULL OR (t.status_id NOT IN (60, 90) AND d.derived > t.status_id))
    """)
    out['trip'] = {'updated': cur.rowcount}
    return out
