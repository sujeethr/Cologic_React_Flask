"""Invoices and receivables on contracting v2 (migration 045; docs/contracting_model_v2.md). Never commits.

build_month(month, party_id)  rebuilds the DRAFT invoices of a month from agreements and usage (issued ones are never touched):
    * one invoice per customer x category x billing period: an agreement bills per its cycle (monthly, or 1-10 / 11-20 / 21-end);
    * contract lines (min_qty set) bill their fee: min_qty x unit_rate per month (a third for a 10-day bill), part periods by days,
      a price change inside the period split by days;
    * usage on a contract line: a month-hire item covers every trip (included, Rs 0); a per-trip contract includes the first min_qty
      of the calendar month, the rest at the overage rate (empty = the unit rate); usage on a rate line at its own amount;
    * ad-hoc usage (no agreement line: trip sheets, quotes) on the customer's monthly invoice of that category and state (the
      agreement's monthly invoice when there is one, else its own);
    * extras follow their trip, as add-on lines; usage without an amount is left out (reported).
issue / cancel invoices, receipts with allocations, credit notes, the ledger and outstanding by customer.
GST per line (items.gst_rate / hsn_sac); CGST + SGST when the customer's state = the billing state, else IGST; total rounded.
"""
import calendar
from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import text

from models import db

PREFIX = {'invoice': 'CL', 'credit_note': 'CN', 'receipt': 'RC', 'vendor_bill': 'VB', 'payment': 'PV'}
TWO = Decimal('0.01')


class InvoiceError(ValueError):
    pass


def _rows(sql, **p):
    return [dict(r._mapping) for r in db.session.execute(text(sql), p)]


def _one(sql, **p):
    r = _rows(sql, **p)
    return r[0] if r else None


def _x(sql, **p):
    return db.session.execute(text(sql), p)


def D(v):
    return Decimal(str(v)) if v is not None else Decimal('0')


def r2(v):
    return D(v).quantize(TWO, ROUND_HALF_UP)


def fy(d):
    y = d.year if d.month >= 4 else d.year - 1
    return f'{y % 100:02d}-{(y + 1) % 100:02d}'


def next_no(doc_type, d):
    """CL/26-27/0001 …: the series of the financial year of d, one row per type + year (UPSERT = no gaps under concurrency)."""
    n = _x("""INSERT INTO inventory.number_series (doc_type, fy, last_no) VALUES (:t, :f, 1)
              ON CONFLICT (doc_type, fy) DO UPDATE SET last_no = number_series.last_no + 1 RETURNING last_no""",
           t=doc_type, f=fy(d)).scalar()
    return f'{PREFIX[doc_type]}/{fy(d)}/{n:04d}'


def month_bounds(month):
    try:
        first = date.fromisoformat(f'{month}-01')
    except (TypeError, ValueError):
        raise InvoiceError('month must be YYYY-MM')
    return first, first.replace(day=calendar.monthrange(first.year, first.month)[1])


def periods(cycle, first, last):
    """(from, to, fraction of the month's fee a full period carries)."""
    if cycle == '10-day':
        return [(first, first.replace(day=10), Decimal(1) / 3), (first.replace(day=11), first.replace(day=20), Decimal(1) / 3),
                (first.replace(day=21), last, Decimal(1) / 3)]
    return [(first, last, Decimal(1))]


def overlap(a1, a2, b1, b2):
    s, e = max(a1, b1 or a1), min(a2, b2 or a2)
    return (s, e) if s <= e else None


def settings():
    return {r['setting_code']: r['setting_value'] or '' for r in _rows(
        "SELECT setting_code, setting_value FROM inventory.settings WHERE setting_code LIKE 'COMPANY_%' OR setting_code LIKE 'INVOICE_%'")}


def supplier(warehouse_id=None, city_id=None):
    """(gstin, state) we bill from: the warehouse's GSTIN (a registration per state), else the company GSTIN (one registration
    for all), else none yet + the state of the warehouse / trip city."""
    w = _one("""SELECT w.gstin, c.state_code FROM inventory.warehouses w LEFT JOIN inventory.cities c ON c.city_id = w.warehouse_parent_city_id
                 WHERE w.warehouse_id = :w""", w=warehouse_id) if warehouse_id else None
    state = (w and w['state_code']) or (_one('SELECT state_code FROM inventory.cities WHERE city_id = :c', c=city_id) or {}).get('state_code')
    if w and w['gstin']:
        return w['gstin'], w['gstin'][:2]
    g = settings().get('COMPANY_GSTIN', '').strip().upper()
    if g:
        return g, g[:2]
    return None, state


# ---------------------------------------------------------------------------------------------------------------- build
class _Build:
    def __init__(self, first, last, user):
        self.first, self.last, self.user = first, last, user
        self.inv_lines = defaultdict(list)      # invoice_id -> [line dicts]
        self.usage_of = defaultdict(list)       # (invoice_id, line index) -> usage ids
        self.monthly = {}                       # (party, category, state) -> invoice_id (a monthly invoice adhoc usage can join)
        self.placed = {}                        # main usage_id -> invoice_id
        self.skipped = []
        self.included = {}                      # contract line -> units included so far this month (issued bills + this build)

    def invoice(self, party, category, period_from, period_to, agreement=None, warehouse=None, city=None):
        p = _one('SELECT gstin, state_code FROM inventory.parties WHERE party_id = :p', p=party)
        gstin, state = supplier(warehouse, city)
        iid = _x("""INSERT INTO inventory.invoices (party_id, category_code, agreement_id, warehouse_id, period_from, period_to,
                        invoice_date, supplier_gstin, supplier_state, customer_gstin, place_of_supply, created_by)
                    VALUES (:p, :c, :a, :w, :f, :t, :t, :sg, :ss, :cg, :pos, :by) RETURNING invoice_id""",
                 p=party, c=category, a=agreement, w=warehouse, f=period_from, t=period_to, sg=gstin, ss=state,
                 cg=p['gstin'] if p else None, pos=(p and p['state_code']) or state, by=self.user).scalar()
        return iid, gstin or state             # the key invoices group by: the billing GSTIN, else the state

    def line(self, iid, usage_ids=(), **ln):
        self.inv_lines[iid].append(ln)
        self.usage_of[(iid, len(self.inv_lines[iid]) - 1)] = list(usage_ids)


def _price_rows(line_id, d1, d2):
    return _rows("""SELECT from_date, to_date, unit_rate, overage_rate FROM inventory.agreement_line_prices
                     WHERE line_id = :l AND from_date <= :b AND COALESCE(to_date, '9999-12-31') >= :a ORDER BY from_date""",
                 l=line_id, a=d1, b=d2)


def _rate_on(line_id, d):
    r = _one("""SELECT unit_rate, overage_rate FROM inventory.agreement_line_prices
                 WHERE line_id = :l AND :d BETWEEN from_date AND COALESCE(to_date, '9999-12-31')""", l=line_id, d=d)
    return r or {'unit_rate': None, 'overage_rate': None}


def _agreement_invoices(b, a, party_filter):
    lines = _rows("""SELECT l.*, i.name AS item_name, i.code AS item_code, i.duration, i.unit AS item_unit, i.hsn_sac, i.gst_rate
                       FROM inventory.agreement_lines l JOIN inventory.items i ON i.item_id = l.item_id
                      WHERE l.agreement_id = :a AND l.is_active ORDER BY l.line_no""", a=a['agreement_id'])
    by_id = {ln['line_id']: ln for ln in lines}
    month_days = (b.last - b.first).days + 1
    for p_from, p_to, frac in periods(a['billing_cycle'], b.first, b.last):
        span = overlap(p_from, p_to, a['start_date'], a['end_date'])
        if not span:
            continue
        iid, state = b.invoice(a['party_id'], a['category_code'], p_from, p_to, a['agreement_id'], a['warehouse_id'], a['city_id'])
        if a['billing_cycle'] == 'monthly':
            b.monthly.setdefault((a['party_id'], a['category_code'], state), iid)
        period_days = (p_to - p_from).days + 1
        # contract fees, unless an issued invoice already billed this period (then only usage that came later)
        billed = _one("""SELECT 1 FROM inventory.invoices WHERE agreement_id = :a AND period_from = :f AND period_to = :t
                           AND status = 'issued'""", a=a['agreement_id'], f=p_from, t=p_to)
        for ln in lines:
            if ln['min_qty'] is None or billed:
                continue
            lspan = overlap(span[0], span[1], ln['from_date'], ln['to_date'])
            if not lspan:
                continue
            for pr in _price_rows(ln['line_id'], *lspan):
                if pr['unit_rate'] is None:
                    continue
                o = overlap(lspan[0], lspan[1], pr['from_date'], pr['to_date'])
                share = frac * Decimal((o[1] - o[0]).days + 1) / period_days
                amt = r2(D(ln['min_qty']) * D(pr['unit_rate']) * share)
                part = '' if share == 1 else (' · ⅓ of the month' if share == frac and frac != 1 else
                                              f' · {o[0]:%d %b}–{o[1]:%d %b} ({(o[1] - o[0]).days + 1} of {month_days} days)'
                                              if frac == 1 else f' · {o[0]:%d}–{o[1]:%d %b}')
                b.line(iid, kind='fee', item_id=ln['item_id'], agreement_line_id=ln['line_id'],
                       description=f"{ln['item_name']} · {ln['code']} · monthly fee{part}", qty=ln['min_qty'],
                       unit=(ln['item_unit'] or '').lower() or None, rate=pr['unit_rate'], amount=amt,
                       hsn_sac=ln['hsn_sac'], gst_rate=ln['gst_rate'] or 0)
        # usage on this agreement's lines
        us = _rows("""SELECT * FROM inventory.usage WHERE party_id = :p AND sell_line_id = ANY(:ids) AND parent_usage_id IS NULL
                        AND status = 'draft' AND invoice_line_id IS NULL AND usage_date BETWEEN :f AND :t ORDER BY usage_date, usage_id""",
                   p=a['party_id'], ids=list(by_id), f=p_from, t=p_to)
        groups = defaultdict(list)
        for u in us:
            ln = by_id[u['sell_line_id']]
            if ln['min_qty'] is not None and (ln['duration'] == 'MONTH' or ln['item_unit'] == 'MONTH'):
                groups[(ln['line_id'], 'included', None)].append(u)
                continue
            if ln['min_qty'] is not None:            # per-trip contract: count down the month's allowance
                if ln['line_id'] not in b.included:
                    b.included[ln['line_id']] = D(_x("""SELECT COALESCE(sum(COALESCE(u.qty, 1)), 0) FROM inventory.usage u
                              JOIN inventory.invoice_lines il ON il.line_id = u.invoice_line_id
                              JOIN inventory.invoices i ON i.invoice_id = il.invoice_id
                             WHERE u.sell_line_id = :l AND il.kind = 'included' AND i.status = 'issued'
                               AND u.usage_date BETWEEN :f AND :t""", l=ln['line_id'], f=b.first, t=b.last).scalar())
                q = D(u['qty'] or 1)
                if b.included[ln['line_id']] + q <= D(ln['min_qty']):
                    b.included[ln['line_id']] += q
                    groups[(ln['line_id'], 'included', None)].append(u)
                else:
                    r = _rate_on(ln['line_id'], u['usage_date'])
                    groups[(ln['line_id'], 'overage', D(r['overage_rate'] or r['unit_rate'] or u['sell_rate']))].append(u)
                continue
            if u['sell_amount'] is None:
                b.skipped.append(u['usage_id'])
                continue
            groups[(ln['line_id'], 'usage', D(u['sell_rate']) if u['sell_rate'] is not None else None)].append(u)
        for (lid, kind, rate), g in groups.items():
            ln = by_id[lid]
            qty = sum(D(u['qty'] or 1) for u in g)
            amt = Decimal(0) if kind == 'included' else (r2(qty * rate) if rate is not None else r2(sum(D(u['sell_amount']) for u in g)))
            label = ('included in the contract' if kind == 'included' else
                     f"beyond the {ln['min_qty']:g} in the contract" if kind == 'overage' else '')
            b.line(iid, [u['usage_id'] for u in g], kind=kind, item_id=ln['item_id'], agreement_line_id=lid,
                   description=f"{ln['item_name']} · {ln['code']}" + (f' · {label}' if label else '') + f" · {qty:g} {(ln['item_unit'] or '').lower()}",
                   qty=qty, unit=(ln['item_unit'] or '').lower() or None, rate=None if kind == 'included' else rate, amount=amt,
                   hsn_sac=ln['hsn_sac'], gst_rate=ln['gst_rate'] or 0)
            for u in g:
                b.placed[u['usage_id']] = iid


SOURCE_WORDS = {'sheet': 'as per trip sheet', 'quote': 'as quoted', 'manual': 'as agreed', 'rate_card': 'at the rate card'}


def _adhoc(b, party_filter):
    us = _rows("""SELECT u.*, i.name AS item_name, i.unit AS item_unit, i.hsn_sac, i.gst_rate, t.city_id
                    FROM inventory.usage u LEFT JOIN inventory.items i ON i.item_id = u.item_id
                    LEFT JOIN inventory.colo_trips t ON t.trip_id = u.trip_id
                   WHERE u.parent_usage_id IS NULL AND u.status = 'draft' AND u.invoice_line_id IS NULL AND u.sell_line_id IS NULL
                     AND u.usage_date BETWEEN :f AND :t AND (CAST(:p AS integer) IS NULL OR u.party_id = CAST(:p AS integer))
                   ORDER BY u.party_id, u.usage_date, u.usage_id""", f=b.first, t=b.last, p=party_filter)
    groups = defaultdict(list)
    for u in us:
        if u['sell_amount'] is None:
            b.skipped.append(u['usage_id'])
            continue
        g, st = supplier(None, u['city_id'])
        key = (u['party_id'], u['category_code'], g or st)
        if key not in b.monthly:
            b.monthly[key], _ = b.invoice(u['party_id'], u['category_code'], b.first, b.last, city=u['city_id'])
        groups[(b.monthly[key], u['item_id'], u['rate_source'])].append(u)
    for (iid, item, src), g in groups.items():
        u0 = g[0]
        amt = r2(sum(D(u['sell_amount']) for u in g))
        rates = {D(u['sell_amount']) for u in g}
        name = u0['item_name'] or 'Trip (no Price Book item)'
        b.line(iid, [u['usage_id'] for u in g], kind='usage', item_id=item, description=f"{name} · {len(g)} trip{'s' if len(g) > 1 else ''}"
               + (f" {SOURCE_WORDS[src]}" if src in SOURCE_WORDS else ''), qty=len(g), unit='trip',
               rate=rates.pop() if len(rates) == 1 else None, amount=amt, hsn_sac=u0['hsn_sac'] or '996511', gst_rate=u0['gst_rate'] or 18)
        for u in g:
            b.placed[u['usage_id']] = iid


def _extras(b):
    if not b.placed:
        return
    kids = _rows("""SELECT u.*, i.name AS item_name, i.hsn_sac, i.gst_rate FROM inventory.usage u LEFT JOIN inventory.items i ON i.item_id = u.item_id
                     WHERE u.parent_usage_id = ANY(:ids) AND u.status = 'draft' AND u.invoice_line_id IS NULL ORDER BY u.usage_id""",
                 ids=list(b.placed))
    groups = defaultdict(list)
    for k in kids:
        if k['sell_amount'] is None:
            b.skipped.append(k['usage_id'])
            continue
        groups[(b.placed[k['parent_usage_id']], k['item_id'], k['item_name'] or k['description'], k['sell_line_id'])].append(k)
    for (iid, item, name, lid), g in groups.items():
        amt = r2(sum(D(k['sell_amount']) for k in g))
        qty = sum(D(k['qty'] or 1) for k in g)
        rates = {D(k['sell_rate']) for k in g if k['sell_rate'] is not None}
        b.line(iid, [k['usage_id'] for k in g], kind='addon', item_id=item, agreement_line_id=lid, description=f'{name} · {qty:g}',
               qty=qty, unit=None, rate=rates.pop() if len(rates) == 1 and len(g) == len([k for k in g if k['sell_rate'] is not None]) else None,
               amount=amt, hsn_sac=g[0]['hsn_sac'] or '996511', gst_rate=g[0]['gst_rate'] if g[0]['gst_rate'] is not None else 18)


def totals(iid):
    """Tax per line, CGST + SGST or IGST, round-off; written on the invoice."""
    inv = _one('SELECT supplier_state, place_of_supply FROM inventory.invoices WHERE invoice_id = :i', i=iid)
    _x('UPDATE inventory.invoice_lines SET tax_amount = round(amount * gst_rate / 100, 2) WHERE invoice_id = :i', i=iid)
    s = _one('SELECT COALESCE(sum(amount), 0) AS taxable, COALESCE(sum(tax_amount), 0) AS tax FROM inventory.invoice_lines WHERE invoice_id = :i', i=iid)
    intra = not inv['place_of_supply'] or not inv['supplier_state'] or inv['place_of_supply'] == inv['supplier_state']
    tax = D(s['tax'])
    cgst = r2(tax / 2) if intra else Decimal(0)
    sgst = tax - cgst if intra else Decimal(0)
    igst = Decimal(0) if intra else tax
    gross = D(s['taxable']) + tax
    total = gross.quantize(Decimal('1'), ROUND_HALF_UP)
    _x("""UPDATE inventory.invoices SET taxable = :tx, cgst = :c, sgst = :s, igst = :g, round_off = :ro, total = :t, updated_at = now()
           WHERE invoice_id = :i""", tx=s['taxable'], c=cgst, s=sgst, g=igst, ro=total - gross, t=total, i=iid)


def clear_drafts(first, last, party=None):
    ids = [r['invoice_id'] for r in _rows("""SELECT invoice_id FROM inventory.invoices WHERE status = 'draft' AND period_from >= :f
                                               AND period_to <= :t AND (CAST(:p AS integer) IS NULL OR party_id = CAST(:p AS integer))""",
                                          f=first, t=last, p=party)]
    if ids:
        _x("""UPDATE inventory.usage SET invoice_line_id = NULL WHERE invoice_line_id IN
              (SELECT line_id FROM inventory.invoice_lines WHERE invoice_id = ANY(:ids))""", ids=ids)
        _x('DELETE FROM inventory.invoices WHERE invoice_id = ANY(:ids)', ids=ids)
    return len(ids)


def build_month(month, party_id=None, user=None):
    """-> {invoices, lines, usage, skipped, removed}: the month's drafts rebuilt."""
    first, last = month_bounds(month)
    removed = clear_drafts(first, last, party_id)
    b = _Build(first, last, user)
    for a in _rows("""SELECT * FROM inventory.agreements WHERE side = 'sell' AND status <> 'closed' AND start_date <= :t
                        AND COALESCE(end_date, '9999-12-31') >= :f AND (CAST(:p AS integer) IS NULL OR party_id = CAST(:p AS integer))
                      ORDER BY party_id, category_code, code""", f=first, t=last, p=party_id):
        _agreement_invoices(b, a, party_id)
    _adhoc(b, party_id)
    _extras(b)
    n_lines = n_usage = 0
    made = list(b.inv_lines)
    for iid in made:
        for i, ln in enumerate(b.inv_lines[iid], 1):
            ln = dict({'item_id': None, 'agreement_line_id': None, 'qty': None, 'unit': None, 'rate': None, 'hsn_sac': None}, **ln)
            lid = _x("""INSERT INTO inventory.invoice_lines (invoice_id, line_no, kind, item_id, agreement_line_id, description, qty, unit,
                            rate, amount, hsn_sac, gst_rate)
                        VALUES (:i, :n, :kind, :item_id, :agreement_line_id, :description, :qty, :unit, :rate, :amount, :hsn_sac, :gst_rate)
                        RETURNING line_id""", i=iid, n=i, **ln).scalar()
            ids = b.usage_of[(iid, i - 1)]
            if ids:
                _x('UPDATE inventory.usage SET invoice_line_id = :l WHERE usage_id = ANY(:ids)', l=lid, ids=ids)
                n_usage += len(ids)
            n_lines += 1
        totals(iid)
    # an agreement period with nothing to bill leaves no empty draft
    _x("""DELETE FROM inventory.invoices i WHERE status = 'draft' AND period_from >= :f AND period_to <= :t
                   AND NOT EXISTS (SELECT 1 FROM inventory.invoice_lines l WHERE l.invoice_id = i.invoice_id)""", f=first, t=last).rowcount
    return {'invoices': len(made), 'lines': n_lines, 'usage rows': n_usage, 'left out (no amount)': len(set(b.skipped)),
            'drafts replaced': removed}


# ---------------------------------------------------------------------------------------------------------------- issue / cancel
def issue(iid, invoice_date=None, user=None):
    inv = _one('SELECT i.*, p.payment_terms_days FROM inventory.invoices i JOIN inventory.parties p ON p.party_id = i.party_id '
               'WHERE i.invoice_id = :i FOR UPDATE OF i', i=iid)
    if not inv:
        raise InvoiceError('invoice not found')
    if inv['status'] != 'draft':
        raise InvoiceError(f"This invoice is {inv['status']}: only a draft can be issued.")
    d = invoice_date or inv['invoice_date']
    if d < inv['period_from']:
        raise InvoiceError('The invoice date cannot be before the period it bills.')
    if d > date.today():
        raise InvoiceError(f'The invoice is dated {d:%d %b %Y}, in the future: change the date or wait.')
    totals(iid)
    if not _x('SELECT count(*) FROM inventory.invoice_lines WHERE invoice_id = :i', i=iid).scalar():
        raise InvoiceError('The invoice has no lines.')
    agmt = _one('SELECT payment_terms_days FROM inventory.agreements WHERE agreement_id = :a', a=inv['agreement_id']) if inv['agreement_id'] else None
    days = (agmt or {}).get('payment_terms_days') or inv['payment_terms_days'] or int(settings().get('INVOICE_DEFAULT_TERMS_DAYS') or 0)
    no = next_no('invoice', d)
    _x("""UPDATE inventory.invoices SET status = 'issued', invoice_no = :n, invoice_date = :d, due_date = :due, issued_by = :by,
                  issued_at = now(), updated_at = now() WHERE invoice_id = :i""", n=no, d=d, due=d + timedelta(days=days), by=user, i=iid)
    _x("""UPDATE inventory.usage SET status = 'confirmed', updated_at = now() WHERE invoice_line_id IN
          (SELECT line_id FROM inventory.invoice_lines WHERE invoice_id = :i)""", i=iid)
    return no


def cancel(iid, reason, user=None):
    inv = _one('SELECT * FROM inventory.invoices WHERE invoice_id = :i FOR UPDATE', i=iid)
    if not inv:
        raise InvoiceError('invoice not found')
    if not (reason or '').strip():
        raise InvoiceError('Say why the invoice is cancelled.')
    if inv['status'] != 'issued':
        raise InvoiceError('Only an issued invoice can be cancelled (a draft is rebuilt or deleted).')
    if _one("""SELECT 1 FROM inventory.invoice_allocations a LEFT JOIN inventory.receipts r ON r.receipt_id = a.receipt_id
                LEFT JOIN inventory.credit_notes c ON c.credit_note_id = a.credit_note_id
               WHERE a.invoice_id = :i AND COALESCE(r.status, c.status) <> 'cancelled'""", i=iid):
        raise InvoiceError('Receipts or credit notes are knocked off against it: remove those first.')
    _x("""UPDATE inventory.usage SET status = 'draft', invoice_line_id = NULL, updated_at = now() WHERE invoice_line_id IN
          (SELECT line_id FROM inventory.invoice_lines WHERE invoice_id = :i)""", i=iid)
    _x("""UPDATE inventory.invoices SET status = 'cancelled', cancel_reason = :r, updated_at = now() WHERE invoice_id = :i""",
       r=reason.strip(), i=iid)


def balance(iid):
    r = _one('SELECT balance FROM inventory.invoice_balances WHERE invoice_id = :i', i=iid)
    return D(r['balance']) if r else Decimal(0)


# ---------------------------------------------------------------------------------------------------------------- receipts
def allocate(receipt_id, allocations, user=None):
    """allocations: [{invoice_id, amount}]; never more than the invoice still owes or the receipt has left."""
    rc = _one('SELECT * FROM inventory.receipts WHERE receipt_id = :r FOR UPDATE', r=receipt_id)
    if not rc or rc['status'] != 'active':
        raise InvoiceError('receipt not found or cancelled')
    left = D(rc['amount']) + D(rc['tds_amount']) - D(_x('SELECT COALESCE(sum(amount), 0) FROM inventory.invoice_allocations WHERE receipt_id = :r',
                                                        r=receipt_id).scalar())
    for a in allocations:
        amt = r2(a.get('amount') or 0)
        if amt <= 0:
            continue
        inv = _one('SELECT party_id, status, invoice_no FROM inventory.invoices WHERE invoice_id = :i FOR UPDATE', i=a['invoice_id'])
        if not inv or inv['status'] != 'issued' or inv['party_id'] != rc['party_id']:
            raise InvoiceError("Knock off only against this customer's issued invoices.")
        if amt > balance(a['invoice_id']):
            raise InvoiceError(f"{inv['invoice_no']} owes only ₹{balance(a['invoice_id']):,.2f}.")
        if amt > left:
            raise InvoiceError(f'The receipt has only ₹{left:,.2f} left to knock off.')
        _x("""INSERT INTO inventory.invoice_allocations (invoice_id, receipt_id, amount, allocated_on, created_by)
              VALUES (:i, :r, :a, :d, :by)""", i=a['invoice_id'], r=receipt_id, a=amt, d=rc['receipt_date'], by=user)
        left -= amt
    return left


def auto_allocate(receipt_id, user=None):
    """Oldest due invoice first."""
    rc = _one('SELECT party_id FROM inventory.receipts WHERE receipt_id = :r', r=receipt_id)
    left = None
    for inv in _rows("""SELECT b.invoice_id, b.balance FROM inventory.invoice_balances b JOIN inventory.invoices i USING (invoice_id)
                         WHERE b.party_id = :p AND b.balance > 0 ORDER BY i.due_date NULLS LAST, i.invoice_date, i.invoice_id""", p=rc['party_id']):
        left = allocate(receipt_id, [], user) if left is None else left
        if left <= 0:
            break
        left = allocate(receipt_id, [{'invoice_id': inv['invoice_id'], 'amount': min(left, D(inv['balance']))}], user)
    return left


def new_receipt(d, user=None):
    party = d.get('party_id')
    if not party:
        raise InvoiceError('pick the customer')
    amt, tds = r2(d.get('amount') or 0), r2(d.get('tds_amount') or 0)
    if amt < 0 or tds < 0 or amt + tds <= 0:
        raise InvoiceError('the amount received (or TDS) must be more than 0')
    rdate = d['receipt_date']
    if rdate > date.today():
        raise InvoiceError('The receipt date cannot be in the future.')
    if d.get('mode', 'bank') not in ('bank', 'upi', 'cheque', 'cash', 'other'):
        raise InvoiceError('mode must be bank, upi, cheque, cash or other')
    rid = _x("""INSERT INTO inventory.receipts (receipt_no, party_id, receipt_date, amount, tds_amount, mode, reference, note, created_by)
                VALUES (:n, :p, :d, :a, :t, :m, :r, :note, :by) RETURNING receipt_id""",
             n=next_no('receipt', rdate), p=party, d=rdate, a=amt, t=tds, m=d.get('mode') or 'bank',
             r=(d.get('reference') or '').strip() or None, note=(d.get('note') or '').strip() or None, by=user).scalar()
    if d.get('allocations'):
        allocate(rid, d['allocations'], user)
    elif d.get('auto_allocate', True):
        auto_allocate(rid, user)
    return rid


def cancel_receipt(rid, user=None):
    rc = _one('SELECT status FROM inventory.receipts WHERE receipt_id = :r FOR UPDATE', r=rid)
    if not rc or rc['status'] != 'active':
        raise InvoiceError('receipt not found or already cancelled')
    _x('DELETE FROM inventory.invoice_allocations WHERE receipt_id = :r', r=rid)
    _x("UPDATE inventory.receipts SET status = 'cancelled', updated_at = now() WHERE receipt_id = :r", r=rid)


# ---------------------------------------------------------------------------------------------------------------- credit notes
def new_credit_note(d, user=None):
    """Against an issued invoice: lines [{description, amount, gst_rate?, invoice_line_id?}] (taxable value); GST split as the
    invoice's; knocked off against the invoice up to what it still owes (the rest stays as credit on the account)."""
    inv = _one("SELECT * FROM inventory.invoices WHERE invoice_id = :i AND status = 'issued' FOR UPDATE", i=d.get('invoice_id'))
    if not inv:
        raise InvoiceError('pick an issued invoice')
    if not (d.get('reason') or '').strip():
        raise InvoiceError('say why the credit note is given')
    cdate = d.get('cn_date') or date.today()
    if cdate < inv['invoice_date']:
        raise InvoiceError('The credit note cannot be dated before the invoice.')
    lines = [ln for ln in d.get('lines') or [] if D(ln.get('amount')) > 0]
    if not lines:
        raise InvoiceError('a credit note needs at least one line with an amount')
    taxable = tax = Decimal(0)
    prepared = []
    for ln in lines:
        il = _one('SELECT gst_rate, hsn_sac, amount FROM inventory.invoice_lines WHERE line_id = :l AND invoice_id = :i',
                  l=ln.get('invoice_line_id'), i=inv['invoice_id']) if ln.get('invoice_line_id') else None
        rate = D(ln['gst_rate']) if ln.get('gst_rate') not in (None, '') else D(il['gst_rate'] if il else 18)
        amt = r2(ln['amount'])
        t = r2(amt * rate / 100)
        taxable += amt
        tax += t
        prepared.append((ln, il, rate, amt, t))
    credited = D(_x("SELECT COALESCE(sum(taxable), 0) FROM inventory.credit_notes WHERE invoice_id = :i AND status = 'issued'",
                    i=inv['invoice_id']).scalar())
    if taxable + credited > D(inv['taxable']):
        raise InvoiceError(f"Credit notes cannot exceed the invoice's taxable value (₹{D(inv['taxable']) - credited:,.2f} left).")
    intra = not inv['place_of_supply'] or not inv['supplier_state'] or inv['place_of_supply'] == inv['supplier_state']
    cgst = r2(tax / 2) if intra else Decimal(0)
    gross = taxable + tax
    total = gross.quantize(Decimal('1'), ROUND_HALF_UP)
    cid = _x("""INSERT INTO inventory.credit_notes (cn_no, party_id, invoice_id, cn_date, reason, taxable, cgst, sgst, igst, round_off, total,
                    created_by) VALUES (:n, :p, :i, :d, :r, :tx, :c, :s, :g, :ro, :t, :by) RETURNING credit_note_id""",
             n=next_no('credit_note', cdate), p=inv['party_id'], i=inv['invoice_id'], d=cdate, r=d['reason'].strip(), tx=taxable,
             c=cgst, s=(tax - cgst) if intra else 0, g=0 if intra else tax, ro=total - gross, t=total, by=user).scalar()
    for ln, il, rate, amt, t in prepared:
        _x("""INSERT INTO inventory.credit_note_lines (credit_note_id, invoice_line_id, description, amount, hsn_sac, gst_rate, tax_amount)
              VALUES (:c, :l, :d, :a, :h, :g, :t)""", c=cid, l=ln.get('invoice_line_id'), d=(ln.get('description') or 'Credit').strip(),
           a=amt, h=(il or {}).get('hsn_sac'), g=rate, t=t)
    owed = balance(inv['invoice_id'])
    if owed > 0:
        _x("""INSERT INTO inventory.invoice_allocations (invoice_id, credit_note_id, amount, allocated_on, created_by)
              VALUES (:i, :c, :a, :d, :by)""", i=inv['invoice_id'], c=cid, a=min(owed, total), d=cdate, by=user)
    return cid


def cancel_credit_note(cid, user=None):
    cn = _one('SELECT status FROM inventory.credit_notes WHERE credit_note_id = :c FOR UPDATE', c=cid)
    if not cn or cn['status'] != 'issued':
        raise InvoiceError('credit note not found or already cancelled')
    _x('DELETE FROM inventory.invoice_allocations WHERE credit_note_id = :c', c=cid)
    _x("UPDATE inventory.credit_notes SET status = 'cancelled', updated_at = now() WHERE credit_note_id = :c", c=cid)
