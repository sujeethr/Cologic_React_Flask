"""Contract Management API — the price book.

Tables (all local-only; the syncs never touch them):
  servicecategories   – Transportation, Storage, ...
  serviceitems        – what we sell; pricing_type = contract | rate | market,
                        unit, overflow_item_id (billed when over a contract's
                        allowance), vehicle_types (per-drop items)
  citypricelist       – standard rate per city + item, dated; a city "offers"
                        an item when it has a current rate
  brandpricelist      – rate contracts: brand + item discount %, dated, same in
                        every city
  brand_contracts     – contract header (brand, city, dates, status)
  brand_contract_lines– item, quantity per month, agreed rate, dedicated vehicle

Dated rows: an empty to_date means open-ended. Setting a new value "from a
date" closes the row that was current then (to_date = day before) and opens a
new row, so history is kept. Overlaps are refused by the database.
"""
from datetime import date, datetime, timedelta

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from models import db
from services import pricing, order_charges

contracts_bp = Blueprint('contracts', __name__)

PRICING_TYPES = ('contract', 'rate', 'market')
CONTRACT_STATUSES = ('draft', 'active', 'cancelled')
UNITS = [
    'per drop', 'per vehicle per day', 'per vehicle per month', 'per pallet per month',
    'per CFT per month', 'per SQFT per month', 'per person per month', 'per km', 'per hour',
    'per kg', 'per box', 'per unit', 'at actuals',
]


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


def _ok(data=None, message=None, status=200, **extra):
    body = {'isSuccess': True}
    if data is not None:
        body['data'] = data
    if message:
        body['message'] = message
    body.update(extra)
    return jsonify(body), status


def _fail(e):
    db.session.rollback()
    if isinstance(e, ApiError):
        return jsonify({'isSuccess': False, 'message': e.message}), e.status
    if isinstance(e, IntegrityError):
        msg = str(e.orig)
        if 'overlap' in msg:
            msg = 'These dates overlap an existing entry for the same item. Close or change that entry first.'
        return jsonify({'isSuccess': False, 'message': msg}), 400
    return jsonify({'isSuccess': False, 'message': str(e)}), 500


def _iso(d):
    return d.isoformat() if d else None


def _num(v):
    return float(v) if v is not None else None


def _parse_date(value, field, required=True):
    if value in (None, ''):
        if required:
            raise ApiError(f'{field} is required')
        return None
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value)[:10], '%Y-%m-%d').date()
    except ValueError:
        raise ApiError(f'{field} must be a date (YYYY-MM-DD)')


def _require(data, *fields):
    for f in fields:
        if data.get(f) in (None, ''):
            raise ApiError(f'{f} is required')


def _user_id():
    identity = get_jwt_identity()
    try:
        return int(identity)
    except (TypeError, ValueError):
        return None


def _status_of(from_date, to_date, today=None):
    today = today or date.today()
    if from_date and from_date > today:
        return 'scheduled'
    if to_date and to_date < today:
        return 'ended'
    return 'current'


def _item(item_id):
    row = db.session.execute(text("""
        SELECT service_item_id, service_item_name, pricing_type, unit, is_active
        FROM inventory.serviceitems WHERE service_item_id = :id
    """), {'id': item_id}).fetchone()
    if not row:
        raise ApiError('Service item not found', 404)
    return row


def _set_dated_value(table, id_col, keys, values, from_date, to_date):
    """Start a new value for `keys` from `from_date`.

    * a row starting on the same day is corrected in place;
    * the row current on from_date is closed the day before;
    * a row starting later blocks the change (change that one instead).
    Returns the id of the row that now holds the value.
    """
    if to_date and to_date < from_date:
        raise ApiError('To date must be on or after the from date')
    where = ' AND '.join(f'{k} = :{k}' for k in keys)
    params = dict(keys)
    rows = db.session.execute(text(f"""
        SELECT {id_col} AS id, from_date, to_date FROM inventory.{table}
        WHERE {where} AND is_active
          AND (to_date IS NULL OR to_date >= :from_date)
        ORDER BY from_date
    """), {**params, 'from_date': from_date}).fetchall()

    same_day = None
    for r in rows:
        if r.from_date == from_date:
            same_day = r
        elif r.from_date > from_date:
            raise ApiError(f'There is already an entry starting {r.from_date:%d %b %Y}. '
                           f'Change or remove that one first.')

    for r in rows:
        if r.from_date < from_date:
            db.session.execute(text(f"""
                UPDATE inventory.{table} SET to_date = :to, updated_at = CURRENT_TIMESTAMP,
                       updated_by = :uid
                WHERE {id_col} = :id
            """), {'to': from_date - timedelta(days=1), 'id': r.id, 'uid': _user_id()})

    set_cols = ', '.join(f'{k} = :{k}' for k in values)
    if same_day:
        db.session.execute(text(f"""
            UPDATE inventory.{table} SET {set_cols}, to_date = :to_date,
                   updated_at = CURRENT_TIMESTAMP, updated_by = :uid
            WHERE {id_col} = :id
        """), {**values, 'to_date': to_date, 'id': same_day.id, 'uid': _user_id()})
        return same_day.id

    cols = list(keys) + list(values) + ['from_date', 'to_date', 'created_by', 'updated_by']
    new_id = db.session.execute(text(f"""
        INSERT INTO inventory.{table} ({', '.join(cols)})
        VALUES ({', '.join(':' + c for c in cols)})
        RETURNING {id_col}
    """), {**params, **values, 'from_date': from_date, 'to_date': to_date,
           'created_by': _user_id(), 'updated_by': _user_id()}).scalar()
    return new_id


def _remove_dated_row(table, id_col, key_cols, row_id):
    """Soft-remove a dated row; if it had closed the previous row, reopen that one."""
    row = db.session.execute(text(f"""
        SELECT {', '.join(key_cols)}, from_date, to_date FROM inventory.{table}
        WHERE {id_col} = :id AND is_active
    """), {'id': row_id}).fetchone()
    if not row:
        raise ApiError('Entry not found', 404)
    db.session.execute(text(f"""
        UPDATE inventory.{table} SET is_active = false, updated_at = CURRENT_TIMESTAMP,
               updated_by = :uid
        WHERE {id_col} = :id
    """), {'id': row_id, 'uid': _user_id()})
    where = ' AND '.join(f'{k} = :{k}' for k in key_cols)
    db.session.execute(text(f"""
        UPDATE inventory.{table} SET to_date = :to_date, updated_at = CURRENT_TIMESTAMP
        WHERE {where} AND is_active AND to_date = :day_before
    """), {**{k: getattr(row, k) for k in key_cols},
           'to_date': row.to_date, 'day_before': row.from_date - timedelta(days=1)})


# ---------------------------------------------------------------------------
# lookups
# ---------------------------------------------------------------------------
@contracts_bp.route('/lookups', methods=['GET'])
@jwt_required()
def get_lookups():
    """Pricing types and suggested units for the forms."""
    return _ok({'pricing_types': list(PRICING_TYPES), 'units': UNITS})


@contracts_bp.route('/vehicles', methods=['GET'])
@jwt_required()
def get_vehicles():
    """Vehicles of a city, with the contract each is dedicated to (if any)."""
    try:
        params = {}
        where = ''
        if request.args.get('city_id'):
            where = 'WHERE v.city_id = :city_id'
            params['city_id'] = request.args.get('city_id')
        rows = db.session.execute(text(f"""
            SELECT v.vehicleid, v.vehiclename, v.vehicletype, v.city_id, c.city_name,
                   dc.contract_id, dc.brand_name
            FROM inventory.vehicles v
            LEFT JOIN inventory.cities c ON c.city_id = v.city_id
            LEFT JOIN LATERAL (
                SELECT bc.contract_id, b.brand_name
                FROM inventory.brand_contract_lines l
                JOIN inventory.brand_contracts bc ON bc.contract_id = l.contract_id
                JOIN inventory.brands b ON b.brand_id = bc.brand_id
                WHERE l.vehicle_id = v.vehicleid AND bc.status <> 'cancelled'
                  AND (bc.to_date IS NULL OR bc.to_date >= CURRENT_DATE)
                ORDER BY bc.from_date LIMIT 1
            ) dc ON true
            {where}
            ORDER BY c.city_name, v.vehiclename
        """), params).fetchall()
        return _ok([{
            'vehicle_id': r.vehicleid, 'vehicle_name': r.vehiclename,
            'vehicle_type': r.vehicletype, 'city_id': r.city_id, 'city_name': r.city_name,
            'contract_id': r.contract_id, 'contract_brand': r.brand_name,
        } for r in rows])
    except Exception as e:
        return _fail(e)


# ---------------------------------------------------------------------------
# service categories
# ---------------------------------------------------------------------------
def _categories(dropdown):
    rows = db.session.execute(text("""
        SELECT sc.service_cat_id, sc.service_cat_name, sc.description, sc.is_active, sc.created_at,
               (SELECT COUNT(*) FROM inventory.serviceitems si
                 WHERE si.service_cat_id = sc.service_cat_id AND si.is_active) AS item_count
        FROM inventory.servicecategories sc
        WHERE sc.is_active
        ORDER BY sc.service_cat_name
    """)).fetchall()
    if dropdown:
        return [{'Key': str(r.service_cat_id), 'Value': r.service_cat_name} for r in rows]
    return [{
        'id': r.service_cat_id, 'name': r.service_cat_name, 'description': r.description,
        'is_active': r.is_active, 'item_count': r.item_count, 'created_at': _iso(r.created_at),
    } for r in rows]


@contracts_bp.route('/service-categories', methods=['GET'])
@jwt_required()
def get_service_categories():
    try:
        data = _categories(request.args.get('format') == 'dropdown')
        return _ok(data, count=len(data))
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/dropdown/service-categories', methods=['GET'])
@jwt_required()
def get_service_categories_dropdown():
    try:
        return _ok(_categories(True))
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/service-categories', methods=['POST'])
@jwt_required()
def create_service_category():
    try:
        data = request.get_json() or {}
        _require(data, 'name')
        db.session.execute(text("SELECT pg_advisory_xact_lock(hashtext('servicecategories_id'))"))
        new_id = db.session.execute(text("""
            INSERT INTO inventory.servicecategories (service_cat_id, service_cat_name, description, is_active)
            SELECT COALESCE(MAX(service_cat_id), 0) + 1, :name, :description, true
            FROM inventory.servicecategories
            RETURNING service_cat_id
        """), {'name': data['name'].strip(), 'description': data.get('description') or ''}).scalar()
        db.session.commit()
        return _ok({'id': new_id}, 'Category created')
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/service-categories/<int:category_id>', methods=['PUT'])
@jwt_required()
def update_service_category(category_id):
    try:
        data = request.get_json() or {}
        _require(data, 'name')
        res = db.session.execute(text("""
            UPDATE inventory.servicecategories SET service_cat_name = :name, description = :description
            WHERE service_cat_id = :id
        """), {'name': data['name'].strip(), 'description': data.get('description') or '', 'id': category_id})
        if res.rowcount == 0:
            raise ApiError('Category not found', 404)
        db.session.commit()
        return _ok(message='Category updated')
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/service-categories/<int:category_id>', methods=['DELETE'])
@jwt_required()
def delete_service_category(category_id):
    try:
        count = db.session.execute(text("""
            SELECT COUNT(*) FROM inventory.serviceitems WHERE service_cat_id = :id AND is_active
        """), {'id': category_id}).scalar()
        if count:
            raise ApiError(f'This category still has {count} active items. Move or remove them first.')
        db.session.execute(text("UPDATE inventory.servicecategories SET is_active = false WHERE service_cat_id = :id"),
                           {'id': category_id})
        db.session.commit()
        return _ok(message='Category removed')
    except Exception as e:
        return _fail(e)


# ---------------------------------------------------------------------------
# service items
# ---------------------------------------------------------------------------
@contracts_bp.route('/service-items', methods=['GET'])
@jwt_required()
def get_service_items():
    try:
        params = {}
        where = ['si.is_active']
        if request.args.get('category_id'):
            where.append('si.service_cat_id = :category_id')
            params['category_id'] = request.args.get('category_id')
        if request.args.get('pricing_type'):
            where.append('si.pricing_type = :pricing_type')
            params['pricing_type'] = request.args.get('pricing_type')
        rows = db.session.execute(text(f"""
            SELECT si.service_item_id, si.service_item_name, si.service_cat_id, sc.service_cat_name,
                   si.pricing_type, si.unit, si.overflow_item_id, ov.service_item_name AS overflow_item_name,
                   si.vehicle_types, si.is_active, si.created_at,
                   (SELECT string_agg(c.city_name, ', ' ORDER BY c.city_name)
                      FROM inventory.citypricelist cp JOIN inventory.cities c ON c.city_id = cp.city_id
                     WHERE cp.service_item_id = si.service_item_id AND cp.is_active
                       AND cp.from_date <= CURRENT_DATE
                       AND (cp.to_date IS NULL OR cp.to_date >= CURRENT_DATE)) AS cities_offered
            FROM inventory.serviceitems si
            LEFT JOIN inventory.servicecategories sc ON sc.service_cat_id = si.service_cat_id
            LEFT JOIN inventory.serviceitems ov ON ov.service_item_id = si.overflow_item_id
            WHERE {' AND '.join(where)}
            ORDER BY sc.service_cat_name, si.service_item_name
        """), params).fetchall()
        data = [{
            'id': r.service_item_id, 'name': r.service_item_name,
            'category_id': r.service_cat_id, 'category_name': r.service_cat_name,
            'pricing_type': r.pricing_type, 'unit': r.unit,
            'overflow_item_id': r.overflow_item_id, 'overflow_item_name': r.overflow_item_name,
            'vehicle_types': r.vehicle_types or [], 'is_active': r.is_active,
            'cities_offered': r.cities_offered, 'created_at': _iso(r.created_at),
        } for r in rows]
        return _ok(data, count=len(data))
    except Exception as e:
        return _fail(e)


def _item_params(data, item_id=None):
    _require(data, 'name', 'category_id', 'pricing_type')
    if data['pricing_type'] not in PRICING_TYPES:
        raise ApiError('Pricing type must be contract, rate or market')
    overflow = data.get('overflow_item_id') or None
    if overflow:
        if data['pricing_type'] != 'contract':
            raise ApiError('Only contract items have an "over the allowance" item')
        if item_id and int(overflow) == item_id:
            raise ApiError('An item cannot be its own "over the allowance" item')
        if _item(overflow).pricing_type != 'rate':
            raise ApiError('The "over the allowance" item must be an ad-hoc (rate contract) item')
    vehicle_types = [v.strip() for v in (data.get('vehicle_types') or []) if v and v.strip()] or None
    return {
        'name': data['name'].strip(), 'category_id': data['category_id'],
        'pricing_type': data['pricing_type'], 'unit': (data.get('unit') or '').strip() or None,
        'overflow_item_id': overflow, 'vehicle_types': vehicle_types,
    }


@contracts_bp.route('/service-items', methods=['POST'])
@jwt_required()
def create_service_item():
    try:
        params = _item_params(request.get_json() or {})
        db.session.execute(text("SELECT pg_advisory_xact_lock(hashtext('serviceitems_id'))"))
        new_id = db.session.execute(text("""
            INSERT INTO inventory.serviceitems
                (service_item_id, service_item_name, service_cat_id, pricing_type, unit,
                 overflow_item_id, vehicle_types, is_active)
            SELECT COALESCE(MAX(service_item_id), 0) + 1, :name, :category_id, :pricing_type, :unit,
                   :overflow_item_id, :vehicle_types, true
            FROM inventory.serviceitems
            RETURNING service_item_id
        """), params).scalar()
        db.session.commit()
        return _ok({'id': new_id}, 'Item created')
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/service-items/<int:item_id>', methods=['PUT'])
@jwt_required()
def update_service_item(item_id):
    try:
        current = _item(item_id)
        params = _item_params(request.get_json() or {}, item_id)
        if current.pricing_type != params['pricing_type']:
            if current.pricing_type == 'contract':
                n = db.session.execute(text("""
                    SELECT COUNT(*) FROM inventory.brand_contract_lines l
                    JOIN inventory.brand_contracts bc ON bc.contract_id = l.contract_id
                    WHERE l.service_item_id = :id AND bc.status <> 'cancelled'
                      AND (bc.to_date IS NULL OR bc.to_date >= CURRENT_DATE)
                """), {'id': item_id}).scalar()
                if n:
                    raise ApiError(f'{n} running contract(s) use this item, so it must stay a contract item.')
            if params['pricing_type'] == 'market':
                n = db.session.execute(text("""
                    SELECT COUNT(*) FROM inventory.citypricelist
                    WHERE service_item_id = :id AND is_active AND (to_date IS NULL OR to_date >= CURRENT_DATE)
                """), {'id': item_id}).scalar()
                if n:
                    raise ApiError(f'Market-rate items have no city rates. End its {n} city rate(s) first.')
        db.session.execute(text("""
            UPDATE inventory.serviceitems
            SET service_item_name = :name, service_cat_id = :category_id, pricing_type = :pricing_type,
                unit = :unit, overflow_item_id = :overflow_item_id, vehicle_types = :vehicle_types
            WHERE service_item_id = :id
        """), {**params, 'id': item_id})
        db.session.commit()
        return _ok(message='Item updated')
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/service-items/<int:item_id>', methods=['DELETE'])
@jwt_required()
def delete_service_item(item_id):
    try:
        _item(item_id)
        checks = [
            ('city rates', """SELECT COUNT(*) FROM inventory.citypricelist WHERE service_item_id = :id
                               AND is_active AND (to_date IS NULL OR to_date >= CURRENT_DATE)"""),
            ('rate contracts', """SELECT COUNT(*) FROM inventory.brandpricelist WHERE service_item_id = :id
                                   AND is_active AND (to_date IS NULL OR to_date >= CURRENT_DATE)"""),
            ('contracts', """SELECT COUNT(*) FROM inventory.brand_contract_lines l
                              JOIN inventory.brand_contracts bc ON bc.contract_id = l.contract_id
                              WHERE l.service_item_id = :id AND bc.status <> 'cancelled'
                                AND (bc.to_date IS NULL OR bc.to_date >= CURRENT_DATE)"""),
        ]
        for name, sql in checks:
            n = db.session.execute(text(sql), {'id': item_id}).scalar()
            if n:
                raise ApiError(f'This item is still used by {n} {name}. End those first.')
        db.session.execute(text("UPDATE inventory.serviceitems SET is_active = false WHERE service_item_id = :id"),
                           {'id': item_id})
        db.session.commit()
        return _ok(message='Item removed')
    except Exception as e:
        return _fail(e)


# ---------------------------------------------------------------------------
# city rates
# ---------------------------------------------------------------------------
@contracts_bp.route('/city-prices', methods=['GET'])
@jwt_required()
def get_city_prices():
    """City rates. Default: current and scheduled; history=1 adds ended ones."""
    try:
        params = {}
        where = ['cp.is_active']
        if request.args.get('history') not in ('1', 'true'):
            where.append('(cp.to_date IS NULL OR cp.to_date >= CURRENT_DATE)')
        for arg, col in (('city_id', 'cp.city_id'), ('category_id', 'si.service_cat_id'),
                         ('service_item_id', 'cp.service_item_id')):
            if request.args.get(arg):
                where.append(f'{col} = :{arg}')
                params[arg] = request.args.get(arg)
        rows = db.session.execute(text(f"""
            SELECT cp.city_price_list_id, cp.city_id, c.city_name, cp.service_item_id,
                   si.service_item_name, sc.service_cat_name, si.pricing_type, si.unit,
                   cp.rate, cp.from_date, cp.to_date, cp.updated_at
            FROM inventory.citypricelist cp
            JOIN inventory.cities c ON c.city_id = cp.city_id
            JOIN inventory.serviceitems si ON si.service_item_id = cp.service_item_id
            LEFT JOIN inventory.servicecategories sc ON sc.service_cat_id = si.service_cat_id
            WHERE {' AND '.join(where)}
            ORDER BY c.city_name, sc.service_cat_name, si.service_item_name, cp.from_date
        """), params).fetchall()
        data = [{
            'id': r.city_price_list_id, 'city_id': r.city_id, 'city_name': r.city_name,
            'service_item_id': r.service_item_id, 'service_name': r.service_item_name,
            'category': r.service_cat_name, 'pricing_type': r.pricing_type, 'unit': r.unit,
            'rate': _num(r.rate), 'from_date': _iso(r.from_date), 'to_date': _iso(r.to_date),
            'status': _status_of(r.from_date, r.to_date), 'updated_at': _iso(r.updated_at),
        } for r in rows]
        return _ok(data, count=len(data))
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/city-prices', methods=['POST'])
@jwt_required()
def set_city_price():
    """Set a city's rate for an item from a date (new rate or a rate change)."""
    try:
        data = request.get_json() or {}
        _require(data, 'city_id', 'service_item_id', 'rate')
        item = _item(data['service_item_id'])
        if item.pricing_type == 'market':
            raise ApiError(f'"{item.service_item_name}" is billed at market rate, so it has no city rate.')
        rate = float(data['rate'])
        if rate < 0:
            raise ApiError('Rate cannot be negative')
        new_id = _set_dated_value(
            'citypricelist', 'city_price_list_id',
            {'city_id': int(data['city_id']), 'service_item_id': int(data['service_item_id'])},
            {'rate': rate},
            _parse_date(data.get('from_date'), 'From date'),
            _parse_date(data.get('to_date'), 'To date', required=False))
        db.session.commit()
        return _ok({'id': new_id}, 'City rate saved', 201)
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/city-prices/<int:price_id>', methods=['PUT'])
@jwt_required()
def correct_city_price(price_id):
    """Correct an entry (typo in the rate, or set / clear its end date)."""
    try:
        data = request.get_json() or {}
        _require(data, 'rate')
        to_date = _parse_date(data.get('to_date'), 'To date', required=False)
        res = db.session.execute(text("""
            UPDATE inventory.citypricelist SET rate = :rate, to_date = :to_date,
                   updated_at = CURRENT_TIMESTAMP, updated_by = :uid
            WHERE city_price_list_id = :id AND is_active
        """), {'rate': float(data['rate']), 'to_date': to_date, 'id': price_id, 'uid': _user_id()})
        if res.rowcount == 0:
            raise ApiError('City rate not found', 404)
        db.session.commit()
        return _ok(message='City rate updated')
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/city-prices/<int:price_id>', methods=['DELETE'])
@jwt_required()
def remove_city_price(price_id):
    try:
        _remove_dated_row('citypricelist', 'city_price_list_id', ['city_id', 'service_item_id'], price_id)
        db.session.commit()
        return _ok(message='City rate removed')
    except Exception as e:
        return _fail(e)


# ---------------------------------------------------------------------------
# rate contracts (brand discounts, same in every city)
# ---------------------------------------------------------------------------
@contracts_bp.route('/rate-contracts', methods=['GET'])
@jwt_required()
def get_rate_contracts():
    try:
        params = {}
        where = ['bp.is_active']
        if request.args.get('history') not in ('1', 'true'):
            where.append('(bp.to_date IS NULL OR bp.to_date >= CURRENT_DATE)')
        brand_ids = request.args.getlist('brand_id')
        if brand_ids:
            where.append('bp.brand_id = ANY(:brand_ids)')
            params['brand_ids'] = [int(b) for b in brand_ids]
        if request.args.get('category_id'):
            where.append('si.service_cat_id = :category_id')
            params['category_id'] = request.args.get('category_id')
        rows = db.session.execute(text(f"""
            SELECT bp.brand_price_list_id, bp.brand_id, b.brand_name, bp.service_item_id,
                   si.service_item_name, sc.service_cat_name, si.pricing_type, si.unit,
                   bp.discount_perc, bp.from_date, bp.to_date, bp.contract_reference, bp.updated_at
            FROM inventory.brandpricelist bp
            JOIN inventory.brands b ON b.brand_id = bp.brand_id
            JOIN inventory.serviceitems si ON si.service_item_id = bp.service_item_id
            LEFT JOIN inventory.servicecategories sc ON sc.service_cat_id = si.service_cat_id
            WHERE {' AND '.join(where)}
            ORDER BY b.brand_name, sc.service_cat_name, si.service_item_name, bp.from_date
        """), params).fetchall()
        data = [{
            'id': r.brand_price_list_id, 'brand_id': r.brand_id, 'brand_name': r.brand_name,
            'service_item_id': r.service_item_id, 'service_name': r.service_item_name,
            'category': r.service_cat_name, 'pricing_type': r.pricing_type, 'unit': r.unit,
            'discount_perc': _num(r.discount_perc), 'from_date': _iso(r.from_date),
            'to_date': _iso(r.to_date), 'contract_reference': r.contract_reference,
            'status': _status_of(r.from_date, r.to_date), 'updated_at': _iso(r.updated_at),
            'warning': (None if r.pricing_type == 'rate' else
                        'Not used: this is a contract item, its price comes from the contract'
                        if r.pricing_type == 'contract' else
                        'Not used: market-rate items are never discounted'),
        } for r in rows]
        return _ok(data, count=len(data))
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/rate-contracts/prices', methods=['GET'])
@jwt_required()
def get_rate_contract_prices():
    """What a brand pays per city for the ad-hoc items: city rate − its discount."""
    try:
        if not request.args.get('brand_id'):
            raise ApiError('brand_id is required')
        params = {'brand_id': int(request.args['brand_id'])}
        city_where = ''
        if request.args.get('city_id'):
            city_where = 'AND cp.city_id = :city_id'
            params['city_id'] = request.args.get('city_id')
        rows = db.session.execute(text(f"""
            SELECT c.city_name, si.service_item_name, sc.service_cat_name, si.unit,
                   cp.rate, bp.discount_perc
            FROM inventory.citypricelist cp
            JOIN inventory.cities c ON c.city_id = cp.city_id
            JOIN inventory.serviceitems si ON si.service_item_id = cp.service_item_id
            LEFT JOIN inventory.servicecategories sc ON sc.service_cat_id = si.service_cat_id
            LEFT JOIN inventory.brandpricelist bp ON bp.brand_id = :brand_id
                 AND bp.service_item_id = cp.service_item_id AND bp.is_active
                 AND bp.from_date <= CURRENT_DATE AND (bp.to_date IS NULL OR bp.to_date >= CURRENT_DATE)
            WHERE si.pricing_type = 'rate' AND si.is_active AND cp.is_active
              AND cp.from_date <= CURRENT_DATE AND (cp.to_date IS NULL OR cp.to_date >= CURRENT_DATE)
              {city_where}
            ORDER BY c.city_name, sc.service_cat_name, si.service_item_name
        """), params).fetchall()
        data = []
        for r in rows:
            disc = float(r.discount_perc or 0)
            data.append({
                'city_name': r.city_name, 'service_name': r.service_item_name,
                'category': r.service_cat_name, 'unit': r.unit, 'city_rate': _num(r.rate),
                'discount_perc': disc, 'brand_rate': round(float(r.rate) * (1 - disc / 100), 2),
            })
        return _ok(data, count=len(data))
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/rate-contracts', methods=['POST'])
@jwt_required()
def set_rate_contract():
    """Give a brand a discount on an ad-hoc item from a date (new or changed)."""
    try:
        data = request.get_json() or {}
        _require(data, 'brand_id', 'service_item_id', 'discount_perc')
        item = _item(data['service_item_id'])
        if item.pricing_type != 'rate':
            raise ApiError(f'"{item.service_item_name}" is a {item.pricing_type} item. Rate contracts '
                           f'are only for ad-hoc items.')
        disc = float(data['discount_perc'])
        if not 0 <= disc <= 100:
            raise ApiError('Discount must be between 0 and 100 %')
        new_id = _set_dated_value(
            'brandpricelist', 'brand_price_list_id',
            {'brand_id': int(data['brand_id']), 'service_item_id': int(data['service_item_id'])},
            {'discount_perc': disc, 'contract_reference': (data.get('contract_reference') or '').strip() or None},
            _parse_date(data.get('from_date'), 'From date'),
            _parse_date(data.get('to_date'), 'To date', required=False))
        db.session.commit()
        return _ok({'id': new_id}, 'Rate contract saved', 201)
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/rate-contracts/<int:rc_id>', methods=['PUT'])
@jwt_required()
def correct_rate_contract(rc_id):
    try:
        data = request.get_json() or {}
        _require(data, 'discount_perc')
        disc = float(data['discount_perc'])
        if not 0 <= disc <= 100:
            raise ApiError('Discount must be between 0 and 100 %')
        res = db.session.execute(text("""
            UPDATE inventory.brandpricelist SET discount_perc = :disc, to_date = :to_date,
                   contract_reference = :ref, updated_at = CURRENT_TIMESTAMP, updated_by = :uid
            WHERE brand_price_list_id = :id AND is_active
        """), {'disc': disc, 'to_date': _parse_date(data.get('to_date'), 'To date', required=False),
               'ref': (data.get('contract_reference') or '').strip() or None, 'id': rc_id,
               'uid': _user_id()})
        if res.rowcount == 0:
            raise ApiError('Rate contract not found', 404)
        db.session.commit()
        return _ok(message='Rate contract updated')
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/rate-contracts/<int:rc_id>', methods=['DELETE'])
@jwt_required()
def remove_rate_contract(rc_id):
    try:
        _remove_dated_row('brandpricelist', 'brand_price_list_id', ['brand_id', 'service_item_id'], rc_id)
        db.session.commit()
        return _ok(message='Rate contract removed')
    except Exception as e:
        return _fail(e)


# ---------------------------------------------------------------------------
# contracts (header + lines)
# ---------------------------------------------------------------------------
def _contract_state(status, from_date, to_date):
    if status in ('draft', 'cancelled'):
        return status
    return {'scheduled': 'upcoming', 'ended': 'ended', 'current': 'active'}[_status_of(from_date, to_date)]


def _load_contracts(where_sql='TRUE', params=None):
    params = params or {}
    heads = db.session.execute(text(f"""
        SELECT bc.*, b.brand_name, c.city_name
        FROM inventory.brand_contracts bc
        JOIN inventory.brands b ON b.brand_id = bc.brand_id
        JOIN inventory.cities c ON c.city_id = bc.city_id
        WHERE {where_sql}
        ORDER BY b.brand_name, c.city_name, bc.from_date DESC
    """), params).fetchall()
    if not heads:
        return []
    lines = db.session.execute(text("""
        SELECT l.*, si.service_item_name, si.unit, si.pricing_type, sc.service_cat_name,
               ov.service_item_name AS overflow_item_name, v.vehiclename, v.vehicletype
        FROM inventory.brand_contract_lines l
        JOIN inventory.serviceitems si ON si.service_item_id = l.service_item_id
        LEFT JOIN inventory.servicecategories sc ON sc.service_cat_id = si.service_cat_id
        LEFT JOIN inventory.serviceitems ov ON ov.service_item_id = si.overflow_item_id
        LEFT JOIN inventory.vehicles v ON v.vehicleid = l.vehicle_id
        WHERE l.contract_id = ANY(:ids)
        ORDER BY sc.service_cat_name, si.service_item_name, l.line_id
    """), {'ids': [h.contract_id for h in heads]}).fetchall()
    by_contract = {}
    for l in lines:
        by_contract.setdefault(l.contract_id, []).append({
            'line_id': l.line_id, 'service_item_id': l.service_item_id,
            'service_name': l.service_item_name, 'category': l.service_cat_name, 'unit': l.unit,
            'monthly_qty': _num(l.monthly_qty), 'rate': _num(l.rate),
            'monthly_value': round(float(l.monthly_qty) * float(l.rate), 2),
            'vehicle_id': l.vehicle_id, 'vehicle_name': l.vehiclename, 'vehicle_type': l.vehicletype,
            'overflow_item_name': l.overflow_item_name, 'notes': l.notes,
        })
    out = []
    for h in heads:
        ls = by_contract.get(h.contract_id, [])
        out.append({
            'contract_id': h.contract_id, 'brand_id': h.brand_id, 'brand_name': h.brand_name,
            'city_id': h.city_id, 'city_name': h.city_name,
            'contract_reference': h.contract_reference, 'from_date': _iso(h.from_date),
            'to_date': _iso(h.to_date), 'status': h.status,
            'state': _contract_state(h.status, h.from_date, h.to_date), 'notes': h.notes,
            'lines': ls, 'monthly_value': round(sum(l['monthly_value'] for l in ls), 2),
            'updated_at': _iso(h.updated_at),
        })
    return out


@contracts_bp.route('/contracts', methods=['GET'])
@jwt_required()
def get_contracts():
    try:
        where, params = ['TRUE'], {}
        brand_ids = request.args.getlist('brand_id')
        if brand_ids:
            where.append('bc.brand_id = ANY(:brand_ids)')
            params['brand_ids'] = [int(b) for b in brand_ids]
        if request.args.get('city_id'):
            where.append('bc.city_id = :city_id')
            params['city_id'] = request.args.get('city_id')
        if request.args.get('history') not in ('1', 'true'):
            where.append("bc.status <> 'cancelled' AND (bc.to_date IS NULL OR bc.to_date >= CURRENT_DATE)")
        data = _load_contracts(' AND '.join(where), params)
        return _ok(data, count=len(data))
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/contracts/<int:contract_id>', methods=['GET'])
@jwt_required()
def get_contract(contract_id):
    try:
        data = _load_contracts('bc.contract_id = :id', {'id': contract_id})
        if not data:
            raise ApiError('Contract not found', 404)
        return _ok(data[0])
    except Exception as e:
        return _fail(e)


def _validate_contract(data, contract_id=None):
    _require(data, 'brand_id', 'city_id')
    head = {
        'brand_id': int(data['brand_id']), 'city_id': int(data['city_id']),
        'contract_reference': (data.get('contract_reference') or '').strip() or None,
        'from_date': _parse_date(data.get('from_date'), 'Start date'),
        'to_date': _parse_date(data.get('to_date'), 'End date', required=False),
        'status': data.get('status') or 'active',
        'notes': (data.get('notes') or '').strip() or None,
    }
    if head['status'] not in ('draft', 'active'):
        raise ApiError('Status must be draft or active')
    if head['to_date'] and head['to_date'] < head['from_date']:
        raise ApiError('End date must be on or after the start date')

    lines = data.get('lines') or []
    if not lines:
        raise ApiError('Add at least one line to the contract')
    clean, vehicles_seen = [], set()
    for i, ln in enumerate(lines, 1):
        if not ln.get('service_item_id'):
            raise ApiError(f'Line {i}: choose an item')
        item = _item(ln['service_item_id'])
        if item.pricing_type != 'contract':
            raise ApiError(f'Line {i}: "{item.service_item_name}" is not a contract item '
                           f'(ad-hoc items use rate contracts).')
        try:
            qty = float(ln.get('monthly_qty'))
            rate = float(ln.get('rate'))
        except (TypeError, ValueError):
            raise ApiError(f'Line {i}: quantity per month and rate must be numbers')
        if qty <= 0 or rate < 0:
            raise ApiError(f'Line {i}: quantity must be above 0 and rate cannot be negative')
        vehicle_id = (ln.get('vehicle_id') or '').strip() or None
        is_vehicle_hire = (item.unit or '').startswith('per vehicle')
        if is_vehicle_hire:
            if not vehicle_id:
                raise ApiError(f'Line {i}: "{item.service_item_name}" needs the dedicated vehicle')
            if qty != 1:
                raise ApiError(f'Line {i}: one line per vehicle (quantity 1); add a line for each vehicle')
        if vehicle_id:
            if vehicle_id in vehicles_seen:
                raise ApiError(f'Line {i}: vehicle {vehicle_id} is listed twice')
            vehicles_seen.add(vehicle_id)
            v = db.session.execute(text("SELECT city_id, vehiclename FROM inventory.vehicles WHERE vehicleid = :v"),
                                   {'v': vehicle_id}).fetchone()
            if not v:
                raise ApiError(f'Line {i}: vehicle {vehicle_id} not found')
            if v.city_id != head['city_id']:
                raise ApiError(f'Line {i}: vehicle {v.vehiclename} belongs to another city')
            clash = db.session.execute(text("""
                SELECT bc.contract_id, b.brand_name FROM inventory.brand_contract_lines l
                JOIN inventory.brand_contracts bc ON bc.contract_id = l.contract_id
                JOIN inventory.brands b ON b.brand_id = bc.brand_id
                WHERE l.vehicle_id = :v AND bc.status <> 'cancelled'
                  AND bc.contract_id <> COALESCE(:cid, -1)
                  AND daterange(bc.from_date, bc.to_date, '[]') && daterange(:f, :t, '[]')
                LIMIT 1
            """), {'v': vehicle_id, 'cid': contract_id, 'f': head['from_date'], 't': head['to_date']}).fetchone()
            if clash:
                raise ApiError(f'Line {i}: vehicle {v.vehiclename} is already dedicated to '
                               f'{clash.brand_name} (contract {clash.contract_id}) for these dates')
        clean.append({'service_item_id': int(ln['service_item_id']), 'monthly_qty': qty, 'rate': rate,
                      'vehicle_id': vehicle_id, 'notes': (ln.get('notes') or '').strip() or None})
    return head, clean


def _write_lines(contract_id, lines):
    db.session.execute(text("DELETE FROM inventory.brand_contract_lines WHERE contract_id = :id"),
                       {'id': contract_id})
    for ln in lines:
        db.session.execute(text("""
            INSERT INTO inventory.brand_contract_lines
                (contract_id, service_item_id, monthly_qty, rate, vehicle_id, notes)
            VALUES (:contract_id, :service_item_id, :monthly_qty, :rate, :vehicle_id, :notes)
        """), {**ln, 'contract_id': contract_id})


@contracts_bp.route('/contracts', methods=['POST'])
@jwt_required()
def create_contract():
    try:
        head, lines = _validate_contract(request.get_json() or {})
        new_id = db.session.execute(text("""
            INSERT INTO inventory.brand_contracts
                (brand_id, city_id, contract_reference, from_date, to_date, status, notes,
                 created_by, updated_by)
            VALUES (:brand_id, :city_id, :contract_reference, :from_date, :to_date, :status, :notes,
                    :uid, :uid)
            RETURNING contract_id
        """), {**head, 'uid': _user_id()}).scalar()
        _write_lines(new_id, lines)
        db.session.commit()
        return _ok({'contract_id': new_id}, 'Contract saved', 201)
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/contracts/<int:contract_id>', methods=['PUT'])
@jwt_required()
def update_contract(contract_id):
    try:
        status = db.session.execute(text("SELECT status FROM inventory.brand_contracts WHERE contract_id = :id"),
                                    {'id': contract_id}).scalar()
        if status is None:
            raise ApiError('Contract not found', 404)
        if status == 'cancelled':
            raise ApiError('A cancelled contract cannot be changed')
        head, lines = _validate_contract(request.get_json() or {}, contract_id)
        db.session.execute(text("""
            UPDATE inventory.brand_contracts
            SET brand_id = :brand_id, city_id = :city_id, contract_reference = :contract_reference,
                from_date = :from_date, to_date = :to_date, status = :status, notes = :notes,
                updated_at = CURRENT_TIMESTAMP, updated_by = :uid
            WHERE contract_id = :id
        """), {**head, 'id': contract_id, 'uid': _user_id()})
        _write_lines(contract_id, lines)
        db.session.commit()
        return _ok({'contract_id': contract_id}, 'Contract updated')
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/contracts/<int:contract_id>/cancel', methods=['POST'])
@jwt_required()
def cancel_contract(contract_id):
    try:
        res = db.session.execute(text("""
            UPDATE inventory.brand_contracts SET status = 'cancelled', updated_at = CURRENT_TIMESTAMP,
                   updated_by = :uid
            WHERE contract_id = :id AND status <> 'cancelled'
        """), {'id': contract_id, 'uid': _user_id()})
        if res.rowcount == 0:
            raise ApiError('Contract not found or already cancelled', 404)
        db.session.commit()
        return _ok(message='Contract cancelled')
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/contracts/<int:contract_id>', methods=['DELETE'])
@jwt_required()
def delete_draft_contract(contract_id):
    """Only drafts can be deleted; anything that was active is cancelled instead."""
    try:
        res = db.session.execute(text("""
            DELETE FROM inventory.brand_contracts WHERE contract_id = :id AND status = 'draft'
        """), {'id': contract_id})
        if res.rowcount == 0:
            raise ApiError('Only draft contracts can be deleted. Cancel an active contract instead.')
        db.session.commit()
        return _ok(message='Draft contract deleted')
    except Exception as e:
        return _fail(e)


# ---------------------------------------------------------------------------
# quotes (price calculator: services/pricing.py)
# ---------------------------------------------------------------------------
@contracts_bp.route('/quote/item', methods=['GET'])
@jwt_required()
def quote_item_api():
    """Price an item for a brand in a city on a date: ?brand_id&city_id&service_item_id&date&qty"""
    try:
        a = request.args
        for f in ('brand_id', 'city_id', 'service_item_id'):
            if not a.get(f):
                raise ApiError(f'{f} is required')
        return _ok(pricing.quote_item(int(a['brand_id']), int(a['city_id']), int(a['service_item_id']),
                                      _parse_date(a.get('date'), 'date', required=False),
                                      float(a.get('qty') or 1)))
    except ValueError as e:
        return _fail(ApiError(str(e)))
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/quote/drop', methods=['GET'])
@jwt_required()
def quote_drop_api():
    """Price one drop: ?brand_id&city_id&date&vehicle_id (vehicle optional → estimate)"""
    try:
        a = request.args
        for f in ('brand_id', 'city_id'):
            if not a.get(f):
                raise ApiError(f'{f} is required')
        return _ok(pricing.quote_drop(int(a['brand_id']), int(a['city_id']),
                                      _parse_date(a.get('date'), 'date', required=False),
                                      a.get('vehicle_id') or None))
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/quote/orders', methods=['GET', 'POST'])
@jwt_required()
def quote_orders_api():
    """Price secondary orders: ?order_no=1&order_no=2 or POST {"order_nos": [...]}"""
    try:
        nos = (request.get_json(silent=True) or {}).get('order_nos') if request.method == 'POST' \
            else request.args.getlist('order_no')
        if not nos:
            raise ApiError('order_nos is required')
        if len(nos) > 2000:
            raise ApiError('At most 2000 orders at a time')
        data = pricing.quote_secondary_orders(nos)
        return _ok(data, count=len(data))
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/quote/plan', methods=['POST'])
@jwt_required()
def quote_plan_api():
    """Staged trip plan: {"date": "...", "vehicles": {"<vehicle_id>": ["S-11-2026-1", ...]}}
    → charges per vehicle as if those orders went on it (nothing saved)."""
    try:
        data = request.get_json(silent=True) or {}
        on = _parse_date(data.get('date'), 'date', required=False)
        out = {}
        for vehicle_id, numbers in (data.get('vehicles') or {}).items():
            if numbers:
                out[vehicle_id] = order_charges.quote_plan(vehicle_id, on, numbers)
        return _ok(out)
    except Exception as e:
        return _fail(e)


@contracts_bp.route('/charges/orders', methods=['POST'])
@jwt_required()
def order_charges_api():
    """Stored charges for secondary orders: {"order_nos": [...]} (recomputed unless final)."""
    try:
        nos = (request.get_json(silent=True) or {}).get('order_nos') or []
        if len(nos) > 2000:
            raise ApiError('At most 2000 orders at a time')
        return _ok({str(k): v for k, v in order_charges.charges_for(nos).items()})
    except Exception as e:
        return _fail(e)
