"""First fill of inventory.fleet_vehicles from the October 2026 bills (migration 021).

    backend\\venv\\Scripts\\python.exe -X utf8 backend\\tools\\vehicles_from_bills.py [--apply]

Dry run by default. Reads the SNA Primary bills (Desi Farm, Pune: one sheet per vehicle, trip log + dedicated-vehicle
summary) and the Shri Krishna Mumbai working sheet. New registrations are inserted; for rows already there only the
"seen" columns (seen_from, seen_to, trips_seen) are refreshed, so whatever the user fills in by hand is kept.
"""
import datetime
import glob
import os
import re
import sys
from collections import Counter

import openpyxl

sys.path.insert(0, os.path.dirname(__file__))
import master_import as mi  # noqa: E402

DL = os.path.join(os.path.expanduser('~'), 'Downloads')
SNA = sorted(glob.glob(os.path.join(DL, 'SNA Primary*.xlsx')))
SK = os.path.join(DL, 'Oct Bill - 2026', 'Mumbai', 'Shri Krishna Enterprice Working.xlsx')
REG = re.compile(r'^[A-Z]{2}\d{1,2}[A-Z]{1,3}\d{3,4}$')
SIZES = {'14': 'B04', '20': 'B16', '24': 'B06', '32': 'B18', '8': 'B02'}

# What the bills can't say: which customer agreement line each vehicle runs under (TH035 Desi Farm / TH020 Shri Krishna).
LINES = {'B04': 'C153', 'B06': 'C154', 'B16': 'C156'}
CUSTOMERS = {'sna': ('C18', 'WH_Pun 01'), 'sk': ('C07', 'WH_Mum 01')}


def norm(v):
    return re.sub(r'[\s\-.]', '', str(v or '')).upper()


def day(v):
    return v.date() if isinstance(v, datetime.datetime) else None


def blank_vehicle(src):
    return {'size': Counter(), 'sections': set(), 'days': [], 'routes': Counter(), 'temps': Counter(), 'src': src,
            'models': Counter(), 'dedicated_route': None, 'ran_for': set()}


def read_sna(found):
    for f in SNA:
        wb = openpyxl.load_workbook(f, read_only=True, data_only=True)
        for ws in wb.worksheets:
            m = re.search(r'\((\d+)\s*FT\)', ws.title, re.I)
            slot = norm(ws.title.split('(')[0])
            section = None
            for row in ws.iter_rows(values_only=True):
                cells = [c for c in row if c is not None]
                if not cells:
                    continue
                if len(cells) == 1 and isinstance(cells[0], str):
                    section = cells[0].strip()
                    continue
                reg = next((norm(c) for c in cells[:3] if REG.match(norm(c))), None)
                if not reg:
                    continue
                v = found.setdefault(reg, blank_vehicle('SNA Primary bills (Desi Farm, Oct 2026)'))
                if m:
                    v['size'][SIZES.get(m.group(1))] += 1
                if section:
                    v['sections'].add('dedicated' if 'dedicated' in section.lower() else 'ad-hoc' if 'ad-hoc' in section.lower() else section)
                if reg != slot and REG.match(slot):
                    v['ran_for'].add(slot)
                if day(cells[0]):                                       # trip log: Date, Vehicle, Driver, Mobile, City, Location, Brand, Capacity, Unloading
                    v['days'].append(day(cells[0]))
                    loc = next((c for c in cells[4:7] if isinstance(c, str) and ' to ' in c.lower()), None)
                    if loc:
                        v['routes'][loc.strip()] += 1
                    cap = next((c for c in cells if isinstance(c, str) and re.search(r'\d+\s*ft', c, re.I)), None)
                    if cap:
                        v['size'][SIZES.get(re.search(r'(\d+)', cap).group(1))] += 1
                elif isinstance(cells[0], str) and '/' in cells[0] and len(cells) > 2:   # dedicated summary: period, vehicle, route, km ...
                    v['dedicated_route'] = str(cells[2]).strip()


def read_sk(found):
    wb = openpyxl.load_workbook(SK, read_only=True, data_only=True)
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            row = list(row)
            for i, c in enumerate(row):
                reg = norm(c)
                if not REG.match(reg):
                    continue
                v = found.setdefault(reg, blank_vehicle('Shri Krishna Enterprice Working.xlsx (Mumbai, Oct 2026)'))
                model = row[i + 1] if i + 1 < len(row) and isinstance(row[i + 1], str) else ''
                if 'bolero' in model.lower():
                    v['size']['B02'] += 1
                    v['models'][re.sub(r'(?i)chill(?:er|ar)\s*', '', model).strip()] += 1
                    v['temps']['TC'] += 1 if 'chill' in model.lower() else 0
                if i > 0 and day(row[i - 1]):
                    v['days'].append(day(row[i - 1]))
                if i + 3 < len(row) and isinstance(row[i + 2], str) and isinstance(row[i + 3], str):
                    v['routes'][f'{row[i + 2].strip()} – {row[i + 3].strip()}'] += 1


def main():
    apply = '--apply' in sys.argv
    sna, sk = {}, {}
    read_sna(sna)
    read_sk(sk)
    cn = mi.connect(); cur = cn.cursor()
    mi.run_migration(cur, '021_fleet_vehicles.sql')
    cur.execute('SELECT customer_code, brand_id FROM inventory.brands WHERE customer_code IS NOT NULL')
    brand = dict(cur.fetchall())
    cur.execute('SELECT warehouse_name, warehouse_id FROM inventory.warehouses')
    wh = dict(cur.fetchall())
    cur.execute("SELECT l.agreement_no, l.line_id, l.temperature, l.bundle_code FROM inventory.transport_agreement_lines l "
                "JOIN inventory.transport_agreements a USING (agreement_id) WHERE a.code IN ('TH035', 'TH020') AND l.is_active")
    line = {r[0]: r[1:] for r in cur.fetchall()}
    cur.execute('SELECT vehicleid, vehiclename FROM inventory.vehicles')
    app = {}
    for vid, name in cur.fetchall():
        for k in (norm(vid), norm(name)):
            app.setdefault(k, vid)

    rows = []
    for who, found in (('sna', sna), ('sk', sk)):
        cust, base = CUSTOMERS[who]
        for reg, v in sorted(found.items()):
            size = v['size'].most_common(1)[0][0] if v['size'] else None
            use = 'dedicated' if 'dedicated' in v['sections'] or v['ran_for'] else 'ad-hoc'
            no = LINES.get(size) if who == 'sna' else ('C31' if v['days'] and len(v['days']) > 5 else None)
            notes = []
            if who == 'sna' and size == 'B18':
                no = None
                notes.append('32 FT: billed 1–10 Oct only (Ranjangaon–Bhiwandi, 7,500 km at ₹73); no 32 FT line in TH035')
            if 'ad-hoc' in v['sections'] and size == 'B06':
                notes.append('bill calls it "Ad-Hoc Vehicle" but it is billed on monthly km like the 24 FT contract (C154)')
            for slot in sorted(v['ran_for']):
                notes.append(f'ran the trips on the {slot} sheet (that dedicated slot is billed under {slot})')
            if who == 'sna' and v['dedicated_route'] and not v['days']:
                ran = sorted(r for r, x in found.items() if reg in x['ran_for'])
                notes.append(f"billed as the dedicated vehicle, but no trip under this number; trips ran on {', '.join(ran)}: check which is the real truck")
            if who == 'sna' and not v['sections'] and not v['ran_for']:
                notes.append('billed a fixed rate a trip (no dedicated or ad-hoc summary)')
            if who == 'sk' and not no:
                notes.append('only a few trips: maybe the ad-hoc rate A32 (Intra-T-8-C)')
            lid, temp = None, None
            if no:
                lid, ltemp, bundle = line[no]
                if no.startswith('C') and who == 'sk':
                    use = 'dedicated'
                temp = ltemp or (bundle and {'C': 'TC', 'F': 'TF', 'A': 'TA'}.get(bundle[-1]))
            temp = temp or (v['temps'].most_common(1)[0][0] if v['temps'] else None)
            days = sorted(v['days'])
            route = v['dedicated_route'] or (v['routes'].most_common(1)[0][0] if v['routes'] else None)
            rows.append({'registration': reg, 'resource_code': size, 'temperature': temp, 'use_type': use,
                         'brand_id': brand[cust], 'warehouse_id': wh[base], 'agreement_line_id': lid, 'route': route,
                         'model': v['models'].most_common(1)[0][0] if v['models'] else None,
                         'app_vehicleid': app.get(reg), 'seen_from': days[0] if days else None,
                         'seen_to': days[-1] if days else None, 'trips_seen': len(days) or None,
                         'source': v['src'], 'note': '; '.join(notes) or None, '_line': no})

    cur.execute('SELECT registration, vehicle_id FROM inventory.fleet_vehicles')
    have = dict(cur.fetchall())
    cols = [c for c in rows[0] if not c.startswith('_')]
    for r in rows:
        if r['registration'] in have:
            cur.execute('UPDATE inventory.fleet_vehicles SET seen_from = %s, seen_to = %s, trips_seen = %s, updated_at = now() '
                        'WHERE vehicle_id = %s', (r['seen_from'], r['seen_to'], r['trips_seen'], have[r['registration']]))
            what = 'refresh seen'
        else:
            cur.execute(f"INSERT INTO inventory.fleet_vehicles ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})",
                        [r[c] for c in cols])
            what = 'INSERT'
        print(f"{what:12} {r['registration']:12} {r['resource_code'] or '?':4} {r['temperature'] or '-':3} {r['use_type']:9} "
              f"line {r['_line'] or '-':5} trips {r['trips_seen'] or 0:3}  {r['route'] or ''}  {r['note'] or ''}")
    if apply:
        mi.backup(['inventory.fleet_vehicles'])
        cn.commit(); print('applied')
    else:
        cn.rollback(); print('dry run: rolled back (use --apply)')


if __name__ == '__main__':
    main()
