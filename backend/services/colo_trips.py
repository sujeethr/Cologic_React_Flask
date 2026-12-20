"""One trips table for every trip (migration 040, docs/schema_map.md).

inventory.colo_trips holds distribution trips (orders from the live system), intra- and inter-city black-box trips, whatever
their source: live (copied from live's trips after every sync), colo (planned in CoLo), excel (imported trip sheets).
A live trip keeps live's id; CoLo / Excel trips are numbered from 1,000,001, so the order tables
(secondaryorders / primaryorders.trip_assigned, warehouseorders.trip_id) point at colo_trips for every trip.
inventory.trips is only live's copy: nothing in CoLo writes it.

Functions take a DB-API cursor (psycopg2), so the syncs and the API (``cursor_of(session)``) share them.
"""
from datetime import date

SYNC_START = date(2026, 12, 1)       # transactions booked in live are read from this date on (orders, trips)
COLO_ID_START = 1000001              # CoLo / Excel trip ids; below this = live's ids


def cursor_of(session):
    """A DB-API cursor inside the SQLAlchemy session's transaction."""
    return session.connection().connection.cursor()


def next_trip_id(cur):
    cur.execute("SELECT nextval('inventory.colo_trips_trip_id_seq')")
    return cur.fetchone()[0]


def check_sync_date(d):
    """Catch-up / Replay never go before SYNC_START."""
    if d is not None and d < SYNC_START:
        raise ValueError(f'Syncs start on {SYNC_START:%d %b %Y}: choose that date or later')


# ---------------------------------------------------------------- drops of distribution trips
def refresh_stops(cur, trip_ids=None):
    """Drops of distribution trips follow their orders: one stop per secondary order on the trip (the store), one per
    primary order (pickup at its origin warehouse's location). Stops entered by hand (no order) are kept.
    trip_ids None = every distribution trip."""
    flt, p = ('', {}) if trip_ids is None else (' AND t.trip_id = ANY(%(ids)s)', {'ids': list(trip_ids)})
    if trip_ids is not None and not trip_ids:
        return 0
    cur.execute(f"""DELETE FROM inventory.colo_trip_stops st USING inventory.colo_trips t
                     WHERE st.trip_id = t.trip_id AND t.kind = 'distribution'
                       AND (st.order_no IS NOT NULL OR st.primary_order_id IS NOT NULL){flt}""", p)
    cur.execute(f"""
        INSERT INTO inventory.colo_trip_stops (trip_id, seq, location_id, kind, order_no, primary_order_id, brand_id)
        SELECT x.trip_id,
               COALESCE((SELECT MAX(seq) FROM inventory.colo_trip_stops s WHERE s.trip_id = x.trip_id), 0)
                 + row_number() OVER (PARTITION BY x.trip_id ORDER BY x.k, x.loc NULLS LAST, x.ono, x.pid),
               x.loc, x.kind, x.ono, x.pid, x.brand
          FROM (
            SELECT t.trip_id, 1 AS k, l.store_id AS loc, 'pickup' AS kind, NULL::int AS ono, p.primary_order_id AS pid,
                   CASE WHEN EXISTS (SELECT 1 FROM inventory.parties b WHERE b.party_id = p.primary_order_brand_id)
                        THEN p.primary_order_brand_id END AS brand
              FROM inventory.colo_trips t JOIN inventory.primaryorders p ON p.trip_assigned = t.trip_id
              LEFT JOIN inventory.stores l ON l.warehouse_id = p.origin_wh_id
             WHERE t.kind = 'distribution'{flt}
            UNION ALL
            SELECT t.trip_id, 2, o.store_id, 'drop', o.order_no, NULL,
                   CASE WHEN EXISTS (SELECT 1 FROM inventory.parties b WHERE b.party_id = o.order_brand) THEN o.order_brand END
              FROM inventory.colo_trips t JOIN inventory.secondaryorders o ON o.trip_assigned = t.trip_id
             WHERE t.kind = 'distribution'{flt}) x""", p)
    return cur.rowcount


# ---------------------------------------------------------------- status (from the orders, as before)
TRIP_DERIVED = """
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
    FROM inventory.colo_trips t
    LEFT JOIN inventory.secondaryorders o ON o.trip_assigned = t.trip_id
"""


# ---------------------------------------------------------------- after a sync (ETL11)
def load_live_trips(cur, d_from=None):
    """Live's trips (the local copy, inventory.trips) dated SYNC_START or later come into colo_trips with their own ids.
    Distribution trips dated d_from or later that live no longer has (live's, or planned in CoLo on data the sync has just
    reset) are removed first; Excel / intra / inter trips are never touched. Then the drops follow the orders."""
    out = {}
    if d_from is not None:
        cur.execute("""DELETE FROM inventory.colo_trips t
                        WHERE t.kind = 'distribution' AND t.source IN ('live', 'colo') AND t.trip_date >= %(d)s
                          AND NOT EXISTS (SELECT 1 FROM inventory.trips l WHERE l.trip_id = t.trip_id)
                          AND NOT EXISTS (SELECT 1 FROM inventory.secondaryorders o WHERE o.trip_assigned = t.trip_id)
                          AND NOT EXISTS (SELECT 1 FROM inventory.primaryorders o WHERE o.trip_assigned = t.trip_id)
                          AND NOT EXISTS (SELECT 1 FROM inventory.warehouseorders w WHERE w.trip_id = t.trip_id)""",
                    {'d': d_from})
        out['distribution trips removed (no longer on live, nothing points at them)'] = cur.rowcount
    cur.execute("""
        INSERT INTO inventory.colo_trips (trip_id, trip_date, trip_city, trip_type, trip_vehicle_id, assigned_driver, trip_status,
                                          status_id, warehouse_id, kind, source, synced_at)
        SELECT l.trip_id, l.trip_date, l.trip_city, l.trip_type, l.trip_vehicle_id, l.assigned_driver, l.trip_status,
               l.status_id, l.warehouse_id, 'distribution', 'live', now()
          FROM inventory.trips l
         WHERE (l.trip_date >= %(s)s
                OR EXISTS (SELECT 1 FROM inventory.secondaryorders o WHERE o.trip_assigned = l.trip_id)
                OR EXISTS (SELECT 1 FROM inventory.warehouseorders w WHERE w.trip_id = l.trip_id))
           AND l.trip_id < %(c)s
        ON CONFLICT (trip_id) DO UPDATE SET
               trip_date = EXCLUDED.trip_date, trip_city = EXCLUDED.trip_city, trip_type = EXCLUDED.trip_type,
               trip_vehicle_id = EXCLUDED.trip_vehicle_id, assigned_driver = COALESCE(EXCLUDED.assigned_driver, colo_trips.assigned_driver),
               trip_status = EXCLUDED.trip_status, warehouse_id = COALESCE(colo_trips.warehouse_id, EXCLUDED.warehouse_id),
               status_id = COALESCE(colo_trips.status_id, EXCLUDED.status_id), source = 'live', synced_at = now()
         WHERE colo_trips.source = 'live'
           AND (colo_trips.trip_date, colo_trips.trip_vehicle_id, colo_trips.trip_status, colo_trips.trip_city)
               IS DISTINCT FROM (EXCLUDED.trip_date, EXCLUDED.trip_vehicle_id, EXCLUDED.trip_status, EXCLUDED.trip_city)""",
                {'s': SYNC_START, 'c': COLO_ID_START})
    out['live trips added / updated'] = cur.rowcount
    # status from the orders (a user's Completed / Cancelled stays)
    cur.execute(f"""
        WITH d AS ({TRIP_DERIVED} WHERE t.kind = 'distribution' GROUP BY t.trip_id, t.status_id)
        UPDATE inventory.colo_trips t SET status_id = d.derived FROM d
         WHERE d.trip_id = t.trip_id AND (t.status_id IS NULL OR (t.status_id NOT IN (60, 90) AND d.derived > t.status_id))""")
    out['trip statuses moved on'] = cur.rowcount
    out['drops refreshed'] = refresh_stops(cur)
    from services import trip_import
    out['Excel trips flagged as possible duplicates'] = trip_import.flag_duplicates(cur)
    from services import usage                              # sheet usage follows the duplicate flags (044)
    out['sheet usage rebuilt'] = usage.build_sheet_trips(cur, 'sync')['usage rows']
    out['distribution usage rebuilt'] = usage.build_distribution_trips(cur, SYNC_START, 'sync')['usage rows']   # per trip (v2)
    return out
