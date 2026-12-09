"""Desi Farm, October 2026: bring the month's activity into billing transactions, priced on the agreement book.

    venv\\Scripts\\python.exe -X utf8 tools\\october_desi_import.py            dry run (everything rolled back) + totals vs the bills
    venv\\Scripts\\python.exe -X utf8 tools\\october_desi_import.py --apply    writes it (refused if Desi Farm already has October txns)

Sources
- The agreement book (Agmt & Contracts) for every rate.
- Pune inter-city: the three SNA Primary workbooks (Downloads, one sheet per truck, one workbook per 10-day bill): every dated trip
  is a transaction on its truck's line (14 FT -> C4, 20 FT -> C9, 24 FT -> C7 / C19, 32 FT -> A14) with unloading / Mathadi on it.
- Pune 8 FT intra-city trips, Mumbai / Hyderabad months, storage: the October bill lines in the price book form snapshot.
Contract months are seeded first (one per line number, prorated per version); trips are charged against them (cover_line).
Pune manpower (A28, at actuals) and train consignments (A24 + pickup / delivery / freight at actuals, from the train bill).
Extra km: each month-hire truck's km over its line's included km (own Km, else the standard for the service and duration).
Not in the book (reported): unloading on 32 FT.
"""
import contextlib
import io
import re
import sys
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
with contextlib.redirect_stdout(io.StringIO()):
    import app as appmod
from openpyxl import load_workbook
from sqlalchemy import text

from models import db
from services import billing as B
from services import october_form as F
from services.transport.pricing import price_extra

BRAND = 38
OCT = date(2026, 10, 1)
NOTE = 'October import'
DL = Path.home() / 'Downloads'
SNA = [('1–10', 'SNA Primary (1 Oct to 10 Oct).xlsx'), ('11–20', 'SNA Primary (11 Oct to 20 Oct).xlsx'),
       ('21–31', 'SNA Primary (21 Oct to 31 Oct).xlsx')]
TRUCK_LINE = {'14': 'C4', '20': 'C9', '32': 'A14', 'MH48AY7065': 'C7', 'MH48CB3163': 'C7', 'MH48CB3164': 'C19'}
CYCLE_DAY = {'1–10': 1, '11–20': 11, '21–30': 21, '21–31': 21}
# storage: the bill has no quantity; the pallets the book's note reads it as, on the line at that rate
STORAGE = [('L073', 'A22', 21), ('L052', 'A16', 4), ('L065', 'A17', 16), ('L066', 'A18', 1)]


extra_km_log = []


def x(sql, **p):
    return db.session.execute(text(sql), p).mappings().all()


def line(no):
    for t, tbl in (('transport', 'transport_agreement_lines'), ('storage', 'warehouse_agreement_lines')):
        r = x(f"""SELECT l.*, a.warehouse_id, w.warehouse_parent_city_id AS city_id FROM inventory.{tbl} l
                  JOIN inventory.{'transport' if t == 'transport' else 'warehouse'}_agreements a ON a.agreement_id = l.agreement_id
                  JOIN inventory.warehouses w ON w.warehouse_id = a.warehouse_id
                  WHERE l.agreement_no = :n AND a.brand_id = :b AND l.is_active
                  ORDER BY COALESCE(l.from_date, '1900-01-01') DESC""", n=no, b=BRAND)
        if r:
            return t, r
    raise SystemExit(f'line {no} not found')


def in_force(no, on):
    _t, vs = line(no)
    for v in vs:
        if (v['from_date'] or date(1900, 1, 1)) <= on <= (v['to_date'] or date(9999, 12, 31)):
            return v
    raise SystemExit(f'no version of {no} on {on}')


def addon_under(parent_id, code, on):
    r = x("""SELECT * FROM inventory.transport_agreement_lines WHERE parent_line_id = :p AND addon_code = :c AND is_active
             AND :d BETWEEN COALESCE(from_date, '1900-01-01') AND COALESCE(to_date, '9999-12-31')""", p=parent_id, c=code, d=on)
    return r[0] if r else None


def sna_trips():
    out = []
    for cyc, fn in SNA:
        wb = load_workbook(DL / fn, data_only=True)
        for ws in wb:
            if ws.title.startswith('Total'):
                continue
            regn, cap = re.match(r'\s*(.+?)\s*\((\d+)\s*FT\)', ws.title).groups()
            regn = regn.replace(' ', '')
            head = None
            for r in ws.iter_rows(values_only=True):
                if r[0] == 'Date':
                    head = [str(h or '').strip() for h in r]
                    if 'Monthly Fixed KM' in head:
                        break          # the km summary below the trips
                    continue
                if head is None or not hasattr(r[0], 'year'):
                    continue
                g = dict(zip(head, r))
                loc = re.sub(r'^(Surchi|Ranjangaon|Godbunder)\s+to\s+', '', str(g.get('Location') or ''), flags=re.I).strip()
                out.append(dict(cycle=cyc, regn=regn, cap=cap, on=g['Date'].date(), to=loc, unl=g.get('Unloading Charges') or 0,
                                load=g.get('Mathadi') or 0, amount=g.get('Amount') or 0))
    return out


def month_included_km(no):
    """Km a line includes in October: each version in force gets its share of the month (e.g. 10,000 km for 1-20 Oct and 9,000
    from 21 Oct = 9,667). Returns (km, how) or None when a version has no monthly km (per-trip lines)."""
    _t, vs = line(no)
    km, how = Decimal(0), []
    for v in sorted(vs, key=lambda v: v['from_date'] or date(1900, 1, 1)):
        head = x('SELECT start_date, end_date FROM inventory.transport_agreements WHERE agreement_id = :a', a=v['agreement_id'])[0]
        sh = B.month_share(v, OCT, head)
        if not sh:
            continue
        inc = B.included_km(v)
        if not inc or inc[1] != 'month':
            return None
        km += inc[0] * sh[0]
        how.append(f"{inc[0]:,.0f} ({inc[2]}){' × ' + sh[3] if sh[3] else ''}")
    return (km.quantize(Decimal('1')), ' + '.join(how)) if how else None


def charge_extra_km(add, made):
    # 2b. extra km: a month-hire truck's km in the month over the km its line includes (its own Km, else the standard for its
    # service and duration), priced as the price book says (agreement add-on A04 > city rate > the truck's per-km rate)
    run_km = defaultdict(Decimal)
    for cyc, fn in SNA:
        for ws in load_workbook(DL / fn, data_only=True):
            if ws.title.startswith('Total'):
                continue
            regn, cap = re.match(r'\s*(.+?)\s*\((\d+)\s*FT\)', ws.title).groups()
            regn = regn.replace(' ', '')
            head = None
            for r in ws.iter_rows(values_only=True):
                if r[0] == 'Date':
                    head = [str(h or '').strip() for h in r]
                    continue
                if head and 'Monthly Fixed KM' in head and r[0] not in (None, '') and dict(zip(head, r)).get('Actual Run KM') is not None:
                    run_km[(regn, cap)] += Decimal(str(dict(zip(head, r))['Actual Run KM']))
    mum = load_workbook(DL / 'Oct Bill - 2026' / 'Mumbai' / 'Desi Farm Mumbai Vehicle Km October 2026.xlsx', data_only=True).active
    for r in mum.iter_rows(values_only=True):
        if 'Total Km' in [str(v).strip() for v in r if v is not None]:
            run_km[('Mumbai 8 FT', '8')] = Decimal(str([v for v in r if isinstance(v, (int, float))][-1]))
    RES = {'8': 'B02', '14': 'B04', '20': 'B16', '24': 'B06', '32': 'B18'}
    for (regn, cap), km in sorted(run_km.items()):
        no = 'C2' if regn == 'Mumbai 8 FT' else (TRUCK_LINE.get(regn) or TRUCK_LINE[cap])
        v = in_force(no, B.month_end(OCT))
        inc = month_included_km(no)
        if not inc:
            continue
        extra = km - inc[0]
        if extra <= 0:
            continue
        # the line's own extra-km add-on in each version: its share of the extra km at that version's rate
        parts = []
        _t, vs = line(no)
        for ver in vs:
            hd = x('SELECT start_date, end_date FROM inventory.transport_agreements WHERE agreement_id = :a', a=ver['agreement_id'])[0]
            sh = B.month_share(ver, OCT, hd)
            if sh:
                parts.append((ver, sh, addon_under(ver['line_id'], 'A04', sh[2])))
        if parts and all(p[2] for p in parts):
            tid = B.create_txn('transport', source='manual', brand_id=BRAND, agreement_id=v['agreement_id'], agreement_line_id=v['line_id'],
                               city_id=v['city_id'], warehouse_id=v['warehouse_id'], period_month=OCT, service_date=B.month_end(OCT),
                               note=f"{NOTE} · extra km {regn} ({no})")
            made['transport'] += 1
            done = []
            for ver, sh, a in sorted(parts, key=lambda p: p[1][1]):
                qty = (extra * sh[0]).quantize(Decimal('0.01'))
                B.add_line('transport', tid, line_kind='extra_km', unit='km', qty=qty, rate=a['rate'], rate_source='agreement',
                           agreement_line_id=a['line_id'], addon_code='A04', ref=a['agreement_no'],
                           description=f"Extra km · {regn} · {sh[3] or 'Oct'}: {qty:,.0f} of {extra:,.0f} km ({km:,.0f} run, {inc[0]:,.0f} included) · {a['agreement_no']}")
                done.append(f"{qty:,.0f} × ₹{a['rate']:g}")
            extra_km_log.append(f"{no} {regn}: {km:,.0f} run − {inc[0]:,.0f} [{inc[1]}] = {extra:,.0f} km: {' + '.join(done)} ({parts[0][2]['agreement_no']})")
            continue
        res = B.line_component(v, 'resource') or RES[cap]
        pr = price_extra({'brand_id': BRAND, 'city_id': v['city_id'], 'service': B.line_component(v, 'service'), 'resource_code': res,
                          'temperature': B.line_component(v, 'temperature'), 'pickup_date': B.month_end(OCT),
                          'agreement_line_id': v['line_id']}, 'A04', qty=extra)
        if not pr['billable']:
            add('Not in the book', 0, 0, f'Extra km on {no} ({regn}): no rate')
            continue
        src = 'agreement' if pr['decided_by'].startswith('agreement') else 'city_card' if pr['decided_by'].startswith('city') else 'truck_rate'
        tid = B.create_txn('transport', source='manual', brand_id=BRAND, agreement_id=v['agreement_id'], agreement_line_id=v['line_id'],
                           city_id=v['city_id'], warehouse_id=v['warehouse_id'], period_month=OCT, service_date=B.month_end(OCT),
                           note=f"{NOTE} · extra km {regn} ({no})")
        made['transport'] += 1
        B.add_line('transport', tid, line_kind='extra_km', unit='km', qty=extra, rate=pr['rate'], rate_source=src, agreement_line_id=v['line_id'],
                   addon_code='A04', ref=v['agreement_no'],
                   description=f"Extra km · {regn} · {km:,.0f} km run, {inc[0]:,.0f} included: {inc[1]} · {pr['decided_by']}")
        extra_km_log.append(f"{no} {regn}: {km:,.0f} run − {inc[0]:,.0f} [{inc[1]}] = {extra:,.0f} km × ₹{pr['rate']:g} = ₹{pr['amount']:,.0f}")



def run():
    report = defaultdict(lambda: {'book': Decimal(0), 'bill': Decimal(0), 'n': 0, 'note': set()})
    made = {'transport': 0, 'storage': 0}
    extra_km_log.clear()

    def add(group, book, bill=0, note=None):
        report[group]['book'] += Decimal(str(book or 0))
        report[group]['bill'] += Decimal(str(bill or 0))
        report[group]['n'] += 1
        if note:
            report[group]['note'].add(note)

    have = x("""SELECT count(*) n FROM (SELECT txn_id FROM inventory.transport_txns WHERE brand_id = :b AND period_month = :m
                UNION ALL SELECT txn_id FROM inventory.storage_txns WHERE brand_id = :b AND period_month = :m) t""", b=BRAND, m=OCT)[0]['n']
    if have:
        raise SystemExit(f'Desi Farm already has {have} October transactions: refused.')

    # 1. contract months (seeded, prorated per version)
    cands = [c for c in B.seed_candidates('2026-10') if c['brand_id'] == BRAND]
    seen = set()
    picks = []
    for c in cands:
        k = (c['type'], c['line_no'])
        if k not in seen:
            seen.add(k)
            picks.append({'type': c['type'], 'line_id': c['line_id']})
    for s in B.seed_month('2026-10', picks):
        made[s['type']] += 1

    # 2. Pune inter-city: every trip on its truck's line
    bill_cycle = defaultdict(Decimal)
    for t in sna_trips():
        no = TRUCK_LINE.get(t['regn']) or TRUCK_LINE[t['cap']]
        v = in_force(no, t['on'])
        tid = B.create_txn('transport', source='manual', brand_id=BRAND, agreement_id=v['agreement_id'], agreement_line_id=v['line_id'],
                           city_id=v['city_id'], warehouse_id=v['warehouse_id'], period_month=OCT, service_date=t['on'],
                           note=f"{NOTE} · SNA {t['cycle']} · {t['regn']} · Ranjangaon → {t['to']}")
        made['transport'] += 1
        lid = B.add_line('transport', tid, line_kind='main', description=f"{t['cap']} FT {t['regn']} · Ranjangaon → {t['to']}", qty=1,
                         rate=v['rate'] or 0, unit='trips', rate_source='agreement', agreement_line_id=v['line_id'], ref=v['agreement_no'])
        B.cover_line('transport', lid)
        for code, amt, what in (('A07', t['unl'], 'Unloading'), ('A10', t['load'], 'Mathadi')):
            if not amt:
                continue
            a = addon_under(v['line_id'], code, t['on'])
            if a:
                B.add_line('transport', tid, line_kind='addon', description=f"{what} · {a['agreement_no']}", qty=1, rate=a['rate'],
                           rate_source='agreement', agreement_line_id=a['line_id'], addon_code=code, ref=a['agreement_no'])
            else:
                add('Not in the book', 0, amt, f"{what} on {no} ({t['cap']} FT): no add-on line")
        bill_cycle[(no, t['cycle'])] += Decimal(str(t['unl'] or 0)) + Decimal(str(t['load'] or 0))
        if no in ('C9', 'A14'):
            bill_cycle[(no, t['cycle'])] += Decimal(str(t['amount'] or 0))

    charge_extra_km(add, made)

    # 3. the form's October bill lines (Pune 8 FT trips, months, storage)
    form = [b for b in F.state()['bill_lines'] if b.get('customer') == 'Desi farm']
    by_key = {b['key']: b for b in form}
    for b in form:
        if b.get('service') == 'Intra-city · Per trip' and b['city'] == 'Pune':
            on = OCT.replace(day=CYCLE_DAY[b['period']])
            v = in_force('A11', on)
            tid = B.create_txn('transport', source='manual', brand_id=BRAND, agreement_id=v['agreement_id'], agreement_line_id=v['line_id'],
                               city_id=v['city_id'], warehouse_id=v['warehouse_id'], period_month=OCT, service_date=on,
                               note=f"{NOTE} · Pune 8 FT trips {b['period']} ({b['key']})")
            made['transport'] += 1
            B.add_line('transport', tid, line_kind='main', description=f"8 FT intra-city trips {b['period']} Oct", qty=b['qty'],
                       rate=v['rate'], unit='trips', rate_source='agreement', agreement_line_id=v['line_id'], ref=v['agreement_no'])
            add('Pune 8 FT trips (A11)', Decimal(b['qty']) * v['rate'], b['total'])
    for key, no, qty in STORAGE:
        b = by_key[key]
        _t, vs = line(no)
        v = vs[0]
        a = x('SELECT agreement_id, warehouse_id FROM inventory.warehouse_agreements WHERE agreement_id = :a', a=v['agreement_id'])[0]
        tid = B.create_txn('storage', source='manual', brand_id=BRAND, agreement_id=a['agreement_id'], agreement_line_id=v['line_id'],
                           warehouse_id=a['warehouse_id'], city_id=v['city_id'], period_month=OCT, start_date=OCT,
                           end_date=B.month_end(OCT), note=f"{NOTE} · {b['city']} {b['service']} ({key})")
        made['storage'] += 1
        B.add_line('storage', tid, line_kind='addon' if v['line_type'] == 'addon' else 'storage',
                   description=f"{b['city']} · {b['service']} · Oct 2026", qty=qty, rate=v['rate'], unit='pallets' if qty > 1 else 'months',
                   rate_source='agreement', agreement_line_id=v['line_id'], ref=v['agreement_no'])
        add(f"Storage {b['city']} ({no})", qty * v['rate'], b['total'], f"{qty} × {v['rate']:,.0f} (bill has no quantity)")

    # what the seeded months and trips came to, per line, against the bills
    T = lambda sql, **p: Decimal(str(x(sql, b=BRAND, m=OCT, **p)[0]['v'] or 0))
    for grp, nos in (('Pune 14 FT (C4 + unloading C5, Mathadi C6)', ('C4', 'C5', 'C6')), ('Pune 24 FT (C7, C19 + unloading)', ('C7', 'C8', 'C19', 'C20')),
                     ('Pune 20 FT Hyderabad trips (C9 + unloading C21)', ('C9', 'C21')), ('Pune 32 FT (A14)', ('A14',)),
                     ('Mumbai 8 FT month (C2 + delivery boy C3)', ('C2', 'C3')), ('Hyderabad 8 FT month (C1)', ('C1',))):
        book = T("""SELECT sum(l.amount) v FROM inventory.transport_txn_lines l JOIN inventory.transport_txns h ON h.txn_id = l.txn_id
                    JOIN inventory.transport_agreement_lines a ON a.line_id = l.agreement_line_id
                    WHERE h.brand_id = :b AND h.period_month = :m AND a.agreement_no = ANY(:n)""", n=list(nos))
        report[grp]['book'] += book
        report[grp]['n'] += 1
    # bills: SNA workbook totals per truck group; the form for Mumbai / Hyderabad
    sna_tot = defaultdict(Decimal)
    for cyc, fn in SNA:
        wb = load_workbook(DL / fn, data_only=True)
        for ws in wb:
            if ws.title.startswith('Total'):
                continue
            regn, cap = re.match(r'\s*(.+?)\s*\((\d+)\s*FT\)', ws.title).groups()
            regn = regn.replace(' ', '')
            head = None
            for r in ws.iter_rows(values_only=True):
                if r[0] == 'Date':
                    head = [str(h or '').strip() for h in r]
                    continue
                if head and 'Monthly Fixed KM' in head and hasattr(r[0], 'year') or head and 'Monthly Fixed KM' in head and isinstance(r[0], str) and '/' in r[0]:
                    sna_tot[TRUCK_LINE.get(regn) or TRUCK_LINE[cap]] += Decimal(str(dict(zip(head, r))['Total'] or 0))
    c9 = sum(v for (no, _c), v in bill_cycle.items() if no == 'C9')
    sna_tot['C9'] = sna_tot.get('C9', 0) or c9
    report['Pune 14 FT (C4 + unloading C5, Mathadi C6)']['bill'] += sna_tot['C4']
    report['Pune 24 FT (C7, C19 + unloading)']['bill'] += sna_tot['C7'] + sna_tot['C19']
    report['Pune 20 FT Hyderabad trips (C9 + unloading C21)']['bill'] += sna_tot['C9']
    report['Pune 32 FT (A14)']['bill'] += sna_tot['A14']
    report['Mumbai 8 FT month (C2 + delivery boy C3)']['bill'] += Decimal(by_key['L004']['total']) + Decimal(by_key['L005']['total'])
    report['Hyderabad 8 FT month (C1)']['bill'] += Decimal(by_key['L064']['total'])
    # Pune manpower: one per 10-day bill, at actuals on the manpower add-on (A17 under the 8 FT trip line)
    for k in ('L049', 'L050', 'L048'):
        b = by_key[k]
        on = OCT.replace(day=CYCLE_DAY[b['period']])
        trip = in_force('A11', on)
        a = addon_under(trip['line_id'], 'A17', on)
        tid = B.create_txn('transport', source='manual', brand_id=BRAND, agreement_id=trip['agreement_id'], agreement_line_id=trip['line_id'],
                           city_id=trip['city_id'], warehouse_id=trip['warehouse_id'], period_month=OCT, service_date=on,
                           note=f"{NOTE} · Pune manpower {b['period']} ({k})")
        made['transport'] += 1
        B.add_line('transport', tid, line_kind='addon', description=f"Manpower {b['period']} Oct · {a['agreement_no']}", qty=1, rate=0,
                   amount=b['total'], rate_source='actuals', agreement_line_id=a['line_id'], addon_code='A17', ref=a['agreement_no'])
        add(f"Pune manpower ({a['agreement_no']}, at actuals)", b['total'], b['total'])
    # train consignments (Mumbai): the train bill, one transaction per consignment
    wb = load_workbook(DL / 'Oct Bill - 2026' / 'Train' / "Desifarm Train Bill Oct'26.xlsx", data_only=True)
    _t, vs = line('A24')
    tr = vs[0]
    tcity = x('SELECT w.warehouse_parent_city_id c, a.warehouse_id w FROM inventory.transport_agreements a JOIN inventory.warehouses w '
              'ON w.warehouse_id = a.warehouse_id WHERE a.agreement_id = :a', a=tr['agreement_id'])[0]
    for r in wb.active.iter_rows(values_only=True):
        if not hasattr(r[0], 'year') or r[1] != 'Desi Farm':
            continue
        on = r[0].date()
        boxes, pick, freight, drop, total = r[4], r[5] or 0, r[6] or 0, r[7] or 0, r[8] or 0
        tid = B.create_txn('transport', source='manual', brand_id=BRAND, agreement_id=tr['agreement_id'], agreement_line_id=tr['line_id'],
                           city_id=tcity['c'], warehouse_id=tcity['w'], period_month=OCT, service_date=on,
                           note=f"{NOTE} · train {r[2]} → {r[3]}, {boxes} boxes")
        made['transport'] += 1
        fr = addon_under(tr['line_id'], 'A16', on)
        B.add_line('transport', tid, line_kind='main', description=f"Train {r[2]} → {r[3]} · {boxes} boxes · freight · {fr['agreement_no']}", qty=1,
                   rate=0, amount=freight, unit='consignments', rate_source='actuals', agreement_line_id=fr['line_id'], addon_code='A16', ref=fr['agreement_no'])
        book = Decimal(str(freight))
        for code, amt, what in (('A11', pick, 'Pickup'), ('A12', drop, 'Delivery')):
            if not amt:
                continue
            a = addon_under(tr['line_id'], code, on)
            B.add_line('transport', tid, line_kind='addon', description=f"{what} · {a['agreement_no']}", qty=1, rate=a['rate'],
                       rate_source='agreement', agreement_line_id=a['line_id'], addon_code=code, ref=a['agreement_no'])
            book += a['rate']
        add('Mumbai train consignments (A24–A27)', book, total, 'Kolkata delivery ₹5,000 on the bill, ₹4,000 in the book' if drop == 5000 else None)
    return report, made


def main():
    apply = '--apply' in sys.argv
    with appmod.app.app_context():
        try:
            report, made = run()
            print(f"Transactions: {made['transport']} transport, {made['storage']} storage\n")
            print(f"{'':52} {'book ₹':>13} {'bill ₹':>13} {'book − bill':>13}")
            tb = tl = Decimal(0)
            for k, r in report.items():
                print(f"{k[:52]:52} {r['book']:>13,.0f} {r['bill']:>13,.0f} {r['book'] - r['bill']:>13,.0f}  {'; '.join(sorted(r['note']))}")
                tb += r['book']; tl += r['bill']
            print(f"{'Total':52} {tb:>13,.0f} {tl:>13,.0f} {tb - tl:>13,.0f}")
            print()
            print('Extra km (included in the groups above):')
            for e in extra_km_log:
                print('  ' + e)
            if apply:
                db.session.commit()
                print('\nWritten.')
            else:
                db.session.rollback()
                print('\nDry run: nothing written.')
        except BaseException:
            db.session.rollback()
            raise


if __name__ == '__main__':
    main()
