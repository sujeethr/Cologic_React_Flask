"""
Admin › Price Book on contracting v2 (migration 039; docs/contracting_model_v2.md §2 Catalogue). Mounted at /api/v1/admin/catalogue.

GET  /categories                         service categories T / WH / C / TR
PUT  /categories/<code>                  name, has_modes, rank, is_active
GET  /items                              every item, with its add-ons and how many cities price it
POST /items                              new item (code made from its parts when not given)
PUT  /items/<id>                         one or more fields
PUT  /items/<id>/addons                  {addons: [{addon_item_id, is_default}]} replaces the item's add-on list
GET  /rate-card?on=YYYY-MM-DD            one row per item (× vehicle type for add-ons priced by size): rate per city in force on the
                                         date, rates scheduled after it, and the terms (included km / hours / drops, extra rates, note)
PUT  /rate-card/<item>/<city>            {rate, from_date, vehicle_type_id}: dated change. The rate in force is closed the day before
                                         and a new row starts (terms copied); blank rate = no longer offered from the date. A rate that
                                         starts on the date itself is corrected in place.
PUT  /rate-card/<item>/terms             {vehicle_type_id, on, <term>: value}: corrects a term on every row in force on the date

The old price book (bundles, resources, city rates, capacity) is frozen: nothing on a screen reads it since agreements (042) and Trip
Board pricing (043) moved to v2; dropped at the clean-up (docs/schema_map.md, group B).
"""
from datetime import date, timedelta

from flask import Blueprint, request
from flask_jwt_extended import jwt_required

from admin_api import ApiError, _ok, clean, handled, parse, q, rows
from models import db

catalogue_bp = Blueprint('catalogue', __name__)

ITEM_COLS = {'code': 'text', 'name': 'text', 'category_code': 'text', 'kind': 'text', 'trip_type': 'text', 'vehicle_type_id': 'int',
             'temperature': 'text', 'duration': 'text', 'unit': 'text', 'billing_basis': 'text', 'hsn_sac': 'text', 'gst_rate': 'num',
             'rank': 'int', 'is_active': 'bool'}
TERMS = {'floor_rate': 'num', 'included_km': 'num', 'included_hours': 'num', 'included_drops': 'int', 'extra_km_rate': 'num',
         'extra_hour_rate': 'num', 'extra_drop_rate': 'num', 'note': 'text'}
DUR = {'MONTH': 'M', 'WEEK': 'W', 'DAY': 'D', 'TRIP': 'T'}


def _date(v, default=None):
    return parse('date', v, 'date') if v else (default or date.today())


# ---------------------------------------------------------------- categories
@catalogue_bp.route('/categories', methods=['GET'])
@jwt_required()
@handled
def categories():
    return _ok(clean(rows('''SELECT c.*, (SELECT COUNT(*) FROM inventory.items i WHERE i.category_code = c.category_code) AS items
                               FROM inventory.service_categories c ORDER BY c.rank NULLS LAST, c.category_code''')))


@catalogue_bp.route('/categories/<code>', methods=['PUT'])
@jwt_required()
@handled
def update_category(code):
    allowed = {'name': 'text', 'has_modes': 'bool', 'rank': 'int', 'is_active': 'bool'}
    vals = {k: parse(t, v, k) for k, v in (request.get_json() or {}).items() if (t := allowed.get(k))}
    if not vals:
        raise ApiError('nothing to change')
    if 'name' in vals and not vals['name']:
        raise ApiError('name cannot be empty')
    row = q(f"UPDATE inventory.service_categories SET {', '.join(f'{k} = :{k}' for k in vals)} WHERE category_code = :c RETURNING *",
            c=code, **vals).mappings().first() or (_ for _ in ()).throw(ApiError('not found', 404))
    db.session.commit()
    return _ok(clean([dict(row)])[0])


# ---------------------------------------------------------------- items
_ITEMS_SQL = '''
SELECT i.*, vt.name AS vehicle_type_name, c.name AS category_name,
       COALESCE((SELECT json_agg(json_build_object('addon_item_id', a.addon_item_id, 'is_default', a.is_default) ORDER BY ai.rank)
                   FROM inventory.item_addons a JOIN inventory.items ai ON ai.item_id = a.addon_item_id
                  WHERE a.main_item_id = i.item_id), '[]') AS addons,
       (SELECT COUNT(*) FROM inventory.item_addons a WHERE a.addon_item_id = i.item_id) AS used_on,
       (SELECT COUNT(DISTINCT r.city_id) FROM inventory.rate_card r WHERE r.item_id = i.item_id
           AND CURRENT_DATE BETWEEN r.from_date AND COALESCE(r.to_date, '9999-12-31')) AS cities_priced
  FROM inventory.items i
  LEFT JOIN inventory.vehicle_types vt ON vt.vehicle_type_id = i.vehicle_type_id
  LEFT JOIN inventory.service_categories c ON c.category_code = i.category_code
'''


def _item(item_id):
    r = rows(_ITEMS_SQL + ' WHERE i.item_id = :i', i=item_id)
    if not r:
        raise ApiError('item not found', 404)
    return clean(r)[0]


def _check_item(v):
    """The rules the table enforces, said in words before the database refuses."""
    if v.get('kind') == 'addon' and (v.get('trip_type') or v.get('vehicle_type_id')):
        raise ApiError('An add-on has no trip type or vehicle: it goes with main items (and may be priced per vehicle size on the rate card)')
    for f, ok in (('kind', ('main', 'addon')), ('trip_type', ('INTRA', 'INTER')), ('temperature', ('TA', 'TC', 'TF')),
                  ('duration', tuple(DUR)), ('billing_basis', ('fixed', 'per_unit', 'actuals'))):
        if v.get(f) not in (None,) + ok:
            raise ApiError(f'{f.replace("_", " ")} must be one of {", ".join(ok)}')


def _make_code(v):
    """T-INTRA-T-8FT-C style, from the item's parts; an add-on: <category>-<name initials>."""
    cat = v.get('category_code') or 'X'
    if v.get('kind') == 'main' and v.get('trip_type'):
        vt = q('SELECT code FROM inventory.vehicle_types WHERE vehicle_type_id = :v', v=v.get('vehicle_type_id')).scalar() or 'ANY'
        code = f"{cat}-{v['trip_type']}-{DUR.get(v.get('duration'), 'T')}-{vt}" + (f"-{v['temperature'][1]}" if v.get('temperature') else '')
    else:
        words = ''.join(w[0] for w in str(v.get('name') or 'ITEM').upper().split() if w[0].isalnum())[:6]
        code = f'{cat}-{words}' + (f"-{v['temperature'][1]}" if v.get('temperature') else '')
    base, n = code, 1
    while q('SELECT 1 FROM inventory.items WHERE code = :c', c=code).first():
        n += 1
        code = f'{base}-{n}'
    return code


@catalogue_bp.route('/items', methods=['GET'])
@jwt_required()
@handled
def list_items():
    return _ok(clean(rows(_ITEMS_SQL + ''' ORDER BY (SELECT rank FROM inventory.service_categories s WHERE s.category_code = i.category_code),
                                                 i.kind DESC, i.rank NULLS LAST, i.code''')))


@catalogue_bp.route('/items', methods=['POST'])
@jwt_required()
@handled
def create_item():
    v = {k: parse(t, x, k) for k, x in (request.get_json() or {}).items() if (t := ITEM_COLS.get(k))}
    v.setdefault('kind', 'main')
    v.setdefault('billing_basis', 'per_unit')
    for f in ('name', 'category_code', 'unit'):
        if not v.get(f):
            raise ApiError(f'{f.replace("_", " ")} is required')
    _check_item(v)
    v['code'] = (v.get('code') or _make_code(v)).upper()
    if v.get('rank') is None:
        v['rank'] = (q('SELECT MAX(rank) FROM inventory.items WHERE category_code = :c', c=v['category_code']).scalar() or 0) + 1
    iid = q(f"INSERT INTO inventory.items ({', '.join(v)}) VALUES ({', '.join(':' + k for k in v)}) RETURNING item_id", **v).scalar()
    db.session.commit()
    return _ok(_item(iid))


@catalogue_bp.route('/items/<int:item_id>', methods=['PUT'])
@jwt_required()
@handled
def update_item(item_id):
    v = {k: parse(t, x, k) for k, x in (request.get_json() or {}).items() if (t := ITEM_COLS.get(k))}
    if not v:
        raise ApiError('nothing to change')
    for f in ('code', 'name', 'category_code', 'unit', 'kind', 'billing_basis'):
        if f in v and not v[f]:
            raise ApiError(f'{f.replace("_", " ")} cannot be empty')
    cur = rows('SELECT * FROM inventory.items WHERE item_id = :i', i=item_id)
    if not cur:
        raise ApiError('item not found', 404)
    _check_item(dict(cur[0], **v))
    if v.get('kind') == 'main' and cur[0]['kind'] == 'addon' and q(
            'SELECT 1 FROM inventory.item_addons WHERE addon_item_id = :i', i=item_id).first():
        raise ApiError('This add-on is on main items: take it off them first')
    if v.get('code'):
        v['code'] = v['code'].upper()
    q(f"UPDATE inventory.items SET {', '.join(f'{k} = :{k}' for k in v)}, updated_at = now() WHERE item_id = :_i", _i=item_id, **v)
    db.session.commit()
    return _ok(_item(item_id))


@catalogue_bp.route('/items/<int:item_id>/addons', methods=['PUT'])
@jwt_required()
@handled
def set_addons(item_id):
    main = rows('SELECT kind, category_code FROM inventory.items WHERE item_id = :i', i=item_id)
    if not main:
        raise ApiError('item not found', 404)
    if main[0]['kind'] != 'main':
        raise ApiError('Only a main item has add-ons')
    want = {int(a['addon_item_id']): bool(a.get('is_default')) for a in (request.get_json() or {}).get('addons') or []}
    if want:
        bad = rows("SELECT code FROM inventory.items WHERE item_id = ANY(:ids) AND kind <> 'addon'", ids=list(want))
        if bad:
            raise ApiError(f'Not add-ons: {", ".join(b["code"] for b in bad)}')
    q('DELETE FROM inventory.item_addons WHERE main_item_id = :i AND NOT (addon_item_id = ANY(:ids))', i=item_id, ids=list(want) or [0])
    for aid, dflt in want.items():
        q('''INSERT INTO inventory.item_addons (main_item_id, addon_item_id, is_default) VALUES (:m, :a, :d)
             ON CONFLICT (main_item_id, addon_item_id) DO UPDATE SET is_default = EXCLUDED.is_default''', m=item_id, a=aid, d=dflt)
    db.session.commit()
    return _ok(_item(item_id))


# ---------------------------------------------------------------- rate card
@catalogue_bp.route('/rate-card', methods=['GET'])
@jwt_required()
@handled
def rate_card():
    on = _date(request.args.get('on'))
    data = rows('''
        SELECT r.*, i.code, i.name, i.unit, i.kind, i.category_code, i.rank, i.is_active AS item_active, vt.name AS vehicle_type_name
          FROM inventory.rate_card r JOIN inventory.items i USING (item_id)
          LEFT JOIN inventory.vehicle_types vt ON vt.vehicle_type_id = r.vehicle_type_id
         WHERE COALESCE(r.to_date, '9999-12-31') >= :on''', on=on)
    out = {}
    for r in data:
        key = f"{r['item_id']}|{r['vehicle_type_id'] or ''}"
        row = out.setdefault(key, {'key': key, 'item_id': r['item_id'], 'vehicle_type_id': r['vehicle_type_id'], 'code': r['code'],
                                   'name': r['name'], 'unit': r['unit'], 'kind': r['kind'], 'category_code': r['category_code'],
                                   'rank': r['rank'], 'vehicle_type_name': r['vehicle_type_name'], 'item_active': r['item_active'],
                                   'cities': {}})
        cell = row['cities'].setdefault(str(r['city_id']), {'rate': None, 'from_date': None, 'to_date': None, 'scheduled': []})
        if r['from_date'] <= on:
            cell.update(rate=float(r['rate']), from_date=r['from_date'].isoformat(),
                        to_date=r['to_date'].isoformat() if r['to_date'] else None)
            for t in TERMS:                          # terms of a row in force (the same in every city in practice)
                if row.get(t) is None and r[t] is not None:
                    row[t] = float(r[t]) if t != 'note' and t != 'included_drops' else r[t]
        else:
            cell['scheduled'].append({'rate': float(r['rate']), 'from_date': r['from_date'].isoformat()})
    # items without any rate are listed too, so a first price can be entered
    for i in rows('''SELECT i.item_id, i.code, i.name, i.unit, i.kind, i.category_code, i.rank, i.is_active FROM inventory.items i
                      WHERE i.is_active AND NOT EXISTS (SELECT 1 FROM inventory.rate_card r WHERE r.item_id = i.item_id
                                                         AND COALESCE(r.to_date, '9999-12-31') >= :on)''', on=on):
        key = f"{i['item_id']}|"
        out[key] = {'key': key, 'item_id': i['item_id'], 'vehicle_type_id': None, 'code': i['code'], 'name': i['name'], 'unit': i['unit'],
                    'kind': i['kind'], 'category_code': i['category_code'], 'rank': i['rank'], 'vehicle_type_name': None,
                    'item_active': i['is_active'], 'cities': {}}
    cat_rank = {c: n for n, c in enumerate(['T', 'WH', 'C', 'TR'])}
    result = sorted(out.values(), key=lambda x: (cat_rank.get(x['category_code'], 9), x['kind'] != 'main', x['rank'] or 0,
                                                 x['code'], x['vehicle_type_name'] or ''))
    for row in result:
        for c in row['cities'].values():
            c['scheduled'].sort(key=lambda s: s['from_date'])
    return _ok(result, on=on.isoformat())


@catalogue_bp.route('/rate-card/<int:item_id>/<int:city_id>', methods=['PUT'])
@jwt_required()
@handled
def set_rate(item_id, city_id):
    d = request.get_json() or {}
    rate = parse('num', d.get('rate'), 'rate')
    start = _date(d.get('from_date'))
    vt = parse('int', d.get('vehicle_type_id'), 'vehicle type')
    if rate is not None and rate < 0:
        raise ApiError('A rate cannot be negative')
    if not q('SELECT 1 FROM inventory.items WHERE item_id = :i', i=item_id).first():
        raise ApiError('item not found', 404)
    match = 'item_id = :i AND city_id = :c AND vehicle_type_id IS NOT DISTINCT FROM :vt'
    p = {'i': item_id, 'c': city_id, 'vt': vt}
    cur = rows(f"SELECT * FROM inventory.rate_card WHERE {match} AND from_date <= :d AND COALESCE(to_date, '9999-12-31') >= :d",
               d=start, **p)
    later = rows(f'SELECT * FROM inventory.rate_card WHERE {match} AND from_date > :d ORDER BY from_date', d=start, **p)
    if cur and cur[0]['from_date'] == start:            # same start date: a correction
        if rate is None:
            q('DELETE FROM inventory.rate_card WHERE rate_card_id = :r', r=cur[0]['rate_card_id'])
        else:
            q('UPDATE inventory.rate_card SET rate = :rate, updated_at = now() WHERE rate_card_id = :r', rate=rate, r=cur[0]['rate_card_id'])
        db.session.commit()
        return _ok({'corrected': True})
    end = later[0]['from_date'] - timedelta(days=1) if later else None   # a scheduled rate keeps its date
    terms = {t: None for t in TERMS}
    if cur:
        terms = {t: cur[0][t] for t in TERMS}
        q('UPDATE inventory.rate_card SET to_date = :e, updated_at = now() WHERE rate_card_id = :r',
          e=start - timedelta(days=1), r=cur[0]['rate_card_id'])
    else:                                               # first rate in this city: copy the terms another city uses
        other = rows('''SELECT * FROM inventory.rate_card WHERE item_id = :i AND vehicle_type_id IS NOT DISTINCT FROM :vt
                         ORDER BY (CURRENT_DATE BETWEEN from_date AND COALESCE(to_date, '9999-12-31')) DESC, from_date DESC LIMIT 1''',
                     i=item_id, vt=vt)
        if other:
            terms = {t: other[0][t] for t in TERMS}
    if rate is not None:
        q(f'''INSERT INTO inventory.rate_card (item_id, city_id, vehicle_type_id, rate, from_date, to_date, {', '.join(TERMS)})
              VALUES (:i, :c, :vt, :rate, :d, :e, {', '.join(':' + t for t in TERMS)})''',
          rate=rate, d=start, e=end, **p, **terms)
    db.session.commit()
    return _ok({'closed': bool(cur), 'added': rate is not None})


@catalogue_bp.route('/rate-card/<int:item_id>/terms', methods=['PUT'])
@jwt_required()
@handled
def set_terms(item_id):
    d = request.get_json() or {}
    vals = {k: parse(t, v, k) for k, v in d.items() if (t := TERMS.get(k))}
    if not vals:
        raise ApiError('nothing to change')
    on = _date(d.get('on'))
    n = q(f'''UPDATE inventory.rate_card SET {', '.join(f'{k} = :{k}' for k in vals)}, updated_at = now()
               WHERE item_id = :i AND vehicle_type_id IS NOT DISTINCT FROM :vt AND COALESCE(to_date, '9999-12-31') >= :on''',
          i=item_id, vt=parse('int', d.get('vehicle_type_id'), 'vehicle type'), on=on, **vals).rowcount
    if not n:
        raise ApiError('No rate in force or scheduled for this item: enter a rate in a city first')
    db.session.commit()
    return _ok({'rows': n})
