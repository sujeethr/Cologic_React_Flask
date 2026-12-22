"""One trips table for every trip (migration 040; CoLo the master of all trips since 050, docs/schema_map.md).

inventory.colo_trips holds distribution trips (vehicle runs with live's orders, planned in CoLo), intra- and inter-city trips,
whatever their source: sheet (the field team's Google Sheet, sync/trip_sheet.py) or colo (planned / booked in CoLo). Ids from
1,000,001. Orders keep live's trip number (secondaryorders / primaryorders.trip_assigned, warehouseorders.trip_id) as a plain
reference; when an order is planned in CoLo they point at the CoLo trip.

Functions take a DB-API cursor (psycopg2), so the syncs and the API (``cursor_of(session)``) share them.
"""
COLO_ID_START = 1000001              # CoLo trip ids (sheet / planned in CoLo); live's trip numbers on orders stay below this


def cursor_of(session):
    """A DB-API cursor inside the SQLAlchemy session's transaction."""
    return session.connection().connection.cursor()


def next_trip_id(cur):
    cur.execute("SELECT nextval('inventory.colo_trips_trip_id_seq')")
    return cur.fetchone()[0]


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
