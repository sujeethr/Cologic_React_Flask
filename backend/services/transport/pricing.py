"""Price-book suggestions for transport trips (docs/billing_rulebook.md order: agreement > city rate > vehicle rate).

suggest_rate(...)   the rate chip on a quote line: the customer's agreement trip line, else the origin city's trip rate,
                    else the truck's per-km rate x km (inter-city), else nothing (the user types it).
price_extra(...)    one extra entered at End: agreement add-on line > city rate add-on row (or the trip rate's
                    extra_km_rate / extra_hour_rate) > truck per_km / per_hour > at actuals for market add-ons > not billed.
"""
import math
from datetime import date
from decimal import Decimal

from sqlalchemy import text

from models import db
from services.transport.rules import round2


def _rows(sql, **p):
    return [dict(r._mapping) for r in db.session.execute(text(sql), p)]


def _one(sql, **p):
    r = _rows(sql, **p)
    return r[0] if r else None


def _money(v):
    return f'₹{Decimal(str(v)):,.0f}' if Decimal(str(v)) == Decimal(str(v)).to_integral() else f'₹{Decimal(str(v)):,.2f}'


def location(loc_id):
    return _one("""SELECT location_id, name, location_type_id, location_type, city_id, city_name, latitude, longitude, warehouse_id,
                          brand_id FROM inventory.locations WHERE location_id = :i""", i=loc_id)


def estimate_km(a, b):
    """Road km guessed from the straight line x 1.25 when both points have coordinates (the user can overwrite)."""
    try:
        la1, lo1, la2, lo2 = (float(x) for x in (a['latitude'], a['longitude'], b['latitude'], b['longitude']))
    except (TypeError, ValueError, KeyError):
        return None
    if not all((la1, lo1, la2, lo2)):
        return None
    p1, p2 = math.radians(la1), math.radians(la2)
    dp, dl = p2 - p1, math.radians(lo2 - lo1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * 6371 * math.asin(math.sqrt(h)) * 1.25, 0)


AGREEMENT_SQL = """
    SELECT l.line_id, l.agreement_no, l.rate, l.trip_km, l.from_city, l.to_city
      FROM inventory.transport_agreement_lines l
      JOIN inventory.transport_agreements a ON a.agreement_id = l.agreement_id
     WHERE a.brand_id = :brand AND a.is_active AND l.is_active AND l.duration = 'P4' AND l.addon_code IS NULL
       AND l.service = :service AND l.resource_code = :res AND COALESCE(l.temperature, '') = COALESCE(:temp, '')
       AND :d BETWEEN COALESCE(a.start_date, '1900-01-01') AND COALESCE(a.end_date, '9999-12-31')
       AND :d BETWEEN COALESCE(l.from_date, '1900-01-01') AND COALESCE(l.to_date, '9999-12-31')
       AND (:service = 'intra' OR (lower(l.from_city) = lower(:fc) AND lower(l.to_city) = lower(:tc)))
     ORDER BY l.line_id DESC LIMIT 1"""

CITY_RATE_SQL = """
    SELECT city_rate_id, rate_code, amount, unit, rate_basis, extra_km_rate, extra_hour_rate
      FROM inventory.transport_city_rates
     WHERE city_id = :city AND duration = 'P4' AND addon_code IS NULL AND service = :service AND resource_code = :res
       AND COALESCE(temperature, '') = COALESCE(:temp, '')
       AND :d BETWEEN from_date AND COALESCE(to_date, '9999-12-31')
     ORDER BY from_date DESC LIMIT 1"""


def suggest_rate(brand_id, service, resource_code, temperature, from_loc, to_loc, est_km=None, on=None):
    """-> {price_basis, rate, agreement_line_id, city_rate_id, est_km, note}. rate None = nothing found (manual)."""
    d = on or date.today()
    a, b = location(from_loc) if from_loc else None, location(to_loc) if to_loc else None
    km = Decimal(str(est_km)) if est_km else None
    out = {'price_basis': 'manual', 'rate': None, 'agreement_line_id': None, 'city_rate_id': None,
           'est_km': float(km) if km else None, 'note': 'No price-book rate for this trip; type the quoted rate.'}
    if a and b and not km:
        g = estimate_km(a, b)
        if g:
            km = Decimal(str(g))
            out['est_km'] = g
            out['km_note'] = 'km estimated from the map (straight line x 1.25)'
    if not (brand_id and service and resource_code and a and b):
        return out
    line = _one(AGREEMENT_SQL, brand=brand_id, service=service, res=resource_code, temp=temperature, d=d,
                fc=a['city_name'] or '', tc=b['city_name'] or '')
    if line:
        out.update(price_basis='agreement', rate=float(line['rate']), agreement_line_id=line['line_id'],
                   note=f"Agreement {line['agreement_no']} · {_money(line['rate'])} per trip")
        if line['trip_km'] and not est_km:
            out['est_km'] = float(line['trip_km'])
            out.pop('km_note', None)
        return out
    cr = _one(CITY_RATE_SQL, city=a['city_id'], service=service, res=resource_code, temp=temperature, d=d) if a['city_id'] else None
    if cr:
        if cr['rate_basis'] == 'per_km':
            if km:
                rate = round2(Decimal(str(cr['amount'])) * km)
                out.update(price_basis='city_rate', rate=float(rate), city_rate_id=cr['city_rate_id'],
                           note=f"City rate {a['city_name']} {cr['rate_code']} · {cr['amount']}/km × {km:,.0f} km = {_money(rate)}")
            else:
                out.update(note=f"City rate {a['city_name']} {cr['rate_code']} is {cr['amount']}/km: enter the km to price it.")
            return out
        out.update(price_basis='city_rate', rate=float(cr['amount']), city_rate_id=cr['city_rate_id'],
                   note=f"City rate {a['city_name']} {cr['rate_code']} · {_money(cr['amount'])} {cr['unit'] or 'per trip'}")
        return out
    res = _one('SELECT name, per_km FROM inventory.transport_resources WHERE code = :c', c=resource_code)
    if service == 'inter' and res and res['per_km']:
        if km:
            rate = round2(Decimal(str(res['per_km'])) * km)
            out.update(price_basis='vehicle_km', rate=float(rate),
                       note=f"{res['name']} rate {res['per_km']}/km × {km:,.0f} km = {_money(rate)} (no agreement or city rate)")
        else:
            out.update(note=f"{res['name']} rate is {res['per_km']}/km: enter the km to price it.")
    return out


# ---------------------------------------------------------------- extras at End
# what End Trip asks for, in screen order: (addon code, field, qty unit, typed as)
END_EXTRAS = [
    ('A05', 'waiting_hours', 'hours', 'qty'),
    ('A04', 'extra_km', 'km', 'qty'),
    ('A01', 'extra_drops', 'drops', 'qty'),
    ('A03', 'toll_amount', None, 'amount'),
    ('A07', 'unloading_amount', None, 'amount'),
    ('A08', 'loading_amount', None, 'amount'),
    ('A10', 'mathadi_amount', None, 'amount'),
]
LIMITS = {'waiting_hours': 720, 'extra_km': 100000, 'extra_drops': 100}
AMOUNT_LIMIT = 10000000


def price_extra(trip, code, qty=None, amount=None):
    """One extra line for a trip (dict with brand_id, city_id, service, resource_code, temperature, pickup_date,
    all_inclusive). qty for rate extras (hours / km / drops); amount = what we paid for market extras (toll, labour)."""
    addon = _one('SELECT code, name, unit, pricing_type FROM inventory.transport_addons WHERE code = :c', c=code)
    name = addon['name'] if addon else code
    market = bool(addon and addon['pricing_type'] == 'market')
    paid = round2(amount or 0) if market else Decimal('0.00')
    q = Decimal(str(qty if qty is not None else (1 if market else 0)))
    line = {'addon_code': code, 'name': name, 'qty': float(q), 'unit': addon['unit'] if addon else None, 'rate': None,
            'amount': Decimal('0.00'), 'billable': False, 'paid_amount': float(paid), 'decided_by': 'no rate', 'why': ''}
    d = trip.get('pickup_date')
    ag = _one("""SELECT l.agreement_no, l.rate FROM inventory.transport_agreement_lines l
                   JOIN inventory.transport_agreements a ON a.agreement_id = l.agreement_id
                   LEFT JOIN inventory.transport_agreement_lines p ON p.line_id = l.parent_line_id
                  WHERE a.brand_id = :b AND a.is_active AND l.is_active AND l.addon_code = :c AND l.rate IS NOT NULL
                    AND COALESCE(CAST(:d AS date), CURRENT_DATE) BETWEEN COALESCE(a.start_date, '1900-01-01')
                        AND COALESCE(a.end_date, '9999-12-31')
                    AND COALESCE(CAST(:d AS date), CURRENT_DATE) BETWEEN COALESCE(l.from_date, '1900-01-01') AND COALESCE(l.to_date, '9999-12-31')
                    AND (CAST(:al AS integer) IS NULL OR p.line_no = (SELECT x.line_no FROM inventory.transport_agreement_lines x WHERE x.line_id = :al))
                  ORDER BY (p.resource_code = :res) DESC NULLS LAST, l.line_id DESC LIMIT 1""",
              # a trip on an agreement line: only add-ons under that line (any version); else prefer a line for this truck size
              b=trip['brand_id'], c=code, d=d, res=trip.get('resource_code'), al=trip.get('agreement_line_id'))
    rate, by = None, None
    if ag:
        rate, by = Decimal(str(ag['rate'])), f"agreement line {ag['agreement_no']}"
    if rate is None and trip.get('city_id'):
        cr = _one("""SELECT rate_code, amount FROM inventory.transport_city_rates
                      WHERE city_id = :city AND addon_code = :c
                        AND COALESCE(CAST(:d AS date), CURRENT_DATE) BETWEEN from_date AND COALESCE(to_date, '9999-12-31')
                      ORDER BY (resource_code = :res) DESC NULLS LAST, from_date DESC LIMIT 1""",
                  city=trip['city_id'], c=code, d=d, res=trip.get('resource_code'))
        if cr and cr['amount'] is not None:
            rate, by = Decimal(str(cr['amount'])), f"city rate {cr['rate_code']}"
        elif code in ('A04', 'A05'):
            tr = _one(CITY_RATE_SQL, city=trip['city_id'], service=trip['service'], res=trip['resource_code'],
                      temp=trip.get('temperature'), d=d or date.today())
            v = tr and tr['extra_km_rate' if code == 'A04' else 'extra_hour_rate']
            if v is not None and v:
                rate, by = Decimal(str(v)), f"city rate {tr['rate_code']} ({'extra km' if code == 'A04' else 'extra hour'} rate)"
    if rate is None and code in ('A04', 'A05'):
        res = _one('SELECT name, per_km, per_hour FROM inventory.transport_resources WHERE code = :c', c=trip['resource_code'])
        v = res and res['per_km' if code == 'A04' else 'per_hour']
        if v:
            rate, by = Decimal(str(v)), f"{res['name']} {'per km' if code == 'A04' else 'per hour'} rate"
    if rate is not None:
        line.update(rate=float(rate), amount=round2(rate * q), billable=True, decided_by=by,
                    why=f'{by}: {q.normalize():f} × {rate.normalize():f} = {_money(round2(rate * q))}.')
    elif market:
        line.update(amount=paid, billable=True, decided_by='at actuals',
                    why=f'Billed at actuals: {_money(paid)} as entered.')
    else:
        line.update(why='No rate for this extra in the price book, so it is not billed.')
    if trip.get('all_inclusive') and line['billable']:
        line.update(billable=False, why='The quote is all-inclusive, so it is not billed (' + line['why'].rstrip('.') + ').')
    line['amount'] = float(line['amount'])
    return line


def price_end_extras(trip, entered):
    """entered: the End form. Extras with nothing entered are left out (§5.3)."""
    out = []
    for code, field, _unit, kind in END_EXTRAS:
        v = entered.get(field)
        if v in (None, '', 0, '0'):
            continue
        v = Decimal(str(v))
        if v < 0:
            raise ValueError(f'{field.replace("_", " ")} cannot be negative')
        if kind == 'qty' and v > LIMITS[field]:
            raise ValueError(f'{field.replace("_", " ")} must be between 0 and {LIMITS[field]:,}')
        if kind == 'amount' and v > AMOUNT_LIMIT:
            raise ValueError(f'{field.replace("_", " ")} must be between 0 and {AMOUNT_LIMIT:,}')
        out.append(price_extra(trip, code, qty=v if kind == 'qty' else None, amount=v if kind == 'amount' else None))
    return out
