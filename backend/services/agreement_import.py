"""Import the agreement / contract book as on 30 Sep 2026, one brand at a time (Admin › Agmt & Contracts › Import).

Source: the price book form as the user left it (services/october_form.py: the Google sheet + the October bills, read into the
form). For a brand it proposes one CoLo agreement line per form line (tab 6 "Customer agreements"):
  item  (a transport / storage item)  -> a bundle when one has the same components, else a-la-carte (service, duration, vehicle /
                                         measure, temperature, included km / hours)
  addon (under a line: for_agr, or the brand's line for that vehicle in the city) -> an add-on line under it
  base  (consumables, train)          -> not in the price book yet: shown, not imported
with the October evidence (bill lines, and the trips and charges of tab 11: all month and 1–15 Oct) and how it compares with CoLo
(the line already there, its rate on 1 Oct). Apply creates what is missing (headers start 1 Oct 2026, open-ended) and, when asked,
corrects the 1 Oct rate of a line already there. A line with a committed quantity is a contract (C###), else a rate agreement
(A###). Never commits: the caller does (dry run = roll back)."""
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation

from sqlalchemy import text

from models import db
from services import october_form as F

BOOK_DATE = date(2026, 10, 1)      # the book as on 30 Sep: in force on 1 Oct
HALF = '2026-10-15'                 # the first run of transactions (1-15 Oct)
TABLE = {'transport': 'transport', 'warehouse': 'warehouse'}


class ImportError_(Exception):
    pass


def q(sql, **p):
    return db.session.execute(text(sql), p)


def rows(sql, **p):
    return [dict(r._mapping) for r in q(sql, **p)]


def num(v):
    if v in (None, ''):
        return None
    try:
        return Decimal(str(v).replace(',', ''))
    except (InvalidOperation, ValueError):
        return None


def fl(v):
    return None if v is None else float(v)


# ------------------------------------------------------------------ the form's lists, indexed
def _form():
    st = F.state()
    return {
        'st': st,
        'items': {it['key']: dict(it, _list='t_items') for it in st.get('t_items') or []} | {it['key']: dict(it, _list='s_items') for it in st.get('s_items') or []},
        'bases': {b['key']: b for b in st.get('bases') or []},
        'addons': {a['key']: a for a in st.get('addons') or []},
        'wh': {w['key']: w for w in st.get('warehouses') or []},
    }


def _customer(fm, brand_id):
    c = next((c for c in fm['st'].get('customers') or [] if c.get('app_brand_id') == brand_id), None)
    if not c:
        raise ImportError_('This brand is not in the price book form (no customer linked to it).')
    return c


def _warehouse(fm, ci):
    """The Cologic warehouse a form line belongs to: its own, else the city's first (main) one."""
    w = fm['wh'].get(ci.get('warehouse') or '')
    if not w:
        w = next((x for x in fm['wh'].values() if x.get('city') == ci.get('city')), None)
    return w and w.get('app_warehouse_id')


def _lookups():
    return {r['code'] for r in rows('SELECT code FROM inventory.price_lookups WHERE is_active')}


def _bundles(model):
    b = 'transport_bundle' if model == 'transport' else 'warehouse_bundle'
    out = {}
    for r in rows(f"""SELECT b.code, c.component, COALESCE(c.lookup_code, c.resource_code) AS v FROM inventory.{b}s b
                      JOIN inventory.{b}_components c ON c.bundle_id = b.bundle_id WHERE b.is_active"""):
        out.setdefault(r['code'], {})[r['component']] = r['v']
    return out


def _addon_codes(model):
    return {r['code'] for r in rows(f'SELECT code FROM inventory.{model}_addons WHERE is_active')}


def _map_item(fm, it, bundles, lookups):
    """A form item -> (model, columns)."""
    if it['_list'] == 't_items':
        model = 'transport'
        comp = {'service': it.get('service'), 'duration': it.get('mode'), 'resource': it.get('vehicle'), 'temperature': it.get('temp')}
    else:
        model = 'warehouse'
        comp = {'duration': it.get('mode'), 'resource': it.get('base'), 'temperature': it.get('temp')}
    code = next((c for c, cc in bundles[model].items() if cc == comp), None)
    if code:
        return model, {'line_type': 'bundle', 'bundle_code': code}
    cols = {'line_type': 'a-la-carte', 'duration': comp['duration'], 'resource_code': comp['resource'], 'temperature': comp['temperature']}
    if model == 'transport':
        cols['service'] = comp['service']
        for f in ('incl_km', 'incl_hours'):
            if it.get(f) in lookups:
                cols[f] = it[f]
    return model, cols


def _what(fm, ci):
    if ci.get('kind') == 'item':
        it = fm['items'].get(ci.get('item'))
        if not it:
            return ci.get('item') or '?'
        if it['_list'] == 't_items':
            b = fm['bases'].get(it.get('vehicle'), {}).get('name', it.get('vehicle'))
            return f"{b} {it.get('temp')} · {'Intra' if it.get('service') == 'intra' else 'Inter'}-city {'month' if it.get('mode') == 'P1' else 'trip'}"
        b = fm['bases'].get(it.get('base'), {}).get('name', it.get('base'))
        return f"Storage {b} {it.get('temp')} · {it.get('mode')}"
    if ci.get('kind') == 'addon':
        a = fm['addons'].get(ci.get('addon'), {})
        return f"+ {a.get('name', ci.get('addon'))}" + (f" ({ci['for_vehicle']})" if ci.get('for_vehicle') else '')
    return fm['bases'].get(ci.get('base'), {}).get('name', ci.get('base') or '?')


# ------------------------------------------------------------------ October evidence (tab 9 bill lines, tab 11 trips)
def _evidence(fm, ci, cust):
    trips = [t for t in fm['st'].get('trips') or [] if t.get('customer') == cust and t.get('city') == ci.get('city')]
    k = ci.get('kind')
    if k == 'item':
        hit = [t for t in trips if not t.get('parent') and t.get('item') == ci.get('item')]
    elif k == 'addon':
        veh = ci.get('for_vehicle')
        hit = [t for t in trips if t.get('parent') and ci.get('addon') in (t.get('addons') or [])
               and (not veh or fm['bases'].get(t.get('base'), {}).get('name') == veh)]
    else:
        hit = [t for t in trips if t.get('base') == ci.get('base')]
    h1 = [t for t in hit if (t.get('date') or '9999') <= HALF]
    s = lambda ts, f: sum(float(num(t.get(f)) or 0) for t in ts)
    # summary bill lines (tab 9 lines not itemised into trips): a month hire, a storage month, an add-on on it
    bl = [b for b in fm['st'].get('bill_lines') or [] if b.get('customer') == cust and b.get('city') == ci.get('city')
          and not (b.get('source') and b.get('source') != 'difference')]
    if k == 'item':
        bl = [b for b in bl if not b.get('parent') and b.get('item') == ci.get('item')]
    elif k == 'addon':
        bl = [b for b in bl if b.get('parent') and ci.get('addon') in (b.get('addons') or [])
              and (not ci.get('for_vehicle') or fm['bases'].get(b.get('base'), {}).get('name') == ci.get('for_vehicle'))]
    else:
        bl = [b for b in bl if b.get('base') == ci.get('base')]
    return {'trips': len(hit), 'qty': s(hit, 'qty'), 'amount': s(hit, 'total'), 'h1_trips': len(h1), 'h1_amount': s(h1, 'total'),
            'bill_lines': len(bl), 'bill_qty': s(bl, 'qty'), 'bill_amount': s(bl, 'total'),
            'bill_text': '; '.join(filter(None, (b.get('comment') or b.get('service') for b in bl)))[:400]}


# ------------------------------------------------------------------ CoLo as it is
def _colo_lines(brand_id):
    out = []
    for m in ('transport', 'warehouse'):
        extra = ', l.service, l.trip_km, l.from_city, l.to_city' if m == 'transport' else ''
        for r in rows(f"""SELECT l.line_id, l.agreement_no, l.line_no, l.kind, l.line_type, l.bundle_code, l.duration, l.resource_code,
                                 l.temperature, l.addon_code, l.parent_line_id, l.commit_qty, l.rate, l.from_date, l.to_date, l.is_active,
                                 l.note{extra}, a.agreement_id, a.code AS header, a.warehouse_id
                            FROM inventory.{m}_agreement_lines l JOIN inventory.{m}_agreements a ON a.agreement_id = l.agreement_id
                           WHERE a.brand_id = :b ORDER BY l.line_no, l.from_date NULLS FIRST""", b=brand_id):
            r['model'] = m
            out.append(r)
    return out


def _in_force(r, on=BOOK_DATE):
    return (r['from_date'] or date.min) <= on <= (r['to_date'] or date.max)


def _same_item(r, cols):
    if cols['line_type'] == 'bundle':
        return r['line_type'] == 'bundle' and r['bundle_code'] == cols['bundle_code']
    return (r['line_type'] == 'a-la-carte' and r['duration'] == cols['duration'] and r['resource_code'] == cols['resource_code']
            and r['temperature'] == cols['temperature'] and (r.get('service') or None) == (cols.get('service') or None))


def _pick_version(cands):
    """Of the versions of one line number: the one in force on 1 Oct, else the earliest."""
    by_no = defaultdict(list)
    for r in cands:
        by_no[r['line_no']].append(r)
    out = []
    for vs in by_no.values():
        out.append(next((v for v in vs if _in_force(v)), vs[0]))
    return out


# ------------------------------------------------------------------ the proposal
def brands():
    """Form customers linked to a CoLo brand, with what the form has for them and what CoLo has."""
    fm = _form()
    have = {r['brand_id']: r for r in rows("""
        SELECT a.brand_id, count(*) AS lines FROM (
          SELECT a.brand_id FROM inventory.transport_agreement_lines l JOIN inventory.transport_agreements a USING (agreement_id) WHERE l.is_active
          UNION ALL
          SELECT a.brand_id FROM inventory.warehouse_agreement_lines l JOIN inventory.warehouse_agreements a USING (agreement_id) WHERE l.is_active) a
        GROUP BY a.brand_id""")}
    names = {r['brand_id']: r for r in rows('SELECT brand_id, brand_name, customer_code FROM inventory.brands')}
    trips = defaultdict(lambda: [0, 0.0, 0.0])
    for t in fm['st'].get('trips') or []:
        x = trips[t.get('customer')]
        x[0] += 1
        x[1] += float(num(t.get('total')) or 0)
        if (t.get('date') or '9999') <= HALF:
            x[2] += float(num(t.get('total')) or 0)
    lines = defaultdict(int)
    for ci in fm['st'].get('cust_items') or []:
        lines[ci.get('customer')] += 1
    out = []
    for c in fm['st'].get('customers') or []:
        b = c.get('app_brand_id')
        if not b or not lines.get(c['name']):
            continue
        n = names.get(b, {})
        t = trips[c['name']]
        out.append({'brand_id': b, 'brand_name': n.get('brand_name') or c['name'], 'customer_code': n.get('customer_code'),
                    'form_name': c['name'], 'cities': c.get('cities') or [], 'form_lines': lines[c['name']],
                    'oct_trips': t[0], 'oct_amount': round(t[1], 2), 'h1_amount': round(t[2], 2),
                    'colo_lines': (have.get(b) or {}).get('lines', 0)})
    return sorted(out, key=lambda r: r['brand_name'].lower())


def proposal(brand_id):
    fm = _form()
    cust = _customer(fm, brand_id)
    lookups = _lookups()
    bundles = {m: _bundles(m) for m in ('transport', 'warehouse')}
    addon_codes = {m: _addon_codes(m) for m in ('transport', 'warehouse')}
    heads = {(m, r['warehouse_id']): r for m in ('transport', 'warehouse')
             for r in rows(f'SELECT agreement_id, code, warehouse_id FROM inventory.{m}_agreements WHERE brand_id = :b', b=brand_id)}
    whn = {r['warehouse_id']: r['warehouse_name'] for r in rows('SELECT warehouse_id, warehouse_name FROM inventory.warehouses')}
    colo = _colo_lines(brand_id)
    cis = [c for c in fm['st'].get('cust_items') or [] if c.get('customer') == cust['name']]
    out, by_key, used = [], {}, set()

    def item_line_for_vehicle(ci):
        """An add-on without for_agr: the brand's item line in the city for that vehicle."""
        veh = ci.get('for_vehicle')
        for o in cis:
            if o.get('kind') == 'item' and o.get('city') == ci.get('city'):
                it = fm['items'].get(o.get('item')) or {}
                if veh and fm['bases'].get(it.get('vehicle') or it.get('base'), {}).get('name') == veh:
                    return o['key']
        return None

    for ci in sorted(cis, key=lambda c: (c.get('kind') == 'addon', c['key'])):
        p = {'key': ci['key'], 'kind': ci.get('kind'), 'city': ci.get('city'), 'what': _what(fm, ci), 'note': ci.get('note') or '',
             'form_rate': fl(num(ci.get('rate'))), 'form_commit': fl(num(ci.get('commit_qty'))), 'cycle': ci.get('cycle') or 'Monthly',
             'oct_qty': fl(num(ci.get('oct_qty'))), 'oct_amount': fl(num(ci.get('oct_amount')) or num(ci.get('oct_billed'))),
             'evidence': _evidence(fm, ci, cust['name']), 'problem': None, 'parent_key': None, 'model': None, 'cols': None,
             'warehouse_id': _warehouse(fm, ci), 'match': None}
        p['warehouse_name'] = whn.get(p['warehouse_id'])
        if ci.get('kind') == 'item':
            it = fm['items'].get(ci.get('item'))
            if not it:
                p['problem'] = f"item {ci.get('item')} is not in the form's items"
            else:
                p['model'], p['cols'] = _map_item(fm, it, bundles, lookups)
                if p['model'] == 'transport':
                    if ci.get('trip_km'):
                        p['cols']['trip_km'] = fl(num(ci['trip_km']))
                    if ci.get('to_city'):
                        p['cols']['to_city'] = str(ci['to_city']).strip().title()
                        p['cols']['from_city'] = ci.get('city')
        elif ci.get('kind') == 'addon':
            pk = ci.get('for_agr') or item_line_for_vehicle(ci)
            parent = by_key.get(pk)
            if not parent:
                p['problem'] = (f"{fm['addons'].get(ci.get('addon'), {}).get('name', ci.get('addon'))} is not under a line of this brand in "
                                f"{ci.get('city')}" + (' (train: not in the price book yet)' if fm['addons'].get(ci.get('addon'), {}).get('category') == 'TR' else ''))
            elif not parent['model']:
                p['problem'] = 'its line cannot be imported'
            elif ci.get('addon') not in addon_codes[parent['model']]:
                p['problem'] = f"add-on {ci.get('addon')} is not a {parent['model'] if parent['model'] == 'transport' else 'storage'} add-on"
            else:
                p['parent_key'], p['model'], p['warehouse_id'], p['warehouse_name'] = pk, parent['model'], parent['warehouse_id'], parent['warehouse_name']
                p['cols'] = {'line_type': 'addon', 'addon_code': ci.get('addon')}
        else:
            p['problem'] = f"{p['what']}: not in the price book yet (no item for it)"
        if p['model'] and not p['warehouse_id']:
            p['problem'], p['model'] = f"no Cologic warehouse for {ci.get('city')}", None
        if p['model']:
            h = heads.get((p['model'], p['warehouse_id']))
            p['header'] = h and h['code']
            # the CoLo line for it: same header, same item (add-ons: same add-on under the matched parent line)
            cands = [r for r in colo if r['model'] == p['model'] and h and r['agreement_id'] == h['agreement_id'] and r['line_no'] not in used]
            if p['cols']['line_type'] == 'addon':
                par = by_key[p['parent_key']]['match']
                pl = {r['line_id'] for r in colo if par and r['model'] == p['model'] and r['line_no'] == par['line_no']}
                cands = [r for r in cands if r['line_type'] == 'addon' and r['addon_code'] == p['cols']['addon_code'] and r['parent_line_id'] in pl]
            else:
                cands = [r for r in cands if _same_item(r, p['cols'])]
            m = _pick_version(cands)
            if m:
                m = m[0]
                used.add(m['line_no'])
                vs = [r for r in colo if r['model'] == p['model'] and r['line_no'] == m['line_no']]
                p['match'] = {'line_id': m['line_id'], 'line_no': m['line_no'], 'agreement_no': m['agreement_no'], 'kind': m['kind'],
                              'rate_1oct': fl(m['rate']) if _in_force(m) else None, 'commit': fl(m['commit_qty']),
                              'versions': [{'agreement_no': v['agreement_no'], 'rate': fl(v['rate']), 'from': v['from_date'] and v['from_date'].isoformat(),
                                            'to': v['to_date'] and v['to_date'].isoformat()} for v in vs]}
        p['status'] = ('cannot' if p['problem'] else 'new' if not p['match']
                       else 'same' if p['match']['rate_1oct'] is not None and p['form_rate'] is not None and abs(p['match']['rate_1oct'] - p['form_rate']) < 0.005
                       else 'differs')
        # what to import: CoLo's 1 Oct rate when there is one (the book as on 30 Sep), else the form's
        p['rate'] = p['match']['rate_1oct'] if p['match'] and p['match']['rate_1oct'] is not None else p['form_rate']
        by_key[ci['key']] = p
        out.append(p)
    only = [{'model': r['model'], 'line_id': r['line_id'], 'agreement_no': r['agreement_no'], 'header': r['header'], 'rate': fl(r['rate']),
             'line_type': r['line_type'], 'what': r['bundle_code'] or r['addon_code'] or ' '.join(x for x in (r.get('service'), r['duration'], r['resource_code'], r['temperature']) if x)}
            for r in _pick_version([r for r in colo if r['line_no'] not in used])]
    return {'brand_id': brand_id, 'form_name': cust['name'], 'lines': out, 'only_in_colo': only, 'book_date': BOOK_DATE.isoformat()}


# ------------------------------------------------------------------ apply
def _billed(model, line_id):
    t = 'transport_txn' if model == 'transport' else 'storage_txn'
    return rows(f"""SELECT 1 FROM inventory.{t}_lines l JOIN inventory.{t}s h ON h.txn_id = l.txn_id
                    WHERE l.agreement_line_id = :i AND h.status = 'completed' LIMIT 1""", i=line_id)


def _next_code(prefix, width=1, col='agreement_no', table='agreement_lines'):
    best = 0
    for t in ('transport', 'warehouse'):
        for (c,) in q(f"SELECT {col} FROM inventory.{t}_{table} WHERE {col} ~ :rx", rx=f'^{prefix}[0-9]+$'):
            best = max(best, int(c[len(prefix):]))
    return f'{prefix}{best + 1:0{width}d}'


def _next_line_code(letter):
    """The next number of the one series shared by C and A and both models."""
    n = max(q(f'SELECT COALESCE(MAX(line_no), 0) FROM inventory.{t}_agreement_lines').scalar() for t in ('transport', 'warehouse'))
    return f'{letter}{n + 1}'


def apply(brand_id, picks, user=None):
    """picks: [{key, rate, commit_qty, note, update_rate}] for the lines to import (others are left out). New lines are created
    (header made if missing: 1 Oct 2026, open-ended); update_rate on a line already in CoLo corrects its 1 Oct version's rate
    (refused when it has completed transactions). Returns the report; does not commit."""
    prop = proposal(brand_id)
    by = {p['key']: p for p in prop['lines']}
    want = {x['key']: x for x in picks if x.get('key') in by}
    report, made = [], {}
    for k in want:
        p = by[k]
        if p['status'] == 'cannot':
            raise ImportError_(f"{k} ({p['what']}) cannot be imported: {p['problem']}")
        if p['parent_key'] and not by[p['parent_key']]['match'] and p['parent_key'] not in want:
            raise ImportError_(f"{k} ({p['what']}) goes under {p['parent_key']}: import that line too")
    order = sorted(want, key=lambda k: by[k]['cols']['line_type'] == 'addon')
    for k in order:
        p, x = by[k], want[k]
        m = p['model']
        rate = num(x.get('rate')) if x.get('rate') not in (None, '') else num(p['rate'])
        if p['match']:
            made[k] = (p['match']['line_id'], p['match']['kind'])
            if x.get('update_rate') and rate is not None and p['match']['rate_1oct'] is not None and rate != num(p['match']['rate_1oct']):
                v = next((r for r in rows(f'SELECT * FROM inventory.{m}_agreement_lines WHERE line_no = :n', n=p['match']['line_no']) if _in_force(r)), None)
                if not v:
                    raise ImportError_(f"{p['match']['agreement_no']}: no version in force on 1 Oct to correct")
                if _billed(m, v['line_id']):
                    raise ImportError_(f"{v['agreement_no']}: already billed, change it with a new version instead")
                q(f'UPDATE inventory.{m}_agreement_lines SET rate = :r, updated_at = now() WHERE line_id = :i', r=rate, i=v['line_id'])
                report.append({'key': k, 'action': 'rate corrected', 'agreement_no': v['agreement_no'], 'from': fl(v['rate']), 'to': fl(rate)})
            else:
                report.append({'key': k, 'action': 'already in CoLo', 'agreement_no': p['match']['agreement_no']})
            continue
        h = rows(f'SELECT agreement_id, code FROM inventory.{m}_agreements WHERE brand_id = :b AND warehouse_id = :w ORDER BY agreement_id LIMIT 1',
                 b=brand_id, w=p['warehouse_id'])
        if h:
            aid, hcode = h[0]['agreement_id'], h[0]['code']
        else:
            pre = 'TH' if m == 'transport' else 'ST'
            hcode = _next_code(pre, 3, 'code', 'agreements')
            aid = q(f"INSERT INTO inventory.{m}_agreements (code, brand_id, warehouse_id, start_date) VALUES (:c, :b, :w, :s) RETURNING agreement_id",
                    c=hcode, b=brand_id, w=p['warehouse_id'], s=BOOK_DATE).scalar()
            report.append({'key': k, 'action': 'header created', 'header': hcode, 'warehouse': p['warehouse_name']})
        vals = dict(p['cols'])
        if vals['line_type'] == 'addon':
            pid, pkind = made[p['parent_key']]
            vals['parent_line_id'], vals['kind'] = pid, pkind
            commit = num(x.get('commit_qty')) if x.get('commit_qty') not in (None, '') else None
        else:
            commit = num(x.get('commit_qty')) if x.get('commit_qty') not in (None, '') else None
            vals['kind'] = 'contract' if (commit or 0) > 0 else 'rate'
        vals.update(agreement_id=aid, rate=rate, commit_qty=commit if (commit or 0) > 0 else None, billing_cycle=p['cycle'],
                    note=(x.get('note') if x.get('note') is not None else p['note']) or None,
                    agreement_no=_next_line_code('C' if vals['kind'] == 'contract' else 'A'))
        if m == 'warehouse':
            for c in ('service', 'trip_km', 'from_city', 'to_city', 'incl_km', 'incl_hours'):
                vals.pop(c, None)
        cols = list(vals)
        lid = q(f"INSERT INTO inventory.{m}_agreement_lines ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)}) RETURNING line_id",
                **vals).scalar()
        made[k] = (lid, vals['kind'])
        report.append({'key': k, 'action': 'line created', 'agreement_no': vals['agreement_no'], 'header': hcode, 'what': p['what'],
                       'rate': fl(rate), 'commit_qty': fl(vals['commit_qty'])})
    return {'report': report, 'created': sum(1 for r in report if r['action'] == 'line created'),
            'corrected': sum(1 for r in report if r['action'] == 'rate corrected')}
