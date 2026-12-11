r"""Load what was billed in October 2026 into inventory.billed_reference (migration 036), to reconcile CoLo's transactions against.

    venv\Scripts\python.exe -X utf8 tools\load_billed_reference.py            dry run: totals per brand, nothing written
    venv\Scripts\python.exe -X utf8 tools\load_billed_reference.py --apply    replace October 2026's rows

Sources
- Every bill line of the price book form (forms/price_book_snapshot.json): level 'summary', counted in the billed total. Add-ons and
  extras under a line (parent_key) are amounts of their own on the bill, so they count too.
- Desi Farm Pune primary (SNA Milk): the three SNA Primary workbooks in Downloads, one row per truck per 10-day bill (level 'detail').
  They are the real Pune inter-city bills (user, 2026-12-09): counted, and the form's Pune inter-city lines are kept but not counted.
Compare: SELECT * FROM inventory.billed_vs_colo WHERE period_month = '2026-10-01'.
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
from services import agreement_import as AI
from services import october_form as F

OCT = date(2026, 10, 1)
FORM = 'price book form'
GOZERO_B2B = 61   # brand GoZero B2B (BR34), created 2026-12-09
DL = Path.home() / 'Downloads'
SNA = [('1–10', 'SNA Primary (1 Oct to 10 Oct).xlsx'), ('11–20', 'SNA Primary (11 Oct to 20 Oct).xlsx'),
       ('21–31', 'SNA Primary (21 Oct to 31 Oct).xlsx')]


def D(v):
    return Decimal(str(v or 0))


def _jitco():
    """Jitco = Joyco Hyper Trade Pvt Ltd (GSTIN 27AAFCJ9066P2ZO), a customer of its own from November; Joyco (BR02) is the firm."""
    bid = db.session.execute(text("SELECT brand_id FROM inventory.brands WHERE billing_gstin = '27AAFCJ9066P2ZO'")).scalar()
    if not bid:
        raise SystemExit('Jitco is not a CoLo customer yet: run tools/november_customers.py --apply first')
    return bid


def form_rows(brands, cities):
    out = []
    for b in F.state()['bill_lines']:
        bid = brands.get(b.get('customer'))
        if b.get('customer') == 'Go Zero Ice Cream' and 'B2B' in (b.get('bill_name') or ''):
            bid = GOZERO_B2B      # Go Zero is billed as two entities: the B2B bills go to GoZero B2B (BR34), the rest is B2C
        if (b.get('bill_name') or '').startswith('Jitco'):
            bid = _jitco()        # Joyco Hyper Trade Pvt Ltd: its own customer from November (tools/november_customers.py)
        if not bid:
            raise SystemExit(f"no CoLo brand for the form's customer {b.get('customer')!r}")
        out.append(dict(
            brand_id=bid, city_id=cities.get(b.get('city')), period_month=OCT, period_label=b.get('period'),
            bill_date=b.get('date') or None, bill_name=b.get('bill_name'), line_key=b['key'], parent_key=b.get('parent') or None,
            level='summary', in_total=True, category=b.get('category'), service=b.get('service'), resource=b.get('base') or None,
            temperature=b.get('temp') or None, duration=b.get('mode') or None, addons=b.get('addons') or None,
            qty=D(b['qty']) if str(b.get('qty') or '').replace('.', '', 1).isdigit() else None, amount=D(b.get('total')),
            gross=D(b['gross']) if b.get('gross') else None, source=b.get('source') or FORM,
            note='; '.join(x for x in (b.get('comment'), b.get('note')) if x) or None))
    return out


def sna_rows(brand_id, city_id):
    """Per truck per 10-day bill: the bill's Total (km amount + unloading + Mathadi); trip-priced trucks: the trips' sum."""
    out = []
    for cyc, fn in SNA:
        for ws in load_workbook(DL / fn, data_only=True):
            if ws.title.startswith('Total'):
                continue
            regn, cap = re.match(r'\s*(.+?)\s*\((\d+)\s*FT\)', ws.title).groups()
            regn = regn.replace(' ', '')
            head, mode, trips, total, title = None, 'trips', Decimal(0), None, None
            n = 0
            for r in ws.iter_rows(values_only=True):
                if isinstance(r[0], str) and 'Vehicle' in r[0] and r[0] != 'Vehicle No.' and not r[1]:
                    title = r[0].strip()
                if r[0] == 'Date':
                    head = [str(h or '').strip() for h in r]
                    mode = 'summary' if 'Monthly Fixed KM' in head else 'trips'
                    continue
                if head is None or r[0] in (None, ''):
                    continue
                g = dict(zip(head, r))
                if mode == 'trips' and hasattr(r[0], 'year'):
                    trips += D(g.get('Amount')) + D(g.get('Unloading Charges')) + D(g.get('Mathadi'))
                    n += 1
                elif mode == 'summary' and g.get('Total') is not None:
                    total = D(g['Total'])
            out.append(dict(
                brand_id=brand_id, city_id=city_id, period_month=OCT, period_label=cyc, bill_date=None,
                bill_name=f'SNA Primary ({cyc} Oct)', line_key=f'SNA {cyc} {regn}', parent_key=None, level='detail', in_total=True,
                category='T', service=title or ('Per trip' if total is None else None), resource=f'{cap} FT {regn}', temperature='TC',
                duration='P4' if total is None else 'P1', addons=None, qty=n, amount=total if total is not None else trips, gross=None,
                source=f'Downloads/{fn}', note='Per truck, per 10-day bill (km amount + unloading + Mathadi)'))
    return out


def main():
    apply = '--apply' in sys.argv
    with appmod.app.app_context():
        x = lambda sql, **p: db.session.execute(text(sql), p).mappings().all()
        brands = {b['form_name']: b['brand_id'] for b in AI.brands()}
        cities = {r['city_name']: r['city_id'] for r in x('SELECT city_id, city_name FROM inventory.cities')}
        rows = form_rows(brands, cities)
        for r in rows:   # Desi Farm's Pune inter-city: the SNA workbooks are the bills
            if r['brand_id'] == brands['Desi farm'] and r['city_id'] == cities['Pune'] and r['category'] == 'T'                     and (r['service'] or '').startswith('Inter-city'):
                r['in_total'] = False
                r['note'] = 'Not counted: the SNA Primary workbooks are the bills for this (level detail). ' + (r['note'] or '')
        rows += sna_rows(brands['Desi farm'], cities['Pune'])
        try:
            db.session.execute(text('DELETE FROM inventory.billed_reference WHERE period_month = :m'), {'m': OCT})
            cols = list(rows[0])
            for r in rows:
                db.session.execute(text(f"INSERT INTO inventory.billed_reference ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)})"), r)
            tot = defaultdict(lambda: [Decimal(0), 0])
            for r in rows:
                if r['in_total']:
                    tot[r['brand_id']][0] += r['amount']; tot[r['brand_id']][1] += 1
            names = {r['brand_id']: r['brand_name'] for r in x('SELECT brand_id, brand_name FROM inventory.brands')}
            print(f"{len(rows)} rows ({sum(1 for r in rows if not r['in_total'])} not counted)")
            for bid, (a, n) in sorted(tot.items(), key=lambda t: -t[1][0]):
                print(f'  {names[bid][:40]:40} {n:4} lines  ₹{a:>13,.0f}')
            print(f"  {'Total':40} {sum(t[1] for t in tot.values()):4} lines  ₹{sum(t[0] for t in tot.values()):>13,.0f}")
            sna = sum(r['amount'] for r in rows if r['level'] == 'detail')
            pune = sum(r['amount'] for r in rows if r['level'] == 'summary' and not r['in_total'])
            print(f'Desi Farm Pune inter-city: SNA workbooks ₹{sna:,.0f} counted; form ₹{pune:,.0f} not counted')
            for r in x("SELECT brand_name, billed, colo, colo_minus_billed FROM inventory.billed_vs_colo WHERE period_month = :m AND colo <> 0", m=OCT):
                print(f"  CoLo vs billed: {r['brand_name']}: billed ₹{r['billed']:,.0f}, CoLo ₹{r['colo']:,.0f}, CoLo − billed ₹{r['colo_minus_billed']:,.0f}")
            if apply:
                db.session.commit(); print('Written.')
            else:
                db.session.rollback(); print('Dry run: nothing written.')
        except BaseException:
            db.session.rollback()
            raise


if __name__ == '__main__':
    main()
