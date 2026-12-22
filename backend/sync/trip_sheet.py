"""The field team's Google Sheet into the one trips table (inventory.colo_trips, source 'sheet'); CoLo is the master of every
trip and builds them from this sheet (decided 2026-12-22; live's trips are ignored). Temporary sync code (sync/__init__.py).

* The sheet is read through its xlsx export link (TRIP_SHEET_ID in backend/.env; the link must be "anyone with the link").
  Columns are found by their header (AdHoc tab): Date, Brand, Location (city), Inter/Intra, Vehicle, Frozen/Chilled/Ambient,
  From, To, TripCharge (the trip's amount), Trip Status, Supplier, Cost, Extras / Amount pairs, Trip ID, Source, Row_ID.
* One row = one trip, keyed on Row_ID: a new Row_ID adds a trip, a changed row updates its trip, a Row_ID gone from the sheet
  cancels its trip (kept for the record). Unchanged rows are left alone.
* Dates: a value at 10:30 is midnight India time written into a sheet set to US Pacific time; it is read as the next day.
  Dates before SYNC_START are typing slips: read as the same day in December 2026.
* Customers: the sheet's name is mapped to CoLo's own customer (BRAND_ALIASES, then the name before any '(' / '-' note);
  CoLo's customer names never change from the sheet (different bill-to accounts / billing cycles are handled in billing).
  A row whose customer is unknown is held and reported, not loaded.
* Suppliers become vendors (spelling / case merged, VENDOR_ALIASES); places become locations ('warehouse' = the city's main
  Cologic warehouse; else a Cologic / customer warehouse or a location of that name in the city; else a new 'other address'
  location). Anything created carries import_note 'from trip sheet …, check'.
* Amount, cost, extras, status text and the row as written stay in colo_trips.import_row; services/usage.py turns them into usage.
* flag_duplicates(): a sheet trip on the same date + city as a CoLo-planned distribution trip carrying an order of the same
  customer is a possible duplicate (dup_of, dup_status 'open'), decided by the user on the Trips screen; nothing merges by itself.
Functions take a DB-API cursor and never commit.
"""
import hashlib
import json
import os
import re
import urllib.request
from datetime import date, datetime, timedelta

from services.colo_trips import next_trip_id
from sync.common import SYNC_START

BRAND_ALIASES = {        # sheet name (lower case, before any '(' / ' - ' note) -> parties.party_id
    'desifarms': 38, 'desi farms': 38, 'desi farm': 38, 'slappin food': 39, 'slappin foods': 39, 'paul and mike': 49,
    'guttsy': 51, 'navona food solutions private limited': 66, 'navona': 66, 'very berry fruits': 31, 'vega soyafit': 30,
    'dil food': 29, 'tova': 29, 'fitamore': 54, 'apsara': 56, 'prot': 27, 'seaspire': 27, 'sids farm private limited': 58,
    'sids farm': 58, 'ittusa': 47, 'fidelo': 11, 'go zero': 61, 'go zero b2b': 61, 'desifarms mt': 38,
}
VENDOR_ALIASES = {       # merged key -> vendor name to use (keys: lower case letters only)
    'cologic': 'Cologic (own)', 'cologicdedicatedvehicle': 'Cologic (own)', 'pleaser': 'Pleasure', 'pleasure': 'Pleasure',
    'glacias': 'Glacias Transport', 'glaciastransport': 'Glacias Transport', 'galacis': 'Glacias Transport',
    'anto': 'Anto Bhai', 'antobhai': 'Anto Bhai', 'poter': 'Porter', 'cologicpoter': 'Porter', 'rnr': 'RNR',
    'rknitin': 'RK - Nitin',
}
TEMP = {'frozen': 'TF', 'chilled': 'TC', 'ambient': 'TA'}
VEHICLE = {'tata ace': 'ACE', 'ace': 'ACE'}           # else '8FT', '14FT' … as written (vehicle_types.code)
CITY_WORDS = {'bangalore': 'bengaluru', 'banglore': 'bengaluru', 'blr': 'bengaluru', 'bengaluru': 'bengaluru',
              'hyd': 'hyderabad', 'hyderabad': 'hyderabad', 'mumbai': 'mumbai', 'pune': 'pune', 'delhi': 'delhi',
              'ahmedabad': 'ahmedabad'}
STATUS = [(r'cancel|reject', 90), (r'transit|halting|point done', 40), (r'complet', 60)]


def _key(s):
    return re.sub(r'[^a-z]', '', str(s or '').lower())


def _norm(s):
    return re.sub(r'\s+', ' ', str(s or '').strip())


CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'cache', 'trip_sheet')
NEEDED = ['Date', 'Brand', 'Location', 'Inter/Intra', 'Vehicle', 'Frozen/Chilled/Ambient', 'From', 'To', 'Trip Status',
          'Supplier', 'Cost', 'Row_ID']


def fetch(sheet_id=None):
    """Download the Google Sheet (xlsx export) into backend/cache/trip_sheet/ -> the file's path."""
    sheet_id = sheet_id or os.getenv('TRIP_SHEET_ID')
    if not sheet_id:
        raise ValueError('Set TRIP_SHEET_ID in backend/.env (the id in the sheet\'s link) or pass --sheet-id')
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, f'trip_sheet_{datetime.now():%Y%m%d_%H%M%S}.xlsx')
    url = f'https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=xlsx'
    with urllib.request.urlopen(url, timeout=60) as r:
        if 'spreadsheetml' not in (r.headers.get('Content-Type') or ''):
            raise ValueError('The sheet did not come back as a spreadsheet: is its link shared as "anyone with the link"?')
        data = r.read()
    with open(path, 'wb') as f:
        f.write(data)
    return path


def _sheet_date(v):
    """A sheet date: 10:30 = midnight India time in a sheet set to US Pacific time (read as the next day)."""
    if isinstance(v, datetime):
        return (v + timedelta(hours=13, minutes=30)).date() if (v.hour, v.minute) == (10, 30) else v.date()
    return v if isinstance(v, date) else None


def read_sheet(path, tab='AdHoc'):
    """The tab's rows (columns by header) -> list of dicts; raises when a needed column is missing."""
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    if tab not in wb.sheetnames:
        raise ValueError(f'tab {tab!r} not found (tabs: {", ".join(wb.sheetnames)})')
    it = wb[tab].iter_rows(values_only=True)
    hdr = [_norm(h) for h in next(it)]
    col = {}
    for i, h in enumerate(hdr):
        col.setdefault(h, i)
    amount = 'TripCharge' if 'TripCharge' in col else 'Amount'
    missing = [h for h in NEEDED + [amount] if h not in col]
    if missing:
        raise ValueError(f'columns not found in {tab}: {", ".join(missing)}')
    pairs = [(i, i + 1 if i + 1 < len(hdr) and hdr[i + 1] == 'Amount' else None) for i, h in enumerate(hdr) if h.startswith('Extras')]
    out = []
    for n, r in enumerate(it, 2):
        r = list(r) + [None] * (len(hdr) - len(r))
        g = lambda h: r[col[h]] if h in col else None
        if not any(g(h) not in (None, '') for h in NEEDED[:-1]):
            continue
        extras = [{'name': _norm(r[a]), 'amount': r[b] if b is not None else None} for a, b in pairs
                  if r[a] not in (None, '') or (b is not None and r[b] not in (None, ''))]
        out.append({'row': n, 'row_id': _norm(g('Row_ID')) or None, 'sheet_source': _norm(g('Source')) or None,
                    'sheet_trip_id': _norm(g('Trip ID')) or None, 'date': _sheet_date(g('Date')), 'date_written': g('Date'),
                    'brand': _norm(g('Brand')), 'city': _norm(g('Location')), 'type': _norm(g('Inter/Intra')),
                    'vehicle': _norm(g('Vehicle')), 'temperature': _norm(g('Frozen/Chilled/Ambient')), 'from': _norm(g('From')),
                    'to': _norm(g('To')), 'amount': g(amount), 'status': _norm(g('Trip Status')), 'supplier': _norm(g('Supplier')),
                    'cost': g('Cost'), 'extras': extras})
    return out


def _fingerprint(r):
    """What the row says (not where it sits): a change here updates the trip."""
    keep = {k: (v.isoformat() if hasattr(v, 'isoformat') else v) for k, v in r.items() if k not in ('row', 'date_written')}
    return hashlib.sha1(json.dumps(keep, sort_keys=True, default=str).encode()).hexdigest()[:16]


class _Ctx:
    def __init__(self, cur, batch):
        self.cur, self.batch, self.note = cur, batch, f'from trip sheet {batch}, check'
        cur.execute("SELECT city_id, lower(city_name) FROM inventory.cities")
        self.cities = {n: i for i, n in cur.fetchall()}
        cur.execute("SELECT vehicle_type_id, upper(code) FROM inventory.vehicle_types")
        self.vtypes = {c: i for i, c in cur.fetchall()}
        cur.execute("SELECT party_id, lower(name) FROM inventory.parties WHERE party_type IN ('customer', 'both') AND active")
        self.customers = {n: i for i, n in cur.fetchall()}
        cur.execute("SELECT party_id, name FROM inventory.parties WHERE party_type IN ('vendor', 'both')")
        self.vendors = {_key(n): i for i, n in cur.fetchall()}
        self.created = {'vendors': [], 'locations': []}

    def brand(self, name):
        low = re.sub(r'\s+', ' ', name.lower()).strip()
        base = re.split(r'\s*[(-]', low)[0].strip()
        for k in (low, re.sub(r'\s*-\s*', ' ', low), base):
            if k in BRAND_ALIASES:
                return BRAND_ALIASES[k]
            if k in self.customers:
                return self.customers[k]
        return None

    def vendor(self, name):
        if not name:
            return None, None
        k = _key(name)
        label = VENDOR_ALIASES.get(k) or (name if name not in (name.lower(), name.upper()) else name.title())
        vk = _key(label)
        if vk in self.vendors:
            return self.vendors[vk], label
        c = self.cur
        c.execute("SELECT pg_advisory_xact_lock(hashtext('inventory.parties.vendor_id'))")
        c.execute("SELECT MAX(substring(code FROM 2)::int) FROM inventory.parties WHERE code ~ '^V[0-9]+$' AND code <> 'V999'")
        last = c.fetchone()[0] or 0
        c.execute("SELECT GREATEST(100000, COALESCE(MAX(party_id), 100000)) + 1 FROM inventory.parties WHERE party_id > 100000")
        pid = c.fetchone()[0]
        kind = 'transporter' if re.search(r'transport|enterprise|logistic|freez|porter|train', label, re.I) else 'individual'
        c.execute("""INSERT INTO inventory.parties (party_id, party_type, code, name, vendor_kind, gst_registered, active,
                                                    colo_created, import_note)
                     VALUES (%s, 'vendor', %s, %s, %s, false, true, true, %s)""", (pid, f'V{last + 1:03d}', label, kind, self.note))
        self.vendors[vk] = pid
        self.created['vendors'].append(f'V{last + 1:03d} {label}')
        return pid, label

    def main_warehouse_location(self, city_id):
        self.cur.execute("""
            SELECT s.store_id FROM inventory.warehouses w JOIN inventory.stores s ON s.warehouse_id = w.warehouse_id
             WHERE w.wh_type = 'own' AND COALESCE(w.active, true) AND w.warehouse_parent_city_id = %(c)s
             ORDER BY (SELECT count(*) FROM inventory.secondaryorders o WHERE o.origin_warehouse_id = w.warehouse_id) DESC,
                      w.warehouse_id LIMIT 1""", {'c': city_id})
        r = self.cur.fetchone()
        return r[0] if r else None

    def location(self, text, city_id):
        if not text:
            return None
        if text.lower() == 'warehouse':
            loc = self.main_warehouse_location(city_id)
            if loc:
                return loc
        c = self.cur
        c.execute("""SELECT store_id FROM inventory.stores
                      WHERE location_type_id IN (1, 2, 4) AND city_id IS NOT DISTINCT FROM %(c)s
                        AND regexp_replace(lower(store_name), '[^a-z0-9]', '', 'g') = %(k)s
                      ORDER BY location_type_id, store_id LIMIT 1""", {'c': city_id, 'k': re.sub(r'[^a-z0-9]', '', text.lower())})
        r = c.fetchone()
        if r:
            return r[0]
        c.execute("LOCK TABLE inventory.stores IN SHARE ROW EXCLUSIVE MODE")
        c.execute("SELECT COALESCE(MAX(store_id), 0) + 1 FROM inventory.stores")
        sid = c.fetchone()[0]
        c.execute("""INSERT INTO inventory.stores (store_id, store_name, city_id, location_type_id, active, colo_created, import_note)
                     VALUES (%s, %s, %s, 4, true, true, %s)""", (sid, text, city_id, self.note))
        self.created['locations'].append(text)
        return sid


def _trip_date(d):
    if d is None:
        return None, None
    if d < SYNC_START:                                    # typing slip: same day in December 2026
        return date(SYNC_START.year, SYNC_START.month, d.day), d.isoformat()
    return d, None


def _status(text):
    for pat, sid in STATUS:
        if re.search(pat, text or '', re.I):
            return sid
    return 30                                             # blank / not recognised: Planned


def _values(ctx, r):
    """A sheet row -> (trip column values, why held)."""
    why = []
    d, slip = _trip_date(r['date'])
    brand = ctx.brand(r['brand']) if r['brand'] else None
    city = ctx.cities.get(r['city'].lower())
    kind = 'inter' if 'inter' in r['type'].lower() else 'intra' if 'intra' in r['type'].lower() else None
    vt = ctx.vtypes.get(VEHICLE.get(r['vehicle'].lower(), r['vehicle'].upper().replace(' ', ''))) if r['vehicle'] else None
    if not r['row_id']: why.append('no Row_ID')
    if not d: why.append('no date')
    if not brand: why.append(f"customer {r['brand'] or '(blank)'!r} not found")
    if not city: why.append(f"city {r['city']!r} not found")
    if not kind: why.append(f"Inter/Intra {r['type']!r} not understood")
    if r['vehicle'] and not vt: why.append(f"vehicle {r['vehicle']!r} not a vehicle type")
    if why:
        return None, '; '.join(why), slip
    vendor_id, vendor_label = ctx.vendor(r['supplier'])
    to_city = city                  # an inter-city trip ends in another city: a destination naming a city goes there
    if kind == 'inter':
        w = CITY_WORDS.get(re.sub(r'[^a-z]', '', r['to'].lower()))
        to_city = ctx.cities.get(w) if w else None
    frm, to = ctx.location(r['from'], city), ctx.location(r['to'], to_city)
    ctx.cur.execute("SELECT warehouse_id FROM inventory.stores WHERE store_id = %s AND location_type_id = 1", (frm,))
    wh = (ctx.cur.fetchone() or [None])[0]
    row = {k: (v.isoformat() if hasattr(v, 'isoformat') else v) for k, v in r.items()}
    row.update(fingerprint=_fingerprint(r), status_text=r['status'])
    return {'kind': kind, 'd': d, 'city': r['city'], 'cid': city, 'wh': wh, 'b': brand, 'f': frm, 't': to, 'vt': vt,
            'temp': TEMP.get(r['temperature'].lower()), 'v': vendor_id, 'vn': vendor_label or r['supplier'] or None,
            'st': _status(r['status']), 'row': json.dumps(row, default=str), 'rid': r['row_id'], 'src': r['sheet_source'],
            'batch': ctx.batch, 'from_txt': r['from'], 'to_txt': r['to']}, None, slip


def _stops(cur, tid, v):
    cur.execute("DELETE FROM inventory.colo_trip_stops WHERE trip_id = %s", (tid,))
    for seq, (loc, k, txt) in enumerate([(v['f'], 'pickup', v['from_txt']), (v['t'], 'drop', v['to_txt'])], 1):
        cur.execute("""INSERT INTO inventory.colo_trip_stops (trip_id, seq, location_id, kind, brand_id, place_text)
                       VALUES (%s, %s, %s, %s, %s, %s)""", (tid, seq, loc, k, v['b'], txt))


def sync_rows(cur, rows, batch):
    """Bring the sheet's rows into colo_trips (keyed on Row_ID). Returns a report: added, updated, unchanged, cancelled (gone
    from the sheet), held (with reasons), dates corrected, created vendors / locations, duplicates flagged, usage."""
    ctx = _Ctx(cur, batch)
    cur.execute("""SELECT sheet_row_id, trip_id, import_row->>'fingerprint', status_id,
                           COALESCE((import_row->>'removed_from_sheet')::boolean, false)
                      FROM inventory.colo_trips WHERE source = 'sheet' AND sheet_row_id IS NOT NULL""")
    have = {r[0]: (r[1], r[2], r[3], r[4]) for r in cur.fetchall()}
    report = {'rows read': len(rows), 'added': 0, 'updated': 0, 'unchanged': 0, 'cancelled (gone from the sheet)': 0,
              'held': [], 'dates corrected': [], 'touched': []}
    seen = set()
    for r in rows:
        if r['row_id'] in seen:
            report['held'].append({'row': r['row'], 'why': f"Row_ID {r['row_id']} appears twice"})
            continue
        seen.add(r['row_id'])
        old = have.get(r['row_id'])
        if old and old[1] == _fingerprint(r) and not old[3]:      # same row, not back after leaving the sheet
            report['unchanged'] += 1
            continue
        v, why, slip = _values(ctx, r)
        if why:
            report['held'].append({'row': r['row'], 'brand': r['brand'], 'date': str(r['date']), 'why': why})
            continue
        if slip:
            report['dates corrected'].append({'row': r['row'], 'written': slip, 'read as': v['d'].isoformat()})
        if old:
            tid = old[0]
            cur.execute("""UPDATE inventory.colo_trips SET kind = %(kind)s, trip_date = %(d)s, trip_city = %(city)s, city_id = %(cid)s,
                                  warehouse_id = %(wh)s, brand_id = %(b)s, service = %(kind)s, from_location_id = %(f)s,
                                  to_location_id = %(t)s, vehicle_type_id = %(vt)s, temperature = %(temp)s, vendor_id = %(v)s,
                                  vendor_name = %(vn)s, status_id = %(st)s, import_row = %(row)s, sheet_source = %(src)s,
                                  import_batch = %(batch)s, updated_at = now()
                            WHERE trip_id = %(id)s""", dict(v, id=tid))
            report['updated'] += 1
        else:
            tid = next_trip_id(cur)
            cur.execute("""
                INSERT INTO inventory.colo_trips (trip_id, trip_no, kind, source, trip_date, trip_city, city_id, warehouse_id, brand_id,
                                                  service, from_location_id, to_location_id, vehicle_type_id, temperature, vendor_id,
                                                  vendor_name, status_id, import_row, import_batch, sheet_row_id, sheet_source, created_by)
                VALUES (%(id)s, %(no)s, %(kind)s, 'sheet', %(d)s, %(city)s, %(cid)s, %(wh)s, %(b)s, %(kind)s, %(f)s, %(t)s, %(vt)s,
                        %(temp)s, %(v)s, %(vn)s, %(st)s, %(row)s, %(batch)s, %(rid)s, %(src)s, 'trip sheet')""",
                        dict(v, id=tid, no=f'GS-{tid - 1000000:05d}'))
            report['added'] += 1
        _stops(cur, tid, v)
        report['touched'].append(tid)
    gone = [t for rid, (t, _, _, removed) in have.items() if rid not in seen and not removed]
    if gone and rows:                                     # never cancel everything on an empty read
        cur.execute("""UPDATE inventory.colo_trips SET status_id = 90, updated_at = now(),
                              import_row = import_row || '{"removed_from_sheet": true}'::jsonb
                        WHERE trip_id = ANY(%s)""", (gone,))
        report['cancelled (gone from the sheet)'] = len(gone)
        report['touched'] += gone
    report['created'] = ctx.created
    report['duplicates flagged'] = flag_duplicates(cur)
    from services import usage                              # each row's amount / cost / extras as usage (044)
    report['usage'] = usage.build_sheet_trips(cur, 'trip sheet')
    return report


def flag_duplicates(cur):
    """Sheet trips not yet decided: same date + city as a CoLo-planned distribution trip with an order of the same customer -> 'open'.
    A decided one ('same_trip' / 'different') is left alone. Picks the trip of the same vehicle size when there are several."""
    cur.execute("""UPDATE inventory.colo_trips SET dup_of = NULL, dup_status = NULL
                    WHERE source = 'sheet' AND dup_status = 'open'""")
    cur.execute("""
        WITH cand AS (
            SELECT DISTINCT ON (x.trip_id) x.trip_id, d.trip_id AS dup
              FROM inventory.colo_trips x
              JOIN inventory.colo_trips d ON d.kind = 'distribution' AND d.trip_date::date = x.trip_date::date
               AND COALESCE(d.status_id, 0) <> 90
              JOIN inventory.secondaryorders o ON o.trip_assigned = d.trip_id AND o.order_brand = x.brand_id
              LEFT JOIN inventory.warehouses w ON w.warehouse_id = d.warehouse_id
              LEFT JOIN inventory.vehicle_regn_periods p ON p.vehicleid = d.trip_vehicle_id
                    AND d.trip_date::date BETWEEN p.from_date AND COALESCE(p.to_date, '9999-12-31')
              LEFT JOIN inventory.registrations r ON r.regn_no = p.regn_no
             WHERE x.source = 'sheet' AND x.dup_status IS NULL AND COALESCE(x.status_id, 0) <> 90
               AND COALESCE(w.warehouse_parent_city_id, o.order_city_id) = x.city_id
             ORDER BY x.trip_id, (r.vehicle_type_id IS NOT DISTINCT FROM x.vehicle_type_id) DESC, d.trip_id)
        UPDATE inventory.colo_trips t SET dup_of = c.dup, dup_status = 'open' FROM cand c WHERE c.trip_id = t.trip_id""")
    return cur.rowcount


def decide_duplicate(cur, trip_id, decision):
    """'same_trip': the sheet row describes the distribution trip; its details (vendor, size, amounts) go onto that trip and
    the sheet trip is cancelled (kept for the record). 'different': both are real trips."""
    cur.execute("SELECT dup_of, dup_status, vendor_id, vendor_name, vehicle_type_id, import_row, brand_id FROM inventory.colo_trips "
                "WHERE trip_id = %s AND source = 'sheet'", (trip_id,))
    r = cur.fetchone()
    if not r or not r[0]:
        raise ValueError('not a sheet trip flagged as a possible duplicate')
    dup, _, vendor, vname, vt, row, party = r
    row = dict(row or {}, party_id=party, trip_id=trip_id)     # the customer goes with the row (distribution trips carry many)
    if decision == 'same_trip':
        cur.execute("""UPDATE inventory.colo_trips SET vendor_id = COALESCE(vendor_id, %s), vendor_name = COALESCE(vendor_name, %s),
                              vehicle_type_id = COALESCE(vehicle_type_id, %s),
                              import_row = jsonb_build_object('matched_rows',
                                  COALESCE(import_row->'matched_rows', '[]'::jsonb) || jsonb_build_array(%s::jsonb)),
                              updated_at = now()
                        WHERE trip_id = %s""", (vendor, vname, vt, json.dumps(row), dup))
        cur.execute("UPDATE inventory.colo_trips SET dup_status = 'same_trip', status_id = 90, updated_at = now() WHERE trip_id = %s",
                    (trip_id,))
    elif decision == 'different':
        cur.execute("UPDATE inventory.colo_trips SET dup_status = 'different', updated_at = now() WHERE trip_id = %s", (trip_id,))
    else:
        raise ValueError("decision must be 'same_trip' or 'different'")
