"""The brief's rules (primary-transport-quote-to-bill-react-brief.md §4–5), pure functions so they can be tested alone."""
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

IST = timezone(timedelta(hours=5, minutes=30))
MAX_RATE = Decimal('100000000')


def round2(x):
    """Round half away from zero to 2 places (Decimal ROUND_HALF_UP rounds magnitudes, so -2.345 -> -2.35)."""
    return Decimal(str(x or 0)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def gap_pct(quoted, vendor):
    quoted, vendor = Decimal(str(quoted or 0)), Decimal(str(vendor or 0))
    if quoted <= 0:
        return Decimal('0.00')
    return round2((vendor - quoted) / quoted * 100)


def _pct(v):
    v = round2(v)
    return f'{v:.2f}'.rstrip('0').rstrip('.')


def rate_check(quoted, vendor, limit_pct, approve_low=False, low_limit_pct=20):
    """-> (decision 'Auto' | 'Pending', gap%, reason). §5.1."""
    g = gap_pct(quoted, vendor)
    limit, low = Decimal(str(limit_pct)), Decimal(str(low_limit_pct))
    if g > limit:
        return 'Pending', g, f'Vendor rate is {_pct(g)}% above the quote; the limit is {_pct(limit)}%.'
    if approve_low and g < -low:
        return 'Pending', g, f'Vendor rate is {_pct(-g)}% below the quote; low rates need approval below {_pct(low)}%.'
    if g > 0:
        why = f'Vendor rate is {_pct(g)}% above the quote, within the {_pct(limit)}% limit.'
    elif g < 0:
        why = f'Vendor rate is {_pct(-g)}% below the quote.'
    else:
        why = 'Vendor rate equals the quote.'
    return 'Auto', g, why


def bucket(stage, approval, billed=False):
    """Trip Board bucket (§4), computed, never stored. billed = the trip's usage is on an issued invoice (v2, 049)."""
    if stage == 'Lost':
        return 'Lost'
    if stage == 'Ended':
        return 'Billed' if billed else 'Delivered'
    if stage == 'Started':
        return 'On road'
    if approval == 'Pending':
        return 'Pending approval'
    if approval in ('Auto', 'Approved', 'NotNeeded'):
        return 'Ready to start'
    return 'Needs vendor'


BUCKETS = ['Needs vendor', 'Pending approval', 'Ready to start', 'On road', 'Delivered', 'Billed', 'Lost']

WHAT_TO_DO = {
    'Needs vendor': 'Find a vendor and truck, enter the vendor rate and driver (Assign).',
    'Pending approval': 'Waiting for an approver in Rate Approvals.',
    'Ready to start': 'Start the trip when the truck leaves the pickup.',
    'On road': 'End the trip when it is delivered; enter waiting, extra km, toll and unloading.',
    'Delivered': 'Check the extras; it is billed on the customer\'s invoice (Billing › Invoices).',
    'Billed': 'Nothing; on an issued invoice.',
    'Lost': 'Nothing; the trip was dropped.',
}


def what_to_do(b, approval=None):
    if b == 'Needs vendor' and approval == 'Renegotiate':
        return 'The approver asked to renegotiate: agree a lower rate with the vendor (or another vendor) and Assign again.'
    return WHAT_TO_DO[b]


def money(quoted_rate, vendor_rate, charges):
    """§5.4. charges: [{amount, billable, paid_amount}] -> extras_billed, bill_value, cost, margin."""
    extras = round2(sum(Decimal(str(c['amount'] or 0)) for c in charges if c['billable']))
    bill = round2(Decimal(str(quoted_rate or 0)) + extras)
    cost = round2(Decimal(str(vendor_rate or 0)) + sum(Decimal(str(c.get('paid_amount') or 0)) for c in charges))
    return {'extras_billed': extras, 'bill_value': bill, 'cost': cost, 'margin': round2(bill - cost)}


def parse_ist(v, field):
    """'2026-12-07T14:30' (entered in IST) -> aware UTC datetime. None/'' -> None."""
    if not v:
        return None
    s = str(v).strip().replace('Z', '+00:00')
    try:
        d = datetime.fromisoformat(s)
    except ValueError:
        raise ValueError(f'{field}: "{v}" is not a date and time')
    if d.tzinfo is None:
        d = d.replace(tzinfo=IST)
    return d.astimezone(timezone.utc)


def ist(d):
    """Aware datetime -> 'YYYY-MM-DD HH:MM' in IST (for messages / CSV)."""
    if not d:
        return ''
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(IST).strftime('%Y-%m-%d %H:%M')


def now_utc():
    return datetime.now(timezone.utc)


def today_ist():
    return datetime.now(IST).date()


def csv_safe(v):
    """CSV formula-injection guard (§5.5): a text cell starting with = + - @ gets a leading '."""
    if isinstance(v, str) and v[:1] in ('=', '+', '-', '@'):
        return "'" + v
    return v
