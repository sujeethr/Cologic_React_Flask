"""
Trip planning suggestions (phase A): rules first, past trips for the gaps.

For each Accepted secondary order with no trip at a warehouse, pick a vehicle:
  1. Rules (inventory.planning_rules, active, by priority):
       vehicle_unavailable       - vehicle can't be used (optionally only on a date)
       vehicle_brands_only       - vehicle only carries these brands
       vehicle_localities_only   - vehicle only goes to these localities
       pin_store / pin_brand / pin_locality - send matching orders to this vehicle
       max_stops / max_units     - per-trip limits for a vehicle
  2. History, only where no pin decided: the vehicle that most often carried
     the same store, then brand+locality, then locality, then brand (last 180 days).
  3. Otherwise "needs you".
Restrictions and limits always apply, also to history. Nothing is written: the
result is staged in Trip Planning for a person to review and commit.
"""
from collections import Counter, defaultdict

from sqlalchemy import text

from models import db

HISTORY_DAYS = 180
LOW_CONFIDENCE = 0.6

RULE_TYPES = {
    'pin_store': 'Store always on vehicle',
    'pin_brand': 'Brand (optionally in a locality) always on vehicle',
    'pin_locality': 'Locality always on vehicle',
    'vehicle_brands_only': 'Vehicle carries only these brands',
    'vehicle_localities_only': 'Vehicle goes only to these localities',
    'max_stops': 'Vehicle: max stops (stores) per trip',
    'max_units': 'Vehicle: max units per trip',
    'vehicle_unavailable': 'Vehicle unavailable',
}


def ensure_rules_table():
    db.session.execute(text('''
        CREATE TABLE IF NOT EXISTS inventory.planning_rules (
            rule_id     SERIAL PRIMARY KEY,
            rule_type   TEXT NOT NULL,
            city        TEXT,          -- kept in step: the city of warehouse_id
            warehouse_id INTEGER,      -- migration 026
            vehicle_id  TEXT,
            brand_id    INTEGER,
            store_id    INTEGER,
            locality    TEXT,
            value_int   INTEGER,
            value_list  TEXT[],
            on_date     DATE,
            priority    INTEGER NOT NULL DEFAULT 100,
            active      BOOLEAN NOT NULL DEFAULT TRUE,
            note        TEXT,
            created_by  TEXT,
            created_at  TIMESTAMP NOT NULL DEFAULT now(),
            updated_at  TIMESTAMP NOT NULL DEFAULT now()
        )'''))
    db.session.commit()


def norm(s):
    return ' '.join(str(s or '').strip().lower().split())


def _load(wh, planning_date):
    orders = db.session.execute(text('''
        SELECT o.order_no, o.order_number, o.order_brand, b.brand_name, o.store_id, s.store_name,
               COALESCE(NULLIF(TRIM(s.store_locality), ''), NULLIF(TRIM(o.order_locality), '')) AS locality,
               COALESCE(o.order_qty, 0)
        FROM inventory.secondaryorders o
        LEFT JOIN inventory.brands b ON b.brand_id = o.order_brand
        LEFT JOIN inventory.stores s ON s.store_id = o.store_id
        WHERE o.origin_warehouse_id = :wh AND o.trip_assigned IS NULL AND o.status_id = 20  -- services/statuses.py ACCEPTED
        ORDER BY o.order_no'''), {'wh': wh}).fetchall()
    vehicles = [r[0] for r in db.session.execute(text(
        'SELECT vehicleid FROM inventory.vehicles WHERE home_warehouse_id = :wh AND COALESCE(active, true) ORDER BY vehicleid'),
        {'wh': wh})]
    rules = db.session.execute(text('''
        SELECT rule_id, rule_type, vehicle_id, brand_id, store_id, locality, value_int, value_list, on_date, priority, note
        FROM inventory.planning_rules
        WHERE active AND (warehouse_id = :wh OR warehouse_id IS NULL OR vehicle_id = ANY(:vehicles))
          AND (on_date IS NULL OR on_date = CAST(:d AS DATE))
        ORDER BY priority, rule_id'''), {'wh': wh, 'vehicles': vehicles, 'd': planning_date}).fetchall()
    history = db.session.execute(text('''
        SELECT t.trip_vehicle_id, o.store_id, o.order_brand,
               COALESCE(NULLIF(TRIM(s.store_locality), ''), NULLIF(TRIM(o.order_locality), '')), t.trip_date::date
        FROM inventory.secondaryorders o
        JOIN inventory.colo_trips t ON t.trip_id = o.trip_assigned
        LEFT JOIN inventory.stores s ON s.store_id = o.store_id
        WHERE o.origin_warehouse_id = :wh AND t.trip_vehicle_id IS NOT NULL
          AND o.booking_date >= now() - make_interval(days => :days)'''),
        {'wh': wh, 'days': HISTORY_DAYS}).fetchall()
    return orders, vehicles, rules, history


def suggest(warehouse_id, planning_date=None):
    """Suggested vehicle per Accepted order shipping from a Cologic warehouse (orders.origin_warehouse_id)."""
    orders, vehicles, rules, history = _load(warehouse_id, planning_date)
    vehicle_set = set(vehicles)

    # --- rules, grouped
    unavailable, brands_only, localities_only, max_stops, max_units, pins = set(), {}, {}, {}, {}, []
    for r in rules:
        rid, rtype, veh, brand, store, loc, vint, vlist, _d, _p, note = r
        label = f'rule #{rid}' + (f' ({note})' if note else '')
        if rtype == 'vehicle_unavailable' and veh:
            unavailable.add(veh)
        elif rtype == 'vehicle_brands_only' and veh:
            brands_only[veh] = ({int(x) for x in (vlist or []) if str(x).strip().isdigit()}, label)
        elif rtype == 'vehicle_localities_only' and veh:
            localities_only[veh] = ({norm(x) for x in (vlist or [])}, label)
        elif rtype == 'max_stops' and veh and vint:
            max_stops[veh] = (vint, label)
        elif rtype == 'max_units' and veh and vint:
            max_units[veh] = (vint, label)
        elif rtype in ('pin_store', 'pin_brand', 'pin_locality') and veh:
            pins.append((rtype, veh, brand, store, norm(loc) if loc else None, label))

    def allowed(order):
        _, _, brand, _, _, _, loc, _ = order
        ok, why_not = [], {}
        for v in vehicles:
            if v in unavailable:
                why_not[v] = 'unavailable'
                continue
            if v in brands_only and brand not in brands_only[v][0]:
                why_not[v] = f'only carries other brands ({brands_only[v][1]})'
                continue
            if v in localities_only and norm(loc) not in localities_only[v][0]:
                why_not[v] = f'only goes to other localities ({localities_only[v][1]})'
                continue
            ok.append(v)
        return ok, why_not

    # --- history counters
    by = {'store': defaultdict(Counter), 'brand_loc': defaultdict(Counter),
          'loc': defaultdict(Counter), 'brand': defaultdict(Counter)}
    last_seen = {}
    for veh, store, brand, loc, tdate in history:
        if veh not in vehicle_set:
            continue
        by['store'][store][veh] += 1
        by['brand_loc'][(brand, norm(loc))][veh] += 1
        by['loc'][norm(loc)][veh] += 1
        by['brand'][brand][veh] += 1
        last_seen[(store, veh)] = max(last_seen.get((store, veh), tdate), tdate)
    level_text = {'store': 'this store', 'brand_loc': 'this brand in this locality',
                  'loc': 'this locality', 'brand': 'this brand'}

    def history_choice(order, ok):
        _, _, brand, _, store, _, loc, _ = order
        keys = [('store', store), ('brand_loc', (brand, norm(loc))), ('loc', norm(loc)), ('brand', brand)]
        for level, key in keys:
            if level == 'loc' and not norm(loc):
                continue
            counts = Counter({v: n for v, n in by[level].get(key, Counter()).items() if v in ok})
            if not counts:
                continue
            total = sum(counts.values())
            ranked = counts.most_common()
            return level, ranked, total
        return None, [], 0

    results, load = [], defaultdict(lambda: {'stops': set(), 'units': 0})
    for o in orders:
        order_no, number, brand, brand_name, store, store_name, loc, qty = o
        ok, why_not = allowed(o)
        res = {'order_no': order_no, 'order_number': number, 'brand': brand_name, 'store': store_name,
               'locality': loc, 'quantity': int(qty or 0), 'vehicle_id': None, 'source': 'none',
               'confidence': None, 'reason': '', 'alternatives': [], 'warnings': []}
        candidates = []  # (vehicle, source, reason, confidence)

        for rtype, veh, rbrand, rstore, rloc, label in pins:
            hit = ((rtype == 'pin_store' and rstore == store) or
                   (rtype == 'pin_brand' and rbrand == brand and (not rloc or rloc == norm(loc))) or
                   (rtype == 'pin_locality' and rloc and rloc == norm(loc)))
            if not hit:
                continue
            if veh in ok:
                what = {'pin_store': 'this store', 'pin_brand': 'this brand', 'pin_locality': 'this locality'}[rtype]
                candidates.append((veh, 'rule', f'Rule: {what} always goes on {veh} ({label})', 1.0))
            else:
                res['warnings'].append(f'{label} says {veh}, but {veh} is {why_not.get(veh, "not at this warehouse")}')

        if not candidates:
            level, ranked, total = history_choice(o, ok)
            for veh, n in ranked:
                conf = n / total
                trips_txt = f'{n} of its last {total} trip{"s" if total != 1 else ""}' if level == 'store' else \
                            f'{n} of {total} past orders for {level_text[level]}'
                candidates.append((veh, 'history', f'History: {trips_txt} went on {veh}', conf))
            res['alternatives'] = [{'vehicle_id': v, 'orders': n} for v, n in ranked[:3]]
            if level and level != 'store':
                res['warnings'].append(f'No history for this store; based on {level_text[level]}')

        # first candidate that keeps within the vehicle's limits
        for veh, source, reason, conf in candidates:
            stops = load[veh]['stops'] | {store}
            units = load[veh]['units'] + int(qty or 0)
            if veh in max_stops and len(stops) > max_stops[veh][0]:
                res['warnings'].append(f'{veh} would exceed {max_stops[veh][0]} stops ({max_stops[veh][1]})')
                continue
            if veh in max_units and units > max_units[veh][0]:
                res['warnings'].append(f'{veh} would exceed {max_units[veh][0]} units ({max_units[veh][1]})')
                continue
            load[veh]['stops'], load[veh]['units'] = stops, units
            res.update(vehicle_id=veh, source=source, reason=reason, confidence=round(conf, 2))
            break

        if not res['vehicle_id']:
            if not ok:
                res['reason'] = 'Needs you: no vehicle at this warehouse can take it under the rules'
            elif candidates:
                res['reason'] = (f'Needs you: its usual vehicle{"s" if len(candidates) > 1 else ""} '
                                 f'({", ".join(c[0] for c in candidates)}) would go over a limit')
            else:
                res['reason'] = 'Needs you: no rule and no past trips for this store, locality or brand'
        elif res['source'] == 'history' and res['confidence'] is not None and res['confidence'] < LOW_CONFIDENCE:
            res['warnings'].append('Low confidence: past trips are split between vehicles')
        results.append(res)

    vehicle_summary = [{'vehicle_id': v, 'orders': sum(1 for r in results if r['vehicle_id'] == v),
                        'stops': len(load[v]['stops']), 'units': load[v]['units'],
                        'max_stops': max_stops.get(v, (None,))[0], 'max_units': max_units.get(v, (None,))[0],
                        'unavailable': v in unavailable} for v in vehicles]
    counts = Counter(r['source'] for r in results)
    return {'warehouse_id': warehouse_id, 'orders': results, 'vehicles': vehicle_summary,
            'summary': {'total': len(results), 'by_rule': counts.get('rule', 0),
                        'by_history': counts.get('history', 0), 'needs_you': counts.get('none', 0),
                        'rules_used': len(rules), 'history_orders': len(history)}}
