"""Admin API: generic list / create / update for the simple master tables (registry below: cities, warehouses, partner /
vehicle warehouses, customers, contacts) and the options every Admin screen shares, plus the helpers the other Admin APIs import
(ApiError, _ok, handled, q, rows, clean, parse, next_code). New ids: next after the table's highest (no more Total Sync).
The v1 price book / agreement routes were removed at the v2 clean-up (2026-12-20); v2 lives in catalogue_api, agreements_api,
usage_api, invoicing_api, payables_api, vehicles_api.
"""
import re
from datetime import date, datetime, time as dt_time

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
    stamp = ', updated_at = now()' if t['table'] not in ('inventory.cities', 'inventory.warehouses') else ''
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
        'lookups': clean(rows('SELECT kind, code, name, is_active, rank FROM inventory.lookups ORDER BY kind, rank NULLS LAST, code')),
        # v2 masters (037)
        'vehicle_types': clean(rows('SELECT vehicle_type_id, code, name, legacy_code, is_active FROM inventory.vehicle_types '
                                    'ORDER BY rank NULLS LAST, vehicle_type_id')),
        'parties': clean(rows('SELECT party_id, party_type, code, name, active FROM inventory.parties '
                              'ORDER BY party_type, code NULLS LAST, name')),
    })
