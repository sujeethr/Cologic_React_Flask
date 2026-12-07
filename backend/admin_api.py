"""Admin › Price Book API: the CoLo screens that replace the one-time price book form (docs/price_book_schema.md §4 B).

The CoLo DB is the source of truth for these tables (migrations 006–021). Generic list / create / update for the simple
master tables (registry below), plus the special cases:
  bundles      create only (fixed once created; code from the components), deactivate
  city rates   one row per rate code with an amount per city; dated: a new amount from a date closes the current row
  capacity     booked storage per warehouse × measure × temperature, dated like city rates
  agreements   headers (customer × warehouse) and lines (bundle / a-la-carte / add-on under its contract), numbered C / A
New ids: next after the table's highest (no more Total Sync). New codes: next free code of the shared series (B## resources,
A## add-ons, R## rates, K## capacity, C### / A### agreements, C## customers).
"""
import re
from datetime import date, datetime, timedelta

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from models import db

admin_bp = Blueprint('admin', __name__)


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message, self.status = message, status


def _ok(data=None, **extra):
    return jsonify({'isSuccess': True, 'data': data, **extra})


def _fail(e):
    db.session.rollback()
    if isinstance(e, ApiError):
        return jsonify({'isSuccess': False, 'message': e.message}), e.status
    if isinstance(e, IntegrityError):
        msg = str(e.orig).split('\n')[0]
        if 'overlap' in msg or 'exclusion' in msg or 'conflicting key' in msg:
            msg = 'These dates overlap an existing entry. Close or change that entry first.'
        elif 'unique' in msg or 'duplicate key' in msg:
            msg = 'Already exists: ' + (str(e.orig).split('DETAIL:')[-1].strip() if 'DETAIL:' in str(e.orig) else msg)
        elif 'foreign key' in msg:
            msg = 'Still used elsewhere, or refers to something that does not exist: ' + msg
        return jsonify({'isSuccess': False, 'message': msg}), 400
    return jsonify({'isSuccess': False, 'message': str(e)}), 500


def handled(fn):
    def wrapper(*a, **k):
        try:
            return fn(*a, **k)
        except Exception as e:  # noqa: BLE001
            return _fail(e)
    wrapper.__name__ = fn.__name__
    return wrapper


def q(sql, **p):
    return db.session.execute(text(sql), p)


def rows(sql, **p):
    return [dict(r._mapping) for r in q(sql, **p)]


def jsonable(v):
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    if hasattr(v, 'is_finite'):          # Decimal
        return float(v)
    return v


def clean(rs):
    return [{k: jsonable(v) for k, v in r.items() if k not in ('created_at', 'updated_at')} for r in rs]


def parse(kind, v, field):
    if v is None or (isinstance(v, str) and v.strip() == '' and kind != 'bool'):
        return None
    try:
        if kind == 'text':
            return str(v).strip()
        if kind == 'int':
            return int(v)
        if kind == 'num':
            return float(str(v).replace(',', ''))
        if kind == 'bool':
            return bool(v) and v not in ('false', '0')
        if kind == 'date':
            return datetime.strptime(str(v)[:10], '%Y-%m-%d').date()
        if kind == 'list':
            items = v if isinstance(v, list) else re.split(r'[,\n]', str(v))
            items = [str(x).strip() for x in items if str(x).strip()]
            return items or None
    except ValueError:
        raise ApiError(f'{field}: "{v}" is not a valid {kind}')
    raise ApiError(f'unknown type {kind}')


def next_code(prefix, sources, width=2):
    """Next free code PREFIX## over every (table, column) in sources (series shared by transport and warehouse)."""
    best = 0
    for table, col in sources:
        for (c,) in q(f'SELECT {col} FROM {table} WHERE {col} ~ :rx', rx=f'^{prefix}[0-9]+$'):
            best = max(best, int(c[len(prefix):]))
    return f'{prefix}{best + 1:0{width}d}'


def next_id(table, pk):
    return q(f'SELECT COALESCE(MAX({pk}), 0) + 1 FROM {table}').scalar()


RESOURCE_CODES = [('inventory.transport_resources', 'code'), ('inventory.warehouse_resources', 'code')]
ADDON_CODES = [('inventory.transport_addons', 'code'), ('inventory.warehouse_addons', 'code')]
RATE_CODES = [('inventory.transport_city_rates', 'rate_code'), ('inventory.warehouse_city_rates', 'rate_code')]
LINE_CODES = [('inventory.transport_agreement_lines', 'agreement_no'), ('inventory.warehouse_agreement_lines', 'agreement_no')]
LOOKUP_PREFIX = {'duration': 'P', 'included_km': 'KM', 'included_hours': 'HR'}

# ---------------------------------------------------------------- registry of the simple tables
# cols: editable columns and their types; create: extra columns allowed only when the row is created; code: how a new
# row's code is made (callable(data) -> code) ; id: 'max' = the pk is max + 1 (live-shaped tables without a sequence)
COMMON_RES = {'name': 'text', 'counted_in': 'text', 'uses_temperature': 'bool', 'durations': 'list', 'rank': 'int',
              'note': 'text', 'is_active': 'bool'}
COMMON_ADDON = {'name': 'text', 'unit': 'text', 'pricing_type': 'text', 'own_line': 'bool', 'needs_contract': 'bool',
                'only_duration': 'text', 'is_common': 'bool', 'note': 'text', 'is_active': 'bool'}


def _lookup_code(d):
    kind, name = d.get('kind'), str(d.get('name') or '').strip()
    if d.get('code'):
        return str(d['code']).strip()
    if kind in LOOKUP_PREFIX:
        return next_code(LOOKUP_PREFIX[kind], [('inventory.price_lookups', 'code')])
    if kind == 'temperature':
        return 'T' + (name[:1].upper() or 'X')
    if kind == 'service':
        return re.sub(r'[^a-z]', '', name.lower().split('-')[0].split()[0] if name else '') or 'service'
    raise ApiError('kind is required')


def _addon_code(d):
    """A common add-on keeps its code in both models (A07 inward …): reuse the other model's code for the same name."""
    name = str(d.get('name') or '').strip().lower()
    for t, _c in ADDON_CODES:
        hit = q(f'SELECT code FROM {t} WHERE lower(name) = :n AND is_common', n=name).scalar()
        if hit and d.get('is_common'):
            return hit
    return next_code('A', ADDON_CODES)


_WH_LIST = '''SELECT w.*, c.city_name, b.brand_name, b.customer_code, b.active AS brand_active,
        (SELECT COUNT(*) FROM inventory.primaryorders p WHERE p.origin_wh_id = w.warehouse_id) AS primary_orders,
        (SELECT MAX(p.primary_order_booking_date)::date FROM inventory.primaryorders p WHERE p.origin_wh_id = w.warehouse_id) AS last_primary,
        (SELECT COUNT(*) FROM inventory.inventories i WHERE i.warehouse_id = w.warehouse_id) AS stock_rows,
        (SELECT COUNT(*) FROM inventory.warehouseorders o WHERE w.warehouse_id IN (o.origin_wh_id, o.destination_wh_id)) AS warehouse_orders
      FROM inventory.warehouses w
      LEFT JOIN inventory.cities c ON c.city_id = w.warehouse_parent_city_id
      LEFT JOIN inventory.brands b ON b.brand_id = w.brand_id
     WHERE w.wh_type = '{kind}' '''

TABLES = {
    'cities': {'table': 'inventory.cities', 'pk': 'city_id', 'id': 'max', 'order': 'city_id', 'required': ['city_name'],
               'cols': {'city_name': 'text', 'state': 'text', 'country': 'text', 'is_active': 'bool'},
               'defaults': {'country': 'India', 'is_active': True, 'colo_created': True}},
    'warehouses': {'table': 'inventory.warehouses', 'pk': 'warehouse_id', 'id': 'max', 'order': 'warehouse_parent_city_id, warehouse_id',
                   'where': "wh_type = 'own'", 'defaults': {'wh_type': 'own', 'colo_created': True}, 'required': ['warehouse_name', 'warehouse_parent_city_id'],
                   'cols': {'warehouse_name': 'text', 'warehouse_parent_city_id': 'int', 'latitude': 'num', 'longitude': 'num'}},
    # Distribution – Warehouses: customers' warehouses and vehicle stock locations. Rows from live: only the local columns
    # (address, coordinates, active) can change; name / customer / city come from live (a change would be overwritten).
    'partner_warehouses': {'table': 'inventory.warehouses', 'pk': 'warehouse_id', 'id': 'max', 'order': 'b.brand_name, w.warehouse_parent_city_id',
                           'where': "wh_type = 'partner'", 'list_sql': _WH_LIST.format(kind='partner'),
                           'defaults': {'wh_type': 'partner', 'colo_created': True, 'active': True},
                           'required': ['warehouse_name', 'brand_id', 'warehouse_parent_city_id'],
                           'live_locked': ['warehouse_name', 'brand_id', 'warehouse_parent_city_id', 'active'],   # live: active = used (ETL05)
                           'cols': {'warehouse_name': 'text', 'brand_id': 'int', 'warehouse_parent_city_id': 'int', 'address': 'text',
                                    'latitude': 'num', 'longitude': 'num', 'active': 'bool'}},
    'vehicle_warehouses': {'table': 'inventory.warehouses', 'pk': 'warehouse_id', 'id': 'max', 'order': 'w.warehouse_parent_city_id, w.warehouse_name',
                           'where': "wh_type = 'vehicle'", 'list_sql': _WH_LIST.format(kind='vehicle'),
                           'defaults': {'wh_type': 'vehicle', 'colo_created': True, 'active': True},
                           'required': ['warehouse_name', 'warehouse_parent_city_id'],
                           'live_locked': ['warehouse_name', 'warehouse_parent_city_id'],
                           'cols': {'warehouse_name': 'text', 'warehouse_parent_city_id': 'int', 'active': 'bool'}},
    'customers': {'table': 'inventory.brands', 'pk': 'brand_id', 'id': 'max', 'order': 'customer_code NULLS LAST, brand_name',
                  'required': ['brand_name'], 'defaults': {'active': True, 'colo_created': True},
                  'code': ('customer_code', lambda d: next_code('C', [('inventory.brands', 'customer_code')])),
                  'cols': {'customer_code': 'text', 'brand_name': 'text', 'legal_entity': 'text', 'gstno': 'text', 'billing_gstin': 'text',
                           'billing_accounts': 'list', 'address': 'text', 'fssai_no': 'text', 'active': 'bool'}},
    'categories': {'table': 'inventory.servicecategories', 'pk': 'service_cat_id', 'id': 'max', 'order': 'code NULLS LAST, service_cat_id',
                   'required': ['service_cat_name', 'code'], 'defaults': {'is_active': True},
                   'cols': {'code': 'text', 'service_cat_name': 'text', 'description': 'text', 'is_active': 'bool'}},
    'lookups': {'table': 'inventory.price_lookups', 'pk': 'lookup_id', 'order': 'kind, rank NULLS LAST, value NULLS FIRST, code',
                'required': ['kind', 'name'], 'create': {'kind': 'text'}, 'code': ('code', _lookup_code),
                'cols': {'name': 'text', 'value': 'num', 'per': 'text', 'applies_to': 'list', 'needs_contract': 'bool', 'rank': 'int',
                         'note': 'text', 'is_active': 'bool'}},
    'transport_resources': {'table': 'inventory.transport_resources', 'pk': 'resource_id', 'order': 'rank NULLS LAST, code', 'required': ['name'],
                            'code': ('code', lambda d: next_code('B', RESOURCE_CODES)),
                            'cols': dict(COMMON_RES, payload_kg='num', inside='text', per_km='num', per_hour='num')},
    'warehouse_resources': {'table': 'inventory.warehouse_resources', 'pk': 'resource_id', 'order': 'rank NULLS LAST, code', 'required': ['name'],
                            'code': ('code', lambda d: next_code('B', RESOURCE_CODES)), 'cols': dict(COMMON_RES, per_cft='num')},
    'transport_addons': {'table': 'inventory.transport_addons', 'pk': 'addon_id', 'order': 'code', 'required': ['name'],
                         'code': ('code', _addon_code), 'cols': COMMON_ADDON, 'defaults': {'pricing_type': 'rate'}},
    'warehouse_addons': {'table': 'inventory.warehouse_addons', 'pk': 'addon_id', 'order': 'code', 'required': ['name'],
                         'code': ('code', _addon_code), 'cols': COMMON_ADDON, 'defaults': {'pricing_type': 'rate'}},
    'service_terms': {'table': 'inventory.service_terms', 'pk': 'service_term_id', 'order': 'service DESC, duration',
                      'required': ['service', 'duration'], 'create': {'service': 'text', 'duration': 'text'},
                      'cols': {'incl_km': 'text', 'incl_hours': 'text', 'note': 'text', 'is_active': 'bool'}},

}


@admin_bp.route('/t/<name>', methods=['GET'])
@jwt_required()
@handled
def list_table(name):
    t = TABLES.get(name) or (_ for _ in ()).throw(ApiError('unknown table', 404))
    if t.get('list_sql'):
        return _ok(clean(rows(f"{t['list_sql']} ORDER BY {t['order']}")))
    where = f"WHERE {t['where']}" if t.get('where') else ''
    return _ok(clean(rows(f"SELECT * FROM {t['table']} {where} ORDER BY {t['order']}")))


def _values(t, data, creating):
    allowed = dict(t['cols'], **(t.get('create', {}) if creating else {}))
    out = {}
    for k, v in data.items():
        if k in allowed:
            out[k] = parse(allowed[k], v, k)
    if 'registration' in out and out['registration']:
        out['registration'] = re.sub(r'[\s\-.]', '', out['registration']).upper()
    return out


@admin_bp.route('/t/<name>', methods=['POST'])
@jwt_required()
@handled
def create_row(name):
    t = TABLES.get(name) or (_ for _ in ()).throw(ApiError('unknown table', 404))
    data = request.get_json() or {}
    vals = dict(t.get('defaults', {}), **_values(t, data, True))
    if 'code' in t:
        col, make = t['code']
        if not vals.get(col):
            vals[col] = make(data)
    for f in t['required']:
        if vals.get(f) in (None, ''):
            raise ApiError(f'{f.replace("_", " ")} is required')
    if t.get('id') == 'max':
        vals[t['pk']] = next_id(t['table'], t['pk'])
    cols = list(vals)
    row = q(f"INSERT INTO {t['table']} ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)}) RETURNING *", **vals).mappings().first()
    db.session.commit()
    return _ok(clean([dict(row)])[0])


@admin_bp.route('/t/<name>/<int:pk>', methods=['PUT'])
@jwt_required()
@handled
def update_row(name, pk):
    t = TABLES.get(name) or (_ for _ in ()).throw(ApiError('unknown table', 404))
    vals = _values(t, request.get_json() or {}, False)
    for f in t['required']:
        if f in vals and vals[f] in (None, ''):
            raise ApiError(f'{f.replace("_", " ")} cannot be empty')
    if not vals:
        raise ApiError('nothing to change')
    if t.get('where') and not q(f"SELECT 1 FROM {t['table']} WHERE {t['pk']} = :pk AND {t['where']}", pk=pk).first():
        raise ApiError('not found', 404)
    locked = [c for c in t.get('live_locked', []) if c in vals]
    if locked and not q(f"SELECT colo_created FROM {t['table']} WHERE {t['pk']} = :pk", pk=pk).scalar():
        if locked == ['active']:
            raise ApiError('Active follows use for warehouses from live: it turns on with the first pickup (sync rule ETL05)')
        raise ApiError(f'{", ".join(c.replace("_", " ") for c in locked if c != "active")} comes from live (a change would be overwritten by the next sync)')
    stamp = ', updated_at = now()' if t['table'] not in ('inventory.cities', 'inventory.warehouses', 'inventory.brands', 'inventory.servicecategories') else ''
    sets = ', '.join(f'{c} = :{c}' for c in vals)
    row = q(f"UPDATE {t['table']} SET {sets}{stamp} WHERE {t['pk']} = :_pk RETURNING *", _pk=pk, **vals).mappings().first()
    if not row:
        raise ApiError('not found', 404)
    db.session.commit()
    return _ok(clean([dict(row)])[0])


# ---------------------------------------------------------------- options shared by every screen
@admin_bp.route('/options', methods=['GET'])
@jwt_required()
@handled
def options():
    return _ok({
        'cities': clean(rows('SELECT city_id, city_name FROM inventory.cities WHERE is_active ORDER BY city_id')),
        'warehouses': clean(rows("SELECT w.warehouse_id, w.warehouse_name, w.warehouse_parent_city_id AS city_id, c.city_name "
                                 "FROM inventory.warehouses w LEFT JOIN inventory.cities c ON c.city_id = w.warehouse_parent_city_id "
                                 "WHERE w.wh_type = 'own' AND w.active ORDER BY w.warehouse_parent_city_id, w.warehouse_id")),
        'customers': clean(rows('SELECT brand_id, brand_name, customer_code FROM inventory.brands WHERE customer_code IS NOT NULL '
                                'ORDER BY brand_name')),
        'brands': clean(rows('SELECT brand_id, brand_name, customer_code FROM inventory.brands ORDER BY brand_name')),
        'lookups': clean(rows('SELECT kind, code, name, value, per, applies_to, is_active, rank FROM inventory.price_lookups '
                              'ORDER BY kind, rank NULLS LAST, value NULLS FIRST, code')),
        'transport_resources': clean(rows('SELECT code, name, per_km, per_hour, is_active FROM inventory.transport_resources ORDER BY rank NULLS LAST, code')),
        'warehouse_resources': clean(rows('SELECT code, name, counted_in, is_active FROM inventory.warehouse_resources ORDER BY rank NULLS LAST, code')),
        'transport_addons': clean(rows('SELECT code, name, unit, is_active FROM inventory.transport_addons ORDER BY code')),
        'warehouse_addons': clean(rows('SELECT code, name, unit, is_active FROM inventory.warehouse_addons ORDER BY code')),
        'transport_bundles': clean(rows('SELECT code, name, is_active FROM inventory.transport_bundles ORDER BY code')),
        'warehouse_bundles': clean(rows('SELECT code, name, is_active FROM inventory.warehouse_bundles ORDER BY code')),
    })


# ---------------------------------------------------------------- bundles (create only)
MODELS = ('transport', 'warehouse')


def _model(m):
    if m not in MODELS:
        raise ApiError('unknown model', 404)
    return m


@admin_bp.route('/bundles/<model>', methods=['GET'])
@jwt_required()
@handled
def list_bundles(model):
    m = _model(model)
    bs = clean(rows(f'SELECT * FROM inventory.{m}_bundles ORDER BY is_active DESC, code'))
    comps = rows(f'SELECT bundle_id, component, COALESCE(lookup_code, resource_code) AS code FROM inventory.{m}_bundle_components')
    used = dict(q(f'SELECT bundle_code, count(*) FROM inventory.{m}_agreement_lines WHERE is_active AND bundle_code IS NOT NULL GROUP BY 1').all())
    for b in bs:
        b['components'] = {c['component']: c['code'] for c in comps if c['bundle_id'] == b['bundle_id']}
        b['agreements'] = used.get(b['code'], 0)
    return _ok(bs)


def _short_vehicle(name):
    if 'ace' in name.lower():
        return 'Ace'
    m = re.match(r'\s*(\d+)', name)
    return m.group(1) if m else re.sub(r'\W', '', name)[:5]


@admin_bp.route('/bundles/<model>', methods=['POST'])
@jwt_required()
@handled
def create_bundle(model):
    m = _model(model)
    d = request.get_json() or {}
    lk = {r['code']: r for r in rows('SELECT code, kind, name FROM inventory.price_lookups WHERE is_active')}
    need = ['service', 'duration', 'resource', 'temperature'] if m == 'transport' else ['duration', 'resource', 'temperature']
    for f in need:
        if not d.get(f):
            raise ApiError(f'pick the {f}')
    for f in need:
        if f != 'resource' and (d[f] not in lk or lk[d[f]]['kind'] != f):
            raise ApiError(f'unknown {f} {d[f]}')
    res = q(f'SELECT name FROM inventory.{m}_resources WHERE code = :c AND is_active', c=d['resource']).scalar()
    if not res:
        raise ApiError(f"unknown resource {d['resource']}")
    dur, temp = lk[d['duration']]['name'], lk[d['temperature']]['name']
    if m == 'transport':
        svc = lk[d['service']]['name']
        code = f"{svc.split('-')[0]}-{dur[0]}-{_short_vehicle(res)}-{temp[0]}"
        name = f"{res} {temp} · {svc} {dur.lower()}"
    else:
        code = f"WH-{dur[0]}-{re.sub(r'[^A-Za-z]', '', res)}-{temp[0]}"
        name = f'{res} · {temp} · {dur}'
    # the same components under another code = already exists
    existing = rows(f'SELECT b.code, array_agg(c.component || \'=\' || COALESCE(c.lookup_code, c.resource_code) ORDER BY c.component) AS comps '
                    f'FROM inventory.{m}_bundles b JOIN inventory.{m}_bundle_components c USING (bundle_id) GROUP BY b.code')
    want = sorted(f'{f}={d[f]}' for f in need)
    for e in existing:
        if sorted(e['comps']) == want or e['code'] == code:
            raise ApiError(f"Already exists: {e['code']}")
    bid = q(f'INSERT INTO inventory.{m}_bundles (code, name, note) VALUES (:c, :n, :note) RETURNING bundle_id',
            c=code, n=name, note=(d.get('note') or None)).scalar()
    for f in need:
        q(f'INSERT INTO inventory.{m}_bundle_components (bundle_id, component, lookup_code, resource_code) VALUES (:b, :f, :l, :r)',
          b=bid, f=f, l=None if f == 'resource' else d[f], r=d[f] if f == 'resource' else None)
    db.session.commit()
    return _ok({'code': code, 'name': name})


@admin_bp.route('/bundles/<model>/<int:bundle_id>', methods=['PUT'])
@jwt_required()
@handled
def update_bundle(model, bundle_id):
    """Only the note and active flag: a bundle's components are fixed once created."""
    m = _model(model)
    d = request.get_json() or {}
    sets, p = [], {'id': bundle_id}
    if 'note' in d:
        sets.append('note = :note'); p['note'] = d['note'] or None
    if 'is_active' in d:
        sets.append('is_active = :a'); p['a'] = bool(d['is_active'])
    if not sets:
        raise ApiError('only the note and active flag can change')
    q(f"UPDATE inventory.{m}_bundles SET {', '.join(sets)}, updated_at = now() WHERE bundle_id = :id", **p)
    db.session.commit()
    return _ok()


# ---------------------------------------------------------------- city rates (dated, per city)
def _current(alias=''):
    a = alias + '.' if alias else ''
    return f'{a}from_date <= :today AND ({a}to_date IS NULL OR {a}to_date >= :today)'


RATE_ATTRS = {'transport': ['service', 'duration', 'resource_code', 'temperature', 'addon_code', 'unit', 'rate_basis',
                            'extra_km_rate', 'extra_hour_rate', 'note'],
              'warehouse': ['duration', 'resource_code', 'temperature', 'addon_code', 'unit', 'note']}


@admin_bp.route('/city-rates/<model>', methods=['GET'])
@jwt_required()
@handled
def list_rates(model):
    """One row per rate code: its description (from the newest row) and per city the current amount and any scheduled change."""
    m = _model(model)
    today = parse('date', request.args.get('on'), 'on') or date.today()
    all_rows = clean(rows(f'SELECT * FROM inventory.{m}_city_rates ORDER BY rate_code, from_date'))
    out = {}
    for r in all_rows:
        o = out.setdefault(r['rate_code'], {'rate_code': r['rate_code'], 'cities': {}, 'history': 0})
        for a in RATE_ATTRS[m]:
            o[a] = r[a]
        fd = date.fromisoformat(r['from_date']); td = date.fromisoformat(r['to_date']) if r['to_date'] else None
        cell = o['cities'].setdefault(str(r['city_id']), {})
        o['history'] += 1
        if fd <= today and (td is None or td >= today):
            cell.update(amount=r['amount'], from_date=r['from_date'], to_date=r['to_date'], id=r['city_rate_id'])
        elif fd > today:
            cell.setdefault('scheduled', []).append({'amount': r['amount'], 'from_date': r['from_date']})
    return _ok(sorted(out.values(), key=lambda o: (o['addon_code'] is not None, o['rate_code'])))


@admin_bp.route('/city-rates/<model>/<rate_code>/<int:city_id>', methods=['PUT'])
@jwt_required()
@handled
def set_rate(model, rate_code, city_id):
    """Set the amount in a city from a date (default today). The row current then is closed the day before, unless it starts
    that same day (then it is changed in place). An empty amount = no longer offered in that city from that date."""
    m = _model(model)
    d = request.get_json() or {}
    amount = parse('num', d.get('amount'), 'amount')
    on = parse('date', d.get('from_date'), 'from date') or date.today()
    t = f'inventory.{m}_city_rates'
    tmpl = rows(f'SELECT * FROM {t} WHERE rate_code = :c ORDER BY from_date DESC, city_rate_id DESC LIMIT 1', c=rate_code)
    if not tmpl:
        raise ApiError('unknown rate', 404)
    cur = rows(f'SELECT * FROM {t} WHERE rate_code = :c AND city_id = :city AND {_current()}', c=rate_code, city=city_id, today=on)
    later = q(f'SELECT min(from_date) FROM {t} WHERE rate_code = :c AND city_id = :city AND from_date > :d', c=rate_code, city=city_id, d=on).scalar()
    if cur and cur[0]['from_date'] == on:
        if amount is None:
            q(f'DELETE FROM {t} WHERE city_rate_id = :id', id=cur[0]['city_rate_id'])
        else:
            q(f'UPDATE {t} SET amount = :a, updated_at = now() WHERE city_rate_id = :id', a=amount, id=cur[0]['city_rate_id'])
    else:
        if cur:
            q(f'UPDATE {t} SET to_date = :d, updated_at = now() WHERE city_rate_id = :id', d=on - timedelta(days=1), id=cur[0]['city_rate_id'])
        if amount is not None:
            base = dict(tmpl[0])
            cols = RATE_ATTRS[m] + ['rate_code', 'city_id', 'amount', 'from_date', 'to_date']
            base.update(city_id=city_id, amount=amount, from_date=on, to_date=(later - timedelta(days=1)) if later else (cur[0]['to_date'] if cur else None))
            q(f"INSERT INTO {t} ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)})", **{c: base[c] for c in cols})
    db.session.commit()
    return _ok()


@admin_bp.route('/city-rates/<model>/<rate_code>', methods=['PUT'])
@jwt_required()
@handled
def set_rate_attrs(model, rate_code):
    """Unit, basis, extra km / hour rates and note: changed on the open rows (they describe the rate, not a dated amount)."""
    m = _model(model)
    d = request.get_json() or {}
    types = {'unit': 'text', 'rate_basis': 'text', 'extra_km_rate': 'num', 'extra_hour_rate': 'num', 'note': 'text'}
    vals = {k: parse(types[k], v, k) for k, v in d.items() if k in types and k in RATE_ATTRS[m]}
    if not vals:
        raise ApiError('nothing to change')
    sets = ', '.join(f'{c} = :{c}' for c in vals)
    q(f'UPDATE inventory.{m}_city_rates SET {sets}, updated_at = now() WHERE rate_code = :rc AND (to_date IS NULL OR to_date >= :today)',
      rc=rate_code, today=date.today(), **vals)
    db.session.commit()
    return _ok()


@admin_bp.route('/city-rates/<model>', methods=['POST'])
@jwt_required()
@handled
def create_rate(model):
    """A new rate row: what it prices (a bundle's components, or an add-on), unit, and the amounts per city from a date."""
    m = _model(model)
    d = request.get_json() or {}
    on = parse('date', d.get('from_date'), 'from date') or date.today()
    amounts = {int(k): parse('num', v, 'amount') for k, v in (d.get('amounts') or {}).items() if v not in (None, '')}
    if not amounts:
        raise ApiError('enter the amount in at least one city')
    if not d.get('unit'):
        raise ApiError('unit is required')
    code = next_code('R', RATE_CODES)
    types = {'service': 'text', 'duration': 'text', 'resource_code': 'text', 'temperature': 'text', 'addon_code': 'text', 'unit': 'text',
             'rate_basis': 'text', 'extra_km_rate': 'num', 'extra_hour_rate': 'num', 'note': 'text'}
    vals = {c: parse(types[c], d.get(c), c) for c in RATE_ATTRS[m]}
    if m == 'transport' and not vals.get('addon_code'):
        vals['rate_basis'] = vals.get('rate_basis') or ('per_km' if vals.get('service') == 'inter' and vals.get('duration') == 'P4' else 'unit')
    cols = list(vals) + ['rate_code', 'city_id', 'amount', 'from_date']
    for city, amt in amounts.items():
        q(f"INSERT INTO inventory.{m}_city_rates ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)})",
          **vals, rate_code=code, city_id=city, amount=amt, from_date=on)
    db.session.commit()
    return _ok({'rate_code': code})


# ---------------------------------------------------------------- storage capacity (dated, per warehouse)
@admin_bp.route('/capacity', methods=['GET'])
@jwt_required()
@handled
def list_capacity():
    today = date.today()
    rs = clean(rows(f'SELECT * FROM inventory.storage_capacity WHERE {_current()} ORDER BY capacity_code', today=today))
    return _ok(rs)


@admin_bp.route('/capacity', methods=['PUT'])
@jwt_required()
@handled
def set_capacity():
    """Capacity for a warehouse × measure × temperature from a date (default today); empty = none from then."""
    d = request.get_json() or {}
    wh, res, temp = parse('int', d.get('warehouse_id'), 'warehouse'), d.get('resource_code'), d.get('temperature')
    if not (wh and res and temp):
        raise ApiError('warehouse, measure and temperature are required')
    amount = parse('num', d.get('amount'), 'amount')
    on = parse('date', d.get('from_date'), 'from date') or date.today()
    code = q('SELECT capacity_code FROM inventory.storage_capacity WHERE resource_code = :r AND temperature = :t LIMIT 1', r=res, t=temp).scalar() \
        or next_code('K', [('inventory.storage_capacity', 'capacity_code')])
    cur = rows(f'SELECT * FROM inventory.storage_capacity WHERE warehouse_id = :w AND resource_code = :r AND temperature = :t AND {_current()}',
               w=wh, r=res, t=temp, today=on)
    if cur and cur[0]['from_date'] == on:
        if amount is None:
            q('DELETE FROM inventory.storage_capacity WHERE capacity_id = :id', id=cur[0]['capacity_id'])
        else:
            q('UPDATE inventory.storage_capacity SET amount = :a, note = COALESCE(:n, note), updated_at = now() WHERE capacity_id = :id',
              a=amount, n=d.get('note'), id=cur[0]['capacity_id'])
    else:
        if cur:
            q('UPDATE inventory.storage_capacity SET to_date = :d, updated_at = now() WHERE capacity_id = :id',
              d=on - timedelta(days=1), id=cur[0]['capacity_id'])
        if amount is not None:
            q('INSERT INTO inventory.storage_capacity (capacity_code, warehouse_id, resource_code, temperature, amount, from_date, note) '
              'VALUES (:c, :w, :r, :t, :a, :d, :n)', c=code, w=wh, r=res, t=temp, a=amount, d=on, n=d.get('note') or None)
    db.session.commit()
    return _ok()


# ---------------------------------------------------------------- agreements
LINE_TYPES = {'contract', 'rate'}
LINE_EDIT = {'commit_qty': 'num', 'rate': 'num', 'billing_cycle': 'text', 'discount_perc': 'num', 'discount_ref_rate': 'num',
             'note': 'text', 'is_active': 'bool', 'kind': 'text'}
LINE_EXTRA = {'transport': {'trip_km': 'num', 'from_city': 'text', 'to_city': 'text', 'incl_km': 'text', 'incl_hours': 'text'},
              'warehouse': {'per': 'text'}}
LINE_CREATE = {'line_type': 'text', 'bundle_code': 'text', 'duration': 'text', 'resource_code': 'text', 'temperature': 'text',
               'addon_code': 'text', 'parent_line_id': 'int'}
HEAD_PREFIX = {'transport': 'TH', 'warehouse': 'WH'}


@admin_bp.route('/agreements/<model>', methods=['GET'])
@jwt_required()
@handled
def list_agreements(model):
    m = _model(model)
    heads = clean(rows(f"SELECT a.*, b.brand_name, b.customer_code, w.warehouse_name, c.city_name, c.city_id "
                       f"FROM inventory.{m}_agreements a JOIN inventory.brands b USING (brand_id) "
                       f"JOIN inventory.warehouses w USING (warehouse_id) LEFT JOIN inventory.cities c ON c.city_id = w.warehouse_parent_city_id "
                       f"ORDER BY b.brand_name, c.city_name"))
    lines = clean(rows(f'SELECT * FROM inventory.{m}_agreement_lines ORDER BY agreement_id, COALESCE(parent_line_id, line_id), parent_line_id NULLS FIRST, line_id'))
    by = {}
    for ln in lines:
        by.setdefault(ln['agreement_id'], []).append(ln)
    for h in heads:
        h['lines'] = by.get(h['agreement_id'], [])
    return _ok(heads)


@admin_bp.route('/agreements/<model>', methods=['POST'])
@jwt_required()
@handled
def create_agreement(model):
    m = _model(model)
    d = request.get_json() or {}
    brand, wh = parse('int', d.get('brand_id'), 'customer'), parse('int', d.get('warehouse_id'), 'warehouse')
    if not (brand and wh):
        raise ApiError('customer and warehouse are required')
    code = next_code(HEAD_PREFIX[m], [(f'inventory.{m}_agreements', 'code')], 3)
    row = q(f'INSERT INTO inventory.{m}_agreements (code, brand_id, warehouse_id, start_date, end_date, penalty) '
            f'VALUES (:c, :b, :w, :s, :e, :p) RETURNING agreement_id', c=code, b=brand, w=wh, s=parse('date', d.get('start_date'), 'start'),
            e=parse('date', d.get('end_date'), 'end'), p=d.get('penalty') or None).scalar()
    db.session.commit()
    return _ok({'agreement_id': row, 'code': code})


@admin_bp.route('/agreements/<model>/<int:agreement_id>', methods=['PUT'])
@jwt_required()
@handled
def update_agreement(model, agreement_id):
    m = _model(model)
    d = request.get_json() or {}
    types = {'start_date': 'date', 'end_date': 'date', 'penalty': 'text', 'is_active': 'bool'}
    vals = {k: parse(types[k], v, k) for k, v in d.items() if k in types}
    if not vals:
        raise ApiError('nothing to change')
    q(f"UPDATE inventory.{m}_agreements SET {', '.join(f'{c} = :{c}' for c in vals)}, updated_at = now() WHERE agreement_id = :id",
      id=agreement_id, **vals)
    db.session.commit()
    return _ok()


@admin_bp.route('/agreements/<model>/<int:agreement_id>/lines', methods=['POST'])
@jwt_required()
@handled
def create_line(model, agreement_id):
    """A new line: a bundle, a-la-carte components, or an add-on under one of this agreement's lines. Numbered C### (contract)
    or A### (rate agreement); an add-on takes its contract's kind."""
    m = _model(model)
    d = request.get_json() or {}
    types = dict(LINE_EDIT, **LINE_EXTRA[m], **LINE_CREATE, service='text')
    vals = {k: parse(types[k], v, k) for k, v in d.items() if k in types}
    lt = vals.get('line_type')
    if lt not in ('bundle', 'a-la-carte', 'addon'):
        raise ApiError('line type must be bundle, a-la-carte or addon')
    if lt == 'addon':
        parent = rows(f'SELECT kind, agreement_id FROM inventory.{m}_agreement_lines WHERE line_id = :p', p=vals.get('parent_line_id'))
        if not parent or parent[0]['agreement_id'] != agreement_id:
            raise ApiError('an add-on goes under one of this agreement\'s lines')
        vals['kind'] = parent[0]['kind']
    if vals.get('kind') not in LINE_TYPES:
        raise ApiError('kind must be contract or rate')
    if m == 'warehouse':
        vals.pop('service', None)
    vals.setdefault('billing_cycle', 'Monthly')
    vals['agreement_no'] = next_code('C' if vals['kind'] == 'contract' else 'A', LINE_CODES, 1)
    vals['agreement_id'] = agreement_id
    cols = list(vals)
    lid = q(f"INSERT INTO inventory.{m}_agreement_lines ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)}) RETURNING line_id",
            **vals).scalar()
    db.session.commit()
    return _ok({'line_id': lid, 'agreement_no': vals['agreement_no']})


@admin_bp.route('/agreement-lines/<model>/<int:line_id>', methods=['PUT'])
@jwt_required()
@handled
def update_line(model, line_id):
    m = _model(model)
    types = dict(LINE_EDIT, **LINE_EXTRA[m])
    d = request.get_json() or {}
    vals = {k: parse(types[k], v, k) for k, v in d.items() if k in types}
    if not vals:
        raise ApiError('nothing to change')
    if 'kind' in vals and vals['kind'] not in LINE_TYPES:
        raise ApiError('kind must be contract or rate')
    q(f"UPDATE inventory.{m}_agreement_lines SET {', '.join(f'{c} = :{c}' for c in vals)}, updated_at = now() WHERE line_id = :id",
      id=line_id, **vals)
    if vals.get('is_active') is False:     # an add-on goes with its contract
        q(f'UPDATE inventory.{m}_agreement_lines SET is_active = false, updated_at = now() WHERE parent_line_id = :id', id=line_id)
    db.session.commit()
    return _ok()
