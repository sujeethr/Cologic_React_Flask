"""Build the self-contained "Price Book update" form (one HTML file) from a rate-card workbook.

    backend\\venv\\Scripts\\python.exe -I backend\\tools\\price_book_form.py <workbook.xlsx> <out.html>

The workbook is the team's sheet (tabs "Service Category", "City Price List", "Oct Billing",
"Oct Actual Bill"). The form is pre-filled from it and from the app's current price book
(items, cities, brands, vehicles in the local DB), works offline in any browser, keeps the
team's entries in the browser as they type, and can be saved as a new HTML file (to pass on)
or exported as JSON for the app to import.
"""
import difflib
import json
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, datetime

NS = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
      'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}


# --------------------------------------------------------------------------- workbook
def _col(ref):
    n = 0
    for ch in re.match(r'[A-Z]+', ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def read_workbook(path):
    z = zipfile.ZipFile(path)
    shared = []
    if 'xl/sharedStrings.xml' in z.namelist():
        for si in ET.fromstring(z.read('xl/sharedStrings.xml')).findall('m:si', NS):
            shared.append(''.join(t.text or '' for t in si.iter('{%s}t' % NS['m'])))
    wb = ET.fromstring(z.read('xl/workbook.xml'))
    rels = {r.get('Id'): r.get('Target') for r in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
    out = {}
    for s in wb.find('m:sheets', NS):
        t = rels[s.get('{%s}id' % NS['r'])].lstrip('/')
        t = t if t.startswith('xl/') else 'xl/' + t
        rows = []
        for row in ET.fromstring(z.read(t)).iter('{%s}row' % NS['m']):
            vals = {}
            for c in row.findall('m:c', NS):
                v = c.find('m:v', NS)
                if c.get('t') == 'inlineStr':
                    val = ''.join(x.text or '' for x in c.iter('{%s}t' % NS['m']))
                elif v is None:
                    continue
                elif c.get('t') == 's':
                    val = shared[int(v.text)]
                else:
                    val = v.text
                vals[_col(c.get('r'))] = (val or '').strip()
            if vals:
                rows.append([vals.get(i, '') for i in range(max(vals) + 1)])
        out[s.get('name')] = rows
    return out


def cell(row, i):
    return row[i].strip() if i < len(row) and row[i] is not None else ''


def num(v):
    try:
        f = float(str(v).replace(',', ''))
        return int(f) if f == int(f) else round(f, 2)
    except (TypeError, ValueError):
        return None


# --------------------------------------------------------------------------- app data
def app_data():
    """Items, cities, brands and vehicles from the local DB (read-only)."""
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
    from dotenv import load_dotenv
    import psycopg2
    load_dotenv(os.path.join(os.path.dirname(__file__), '..', '.env'))
    conn = psycopg2.connect(host=os.getenv('DB_HOST'), port=os.getenv('DB_PORT', '5432'),
                            dbname=os.getenv('DB_NAME'), user=os.getenv('DB_USER'),
                            password=os.getenv('DB_PASSWORD'),
                            options='-c default_transaction_read_only=on')
    cur = conn.cursor()
    q = lambda sql: (cur.execute(sql), cur.fetchall())[1]  # noqa: E731
    data = {
        'items': [{'id': r[0], 'name': r[1], 'pricing_type': r[2], 'unit': r[3], 'category': r[4]} for r in q(
            """SELECT si.service_item_id, si.service_item_name, si.pricing_type, si.unit, sc.service_cat_name
               FROM inventory.serviceitems si LEFT JOIN inventory.servicecategories sc USING (service_cat_id)
               WHERE si.is_active ORDER BY sc.service_cat_name, si.service_item_name""")],
        'cities': [{'id': r[0], 'name': r[1]} for r in q("SELECT city_id, city_name FROM inventory.cities ORDER BY city_name")],
        'brands': [{'id': r[0], 'name': r[1], 'customer_code': r[2]} for r in q(
            "SELECT brand_id, brand_name, customer_code FROM inventory.brands WHERE COALESCE(active, true) ORDER BY brand_name")],
        'warehouses': [{'id': r[0], 'name': r[1].strip(), 'city_id': r[2]} for r in q(
            "SELECT warehouse_id, warehouse_name, warehouse_parent_city_id FROM inventory.warehouses WHERE wh_type = 'own' ORDER BY warehouse_id")],
        'vehicles': [{'id': r[0], 'name': r[1], 'type': r[2], 'city': r[3]} for r in q(
            """SELECT v.vehicleid, v.vehiclename, v.vehicletype, c.city_name FROM inventory.vehicles v
               LEFT JOIN inventory.cities c ON c.city_id = v.city_id ORDER BY c.city_name, v.vehiclename""")],
    }
    conn.close()
    return data


# --------------------------------------------------------------------------- mapping
CITY_ALIAS = {'bangalore': 'Bengaluru', 'bengaluru': 'Bengaluru'}

UNIT_RULES = [  # (pattern in billing method, unit)
    (r'per km', 'per km'), (r'vehicle and driver|driver and delivery boy|dedicated model - fixed', 'per vehicle per month'),
    (r'per trip', 'per trip'), (r'per pallet', 'per pallet'), (r'per cft', 'per CFT per month'),
    (r'per sq', 'per SQFT per month'), (r'per box / crate', 'per box'), (r'fixed manpower', 'per person per month'),
    (r'per kg', 'per kg'), (r'per box rate', 'per box'), (r'per thermocol', 'per thermocol'),
    (r'per sheet', 'per sheet'), (r'per tape', 'per tape'), (r'fixed charges', 'fixed per month'),
    (r'pickup rate|delivery rate', 'at actuals'), (r'train-to-train', 'per kg'),
]

# Sheet service → the app's existing item (a guess; the team confirms in the form)
ITEM_GUESS = [
    (r'8 ft reefer - dedicated.*vehicle and driver', 'Frozen Veh Monthly Hire'),
    (r'tata ace.*dedicated.*vehicle and driver', 'Ambient Veh Monthly Hire'),
    (r'8 ft reefer - per trip', 'Frozen Veh Day Hire'),
    (r'dry vehicle - per trip', 'Ambient Veh Day Hire'),
    (r'frozen storage.*per pallet', 'Frozen Pallet'), (r'frozen storage.*per cft', 'Frozen CFT'),
    (r'chiller storage.*per pallet', 'Chilled Pallet'), (r'chiller storage.*per cft', 'Chilled CFT'),
    (r'dry storage.*per sq', 'Ambient SQFT'),
    (r'inventory management.*manpower', 'Fixed Monthly Manpower'),
    (r'dry ice', 'Dry Ice'), (r'thermocol.*per box', 'Thermocol'), (r'packaging materials', 'Packing Material'),
    (r'printing.*per sheet', 'Printing and Stationary'),
]

BRAND_ALIAS = {  # sheet customer name (lower, prefix) → app brand name
    'go zero': 'Go Zero Ice Cream', 'desifarms': 'Desi farm', 'slappin': 'SLAPPIN FOODS PRIVATE LIMITED',
    'very berry': 'Very Berry Fruits LLP', 'fidelo': 'Fidelo Farms Private Limited',
    'vega soyafit': 'Vega Industries (Soyfit)', 'dil food (tova)': 'Tova Foods Private Limited',
    'sixteen gram (paksh)': 'Paksh products Pvt Ltd', 'prot (seaspire)': 'SEASPIRE PRIVATE LIMITED',
    'andors juice': 'Andros Foods India Pvt Ltd', 'indulgence ice cream (psi)': 'PSI Food Enterprises Pvt Ltd',
    'jyoco': 'JOYCO', 'jitco': 'JOYCO',
}


def guess_unit(method):
    m = method.lower()
    for pat, unit in UNIT_RULES:
        if re.search(pat, m):
            return unit
    return ''


def guess_pricing(category, method, remark):
    c, m, r = category.lower(), method.lower(), remark.lower()
    if 'actual' in r or 'pickup rate' in m or 'delivery rate' in m:
        return 'market'
    return 'contract' if c.startswith('contract') else 'rate'


def guess_item(text, items):
    t = text.lower()
    for pat, name in ITEM_GUESS:
        if re.search(pat, t):
            hit = next((i for i in items if i['name'] == name), None)
            if hit:
                return hit['id']
    return None


def guess_brand(name, brands):
    low = name.lower()
    for key, target in BRAND_ALIAS.items():
        if low.startswith(key):
            hit = next((b for b in brands if b['name'] == target), None)
            if hit:
                return hit['id']
    names = {b['name'].lower(): b['id'] for b in brands}
    m = difflib.get_close_matches(re.sub(r'\(.*?\)', '', low).strip(), list(names), n=1, cutoff=0.8)
    return names[m[0]] if m else None


def customer_city(sheet_city, sheet_name):
    city = CITY_ALIAS.get(sheet_city.lower(), sheet_city)
    if city == 'Mumbai' and 'b2b' in sheet_name.lower():
        return 'MumbaiB2B'
    return city


# --------------------------------------------------------------------------- build (v3: tables + one rate matrix)
VEHICLES = ['8 FT Reefer', '14 FT Reefer', '24 FT Reefer', 'Tata Ace (Dry)', 'Dry Vehicle']


def _vehicle_of(text):
    t = text.lower()
    return next((v for v in VEHICLES if t.startswith(v.lower())), '')


def _model_of(method):
    m = method.lower()
    if 'per km' in m:
        return 'Dedicated · per km', 'per km', 'contract'
    if 'delivery boy' in m:
        return 'DELIVERY_BOY', 'per vehicle per month', 'contract'    # becomes an add-on, not an item
    if 'vehicle and driver' in m or 'dedicated model - fixed' in m:
        return 'Dedicated monthly (incl. driver)', 'per vehicle per month', 'contract'
    if 'per trip' in m:
        return 'Per trip (ad-hoc)', 'per trip', 'rate'
    return method, guess_unit(method), None


# merge small wording differences into one item (the vehicle size stays a facet)
METHOD_CLEAN = [
    (r'per box\s*/\s*crate cost|per box rate|per box', 'per box'),
    (r'per thermocol rate|per tape rate', 'per unit'),
    (r'per sq\.?\s*ft\.?', 'per Sq. Ft.'),
    (r'per pallet', 'per pallet'), (r'per cft', 'per CFT'),
    (r'per kg rate', 'per kg'), (r'per sheet used', 'per sheet'),
]


def _clean_method(method):
    m = method.lower().strip()
    for pat, out in METHOD_CLEAN:
        if re.fullmatch(pat, m):
            return out
    return method.strip()


def build(wb, app):
    """v8: cities, customers, 4 categories, base items and add-ons (exploded), and an empty bundle list the team
    rebuilds by hand (base + add-ons + unit + rates per city + contract), with the sheet's rows as a reference."""
    categories = [
        {'key': 'T', 'name': 'Transportation', 'confirmed': True, 'note': 'Sheet code T1'},
        {'key': 'WH', 'name': 'Warehousing', 'confirmed': True, 'note': 'Sheet codes WH1 (storage), WH2, WH3, WH4'},
        {'key': 'C', 'name': 'Consumables', 'confirmed': True, 'note': 'Sheet code C1'},
        {'key': 'TR', 'name': 'Train Transportation', 'confirmed': True, 'note': 'Sheet code TR1'},
    ]
    sheet_cat = lambda code: re.sub(r'\d+$', '', code or '')  # noqa: E731  T1 -> T, WH2 -> WH

    # ---- v15: one structure for transport and storage.
    # base item (atom): a vehicle size or a storage measure (1 CFT, 1 Sq Ft, 1 pallet), always whole units;
    # temperature: one ordered list shared by both; pricing basis: Month / Week / Day (+ Trip, Km for transport).
    # item (molecule) = atom + temperature + pricing basis; a customer line = item + qty + optional add-ons.
    temperatures = [{'key': 'TA', 'name': 'Ambient', 'rank': 1, 'note': 'Was "Dry"'},
                    {'key': 'TC', 'name': 'Chilled', 'rank': 2, 'note': 'Was "Chiller"'},
                    {'key': 'TF', 'name': 'Frozen', 'rank': 3, 'note': 'Was "Reefer"'}]
    pricing = [{'key': 'P1', 'name': 'Month', 'applies': ['T', 'WH'], 'needs_contract': True,
                'note': 'A full month, booked in advance (contract)'},
               {'key': 'P2', 'name': 'Week', 'applies': ['WH'], 'needs_contract': False,
                'note': 'Booked in advance? (to confirm: tick "Contract" if so)'},
               {'key': 'P3', 'name': 'Day', 'applies': ['WH'], 'needs_contract': False, 'note': 'Storage billed per day on use (transport: a day is a Trip)'},
               {'key': 'P4', 'name': 'Trip', 'applies': ['T'], 'needs_contract': False,
                'note': 'Intra-city: one trip = one day of use (80 km, 10 hrs); inter-city: one trip (rate = estimated km x the per-km rate)'}]
    bases, addons = [], []

    def base(cat, name, rank=0, divisible=False, counted_in='', uses_temp=False, modes=(), note='', **extra):
        bases.append(dict({'key': f'B{len(bases) + 1:02d}', 'category': cat, 'name': name, 'rank': rank,
                           'counted_in': counted_in, 'uses_temp': uses_temp, 'modes': list(modes),
                           'addons': [], 'note': note, 'confirmed': True}, **extra))

    def addon(cat, name, contract=False, note='', own_line=False, unit='', only_mode=''):
        addons.append({'key': f'A{len(addons) + 1:02d}', 'category': cat, 'name': name, 'needs_contract': contract,
                       'own_line': own_line, 'unit': unit, 'only_mode': only_mode, 'note': note, 'confirmed': True})

    T_MODES, WH_MODES = ['P1', 'P4'], ['P1', 'P2', 'P3']   # transport: Month or Trip only (user, 2026-12-02: Day = Trip, no Week)
    # transport: the vehicle is one of six components of a transport item (service, vehicle, temperature, duration,
    # included km, included hours); the items themselves are listed in t_items
    for rank, size, payload, inside, note in ((1, 'Tata Ace', '750', '7 x 4 x 5 ft', 'Porter: 750 kg'),
                                              (2, '8 FT', '', '', 'Bills also say 1 MT, Bolero, Bolero pickup, Tata 407'),
                                              (3, '10 FT', '', '', ''), (4, '14 FT', '', '', ''),
                                              (5, '18 FT', '', '', ''), (8, '24 FT', '', '', ''),
                                              (99, 'Not stated', '', '', 'The bill does not name the vehicle')):
        base('T', size, rank, False, 'vehicles', True, T_MODES, (note + '; ' if note else '') + 'driver always included',
             payload_kg=payload, inside=inside)
    for name, per_km, per_hr in (('Tata Ace', 12, 150), ('8 FT', 24, 250), ('10 FT', 24, 250), ('14 FT', 26, 250), ('18 FT', 30, 300), ('24 FT', 52, 350)):
        next(b for b in bases if b['category'] == 'T' and b['name'] == name).update(per_km=str(per_km), per_hour=str(per_hr))   # user, 2026-12-02
    base('WH', 'CFT', 1, False, 'CFT', True, WH_MODES, 'Cubic foot of storage')
    base('WH', 'Sq Ft', 2, False, 'Sq Ft', True, WH_MODES, 'Square foot of storage')
    base('WH', 'Pallet', 3, False, 'pallets', True, WH_MODES, 'Pallet position', per_cft='')
    for n in ('Dry ice', 'Thermocol', 'Packaging materials', 'Printing and stationery'):
        base('C', n)
    base('TR', 'Train (station to station)', note='Sheet TR1: train-to-train')
    # vehicles the user added in the form (2026-12-02); listed last so the other base keys stay the same
    for rank, size, per_km in ((6, '20 FT', 40), (7, '22 FT', 46), (9, '32 FT', 72)):
        base('T', size, rank, False, 'vehicles', True, T_MODES, 'driver always included', per_km=str(per_km), per_hour='350')
    # unit = what the add-on's quantity counts; blank = at actuals (an amount, no quantity)
    for cat, n, contract, note, own, unit in (
            ('T', 'Additional drop point', False, 'Each delivery point after the first (multi-drop trips)', True, 'drops'),
            ('T', 'Delivery boy', False, 'Per person, for the item pricing basis (e.g. per month)', True, 'persons'),
            ('T', 'Toll', False, 'At actuals', True, ''),
            ('T', 'Extra km', False, 'Beyond the included km, from the actual usage (vehicle per km rate)', True, 'km'),
            ('T', 'Extra hours', False, 'Beyond the included hours, or delays (loading / unloading, hold-ups), from the actual usage (vehicle per hour rate)', True, 'hours'),
            ('WH', 'Overage', False, 'Use above the booked capacity, at the Day rate', True, 'unit-days'),
            ('WH', 'Inward (unloading)', False, 'Per pallet or per box (by box weight)', True, 'pallets / boxes'),
            ('WH', 'Outward (loading)', False, 'Per pallet or per box (by box weight)', True, 'pallets / boxes'),
            ('WH', 'Picking, sorting and packaging', False, 'Sheet WH3: manpower = contract, per box = ad-hoc', True, 'boxes'),
            ('WH', 'Matadi (loading / unloading labour)', False, 'At actuals (billed in October)', True, ''),
            ('TR', 'Pickup', False, '', False, 'trips'),
            ('TR', 'Delivery (drop)', False, '', False, 'trips')):
        addon(cat, n, contract, note, own, unit)
    # inventory management and supervisor: on monthly storage only (a contract); rate varies with pallets
    addon('WH', 'Inventory management', True, 'Inventory management and supervisor; on monthly storage only; rate varies with pallets',
          True, 'months', only_mode='P1')
    # pre-booked extras, like airline baggage: booked with the agreement at a better rate than extras on actuals (user, 2026-12-02);
    # listed last so the other add-on keys stay the same
    addon('T', 'Pre-booked extra km', True, 'Extra km booked in advance on the agreement, at a better rate than extra km on actuals', True, 'km')
    addon('T', 'Pre-booked extra hours', True, 'Extra hours booked in advance on the agreement, at a better rate than extra hours on actuals', True, 'hours')
    addon('T', 'Unloading', False, 'Unloading at the destination, per trip; the rate depends on the vehicle size (agreed per customer)', True, 'trips')
    addon('T', 'Loading (Mathadi)', False, 'Loading labour (Mathadi) at the origin, per trip, on actuals', True, 'trips')
    for a in addons:   # as set in the form (user, 2026-12-02)
        if a['category'] == 'T' and a['name'] == 'Delivery boy':
            a.update(needs_contract=True, only_mode='P1')
    for b in bases:   # optional add-ons per base item: every add-on of its category
        b['addons'] = [a['key'] for a in addons if a['category'] == b['category']]

    # ---- the sheet's rows, kept only as a reference to rebuild from (with the sheet's rates per city)
    rate_rows = wb['City Price List']
    head = rate_rows[1]
    remark_col = head.index('Remark') if 'Remark' in head else None
    city_cols = [(i, h) for i, h in enumerate(head) if 5 <= i and h and h != 'Remark']
    sheet_lines = []
    code = sub = ''
    for r in rate_rows[2:]:
        if cell(r, 0).lower().startswith('notes'):
            continue
        code = cell(r, 0) or code
        sub = cell(r, 2) or sub
        method, engage = cell(r, 3), cell(r, 4)
        if not method:
            continue
        rates = {CITY_ALIAS.get(h.lower(), h): cell(r, i) for i, h in city_cols}
        sheet_lines.append({'key': f'S{len(sheet_lines) + 1:02d}', 'category': sheet_cat(code), 'sheet_code': code,
                            'text': f'{sub.rstrip(":")} · {method}', 'engagement': engage,
                            'remark': cell(r, remark_col) if remark_col is not None else '', 'rates': rates})
    for cat, text, note in (
            ('T', 'Toll (billed in October)', '"Toll extra" on dedicated rates'),
            ('T', 'Extra km (billed in October)', 'Go Zero, October'),
            ('T', 'Extra hours (billed in October)', 'Go Zero, October'),
            ('WH', 'Matadi charges (billed in October)', 'Go Zero, October')):
        sheet_lines.append({'key': f'S{len(sheet_lines) + 1:02d}', 'category': cat, 'sheet_code': '', 'text': text,
                            'engagement': '', 'remark': note, 'rates': {}})
    for pred, text in (  # where the sheet's two tabs disagree
            (lambda l: 'dry storage' in l['text'].lower() and 'sq' in l['text'].lower(),
             'Service Category tab says per CFT; rate card says per Sq. Ft.'),
            (lambda l: l['text'].lower().startswith('packaging'), 'One tab says per tape, the other per thermocol.'),
            (lambda l: l['category'] == 'WH' and 'box' in l['text'].lower() and l['text'].lower().startswith(('inward', 'outward')),
             'Service Category tab: price varies by box weight (10 / 15 / 20 kg slabs).'),
            (lambda l: l['text'].lower().startswith('secondary') and 'per trip' in l['text'].lower(),
             'Service Category tab marks secondary per-trip as Contract; rate card says Ad-hoc.')):
        for ln in sheet_lines:
            if pred(ln):
                ln['remark'] = (ln['remark'] + ' · ' if ln['remark'] else '') + '⚠ ' + text

    # ---- cities: all confirmed; Ahmedabad added as a new city
    app_city = {c['name'].lower(): c['id'] for c in app['cities']}
    names = [CITY_ALIAS.get(h.lower(), h) for _i, h in city_cols]
    cities = []
    for c in names:
        sheet = next((h for _i, h in city_cols if CITY_ALIAS.get(h.lower(), h) == c), '')
        cid = app_city.get(c.lower())
        cities.append({'name': c, 'sheet_name': sheet or '(not in the sheet)', 'app_city_id': cid or 'new', 'confirmed': True,
                       'note': 'New city: added' if not cid
                       else 'Also covers the app city MumbaiB2B (its Bhiwandi warehouse: see Warehouses)' if c == 'Mumbai'
                       else 'Sheet says "Bangalore"' if sheet.lower() == 'bangalore' else ''})

    # ---- customers (billing accounts): matched ones linked, the rest added as new
    period_re = re.compile(r'\s*\((\d{1,2}(st|nd|rd|th)?\s*(sep|oct)?\s*-\s*\d{1,2}.*?)\)\s*$', re.I)
    customers, by_mkey = [], {}
    for sheet in ('Oct Actual Bill', 'Oct Billing'):
        for r in wb.get(sheet, [])[2:]:
            city, name = cell(r, 0), cell(r, 1)
            if not city or not name or city.lower() == 'total':
                continue
            brand_id = guess_brand(name, app['brands'])
            brand = next((b['name'] for b in app['brands'] if b['id'] == brand_id), None)
            base_name = re.sub(r'\s*\(billing name changed to .*?\)', '', period_re.sub('', name).strip(), flags=re.I).strip()
            account = ''
            if base_name.lower().startswith('go zero') and '-' in base_name:
                account = base_name.split('-', 1)[1].strip()
            elif ' - ' in base_name:
                account = base_name.split(' - ', 1)[1].strip()
            cname = brand or (base_name.split(' - ')[0].strip() if ' - ' in base_name else base_name)
            ccity = CITY_ALIAS.get(city.lower(), city)   # MumbaiB2B is the same city as Mumbai
            mk = cname.lower()   # one entry per customer; its accounts and cities are kept as lists
            if mk not in by_mkey:
                c = {'key': f'C{len(customers) + 1:02d}', 'name': cname, 'accounts': [], 'cities': [],
                     'app_brand_id': brand_id or '', 'status': 'linked' if brand_id else 'new',
                     'gstin': '', 'sheet_names': [], 'confirmed': True, 'note': ''}
                customers.append(c)
                by_mkey[mk] = c
            c = by_mkey[mk]
            if account and account not in c['accounts']:
                c['accounts'].append(account)
            if ccity not in c['cities']:
                c['cities'].append(ccity)
            if name not in c['sheet_names']:
                c['sheet_names'].append(name)
            if period_re.search(name) and 'every 10 days' not in c['note']:
                c['note'] = 'October: billed every 10 days (set on its bundles later)'

    # ---- October bill lines: one row per city + customer + billed service, decoded into base item + temperature +
    # pricing basis + add-ons + total. The bills carry amounts only: a quantity is needed to work out a unit rate.
    who = {}   # bill name -> customer name
    for c in customers:
        for n in c['sheet_names']:
            who[n] = c['name']
    a_key = {(a['category'], a['name']): a['key'] for a in addons}
    b_key = {(b['category'], b['name']): b['key'] for b in bases}
    P = {x['name']: x['key'] for x in pricing}

    def amount(v):
        try:
            return round(float(str(v).replace(',', '')), 2)
        except ValueError:
            return 0.0

    bill_lines = []

    def add(city, bill_name, value, cat, service, mode='', base='', ads=(), qty='', note='', inter=False):
        if not amount(value):
            return
        city = CITY_ALIAS.get(city.lower(), city)
        bill_lines.append({'key': f'L{len(bill_lines) + 1:03d}', 'city': city,
                           'customer': who.get(bill_name, bill_name), 'bill_name': bill_name, 'service': service,
                           'category': cat, 'base': b_key.get((cat, base), ''), 'temp': '', 'mode': P.get(mode, ''),
                           'addons': [a_key[(cat, a)] for a in ads], 'total': amount(value), 'qty': qty,
                           'note': note, 'comment': '', 'confirmed': False})
        per = re.search(r'\((\d{1,2})(?:st|nd|rd|th)?(?:\s+[A-Za-z]{3})?\s*-\s*(\d{1,2})(?:st|nd|rd|th)?', bill_name)
        if per:   # one of several invoices in the month (e.g. every 10 days)
            bill_lines[-1]['period'] = f'{int(per.group(1))}–{int(per.group(2))}'
        if cat == 'T':   # inter-city: from the billing city; to city and estimated km to be filled in
            bill_lines[-1].update(inter=inter, from_city=city if inter else '', to_city='', est_km='')

    SPLIT = {2: ('Inter-city · Dedicated per km', 'Month', True), 3: ('Inter-city · Per trip (ad hoc)', 'Trip', True),
             4: ('Intra-city · Dedicated fixed rate', 'Month', False), 5: ('Intra-city · Per trip', 'Trip', False)}
    split_names = set()
    for r in wb.get('Oct Billing', [])[2:]:
        city, name = cell(r, 0), cell(r, 1)
        if not city or not name or city.lower() == 'total':
            continue
        split_names.add((city, name))
        for col, (service, mode, inter) in SPLIT.items():
            if col == 4 and name == 'Go Zero - Mumbai B2C':
                continue   # its breakdown is added below
            note = ''
            if col == 3:
                note = 'Inter-city trip: enter the To city, the estimated km and the number of trips'
            elif col == 5 and name.startswith('Suruchi'):
                note = 'Three equal amounts (236,666 each): looks like a monthly contract billed in thirds, not per trip'
            elif col == 2:
                note = 'Dedicated (on contract) per the bill. Enter the To city and the estimated km (card: 14 FT 37/km, 24 FT 52/km, toll included)'
            add(city, name, cell(r, col), 'T', service, mode, note=note, inter=inter)
    # Go Zero Mumbai B2C: the bill's own breakdown (two dedicated vehicles, toll, extra hours, extra km)
    for value, service, ads, qty in ((80000, 'Dedicated vehicle 1', [], '1'), (90000, 'Dedicated vehicle 2', [], '1'),
                                     (3000, 'Toll, vehicle 1', ['Toll'], ''), (11925, 'Toll, vehicle 2', ['Toll'], ''),
                                     (3900, 'Extra hours', ['Extra hours'], ''), (19836, 'Extra km', ['Extra km'], '')):
        add('Mumbai', 'Go Zero - Mumbai B2C', value, 'T', 'Intra-city · ' + service, 'Month', ads=ads, qty=qty)

    for r in wb.get('Oct Actual Bill', [])[2:]:
        city, name = cell(r, 0), cell(r, 1)
        if not city or not name or city.lower() == 'total':
            continue
        if (city, name) not in split_names:   # the split sheet covers Mumbai and Pune only
            add(city, name, cell(r, 2), 'T', 'Inter-city (dedicated or per trip not stated)', inter=True)
            add(city, name, cell(r, 3), 'T', 'Intra-city (dedicated or per trip not stated)')
        add(city, name, cell(r, 4), 'WH', 'Storage')
        add(city, name, cell(r, 5), 'T', 'Inter-city (to be confirmed)', note='Marked "to be confirmed" in the bill', inter=True)
        add(city, name, cell(r, 6), 'C', 'Dry ice', base='Dry ice')
        add(city, name, cell(r, 7), 'WH', 'Manpower', ads=['Inventory management'],
            note='Picking staff or inventory management? (the bill does not say)')
        add(city, name, cell(r, 8), 'TR', 'Train transportation', base='Train (station to station)')
        if 'matadi' in cell(r, 10).lower():
            add(city, name, re.sub(r'[^\d.]', '', cell(r, 10)), 'WH', 'Matadi charges', ads=['Matadi (loading / unloading labour)'])

    # ---- city rates: item (base + temperature + pricing basis, or an add-on) + rate per city; a blank city = not offered there
    def sheet_row(*parts):
        return next((s_ for s_ in sheet_lines if all(p in s_['text'].lower() for p in parts)), None)

    rate_card = []

    def rate(cat, base_name, temp, mode, addon_name, words, unit, rates=None, source=None, note=None, inter=False):
        row = sheet_row(*words) if words else None
        if rates is None:
            rates = {k: amount(v) for k, v in (row['rates'] if row else {}).items() if amount(v)}
        if not rates:
            return
        rate_card.append({'key': f'R{len(rate_card) + 1:02d}', 'category': cat, 'base': b_key.get((cat, base_name), ''),
                          'temp': temp, 'mode': P.get(mode, ''), 'addon': a_key.get((cat, addon_name), ''), 'unit': unit,
                          'rates': rates, 'source': source or (row['text'] if row else ''),
                          'note': note if note is not None else (row.get('remark', '') if row else ''), 'confirmed': False})
        if cat == 'T':
            veh = next((b for b in bases if b['key'] == rate_card[-1]['base']), {})   # extra km / hour: the vehicle's rates
            rate_card[-1].update(inter=inter, extra_km_rate=veh.get('per_km', ''), extra_hour_rate=veh.get('per_hour', ''))

    # inter-city: a per-km rate; the rate for a trip = estimated km x this rate (the sheet's dedicated rate, also used ad hoc)
    for size in ('14 FT', '24 FT'):
        for mode in ('Month', 'Trip'):
            rate('T', size, 'TF', mode, '', ('primary', size.lower(), 'dedicated'), 'per km', inter=True)
    rate('T', '8 FT', 'TF', 'Month', '', ('secondary', '8 ft', 'vehicle and driver'), 'per vehicle per month')
    rate('T', 'Tata Ace', 'TA', 'Month', '', ('secondary', 'tata ace', 'vehicle and driver'), 'per vehicle per month')
    rate('T', '8 FT', 'TF', 'Trip', '', ('secondary', '8 ft', 'per trip'), 'per trip')
    rate('T', '14 FT', 'TF', 'Trip', '', ('secondary', '14 ft', 'per trip'), 'per trip')
    rate('T', 'Tata Ace', 'TA', 'Trip', '', ('secondary', 'dry vehicle', 'per trip'), 'per trip')
    for size, amt, tmp in (('14 FT', 9000, 'TC'), ('8 FT', 6500, 'TA'), ('10 FT', 8000, 'TC')):   # Bombay Sweets' October per-trip rates
        rate('T', size, tmp, 'Trip', '', None, 'per trip', rates={'Mumbai': float(amt)},
             source="Bombay Sweets' October rates (replace with the rack rate)", note='Not in the rate sheet')
    for base_name, temp, words in (('8 FT', 'TF', '8 ft'), ('Tata Ace', 'TA', 'tata ace')):
        # delivery boy on a dedicated vehicle: the sheet's "driver and delivery boy" rate less its "vehicle and driver" rate
        with_boy, without = sheet_row('secondary', words, 'delivery'), sheet_row('secondary', words, 'vehicle and driver')
        if with_boy and without:
            rate('T', base_name, temp, 'Month', 'Delivery boy', None, 'per person per month',
                 rates={k: amount(v) - amount(without['rates'].get(k)) for k, v in with_boy['rates'].items()
                        if amount(v) and amount(without['rates'].get(k))},
                 source=with_boy['text'] + ' (less the vehicle and driver rate)', note=with_boy.get('remark', ''))
    for temp, words in (('TF', 'frozen'), ('TC', 'chiller'), ('TA', 'dry storage')):
        rate('WH', 'Pallet', temp, 'Month', '', (words, 'per pallet'), 'per pallet per month')
        rate('WH', 'CFT', temp, 'Month', '', (words, 'per cft'), 'per CFT per month')
        rate('WH', 'Sq Ft', temp, 'Month', '', (words, 'sq. ft'), 'per Sq Ft per month')
    rate('WH', '', '', '', 'Inventory management', ('inventory management',), 'per month')
    for ad, w in (('Inward (unloading)', 'inward'), ('Outward (loading)', 'outward')):
        rate('WH', '', '', '', ad, (w, 'per pallet'), 'per pallet')
        rate('WH', '', '', '', ad, (w, 'box'), 'per box')
    rate('C', 'Dry ice', '', '', '', ('dry ice',), 'per kg')
    rate('C', 'Thermocol', '', '', '', ('thermocol',), 'per box')
    rate('C', 'Packaging materials', '', '', '', ('packaging materials',), 'per unit')

    # ---- Cologic's own warehouses (user, 2026-12-06): a city can have more than one (Mumbai: WH_Mum 01 + Bhiwandi, the app's
    # "MumbaiB2B" city). Seeded from the app's own warehouses; an app city whose name starts with a form city belongs to it.
    warehouses = []
    for c in cities:
        ids = {a['id'] for a in app.get('cities', []) if a['id'] == c['app_city_id'] or (c['app_city_id'] != 'new' and a['name'].lower().startswith(c['name'].lower()))}
        for w in [w for w in app.get('warehouses', []) if w['city_id'] in ids]:
            other = w['city_id'] != c['app_city_id']
            app_city = next((a['name'] for a in app['cities'] if a['id'] == w['city_id']), '')
            warehouses.append({'key': f'W{len(warehouses) + 1:02d}', 'name': w['name'], 'city': c['name'], 'app_warehouse_id': w['id'],
                               'app_city_id': w['city_id'], 'alias': c['name'] + ' B2B' if other else '',
                               'note': f'App city {app_city}' if other else '', 'confirmed': False})
        if not any(w['city'] == c['name'] for w in warehouses):   # a city with no warehouse in the app yet (Ahmedabad): a new one, same naming
            warehouses.append({'key': f'W{len(warehouses) + 1:02d}', 'name': f"WH_{c['name'][:3]} 01", 'city': c['name'], 'app_warehouse_id': 'new',
                               'app_city_id': c['app_city_id'], 'alias': '', 'note': 'New warehouse: not in the app yet', 'confirmed': False})

    # ---- storage capacity Cologic has booked in each warehouse (from the market), per storage measure + temperature
    capacity = []
    for c in rate_card:
        if c['category'] == 'WH' and c['temp'] and not any(x['base'] == c['base'] and x['temp'] == c['temp'] for x in capacity):
            capacity.append({'key': f'K{len(capacity) + 1:02d}', 'base': c['base'], 'temp': c['temp'],
                             'cities': {k: '' for k in c['rates']}, 'wh': {w['key']: '' for w in warehouses if w['city'] in c['rates']},
                             'note': '', 'confirmed': False})

    fill_lines(bill_lines, rate_card, b_key, a_key, P)
    attach_extras(bill_lines)
    apply_details(bill_lines, customers, b_key, a_key, P)
    apply_corrections(bill_lines, P)
    # Desi Farm Pune inter-city: a monthly hire of 7 x 24 FT on the 9,000 km bundle, invoiced every 10 days (user, 2026-12-03:
    # km estimated from the totals at the 24 FT rate: about 21,000 km a bill = 7 vehicles x 3,000 km + a few extra km)
    for l in bill_lines:
        if l['customer'] == 'Desi farm' and l['city'] == 'Pune' and l.get('inter') and l['mode'] == P['Month'] and not l.get('parent'):
            km = round(l['total'] / 52)
            l.update(qty='7', est_km='', km_from='')
            l['comment'] = (f'Monthly hire: 7 x 24 FT on the 9,000 km / month bundle, invoiced every 10 days (3,000 km per vehicle per bill). '
                            f'Estimate: {money_(l["total"])} at 52/km = {km:,} km = 7 x 3,000 + {km - 21000:,} extra km')

    # ---- transport items: six components each; the ones the sheet and the October bills show are listed (not editable)
    services = [{'key': 'intra', 'name': 'Intra-city', 'note': 'Within one city'},
                {'key': 'inter', 'name': 'Inter-city', 'note': 'From one city to another; priced per km x the trip\'s km'}]
    incl_km = [{'key': 'KM01', 'name': '3000', 'per': 'month', 'note': ''},
               {'key': 'KMNA', 'name': 'NA', 'note': 'Not applicable'},
               {'key': 'KMANY', 'name': 'Variable', 'note': "Set when the trip is booked (inter-city: the trip's estimated km)"},
               {'key': 'KM02', 'name': '80', 'per': 'day', 'note': ''},
               {'key': 'KM03', 'name': '9000', 'per': 'month', 'note': ''}]
    incl_hours = [{'key': 'HRNA', 'name': 'NA', 'note': 'Not applicable'}, {'key': 'HR02', 'name': '10', 'per': 'day', 'note': ''}]
    t_items = []

    def titem(svc, veh, temp, mode, source, km='', hrs=''):
        if not km:   # included km / hours (user, 2026-12-02): trip = 80 km + 10 hrs a day, month = 3,000 km and no hours;
            # inter-city per trip = Variable km (estimated at booking), no hours; anything else NA
            if svc == 'inter' and mode == P['Trip']:
                km, hrs = 'KMANY', 'HRNA'
            elif mode == P['Trip']:
                km, hrs = 'KM02', 'HR02'
            elif mode == P['Month'] and svc == 'inter':
                km, hrs = 'KM03', 'HRNA'
            elif mode == P['Month']:
                km, hrs = 'KM01', 'HR02'
            else:
                km, hrs = 'KMNA', hrs or 'HRNA'
        hrs = hrs or 'HRNA'
        found = next((x for x in t_items if (x['service'], x['vehicle'], x['temp'], x['mode'], x['incl_km'], x['incl_hours'])
                      == (svc, veh, temp, mode, km, hrs)), None)
        if found:
            if source not in found['source']:
                found['source'] += ', ' + source
            return found['key']
        any_km = svc == 'inter' and mode == P['Trip']   # inter-city per trip: km set at booking, hours not applicable
        t_items.append({'key': f'I{len(t_items) + 1:02d}', 'service': svc, 'vehicle': veh, 'temp': temp, 'mode': mode,
                        'incl_km': km, 'incl_hours': hrs, 'source': source, 'note': '', 'confirmed': False})
        return t_items[-1]['key']

    for c in rate_card:
        if c['category'] == 'T':
            c['item'] = titem('inter' if c.get('inter') else 'intra', c['base'], c['temp'], c['mode'], 'rate card')
    for l in bill_lines:
        if l['category'] == 'T' and l['base'] and not l.get('parent'):
            l['item'] = titem('inter' if l.get('inter') else 'intra', l['base'], l['temp'], l['mode'], 'October bills')
    cust_items = []   # customer + city + transport item: the items each customer takes, from the October lines
    for l in bill_lines:
        if l['category'] == 'T' and l.get('item') and not l.get('parent') and not any(
                (c['customer'], c['city'], c['item']) == (l['customer'], l['city'], l['item']) for c in cust_items):
            cust_items.append({'key': f'CI{len(cust_items) + 1:03d}', 'customer': l['customer'], 'city': l['city'], 'item': l['item'],
                               'note': 'From the October bills', 'confirmed': False})
    for l in bill_lines:
        if l.get('parent') and l['category'] == 'T':
            l['item'] = next((p.get('item', '') for p in bill_lines if p['key'] == l['parent']), '')
    # "Dedicated" = a monthly hire: called Month everywhere (user, 2026-12-03)
    NAMES = [('Intra-city · Dedicated fixed rate', 'Intra-city · Month (fixed rate)'), ('Inter-city · Dedicated per km', 'Inter-city · Month'),
             ('Dedicated vehicle ', 'Month vehicle '), ('(dedicated or per trip not stated)', '(Month or per trip not stated)')]

    def month_words(t):
        t = str(t or '')
        for a, b in NAMES:
            t = t.replace(a, b)
        return re.sub(r'\bdedicated\b', 'monthly', re.sub(r'\bDedicated\b', 'Monthly', t))
    for l in bill_lines:
        for f in ('service', 'comment', 'note'):
            if l.get(f):
                l[f] = month_words(l[f])
    for c in rate_card:
        for f in ('source', 'note', 'unit'):
            if c.get(f):
                c[f] = month_words(c[f])

    return {
        'meta': {'source': os.path.basename(sys.argv[1]) if len(sys.argv) > 1 else '', 'prepared': date.today().isoformat(),
                 'version': 112, 'build': datetime.now().strftime('%Y%m%d%H%M%S'), 'filled_by': ''},
        'cities': cities, 'customers': customers, 'categories': categories,
        'temperatures': temperatures, 'pricing': pricing, 'bases': bases, 'addons': addons, 'bill_lines': bill_lines,
        'rate_card': rate_card, 'capacity': capacity, 'warehouses': warehouses,
        'services': services, 'incl_km': incl_km, 'incl_hours': incl_hours, 't_items': t_items, 'cust_items': cust_items,
        # what a transport bundle includes follows its service and duration (user, 2026-12-02). NA = nothing stated as included:
        # every extra km / hour can be charged; Variable = the billed km already include everything (no extra km)
        'service_terms': [
            {'service': 'intra', 'mode': P['Month'], 'incl_km': 'KM01', 'incl_hours': 'HR02',
             'note': 'Up to 3,000 km a month, then extra km; 10 hours a day cap, then extra hours'},
            {'service': 'intra', 'mode': P['Trip'], 'incl_km': 'KM02', 'incl_hours': 'HR02',
             'note': 'A trip = one day: 80 km and 10 hours, then extra km / hours'},
            {'service': 'inter', 'mode': P['Month'], 'incl_km': 'KM03', 'incl_hours': 'HRNA',
             'note': 'Up to 9,000 km a month, then extra km; hours not stated: delays (loading / unloading, hold-ups) as extra hours'},
            {'service': 'inter', 'mode': P['Trip'], 'incl_km': 'KMANY', 'incl_hours': 'HRNA',
             'note': 'Billed km = the trip km (extras included); delays as extra hours'}],
        'app': {'brands': app['brands'], 'cities': [{'id': c['id'], 'name': c['name']} for c in app['cities']],
                'warehouses': app.get('warehouses', [])},
    }


def money_(v):
    return f'{round(v):,}'


def fill_lines(lines, card, b_key, a_key, P):
    """Prefill the October transport and storage lines with a best guess (base item, temperature, pricing basis,
    quantity) from the city rates, for the team to check. The bills carry only amounts, so quantities are
    back-calculated and every guess says so in its comment."""
    MONTH, TRIP = P['Month'], P['Trip']
    BOY = a_key[('T', 'Delivery boy')]
    V8, V14, V24, ACE = (b_key[('T', n)] for n in ('8 FT', '14 FT', '24 FT', 'Tata Ace'))
    CFT, PALLET = b_key[('WH', 'CFT')], b_key[('WH', 'Pallet')]
    FROZEN, AMBIENT = 'TF', 'TA'
    name = {V8: '8 FT Frozen', V14: '14 FT Frozen', V24: '24 FT Frozen', ACE: 'Tata Ace Ambient'}
    temp_of = {V8: FROZEN, V14: FROZEN, V24: FROZEN, ACE: AMBIENT}

    def rate(base, temp, mode, city, addon='', inter=False):
        c = next((c for c in card if c['base'] == base and c['temp'] == temp and c.get('inter', False) == inter
                  and (inter or c['mode'] == mode) and c['addon'] == addon), None)
        return c['rates'].get(city) if c else None

    def money(v):
        return f'{round(v):,}'

    def monthly_fit(total, city, limit):
        """Closest n x (vehicle [+ delivery boy]) month rate, within the limit (None = any)."""
        best = None
        for base in (V8, ACE):
            veh, boy = rate(base, temp_of[base], MONTH, city), rate(base, temp_of[base], MONTH, city, BOY)
            for with_boy in (False, True):
                if not veh or (with_boy and not boy):
                    continue
                unit = veh + (boy if with_boy else 0)
                for n in range(1, 41):
                    err = abs(total - n * unit) / total
                    if best is None or err < best[0]:
                        best = (err, base, with_boy, n, veh, boy)
        return best if best and (limit is None or best[0] <= limit) else None

    extra_lines = []
    for l in lines:
        city, total, mode = l['city'], l['total'], l['mode']
        if l['category'] == 'WH' and l['service'] == 'Storage':
            # storage: Frozen CFT by the month where the city has a CFT rate, else Frozen pallets by the month
            per_cft, per_pallet = rate(CFT, FROZEN, MONTH, city), rate(PALLET, FROZEN, MONTH, city)
            base, unit, label = (CFT, per_cft, 'CFT') if per_cft else (PALLET, per_pallet, 'pallets')
            if not unit:
                l['comment'] = 'Not filled: no frozen storage rate for this city'
                continue
            qty = total / unit
            l.update(base=base, temp=FROZEN, mode=MONTH, qty=str(round(qty)))
            exact = abs(qty - round(qty)) * unit < 1
            l['comment'] = (f'Estimate: Frozen {"CFT" if base == CFT else "Pallet"} by the month at {money(unit)} -> '
                            f'{"exactly " if exact else "about "}{round(qty):,} {label}'
                            + ('' if exact else '; may mix temperatures, days or overage'))
            continue
        if l['category'] != 'T' or l.get('parent'):
            continue
        if 'to be confirmed' in l['service']:
            l['comment'] = 'Not filled: too little to go on (marked "to be confirmed" in the bill)'
            continue
        if l['bill_name'] == 'Go Zero - Mumbai B2C':   # the bill's own breakdown
            l.update(base=ACE, temp=AMBIENT)
            if 'vehicle 1' in l['service']:
                l['comment'] = 'Estimate: 80,000 = Tata Ace 65,000 + delivery boy 15,000 (the bill shows one amount)'
            elif 'vehicle 2' in l['service']:
                l['comment'] = 'Estimate: vehicle unknown; 90,000 fits no card vehicle (Tata Ace + boy 80,000, 8 FT 1,10,000)'
            else:
                l['comment'] = 'Estimate: on the Tata Ace vehicles above'
            continue
        if l.get('inter'):
            dedicated = 'Dedicated' in l['service']
            base = V24 if dedicated else V14
            per_km = rate(base, FROZEN, '', city, inter=True)
            l.update(base=base, temp=FROZEN, mode=MONTH if dedicated else TRIP, qty='1')
            if per_km:
                l['est_km'] = str(round(total / per_km / 2)); l['km_from'] = 'bill'   # one way (charged both ways)
            l['comment'] = ('Estimate: ' + ('dedicated or per trip not stated, taken as one trip; ' if 'not stated' in l['service']
                                            else 'one dedicated vehicle for the bill; ' if dedicated else 'one trip; ')
                            + f'{name[base]}, one-way km back-calculated at {money(per_km)}/km (trip rate = 2 x km x rate, charged both ways). Enter the To city, km and trips')
            continue
        if l['bill_name'].startswith('Suruchi') and mode == TRIP:   # a monthly contract invoiced every 10 days (three equal amounts)
            l.update(base=V8, temp=FROZEN, mode=MONTH, qty='1')
            l['comment'] = ('Estimate: billed "per trip" but three equal 10-day amounts: one 8 FT Frozen vehicle on a monthly contract, '
                            f'invoiced every 10 days ({money(total)} x 3 = {money(total * 3)} a month); vehicle type unknown')
            continue
        # intra-city: billed as dedicated -> the closest monthly fit; not stated -> monthly only if close (7%), else per trip
        fit = monthly_fit(total, city, None if mode == MONTH else 0.07) if mode in (MONTH, '') else None
        if fit:
            err, base, with_boy, n, veh, boy = fit
            l.update(base=base, temp=temp_of[base], mode=MONTH, qty=str(n))
            how = f'{n} x {name[base]} at {money(veh)}' + (f' + delivery boy {money(boy)}' if with_boy else '')
            l['comment'] = f'Estimate: {how} = {money(n * (veh + (boy if with_boy else 0)))} (bill {money(total)})'
            if with_boy:   # the delivery boy as its own line under the vehicle
                l['gross'] = total
                l['total'] = round(total - n * boy, 2)
                extra_lines.append((l, {'key': '', 'parent': '', 'city': city, 'customer': l['customer'], 'bill_name': l['bill_name'],
                                        'service': 'Delivery boy', 'category': 'T', 'base': base, 'temp': temp_of[base],
                                        'mode': MONTH, 'addons': [BOY], 'total': n * boy, 'qty': str(n), 'note': '',
                                        'comment': 'Estimate: delivery boy at the card rate', 'confirmed': False}))
            continue
        per_trip = rate(V8, FROZEN, TRIP, city)
        l.update(base=V8, temp=FROZEN, mode=TRIP)
        if per_trip:
            l['qty'] = str(round(total / per_trip))
        why = 'not a whole number of monthly vehicles, so taken as per trip; ' if mode == '' else ''
        l['comment'] = f'Estimate: {why}8 FT Frozen, trips back-calculated at the card rate {money(per_trip)}/trip'
    for parent, child in extra_lines:
        lines.insert(lines.index(parent) + 1, child)
    for n, l in enumerate(lines):   # keys stay unique after the inserted lines
        l['key'] = f'L{n + 1:03d}'
    for parent, child in extra_lines:
        child['parent'] = parent['key']


def attach_extras(lines):
    """Billed extras (toll, extra km / hours, Matadi) become sub lines of the line they belong to, as the form does
    when an own-line add-on is picked: the parent's bill amount ("gross") = its own total + its sub lines."""
    def find(pred):
        return next((l for l in lines if pred(l)), None)

    gz = lambda l: l['bill_name'] == 'Go Zero - Mumbai B2C'   # noqa: E731
    v1 = find(lambda l: gz(l) and l['service'].endswith('Dedicated vehicle 1'))
    v2 = find(lambda l: gz(l) and l['service'].endswith('Dedicated vehicle 2'))
    store = find(lambda l: gz(l) and l['category'] == 'WH' and l['service'] == 'Storage')
    for l in lines:
        if l['service'] == 'Manpower' and not l.get('parent'):
            st = find(lambda x: x['bill_name'] == l['bill_name'] and x['city'] == l['city'] and x['service'] == 'Storage' and not x.get('parent'))
            if st:
                l.update(parent=st['key'], service='Inventory management', base=st['base'], temp=st.get('temp', ''), mode=st['mode'], qty='1',
                         comment='Estimate: the bill\'s Manpower, taken as inventory management on the storage above (could be picking staff)')
                st['gross'] = round(st.get('gross', st['total']) + l['total'], 2)
            else:
                l['comment'] = 'No storage line in this bill to attach it to: picking staff? (inventory management goes with monthly storage)'
    for l in lines:
        if not gz(l) or l.get('parent'):
            continue
        parent = (v1 if 'vehicle 1' in l['service'] else v2) if l['category'] == 'T' and l['addons'] and v1 and v2             else store if l['service'] == 'Matadi charges' and store else None
        if not parent:
            continue
        l['parent'] = parent['key']
        l['service'] = l['service'].replace('Intra-city · ', '').replace(', vehicle 1', '').replace(', vehicle 2', '')
        l.update(base=parent['base'], temp=parent.get('temp', ''), mode=parent['mode'])
        if l['category'] == 'T':
            l['inter'] = False
        parent['gross'] = round(parent.get('gross', parent['total']) + l['total'], 2)
    # sub lines sit right under their parent
    kids = [l for l in lines if l.get('parent')]
    for k in kids:
        lines.remove(k)
    for k in kids:
        at = next(i for i, l in enumerate(lines) if l['key'] == k['parent']) + 1
        while at < len(lines) and lines[at].get('parent') == k['parent']:
            at += 1
        lines.insert(at, k)


DETAILS = os.path.join(os.path.dirname(__file__), 'oct_bill_details.json')
# one-way road km of the October inter-city routes (rough estimates, user OK 2026-12-03: "good enough for now").
# Inter-city trips are charged BOTH WAYS: billed km = 2 x these.
ROUTE_KM = [('noida to okhla to mumbai', 1420), ('mumbai to delhi', 1400), ('okhla to aligarh', 150), ('palwal to jaipur', 220),
            ('to vijayawada', 275), ('to vizag', 620), ('kurla to banglore', 985), ('andheri midc to pune', 150), ('cochin to blr', 550),
            ('nashik', 1050), ('hassan to hyderabad', 720), ('hassan to bidadi', 150), ('to bangalore', 2150), ('blr to delhi', 2150),
            ('blr to pune', 985), ('ahmedabad to delhi', 950), ('blr to chennai', 350), ('blr to mumbai', 985)]
CITY_KM = {frozenset(('Mumbai', 'Delhi')): 1400, frozenset(('Delhi', 'Bengaluru')): 2150, frozenset(('Mumbai', 'Bengaluru')): 985}


def route_km(route, city, to_city):
    r = str(route or '').lower()
    km = next((k for pat, k in ROUTE_KM if pat in r), None) or CITY_KM.get(frozenset((city, to_city)))
    return str(km) if km else ''


# the user's checked October transport lines (Downloads/October Transport Bills - Sheet1.csv, 2026-12-03): temperatures
CORRECTIONS = os.path.join(os.path.dirname(__file__), '..', '..', 'forms', 'oct_transport_bills_corrected.csv')


def apply_corrections(lines, P):
    if not os.path.exists(CORRECTIONS):
        return
    import csv
    TEMP = {'Frozen': 'TF', 'Chilled': 'TC', 'Ambient': 'TA'}
    rows = list(csv.DictReader(open(CORRECTIONS, encoding='utf8')))
    n = lambda v: round(float(str(v or '0').replace(',', '') or 0))   # noqa: E731
    used = set()
    hits = 0
    for l in lines:
        if l['category'] != 'T' or l.get('parent'):
            continue
        detail = l.get('source') and l['source'] != 'difference'
        for i, r in enumerate(rows):
            if i in used or not r['Temperature'] or r['Kind'] not in ('trip', 'dedicated', 'summary'):
                continue
            if detail:
                ok = r['From'] == 'Detailed bill' and r['Bill file'] == l['source'] and r['Date'] == l.get('date', '') and n(r['Amount ₹']) == n(l['total'])
            else:
                ok = r['From'] != 'Detailed bill' and r['Customer'] == l['customer'] and r['City'] == l['city'] and r['Item'] == l['service'] \
                    and n(r['Amount ₹']) == n(l['total'])
            if ok:
                used.add(i)
                if TEMP.get(r['Temperature']) and l.get('temp') != TEMP[r['Temperature']]:
                    l['temp'] = TEMP[r['Temperature']]
                    hits += 1
                break
    by_key = {l['key']: l for l in lines}
    for l in lines:   # extras take their line's vehicle, temperature and duration
        p = by_key.get(l.get('parent'))
        if p and l['category'] == 'T' and p['category'] == 'T':
            l.update(base=p.get('base', ''), temp=p.get('temp', ''), mode=p.get('mode', ''))
    print('corrections applied:', hits, 'temperatures')
# customers with more than one billing account: which account each detailed bill belongs to
DETAIL_ACCOUNT = {("Mumbai/Go Zero B2B Mumbai vehicle hire-Oct'26.pdf", 'Mumbai'): 'Go Zero - Mumbai B2B',
                  ("Delhi/Gozero delhi vehicle hire oct'26.pdf", 'Delhi'): 'Go Zero - B2C',
                  ("Delhi/Gozero delhi dryice&TC Oct'26.pdf", 'Delhi'): 'Go Zero - B2C',
                  ("South(BLR+HYD)/GZ B2B HYD Vehicle hire Oct'26.pdf", 'Hyderabad'): 'Go Zero - B2B',
                  ("Train/Go zero B2B SouthTrain Bill - OCT'26.xlsx", 'Bengaluru'): 'Go Zero - B2B'}


def apply_details(lines, customers, b_key, a_key, P):
    """The detailed October bills (oct_bill_details.json, built by oct_bill_details_build.py) replace the summary-sheet
    lines they cover: trips one line each, consumables, handling (carved out of the storage line), train consignments.
    Whatever the summary and the detailed bill disagree on stays as one "difference" line, so the October total is kept."""
    if not os.path.exists(DETAILS):
        return
    items = json.load(open(DETAILS, encoding='utf8'))
    for it in items:
        it['account'] = DETAIL_ACCOUNT.get((it['file'], it['city']), '')
        if not any(c['name'] == it['customer'] for c in customers):   # new customers in the detailed bills
            customers.append({'key': f'C{len(customers) + 1:02d}', 'name': it['customer'], 'accounts': [], 'cities': [it['city']],
                              'app_brand_id': '', 'status': 'new', 'gstin': '', 'sheet_names': [], 'confirmed': False,
                              'note': 'Only in the detailed October bills'})
    TEMP = {'Frozen': 'TF', 'Chilled': 'TC', 'Ambient': 'TA'}
    out, keep_parent = [], {}

    def covers(l, it):
        return l['customer'] == it['customer'] and l['city'] == it['city'] and (not it['account'] or l['bill_name'] == it['account'])

    def group(it):   # which summary lines a detail item replaces
        if it['category'] == 'T' and it['kind'] in ('trip', 'dedicated', 'addon'):
            return 'T'
        if it['category'] == 'TR':
            return 'TR'
        if it['category'] == 'C' or it['kind'] == 'addon':
            return 'MISC'   # consumables, printing, matadi, toll: the summary had them in Dry ice and "to be confirmed"
        return it['kind']

    def sum_group(l):
        svc = l['service']
        if l['category'] == 'T' and 'to be confirmed' in svc:
            return 'MISC'
        if l['category'] == 'C':
            return 'MISC'
        if l['category'] == 'T':
            return 'T-dedicated' if 'Dedicated' in svc or 'Dedicated vehicle' in svc else 'T'
        if l['category'] == 'TR':
            return 'TR'
        if l['category'] == 'WH' and svc == 'Manpower':
            return 'MANPOWER'
        return 'WH'

    groups = {}
    for it in items:
        g = group(it)
        if g == 'T' and it['kind'] == 'dedicated':
            g = 'T+dedicated'
        k = (it['customer'], it['city'], it['account'])
        groups.setdefault(k, set()).add(g)
    removed = {}
    keep = []
    for l in lines:
        hit = None
        for (cust, city, acct), gs in groups.items():
            if l['customer'] == cust and l['city'] == city and (not acct or l['bill_name'] == acct) and l.get('parent')                     and cust == 'Delicious Gourmet' and l['service'] == 'Inventory management' and 'MISC' in gs:
                hit = (cust, city, acct, 'MISC')   # the summary's "Manpower" for Delicious is train packing (thermocol boxes)
                par = next((x for x in lines if x['key'] == l['parent']), None)
                if par and par.get('gross') is not None:
                    par['gross'] = round(par['gross'] - l['total'], 2)
                break
            if l['customer'] == cust and l['city'] == city and (not acct or l['bill_name'] == acct) and not l.get('parent'):
                sg = sum_group(l)
                if sg in gs or (sg == 'T-dedicated' and 'T+dedicated' in gs) or (sg == 'T' and 'T+dedicated' in gs) \
                        or (sg == 'MANPOWER' and cust == 'Delicious Gourmet' and 'MISC' in gs):
                    hit = (cust, city, acct, 'MISC' if sg == 'MANPOWER' else 'T' if sg.startswith('T') else sg)
                    break
        if hit:
            removed[hit] = removed.get(hit, 0) + l['total'] + (0 if l.get('parent') else sum(c['total'] for c in lines if c.get('parent') == l['key']))
            for c in lines:
                if c.get('parent') == l['key']:
                    c['_drop'] = True
            continue
        keep.append(l)
    keep = [l for l in keep if not l.get('_drop')]
    added = {}
    n = [0]

    def new_line(it, **kw):
        n[0] += 1
        acct = it['account'] or next((l['bill_name'] for l in lines if l['customer'] == it['customer'] and l['city'] == it['city']), it['customer'])
        base = dict({'key': f'D{n[0]:04d}', 'city': it['city'], 'customer': it['customer'], 'bill_name': acct, 'category': it['category'],
                     'base': '', 'temp': '', 'mode': '', 'addons': [], 'total': it.get('amount') or 0, 'qty': '', 'note': '',
                     'comment': '', 'confirmed': False, 'date': it.get('date', ''), 'source': it['file']}, **kw)
        base['comment'] = '; '.join(x for x in (it.get('note', ''), it.get('date', '')) if x)
        return base

    trips_by_day = {}
    for it in items:
        g = group(it)
        kg = (it['customer'], it['city'], it['account'], 'T' if g.startswith('T') else g)
        if it['kind'] in ('trip', 'dedicated'):
            veh = b_key.get(('T', it['vehicle']), b_key[('T', 'Not stated')])
            l = new_line(it, service=it.get('route') or 'Trip', base=veh, temp=TEMP[it['temp']], mode=P[it['mode']],
                         qty=str(it['qty']) if it['kind'] == 'trip' else '1', inter=it['service'] == 'inter',
                         note='Dedicated: ' + it['note'] if it['kind'] == 'dedicated' else '')
            if it['service'] == 'inter':
                est = route_km(it.get('route', ''), it['city'], it.get('to_city', ''))   # one way; charged both ways
                l.update(from_city=it['city'], to_city=it.get('to_city', ''), est_km=est, km_from='estimate' if est else '')
            out.append(l)
            trips_by_day.setdefault((it['customer'], it['city'], it.get('date')), l)
        elif it['kind'] == 'addon' and it['category'] == 'T':
            parent = trips_by_day.get((it['customer'], it['city'], it.get('date'))) if it['name'] != 'Toll' else \
                next((x for x in out if x['customer'] == it['customer'] and x['city'] == it['city'] and x['mode'] == P['Month']), None)
            l = new_line(it, service=it['name'], addons=[a_key[('T', it['name'])]], qty=str(it['qty']))
            if parent:
                l.update(parent=parent['key'], base=parent['base'], temp=parent['temp'], mode=parent['mode'], inter=parent.get('inter', False))
                parent['gross'] = round(parent.get('gross', parent['total']) + l['total'], 2)
            out.append(l)
        elif it['kind'] == 'dedicated_km':
            ded = next((l for l in keep if l['customer'] == it['customer'] and l['city'] == it['city'] and l['category'] == 'T'
                        and 'Dedicated' in l['service'] and not l.get('parent')), None)
            if ded:
                ded['comment'] = (it['note'] + '. ' + ded.get('comment', '')).strip()
            continue
        elif it['category'] == 'TR':
            if it['kind'] == 'train':
                l = new_line(it, service=it.get('route', 'Train'), base=b_key[('TR', 'Train (station to station)')],
                             qty=str(it['qty']) if it.get('qty') else '')
                out.append(l)
                trips_by_day[('TR', it['customer'], it['city'], it.get('date'), it.get('route', '').split(' to ')[-1])] = l
            else:
                dest = it.get('route', '').replace('to ', '')
                parent = trips_by_day.get(('TR', it['customer'], it['city'], it.get('date'), dest))
                l = new_line(it, service=it['name'] + (' · ' + it.get('note') if it.get('note') else ''), addons=[a_key[('TR', it['name'])]], qty='1')
                if parent:
                    l.update(parent=parent['key'], base=parent['base'])
                    parent['gross'] = round(parent.get('gross', parent['total']) + l['total'], 2)
                out.append(l)
        elif it['kind'] == 'consumable':
            l = new_line(it, service=it['name'] + (' (' + it['note'] + ')' if it.get('note') else ''), base=b_key.get(('C', it['name']), ''),
                         qty=str(it['qty']) if it.get('qty') is not None else '')
            out.append(l)
        elif it['kind'] == 'handling' or (it['kind'] == 'addon' and it['category'] == 'WH'):
            store = next((l for l in keep if l['customer'] == it['customer'] and l['city'] == it['city'] and l['category'] == 'WH'
                          and l['service'] == 'Storage' and not l.get('parent')), None)
            l = new_line(it, service=it['name'], addons=[a_key[('WH', it['name'])]], qty=str(it['qty']) if it.get('qty') is not None else '')
            if store:   # carved out of the storage amount (the summary's storage figure included it)
                l.update(parent=store['key'], base=store['base'], temp=store.get('temp', ''), mode=store['mode'])
                store['gross'] = store.get('gross', store['total'])
                if it['kind'] == 'handling':
                    store['total'] = round(store['total'] - l['total'], 2)
                    kg = None
                else:
                    store['gross'] = round(store['gross'] + l['total'], 2)
            out.append(l)
        if kg is not None and it['kind'] not in ('dedicated_km',):
            added[kg] = added.get(kg, 0) + (it.get('amount') or 0)
    # summary vs detailed bill: one difference line per group, so the October total stays the summary's
    for k in sorted(set(removed) | set(added), key=str):   # sorted: the same keys on every build
        diff = round(removed.get(k, 0) - added.get(k, 0), 2)
        if abs(diff) >= 1:
            cust, city, acct, g = k
            cat = {'T': 'T', 'TR': 'TR', 'MISC': 'C'}.get(g, 'WH')
            n[0] += 1
            out.append({'key': f'D{n[0]:04d}', 'city': city, 'customer': cust, 'bill_name': acct or cust, 'category': cat,
                        'service': 'Difference: summary sheet vs detailed bill', 'base': '', 'temp': '', 'mode': '', 'addons': [],
                        'total': diff, 'qty': '', 'note': ('The summary sheet has ' + ('more' if diff > 0 else 'less') + ' than the detailed bill: to review'),
                        'comment': '', 'confirmed': False, 'source': 'difference'})
    lines[:] = keep + out
    # keys and parent links: one sequence
    ren = {}
    for i, l in enumerate(lines):
        ren[l['key']] = f'L{i + 1:03d}'
    for l in lines:
        l['key'] = ren[l['key']]
        if l.get('parent'):
            l['parent'] = ren.get(l['parent'], l['parent'])
    # sub lines right under their parent
    kids = [l for l in lines if l.get('parent')]
    for k in kids:
        lines.remove(k)
    for k in kids:
        at = next((i for i, l in enumerate(lines) if l['key'] == k['parent']), len(lines) - 1) + 1
        while at < len(lines) and lines[at].get('parent') == k['parent']:
            at += 1
        lines.insert(at, k)


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    wb = read_workbook(sys.argv[1])
    app = app_data()
    data = build(wb, app)
    # customers imported into CoLo (master data table 4, 2026-12-06) are linked by their code, whatever their bill names say
    by_code = {b['customer_code']: b['id'] for b in app.get('brands', []) if b.get('customer_code')}
    for c in data['customers']:
        if c['key'] in by_code:
            c['app_brand_id'], c['status'] = by_code[c['key']], 'linked'
    # every run is a fresh build (the form is rebuilt from the sources on each instruction; nothing is kept from the browser),
    # unless --keep-build is given
    if os.path.exists(sys.argv[2]) and '--keep-build' in sys.argv:
        m = re.search(r'"build": "(\d+)"', open(sys.argv[2], encoding='utf8').read())
        if m:
            data['meta']['build'] = m.group(1)
    # the user's edits in the form (exported from the browser before each rebuild) are re-applied when the new form opens
    edits_path = os.path.join(os.path.dirname(os.path.abspath(sys.argv[2])), 'price_book_user_edits.json')
    if os.path.exists(edits_path):
        data['user_edits'] = json.load(open(edits_path, encoding='utf8'))
    tpl = open(os.path.join(os.path.dirname(__file__), 'price_book_form_template.html'), encoding='utf8').read()
    html = tpl.replace('/*__DATA__*/null', json.dumps(data, ensure_ascii=False).replace('</', '<\\/'))
    os.makedirs(os.path.dirname(os.path.abspath(sys.argv[2])), exist_ok=True)
    open(sys.argv[2], 'w', encoding='utf8').write(html)
    # the master data review page (sheet view of the CoLo tables) sits next to the form: http://127.0.0.1:8765/master_data_review.html
    review = os.path.join(os.path.dirname(__file__), 'master_data_review.html')
    if os.path.exists(review):
        open(os.path.join(os.path.dirname(os.path.abspath(sys.argv[2])), 'master_data_review.html'), 'w', encoding='utf8').write(open(review, encoding='utf8').read())
    print(f"Wrote {sys.argv[2]}: {len(data['cities'])} cities, {len(data['customers'])} customers, "
          f"{len(data['categories'])} categories, {len(data['bill_lines'])} bill lines, {len(data['rate_card'])} rate card entries, {len(data['bases'])} base items, "
          f"{len(data['addons'])} add-ons")


if __name__ == '__main__':
    main()
