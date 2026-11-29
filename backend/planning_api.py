"""
Trip planning assistant API (phase A).

GET    /api/v1/planning/rules?city=        list rules (all cities when city is empty)
POST   /api/v1/planning/rules              create a rule
PUT    /api/v1/planning/rules/<id>         update a rule
DELETE /api/v1/planning/rules/<id>         delete a rule
GET    /api/v1/planning/rule-types         rule types and their labels
POST   /api/v1/planning/suggest            {city, planning_date?} -> suggested vehicle per order (nothing saved)

Rules live in the local-only table inventory.planning_rules (syncs never touch it).
"""
from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from sqlalchemy import text

from models import db, user_label
from services.planning import suggest as engine

planning_bp = Blueprint('planning', __name__)

_FIELDS = ['rule_type', 'city', 'vehicle_id', 'brand_id', 'store_id', 'locality', 'value_int', 'value_list',
           'on_date', 'priority', 'active', 'note']


def _ready():
    engine.ensure_rules_table()


def _rule_dict(r):
    keys = ['rule_id', 'rule_type', 'city', 'vehicle_id', 'brand_id', 'store_id', 'locality', 'value_int',
            'value_list', 'on_date', 'priority', 'active', 'note', 'created_by', 'brand_name', 'store_name']
    d = dict(zip(keys, r))
    d['on_date'] = d['on_date'].isoformat() if d['on_date'] else None
    d['type_label'] = engine.RULE_TYPES.get(d['rule_type'], d['rule_type'])
    return d


def _clean(data):
    out = {}
    for f in _FIELDS:
        if f not in data:
            continue
        v = data[f]
        if v == '':
            v = None
        if f in ('brand_id', 'store_id', 'value_int', 'priority') and v is not None:
            v = int(v)
        if f == 'value_list' and v is not None:
            v = [str(x).strip() for x in (v if isinstance(v, list) else str(v).split(',')) if str(x).strip()]
        if f == 'active':
            v = bool(v)
        out[f] = v
    if 'rule_type' in out and out['rule_type'] not in engine.RULE_TYPES:
        raise ValueError(f"Unknown rule type {out['rule_type']}")
    return out


@planning_bp.route('/rule-types', methods=['GET'])
@jwt_required()
def rule_types():
    return jsonify({'isSuccess': True, 'data': [{'type': k, 'label': v} for k, v in engine.RULE_TYPES.items()]})


@planning_bp.route('/rules', methods=['GET'])
@jwt_required()
def list_rules():
    _ready()
    city = request.args.get('city') or None
    rows = db.session.execute(text('''
        SELECT r.rule_id, r.rule_type, r.city, r.vehicle_id, r.brand_id, r.store_id, r.locality, r.value_int,
               r.value_list, r.on_date, r.priority, r.active, r.note, r.created_by, b.brand_name, s.store_name
        FROM inventory.planning_rules r
        LEFT JOIN inventory.brands b ON b.brand_id = r.brand_id
        LEFT JOIN inventory.stores s ON s.store_id = r.store_id
        WHERE (CAST(:city AS TEXT) IS NULL OR r.city = :city OR r.city IS NULL)
        ORDER BY r.city NULLS FIRST, r.priority, r.rule_id'''), {'city': city}).fetchall()
    return jsonify({'isSuccess': True, 'data': [_rule_dict(r) for r in rows]})


@planning_bp.route('/rules', methods=['POST'])
@jwt_required()
def create_rule():
    _ready()
    try:
        data = _clean(request.get_json() or {})
        if not data.get('rule_type'):
            return jsonify({'isSuccess': False, 'message': 'rule_type is required'}), 400
        data['created_by'] = user_label(get_jwt_identity())
        cols = ', '.join(data)
        vals = ', '.join(f':{k}' for k in data)
        rid = db.session.execute(text(f'INSERT INTO inventory.planning_rules ({cols}) VALUES ({vals}) RETURNING rule_id'),
                                 data).scalar()
        db.session.commit()
        return jsonify({'isSuccess': True, 'data': {'rule_id': rid}}), 201
    except (ValueError, TypeError) as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': str(e)}), 400


@planning_bp.route('/rules/<int:rule_id>', methods=['PUT'])
@jwt_required()
def update_rule(rule_id):
    _ready()
    try:
        data = _clean(request.get_json() or {})
        if not data:
            return jsonify({'isSuccess': False, 'message': 'Nothing to update'}), 400
        sets = ', '.join(f'{k} = :{k}' for k in data)
        data['rule_id'] = rule_id
        n = db.session.execute(text(f'UPDATE inventory.planning_rules SET {sets}, updated_at = now() WHERE rule_id = :rule_id'),
                               data).rowcount
        db.session.commit()
        if not n:
            return jsonify({'isSuccess': False, 'message': 'Rule not found'}), 404
        return jsonify({'isSuccess': True})
    except (ValueError, TypeError) as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': str(e)}), 400


@planning_bp.route('/rules/<int:rule_id>', methods=['DELETE'])
@jwt_required()
def delete_rule(rule_id):
    _ready()
    n = db.session.execute(text('DELETE FROM inventory.planning_rules WHERE rule_id = :r'), {'r': rule_id}).rowcount
    db.session.commit()
    return jsonify({'isSuccess': bool(n), 'message': None if n else 'Rule not found'}), (200 if n else 404)


@planning_bp.route('/suggest', methods=['POST'])
@jwt_required()
def suggest_assignments():
    _ready()
    data = request.get_json() or {}
    city = data.get('city')
    if not city:
        return jsonify({'isSuccess': False, 'message': 'city is required'}), 400
    try:
        result = engine.suggest(city, data.get('planning_date'))
        db.session.rollback()  # read-only: nothing to keep
        return jsonify({'isSuccess': True, 'data': result})
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': f'Could not work out suggestions: {e}'}), 500
