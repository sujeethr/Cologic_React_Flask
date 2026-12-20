"""Trip sheets (Excel) into the one trips table (inventory.colo_trips, source 'excel'); docs/schema_map.md.

One sheet row = one trip (decided 2026-12-19). Columns read (AdHoc layout): Date, Brand, Location (city), Inter/Intra, Vehicle,
Frozen/Chilled/Ambient, From, To, Amount, Trip Status, Supplier, Cost, then pairs of extra name / amount.
* Dates before SYNC_START are typing slips: read as the same day in December 2026 (decided 2026-12-19).
* Brands must match a customer (BRAND_ALIASES, then the name); a row whose brand is unknown is held, not loaded.
* Suppliers become vendors (spelling / case merged, VENDOR_ALIASES); places become locations ('warehouse' = the city's main
  Cologic warehouse; else a Cologic / customer warehouse or a location of that name in the city; else a new 'other address'
  location). Anything created carries import_note 'from trip import …, check'.
* Amount, cost, extras, status text and the row as written stay in colo_trips.import_row; services/usage.py turns them into usage.
* Re-running the same sheet adds only rows not imported before (same batch + row fingerprint); decisions on duplicates stay.
* flag_duplicates(): an Excel trip on the same date + city as a distribution trip carrying an order of the same brand is a
  possible duplicate (dup_of = that trip, dup_status 'open'); also run after every sync.
Functions take a DB-API cursor and never commit.
"""
import hashlib
import json
import re
from datetime import date, datetime

from services.colo_trips import SYNC_START, next_trip_id

BRAND_ALIASES = {        # sheet name (lower case, before any '(' / ' - ' note) -> parties.party_id
    'desifarms': 38, 'desi farms': 38, 'desi farm': 38, 'slappin food': 39, 'slappin foods': 39, 'paul and mike': 49,
    'guttsy': 51, 'navona food solutions private limited': 66, 'navona': 66, 'very berry fruits': 31, 'vega soyafit': 30,
    'dil food': 29, 'tova': 29, 'fitamore': 54, 'apsara': 56, 'prot': 27, 'seaspire': 27, 'sids farm private limited': 58,
    'sids farm': 58, 'ittusa': 47, 'fidelo': 11, 'go zero': 61, 'go zero b2b': 61,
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


def read_sheet(path, sheet='AdHoc'):
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    if sheet not in wb.sheetnames:
        raise ValueError(f'sheet {sheet!r} not found (sheets: {", ".join(wb.sheetnames)})')
    out = []
    for n, r in enumerate(wb[sheet].iter_rows(values_only=True), 1):
        if n == 1 or not any(v not in (None, '') for v in r[:12]):
            continue
        r = list(r) + [None] * 18
        extras = [{'name': _norm(r[i]), 'amount': r[i + 1]} for i in (12, 14, 16) if r[i] not in (None, '') or r[i + 1] not in (None, '')]
        out.append({'row': n, 'date': r[0], 'brand': _norm(r[1]), 'city': _norm(r[2]), 'type': _norm(r[3]), 'vehicle': _norm(r[4]),
                    'temperature': _norm(r[5]), 'from': _norm(r[6]), 'to': _norm(r[7]), 'amount': r[8], 'status': _norm(r[9]),
                    'supplier': _norm(r[10]), 'cost': r[11], 'extras': extras})
    return out


def _fingerprint(r):
    raw = json.dumps({k: (v.isoformat() if hasattr(v, 'isoformat') else v) for k, v in r.items() if k != 'row'}, sort_keys=True)
    return hashlib.sha1(f"{r['row']}|{raw}".encode()).hexdigest()[:16]


class _Ctx:
    def __init__(self, cur, batch):
        self.cur, self.batch, self.note = cur, batch, f'from trip import {batch}, check'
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
        base = re.split(r'\s*\(|\s+-\s+', name.lower())[0].strip()
        for k in (name.lower(), base):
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


def _trip_date(v):
    d = v.date() if isinstance(v, datetime) else v if isinstance(v, date) else None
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


def import_rows(cur, rows, batch, dry_run=False):
    """Load sheet rows as trips. Returns a report: loaded, skipped (already imported), held (with reasons), created."""
    ctx = _Ctx(cur, batch)
    cur.execute("SELECT import_row->>'fingerprint' FROM inventory.colo_trips WHERE source = 'excel' AND import_batch = %s", (batch,))
    done = {r[0] for r in cur.fetchall()}
    report = {'loaded': 0, 'skipped_already_imported': 0, 'held': [], 'dates_corrected': [], 'trip_ids': []}
    for r in rows:
        fp = _fingerprint(r)
        if fp in done:
            report['skipped_already_imported'] += 1
            continue
        why = []
        d, slip = _trip_date(r['date'])
        brand = ctx.brand(r['brand']) if r['brand'] else None
        city = ctx.cities.get(r['city'].lower())
        kind = 'inter' if 'inter' in r['type'].lower() else 'intra' if 'intra' in r['type'].lower() else None
        vt = ctx.vtypes.get(VEHICLE.get(r['vehicle'].lower(), r['vehicle'].upper().replace(' ', ''))) if r['vehicle'] else None
        temp = TEMP.get(r['temperature'].lower())
        if not d: why.append('no date')
        if not brand: why.append(f"customer {r['brand'] or '(blank)'!r} not found")
        if not city: why.append(f"city {r['city']!r} not found")
        if not kind: why.append(f"Inter/Intra {r['type']!r} not understood")
        if r['vehicle'] and not vt: why.append(f"vehicle {r['vehicle']!r} not a vehicle type")
        if why:
            report['held'].append({'row': r['row'], 'why': '; '.join(why)})
            continue
        if slip:
            report['dates_corrected'].append({'row': r['row'], 'written': slip, 'read_as': d.isoformat()})
        vendor_id, vendor_label = ctx.vendor(r['supplier'])
        # an inter-city trip ends in another city: a destination naming a city goes there, else its city is left empty
        to_city = city
        if kind == 'inter':
            w = CITY_WORDS.get(re.sub(r'[^a-z]', '', r['to'].lower()))
            to_city = ctx.cities.get(w) if w else None
        frm, to = ctx.location(r['from'], city), ctx.location(r['to'], to_city)
        cur.execute("SELECT store_id FROM inventory.stores WHERE store_id = %s AND location_type_id = 1", (frm,))
        wh = None
        if cur.fetchone():
            cur.execute("SELECT warehouse_id FROM inventory.stores WHERE store_id = %s", (frm,))
            wh = cur.fetchone()[0]
        tid = next_trip_id(cur)
        row = {k: (v.isoformat() if hasattr(v, 'isoformat') else v) for k, v in r.items()}
        row.update(fingerprint=fp, amount=r['amount'], cost=r['cost'], status_text=r['status'])
        cur.execute("""
            INSERT INTO inventory.colo_trips (trip_id, trip_no, kind, source, trip_date, trip_city, city_id, warehouse_id, brand_id,
                                              service, from_location_id, to_location_id, vehicle_type_id, temperature, vendor_id,
                                              vendor_name, status_id, import_row, import_batch, created_by)
            VALUES (%(id)s, %(no)s, %(kind)s, 'excel', %(d)s, %(city)s, %(cid)s, %(wh)s, %(b)s, %(kind)s, %(f)s, %(t)s, %(vt)s, %(temp)s,
                    %(v)s, %(vn)s, %(st)s, %(row)s, %(batch)s, 'trip import')""",
                    {'id': tid, 'no': f'XL-{tid - 1000000:05d}', 'kind': kind, 'd': d, 'city': r['city'], 'cid': city, 'wh': wh,
                     'b': brand, 'f': frm, 't': to, 'vt': vt, 'temp': temp, 'v': vendor_id, 'vn': vendor_label or r['supplier'] or None,
                     'st': _status(r['status']), 'row': json.dumps(row, default=str), 'batch': batch})
        for seq, (loc, k, txt) in enumerate([(frm, 'pickup', r['from']), (to, 'drop', r['to'])], 1):
            cur.execute("""INSERT INTO inventory.colo_trip_stops (trip_id, seq, location_id, kind, brand_id, place_text)
                           VALUES (%s, %s, %s, %s, %s, %s)""", (tid, seq, loc, k, brand, txt))
        report['loaded'] += 1
        report['trip_ids'].append(tid)
    report['created'] = ctx.created
    report['duplicates'] = flag_duplicates(cur)
    from services import usage                              # each row's amount / cost / extras as usage (044)
    report['usage'] = usage.build_sheet_trips(cur, 'trip import')
    return report


def flag_duplicates(cur):
    """Excel trips not yet decided: same date + city as a distribution trip with an order of the same brand -> 'open'.
    A decided one ('same_trip' / 'different') is left alone. Picks the trip of the same vehicle size when there are several."""
    cur.execute("""UPDATE inventory.colo_trips SET dup_of = NULL, dup_status = NULL
                    WHERE source = 'excel' AND dup_status = 'open'""")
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
             WHERE x.source = 'excel' AND x.dup_status IS NULL AND COALESCE(x.status_id, 0) <> 90
               AND COALESCE(w.warehouse_parent_city_id, o.order_city_id) = x.city_id
             ORDER BY x.trip_id, (r.vehicle_type_id IS NOT DISTINCT FROM x.vehicle_type_id) DESC, d.trip_id)
        UPDATE inventory.colo_trips t SET dup_of = c.dup, dup_status = 'open' FROM cand c WHERE c.trip_id = t.trip_id""")
    return cur.rowcount


def decide_duplicate(cur, trip_id, decision):
    """'same_trip': the Excel row describes the distribution trip; its details (vendor, size, amounts) go onto that trip and
    the Excel trip is cancelled (kept for the record). 'different': both are real trips."""
    cur.execute("SELECT dup_of, dup_status, vendor_id, vendor_name, vehicle_type_id, import_row, brand_id FROM inventory.colo_trips "
                "WHERE trip_id = %s AND source = 'excel'", (trip_id,))
    r = cur.fetchone()
    if not r or not r[0]:
        raise ValueError('not an Excel trip flagged as a possible duplicate')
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
