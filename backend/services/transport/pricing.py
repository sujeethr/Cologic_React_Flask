"""Price-book suggestions for Trip Board trips, on contracting v2 (migration 043): agreement > Rate Card > typed by hand.

suggest_rate(...)   the rate chip on a quote line: the v2 trip item (vehicle type + temperature + intra / inter) on the customer's
                    agreement line (a route line only for its route), else the pickup city's Rate Card row (per-km items x km),
                    else nothing (the user types it).
price_extra(...)    one extra entered at End: agreement add-on line > agreement line's extra km / hour / drop rate > Rate Card
                    add-on row > Rate Card trip item's extra rate > at actuals for actuals add-ons > not billed.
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


TRIP_ITEM_SQL = """
    SELECT item_id, code, name, unit FROM inventory.items
     WHERE category_code = 'T' AND kind = 'main' AND duration = 'TRIP' AND is_active
       AND trip_type = upper(:service) AND vehicle_type_id = :vt AND COALESCE(temperature, '') = COALESCE(:temp, '')
     ORDER BY rank NULLS LAST, item_id LIMIT 1"""

# the customer's v2 agreement line for this item on the date; a line with a route only for that route (route lines first)
AGREEMENT_SQL = """
    SELECT l.line_id, l.code, l.route_from, l.route_to, l.route_km, l.included_km, p.unit_rate, p.extra_km_rate, p.extra_hour_rate,
           p.extra_drop_rate, a.code AS agreement_code
      FROM inventory.agreement_lines l
      JOIN inventory.agreements a ON a.agreement_id = l.agreement_id
      JOIN inventory.agreement_line_prices p ON p.line_id = l.line_id AND :d BETWEEN p.from_date AND COALESCE(p.to_date, '9999-12-31')
     WHERE a.party_id = :party AND a.side = 'sell' AND a.category_code = 'T' AND a.status <> 'closed'
       AND :d BETWEEN a.start_date AND COALESCE(a.end_date, '9999-12-31')
       AND l.is_active AND l.parent_line_id IS NULL AND l.item_id = :item AND p.unit_rate IS NOT NULL
       AND :d BETWEEN COALESCE(l.from_date, '1900-01-01') AND COALESCE(l.to_date, '9999-12-31')
       AND (l.route_km IS NULL OR (lower(l.route_from) = lower(:fc) AND lower(l.route_to) = lower(:tc)))
     ORDER BY (l.route_km IS NOT NULL) DESC, l.line_id DESC LIMIT 1"""

RATE_CARD_SQL = """
    SELECT r.rate_card_id, r.rate, r.floor_rate, r.included_km, r.extra_km_rate, r.extra_hour_rate, r.extra_drop_rate
      FROM inventory.rate_card r
     WHERE r.item_id = :item AND r.city_id = :city AND r.vehicle_type_id IS NULL
       AND :d BETWEEN r.from_date AND COALESCE(r.to_date, '9999-12-31')
     ORDER BY r.from_date DESC LIMIT 1"""


def floor_for(item_id, from_loc, on=None, est_km=None):
    """The Rate Card floor for a trip item in the pickup's city on the date (x km for a per-km item) -> Decimal or None
    (no floor set, no Rate Card row, or a per-km item without km). A quote line below it needs approval (v2 approvals, 049)."""
    a = location(from_loc) if from_loc else None
    if not (item_id and a and a['city_id']):
        return None
    rc = _one(RATE_CARD_SQL, item=item_id, city=a['city_id'], d=on or date.today())
    if not rc or rc['floor_rate'] is None:
        return None
    unit = _one('SELECT unit FROM inventory.items WHERE item_id = :i', i=item_id)
    if unit and unit['unit'] == 'KM':
        return round2(Decimal(str(rc['floor_rate'])) * Decimal(str(est_km))) if est_km else None
    return Decimal(str(rc['floor_rate']))


def trip_item(service, vehicle_type_id, temperature):
    if not (service and vehicle_type_id):
        return None
    return _one(TRIP_ITEM_SQL, service=service, vt=vehicle_type_id, temp=temperature)


def suggest_rate(party_id, service, vehicle_type_id, temperature, from_loc, to_loc, est_km=None, on=None):
    """-> {price_basis, rate, item_id, agreement_line_id, rate_card_id, est_km, note}. rate None = nothing found (typed by hand).
    The trip item (vehicle type + temperature + intra / inter) priced from the customer's agreement line, else the Rate Card
    of the pickup's city (a per-km item x km)."""
    d = on or date.today()
    a, b = location(from_loc) if from_loc else None, location(to_loc) if to_loc else None
    km = Decimal(str(est_km)) if est_km else None
    out = {'price_basis': 'manual', 'rate': None, 'item_id': None, 'agreement_line_id': None, 'rate_card_id': None,
           'est_km': float(km) if km else None, 'note': 'No price-book rate for this trip; type the quoted rate.'}
    if a and b and not km:
        g = estimate_km(a, b)
        if g:
            km = Decimal(str(g))
            out['est_km'] = g
            out['km_note'] = 'km estimated from the map (straight line x 1.25)'
    if not (service and vehicle_type_id and a and b):
        return out
    item = trip_item(service, vehicle_type_id, temperature)
    if not item:
        vt = _one('SELECT name FROM inventory.vehicle_types WHERE vehicle_type_id = :v', v=vehicle_type_id)
        out['note'] = (f"The Price Book has no {service}-city trip item for {vt['name'] if vt else 'this size'} "
                       f"{temperature or ''}; type the quoted rate.").replace('  ', ' ')
        return out
    out['item_id'] = item['item_id']
    per_km = item['unit'] == 'KM'

    def priced(rate, label, route_km=None):
        if per_km and not route_km:
            if not km:
                out['note'] = f"{label} is {_money(rate)}/km: enter the km to price it."
                return None
            total = round2(Decimal(str(rate)) * km)
            out['note'] = f"{label} · {_money(rate)}/km × {km:,.0f} km = {_money(total)}"
            return total
        out['note'] = f"{label} · {_money(rate)} per trip"
        return Decimal(str(rate))

    line = _one(AGREEMENT_SQL, party=party_id, item=item['item_id'], d=d, fc=a['city_name'] or '', tc=b['city_name'] or '') if party_id else None
    if line:
        out.update(agreement_line_id=line['line_id'])
        r = priced(line['unit_rate'], f"Agreement {line['agreement_code']} line {line['code']}", line['route_km'])
        if r is not None:
            out.update(price_basis='agreement', rate=float(r))
        if line['route_km'] and not est_km:
            out['est_km'] = float(line['route_km'])
            out.pop('km_note', None)
        return out
    rc = _one(RATE_CARD_SQL, item=item['item_id'], city=a['city_id'], d=d) if a['city_id'] else None
    if rc:
        out['rate_card_id'] = rc['rate_card_id']
        r = priced(rc['rate'], f"Rate Card {a['city_name']} {item['code']}")
        if r is not None:
            out.update(price_basis='rate_card', rate=float(r))
            if rc['included_km'] and not per_km:
                out['note'] += f" ({rc['included_km']:,.0f} km included)"
        return out
    out['note'] = f"No agreement or Rate Card rate for {item['name']} in {a['city_name'] or 'this city'}; type the quoted rate."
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


EXTRA_RATE = {'A04': ('extra_km_rate', 'extra km'), 'A05': ('extra_hour_rate', 'extra hour'), 'A01': ('extra_drop_rate', 'extra drop')}


def price_extra(trip, code, qty=None, amount=None):
    """One extra line for a trip (dict with brand_id, city_id, service, vehicle_type_id, temperature, item_id, trip_date,
    agreement_line_id, all_inclusive). qty for rate extras (hours / km / drops); amount = what we paid for actuals extras.
    Rate: the agreement's add-on line (under the trip's line, else any of the customer's) > the agreement line's extra km / hour /
    drop rate > the Rate Card add-on row (this size first) > the Rate Card trip item's extra rate > at actuals > not billed."""
    addon = _one("""SELECT item_id, name, unit, billing_basis FROM inventory.items
                     WHERE category_code = 'T' AND kind = 'addon' AND legacy_code = :c""", c=code)
    name = addon['name'] if addon else code
    market = bool(addon and addon['billing_basis'] == 'actuals')
    paid = round2(amount or 0) if market else Decimal('0.00')
    q = Decimal(str(qty if qty is not None else (1 if market else 0)))
    line = {'addon_code': code, 'item_id': addon['item_id'] if addon else None, 'name': name, 'qty': float(q),
            'unit': (addon['unit'].lower() if addon and addon['unit'] not in ('ACTUALS', 'TRIP') else None), 'rate': None,
            'amount': Decimal('0.00'), 'billable': False, 'paid_amount': float(paid), 'decided_by': 'no rate', 'why': ''}
    d = trip.get('trip_date') or trip.get('pickup_date') or date.today()
    item_id = trip.get('item_id') or (trip_item(trip.get('service'), trip.get('vehicle_type_id'), trip.get('temperature')) or {}).get('item_id')
    rate, by = None, None
    if addon:                      # an agreed rate beats actuals (e.g. unloading at a fixed rate)
        ag = _one("""SELECT l.code, a.code AS agreement_code, p.unit_rate FROM inventory.agreement_lines l
                       JOIN inventory.agreements a ON a.agreement_id = l.agreement_id
                       JOIN inventory.agreement_lines m ON m.line_id = l.parent_line_id
                       JOIN inventory.agreement_line_prices p ON p.line_id = l.line_id
                            AND CAST(:d AS date) BETWEEN p.from_date AND COALESCE(p.to_date, '9999-12-31')
                       LEFT JOIN inventory.items mi ON mi.item_id = m.item_id
                      WHERE a.party_id = :b AND a.category_code = 'T' AND a.status <> 'closed' AND l.is_active AND l.item_id = :ai
                        AND p.unit_rate IS NOT NULL
                        AND CAST(:d AS date) BETWEEN a.start_date AND COALESCE(a.end_date, '9999-12-31')
                        AND (CAST(:al AS integer) IS NULL OR m.line_id = :al)
                      ORDER BY (m.item_id = :it) DESC NULLS LAST, (mi.vehicle_type_id = :vt) DESC NULLS LAST, l.line_id DESC LIMIT 1""",
                  # a trip on an agreement line: only add-ons under that line; else prefer one under a line for this item / size
                  b=trip['brand_id'], ai=addon['item_id'], d=d, al=trip.get('agreement_line_id'), it=item_id, vt=trip.get('vehicle_type_id'))
        if ag:
            rate, by = Decimal(str(ag['unit_rate'])), f"agreement {ag['agreement_code']} line {ag['code']}"
        if rate is None and code in EXTRA_RATE and trip.get('agreement_line_id'):
            col, label = EXTRA_RATE[code]
            m = _one(f"""SELECT l.code, p.{col} AS v FROM inventory.agreement_lines l
                           JOIN inventory.agreement_line_prices p ON p.line_id = l.line_id
                                AND CAST(:d AS date) BETWEEN p.from_date AND COALESCE(p.to_date, '9999-12-31')
                          WHERE l.line_id = :l""", l=trip['agreement_line_id'], d=d)
            if m and m['v']:
                rate, by = Decimal(str(m['v'])), f"agreement line {m['code']} ({label} rate)"
        if rate is None and trip.get('city_id'):
            rc = _one("""SELECT r.rate, c.city_name FROM inventory.rate_card r JOIN inventory.cities c ON c.city_id = r.city_id
                          WHERE r.item_id = :ai AND r.city_id = :city
                            AND CAST(:d AS date) BETWEEN r.from_date AND COALESCE(r.to_date, '9999-12-31')
                            AND (r.vehicle_type_id IS NULL OR r.vehicle_type_id = :vt)
                          ORDER BY (r.vehicle_type_id = :vt) DESC NULLS LAST, r.from_date DESC LIMIT 1""",
                      ai=addon['item_id'], city=trip['city_id'], d=d, vt=trip.get('vehicle_type_id'))
            if rc:
                rate, by = Decimal(str(rc['rate'])), f"Rate Card {rc['city_name']}"
            elif code in EXTRA_RATE and item_id:
                col, label = EXTRA_RATE[code]
                tr = _one(RATE_CARD_SQL, item=item_id, city=trip['city_id'], d=d)
                if tr and tr[col]:
                    rate, by = Decimal(str(tr[col])), f"Rate Card ({label} rate of the trip item)"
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
