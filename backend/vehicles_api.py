"""Admin › Vehicles API (docs/vehicle_schema.md): vehicle IDs (inventory.vehicles + local columns), registrations (the trucks),
vendors, and the one dated link between them (vehicle_regn_periods). Mounted at /api/v1/admin/fleet.

  GET  /vehicles                 every vehicle ID with its current truck (size / temperature / owner read from the truck)
  POST /vehicles                 new vehicle ID (VH-0001 ...) with an optional first truck
  PUT  /vehicles/<id>            name, city, use, customer, contract line, active
  POST /vehicles/<id>/swap       put a truck on the vehicle from a date (the current one ends the day before)
  POST /vehicles/<id>/release    end the current truck's period (the vehicle ID stays, without a truck)
  GET  /vehicles/<id>/periods    the vehicle's trucks over time
  POST /vehicles/hire            one-off hire: truck (new or known) + ad-hoc vehicle ID named after it, from a date
  GET  /search?q=&on=            the vehicle picker: name, ID, registration or its last digits (truck as on the date)
  GET|POST /registrations, PUT /registrations/<regn>
  GET|POST /vendors, PUT /vendors/<id>, PUT|GET /vendors/<id>/gps-password (stored encrypted)
    vendors = parties of type vendor (037); GPS login in vendor_gps_accounts. Screen: Admin › Customers & Vendors
"""
import base64
import hashlib
import os
import re
from datetime import date, timedelta

from cryptography.fernet import Fernet, InvalidToken
from flask import Blueprint, request
from flask_jwt_extended import jwt_required

from admin_api import ApiError, _ok, clean, db, handled, parse, q, rows

fleet_bp = Blueprint('fleet', __name__)

SIZE_NAME = "(SELECT name FROM inventory.vehicle_types WHERE vehicle_type_id = r.vehicle_type_id)"   # 037
VEHICLES_SQL = f"""
    SELECT v.vehicleid, v.vehicle_name, v.city_id, ci.city_name, v.home_warehouse_id, hw.warehouse_name AS home_warehouse_name,
           v.use_type, v.brand_id, b.brand_name, b.customer_code,
           v.agreement_line_id, l.agreement_no, l.commit_qty, v.active, v.colo_created,
           p.regn_no, p.from_date AS regn_from, r.size, r.vehicle_type_id, {SIZE_NAME} AS size_name, r.temperature, r.make, r.model,
           r.owner_vendor_id, vd.code AS vendor_code, vd.name AS vendor_name, r.gps_device_id,
           COALESCE(l.resource_code, (SELECT c.resource_code FROM inventory.transport_bundle_components c
                                       JOIN inventory.transport_bundles tb ON tb.bundle_id = c.bundle_id
                                      WHERE tb.code = l.bundle_code AND c.resource_code IS NOT NULL LIMIT 1)) AS line_size,
           (SELECT COUNT(*) FROM inventory.colo_trips t WHERE t.trip_vehicle_id = v.vehicleid) AS trips,
           (SELECT MAX(t.trip_date)::date FROM inventory.colo_trips t WHERE t.trip_vehicle_id = v.vehicleid) AS last_trip
      FROM inventory.vehicles v
      LEFT JOIN inventory.cities ci ON ci.city_id = v.city_id
      LEFT JOIN inventory.warehouses hw ON hw.warehouse_id = v.home_warehouse_id
      LEFT JOIN inventory.brands b ON b.brand_id = v.brand_id
      LEFT JOIN inventory.transport_agreement_lines l ON l.line_id = v.agreement_line_id
      LEFT JOIN inventory.vehicle_regn_periods p ON p.vehicleid = v.vehicleid AND p.to_date IS NULL
      LEFT JOIN inventory.registrations r ON r.regn_no = p.regn_no
      LEFT JOIN inventory.parties vd ON vd.party_id = r.owner_vendor_id"""

USE_TYPES = ('dedicated', 'pool', 'ad-hoc')


def regn(v):
    s = re.sub(r'[\s\-.]', '', str(v or '')).upper()
    if not re.fullmatch(r'[A-Z0-9]{4,12}', s):
        raise ApiError(f'"{v}" is not a registration number (e.g. MH48CB3164)')
    return s


def _date(v, field):
    d = parse('date', v, field)
    if not d:
        raise ApiError(f'{field.replace("_", " ")} is required')
    return d


def _vehicle(vid):
    r = rows(VEHICLES_SQL + ' WHERE v.vehicleid = :v', v=vid)
    if not r:
        raise ApiError('vehicle not found', 404)
    return clean(r)[0]


def vehicle_extras(on=None):
    """{vehicleid: name, truck (as on `on`), size, temperature, owner, customer, active} for screens outside Admin
    (Trip Planning, Vehicle Assignment) so they can show and search by name or registration."""
    out = {}
    for r in rows(f"""
        SELECT v.vehicleid, COALESCE(v.vehicle_name, v.vehicleid) AS vehicle_name, v.active, v.use_type, b.brand_name,
               p.regn_no, {SIZE_NAME} AS size_name, r.temperature, vd.name AS vendor_name
          FROM inventory.vehicles v
          LEFT JOIN inventory.brands b ON b.brand_id = v.brand_id
          LEFT JOIN inventory.vehicle_regn_periods p ON p.vehicleid = v.vehicleid
                AND COALESCE(:on, CURRENT_DATE) BETWEEN p.from_date AND COALESCE(p.to_date, '9999-12-31')
          LEFT JOIN inventory.registrations r ON r.regn_no = p.regn_no
          LEFT JOIN inventory.parties vd ON vd.party_id = r.owner_vendor_id""", on=on):
        out[r['vehicleid']] = r
    return out


# ---------------------------------------------------------------- vehicles
@fleet_bp.route('/vehicles', methods=['GET'])
@jwt_required()
@handled
def list_vehicles():
    return _ok(clean(rows(VEHICLES_SQL + ' ORDER BY v.active DESC, ci.city_name, v.vehicle_name')))


# home_warehouse_id = the Cologic warehouse it works from (026); its city becomes the vehicle's city
VEH_COLS = {'vehicle_name': 'text', 'home_warehouse_id': 'int', 'city_id': 'int', 'use_type': 'text', 'brand_id': 'int',
            'agreement_line_id': 'int', 'active': 'bool'}


def _veh_values(data):
    out = {k: parse(t, data[k], k) for k, t in VEH_COLS.items() if k in data}
    if out.get('use_type') and out['use_type'] not in USE_TYPES:
        raise ApiError('use must be dedicated, pool or ad-hoc')
    if 'vehicle_name' in out and not out['vehicle_name']:
        raise ApiError('name cannot be empty')
    if out.get('home_warehouse_id'):
        wh = q("SELECT warehouse_parent_city_id FROM inventory.warehouses WHERE warehouse_id = :w AND wh_type = 'own'",
               w=out['home_warehouse_id']).first()
        if not wh:
            raise ApiError('home warehouse must be a Cologic warehouse')
        out['city_id'] = wh[0]
    if out.get('agreement_line_id'):
        line = q("""SELECT h.brand_id FROM inventory.transport_agreement_lines l JOIN inventory.transport_agreements h USING (agreement_id)
                     WHERE l.line_id = :l""", l=out['agreement_line_id']).first()
        if not line:
            raise ApiError('contract line not found')
        out.setdefault('brand_id', line[0])
        out.setdefault('use_type', 'dedicated')
    return out


def _new_vehicle(vals, prefix='VH'):
    last = q("SELECT MAX(substring(vehicleid FROM '[0-9]+$')::int) FROM inventory.vehicles WHERE vehicleid ~ :rx",
             rx=f'^{prefix}-[0-9]+$').scalar() or 0
    vid = f'{prefix}-{last + 1:04d}'
    iid = q('SELECT COALESCE(MAX(vehicleiid), 0) + 1 FROM inventory.vehicles').scalar()
    city = q('SELECT city_name FROM inventory.cities WHERE city_id = :c', c=vals.get('city_id')).scalar()
    cols = dict(vals, vehicleid=vid, vehicleiid=iid, city=city, colo_created=True, active=True)
    q(f"INSERT INTO inventory.vehicles ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)})", **cols)
    return vid


@fleet_bp.route('/vehicles', methods=['POST'])
@jwt_required()
@handled
def create_vehicle():
    data = request.get_json() or {}
    vals = _veh_values(data)
    for f, label in (('vehicle_name', 'name'), ('home_warehouse_id', 'home warehouse'), ('use_type', 'use')):
        if not vals.get(f):
            raise ApiError(f'{label} is required')
    vid = _new_vehicle(vals)
    if data.get('regn_no'):
        _swap(vid, regn(data['regn_no']), _date(data.get('from_date') or date.today().isoformat(), 'from_date'))
    db.session.commit()
    return _ok(_vehicle(vid))


@fleet_bp.route('/vehicles/<path:vid>', methods=['PUT'])
@jwt_required()
@handled
def update_vehicle(vid):
    vals = _veh_values(request.get_json() or {})
    if not vals:
        raise ApiError('nothing to change')
    if vals.get('use_type') == 'pool':               # pool vehicles have no customer or contract
        vals.setdefault('brand_id', None)
        vals.setdefault('agreement_line_id', None)
    if 'city_id' in vals:
        vals['city'] = q('SELECT city_name FROM inventory.cities WHERE city_id = :c', c=vals['city_id']).scalar()
    sets = ', '.join(f'{c} = :{c}' for c in vals)
    if not q(f'UPDATE inventory.vehicles SET {sets} WHERE vehicleid = :_v', _v=vid, **vals).rowcount:
        raise ApiError('vehicle not found', 404)
    db.session.commit()
    return _ok(_vehicle(vid))


def _swap(vid, regn_no, d):
    """Put truck regn_no on vehicle vid from date d; the vehicle's current truck ends the day before."""
    if not q('SELECT 1 FROM inventory.registrations WHERE regn_no = :r', r=regn_no).first():
        raise ApiError(f'{regn_no} is not in Registrations yet: add the truck first')
    other = q("""SELECT p.vehicleid, v.vehicle_name, p.from_date, p.to_date FROM inventory.vehicle_regn_periods p
                   JOIN inventory.vehicles v USING (vehicleid)
                  WHERE p.regn_no = :r AND p.vehicleid <> :v AND (p.to_date IS NULL OR p.to_date >= :d)""",
              r=regn_no, v=vid, d=d).first()
    if other:
        raise ApiError(f'{regn_no} is on {other[1]} ({other[0]}) from {other[2]}'
                       + (f' to {other[3]}' if other[3] else '') + ': release it there first')
    cur = q('SELECT period_id, regn_no, from_date FROM inventory.vehicle_regn_periods WHERE vehicleid = :v AND to_date IS NULL',
            v=vid).first()
    if q('SELECT 1 FROM inventory.vehicle_regn_periods WHERE vehicleid = :v AND to_date IS NOT NULL AND to_date >= :d',
         v=vid, d=d).first():
        raise ApiError(f'this vehicle already had a truck on {d} or later; pick a later date')
    if cur:
        if cur[1] == regn_no:
            raise ApiError(f'{regn_no} is already on this vehicle')
        if cur[2] >= d:
            if cur[2] == d:          # same start day: a correction of today's swap
                q('UPDATE inventory.vehicle_regn_periods SET regn_no = :r WHERE period_id = :p', r=regn_no, p=cur[0])
                return
            raise ApiError(f'the current truck {cur[1]} started on {cur[2]}; the new one must start after that')
        q('UPDATE inventory.vehicle_regn_periods SET to_date = :t WHERE period_id = :p', t=d - timedelta(days=1), p=cur[0])
    q('INSERT INTO inventory.vehicle_regn_periods (vehicleid, regn_no, from_date) VALUES (:v, :r, :d)', v=vid, r=regn_no, d=d)


@fleet_bp.route('/vehicles/<path:vid>/swap', methods=['POST'])
@jwt_required()
@handled
def swap(vid):
    data = request.get_json() or {}
    _vehicle(vid)
    r = regn(data.get('regn_no'))
    if data.get('new_truck'):
        _create_registration(dict(data['new_truck'], regn_no=r))
    _swap(vid, r, _date(data.get('from_date'), 'from_date'))
    db.session.commit()
    return _ok(_vehicle(vid))


@fleet_bp.route('/vehicles/<path:vid>/release', methods=['POST'])
@jwt_required()
@handled
def release(vid):
    d = _date((request.get_json() or {}).get('to_date'), 'to_date')
    cur = q('SELECT period_id, from_date FROM inventory.vehicle_regn_periods WHERE vehicleid = :v AND to_date IS NULL', v=vid).first()
    if not cur:
        raise ApiError('this vehicle has no truck now')
    if d < cur[1]:
        raise ApiError(f'the truck started on {cur[1]}; the end date cannot be earlier')
    q('UPDATE inventory.vehicle_regn_periods SET to_date = :d WHERE period_id = :p', d=d, p=cur[0])
    db.session.commit()
    return _ok(_vehicle(vid))


@fleet_bp.route('/vehicles/<path:vid>/periods', methods=['GET'])
@jwt_required()
@handled
def periods(vid):
    return _ok(clean(rows(f"""SELECT p.period_id, p.regn_no, p.from_date, p.to_date, r.size, {SIZE_NAME} AS size_name, r.temperature,
                                     vd.name AS vendor_name,
                                     (SELECT COUNT(*) FROM inventory.colo_trips t WHERE t.trip_vehicle_id = p.vehicleid
                                         AND t.trip_date::date BETWEEN p.from_date AND COALESCE(p.to_date, '9999-12-31')) AS trips
                                FROM inventory.vehicle_regn_periods p JOIN inventory.registrations r USING (regn_no)
                                JOIN inventory.parties vd ON vd.party_id = r.owner_vendor_id
                               WHERE p.vehicleid = :v ORDER BY p.from_date DESC""", v=vid)))


@fleet_bp.route('/vehicles/hire', methods=['POST'])
@jwt_required()
@handled
def hire():
    """One-off hire: the truck (created if new) on a new ad-hoc vehicle ID named after the registration."""
    data = request.get_json() or {}
    r = regn(data.get('regn_no'))
    d = _date(data.get('from_date') or date.today().isoformat(), 'from_date')
    if not q('SELECT 1 FROM inventory.registrations WHERE regn_no = :r', r=r).first():
        _create_registration(dict(data, regn_no=r))
    if not data.get('home_warehouse_id'):
        raise ApiError('home warehouse is required')
    vid = _new_vehicle(_veh_values({'vehicle_name': data.get('vehicle_name') or f'Hire {r}',
                                    'home_warehouse_id': data['home_warehouse_id'], 'use_type': 'ad-hoc',
                                    'brand_id': data.get('brand_id')}))
    _swap(vid, r, d)
    db.session.commit()
    return _ok(_vehicle(vid))


@fleet_bp.route('/search', methods=['GET'])
@jwt_required()
@handled
def search():
    """Vehicle picker: matches name, vehicle ID, registration (as on `on`, default today) or its last digits."""
    s = re.sub(r'[\s\-.]', '', request.args.get('q', '')).upper()
    on = parse('date', request.args.get('on'), 'on') or date.today()
    found = rows(f"""
        SELECT v.vehicleid, v.vehicle_name, ci.city_name, hw.warehouse_name AS home_warehouse_name, v.use_type, b.brand_name,
               p.regn_no, {SIZE_NAME} AS size_name, r.temperature, vd.name AS vendor_name
          FROM inventory.vehicles v
          LEFT JOIN inventory.cities ci ON ci.city_id = v.city_id
          LEFT JOIN inventory.warehouses hw ON hw.warehouse_id = v.home_warehouse_id
          LEFT JOIN inventory.brands b ON b.brand_id = v.brand_id
          LEFT JOIN inventory.vehicle_regn_periods p ON p.vehicleid = v.vehicleid
                AND :on BETWEEN p.from_date AND COALESCE(p.to_date, '9999-12-31')
          LEFT JOIN inventory.registrations r ON r.regn_no = p.regn_no
          LEFT JOIN inventory.parties vd ON vd.party_id = r.owner_vendor_id
         WHERE v.active AND (:s = ''
               OR upper(regexp_replace(COALESCE(v.vehicle_name, ''), '[\\s\\-.]', '', 'g')) LIKE '%' || :s || '%'
               OR upper(regexp_replace(v.vehicleid, '[\\s\\-.]', '', 'g')) LIKE '%' || :s || '%'
               OR p.regn_no LIKE '%' || :s || '%'
               OR EXISTS (SELECT 1 FROM inventory.vehicle_regn_periods h WHERE h.vehicleid = v.vehicleid AND h.regn_no LIKE '%' || :s || '%'))
         ORDER BY (p.regn_no LIKE '%' || :s) DESC, v.vehicle_name LIMIT 30""", s=s, on=on)
    return _ok(clean(found))


# ---------------------------------------------------------------- registrations (trucks)
REG_COLS = {'owner_vendor_id': 'int', 'vehicle_type_id': 'int', 'size': 'text',   # size follows vehicle_type_id (038) 'temperature': 'text', 'make': 'text', 'model': 'text',
            'gps_device_id': 'text', 'active': 'bool'}


@fleet_bp.route('/registrations', methods=['GET'])
@jwt_required()
@handled
def list_registrations():
    return _ok(clean(rows(f"""
        SELECT r.*, {SIZE_NAME} AS size_name, vd.code AS vendor_code, vd.name AS vendor_name,
               p.vehicleid, v.vehicle_name, p.from_date AS on_vehicle_from,
               (SELECT COUNT(*) FROM inventory.vehicle_regn_periods h WHERE h.regn_no = r.regn_no) AS periods
          FROM inventory.registrations r
          JOIN inventory.parties vd ON vd.party_id = r.owner_vendor_id
          LEFT JOIN inventory.vehicle_regn_periods p ON p.regn_no = r.regn_no AND p.to_date IS NULL
          LEFT JOIN inventory.vehicles v ON v.vehicleid = p.vehicleid
         ORDER BY r.active DESC, r.regn_no""")))


def _create_registration(data):
    r = regn(data.get('regn_no'))
    vals = {k: parse(t, data[k], k) for k, t in REG_COLS.items() if k in data}
    if not vals.get('owner_vendor_id'):
        raise ApiError('owner (vendor) is required')
    if q('SELECT 1 FROM inventory.registrations WHERE regn_no = :r', r=r).first():
        raise ApiError(f'{r} is already in Registrations')
    cols = dict(vals, regn_no=r)
    q(f"INSERT INTO inventory.registrations ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)})", **cols)
    return r


@fleet_bp.route('/registrations', methods=['POST'])
@jwt_required()
@handled
def create_registration():
    r = _create_registration(request.get_json() or {})
    db.session.commit()
    return _ok(clean(rows('SELECT * FROM inventory.registrations WHERE regn_no = :r', r=r))[0])


@fleet_bp.route('/registrations/<regn_no>', methods=['PUT'])
@jwt_required()
@handled
def update_registration(regn_no):
    data = request.get_json() or {}
    vals = {k: parse(t, data[k], k) for k, t in REG_COLS.items() if k in data}
    if 'owner_vendor_id' in vals and not vals['owner_vendor_id']:
        raise ApiError('owner (vendor) cannot be empty')
    if not vals:
        raise ApiError('nothing to change')
    sets = ', '.join(f'{c} = :{c}' for c in vals)
    row = q(f'UPDATE inventory.registrations SET {sets} WHERE regn_no = :_r RETURNING *', _r=regn_no, **vals).mappings().first()
    if not row:
        raise ApiError('registration not found', 404)
    db.session.commit()
    return _ok(clean([dict(row)])[0])


# ---------------------------------------------------------------- vendors
# Vendors are parties (037: party_type vendor, party_id = 100000 + n); the GPS login is in vendor_gps_accounts.
VENDOR_ID_BASE = 100000
VENDOR_COLS = {'name': 'text', 'kind': 'text', 'registered': 'bool', 'gstin': 'text', 'pan': 'text', 'contact_name': 'text',
               'phone': 'text', 'city_id': 'int', 'payment_terms_days': 'int', 'tds_rate': 'num', 'active': 'bool'}
GPS_COLS = {'gps_portal': 'text', 'gps_login': 'text'}
PARTY_COL = {'kind': 'vendor_kind', 'registered': 'gst_registered'}        # screen field -> parties column
VENDOR_SQL = """SELECT v.party_id AS vendor_id, v.code AS vendor_code, v.name, COALESCE(v.vendor_kind, 'transporter') AS kind,
                       COALESCE(v.gst_registered, true) AS registered, v.gstin, v.pan, v.state_code, v.contact_name, v.phone,
                       v.city_id, v.payment_terms_days, v.tds_rate, g.gps_portal, g.gps_login,
                       (g.gps_password_enc IS NOT NULL) AS has_gps_password, v.active, v.party_type,
                       (SELECT COUNT(*) FROM inventory.registrations r WHERE r.owner_vendor_id = v.party_id) AS trucks
                  FROM inventory.parties v LEFT JOIN inventory.vendor_gps_accounts g ON g.party_id = v.party_id
                 WHERE v.party_type IN ('vendor', 'both')"""


def _vendor_values(data):
    from admin_api import check_tax_ids
    vals = {k: parse(t, data[k], k) for k, t in VENDOR_COLS.items() if k in data}
    gps = {k: parse(t, data[k], k) for k, t in GPS_COLS.items() if k in data}
    if vals.get('kind') and vals['kind'] not in ('own', 'transporter', 'individual'):
        raise ApiError('kind must be own, transporter or individual')
    if 'name' in vals and not vals['name']:
        raise ApiError('name cannot be empty')
    check_tax_ids(vals)
    return {PARTY_COL.get(k, k): v for k, v in vals.items()}, gps


def _save_gps(pid, gps):
    if gps:
        cols = list(gps)
        q(f"""INSERT INTO inventory.vendor_gps_accounts (party_id, {', '.join(cols)}) VALUES (:_p, {', '.join(':' + c for c in cols)})
              ON CONFLICT (party_id) DO UPDATE SET {', '.join(f'{c} = EXCLUDED.{c}' for c in cols)}, updated_at = now()""", _p=pid, **gps)


def _vendor(pid):
    r = clean(rows(VENDOR_SQL + ' AND v.party_id = :i', i=pid))
    if not r:
        raise ApiError('vendor not found', 404)
    return r[0]


@fleet_bp.route('/vendors', methods=['GET'])
@jwt_required()
@handled
def list_vendors():
    return _ok(clean(rows(VENDOR_SQL + ' ORDER BY v.active DESC, v.code')))


@fleet_bp.route('/vendors', methods=['POST'])
@jwt_required()
@handled
def create_vendor():
    vals, gps = _vendor_values(request.get_json() or {})
    if not vals.get('name'):
        raise ApiError('name is required')
    q("SELECT pg_advisory_xact_lock(hashtext('inventory.parties.vendor_id'))")
    last = q("SELECT MAX(substring(code FROM 2)::int) FROM inventory.parties WHERE code ~ '^V[0-9]+$' "
             "AND code <> 'V999'").scalar() or 0          # V999 = "Owner not recorded"
    pid = q('SELECT GREATEST(:b, COALESCE(MAX(party_id), :b)) + 1 FROM inventory.parties WHERE party_id > :b', b=VENDOR_ID_BASE).scalar()
    vals = dict({'vendor_kind': 'transporter', 'gst_registered': True, 'active': True}, **vals,
                party_id=pid, party_type='vendor', code=f'V{last + 1:03d}', colo_created=True)
    q(f"INSERT INTO inventory.parties ({', '.join(vals)}) VALUES ({', '.join(':' + c for c in vals)})", **vals)
    _save_gps(pid, gps)
    db.session.commit()
    return _ok(_vendor(pid))


@fleet_bp.route('/vendors/<int:vendor_id>', methods=['PUT'])
@jwt_required()
@handled
def update_vendor(vendor_id):
    vals, gps = _vendor_values(request.get_json() or {})
    if not vals and not gps:
        raise ApiError('nothing to change')
    _vendor(vendor_id)
    if vals:
        sets = ', '.join(f'{c} = :{c}' for c in vals)
        q(f'UPDATE inventory.parties SET {sets}, updated_at = now() WHERE party_id = :_i', _i=vendor_id, **vals)
    _save_gps(vendor_id, gps)
    db.session.commit()
    return _ok(_vendor(vendor_id))


def _fernet():
    secret = os.environ.get('SECRET_KEY') or os.environ.get('JWT_SECRET_KEY')
    if not secret:
        raise ApiError('the server has no SECRET_KEY to encrypt with', 500)
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(('gps:' + secret).encode()).digest()))


@fleet_bp.route('/vendors/<int:vendor_id>/gps-password', methods=['PUT'])
@jwt_required()
@handled
def set_gps_password(vendor_id):
    pw = (request.get_json() or {}).get('password')
    enc = _fernet().encrypt(pw.encode()).decode() if pw else None
    _vendor(vendor_id)
    q("""INSERT INTO inventory.vendor_gps_accounts (party_id, gps_password_enc) VALUES (:i, :e)
          ON CONFLICT (party_id) DO UPDATE SET gps_password_enc = EXCLUDED.gps_password_enc, updated_at = now()""", e=enc, i=vendor_id)
    db.session.commit()
    return _ok({'has_gps_password': enc is not None})


@fleet_bp.route('/vendors/<int:vendor_id>/gps-password', methods=['GET'])
@jwt_required()
@handled
def get_gps_password(vendor_id):
    enc = q('SELECT gps_password_enc FROM inventory.vendor_gps_accounts WHERE party_id = :i', i=vendor_id).scalar()
    if not enc:
        raise ApiError('no GPS password saved', 404)
    try:
        return _ok({'password': _fernet().decrypt(enc.encode()).decode()})
    except InvalidToken:
        raise ApiError('the saved password cannot be read (the server key changed); save it again')
