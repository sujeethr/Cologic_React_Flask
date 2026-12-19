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
from datetime import date, datetime, time as dt_time, timedelta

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
    if isinstance(v, (date, datetime, dt_time)):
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


CUSTOMER_ID_MAX = 100000      # parties: customers keep live brand ids (below this), vendors are 100000 + n (037)


def next_customer_id():
    return q('SELECT COALESCE(MAX(party_id), 0) + 1 FROM inventory.parties WHERE party_id < :m', m=CUSTOMER_ID_MAX).scalar()


def check_tax_ids(vals):
    """Upper-case and check GSTIN / PAN in a parties row being saved."""
    if vals.get('gstin'):
        vals['gstin'] = vals['gstin'].upper().replace(' ', '')
        if not re.fullmatch(r'[0-9]{2}[A-Z0-9]{13}', vals['gstin']):
            raise ApiError('GSTIN must be 15 characters (e.g. 27AAAAA0000A1Z5)')
    if vals.get('pan'):
        vals['pan'] = vals['pan'].upper().replace(' ', '')
        if not re.fullmatch(r'[A-Z]{5}[0-9]{4}[A-Z]', vals['pan']):
            raise ApiError('PAN must look like ABCDE1234F')
    return vals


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
    # Customers = parties of type customer (037: brands renamed to parties; party_id = live brand_id, below 100000)
    'customers': {'table': 'inventory.parties', 'pk': 'party_id', 'id': 'customer', 'order': 'code NULLS LAST, name',
                  'where': "party_type IN ('customer', 'both')", 'required': ['name'],
                  'defaults': {'active': True, 'colo_created': True, 'party_type': 'customer'},
                  'code': ('code', lambda d: next_code('BR', [('inventory.parties', 'code')])),
                  'cols': {'code': 'text', 'name': 'text', 'legal_entity': 'text', 'gstin': 'text', 'gstno': 'text', 'pan': 'text',
                           'billing_accounts': 'list', 'address': 'text', 'city_id': 'int', 'contact_name': 'text', 'phone': 'text',
                           'payment_terms_days': 'int', 'credit_limit': 'num', 'tds_rate': 'num', 'fssai_no': 'text', 'active': 'bool'}},
    'contacts': {'table': 'inventory.party_contacts', 'pk': 'contact_id', 'order': 'party_id, is_active DESC, name',
                 'required': ['party_id', 'name'], 'create': {'party_id': 'int'}, 'defaults': {'is_active': True},
                 'cols': {'name': 'text', 'role': 'text', 'phone': 'text', 'email': 'text', 'receives_invoices': 'bool',
                          'is_active': 'bool'}},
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
    if t['table'] == 'inventory.parties':
        check_tax_ids(out)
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
    elif t.get('id') == 'customer':
        vals[t['pk']] = next_customer_id()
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
    stamp = ', updated_at = now()' if t['table'] not in ('inventory.cities', 'inventory.warehouses', 'inventory.servicecategories') else ''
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
        # v2 masters (037)
        'vehicle_types': clean(rows('SELECT vehicle_type_id, code, name, legacy_code, is_active FROM inventory.vehicle_types '
                                    'ORDER BY rank NULLS LAST, vehicle_type_id')),
        'parties': clean(rows('SELECT party_id, party_type, code, name, active FROM inventory.parties '
                              'ORDER BY party_type, code NULLS LAST, name')),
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
             'note': 'text', 'is_active': 'bool', 'kind': 'text', 'from_date': 'date', 'to_date': 'date'}
LINE_EXTRA = {'transport': {'trip_km': 'num', 'from_city': 'text', 'to_city': 'text', 'incl_km': 'text', 'incl_hours': 'text'},
              'warehouse': {'per': 'text'}}
LINE_CREATE = {'line_type': 'text', 'bundle_code': 'text', 'duration': 'text', 'resource_code': 'text', 'temperature': 'text',
               'addon_code': 'text', 'parent_line_id': 'int'}
HEAD_PREFIX = {'transport': 'TH', 'warehouse': 'ST'}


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
    else:   # a committed quantity makes a contract (C), none a rate agreement (A)
        vals['kind'] = 'contract' if (vals.get('commit_qty') or 0) > 0 else 'rate'
    if vals.get('kind') not in LINE_TYPES:
        raise ApiError('kind must be contract or rate')
    if m == 'warehouse':
        vals.pop('service', None)
    vals.setdefault('billing_cycle', 'Monthly')
    vals['agreement_no'] = next_line_code('C' if vals['kind'] == 'contract' else 'A')
    vals['agreement_id'] = agreement_id
    cols = list(vals)
    lid = q(f"INSERT INTO inventory.{m}_agreement_lines ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)}) RETURNING line_id",
            **vals).scalar()
    db.session.commit()
    return _ok({'line_id': lid, 'agreement_no': vals['agreement_no']})


def included_lookup(field, n, per='month'):
    """The included km / hours lookup for n a month (or day / trip): an existing one, else a new row KM<n> / HR<n>."""
    kind = 'included_km' if field == 'incl_km' else 'included_hours'
    if n <= 0 or n > 1000000 or per not in ('month', 'day', 'trip'):
        raise ApiError(f'{n} a {per} is not a valid included {"km" if kind == "included_km" else "hours"} value')
    r = rows('SELECT code FROM inventory.price_lookups WHERE kind = :k AND value = :v AND per = :p ORDER BY is_active DESC LIMIT 1',
             k=kind, v=n, p=per)
    if r:
        q('UPDATE inventory.price_lookups SET is_active = true WHERE kind = :k AND code = :c', k=kind, c=r[0]['code'])
        return r[0]['code']
    code = f"{'KM' if kind == 'included_km' else 'HR'}{n}{'' if per == 'month' else per[0].upper()}"
    q("""INSERT INTO inventory.price_lookups (kind, code, name, value, per, applies_to, needs_contract, is_active)
         VALUES (:k, :c, :n, :v, :p, ARRAY['T'], false, true)""", k=kind, c=code, n=f'{n:,}'.replace(',', ''), v=n, p=per)
    return code


@admin_bp.route('/agreement-lines/<model>/<int:line_id>', methods=['PUT'])
@jwt_required()
@handled
def update_line(model, line_id):
    m = _model(model)
    types = dict(LINE_EDIT, **LINE_EXTRA[m])
    d = request.get_json() or {}
    for k in ('incl_km', 'incl_hours'):     # a typed number (e.g. 10000 km a month): its lookup is added when new
        if str(d.get(k) or '').replace(',', '').strip().isdigit():
            d[k] = included_lookup(k, int(str(d[k]).replace(',', '').strip()), d.pop(k + '_per', None) or 'month')
    vals = {k: parse(types[k], v, k) for k, v in d.items() if k in types}
    if not vals:
        raise ApiError('nothing to change')
    if 'kind' in vals and vals['kind'] not in LINE_TYPES:
        raise ApiError('kind must be contract or rate')
    renamed = []
    if 'commit_qty' in vals or 'kind' in vals:
        # as in the form: a committed quantity makes a contract (C), none a rate agreement (A); add-ons follow their line
        lt = rows(f'SELECT line_type, commit_qty FROM inventory.{m}_agreement_lines WHERE line_id = :i', i=line_id)
        if lt and lt[0]['line_type'] != 'addon':
            if 'commit_qty' in vals:
                vals['kind'] = 'contract' if (vals['commit_qty'] or 0) > 0 else 'rate'
            elif vals['kind'] == 'contract' and not (lt[0]['commit_qty'] or 0) > 0:
                raise ApiError('A contract has a committed quantity: enter it in Committed (that makes it a contract).')
            elif vals['kind'] == 'rate':
                vals['commit_qty'] = None
    if 'kind' in vals:
        cur = rows(f'SELECT kind, line_type, agreement_no FROM inventory.{m}_agreement_lines WHERE line_id = :i FOR UPDATE', i=line_id)
        if not cur:
            raise ApiError('line not found', 404)
        if cur[0]['line_type'] == 'addon':
            raise ApiError('An add-on is a contract or rate agreement with its line: change the line above it.')
        if cur[0]['kind'] != vals['kind']:
            # reclassify: C ↔ A, the number kept when free (else the next one), add-ons follow
            kids = rows(f'SELECT line_id, agreement_no FROM inventory.{m}_agreement_lines WHERE parent_line_id = :i ORDER BY line_id', i=line_id)
            for lid, old in [(line_id, cur[0]['agreement_no'])] + [(k['line_id'], k['agreement_no']) for k in kids]:
                new = _swap_code(old, 'C' if vals['kind'] == 'contract' else 'A')
                q(f"UPDATE inventory.{m}_agreement_lines SET agreement_no = :n, kind = :k, updated_at = now() WHERE line_id = :i",
                  n=new, k=vals['kind'], i=lid)
                renamed.append({'from': old, 'to': new})
    q(f"UPDATE inventory.{m}_agreement_lines SET {', '.join(f'{c} = :{c}' for c in vals)}, updated_at = now() WHERE line_id = :id",
      id=line_id, **vals)
    if vals.get('is_active') is False:     # an add-on goes with its contract
        q(f'UPDATE inventory.{m}_agreement_lines SET is_active = false, updated_at = now() WHERE parent_line_id = :id', id=line_id)
    db.session.commit()
    return _ok({'renamed': renamed})


def next_line_code(letter):
    """C / A + the next number of the one series shared by both letters and both models (versions share their line's number)."""
    n = max(q(f'SELECT COALESCE(MAX(line_no), 0) FROM {t}').scalar() for t, _c in LINE_CODES)
    return f'{letter}{n + 1}'


def _swap_code(old, letter):
    """C86 -> A86 (contract <-> rate agreement) when A86 is free in both models (other versions of line 86 don't count),
    else the next A number."""
    digits = ''.join(ch for ch in (old or '') if ch.isdigit())
    want = f'{letter}{digits}' if digits else None
    if want and not any(q(f'SELECT 1 FROM {t} WHERE {c} = :n AND line_no <> :d', n=want, d=int(digits)).first() for t, c in LINE_CODES):
        return want
    return next_line_code(letter)


def _line_usage(m, line_id):
    """Where a line is used: billing months / trips (seeded or billed), quotes, transport trips, vehicles."""
    txh, txl = ('transport_txns', 'transport_txn_lines') if m == 'transport' else ('storage_txns', 'storage_txn_lines')
    months = rows(f"""SELECT DISTINCT h.txn_no, h.status, h.period_month FROM inventory.{txh} h
                      LEFT JOIN inventory.{txl} l ON l.txn_id = h.txn_id
                      WHERE h.agreement_line_id = :i OR l.agreement_line_id = :i ORDER BY h.period_month, h.txn_no""", i=line_id)
    out = {'txns': [{'txn_no': r['txn_no'], 'status': r['status'], 'month': jsonable(r['period_month'])} for r in months]}
    if m == 'transport':
        for key, sql in (('quotes', 'SELECT count(*) FROM inventory.transport_quote_lines WHERE agreement_line_id = :i'),
                         ('trips', 'SELECT count(*) FROM inventory.transport_trips WHERE agreement_line_id = :i'),
                         ('vehicles', 'SELECT count(*) FROM inventory.fleet_vehicles WHERE agreement_line_id = :i')):
            out[key] = q(sql, i=line_id).scalar()
    return out


@admin_bp.route('/agreement-lines/<model>/<int:line_id>/usage', methods=['GET'])
@jwt_required()
@handled
def line_usage(model, line_id):
    return _ok(_line_usage(_model(model), line_id))


@admin_bp.route('/agreement-lines/<model>/<int:line_id>/item', methods=['PUT'])
@jwt_required()
@handled
def change_line_item(model, line_id):
    """Change what a line is, keeping its number, rate and terms: another bundle, other a-la-carte components (or bundle <->
    a-la-carte), or another add-on. A line already on billing transactions needs confirm = true; completed months keep their
    printed description, months in progress follow after ↻ on Agreements."""
    m = _model(model)
    d = request.get_json() or {}
    cur = rows(f'SELECT * FROM inventory.{m}_agreement_lines WHERE line_id = :i FOR UPDATE', i=line_id)
    if not cur:
        raise ApiError('line not found', 404)
    cur = cur[0]
    vals = _item_vals(m, cur, d)
    if all(cur.get(k) == v for k, v in vals.items()):
        raise ApiError('nothing to change')
    used = _line_usage(m, line_id)
    if (used['txns'] or used.get('trips')) and not d.get('confirm'):
        return _ok({'needs_confirm': True, 'usage': used})
    q(f"UPDATE inventory.{m}_agreement_lines SET {', '.join(f'{c} = :{c}' for c in vals)}, updated_at = now() WHERE line_id = :id",
      id=line_id, **vals)
    db.session.commit()
    return _ok({'changed': True, 'usage': used})


def _item_vals(m, cur, d):
    """The item columns for a line from the request (bundle / a-la-carte components / add-on), checked against the price book."""
    exists = lambda table, code: code and q(f'SELECT 1 FROM inventory.{m}_{table} WHERE code = :c', c=code).first()
    if cur['line_type'] == 'addon':
        code = (d.get('addon_code') or '').strip()
        if not exists('addons', code):
            raise ApiError('pick an add-on')
        vals = {'addon_code': code}
    else:
        lt = d.get('line_type') or cur['line_type']
        if lt == 'bundle':
            code = (d.get('bundle_code') or '').strip()
            if not exists('bundles', code):
                raise ApiError('pick a bundle')
            vals = {'line_type': 'bundle', 'bundle_code': code, 'duration': None, 'resource_code': None, 'temperature': None}
            if m == 'transport':
                vals['service'] = None
        elif lt == 'a-la-carte':
            need = ['duration', 'resource_code', 'temperature'] + (['service'] if m == 'transport' else [])
            vals = {k: (str(d.get(k) or '').strip() or None) for k in need}
            missing = [k for k in need if not vals[k]]
            if missing:
                raise ApiError('pick the ' + ', '.join(k.replace('resource_code', 'vehicle' if m == 'transport' else 'measure') for k in missing))
            if not exists('resources', vals['resource_code']):
                raise ApiError('unknown vehicle / measure')
            for k in ('service', 'duration', 'temperature'):
                if k in vals and not q('SELECT 1 FROM inventory.price_lookups WHERE code = :c', c=vals[k]).first():
                    raise ApiError(f'unknown {k}')
            vals.update(line_type='a-la-carte', bundle_code=None)
        else:
            raise ApiError('a line is a bundle or a-la-carte (an add-on stays an add-on)')
    return vals


VERSION_SKIP = ('line_id', 'line_no', 'created_at', 'updated_at')


def _insert_line(m, row):
    cols = [c for c in row if c not in VERSION_SKIP]
    return q(f"INSERT INTO inventory.{m}_agreement_lines ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)}) RETURNING line_id",
             **{c: row[c] for c in cols}).scalar()


def versioning_on(brand_id=None):
    """New versions of agreement lines (changes from a date) are switched off while a brand's book is being set up: edits change
    the line in place, untracked. On for a brand once its book is confirmed (inventory.agreement_books, migration 035), or for
    all when inventory.settings AGREEMENT_VERSIONING = 'on'."""
    r = rows("SELECT setting_value FROM inventory.settings WHERE setting_code = 'AGREEMENT_VERSIONING'")
    if r and str(r[0]['setting_value'] or '').strip().lower() == 'on':
        return True
    return bool(brand_id) and bool(rows('SELECT 1 FROM inventory.agreement_books WHERE brand_id = :b', b=brand_id))


def line_brand(m, line_id):
    r = rows(f"""SELECT a.brand_id FROM inventory.{m}_agreement_lines l JOIN inventory.{m}_agreements a ON a.agreement_id = l.agreement_id
                 WHERE l.line_id = :i""", i=line_id)
    return r[0]['brand_id'] if r else None


@admin_bp.route('/agreement-versioning', methods=['GET'])
@jwt_required()
@handled
def agreement_versioning():
    """{on: for this brand (?brand_id=) or for all, all: the global setting, confirmed: {brand_id: when}}"""
    b = request.args.get('brand_id', type=int)
    conf = {str(r['brand_id']): jsonable(r['confirmed_at']) for r in rows('SELECT brand_id, confirmed_at FROM inventory.agreement_books')}
    return _ok({'on': versioning_on(b), 'all': versioning_on(None), 'confirmed': conf})


@admin_bp.route('/agreement-lines/<model>/<int:line_id>/version', methods=['POST'])
@jwt_required()
@handled
def new_line_version(model, line_id):
    """A change from a date: the line in force is closed the day before, a new version starts on the date with the new rate,
    committed quantity (which makes it a contract C or a rate agreement A), item and / or note; prev_line_id links them. The
    line's add-ons in force move to the new version (closed and copied), and dedicated vehicles follow it. Refused when the date
    falls in a month already billed (a completed transaction) on the old version."""
    m = _model(model)
    if not versioning_on(line_brand(m, line_id)):
        raise ApiError("New versions start once this brand's agreement book is confirmed: correct the line instead.")
    d = request.get_json() or {}
    eff = parse('date', d.get('effective_date'), 'effective date')
    if not eff:
        raise ApiError('pick the date the change takes effect')
    cur = rows(f"""SELECT l.*, a.start_date AS head_start FROM inventory.{m}_agreement_lines l
                   JOIN inventory.{m}_agreements a USING (agreement_id) WHERE l.line_id = :i FOR UPDATE OF l""", i=line_id)
    if not cur:
        raise ApiError('line not found', 404)
    cur = cur[0]
    head_start = cur.pop('head_start')
    starts = cur['from_date'] or head_start
    if starts and eff <= starts:
        raise ApiError(f"{cur['agreement_no']} starts {starts:%d %b %Y}: a new version must start after that "
                       f"(to change this version itself, edit it in place).")
    if cur['to_date'] and eff > cur['to_date']:
        raise ApiError(f"{cur['agreement_no']} ends {cur['to_date']:%d %b %Y}: pick a date up to then.")
    txh, txl = ('transport_txns', 'transport_txn_lines') if m == 'transport' else ('storage_txns', 'storage_txn_lines')
    billed = rows(f"""SELECT DISTINCT h.txn_no FROM inventory.{txh} h LEFT JOIN inventory.{txl} x ON x.txn_id = h.txn_id
                      WHERE (h.agreement_line_id = :i OR x.agreement_line_id = :i) AND h.status = 'completed'
                        AND h.period_month >= date_trunc('month', CAST(:e AS date))""", i=line_id, e=eff)
    if billed:
        raise ApiError(f"{cur['agreement_no']} is already billed from that month ({', '.join(r['txn_no'] for r in billed)}): "
                       f"reopen it, or start the change after it.")

    new = dict(cur)
    changed = []
    types = dict(LINE_EDIT, **LINE_EXTRA[m])
    for k in ('rate', 'commit_qty', 'note', 'billing_cycle', 'discount_perc', 'discount_ref_rate', *LINE_EXTRA[m]):
        if k in d:
            v = parse(types[k], d[k], k)
            if v != cur.get(k):
                new[k] = v
                changed.append(k)
    item_keys = ('line_type', 'bundle_code', 'service', 'duration', 'resource_code', 'temperature', 'addon_code')
    if any(k in d for k in item_keys):
        iv = _item_vals(m, cur, d)
        diff = {k: v for k, v in iv.items() if cur.get(k) != v}
        if diff:
            new.update(iv)
            changed.append('item')
    if cur['line_type'] != 'addon':
        kind = 'contract' if (new.get('commit_qty') or 0) > 0 else 'rate'
        if kind != cur['kind']:
            new['kind'] = kind
            new['agreement_no'] = _swap_code(cur['agreement_no'], 'C' if kind == 'contract' else 'A')
            changed.append('kind')
    if not changed:
        raise ApiError('nothing changes in the new version')

    day_before = eff - timedelta(days=1)
    new.update(from_date=eff, to_date=cur['to_date'], prev_line_id=line_id, is_active=True)
    q(f"UPDATE inventory.{m}_agreement_lines SET to_date = :t, updated_at = now() WHERE line_id = :i", t=day_before, i=line_id)
    new_id = _insert_line(m, new)
    moved = []
    if cur['line_type'] != 'addon':   # its add-ons in force on the date go with it (and follow its kind / letter)
        for k in rows(f"""SELECT * FROM inventory.{m}_agreement_lines WHERE parent_line_id = :p AND is_active
                           AND (to_date IS NULL OR to_date >= :e) ORDER BY line_id""", p=line_id, e=eff):
            kid = dict(k, parent_line_id=new_id, prev_line_id=k['line_id'], from_date=max(eff, k['from_date'] or eff), kind=new['kind'])
            if new['kind'] != k['kind']:
                kid['agreement_no'] = _swap_code(k['agreement_no'], 'C' if new['kind'] == 'contract' else 'A')
            if (k['from_date'] or eff) < eff or not k['from_date']:
                q(f"UPDATE inventory.{m}_agreement_lines SET to_date = :t, updated_at = now() WHERE line_id = :i", t=day_before, i=k['line_id'])
                _insert_line(m, kid)
            else:     # an add-on that only starts on / after the date just moves under the new version
                q(f"UPDATE inventory.{m}_agreement_lines SET parent_line_id = :p, kind = :k, agreement_no = :n, updated_at = now() WHERE line_id = :i",
                  p=new_id, k=kid['kind'], n=kid['agreement_no'], i=k['line_id'])
            moved.append(kid['agreement_no'])
        if m == 'transport':
            for t in ('fleet_vehicles', 'vehicles'):
                q(f'UPDATE inventory.{t} SET agreement_line_id = :n WHERE agreement_line_id = :o', n=new_id, o=line_id)
    # seeded months still open from this month on are rebuilt: each version gets its share (trips re-charged by their date)
    from services import billing as B
    try:
        bk = 'transport' if m == 'transport' else 'storage'
        repriced = B.reprice_versioned(bk, new_id)
        reseeded = B.reseed_versions(bk, new_id if cur['line_type'] != 'addon' else new['parent_line_id'])
    except B.BillingError as e:
        db.session.rollback()
        raise ApiError(str(e))
    db.session.commit()
    return _ok({'line_id': new_id, 'agreement_no': new['agreement_no'], 'from': jsonable(eff), 'closed': cur['agreement_no'],
                'changed': changed, 'addons': moved, 'reseeded': [r['txn_no'] for r in reseeded],
                'repriced_lines': repriced})


@admin_bp.route('/agreement-lines/<model>/<int:line_id>', methods=['DELETE'])
@jwt_required()
@handled
def delete_line(model, line_id):
    """Delete an add-on row (a mistake, or a service no longer offered). While the book is being set up (versioning off) a main
    line can be deleted too, with its add-ons; vehicles pointing at it are unlinked. Anything already on a billing transaction,
    trip or quote is kept for that history: switch it off (Active) instead."""
    m = _model(model)
    r = rows(f'SELECT line_type, agreement_no FROM inventory.{m}_agreement_lines WHERE line_id = :i FOR UPDATE', i=line_id)
    if not r:
        raise ApiError('line not found', 404)
    main = r[0]['line_type'] != 'addon'
    if main and versioning_on(line_brand(m, line_id)):
        raise ApiError('Only add-on rows can be deleted; switch a contract or rate agreement off (Active) instead.')
    ids = [line_id] + ([k['line_id'] for k in rows(f'SELECT line_id FROM inventory.{m}_agreement_lines WHERE parent_line_id = :i', i=line_id)]
                       if main else [])
    for i in ids:
        used = _line_usage(m, i)
        if used['txns'] or used.get('trips') or used.get('quotes'):
            where = ', '.join(t['txn_no'] for t in used['txns']) or 'trips / quotes'
            raise ApiError(f"{r[0]['agreement_no']} is already used ({where}): switch it off (Active) instead of deleting it.")
    if m == 'transport':
        for t in ('vehicles', 'fleet_vehicles'):
            q(f'UPDATE inventory.{t} SET agreement_line_id = NULL WHERE agreement_line_id = ANY(:i)', i=ids)
    q(f'UPDATE inventory.{m}_agreement_lines SET prev_line_id = NULL WHERE prev_line_id = ANY(:i)', i=ids)
    q(f'DELETE FROM inventory.{m}_agreement_lines WHERE line_id = ANY(:i) AND parent_line_id IS NOT NULL', i=ids)
    q(f'DELETE FROM inventory.{m}_agreement_lines WHERE line_id = ANY(:i)', i=ids)
    db.session.commit()
    return _ok({'deleted': r[0]['agreement_no']})


# ---------------------------------------------------------------- import the 30 Sep book from the price book form, one brand at a time
def _imp():
    from services import agreement_import as I, october_form as F
    if not F.available():
        raise ApiError('The price book form snapshot (forms/price_book_snapshot.json) is missing: open the form and save one.')
    return I


@admin_bp.route('/agreement-import/brands', methods=['GET'])
@jwt_required()
@handled
def agreement_import_brands():
    return _ok(_imp().brands())


@admin_bp.route('/agreement-import/<int:brand_id>', methods=['GET'])
@jwt_required()
@handled
def agreement_import_proposal(brand_id):
    I = _imp()
    try:
        return _ok(I.proposal(brand_id))
    except I.ImportError_ as e:
        raise ApiError(str(e))


@admin_bp.route('/agreement-import/<int:brand_id>', methods=['POST'])
@jwt_required()
@handled
def agreement_import_apply(brand_id):
    """Body: {lines: [{key, rate, commit_qty, note, update_rate}], dry_run}. Dry run = everything rolled back."""
    I = _imp()
    d = request.get_json() or {}
    picks = d.get('lines') or []
    if not picks:
        raise ApiError('Pick the lines to import.')
    try:
        r = I.apply(brand_id, picks)
    except I.ImportError_ as e:
        raise ApiError(str(e))
    if d.get('dry_run'):
        db.session.rollback()
        r['dry_run'] = True
    else:
        db.session.commit()
    return _ok(r)
