"""Payables on contracting v2 (migration 046; docs/contracting_model_v2.md §2 Payables). Never commits.

build_month(month, vendor)  rebuilds the DRAFT vendor bills of a month (approved ones are never touched), after re-pricing trip costs
from vendor agreements (usage.cost_usage):
    * one bill per vendor x billing period: a vendor agreement bills per its cycle (monthly or 1-10 / 11-20 / 21-end);
    * its contract lines (min_qty set: a monthly hire, a minimum of trips) bill their fee: min_qty x unit_rate per month (a third for a
      10-day bill), part periods / price changes by days;
    * trips on a monthly hire are included (Rs 0); on a per-trip minimum the first min_qty of the calendar month are included, the
      rest at the overage rate (empty = the unit rate); trips on a rate line at their cost;
    * trips with a cost but no vendor agreement line (typed on the sheet / Trip Board) on the vendor's monthly bill;
    * extras with a cost follow their trip; trips with no cost are left out (reported); Cologic's own trucks get no bill.
approve (VB/26-27/0001, due date), cancel, the vendor's own bill (number / date / amount; difference shown), payments (PV/…) knocked
off oldest due first, the vendor ledger and what we owe by vendor. No TDS / GST yet (decided 2026-12-20): amounts are gross.
"""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from services.colo_trips import cursor_of
from models import db
from services import usage as usage_svc
from services.invoicing import (D, InvoiceError, _one, _rate_on, _rows, _x, month_bounds, next_no, overlap, periods, r2,
                                _price_rows)

PayablesError = InvoiceError


def settings_days():
    r = _one("SELECT setting_value FROM inventory.settings WHERE setting_code = 'VENDOR_DEFAULT_TERMS_DAYS'")
    try:
        return int((r or {}).get('setting_value') or 0)
    except ValueError:
        return 0


class _Build:
    def __init__(self, first, last, user):
        self.first, self.last, self.user = first, last, user
        self.lines = defaultdict(list)
        self.usage_of = {}
        self.monthly = {}                       # vendor -> bill_id that ad-hoc trips can join
        self.placed = {}                        # main usage_id -> bill_id
        self.included = {}
        self.no_cost = set()

    def bill(self, vendor, f, t, agreement=None, city=None):
        return _x("""INSERT INTO inventory.vendor_bills (party_id, agreement_id, city_id, period_from, period_to, bill_date, created_by)
                     VALUES (:p, :a, :c, :f, :t, :t, :by) RETURNING bill_id""", p=vendor, a=agreement, c=city, f=f, t=t, by=self.user).scalar()

    def line(self, bid, usage_ids=(), **ln):
        self.lines[bid].append(ln)
        self.usage_of[(bid, len(self.lines[bid]) - 1)] = list(usage_ids)


def _agreement_bills(b, a):
    lines = _rows("""SELECT l.*, i.name AS item_name, i.duration, i.unit AS item_unit FROM inventory.agreement_lines l
                       JOIN inventory.items i ON i.item_id = l.item_id
                      WHERE l.agreement_id = :a AND l.is_active ORDER BY l.line_no""", a=a['agreement_id'])
    by_id = {ln['line_id']: ln for ln in lines}
    for p_from, p_to, frac in periods(a['billing_cycle'], b.first, b.last):
        span = overlap(p_from, p_to, a['start_date'], a['end_date'])
        if not span:
            continue
        bid = b.bill(a['party_id'], p_from, p_to, a['agreement_id'], a['city_id'])
        if a['billing_cycle'] == 'monthly':
            b.monthly.setdefault(a['party_id'], bid)
        period_days = (p_to - p_from).days + 1
        billed = _one("""SELECT 1 FROM inventory.vendor_bills WHERE agreement_id = :a AND period_from = :f AND period_to = :t
                           AND status = 'approved'""", a=a['agreement_id'], f=p_from, t=p_to)
        for ln in lines:
            if ln['min_qty'] is None or ln['parent_line_id'] or billed:
                continue
            lspan = overlap(span[0], span[1], ln['from_date'], ln['to_date'])
            if not lspan:
                continue
            for pr in _price_rows(ln['line_id'], *lspan):
                if pr['unit_rate'] is None:
                    continue
                o = overlap(lspan[0], lspan[1], pr['from_date'], pr['to_date'])
                share = frac * Decimal((o[1] - o[0]).days + 1) / period_days
                part = '' if share == 1 else (' · ⅓ of the month' if share == frac else f' · {o[0]:%d}–{o[1]:%d %b}')
                veh = f" · {ln['vehicleid']}" if ln['vehicleid'] else ''
                b.line(bid, kind='fee', item_id=ln['item_id'], agreement_line_id=ln['line_id'], vehicleid=ln['vehicleid'],
                       description=f"{ln['item_name']}{veh} · {ln['code']} · monthly{part}", qty=ln['min_qty'],
                       unit=(ln['item_unit'] or '').lower() or None, rate=pr['unit_rate'],
                       amount=r2(D(ln['min_qty']) * D(pr['unit_rate']) * share))
        us = _rows("""SELECT * FROM inventory.usage WHERE vendor_id = :v AND buy_line_id = ANY(:ids) AND parent_usage_id IS NULL
                        AND status <> 'cancelled' AND vendor_bill_line_id IS NULL AND usage_date BETWEEN :f AND :t
                      ORDER BY usage_date, usage_id""", v=a['party_id'], ids=list(by_id) or [0], f=p_from, t=p_to)
        groups = defaultdict(list)
        for u in us:
            ln = by_id[u['buy_line_id']]
            if ln['min_qty'] is not None and 'MONTH' in (ln['duration'], ln['item_unit']):
                groups[(ln['line_id'], 'included', None)].append(u)
                continue
            if ln['min_qty'] is not None:
                if ln['line_id'] not in b.included:
                    b.included[ln['line_id']] = D(_x("""SELECT COALESCE(sum(COALESCE(u.qty, 1)), 0) FROM inventory.usage u
                          JOIN inventory.vendor_bill_lines bl ON bl.line_id = u.vendor_bill_line_id
                          JOIN inventory.vendor_bills vb ON vb.bill_id = bl.bill_id
                         WHERE u.buy_line_id = :l AND bl.kind = 'included' AND vb.status = 'approved'
                           AND u.usage_date BETWEEN :f AND :t""", l=ln['line_id'], f=b.first, t=b.last).scalar())
                q = D(u['qty'] or 1)
                if b.included[ln['line_id']] + q <= D(ln['min_qty']):
                    b.included[ln['line_id']] += q
                    groups[(ln['line_id'], 'included', None)].append(u)
                else:
                    r = _rate_on(ln['line_id'], u['usage_date'])
                    groups[(ln['line_id'], 'overage', D(r['overage_rate'] or r['unit_rate'] or u['buy_rate']))].append(u)
                continue
            if u['buy_amount'] is None:
                b.no_cost.add(u['usage_id'])
                continue
            groups[(ln['line_id'], 'trip', D(u['buy_rate']) if u['buy_rate'] is not None else None)].append(u)
        for (lid, kind, rate), g in groups.items():
            ln = by_id[lid]
            qty = sum(D(u['qty'] or 1) for u in g)
            amt = Decimal(0) if kind == 'included' else (r2(qty * rate) if kind == 'overage' else r2(sum(D(u['buy_amount']) for u in g)))
            label = ('covered by the hire / minimum' if kind == 'included' else
                     f"beyond the {ln['min_qty']:g} minimum" if kind == 'overage' else '')
            b.line(bid, [u['usage_id'] for u in g], kind=kind, item_id=ln['item_id'], agreement_line_id=lid, vehicleid=ln['vehicleid'],
                   description=f"{ln['item_name']} · {ln['code']}" + (f' · {label}' if label else '') + f' · {len(g)} trip{"s" if len(g) > 1 else ""}',
                   qty=qty, unit=(ln['item_unit'] or '').lower() or None,
                   rate=None if kind == 'included' else (rate if len({D(u['buy_amount'] or 0) for u in g}) == 1 or kind == 'overage' else None),
                   amount=amt)
            for u in g:
                b.placed[u['usage_id']] = bid


def _adhoc(b, vendor):
    us = _rows("""SELECT u.*, i.name AS item_name, t.city_id FROM inventory.usage u LEFT JOIN inventory.items i ON i.item_id = u.item_id
                    LEFT JOIN inventory.colo_trips t ON t.trip_id = u.trip_id
                    JOIN inventory.parties v ON v.party_id = u.vendor_id
                   WHERE u.parent_usage_id IS NULL AND u.status <> 'cancelled' AND u.vendor_bill_line_id IS NULL AND u.buy_line_id IS NULL
                     AND COALESCE(v.vendor_kind, '') <> 'own' AND u.usage_date BETWEEN :f AND :t
                     AND (CAST(:v AS integer) IS NULL OR u.vendor_id = CAST(:v AS integer))
                   ORDER BY u.vendor_id, u.usage_date, u.usage_id""", f=b.first, t=b.last, v=vendor)
    groups = defaultdict(list)
    for u in us:
        if u['buy_amount'] is None:
            b.no_cost.add(u['usage_id'])
            continue
        if u['vendor_id'] not in b.monthly:
            b.monthly[u['vendor_id']] = b.bill(u['vendor_id'], b.first, b.last, city=u['city_id'])
        groups[(b.monthly[u['vendor_id']], u['item_id'], u['vehicleid'])].append(u)
    for (bid, item, veh), g in groups.items():
        amts = {D(u['buy_amount']) for u in g}
        b.line(bid, [u['usage_id'] for u in g], kind='trip', item_id=item, vehicleid=veh,
               description=f"{g[0]['item_name'] or 'Trip (no Price Book item)'}{f' · {veh}' if veh else ''} · {len(g)} trip{'s' if len(g) > 1 else ''}"
               + (' · as per trip sheet' if g[0]['source_type'] == 'sheet_row' else ''),
               qty=len(g), unit='trip', rate=amts.pop() if len(amts) == 1 else None, amount=r2(sum(D(u['buy_amount']) for u in g)))
        for u in g:
            b.placed[u['usage_id']] = bid


def _extras(b):
    if not b.placed:
        return
    kids = _rows("""SELECT u.*, i.name AS item_name FROM inventory.usage u LEFT JOIN inventory.items i ON i.item_id = u.item_id
                     WHERE u.parent_usage_id = ANY(:ids) AND u.status <> 'cancelled' AND u.vendor_bill_line_id IS NULL
                       AND u.buy_amount IS NOT NULL ORDER BY u.usage_id""", ids=list(b.placed))
    groups = defaultdict(list)
    for k in kids:
        groups[(b.placed[k['parent_usage_id']], k['item_id'], k['item_name'] or k['description'])].append(k)
    for (bid, item, name), g in groups.items():
        b.line(bid, [k['usage_id'] for k in g], kind='extra', item_id=item, description=f'{name} · {len(g)}', qty=len(g), unit=None,
               rate=None, amount=r2(sum(D(k['buy_amount']) for k in g)))


def total(bid):
    _x("""UPDATE inventory.vendor_bills SET total = (SELECT COALESCE(sum(amount), 0) FROM inventory.vendor_bill_lines WHERE bill_id = :b),
                 updated_at = now() WHERE bill_id = :b""", b=bid)


def clear_drafts(first, last, vendor=None):
    ids = [r['bill_id'] for r in _rows("""SELECT bill_id FROM inventory.vendor_bills WHERE status = 'draft' AND period_from >= :f
                                           AND period_to <= :t AND (CAST(:v AS integer) IS NULL OR party_id = CAST(:v AS integer))""",
                                       f=first, t=last, v=vendor)]
    if ids:
        _x("""UPDATE inventory.usage SET vendor_bill_line_id = NULL WHERE vendor_bill_line_id IN
              (SELECT line_id FROM inventory.vendor_bill_lines WHERE bill_id = ANY(:ids))""", ids=ids)
        _x('DELETE FROM inventory.vendor_bills WHERE bill_id = ANY(:ids)', ids=ids)
    return len(ids)


def build_month(month, vendor=None, user=None):
    """-> {bills, lines, trips, no cost, drafts replaced, costed from agreements}."""
    first, last = month_bounds(month)
    costed = usage_svc.cost_usage(cursor_of(db.session), 'u.usage_date BETWEEN %(f)s AND %(t)s AND (%(v)s IS NULL OR u.vendor_id = %(v)s)',
                                  f=first, t=last, v=vendor)
    removed = clear_drafts(first, last, vendor)
    b = _Build(first, last, user)
    for a in _rows("""SELECT * FROM inventory.agreements WHERE side = 'buy' AND status <> 'closed' AND start_date <= :t
                        AND COALESCE(end_date, '9999-12-31') >= :f AND (CAST(:v AS integer) IS NULL OR party_id = CAST(:v AS integer))
                      ORDER BY party_id, code""", f=first, t=last, v=vendor):
        _agreement_bills(b, a)
    _adhoc(b, vendor)
    _extras(b)
    n_lines = n_usage = 0
    for bid in list(b.lines):
        for i, ln in enumerate(b.lines[bid], 1):
            ln = dict({'item_id': None, 'agreement_line_id': None, 'vehicleid': None, 'qty': None, 'unit': None, 'rate': None}, **ln)
            lid = _x("""INSERT INTO inventory.vendor_bill_lines (bill_id, line_no, kind, item_id, agreement_line_id, vehicleid, description,
                            qty, unit, rate, amount)
                        VALUES (:b, :n, :kind, :item_id, :agreement_line_id, :vehicleid, :description, :qty, :unit, :rate, :amount)
                        RETURNING line_id""", b=bid, n=i, **ln).scalar()
            ids = b.usage_of[(bid, i - 1)]
            if ids:
                _x('UPDATE inventory.usage SET vendor_bill_line_id = :l WHERE usage_id = ANY(:ids)', l=lid, ids=ids)
                n_usage += len(ids)
            n_lines += 1
        total(bid)
    _x("""DELETE FROM inventory.vendor_bills vb WHERE status = 'draft' AND period_from >= :f AND period_to <= :t
                   AND NOT EXISTS (SELECT 1 FROM inventory.vendor_bill_lines l WHERE l.bill_id = vb.bill_id)""", f=first, t=last).rowcount
    return {'bills': len(b.lines), 'lines': n_lines, 'usage rows': n_usage, 'trips with no cost': len(b.no_cost),
            'costed from agreements': costed, 'drafts replaced': removed}


# ---------------------------------------------------------------------------------------------------------------- approve / cancel
def approve(bid, user=None):
    bl = _one("""SELECT vb.*, p.payment_terms_days FROM inventory.vendor_bills vb JOIN inventory.parties p ON p.party_id = vb.party_id
                  WHERE vb.bill_id = :b FOR UPDATE OF vb""", b=bid)
    if not bl:
        raise PayablesError('bill not found')
    if bl['status'] != 'draft':
        raise PayablesError(f"This bill is {bl['status']}: only a draft can be approved.")
    if bl['bill_date'] > date.today():
        raise PayablesError(f"The bill is dated {bl['bill_date']:%d %b %Y}, in the future: change the date or wait.")
    total(bid)
    if not _x('SELECT count(*) FROM inventory.vendor_bill_lines WHERE bill_id = :b', b=bid).scalar():
        raise PayablesError('The bill has no lines.')
    agmt = _one('SELECT payment_terms_days FROM inventory.agreements WHERE agreement_id = :a', a=bl['agreement_id']) if bl['agreement_id'] else None
    days = (agmt or {}).get('payment_terms_days') or bl['payment_terms_days'] or settings_days()
    no = next_no('vendor_bill', bl['bill_date'])
    _x("""UPDATE inventory.vendor_bills SET status = 'approved', bill_no = :n, due_date = :due, approved_by = :by, approved_at = now(),
                  updated_at = now() WHERE bill_id = :b""", n=no, due=bl['bill_date'] + timedelta(days=days), by=user, b=bid)
    return no


def cancel(bid, reason, user=None):
    bl = _one('SELECT status FROM inventory.vendor_bills WHERE bill_id = :b FOR UPDATE', b=bid)
    if not bl:
        raise PayablesError('bill not found')
    if not (reason or '').strip():
        raise PayablesError('Say why the bill is cancelled.')
    if bl['status'] != 'approved':
        raise PayablesError('Only an approved bill can be cancelled (a draft is rebuilt).')
    if _one("""SELECT 1 FROM inventory.bill_allocations a JOIN inventory.payments p ON p.payment_id = a.payment_id
                WHERE a.bill_id = :b AND p.status = 'active'""", b=bid):
        raise PayablesError('Payments are knocked off against it: remove those first.')
    _x("""UPDATE inventory.usage SET vendor_bill_line_id = NULL, updated_at = now() WHERE vendor_bill_line_id IN
          (SELECT line_id FROM inventory.vendor_bill_lines WHERE bill_id = :b)""", b=bid)
    _x("UPDATE inventory.vendor_bills SET status = 'cancelled', cancel_reason = :r, updated_at = now() WHERE bill_id = :b",
       r=reason.strip(), b=bid)


def balance(bid):
    r = _one('SELECT balance FROM inventory.bill_balances WHERE bill_id = :b', b=bid)
    return D(r['balance']) if r else Decimal(0)


# ---------------------------------------------------------------------------------------------------------------- payments
def allocate(pid, allocations, user=None):
    pm = _one('SELECT * FROM inventory.payments WHERE payment_id = :p FOR UPDATE', p=pid)
    if not pm or pm['status'] != 'active':
        raise PayablesError('payment not found or cancelled')
    left = D(pm['amount']) - D(_x('SELECT COALESCE(sum(amount), 0) FROM inventory.bill_allocations WHERE payment_id = :p', p=pid).scalar())
    for a in allocations:
        amt = r2(a.get('amount') or 0)
        if amt <= 0:
            continue
        bl = _one('SELECT party_id, status, bill_no FROM inventory.vendor_bills WHERE bill_id = :b FOR UPDATE', b=a['bill_id'])
        if not bl or bl['status'] != 'approved' or bl['party_id'] != pm['party_id']:
            raise PayablesError("Knock off only against this vendor's approved bills.")
        if amt > balance(a['bill_id']):
            raise PayablesError(f"{bl['bill_no']} has only ₹{balance(a['bill_id']):,.2f} left to pay.")
        if amt > left:
            raise PayablesError(f'The payment has only ₹{left:,.2f} left to knock off.')
        _x("""INSERT INTO inventory.bill_allocations (bill_id, payment_id, amount, allocated_on, created_by)
              VALUES (:b, :p, :a, :d, :by)""", b=a['bill_id'], p=pid, a=amt, d=pm['payment_date'], by=user)
        left -= amt
    return left


def auto_allocate(pid, user=None):
    pm = _one('SELECT party_id FROM inventory.payments WHERE payment_id = :p', p=pid)
    left = allocate(pid, [], user)
    for bl in _rows("""SELECT b.bill_id, b.balance FROM inventory.bill_balances b WHERE b.party_id = :v AND b.balance > 0
                        ORDER BY b.due_date NULLS LAST, b.bill_date, b.bill_id""", v=pm['party_id']):
        if left <= 0:
            break
        left = allocate(pid, [{'bill_id': bl['bill_id'], 'amount': min(left, D(bl['balance']))}], user)
    return left


def new_payment(d, user=None):
    if not d.get('party_id'):
        raise PayablesError('pick the vendor')
    amt = r2(d.get('amount') or 0)
    if amt <= 0:
        raise PayablesError('the amount paid must be more than 0')
    pdate = d['payment_date']
    if pdate > date.today():
        raise PayablesError('The payment date cannot be in the future.')
    if (d.get('mode') or 'bank') not in ('bank', 'upi', 'cheque', 'cash', 'other'):
        raise PayablesError('mode must be bank, upi, cheque, cash or other')
    pid = _x("""INSERT INTO inventory.payments (payment_no, party_id, payment_date, amount, mode, reference, note, created_by)
                VALUES (:n, :p, :d, :a, :m, :r, :note, :by) RETURNING payment_id""",
             n=next_no('payment', pdate), p=d['party_id'], d=pdate, a=amt, m=d.get('mode') or 'bank',
             r=(d.get('reference') or '').strip() or None, note=(d.get('note') or '').strip() or None, by=user).scalar()
    if d.get('allocations'):
        allocate(pid, d['allocations'], user)
    elif d.get('auto_allocate', True):
        auto_allocate(pid, user)
    return pid


def cancel_payment(pid, user=None):
    pm = _one('SELECT status FROM inventory.payments WHERE payment_id = :p FOR UPDATE', p=pid)
    if not pm or pm['status'] != 'active':
        raise PayablesError('payment not found or already cancelled')
    _x('DELETE FROM inventory.bill_allocations WHERE payment_id = :p', p=pid)
    _x("UPDATE inventory.payments SET status = 'cancelled', updated_at = now() WHERE payment_id = :p", p=pid)
