"""Billing stage 1: transaction records (docs/billing_design.md, migration 028).

Every service Cologic gives becomes a transaction on an agreement:
  * contract_month   - a contract line's month, seeded before the month (full month value, accrued on the 1st)
  * transport_trip   - a transport trip: draft when it starts, completed when it ends (extras from its end)
  * distribution_trip- a distribution trip (inventory.trips): one per trip x customer; draft when loaded out, completed when delivered
  * inward           - storage without a contract, per day (bulk loads counted in full loads)
A customer with no agreement gets a standard one (card rates) the first time it is needed.
Nothing here commits: callers commit (or roll back).
"""
import calendar
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import text

from models import db

PALLETS_PER_FULL_LOAD_DEFAULT = 12     # assumption (docs/billing_design.md A6): a full load counted as 12 pallets
DAYS_IN_STORAGE_MONTH = 30             # per-day rate = month card / 30


class BillingError(Exception):
    """A refusal with a plain message for the user."""


# ------------------------------------------------------------------ helpers
def q(sql, **p):
    return db.session.execute(text(sql), p)


def one(sql, **p):
    r = q(sql, **p).mappings().first()
    return dict(r) if r else None


def rows(sql, **p):
    return [dict(r) for r in q(sql, **p).mappings()]


def D(v):
    return Decimal(str(v)) if v is not None else Decimal('0')


def money(v):
    return D(v).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def month_start(d):
    if isinstance(d, str):
        d = date.fromisoformat(d[:10] if len(d) > 7 else d + '-01')
    if isinstance(d, datetime):
        d = d.date()
    return d.replace(day=1)


def month_end(m):
    return m.replace(day=calendar.monthrange(m.year, m.month)[1])


def setting(code, default=None):
    r = q('SELECT setting_value FROM inventory.settings WHERE setting_code = :c', c=code).first()
    return r[0] if r and r[0] not in (None, '') else default


def billing_start():
    return date.fromisoformat(setting('BILLING_START_DATE', '2026-12-01'))


def pallets_per_load():
    try:
        return D(setting('BILLING_PALLETS_PER_FULL_LOAD', PALLETS_PER_FULL_LOAD_DEFAULT))
    except Exception:  # noqa: BLE001
        return D(PALLETS_PER_FULL_LOAD_DEFAULT)


TABLES = {'transport': ('transport_txns', 'transport_txn_lines', 'TT', 'transport_agreements', 'transport_agreement_lines'),
          'storage': ('storage_txns', 'storage_txn_lines', 'ST', 'warehouse_agreements', 'warehouse_agreement_lines')}


def _t(kind):
    if kind not in TABLES:
        raise BillingError('type must be transport or storage')
    return TABLES[kind]


def next_txn_no(kind, period_month):
    head, _l, prefix, _a, _al = _t(kind)
    q('SELECT pg_advisory_xact_lock(hashtext(:k))', k=f'inventory.{head}.txn_no')
    stem = f'{prefix}-{period_month:%y%m}-'
    best = q(f"SELECT max(substring(txn_no from {len(stem) + 1})::int) FROM inventory.{head} WHERE txn_no LIKE :s",
             s=stem + '%').scalar() or 0
    return f'{stem}{best + 1:04d}'


def main_warehouse(city_id):
    """The city's main Cologic warehouse (lowest id of type own)."""
    r = q("""SELECT warehouse_id FROM inventory.warehouses WHERE wh_type = 'own' AND warehouse_parent_city_id = :c
             ORDER BY warehouse_id LIMIT 1""", c=city_id).first()
    return r[0] if r else None


def city_of(warehouse_id):
    r = q('SELECT warehouse_parent_city_id FROM inventory.warehouses WHERE warehouse_id = :w', w=warehouse_id).first()
    return r[0] if r else None


# ------------------------------------------------------------------ agreements
def agreement_for(kind, brand_id, warehouse_id=None, city_id=None, user=None):
    """The customer's agreement at the warehouse (else any of theirs in the city); none -> a standard (card-rate) one is made."""
    _h, _l, _p, ag, _al = _t(kind)
    if warehouse_id:
        r = q(f'SELECT agreement_id FROM inventory.{ag} WHERE brand_id = :b AND warehouse_id = :w', b=brand_id, w=warehouse_id).first()
        if r:
            return r[0]
        city_id = city_id or city_of(warehouse_id)
    if city_id:
        r = q(f"""SELECT a.agreement_id FROM inventory.{ag} a JOIN inventory.warehouses w ON w.warehouse_id = a.warehouse_id
                  WHERE a.brand_id = :b AND w.warehouse_parent_city_id = :c ORDER BY a.is_active DESC, a.is_standard, a.agreement_id
                  LIMIT 1""", b=brand_id, c=city_id).first()
        if r:
            return r[0]
    wh = warehouse_id or (main_warehouse(city_id) if city_id else None)
    if not wh:
        raise BillingError('No Cologic warehouse found for this customer\'s city: the agreement needs one.')
    return create_standard_agreement(kind, brand_id, wh, user)


def create_standard_agreement(kind, brand_id, warehouse_id, user=None):
    _h, _l, _p, ag, _al = _t(kind)
    prefix = 'TH' if kind == 'transport' else 'ST'
    q('SELECT pg_advisory_xact_lock(hashtext(:k))', k=f'inventory.{ag}.code')
    best = 0
    for (c,) in q(f'SELECT code FROM inventory.{ag} WHERE code ~ :rx', rx=f'^{prefix}[0-9]+$'):
        best = max(best, int(c[len(prefix):]))
    code = f'{prefix}{best + 1:03d}'
    return q(f"""INSERT INTO inventory.{ag} (code, brand_id, warehouse_id, start_date, is_standard, payment_terms)
                 VALUES (:c, :b, :w, CURRENT_DATE, true, :pt) RETURNING agreement_id""",
             c=code, b=brand_id, w=warehouse_id, pt='Standard terms (card rates); to be agreed').scalar()


def ensure_standard_agreements(brand_id, city_id=None, warehouse_id=None, user=None):
    """Quick-add customer: a standard transport and storage agreement at the city's main warehouse (when the place is known)."""
    wh = warehouse_id or (main_warehouse(city_id) if city_id else None)
    if not wh:
        return None
    return {k: agreement_for(k, brand_id, wh, user=user) for k in ('transport', 'storage')}


# ------------------------------------------------------------------ headers and lines
def create_txn(kind, *, source, brand_id, agreement_id, period_month, agreement_line_id=None, city_id=None, warehouse_id=None,
               service_date=None, status='draft', note=None, user=None, **extra):
    head, *_ = _t(kind)
    no = next_txn_no(kind, period_month)
    cols = dict(txn_no=no, source=source, brand_id=brand_id, agreement_id=agreement_id, agreement_line_id=agreement_line_id,
                city_id=city_id, warehouse_id=warehouse_id, period_month=period_month, status=status, note=note,
                card_rate=agreement_line_id is None, created_by=user, **extra)
    if kind == 'transport':
        cols['service_date'] = service_date
    tid = q(f"INSERT INTO inventory.{head} ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)}) RETURNING txn_id",
            **cols).scalar()
    return tid


def add_line(kind, txn_id, *, line_kind, description, qty=1, rate=0, amount=None, unit=None, rate_source='manual',
             agreement_line_id=None, addon_code=None, ref=None, user=None, **extra):
    _h, lines, *_ = _t(kind)
    qty, rate = D(qty), D(rate)
    amt = money(amount if amount is not None else qty * rate * (D(extra['days']) if extra.get('days') else 1))
    if not rate and amount is not None and qty:      # at actuals: show what was paid per unit
        rate = D(amount) / qty
    cols = dict(txn_id=txn_id, line_kind=line_kind, description=description, qty=qty, unit=unit, rate=money(rate), amount=amt,
                rate_source=rate_source, agreement_line_id=agreement_line_id, addon_code=addon_code, ref=ref, created_by=user, **extra)
    lid = q(f"INSERT INTO inventory.{lines} ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)}) RETURNING line_id",
            **cols).scalar()
    retotal(kind, txn_id)
    return lid


def retotal(kind, txn_id):
    head, lines, *_ = _t(kind)
    if kind == 'storage':
        refresh_storage_days(txn_id)
    q(f"""UPDATE inventory.{head} SET amount = COALESCE((SELECT sum(amount) FROM inventory.{lines} WHERE txn_id = :t), 0),
              updated_at = now() WHERE txn_id = :t""", t=txn_id)


def set_status(kind, txn_id, status, user=None):
    head, *_ = _t(kind)
    if status not in ('draft', 'completed', 'cancelled'):
        raise BillingError('status must be draft, completed or cancelled')
    q(f"""UPDATE inventory.{head} SET status = :s, completed_at = CASE WHEN :s = 'completed' THEN COALESCE(completed_at, now()) END,
              updated_at = now() WHERE txn_id = :t""", s=status, t=txn_id)


# ------------------------------------------------------------------ pricing helpers
def _agreement_line(kind, line_id):
    _h, _l, _p, ag, al = _t(kind)
    return one(f"""SELECT l.*, a.brand_id, a.warehouse_id, a.code AS agreement_code, w.warehouse_parent_city_id AS city_id
                   FROM inventory.{al} l JOIN inventory.{ag} a ON a.agreement_id = l.agreement_id
                   JOIN inventory.warehouses w ON w.warehouse_id = a.warehouse_id WHERE l.line_id = :i""", i=line_id)


def describe_agreement_line(kind, ln):
    if ln['line_type'] == 'bundle':
        b = one(f"SELECT name FROM inventory.{'transport' if kind == 'transport' else 'warehouse'}_bundles WHERE code = :c",
                c=ln['bundle_code'])
        return f"{ln['bundle_code']}{' · ' + b['name'] if b else ''}"
    if ln['line_type'] == 'addon':
        a = one(f"SELECT name FROM inventory.{'transport' if kind == 'transport' else 'warehouse'}_addons WHERE code = :c",
                c=ln['addon_code'])
        return a['name'] if a else ln['addon_code']
    parts = [ln.get('service'), ln.get('resource_code'), ln.get('temperature'), ln.get('duration')]
    return 'a-la-carte ' + ' '.join(p for p in parts if p)


def addon_rate(kind, brand_id, warehouse_id, city_id, addon_code, unit_hint=None):
    """(rate, unit, source, agreement_line_id) for an add-on: the customer's agreement add-on line, else the city card."""
    _h, _l, _p, ag, al = _t(kind)
    r = one(f"""SELECT l.line_id, l.rate FROM inventory.{al} l JOIN inventory.{ag} a ON a.agreement_id = l.agreement_id
                WHERE a.brand_id = :b AND l.addon_code = :c AND l.is_active AND l.rate IS NOT NULL
                ORDER BY (a.warehouse_id = :w) DESC, l.line_id LIMIT 1""", b=brand_id, c=addon_code, w=warehouse_id or 0)
    if r:
        return D(r['rate']), None, 'agreement', r['line_id']
    table = 'transport_city_rates' if kind == 'transport' else 'warehouse_city_rates'
    cards = rows(f"""SELECT amount, unit FROM inventory.{table} WHERE addon_code = :c AND city_id = :city
                     AND (to_date IS NULL OR to_date >= CURRENT_DATE) AND from_date <= CURRENT_DATE ORDER BY amount DESC""",
                 c=addon_code, city=city_id)
    if cards:
        pick = next((c for c in cards if unit_hint and unit_hint in (c['unit'] or '')), cards[0])
        return D(pick['amount']), pick['unit'], 'city_card', None
    return D(0), None, 'manual', None


def pallet_day_rate(brand_id, warehouse_id, city_id):
    """(rate per pallet-day, source, agreement_line_id): agreement a-la-carte pallet line (day, else month / 30), else the city card."""
    r = one("""SELECT l.line_id, l.rate, l.duration FROM inventory.warehouse_agreement_lines l
               JOIN inventory.warehouse_agreements a ON a.agreement_id = l.agreement_id
               WHERE a.brand_id = :b AND l.resource_code = 'B10' AND l.is_active AND l.rate IS NOT NULL
                 AND CURRENT_DATE BETWEEN COALESCE(l.from_date, '1900-01-01') AND COALESCE(l.to_date, '9999-12-31')
               ORDER BY (l.duration = 'P3') DESC, (a.warehouse_id = :w) DESC LIMIT 1""", b=brand_id, w=warehouse_id or 0)
    if r:
        rate = D(r['rate']) if r['duration'] == 'P3' else D(r['rate']) / (7 if r['duration'] == 'P2' else DAYS_IN_STORAGE_MONTH)
        return money(rate), 'agreement', r['line_id']
    cards = rows("""SELECT amount, duration FROM inventory.warehouse_city_rates WHERE resource_code = 'B10' AND city_id = :c
                    AND addon_code IS NULL AND (to_date IS NULL OR to_date >= CURRENT_DATE) AND from_date <= CURRENT_DATE
                    ORDER BY (duration = 'P3') DESC, amount DESC""", c=city_id)
    if cards:
        c = cards[0]
        rate = D(c['amount']) if c['duration'] == 'P3' else D(c['amount']) / (7 if c['duration'] == 'P2' else DAYS_IN_STORAGE_MONTH)
        return money(rate), 'city_card', None
    return D(0), 'manual', None


# ------------------------------------------------------------------ 1. contract months
# A contract line's month is ONE transaction per line number (all its versions): each contract version in force in the month gets
# its share of the month (committed quantity x share, at its own rate; its committed add-ons the same). The share follows the
# billing cycle when the change falls on a cycle boundary (10-day bills: 1-10, 11-20, 21-end = thirds), else the days in force.
CYCLE_STARTS = {'every 10 days': (1, 11, 21), '10 days': (1, 11, 21), 'every 15 days': (1, 16), '15 days': (1, 16)}


def line_versions(kind, line_id):
    """Every version (same line number, same agreement) of an agreement line, oldest first."""
    al = _t(kind)[4]
    ln = one(f'SELECT line_no, agreement_id FROM inventory.{al} WHERE line_id = :i', i=line_id)
    if not ln:
        return []
    return rows(f"""SELECT * FROM inventory.{al} WHERE line_no = :n AND agreement_id = :a
                    ORDER BY COALESCE(from_date, '1900-01-01'), line_id""", n=ln['line_no'], a=ln['agreement_id'])


def month_share(ln, m, head=None):
    """(share of the month as a Decimal, first day, last day, label) for a line version in month m; None when not in force."""
    first, last = m, month_end(m)
    for lo in (ln.get('from_date'), head and head.get('start_date')):
        if lo and lo > first:
            first = lo
    for hi in (ln.get('to_date'), head and head.get('end_date')):
        if hi and hi < last:
            last = hi
    if first > last:
        return None
    if first == m and last == month_end(m):
        return Decimal(1), first, last, ''
    starts = CYCLE_STARTS.get(str(ln.get('billing_cycle') or '').strip().lower())
    if starts:
        bounds = [m.replace(day=d) for d in starts] + [month_end(m) + timedelta(days=1)]
        if first in bounds and (last + timedelta(days=1)) in bounds:
            n = bounds.index(last + timedelta(days=1)) - bounds.index(first)
            share = Decimal(n) / Decimal(len(starts))
            return share, first, last, f"{first.day}–{last.day} {m:%b} ({n}/{len(starts)} of the month)"
    days = (last - first).days + 1
    total = (month_end(m) - m).days + 1
    return Decimal(days) / Decimal(total), first, last, f"{first.day}–{last.day} {m:%b} ({days}/{total} days)"


def month_contract_txn(kind, line_id, m):
    """The seeded month transaction of this line number (any version), or None."""
    head = _t(kind)[0]
    ids = [v['line_id'] for v in line_versions(kind, line_id)] or [line_id]
    return one(f"""SELECT txn_id, txn_no, status FROM inventory.{head} WHERE source = 'contract_month' AND period_month = :m
                   AND agreement_line_id = ANY(:ids) ORDER BY txn_id LIMIT 1""", m=m, ids=ids)


def seed_candidates(month):
    """Every active contract line (not add-ons) with whether its month is already seeded."""
    m = month_start(month)
    out = []
    for kind in ('transport', 'storage'):
        head, _l, _p, ag, al = _t(kind)
        svc = 'l.service,' if kind == 'transport' else ''
        for r in rows(f"""
            SELECT l.line_id, l.agreement_no, l.line_type, l.bundle_code, {svc} l.resource_code, l.temperature, l.duration,
                   l.commit_qty, l.rate, l.billing_cycle, a.agreement_id, a.code AS agreement_code, a.brand_id, a.warehouse_id,
                   a.start_date, a.end_date, l.from_date, l.to_date, b.brand_name, b.customer_code, w.warehouse_name, c.city_name,
                   w.warehouse_parent_city_id AS city_id,
                   l.line_no,
                   (SELECT count(*) FROM inventory.{al} x WHERE x.parent_line_id = l.line_id AND x.is_active AND x.commit_qty IS NOT NULL) AS addons,
                   (SELECT COALESCE(sum(u.covered_qty), 0) FROM inventory.{_l} u JOIN inventory.{_l} c ON c.line_id = u.covered_by_line_id
                      JOIN inventory.{head} t ON t.txn_id = c.txn_id
                     WHERE t.source = 'contract_month' AND t.period_month = :m AND c.agreement_line_id = l.line_id) AS used_qty,
                   (SELECT count(*) FROM inventory.{_l} u JOIN inventory.{_l} c ON c.line_id = u.covered_by_line_id
                      JOIN inventory.{head} t ON t.txn_id = c.txn_id
                     WHERE t.source = 'contract_month' AND t.period_month = :m AND c.agreement_line_id = l.line_id) AS used_lines
              FROM inventory.{al} l JOIN inventory.{ag} a ON a.agreement_id = l.agreement_id
              JOIN inventory.brands b ON b.brand_id = a.brand_id
              JOIN inventory.warehouses w ON w.warehouse_id = a.warehouse_id
              LEFT JOIN inventory.cities c ON c.city_id = w.warehouse_parent_city_id
             WHERE l.kind = 'contract' AND l.line_type <> 'addon' AND l.is_active AND a.is_active
             ORDER BY b.brand_name, l.agreement_no""", m=m):
            r['type'] = kind
            r['description'] = describe_agreement_line(kind, r)
            t = month_contract_txn(kind, r['line_id'], m)
            full = one(f"SELECT amount FROM inventory.{head} WHERE txn_id = :t", t=t['txn_id']) if t else None
            r.update(txn_id=t and t['txn_id'], txn_no=t and t['txn_no'], txn_status=t and t['status'], txn_amount=full and full['amount'])
            sh = month_share(r, m, {'start_date': r['start_date'], 'end_date': r['end_date']})
            r['share'] = float(sh[0]) if sh else 0
            r['share_label'] = sh[3] if sh else ''
            r['month_value'] = (float(money(D(r['rate']) * D(r['commit_qty'] or 0) * sh[0])) if r['rate'] is not None and sh else None)
            ends_before = r['end_date'] and r['end_date'] < m
            starts_after = r['start_date'] and r['start_date'] > month_end(m)
            ends_before = ends_before or (r['to_date'] and r['to_date'] < m)
            starts_after = starts_after or (r['from_date'] and r['from_date'] > month_end(m))
            r['in_force'] = not (ends_before or starts_after)
            out.append(r)
    return out


def seed_month(month, picks, user=None, refresh=False):
    """picks = [{'type': 'transport'|'storage', 'line_id': n}]. Already seeded lines are skipped, or with refresh rebuilt from
    the agreement (only while in progress or cancelled; a completed month is left alone). Returns the txns made / rebuilt."""
    m = month_start(month)
    made = []
    for p in picks:
        kind, line_id = p['type'], int(p['line_id'])
        cur = month_contract_txn(kind, line_id, m)
        if cur:
            if not refresh:
                continue
            if cur['status'] == 'completed':
                raise BillingError(f"{cur['txn_no']} is completed: reopen it before seeding it again.")
            made.append(reseed_line(kind, cur['txn_id'], line_id, m, user))
            continue
        made.append(seed_line(kind, line_id, m, user))
    return made


def _month_versions(kind, line_id, m):
    """The contract versions of this line number in force in month m, with their share: [(version, share, label)]."""
    ag = _t(kind)[3]
    out = []
    for v in line_versions(kind, line_id):
        if v['kind'] != 'contract' or v['line_type'] == 'addon' or not v['is_active']:
            continue
        head = one(f'SELECT start_date, end_date FROM inventory.{ag} WHERE agreement_id = :a', a=v['agreement_id'])
        sh = month_share(v, m, head)
        if sh:
            out.append((v, sh[0], sh[3]))
    return out


def _contract_line(kind, line_id, m):
    ln = _agreement_line(kind, line_id)
    if not ln or ln['kind'] != 'contract' or ln['line_type'] == 'addon':
        raise BillingError(f'Line {line_id} is not a contract line.')
    if not ln['is_active']:
        raise BillingError(f"{ln['agreement_no']} is inactive.")
    a = one(f"SELECT start_date, end_date, is_active FROM inventory.{_t(kind)[3]} WHERE agreement_id = :a", a=ln['agreement_id'])
    if a and ((a['end_date'] and a['end_date'] < m) or (a['start_date'] and a['start_date'] > month_end(m))):
        raise BillingError(f"{ln['agreement_no']} is not running in {m:%B %Y} (agreement dates "
                           f"{a['start_date'] or '…'} to {a['end_date'] or '…'}).")
    if (ln.get('to_date') and ln['to_date'] < m) or (ln.get('from_date') and ln['from_date'] > month_end(m)):
        raise BillingError(f"{ln['agreement_no']} is not in force in {m:%B %Y} (line dates "
                           f"{ln.get('from_date') or '…'} to {ln.get('to_date') or '…'}).")
    return ln


def seed_line(kind, line_id, m, user=None):
    vs = _month_versions(kind, line_id, m)
    if vs:
        line_id = vs[0][0]['line_id']
    ln = _contract_line(kind, line_id, m)
    tid = create_txn(kind, source='contract_month', brand_id=ln['brand_id'], agreement_id=ln['agreement_id'], agreement_line_id=line_id,
                     city_id=ln['city_id'], warehouse_id=ln['warehouse_id'], period_month=m,
                     note=f"{ln['agreement_no']} for {m:%B %Y}", user=user,
                     **({'service_date': m} if kind == 'transport' else {'start_date': m, 'end_date': month_end(m)}))
    _seed_lines(kind, tid, ln, m, user)
    return {'type': kind, 'txn_id': tid, 'txn_no': one(f'SELECT txn_no FROM inventory.{_t(kind)[0]} WHERE txn_id = :t', t=tid)['txn_no']}


def reseed_line(kind, txn_id, line_id, m, user=None):
    """Rebuild a seeded month from the agreement as it is now (its versions in the month, rates, committed, add-ons); trips and
    other lines stay and are charged against it again (each by its own date)."""
    vs = _month_versions(kind, line_id, m)
    if not vs:
        raise BillingError(f'No contract version of this line is in force in {m:%B %Y}.')
    ln = vs[0][0]
    head, lines, *_ = _t(kind)
    users = [r[0] for r in q(f"""SELECT x.line_id FROM inventory.{lines} x JOIN inventory.{lines} c ON c.line_id = x.covered_by_line_id
                                 WHERE c.txn_id = :t AND c.rate_source = 'contract' ORDER BY x.line_id""", t=txn_id).fetchall()]
    q(f"DELETE FROM inventory.{lines} WHERE txn_id = :t AND rate_source = 'contract'", t=txn_id)
    if users:
        q(f"UPDATE inventory.{lines} SET covered_by_line_id = NULL, covered_qty = NULL WHERE line_id = ANY(:u)", u=users)
    q(f"UPDATE inventory.{head} SET status = 'draft', completed_at = NULL, agreement_line_id = :l, updated_at = now() WHERE txn_id = :t",
      t=txn_id, l=ln['line_id'])
    _seed_lines(kind, txn_id, ln, m, user)
    retotal(kind, txn_id)
    for x in users:
        cover_line(kind, x, user)
    return {'type': kind, 'txn_id': txn_id, 'txn_no': one(f'SELECT txn_no FROM inventory.{head} WHERE txn_id = :t', t=txn_id)['txn_no'],
            'refreshed': True}


def _seed_lines(kind, tid, ln, m, user):
    """The month's allowance: for each contract version in force in the month, committed quantity x its share at its rate (and
    its committed add-ons the same way)."""
    unit = 'vehicles' if kind == 'transport' else 'committed'
    _h, _l, _p, _ag, al = _t(kind)
    vs = _month_versions(kind, ln['line_id'], m) or [(ln, Decimal(1), '')]
    for v, share, label in vs:
        when = f' · {label}' if label else f' · {m:%b %Y}'
        add_line(kind, tid, line_kind='main' if kind == 'transport' else 'storage',
                 description=f"{v['agreement_no']} · {describe_agreement_line(kind, v)}{when}",
                 qty=(D(v['commit_qty']) * share).quantize(Decimal('0.001')), rate=v['rate'] or 0,
                 amount=money(D(v['commit_qty']) * share * D(v['rate'])), unit=unit, rate_source='contract',
                 agreement_line_id=v['line_id'], ref=v['agreement_no'], user=user)
        for a in rows(f"""SELECT * FROM inventory.{al} WHERE parent_line_id = :l AND is_active AND commit_qty IS NOT NULL ORDER BY line_id""",
                      l=v['line_id']):
            add_line(kind, tid, line_kind='addon', description=f"{a['agreement_no']} · {describe_agreement_line(kind, a)}{when if label else ''}",
                     qty=(D(a['commit_qty']) * share).quantize(Decimal('0.001')), rate=a['rate'] or 0,
                     amount=money(D(a['commit_qty']) * share * D(a['rate'])), rate_source='contract',
                     agreement_line_id=a['line_id'], addon_code=a['addon_code'], ref=a['agreement_no'], user=user)


def reprice_versioned(kind, line_id, user=None):
    """After a new version (line_id) and its add-on versions: transaction lines priced on the old version (or its add-ons) dated on /
    after the new version's start move to the new one at its rate (trip add-ons such as unloading, trips on a rate line). Lines
    charged against a contract month (included / overage) are left to the re-seed; completed transactions are not touched."""
    head, lines, _p, _ag, al = _t(kind)
    date_col = 'h.service_date' if kind == 'transport' else 'h.start_date'
    news = rows(f"""SELECT * FROM inventory.{al} WHERE prev_line_id IS NOT NULL AND (line_id = :i OR parent_line_id = :i)""", i=line_id)
    moved = 0
    for n in news:
        for x in rows(f"""SELECT l.line_id, l.txn_id, l.qty, {'l.days' if kind == 'storage' else 'NULL AS days'} FROM inventory.{lines} l JOIN inventory.{head} h ON h.txn_id = l.txn_id
                          WHERE l.agreement_line_id = :o AND l.rate_source = 'agreement' AND h.status <> 'completed'
                            AND COALESCE({date_col}, h.period_month) >= :f""", o=n['prev_line_id'], f=n['from_date']):
            if n['rate'] is None:
                q(f'UPDATE inventory.{lines} SET agreement_line_id = :n, ref = :r WHERE line_id = :i', n=n['line_id'], r=n['agreement_no'], i=x['line_id'])
            else:
                amt = money(D(x['qty']) * D(n['rate']) * (D(x['days']) if x.get('days') else 1))
                q(f"""UPDATE inventory.{lines} SET agreement_line_id = :n, ref = :r, rate = :rt, amount = :a WHERE line_id = :i""",
                  n=n['line_id'], r=n['agreement_no'], rt=money(D(n['rate'])), a=amt, i=x['line_id'])
            retotal(kind, x['txn_id'])
            moved += 1
    return moved


def reseed_versions(kind, line_id, user=None):
    """After a new version of a contract line: rebuild every seeded month of its line number that is still open (in progress /
    cancelled) from the version's month on. A completed month is left as it is (the version endpoint refuses changes there)."""
    head = _t(kind)[0]
    v = one(f'SELECT from_date FROM inventory.{_t(kind)[4]} WHERE line_id = :i', i=line_id)
    since = month_start(v['from_date']) if v and v['from_date'] else date(1900, 1, 1)
    ids = [x['line_id'] for x in line_versions(kind, line_id)]
    done = []
    for t in rows(f"""SELECT txn_id, period_month, status FROM inventory.{head} WHERE source = 'contract_month' AND agreement_line_id = ANY(:ids)
                      AND period_month >= :s AND status <> 'completed' ORDER BY period_month""", ids=ids, s=since):
        if _month_versions(kind, line_id, t['period_month']):
            done.append(reseed_line(kind, t['txn_id'], line_id, t['period_month'], user))
    return done


def contract_txn(kind, line_id, on_date, user=None):
    """The contract line's month transaction (seeded now if it is missing)."""
    m = month_start(on_date)
    r = month_contract_txn(kind, line_id, m)
    return r['txn_id'] if r else seed_line(kind, line_id, m, user)['txn_id']


# ------------------------------------------------------------------ 1b. use of a contract month (covered / over the allowance)
MONTH_HIRE = ('P1', 'P2')   # a vehicle / space hired for the month (or week): its use is covered, not counted down


def line_duration(kind, ln):
    """Duration code of an agreement line: its own (a-la-carte) or its bundle's."""
    if ln.get('duration'):
        return ln['duration']
    if ln.get('bundle_code'):
        b = 'transport_bundle' if kind == 'transport' else 'warehouse_bundle'
        r = one(f"""SELECT c.lookup_code FROM inventory.{b}_components c JOIN inventory.{b}s b ON b.bundle_id = c.bundle_id
                    WHERE b.code = :c AND c.component = 'duration'""", c=ln['bundle_code'])
        return r and r['lookup_code']
    return None


def line_component(ln, comp):
    """service / duration / resource / temperature of a transport agreement line: its own (a-la-carte) or its bundle's."""
    col = {'resource': 'resource_code'}.get(comp, comp)
    if ln.get(col):
        return ln[col]
    if ln.get('bundle_code'):
        r = one("""SELECT c.lookup_code FROM inventory.transport_bundle_components c JOIN inventory.transport_bundles b ON b.bundle_id = c.bundle_id
                   WHERE b.code = :c AND c.component = :k""", c=ln['bundle_code'], k=comp)
        return r and r['lookup_code']
    return None


def included_km(ln):
    """(km, per, source) included in a transport agreement line: its own Km, else the standard for its service and duration
    (service terms: intra month 3,000, inter month 9,000, intra trip 80 a day; inter trip = the trip's km -> None)."""
    code, src = ln.get('incl_km'), 'line'
    if not code:
        st = one('SELECT incl_km FROM inventory.service_terms WHERE service = :s AND duration = :d AND is_active',
                 s=line_component(ln, 'service'), d=line_component(ln, 'duration'))
        code, src = st and st['incl_km'], 'standard'
    lk = code and one("SELECT value, per FROM inventory.price_lookups WHERE kind = 'included_km' AND code = :c", c=code)
    if not lk or lk['value'] is None:
        return None
    return D(lk['value']), lk['per'], src


def contract_in_force(kind, agreement_line_id, on):
    """The contract version (committed quantity) of this line's number in force on the date, or None (a rate agreement then)."""
    al = _t(kind)[4]
    ln = one(f'SELECT line_no, agreement_id FROM inventory.{al} WHERE line_id = :i', i=agreement_line_id)
    if not ln:
        return None
    return one(f"""SELECT * FROM inventory.{al} WHERE line_no = :n AND agreement_id = :a AND kind = 'contract' AND is_active
                     AND COALESCE(commit_qty, 0) > 0
                     AND :d BETWEEN COALESCE(from_date, '1900-01-01') AND COALESCE(to_date, '9999-12-31')
                   ORDER BY line_id DESC LIMIT 1""", n=ln['line_no'], a=ln['agreement_id'], d=on)


def allowance_line(kind, contract, on, user=None):
    """The seeded month's line for this contract (or committed add-on) version: the allowance. The month is seeded if missing."""
    head, lines, *_ = _t(kind)
    txn = contract_txn(kind, contract['parent_line_id'] or contract['line_id'], on, user)
    return one(f"""SELECT * FROM inventory.{lines} WHERE txn_id = :t AND agreement_line_id = :l AND rate_source = 'contract'
                   ORDER BY line_id LIMIT 1""", t=txn, l=contract['line_id'])


def used_of(kind, allowance_line_id, but=None):
    lines = _t(kind)[1]
    r = one(f"""SELECT COALESCE(sum(covered_qty), 0) AS used, count(*) AS n FROM inventory.{lines}
                WHERE covered_by_line_id = :c AND line_id <> COALESCE(:b, 0)""", c=allowance_line_id, b=but)
    return D(r['used']), r['n']


def cover_line(kind, line_id, user=None):
    """Charge a transaction line against the contract month it falls in (the Accountant's rule). Nothing is added to the seeded
    month: the line points at its allowance line (covered_by_line_id) and says how much it uses (covered_qty).
    - month hire (P1 / P2 vehicle or space): covered, the use is counted but not limited;
    - otherwise up to the committed quantity left: covered (₹0, 'included'); beyond it at the contract rate ('overage'), a covered
      line split in two when only part of it fits.
    A line on a rate agreement (no contract in force) is left as priced. Returns what was done, or None."""
    head, lines, *_ = _t(kind)
    date_col = 'h.service_date' if kind == 'transport' else 'h.start_date'
    x = one(f"""SELECT l.*, h.period_month, {date_col} AS on_date FROM inventory.{lines} l JOIN inventory.{head} h ON h.txn_id = l.txn_id
                WHERE l.line_id = :i""", i=line_id)
    if not x or not x['agreement_line_id'] or x['rate_source'] == 'contract' or x['covered_by_line_id']:
        return None
    on = x['on_date'] or x['period_month']
    c = contract_in_force(kind, x['agreement_line_id'], on)
    if not c:
        return None
    seed = allowance_line(kind, c, on, user)
    if not seed:
        return None
    qty, rate = D(x['qty']), D(c['rate'] or 0)
    hire = line_duration(kind, c) in MONTH_HIRE and c['line_type'] != 'addon'
    used, _n = used_of(kind, seed['line_id'], line_id)
    left = qty if hire else max(D(0), D(seed['qty']) - used)
    cover = min(qty, left)
    if cover == qty:
        q(f"""UPDATE inventory.{lines} SET covered_by_line_id = :c, covered_qty = :q, rate = 0, amount = 0, rate_source = 'included'
              WHERE line_id = :i""", c=seed['line_id'], q=qty, i=line_id)
        done = {'covered': float(qty)}
    elif cover > 0:
        q(f"""UPDATE inventory.{lines} SET covered_by_line_id = :c, covered_qty = :q, qty = :q, rate = 0, amount = 0, rate_source = 'included'
              WHERE line_id = :i""", c=seed['line_id'], q=cover, i=line_id)
        extra = {k: x[k] for k in ('line_kind', 'unit', 'agreement_line_id', 'addon_code', 'ref')}
        add_line(kind, x['txn_id'], description=f"{x['description']} · over the committed {format(D(seed['qty']).normalize(), 'f')}", qty=qty - cover, rate=rate,
                 rate_source='overage', user=user, covered_by_line_id=seed['line_id'], covered_qty=0, **extra)
        done = {'covered': float(cover), 'overage': float(qty - cover)}
    else:
        q(f"""UPDATE inventory.{lines} SET covered_by_line_id = :c, covered_qty = 0, rate = :r, amount = :a, rate_source = 'overage'
              WHERE line_id = :i""", c=seed['line_id'], r=money(rate), a=money(qty * rate), i=line_id)
        done = {'overage': float(qty)}
    retotal(kind, x['txn_id'])
    return dict(done, allowance_line_id=seed['line_id'], contract=c['agreement_no'])


# ------------------------------------------------------------------ 2. transport trips
def _ttrip(tid):
    return one("""SELECT t.*, f.name AS from_name, d.name AS to_name, b.brand_name
                  FROM inventory.transport_trips t JOIN inventory.locations f ON f.location_id = t.from_location_id
                  JOIN inventory.locations d ON d.location_id = t.to_location_id JOIN inventory.brands b ON b.brand_id = t.brand_id
                  WHERE t.trip_id = :t""", t=tid)


def on_transport_trip_started(tid, user=None):
    """Started: a draft transaction with the quoted rate; a monthly contract truck goes on its contract's month instead."""
    t = _ttrip(tid)
    if not t or t['txn_id']:
        return t and t['txn_id']
    on = (t['started_at'] or datetime.now()).date() if t['started_at'] else (t['pickup_date'] or date.today())
    line = _agreement_line('transport', t['agreement_line_id']) if t['agreement_line_id'] else None
    route = f"{t['from_name']} → {t['to_name']}"
    ag = line['agreement_id'] if line else agreement_for('transport', t['brand_id'], city_id=t['city_id'], user=user)
    txn = create_txn('transport', source='transport_trip', brand_id=t['brand_id'], agreement_id=ag,
                     agreement_line_id=line['line_id'] if line else None, city_id=t['city_id'],
                     warehouse_id=main_warehouse(t['city_id']), period_month=month_start(on), service_date=on,
                     transport_trip_id=tid, note=f"{t['trip_no']} · {route}", user=user)
    main = add_line('transport', txn, line_kind='main', description=f"{t['trip_no']} · {route} · {t['resource_code']}",
                    qty=1, rate=t['quoted_rate'] or 0, unit='trip', rate_source='agreement' if line else 'quote',
                    agreement_line_id=line['line_id'] if line else None, ref=t['trip_no'], user=user)
    if line:   # a trip on a contract is charged against the contract's month (covered, or over the committed quantity)
        cover_line('transport', main, user)
    q('UPDATE inventory.transport_trips SET txn_id = :x WHERE trip_id = :t', x=txn, t=tid)
    return txn


EXTRA_KIND = {'extra_km': 'extra_km', 'extra_hours': 'extra_hours'}


def on_transport_trip_ended(tid, user=None):
    """Ended (or corrected): the trip's extras replace its earlier extras lines; its own transaction is completed."""
    t = _ttrip(tid)
    if not t:
        return None
    txn = t['txn_id'] or on_transport_trip_started(tid, user)
    q("""DELETE FROM inventory.transport_txn_lines WHERE txn_id = :x AND ref = :r
         AND line_kind NOT IN ('main', 'trip_on_contract')""", x=txn, r=t['trip_no'])
    for c in rows('SELECT * FROM inventory.transport_trip_charges WHERE trip_id = :t AND billable ORDER BY charge_id', t=tid):
        name = (c['name'] or '').lower()
        kind = 'extra_km' if 'km' in name else 'extra_hours' if 'hour' in name or 'waiting' in name else 'addon'
        add_line('transport', txn, line_kind=kind, description=f"{t['trip_no']} · {c['name']}", qty=c['qty'] or 1,
                 rate=c['rate'] or 0, amount=c['amount'], unit=c['unit'], rate_source='actuals' if c['rate'] is None else 'agreement',
                 addon_code=c['addon_code'], ref=t['trip_no'], user=user)
    head = one('SELECT source FROM inventory.transport_txns WHERE txn_id = :x', x=txn)
    if head and head['source'] == 'transport_trip':
        set_status('transport', txn, 'completed', user)
    retotal('transport', txn)
    return txn


# ------------------------------------------------------------------ 2b. distribution trips (inventory.trips)
def capture_distribution_trip(trip_id, user=None):
    """Draft per customer when the trip is loaded out (status 40+), completed when delivered (50+), cancelled at 90.
    Drops are priced by the order charges (the old price book until the switch-over). Trips before BILLING_START_DATE are left alone."""
    t = one('SELECT trip_id, trip_date, warehouse_id, status_id, trip_vehicle_id FROM inventory.trips WHERE trip_id = :t', t=trip_id)
    if not t or t['status_id'] is None or t['status_id'] < 40 or not t['trip_date'] or t['trip_date'].date() < billing_start():
        return []
    from services import order_charges   # late import: order_charges imports pricing / models
    orders = rows("""SELECT order_no, order_number, order_brand AS brand_id FROM inventory.secondaryorders WHERE trip_assigned = :t ORDER BY order_no""",
                  t=trip_id)
    if not orders:
        return []
    charges = order_charges.charges_for([o['order_no'] for o in orders], commit=False)
    on = t['trip_date'].date()
    wh = t['warehouse_id']
    city = city_of(wh) if wh else None
    status = 'cancelled' if t['status_id'] == 90 else 'completed' if t['status_id'] >= 50 else 'draft'
    ids = []
    for brand in sorted({o['brand_id'] for o in orders}):
        r = q("""SELECT txn_id FROM inventory.transport_txns WHERE source = 'distribution_trip' AND trip_id = :t AND brand_id = :b""",
              t=trip_id, b=brand).first()
        if r:
            txn = r[0]
            q("DELETE FROM inventory.transport_txn_lines WHERE txn_id = :x AND line_kind = 'drop'", x=txn)
        else:
            ag = agreement_for('transport', brand, wh, city, user=user)
            txn = create_txn('transport', source='distribution_trip', brand_id=brand, agreement_id=ag, city_id=city, warehouse_id=wh,
                             period_month=month_start(on), service_date=on, trip_id=trip_id,
                             note=f"Trip {trip_id} · {t['trip_vehicle_id'] or ''}".strip(' ·'), user=user)
        for o in (o for o in orders if o['brand_id'] == brand):
            c = charges.get(o['order_no']) or {}
            shared = c.get('same_drop_as')
            amt = 0 if shared or c.get('amount') is None else c['amount']
            desc = f"Drop · order {o['order_number']}" + (f" (same drop as {shared})" if shared else '') + \
                (f" · {c['basis_label']}" if c.get('basis_label') else '') + (' · not priced' if c.get('amount') is None and not shared else '')
            add_line('transport', txn, line_kind='drop', description=desc, qty=1, rate=amt, amount=amt, unit='drop',
                     rate_source='included' if c.get('basis') == 'included' else 'city_card' if c.get('basis') == 'city_rate'
                     else 'agreement' if c.get('basis') in ('contract', 'rate_contract') else 'manual', ref=o['order_number'], user=user)
        set_status('transport', txn, status, user)
        ids.append(txn)
    q('UPDATE inventory.trips SET txn_ids = :ids WHERE trip_id = :t', ids=ids, t=trip_id)
    return ids


def capture_distribution_trips(since=None, user=None):
    """Bring every distribution trip from the billing start date (loaded out or later) up to date."""
    since = since or billing_start()
    done = 0
    for (tid,) in q('SELECT trip_id FROM inventory.trips WHERE trip_date >= :s AND status_id >= 40 ORDER BY trip_id', s=since).fetchall():
        if capture_distribution_trip(tid, user):
            done += 1
    return done


# ------------------------------------------------------------------ 3. storage: inward / outward
def refresh_storage_days(txn_id, today=None):
    """Per-day storage lines: days = (out date or today) - in date + 1; amount = qty x days x rate."""
    today = today or date.today()
    for ln in rows("""SELECT line_id, qty, rate, from_date, to_date FROM inventory.storage_txn_lines
                      WHERE txn_id = :t AND line_kind = 'storage_days' AND from_date IS NOT NULL""", t=txn_id):
        end = ln['to_date'] or today
        days = max((end - ln['from_date']).days + 1, 1)
        q('UPDATE inventory.storage_txn_lines SET days = :d, amount = :a WHERE line_id = :l',
          d=days, a=money(D(ln['qty']) * D(ln['rate']) * days), l=ln['line_id'])


def find_storage_txn(brand_id, warehouse_id, on_date):
    """A contract month for the customer at this warehouse, else their open per-day storage transaction."""
    m = month_start(on_date)
    r = q("""SELECT txn_id FROM inventory.storage_txns WHERE source = 'contract_month' AND brand_id = :b AND warehouse_id = :w
             AND period_month = :m AND status <> 'cancelled' ORDER BY txn_id LIMIT 1""", b=brand_id, w=warehouse_id, m=m).first()
    if r:
        return r[0]
    r = q("""SELECT txn_id FROM inventory.storage_txns WHERE source = 'inward' AND brand_id = :b AND warehouse_id = :w
             AND status = 'draft' ORDER BY txn_id LIMIT 1""", b=brand_id, w=warehouse_id).first()
    return r[0] if r else None


def record_movement(d, user=None):
    """Inward / outward at a Cologic warehouse. d: direction in|out, kind itemised|bulk, brand_id, warehouse_id, movement_date,
    lr_no, full_loads, packages, boxes, pallets, cft, primary_order_id, warehouse_order_id, transport_trip_id, storage_txn_id, note."""
    direction, kind = d.get('direction'), d.get('kind')
    if direction not in ('in', 'out') or kind not in ('itemised', 'bulk'):
        raise BillingError('Say whether it is inward or outward, and itemised or a bulk load.')
    brand, wh = d.get('brand_id'), d.get('warehouse_id')
    if not brand or not wh:
        raise BillingError('Customer and warehouse are required.')
    on = date.fromisoformat(str(d.get('movement_date') or date.today())[:10])
    if kind == 'bulk':
        if not d.get('lr_no'):
            raise BillingError('A bulk load needs its LR number.')
        d['full_loads'] = d.get('full_loads') or 1
    city = city_of(wh)
    txn = d.get('storage_txn_id') or find_storage_txn(brand, wh, on)
    new_txn = False
    if txn:
        head = one('SELECT * FROM inventory.storage_txns WHERE txn_id = :t', t=txn)
        if not head or head['brand_id'] != int(brand):
            raise BillingError('That storage transaction belongs to another customer.')
    else:
        if direction == 'out':
            raise BillingError('Nothing of this customer is in store here: record the inward first.')
        ag = agreement_for('storage', brand, wh, city, user=user)
        txn = create_txn('storage', source='inward', brand_id=brand, agreement_id=ag, warehouse_id=wh, city_id=city,
                         period_month=month_start(on), start_date=on, note='Storage per day (no contract)', user=user)
        head = one('SELECT * FROM inventory.storage_txns WHERE txn_id = :t', t=txn)
        new_txn = True
    mid = q("""INSERT INTO inventory.material_movements (direction, kind, brand_id, warehouse_id, movement_date, lr_no, full_loads, packages,
                   boxes, pallets, cft, primary_order_id, warehouse_order_id, transport_trip_id, storage_txn_id, note, created_by)
               VALUES (:direction, :kind, :b, :w, :on, :lr, :fl, :pk, :bx, :pl, :cft, :po, :wo, :tt, :txn, :note, :u)
               RETURNING movement_id""",
            direction=direction, kind=kind, b=brand, w=wh, on=on, lr=d.get('lr_no') or None, fl=d.get('full_loads') or None,
            pk=d.get('packages') or None, bx=d.get('boxes') or None, pl=d.get('pallets') or None, cft=d.get('cft') or None,
            po=d.get('primary_order_id') or None, wo=d.get('warehouse_order_id') or None, tt=d.get('transport_trip_id') or None,
            txn=txn, note=d.get('note') or None, u=user).scalar()
    ref = d.get('lr_no') or f'movement {mid}'
    # handling: inward (A07) / outward (A08), per pallet when pallets are known, else per box
    code = 'A07' if direction == 'in' else 'A08'
    per, qty = ('pallet', d.get('pallets')) if d.get('pallets') else ('box', d.get('boxes')) if d.get('boxes') else \
        ('pallet', D(d['full_loads']) * pallets_per_load()) if kind == 'bulk' else (None, None)
    if qty:
        rate, unit, src, aline = addon_rate('storage', brand, wh, city, code, unit_hint=per)
        add_line('storage', txn, line_kind='inward' if direction == 'in' else 'outward',
                 description=f"{'Inward (unloading)' if direction == 'in' else 'Outward (loading)'} · {ref}"
                             + (f" · {d['full_loads']} full load(s) as {qty} pallets" if kind == 'bulk' and not d.get('pallets') else ''),
                 qty=qty, rate=rate, unit=unit or f'per {per}', rate_source=src, agreement_line_id=aline, addon_code=code,
                 movement_id=mid, ref=ref, user=user)
    # per-day storage (no contract): lots in, FIFO out
    if head['source'] == 'inward':
        if direction == 'in':
            pr, src, aline = pallet_day_rate(brand, wh, city)
            if kind == 'bulk':
                lq, unit, rate = D(d['full_loads']), 'full load-days', money(pr * pallets_per_load())
            else:
                lq, unit, rate = D(d.get('pallets') or 0), 'pallet-days', pr
            add_line('storage', txn, line_kind='storage_days',
                     description=f"Storage per day · {ref} · from {on:%d %b}" + ('' if lq else ' · enter pallets to price'),
                     qty=lq, rate=rate, unit=unit, rate_source=src, agreement_line_id=aline, movement_id=mid, ref=ref,
                     from_date=on, days=1, user=user)
        else:
            _close_lots(txn, D(d.get('full_loads') or d.get('pallets') or 0), on, user, everything=not (d.get('full_loads') or d.get('pallets')))
    retotal('storage', txn)
    return {'movement_id': mid, 'storage_txn_id': txn, 'new_txn': new_txn}


def _close_lots(txn, out_qty, on, user, everything=False):
    for ln in rows("""SELECT * FROM inventory.storage_txn_lines WHERE txn_id = :t AND line_kind = 'storage_days' AND to_date IS NULL
                      ORDER BY from_date, line_id""", t=txn):
        if everything or out_qty >= D(ln['qty']):
            q('UPDATE inventory.storage_txn_lines SET to_date = :d WHERE line_id = :l', d=on, l=ln['line_id'])
            out_qty -= D(ln['qty'])
        elif out_qty > 0:
            q('UPDATE inventory.storage_txn_lines SET qty = :q WHERE line_id = :l', q=D(ln['qty']) - out_qty, l=ln['line_id'])
            add_line('storage', txn, line_kind='storage_days', description=ln['description'] + f' · {out_qty} out {on:%d %b}',
                     qty=out_qty, rate=ln['rate'], unit=ln['unit'], rate_source=ln['rate_source'], agreement_line_id=ln['agreement_line_id'],
                     movement_id=ln['movement_id'], ref=ln['ref'], from_date=ln['from_date'], to_date=on, days=1, user=user)
            out_qty = D(0)
    if not q("""SELECT 1 FROM inventory.storage_txn_lines WHERE txn_id = :t AND line_kind = 'storage_days' AND to_date IS NULL""",
             t=txn).first():
        q("UPDATE inventory.storage_txns SET end_date = :d WHERE txn_id = :t", d=on, t=txn)
        set_status('storage', txn, 'completed', user)


# ------------------------------------------------------------------ add-ons on any transaction
def add_addon(kind, txn_id, addon_code, qty=1, rate=None, amount=None, note=None, user=None):
    head, *_ = _t(kind)
    h = one(f'SELECT * FROM inventory.{head} WHERE txn_id = :t', t=txn_id)
    if not h:
        raise BillingError('Transaction not found.')
    if h['status'] == 'cancelled':
        raise BillingError('This transaction is cancelled.')
    table = 'transport_addons' if kind == 'transport' else 'warehouse_addons'
    a = one(f'SELECT code, name, unit FROM inventory.{table} WHERE code = :c', c=addon_code)
    if not a:
        raise BillingError('Unknown add-on.')
    src, aline = 'manual', None
    if rate is None and amount is None:
        rate, unit, src, aline = addon_rate(kind, h['brand_id'], h['warehouse_id'], h['city_id'], addon_code)
    return add_line(kind, txn_id, line_kind='addon', description=a['name'] + (f' · {note}' if note else ''), qty=qty or 1,
                    rate=rate or 0, amount=amount, unit=a['unit'], rate_source=src if amount is None else 'actuals',
                    agreement_line_id=aline, addon_code=addon_code, user=user)


# ------------------------------------------------------------------ revenue
def revenue(month):
    """Accrued revenue of a month, day by day: contract months in full on the 1st; trips on their date when completed;
    per-day storage day by day; lines added later on their day. Draft trips are listed as in progress (not accrued)."""
    m = month_start(month)
    last = month_end(m)
    today = date.today()
    upto = min(last, today) if m <= today else m - timedelta(days=1)
    days = (last - m).days + 1
    daily = [Decimal(0)] * days
    by_customer, by_type, by_basis = {}, {}, {'contract': Decimal(0), 'agreement rate': Decimal(0), 'card rate': Decimal(0)}
    in_progress = []

    def put(day, amt, customer, typ, basis):
        if amt == 0:
            return
        i = min(max((day - m).days, 0), days - 1)
        daily[i] += amt
        by_customer[customer] = by_customer.get(customer, Decimal(0)) + amt
        by_type[typ] = by_type.get(typ, Decimal(0)) + amt
        by_basis[basis] += amt

    for kind in ('transport', 'storage'):
        head, lines, *_ = _t(kind)
        date_col = 'h.service_date' if kind == 'transport' else 'h.start_date'
        # per-day storage that runs across months counts in each month it is in store
        spill = '' if kind == 'transport' else "OR (h.source = 'inward' AND h.start_date <= :last AND COALESCE(h.end_date, :last) >= :m)"
        for h in rows(f"""SELECT h.*, b.brand_name, {date_col} AS on_date FROM inventory.{head} h
                          JOIN inventory.brands b ON b.brand_id = h.brand_id
                          WHERE h.status <> 'cancelled' AND (h.period_month = :m {spill})""", m=m, last=last):
            typ = {'contract_month': f'{kind} contracts', 'transport_trip': 'transport trips', 'distribution_trip': 'distribution trips',
                   'inward': 'storage per day', 'manual': f'{kind} other'}[h['source']]
            basis = 'contract' if h['source'] == 'contract_month' else 'card rate' if h['card_rate'] else 'agreement rate'
            if h['status'] == 'draft' and h['source'] in ('transport_trip', 'distribution_trip', 'manual'):
                in_progress.append({'type': kind, 'txn_id': h['txn_id'], 'txn_no': h['txn_no'], 'customer': h['brand_name'],
                                    'amount': float(h['amount']), 'on': (h['on_date'] or m).isoformat(), 'source': h['source']})
                continue
            if kind == 'storage':
                refresh_storage_days(h['txn_id'])
            for ln in rows(f'SELECT * FROM inventory.{lines} WHERE txn_id = :t', t=h['txn_id']):
                if ln.get('line_kind') == 'storage_days' and ln.get('from_date'):
                    per_day = D(ln['qty']) * D(ln['rate'])
                    d0, d1 = max(ln['from_date'], m), min(ln['to_date'] or upto, last, upto)
                    d = d0
                    while d <= d1:
                        put(d, per_day, h['brand_name'], typ, basis)
                        d += timedelta(days=1)
                    continue
                if h['source'] == 'contract_month':
                    seeded = ln['created_at'].date() <= m or ln['rate_source'] == 'contract'
                    day = m if seeded else ln['created_at'].date()
                else:
                    day = max(h['on_date'] or m, ln['created_at'].date()) if ln['line_kind'] == 'addon' else (h['on_date'] or m)
                if day > last:
                    day = last
                put(day, D(ln['amount']), h['brand_name'], typ, basis)

    cum, run = [], Decimal(0)
    for i, v in enumerate(daily):
        run += v
        cum.append({'day': (m + timedelta(days=i)).isoformat(), 'added': float(v), 'total': float(run)})
    srt = lambda dct: [{'name': k, 'amount': float(v)} for k, v in sorted(dct.items(), key=lambda kv: -kv[1]) if v]
    return {'month': m.isoformat(), 'total': float(run), 'days': cum, 'by_customer': srt(by_customer), 'by_type': srt(by_type),
            'by_basis': srt(by_basis), 'in_progress': in_progress, 'in_progress_total': float(sum(D(x['amount']) for x in in_progress)),
            'as_of': upto.isoformat()}


# ------------------------------------------------------------------ sharing: UPI QR, WhatsApp, email
def share(kind, txn_id):
    import urllib.parse
    import segno
    head, *_ = _t(kind)
    h = one(f"""SELECT h.*, b.brand_name, b.customer_code, a.code AS agreement_code, a.payment_terms,
                       (SELECT qq.contact_phone FROM inventory.transport_quotes qq WHERE qq.brand_id = h.brand_id AND qq.contact_phone IS NOT NULL
                         ORDER BY qq.quote_id DESC LIMIT 1) AS billing_phone, NULL::text AS billing_email
                FROM inventory.{head} h JOIN inventory.brands b ON b.brand_id = h.brand_id
                JOIN inventory.{_t(kind)[3]} a ON a.agreement_id = h.agreement_id WHERE h.txn_id = :t""", t=txn_id)
    if not h:
        raise BillingError('Transaction not found.')
    vpa, name = setting('BILLING_UPI_ID', 'cologic.sample@upi'), setting('BILLING_UPI_NAME', 'Cologic (sample)')
    amt = money(h['amount'])
    uri = 'upi://pay?' + urllib.parse.urlencode({'pa': vpa, 'pn': name, 'am': f'{amt:.2f}', 'cu': 'INR', 'tn': h['txn_no']})
    svg = segno.make(uri, error='m').svg_inline(scale=5, dark='#1e293b')
    msg = (f"Hello {h['brand_name']},\nCologic {('transport' if kind == 'transport' else 'storage')} {h['txn_no']}"
           f" ({h['note'] or ''}): ₹{amt:,.2f}.\nAgreement {h['agreement_code']}"
           + (f" · terms: {h['payment_terms']}" if h['payment_terms'] else '') + f"\nPay by UPI: {vpa}\nThank you, Cologic")
    phone = ''.join(ch for ch in (h.get('billing_phone') or '') if ch.isdigit())
    if len(phone) == 10:
        phone = '91' + phone
    return {'txn_no': h['txn_no'], 'amount': float(amt), 'upi_id': vpa, 'upi_name': name, 'upi_uri': uri, 'qr_svg': svg,
            'sample_upi': vpa.endswith('sample@upi'), 'message': msg,
            'whatsapp_url': f"https://wa.me/{phone}?text={urllib.parse.quote(msg)}" if phone else f"https://wa.me/?text={urllib.parse.quote(msg)}",
            'mailto': f"mailto:{h.get('billing_email') or ''}?subject={urllib.parse.quote('Cologic ' + h['txn_no'])}&body={urllib.parse.quote(msg)}",
            'email': h.get('billing_email'), 'phone': h.get('billing_phone')}


# ------------------------------------------------------------------ hooks: never block the operation they follow
def safe(fn, *a, **k):
    """Run a billing hook inside a savepoint; a failure is logged and rolled back, the trip / order flow carries on."""
    import logging
    sp = db.session.begin_nested()
    try:
        out = fn(*a, **k)
        sp.commit()
        return out
    except Exception as e:  # noqa: BLE001
        sp.rollback()
        logging.getLogger(__name__).warning('billing hook %s failed: %s', getattr(fn, '__name__', fn), e)
        print(f'⚠️  billing hook {getattr(fn, "__name__", fn)} failed: {e}')
        return None
