"""One-off: turn the detailed October 2026 bills (zip from the billing team) into line items for the price book form.

    python oct_bill_details_build.py <folder with the unzipped bills> [out.json]

Excel bills are read row by row; the PDF bills (few rows each) are typed in below from their text.
Each item: customer / city (as in the form), category T (transport) / C (consumables) / WH (handling) / TR (train),
kind, vehicle, temperature, service (intra / inter), route, quantity, unit, rate, amount, file, note.
"""
import json
import os
import re
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(__file__))
import price_book_form as pbf   # noqa: E402  (stdlib xlsx reader)

SRC = sys.argv[1]
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(__file__), 'oct_bill_details.json')
items = []
CUR = None   # the bill row being read (sheet + text), kept on every item made from it


def xl_date(v):
    s = str(v).strip()
    if re.fullmatch(r'\d{5}(\.0)?', s):
        return (date(1899, 12, 30) + timedelta(days=int(float(s)))).isoformat()
    m = re.match(r'(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})', s)
    return f'{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}' if m else s


def money(v):
    try:
        return round(float(str(v).replace(',', '').strip()), 2)
    except ValueError:
        return None


# vehicles as named in the bills -> the form's vehicles (rate decides when the bill names none)
def vehicle_of(text, amount=None):
    t = str(text or '').lower().replace(' ', '')
    if 'tataace' in t or t == 'ace':
        return 'Tata Ace'
    if '407' in t or '1mt' in t or 'bolero' in t or 'boloro' in t:   # all the 8 FT class (user, 2026-12-02)
        return '8 FT'
    for ft in ('24', '18', '14', '10'):
        if ft + 'ft' in t or ft + 'feet' in t:
            return f'{ft} FT'
    return ''


def inferred(amount):
    """No vehicle in the bill: the per-trip rate says which class it was (noted on the line)."""
    if amount is None:
        return ''
    if amount <= 4000:
        return 'Tata Ace'
    if amount <= 7000:
        return '8 FT'
    if amount <= 12000:
        return '14 FT'
    return ''


def trip(file, customer, city, d, route, amount, vehicle='', service='intra', temp='Frozen', to_city='', note='', mode='Trip'):
    v = vehicle_of(vehicle, amount) if vehicle else ''
    why = ''
    if not v and service == 'intra':
        v = inferred(amount)
        why = 'vehicle not named in the bill: inferred from the rate'
    if not v:
        v = 'Not stated'
    if v == 'Tata Ace':   # Tata Ace trips are ambient (user, 2026-12-02)
        temp = 'Ambient'
    _add({'file': file, 'customer': customer, 'city': city, 'category': 'T', 'kind': 'trip', 'service': service,
                  'vehicle': v, 'temp': temp, 'mode': mode, 'date': xl_date(d), 'route': route, 'to_city': to_city,
                  'qty': 1, 'unit': 'trips', 'rate': amount, 'amount': amount, 'note': '; '.join(x for x in (why, note) if x)})


def other(file, customer, city, category, kind, name, qty, unit, rate, amount, d='', note='', route=''):
    _add({'file': file, 'customer': customer, 'city': city, 'category': category, 'kind': kind, 'name': name,
                  'date': xl_date(d), 'route': route, 'qty': qty, 'unit': unit, 'rate': rate, 'amount': amount, 'note': note})


def _add(it):
    if CUR:
        it['bill_sheet'], it['bill_text'] = CUR
    items.append(it)


def cell_text(v):
    t = str(v).strip()
    if re.fullmatch(r'\d{5}(\.0)?', t) and 40000 < float(t) < 50000:   # an Excel date
        d = date(1899, 12, 30) + timedelta(days=int(float(t)))
        return d.strftime('%d-%m-%Y')
    if re.fullmatch(r'-?\d+\.\d+', t):
        return f'{float(t):.2f}'.rstrip('0').rstrip('.')
    return t


def row_text(r, header):
    out = []
    for i, v in enumerate(r):
        t = cell_text(v)
        if t:
            h = header[i] if header and i < len(header) and header[i] else ''
            out.append(f'{h}: {t}' if h else t)
    return ' | '.join(out)


def is_header(r):
    vals = [str(v).strip() for v in r if str(v).strip()]
    return len(vals) >= 3 and not any(re.fullmatch(r'-?[\d.,]+', v) for v in vals)


def rows(path, sheet=None):
    """The rows of one sheet (all sheets when none is named); while a row is being used, CUR holds its text."""
    global CUR
    wb = pbf.read_workbook(os.path.join(SRC, path))
    for name, rs in wb.items():
        if sheet is not None and name != sheet:
            continue
        header = None
        for r in rs:
            if is_header(r):
                header = [str(v).strip() for v in r]
            CUR = (name, row_text(r, header))
            yield r
    CUR = None


def cell(r, i):
    return str(r[i]).strip() if i < len(r) and r[i] is not None else ''


# ---------------- Mumbai
F = "Mumbai/Andros Mumbai Oct'26.xlsx"; C = 'Andros Foods India Pvt Ltd'
trip(F, C, 'Mumbai', '46304', 'Andros Boisar to Chandivali', 6000)
trip(F, C, 'Mumbai', '46311', 'Manor to Santacruz, Powai', 6000, note='two-point delivery')
other(F, C, 'Mumbai', 'T', 'addon', 'Additional drop point', 1, 'drops', 1000, 1000, '46311', 'two-point delivery: additional 1,000 charged')
sec = None
for r in rows(F, 'Inward & Outward'):
    if cell(r, 0) in ('Inward', 'Outward'):
        sec = cell(r, 0)
    elif re.fullmatch(r'\d{5}', cell(r, 0)):
        other(F, C, 'Mumbai', 'WH', 'handling', 'Inward (unloading)' if sec == 'Inward' else 'Outward (loading)',
              money(r[2]), 'boxes', money(r[3]), money(r[4]), r[0])

F = "Mumbai/Bombay Sweets Oct'2026.xlsx"; C = 'Bombay Sweets'
for r in rows(F, 'Secondary vehicle hire'):
    if re.fullmatch(r'\d{5}', cell(r, 0)):
        if money(r[4]) == 12000 and 'Taloja to Panvel' in cell(r, 1):   # two drops (Panvel, Andheri): 14 FT 9,000 + 3,000 for the extra drop
            trip(F, C, 'Mumbai', r[0], cell(r, 1), 9000, vehicle=cell(r, 3), temp='Chilled', note='two drops: billed 12,000')
            other(F, C, 'Mumbai', 'T', 'addon', 'Additional drop point', 1, 'drops', 3000, 3000, r[0], 'second drop (Andheri)')
            continue
        v = cell(r, 3)
        trip(F, C, 'Mumbai', r[0], cell(r, 1), money(r[4]), vehicle=v, temp='Chilled' if ('14' in v or '10' in v) else 'Ambient')   # 14 FT and 10 FT run chilled (user)
trip(F, C, 'Mumbai', '46321', 'Mumbai to Delhi', 105000, vehicle='14ft', service='inter', temp='Chilled', to_city='Delhi',   # T-14 is chilled (user)
     note='Already billed mid October')

F = "Mumbai/Delicious Mumbai Billing Oct'26.xlsx"; C = 'Delicious Gourmet'
sec = None
for r in rows(F, 'dry Ice & TC'):
    if cell(r, 0) in ('Dry Ice', 'TC Boc'):
        sec = cell(r, 0)
    elif re.fullmatch(r'\d{5}', cell(r, 0)):
        if sec == 'Dry Ice':
            other(F, C, 'Mumbai', 'C', 'consumable', 'Dry ice', money(r[2]), 'kg', money(r[3]), money(r[4]), r[0],
                  'the sheet labels these "prot (Revro)": same figures as Revro\'s bill')
        else:
            other(F, C, 'Mumbai', 'C', 'consumable', 'Thermocol', money(r[2]), 'boxes', money(r[3]), money(r[4]), r[0])
sec = None
for r in rows(F, 'In & Out'):
    if cell(r, 0) in ('Inward', 'Outward'):
        sec = cell(r, 0)
    elif re.fullmatch(r'\d{5}', cell(r, 0)):
        other(F, C, 'Mumbai', 'WH', 'handling', 'Inward (unloading)' if sec == 'Inward' else 'Outward (loading)',
              money(r[2]), 'boxes', money(r[3]), money(r[4]), r[0])
for r in rows(F, 'Train Packing'):
    if re.fullmatch(r'\d{5}', cell(r, 0)):
        other(F, C, 'Mumbai', 'C', 'consumable', 'Packaging materials', money(r[2]), 'thermocol boxes', money(r[3]), money(r[4]), r[0],
              'train packing (thermocol box packed)')
other(F, C, 'Mumbai', 'C', 'consumable', 'Printing and stationery', 1, 'lot', 500, 500, '46326')

F = "Mumbai/Desi Farm Mumbai Vehicle Km October 2026.xlsx"
_add({'file': F, 'customer': 'Desi farm', 'city': 'Mumbai', 'category': 'T', 'kind': 'dedicated_km', 'service': 'intra',
              'vehicle': 'Not stated', 'temp': 'Frozen', 'mode': 'Month', 'route': 'Kamothe to Kalyan', 'km': 3948, 'package_km': 3000,
              'extra_km': 948, 'note': 'Dedicated vehicle: km log only (no amount in this file); package 3,000 km / month, 948 extra km'})

F = "Mumbai/Fidelo Mum Vehicle hire oct'26.pdf"; C = 'Fidelo Farms Private Limited'
for d, route in (('08/10/2026', 'Kurla to Bhiwandi'), ('23/10/2026', 'Andheri to Bhiwandi'), ('23/10/2026', 'Andheri MIDC to M6 Zomato'),
                 ('26/10/2026', 'Adisha Bhiwandi to M6 Zomato')):
    trip(F, C, 'Mumbai', d, route, 6500)
F = "Mumbai/Fitamore Vehicle hire- Oct'26.pdf"
for d in ('10/10/2026', '13/10/2026'):
    trip(F, 'Fitamore', 'Mumbai', d, 'Blueocean Bhiwandi to M6 Zomato', 6000)
F = "Mumbai/Go Zero B2B Mumbai vehicle hire-Oct'26.pdf"; C = 'Go Zero Ice Cream'
for d, route, v, a in (('01/10/2026', 'Adisa Bhiwandi to Chandivali Genex', '14ft', 9000), ('10/10/2026', 'Adisa Bhiwandi to Chandivali Genex', '14ft', 9000),
                       ('17/10/2026', 'Bhiwandi Cologic to Chandivali Cologic', '14ft', 9000), ('24/10/2026', 'Bhiwandi Cologic to Chandivali Cologic', '14ft', 9000),
                       ('27/10/2026', 'Adisha Bhiwandi to M6 Zomato', '1mt', 6500)):
    trip(F, C, 'Mumbai', d, route, a, vehicle=v, note='Go Zero B2B')

F = "Mumbai/Guttsy Mumbai Oct'2026.xlsx"; C = 'Guttsy'
for r in rows(F, 'Vehicle Hire'):
    if re.fullmatch(r'\d{5}', cell(r, 0)):
        inter = 'Primary' in [cell(r, i) for i in range(len(r))]
        dest = 'Bengaluru' if 'Banglore' in cell(r, 1) else 'Pune' if 'Pune' in cell(r, 1) else ''
        trip(F, C, 'Mumbai', r[0], cell(r, 1), money(r[4]), vehicle=cell(r, 3), service='inter' if inter else 'intra', to_city=dest,
             note=cell(r, 5))

F = "Mumbai/High time Food Mum Oct'26.xlsx"; C = 'High Time Food'
sec = None
for r in rows(F, 'Inward & Outward'):
    if cell(r, 0).startswith(('Inward', 'Outward')):
        sec = cell(r, 0)[:6]
    elif re.fullmatch(r'\d{5}', cell(r, 0)):
        other(F, C, 'Mumbai', 'WH', 'handling', 'Inward (unloading)' if sec == 'Inward' else 'Outward (loading)',
              money(r[2]), 'boxes', money(r[4]), money(r[5]), r[0])
for r in rows(F, 'Dry Ice & TC'):
    if re.fullmatch(r'\d{5}', cell(r, 0)):
        other(F, C, 'Mumbai', 'C', 'consumable', 'Dry ice', money(r[2]), 'kg', money(r[4]), money(r[5]), r[0])

F = "Mumbai/Ittusa Oct'2026.pdf"
for d, a, n in (('01/10/2026', 4000, ''), ('06/10/2026', 4000, ''), ('13/10/2026', 0, 'Delivery not completed (driver issue): not charged'),
                ('21/10/2026', 4000, ''), ('28/10/2026', 4000, '')):
    trip(F, 'Ittusa', 'Mumbai', d, 'Goregaon to Mumbai local', a, vehicle='Tata Ace', note=n)

F = "Mumbai/Paul & Mike Mumbai Oct'2026.xlsx"; C = 'Paul and Mike (Synthite)'
for r in rows(F, 'Vehicle Hire'):
    if re.fullmatch(r'\d{5}', cell(r, 0)):
        trip(F, C, 'Mumbai', r[0], cell(r, 1), money(r[3]))
for r in rows(F, 'dry Ice & TC'):
    if re.fullmatch(r'\d{5}', cell(r, 0)):
        other(F, C, 'Mumbai', 'C', 'consumable', 'Dry ice', money(r[2]), 'kg', money(r[3]), money(r[4]), r[0])

trip("Mumbai/Pleasure Vehicle hire oct'26.pdf", 'Pleasure', 'Mumbai', '24/10/2026', 'Blinkit Bhiwandi to Navi Mumbai', 5000, vehicle='1mt',
     note='New customer (not in the October summary)')

F = "Mumbai/Revro Prot Mumbai Billing Oct'26.xlsx"; C = 'SEASPIRE PRIVATE LIMITED'
sec = None
for r in rows(F, 'dry Ice & TC'):
    if cell(r, 0) in ('Dry Ice', 'TC Boc'):
        sec = cell(r, 0)
    elif re.fullmatch(r'\d{5}', cell(r, 0)):
        if sec == 'Dry Ice':
            other(F, C, 'Mumbai', 'C', 'consumable', 'Dry ice', money(r[2]), 'kg', money(r[3]), money(r[4]), r[0])
        else:
            other(F, C, 'Mumbai', 'C', 'consumable', 'Thermocol', money(r[2]), 'boxes', money(r[3]), money(r[4]), r[0])
sec = None
for r in rows(F, 'In & Out'):
    if cell(r, 0) in ('Inward', 'Outward'):
        sec = cell(r, 0)
    elif re.fullmatch(r'\d{5}', cell(r, 0)):
        other(F, C, 'Mumbai', 'WH', 'handling', 'Inward (unloading)' if sec == 'Inward' else 'Outward (loading)',
              money(r[2]), cell(r, 5).lower() == 'tc' and 'TC boxes' or 'boxes', money(r[3]), money(r[4]), r[0])
other(F, C, 'Mumbai', 'WH', 'addon', 'Matadi (loading / unloading labour)', 1, 'lot', 2000, 2000, '46295')

F = "Mumbai/Sheetal Ice Cream mum vehicle hire oct'26.xlsx"; C = 'Sheetal Cool Products Ltd'
for r in rows(F):
    if re.fullmatch(r'\d{5}', cell(r, 0)):
        trip(F, C, 'Mumbai', r[0], cell(r, 1), money(r[4]), vehicle=cell(r, 3), note='ad hoc vehicle deployed')

F = "Mumbai/Shri Krishna Enterprice Working.xlsx"; C = 'Shree Krishna Enterprises (Blinkit)'
_add({'file': F, 'customer': C, 'city': 'Mumbai', 'category': 'T', 'kind': 'dedicated', 'service': 'intra',
              'vehicle': '8 FT', 'temp': 'Chilled', 'mode': 'Month', 'route': 'Blinkit dark stores (daily)',
              'qty': 1940, 'unit': 'km', 'rate': 36.66, 'amount': round(1940 * 36.66, 2), 'km': 1796, 'package_km': 1940,
              'note': 'Chiller Bolero 2.0, dedicated: billed on the minimum-guarantee 1,940 km x 36.66 (1,796 km actually run)'})
other(F, C, 'Mumbai', 'T', 'addon', 'Toll', 1, 'lot', 2160, 2160, '', 'toll at actuals on the dedicated vehicle')
trip(F, C, 'Mumbai', '46319', 'Amazon to Dombivali', 5000, vehicle='Bolero', temp='Chilled', note='ad hoc vehicle deployed')

F = "Mumbai/Vega Mumbai Oct'2026.xlsx"; C = 'Vega Industries (Soyfit)'
for r in rows(F, 'dry Ice & TC'):
    if re.fullmatch(r'\d{5}', cell(r, 0)):
        other(F, C, 'Mumbai', 'C', 'consumable', 'Dry ice', money(r[2]), 'kg', money(r[3]), money(r[4]), r[0])
other(F, C, 'Mumbai', 'C', 'consumable', 'Printing and stationery', 1, 'lot', 1000, 1000, '46326')
other(F, C, 'Mumbai', 'C', 'consumable', 'Packaging materials', 1, 'tape', 37, 37, '46326', 'packing tape')

F = "Mumbai/Very Berry Mum Billing Oct'26.xlsx"; C = 'Very Berry Fruits LLP'
for r in rows(F, 'Vehicle Hire'):
    if re.fullmatch(r'\d{5}', cell(r, 0)):
        trip(F, C, 'Mumbai', r[0], cell(r, 1), money(r[3]))
sec = None
for r in rows(F, 'Inward & Outward'):
    if cell(r, 0) in ('Inward', 'Outward'):
        sec = cell(r, 0)
    elif re.fullmatch(r'\d{5}', cell(r, 0)):
        other(F, C, 'Mumbai', 'WH', 'handling', 'Inward (unloading)' if sec == 'Inward' else 'Outward (loading)',
              money(r[2]), 'TC boxes' if 'TC' in cell(r, 3) else 'boxes', money(r[4]), money(r[5]), r[0])
for r in rows(F, 'Dry Ice & TC'):
    if re.fullmatch(r'\d{5}', cell(r, 0)):
        other(F, C, 'Mumbai', 'C', 'consumable', 'Dry ice', money(r[2]), 'kg', money(r[3]), money(r[4]), r[0])
other(F, C, 'Mumbai', 'C', 'consumable', 'Printing and stationery', 1, 'lot', 500, 500, '46330')

# ---------------- Delhi
F = "Delhi/Apsara delhi dry ice oct'26.pdf"
for d, kg, a in (('01/10/2026', 10, 350), ('08/10/2026', 60, 2100), ('20/10/2026', 64, 2240)):
    other(F, 'Apsara', 'Delhi', 'C', 'consumable', 'Dry ice', kg, 'kg', 35, a, d)
F = "Delhi/Apsara delhi vehicle hire oct'26.pdf"
for d in ('08/10/2026', '08/10/2026', '20/10/2026', '20/10/2026'):
    trip(F, 'Apsara', 'Delhi', d, 'Okhla to dark store', 3700)
F = "Delhi/Dil food delhi Vehicle Hire Oct'26.pdf"; C = 'Tova Foods Private Limited'
trip(F, C, 'Delhi', '02/10/2026', 'Okhla to NCR', 8000)
trip(F, C, 'Delhi', '03/10/2026', 'Okhla to Gurgaon', 7000)
trip(F, C, 'Delhi', '07/10/2026', 'Okhla to Delhi NCR', 8000)
trip(F, C, 'Delhi', '12/10/2026', 'Noida to Okhla to Mumbai', 117000, service='inter', to_city='Mumbai')
F = "Delhi/Gozero delhi dryice&TC Oct'26.pdf"; C = 'Go Zero Ice Cream'
other(F, C, 'Delhi', 'C', 'consumable', 'Dry ice', 65, 'kg', 30, 1950, '09/10/2026')
other(F, C, 'Delhi', 'C', 'consumable', 'Thermocol', 3, 'boxes', 400, 1200, '09/10/2026')
other(F, C, 'Delhi', 'C', 'consumable', 'Dry ice', 45, 'kg', 30, 1350, '28/10/2026')
other(F, C, 'Delhi', 'C', 'consumable', 'Dry ice', 75, 'kg', 30, 2250, '31/10/2026')
F = "Delhi/Gozero delhi vehicle hire oct'26.pdf"
for d, route, a, v, svc, to, *t_ in (('03/10/2026', 'Okhla to Aligarh', 20000, '18 ft', 'inter', 'Aligarh', 'Ambient'), ('07/10/2026', 'Okhla to Gurgaon', 3500, '', 'intra', ''),
                                ('08/10/2026', 'Okhla to freezer pickup', 3500, '', 'intra', ''), ('08/10/2026', 'Okhla to Aligarh', 10000, '', 'inter', 'Aligarh'),
                                ('09/10/2026', 'Palwal to Jaipur', 12000, '', 'inter', 'Jaipur'), ('10/10/2026', 'Okhla to Aligarh', 10000, '', 'inter', 'Aligarh'),
                                ('26/10/2026', 'Okhla to Palwal', 6500, '', 'intra', ''), ('28/10/2026', 'Okhla to Palwal', 3500, '', 'intra', ''),
                                ('28/10/2026', 'Palwal to Dwarka', 3500, '', 'intra', ''), ('30/10/2026', 'Okhla to Dwarka', 3500, '', 'intra', ''),
                                ('31/10/2026', 'Okhla to Palwal', 3500, '', 'intra', '')):
    tmp = t_[0] if t_ else 'Frozen'
    trip(F, C, 'Delhi', d, route, a, vehicle=v, service=svc, to_city=to, temp=tmp)
F = "Delhi/Paul&Mike delhi vehicle hire oct'26.pdf"
for d, route in (('06/10/2026', 'Swiggy Gurgaon'), ('12/10/2026', 'Noida'), ('12/10/2026', 'Mundka'), ('13/10/2026', 'Zepto Gurgaon'), ('15/10/2026', 'Gurgaon'),
                 ('17/10/2026', 'Gurgaon'), ('17/10/2026', 'Mundka'), ('19/10/2026', 'Tajnagar'), ('19/10/2026', 'Gurgaon TCI'), ('19/10/2026', 'Noida Zepto'),
                 ('19/10/2026', 'Noida Scoty'), ('21/10/2026', 'Mundka'), ('21/10/2026', 'Noida'), ('22/10/2026', 'Gurgaon'), ('24/10/2026', 'Mundka'),
                 ('30/10/2026', 'Gurgaon'), ('31/10/2026', 'Mundka'), ('31/10/2026', 'Noida')):
    trip(F, 'Paul and Mike (Synthite)', 'Delhi', d, route, 3500)
F = "Delhi/Vega vehicle hire oct'26.pdf"
for d, route in (('06/10/2026', 'Okhla to Sonipat'), ('10/10/2026', 'Okhla to Gurgaon'), ('16/10/2026', 'Okhla to Tajnagar'), ('16/10/2026', 'Okhla to Farukhnagar'),
                 ('16/10/2026', 'Okhla to Sonipat'), ('26/10/2026', 'Okhla to Sonipat'), ('26/10/2026', 'Okhla to Tajnagar'), ('28/10/2026', 'Okhla to Tajnagar')):
    trip(F, 'Vega Industries (Soyfit)', 'Delhi', d, route, 3500)
F = "Delhi/slappin food delhi vehicle hire-oct'26.xlsx"; C = 'SLAPPIN FOODS PRIVATE LIMITED'
for r in rows(F, 'secondary'):
    if re.fullmatch(r'\d{5}', cell(r, 0)):
        trip(F, C, 'Delhi', r[0], f'{cell(r, 3)} to {cell(r, 4)}', money(r[6]), vehicle=cell(r, 5))
for r in rows(F, 'Primary'):
    if re.fullmatch(r'\d{5}', cell(r, 0)):
        trip(F, C, 'Delhi', r[0], cell(r, 1), money(r[3]), service='inter', to_city='Bengaluru')

# ---------------- Ahmedabad
F = "Ahm/Dil Food Ahmd Vehicle Hire - Oct'26.pdf"
trip(F, 'Tova Foods Private Limited', 'Ahmedabad', '14/10/2026', 'Ahmedabad: 6 deliveries', 7000, note='6 delivery points')
trip(F, 'Tova Foods Private Limited', 'Ahmedabad', '18/10/2026', 'Ahmedabad: 5 deliveries', 7000, note='5 delivery points')

# ---------------- Bengaluru / Hyderabad
F = "South(BLR+HYD)/Dil Food BLR Vehicle Hire - Oct'26.pdf"; C = 'Tova Foods Private Limited'
for d, route, v, a, to, t in (('08/10/2026', 'BLR to Delhi', '1Mt', 80000, 'Delhi', 'Frozen'), ('09/10/2026', 'BLR to Pune, Mumbai', '24 feet', 67000, 'Mumbai', 'Frozen'),
                              ('18/10/2026', 'Ahmedabad to Delhi', '1MT', 49000, 'Delhi', 'Frozen'), ('18/10/2026', 'BLR to Chennai (dry vehicle)', '14 feet', 16500, 'Chennai', 'Chilled'),
                              ('22/10/2026', 'BLR to Mumbai', '', 54000, 'Mumbai', 'Frozen')):
    trip(F, C, 'Bengaluru', d, route, a, vehicle=v, service='inter', to_city=to, temp=t)
F = "South(BLR+HYD)/GZ B2B HYD Vehicle hire Oct'26.pdf"; C = 'Go Zero Ice Cream'
for d, route, a, svc, to in (('01/10/2026', 'DP World to Vijayawada', 22000, 'inter', 'Vijayawada'), ('05/10/2026', 'DP World to Vijayawada', 22000, 'inter', 'Vijayawada'),
                             ('05/10/2026', 'DP World to Vizag', 38000, 'inter', 'Visakhapatnam'), ('08/10/2026', 'DP World to Vijayawada', 22000, 'inter', 'Vijayawada'),
                             ('12/10/2026', 'DP World to Vijayawada', 22000, 'inter', 'Vijayawada'), ('26/10/2026', 'DP World to Swiggy Ibrahimpatnam', 6500, 'intra', '')):
    trip(F, C, 'Hyderabad', d, route, a, service=svc, to_city=to, note='Go Zero B2B')
trip("South(BLR+HYD)/Oliver Blr Vehicle Hire - Oct'26.pdf", 'Oliver', 'Bengaluru', '13/10/2026', 'Padmavati to Komal Agencies', 5000)
F = "South(BLR+HYD)/Paul&Mike BLR Vehicle hire- Oct'26.pdf"; C = 'Paul and Mike (Synthite)'
for d, route, v, a, svc, to in (('09/10/2026', 'Cochin to BLR', '', 24000, 'inter', 'Kochi'), ('13/10/2026', 'Warehouse to Hoskote', '', 6000, 'intra', ''),
                                ('16/10/2026', 'Cochin to BLR', '1MT', 24000, 'inter', 'Kochi'), ('17/10/2026', 'Warehouse to Nashik (Sula)', '', 50000, 'inter', 'Nashik'),
                                ('29/10/2026', 'Warehouse to Blinkit', '', 6000, 'intra', ''), ('30/10/2026', 'Warehouse to Blinkit', '', 6000, 'intra', '')):
    trip(F, C, 'Bengaluru', d, route, a, vehicle=v, service=svc, to_city=to)
F = "South(BLR+HYD)/Paul&Mike HYD Vehicle Hire-Oct'2026.pdf"
for d, route, a, drops in (('05/10/2026', 'Swiggy Ibrahimpatnam', 3500, 1), ('10/10/2026', 'Swiggy Kistapur', 3500, 1), ('12/10/2026', 'Zepto Rajabollaram', 3500, 1),
                           ('13/10/2026', 'Swiggy Ibrahimpatnam', 3500, 1), ('15/10/2026', 'Firstclub HYD', 3500, 1), ('17/10/2026', 'Swiggy Ibrahimpatnam', 3500, 1),
                           ('19/10/2026', 'Swiggy Kistapur + Zepto', 5000, 2), ('19/10/2026', 'Swiggy Ibrahimpatnam', 3500, 1),
                           ('23/10/2026', 'Swiggy Kistapur + Ibrahimpatnam (Zepto not received)', 5000, 2), ('24/10/2026', 'Zepto + Swiggy Kistapur (next day)', 5000, 2),
                           ('24/10/2026', 'Swiggy Ibrahimpatnam (delivered 26th)', 3500, 1), ('26/10/2026', 'Zepto HYD', 3500, 1),
                           ('28/10/2026', 'Swiggy Ibrahimpatnam', 3500, 1), ('31/10/2026', 'Swiggy Ibrahimpatnam + Yash Enterprises', 5000, 2)):
    trip(F, 'Paul and Mike (Synthite)', 'Hyderabad', d, route, 3500, vehicle='Tata Ace' if False else '', note='two-point delivery' if drops > 1 else '')
    if drops > 1:
        other(F, 'Paul and Mike (Synthite)', 'Hyderabad', 'T', 'addon', 'Additional drop point', 1, 'drops', 1500, 1500, d, 'two-point delivery: 5,000 instead of 3,500')
F = "South(BLR+HYD)/Sid Farm BLR Vehicle Hire- Oct'26.pdf"
trip(F, 'Sids Farm Pvt Ltd', 'Bengaluru', '05/10/2026', 'Hassan to Hyderabad', 58000, service='inter', to_city='Hyderabad')
trip(F, 'Sids Farm Pvt Ltd', 'Bengaluru', '29/10/2026', 'Hassan to Bidadi', 13000, service='inter', to_city='Hassan')
F = "South(BLR+HYD)/Slappin Food BLR Vehicle Hire -Oct'26.pdf"; C = 'SLAPPIN FOODS PRIVATE LIMITED'
for d, route, a in (('01/10/2026', 'Freezsure to Blinkit DC', 6500), ('01/10/2026', 'Freezsure to Zippee store', 6500), ('01/10/2026', '3-point Blinkit delivery', 4000),
                    ('05/10/2026', 'Freezsure to Blinkit DC', 6500), ('07/10/2026', '3-point Blinkit delivery', 4000), ('09/10/2026', 'Freezsure to Firstclub', 6500),
                    ('09/10/2026', 'Freezsure to Blinkit DC', 6500), ('14/10/2026', 'Warehouse to Blinkit DC', 6500), ('15/10/2026', 'Warehouse to Zippee store', 4000),
                    ('17/10/2026', 'Blinkit delivery, 2 points', 4000), ('19/10/2026', 'Warehouse to Blinkit DC', 6500), ('22/10/2026', 'Warehouse to Blinkit DC', 6500),
                    ('22/10/2026', 'Freezsure to Firstclub', 6500), ('23/10/2026', 'Warehouse to Blinkit DC', 6500), ('26/10/2026', 'Freezsure to Blinkit DC', 4000),
                    ('27/10/2026', 'Freezsure to Zippee store', 6500), ('30/10/2026', 'Freezsure to Blinkit DC', 6500), ('30/10/2026', 'Freezsure to Firstclub', 6500)):
    trip(F, C, 'Bengaluru', d, route, a)
F = "South(BLR+HYD)/Slapping food BLR Dryice&TC Oct'26.xlsx"
for r in rows(F):
    if re.fullmatch(r'\d+', cell(r, 0)) and re.fullmatch(r'\d{5}', cell(r, 1)):
        other(F, C, 'Bengaluru', 'C', 'consumable', 'Dry ice', money(r[2]), 'kg', money(r[3]), money(r[4]), r[1], cell(r, 5))
    if len(r) > 10 and re.fullmatch(r'\d{5}', cell(r, 7)):
        other(F, C, 'Bengaluru', 'C', 'consumable', 'Thermocol', money(r[8]), 'boxes', money(r[9]), money(r[10]), r[7], 'thermocol purchase')

# ---------------- Train (one line per consignment; ODA / pickup / delivery as their own lines)
def train(file, customer, city, d, origin, dest, boxes, kg, rate, amount, note=''):
    other(file, customer, city, 'TR', 'train', 'Train (station to station)', kg, 'kg', rate, amount, d, note, f'{origin} to {dest}')
    items[-1].update(boxes=boxes, to_city=dest)


F = "Train/Bombay sweets Train bill oct'26.xlsx"
for r in rows(F):
    if re.fullmatch(r'\d{5}', cell(r, 0)):
        train(F, 'Bombay Sweets', 'Mumbai', r[0], cell(r, 2), cell(r, 3), money(r[4]), money(r[5]), money(r[6]), money(r[7]))
        if money(cell(r, 8)):
            other(F, 'Bombay Sweets', 'Mumbai', 'TR', 'addon', 'Delivery (drop)', 1, 'ODA', money(r[8]), money(r[8]), r[0], 'ODA', f'to {cell(r, 3)}')
F = "Train/Desifarm Train Bill Oct'26.xlsx"
for r in rows(F):
    if re.fullmatch(r'\d{5}', cell(r, 0)):
        if money(r[5]):
            other(F, 'Desi farm', 'Mumbai', 'TR', 'addon', 'Pickup', 1, 'pickups', money(r[5]), money(r[5]), r[0], '', f'to {cell(r, 3)}')
        train(F, 'Desi farm', 'Mumbai', r[0], cell(r, 2), cell(r, 3), money(r[4]), None, None, money(r[6]), cell(r, 9))
        if money(r[7]):
            other(F, 'Desi farm', 'Mumbai', 'TR', 'addon', 'Delivery (drop)', 1, 'deliveries', money(r[7]), money(r[7]), r[0], '', f'to {cell(r, 3)}')
F = "Train/Go zero B2B SouthTrain Bill - OCT'26.xlsx"
for r in rows(F):
    if re.fullmatch(r'\d{5}', cell(r, 0)):
        train(F, 'Go Zero Ice Cream', 'Bengaluru', r[0], cell(r, 2), cell(r, 3), money(r[4]), money(r[5]), money(r[6]), money(r[7]),
              'origin Hyderabad; billed under Bengaluru in the summary')
        if money(cell(r, 9)):
            other(F, 'Go Zero Ice Cream', 'Bengaluru', 'TR', 'addon', 'Delivery (drop)', 1, 'ODA', money(r[9]), money(r[9]), r[0], 'drop ODA', f'to {cell(r, 3)}')
F = "Train/High time food Train Bill Oct'26.pdf"
for d, dest, boxes, a in (('14.10.2026', 'Nagpur', 1, 3500), ('17.10.2026', 'Bangalore', 1, 3500), ('19.10.2026', 'Bangalore', 5, 6500), ('24.10.2026', 'Hyderabad', 1, 3500)):
    train(F, 'High Time Food', 'Mumbai', d, 'Mumbai', dest, boxes, None, None, a, 'pickup + station + drop, one price')
F = "Train/Paul&Mike Train Bill - Oct'26.xlsx"
for r in rows(F):
    if re.fullmatch(r'\d{5}', cell(r, 0)):
        train(F, 'Paul and Mike (Synthite)', 'Bengaluru', r[0], cell(r, 2), cell(r, 3), money(r[4]), money(r[5]), money(r[6]), money(r[7]))
        for i, nm in ((8, 'Pickup'), (9, 'Delivery (drop)')):
            if money(cell(r, i)):
                other(F, 'Paul and Mike (Synthite)', 'Bengaluru', 'TR', 'addon', nm, 1, 'ODA', money(r[i]), money(r[i]), r[0], 'ODA', f'to {cell(r, 3)}')
F = "Train/Prot Train Bill Oct'26.pdf"
for d, dest, a in (('19.10.2026', 'Chandigarh', 4000), ('27.10.2026', 'Kolkata', 4500), ('28.10.2026', 'Chandigarh', 4000)):
    train(F, 'SEASPIRE PRIVATE LIMITED', 'Mumbai', d, 'Mumbai', dest, 1, None, None, a, 'pickup + station + drop, one price')
F = "Train/Slappin food South Train Bill-Oct'26.xlsx"
for r in rows(F):
    if re.fullmatch(r'\d{5}', cell(r, 0)):
        train(F, 'SLAPPIN FOODS PRIVATE LIMITED', 'Bengaluru', r[0], cell(r, 2), cell(r, 3), money(r[4]), money(r[5]), money(r[6]), money(r[7]))
        if money(cell(r, 9)):
            other(F, 'SLAPPIN FOODS PRIVATE LIMITED', 'Bengaluru', 'TR', 'addon', 'Delivery (drop)', 1, 'ODA', money(r[9]), money(r[9]), r[0], 'drop ODA', f'to {cell(r, 3)}')
F = "Train/Slapping food Delhi train Bill-Oct'26.pdf"
for d, dest, boxes, kg, rate, a in (('07.10.2026', 'Mumbai', 15, 525, 32, 16800), ('15.10.2026', 'Mumbai', 15, 525, 32, 16800),
                                    ('22.10.2026', 'Bangalore', 8, 280, 40, 11200), ('24.10.2026', 'Mumbai', 15, 525, 32, 16800)):
    train(F, 'SLAPPIN FOODS PRIVATE LIMITED', 'Delhi', d, 'Delhi', dest, boxes, kg, rate, a)
F = "Train/Zenma coffe delhi Train bill Oct'26.pdf"
for d, dest, pick, boxes, book, deliv in (('17.10.2026', 'Bangalore', 1500, 5, 5500, 3000), ('23.10.2026', 'Bangalore', 1500, 2, 2200, 1500),
                                          ('29.10.2026', 'Mumbai', 1500, 10, 5500, 2000), ('31.10.2026', 'Bangalore', 1500, 1, 2200, 1500)):
    other(F, 'Paksh products Pvt Ltd', 'Delhi', 'TR', 'addon', 'Pickup', 1, 'pickups', pick, pick, d, 'Zenma Coffee (billed as Sixteen Gram / Paksh)', f'to {dest}')
    train(F, 'Paksh products Pvt Ltd', 'Delhi', d, 'Delhi', dest, boxes, None, None, book, 'Zenma Coffee (billed as Sixteen Gram / Paksh)')
    other(F, 'Paksh products Pvt Ltd', 'Delhi', 'TR', 'addon', 'Delivery (drop)', 1, 'deliveries', deliv, deliv, d, 'Zenma Coffee', f'to {dest}')

# lines typed in (PDF bills, and a few Excel figures not read row by row): find the bill's own text
def pdf_lines(path):
    import subprocess
    txt = subprocess.run(['pdftotext', '-raw', os.path.join(SRC, path), '-'], capture_output=True).stdout.decode('utf8', 'replace')
    out, cur = [], None
    for ln in txt.splitlines():
        ln = ln.strip()
        m = re.match(r'(\d{1,2})[-./](\d{1,2}|[A-Za-z]{3})[-./]\d{2,4}', ln)   # 05/10/2026, 17.10.2026, 14-Oct-26, 23-10-0206
        if m:
            mon = m.group(2)
            mon = int(mon) if mon.isdigit() else {'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'may': 5, 'jun': 6, 'jul': 7, 'aug': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12}.get(mon.lower(), 0)
            cur = [(int(m.group(1)), mon), [ln]]
            out.append(cur)
        elif cur and ln and not re.match(r'(?i)total', ln) and not re.fullmatch(r'[\d,]+', ln) and len(cur[1]) < 4:
            cur[1].append(ln)
        else:
            cur = None
    return out


pdfs = {}
last = {}
for it in items:
    if it.get('bill_text'):
        continue
    f = it['file']
    if f.lower().endswith('.pdf'):
        if f not in pdfs:
            pdfs[f] = pdf_lines(f)
        key = (f, it.get('date'))
        if it['kind'] == 'addon' and key in last:   # an extra on the same bill row as its trip / consignment
            it['bill_text'] = last[key]
        else:
            dm = (int(it['date'][8:10]), int(it['date'][5:7])) if re.fullmatch(r'\d{4}-\d{2}-\d{2}', it.get('date') or '') else None
            hit = next((x for x in pdfs[f] if x[0] == dm), None)
            if hit:
                pdfs[f].remove(hit)
                it['bill_text'] = ' / '.join(hit[1])
                last[key] = it['bill_text']
            elif key in last:   # e.g. the consignment after its pickup, on the same bill row
                it['bill_text'] = last[key]
        it['bill_sheet'] = 'PDF (typed in)'
    else:   # an Excel figure added by hand: the row with its amount (and date)
        wb = pbf.read_workbook(os.path.join(SRC, f))
        want = it.get('amount')
        for name, rs in wb.items():
            header = None
            for r in rs:
                if is_header(r):
                    header = [str(v).strip() for v in r]
                nums = {money(v) for v in r}
                same_day = any(xl_date(v) == it.get('date') for v in r)
                word = (it.get('route') or '').split(' ')[0].lower()
                if (want is not None and want in nums and (not it.get('date') or same_day or len(r) <= 3))                         or (same_day and word and word in ' '.join(map(str, r)).lower()):   # a row split into a trip + an extra
                    it['bill_sheet'], it['bill_text'] = name, row_text(r, header)
                    break
            if it.get('bill_text'):
                break
        if not it.get('bill_text') and it['kind'] == 'dedicated_km':
            it['bill_sheet'] = 'km log'
            it['bill_text'] = f"Daily km log for the month (DATE | DRIVER | VEHICLE NO | OUT KM | IN KM | TOTAL KM): {it.get('km')} km in all"
        prev = items[items.index(it) - 1]
        if not it.get('bill_text') and it['kind'] == 'addon' and prev['file'] == f and prev.get('date') == it.get('date'):
            it['bill_sheet'], it['bill_text'] = prev.get('bill_sheet', ''), prev.get('bill_text', '')   # the extra on its trip's row
        if not it.get('bill_text'):
            it['bill_sheet'] = 'typed in'
            it['bill_text'] = ''

json.dump(items, open(OUT, 'w', encoding='utf8'), ensure_ascii=False, indent=0)
print('without bill text:', sum(1 for it in items if not it.get('bill_text')))
from collections import defaultdict   # noqa: E402
tot = defaultdict(float)
for it in items:
    tot[(it['city'], it['customer'], it['category'])] += it.get('amount') or 0
for k in sorted(tot):
    print(k, round(tot[k], 2))
print(len(items), 'items', round(sum(tot.values()), 2))
