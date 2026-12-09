"""Billing stage 1: transaction records. Mounted at /api/v1/billing. Logic in services/billing.py; design docs/billing_design.md.
  GET  /options                               customers, warehouses, add-ons, settings (UPI)
  GET  /txns?type=&month=&status=&source=&q=  transactions (transport + storage)
  GET  /txns/<type>/<id>                      header, lines, movements, trip
  POST /txns/<type>                           a manual transaction (customer, warehouse, date, note)
  POST /txns/<type>/<id>/lines                add an add-on (addon_code, qty, rate | amount) or an other line (description, qty, rate)
  DELETE /txns/<type>/<id>/lines/<line_id>    remove a line you added (not the main / contract / trip lines)
  POST /txns/<type>/<id>/status               draft | completed | cancelled
  GET  /txns/<type>/<id>/share                UPI QR, WhatsApp / email links
  GET  /seed?month=, POST /seed               contract lines for a month / seed the picked ones (refresh rebuilds; dry_run previews)
  GET  /movements?month=, POST /movements     inward / outward at our warehouses
  GET  /storage-open?brand_id=&warehouse_id=  storage transactions a movement can be booked under
  GET  /revenue?month=                        accrued revenue, day by day
  POST /capture-trips                         bring distribution trips since the billing start date up to date
"""
from datetime import date

from flask import Blueprint, request
from flask_jwt_extended import jwt_required

from admin_api import ApiError, _ok, db, handled, jsonable, parse, q, rows
from models import user_label
from flask_jwt_extended import get_jwt_identity
from services import billing as B

billing_bp = Blueprint('billing', __name__)


def who():
    return user_label(get_jwt_identity())


def J(r):
    return {k: jsonable(v) for k, v in r.items()} if r else r


def kind_of(t):
    if t not in ('transport', 'storage'):
        raise ApiError('type must be transport or storage', 404)
    return t


def run(fn, *a, **k):
    try:
        return fn(*a, **k)
    except B.BillingError as e:
        db.session.rollback()
        raise ApiError(str(e))


@billing_bp.route('/options', methods=['GET'])
@jwt_required()
@handled
def options():
    return _ok({
        'customers': rows("""SELECT brand_id, brand_name, customer_code FROM inventory.brands WHERE active IS NOT FALSE
                             ORDER BY brand_name"""),
        'warehouses': rows("""SELECT w.warehouse_id, w.warehouse_name, c.city_name, w.warehouse_parent_city_id AS city_id
                              FROM inventory.warehouses w LEFT JOIN inventory.cities c ON c.city_id = w.warehouse_parent_city_id
                              WHERE w.wh_type = 'own' ORDER BY c.city_name, w.warehouse_id"""),
        'transport_addons': rows("SELECT code, name, unit FROM inventory.transport_addons WHERE is_active ORDER BY code"),
        'storage_addons': rows("SELECT code, name, unit FROM inventory.warehouse_addons WHERE is_active ORDER BY code"),
        'upi_id': B.setting('BILLING_UPI_ID'), 'billing_start': B.billing_start().isoformat(),
        'pallets_per_full_load': float(B.pallets_per_load()),
    })


TXN_SQL = """
SELECT h.txn_id, h.txn_no, h.source, h.status, h.brand_id, b.brand_name, b.customer_code, h.agreement_id, a.code AS agreement_code,
       a.is_standard, a.payment_terms, h.agreement_line_id, l.agreement_no, h.period_month, {date_col} AS on_date, h.amount, h.card_rate,
       h.note, h.warehouse_id, w.warehouse_name, c.city_name, h.created_at, h.completed_at, h.created_by, {extra}
       (SELECT count(*) FROM inventory.{lines} x WHERE x.txn_id = h.txn_id) AS line_count
  FROM inventory.{head} h JOIN inventory.brands b ON b.brand_id = h.brand_id
  JOIN inventory.{ag} a ON a.agreement_id = h.agreement_id
  LEFT JOIN inventory.{al} l ON l.line_id = h.agreement_line_id
  LEFT JOIN inventory.warehouses w ON w.warehouse_id = h.warehouse_id
  LEFT JOIN inventory.cities c ON c.city_id = COALESCE(h.city_id, w.warehouse_parent_city_id)
"""


def txn_sql(kind):
    head, lines, _p, ag, al = B.TABLES[kind]
    if kind == 'transport':
        return TXN_SQL.format(date_col='h.service_date', extra='h.transport_trip_id, h.trip_id, NULL::date AS end_date,', lines=lines,
                              head=head, ag=ag, al=al)
    return TXN_SQL.format(date_col='h.start_date', extra='NULL::int AS transport_trip_id, NULL::int AS trip_id, h.end_date,', lines=lines,
                          head=head, ag=ag, al=al)


@billing_bp.route('/txns', methods=['GET'])
@jwt_required()
@handled
def list_txns():
    a = request.args
    kinds = [a['type']] if a.get('type') in ('transport', 'storage') else ['transport', 'storage']
    where, p = ['TRUE'], {}
    if a.get('month'):
        p['m'] = B.month_start(a['month'])
        where.append('(h.period_month = :m)')
    if a.get('status'):
        where.append('h.status = :st')
        p['st'] = a['status']
    if a.get('source'):
        where.append('h.source = :src')
        p['src'] = a['source']
    if a.get('brand_id'):
        where.append('h.brand_id = :b')
        p['b'] = int(a['brand_id'])
    if a.get('q'):
        where.append("(h.txn_no ILIKE :q OR b.brand_name ILIKE :q OR h.note ILIKE :q OR a.code ILIKE :q OR l.agreement_no ILIKE :q "
                     "OR b.customer_code ILIKE :q)")
        p['q'] = f"%{a['q'].strip()}%"
    out = []
    for k in kinds:
        if k == 'storage':
            for (t,) in q("SELECT txn_id FROM inventory.storage_txns WHERE source = 'inward' AND status = 'draft'"):
                B.retotal('storage', t)
        for r in rows(txn_sql(k) + ' WHERE ' + ' AND '.join(where) + ' ORDER BY h.period_month DESC, h.txn_id DESC LIMIT 500', **p):
            r['type'] = k
            out.append(J(r))
    db.session.commit()
    out.sort(key=lambda r: (r['period_month'] or '', r['txn_no']), reverse=True)
    return _ok(out)


def _detail(kind, tid):
    h = rows(txn_sql(kind) + ' WHERE h.txn_id = :t', t=tid)
    if not h:
        raise ApiError('transaction not found', 404)
    h = J(h[0])
    h['type'] = kind
    _head, lines, *_ = B.TABLES[kind]
    h['lines'] = [J(r) for r in rows(f"""
        SELECT l.*, ch.txn_no AS covered_by_txn_no, ch.txn_id AS covered_by_txn_id, c.ref AS covered_by_ref, c.qty AS covered_by_committed,
               (SELECT COALESCE(sum(u.covered_qty), 0) FROM inventory.{lines} u WHERE u.covered_by_line_id = l.line_id) AS used_qty,
               (SELECT count(*) FROM inventory.{lines} u WHERE u.covered_by_line_id = l.line_id) AS used_lines
          FROM inventory.{lines} l LEFT JOIN inventory.{lines} c ON c.line_id = l.covered_by_line_id
          LEFT JOIN inventory.{_head} ch ON ch.txn_id = c.txn_id
         WHERE l.txn_id = :t ORDER BY l.line_id""", t=tid)]
    h['covering'] = [J(r) for r in rows(f"""
        SELECT u.line_id, u.covered_by_line_id, u.description, u.qty, u.covered_qty, u.amount, u.rate_source, t.txn_no, t.txn_id
          FROM inventory.{lines} u JOIN inventory.{lines} c ON c.line_id = u.covered_by_line_id JOIN inventory.{_head} t ON t.txn_id = u.txn_id
         WHERE c.txn_id = :t ORDER BY t.txn_no, u.line_id""", t=tid)]
    if kind == 'storage':
        h['movements'] = [J(r) for r in rows("""SELECT m.*, w.warehouse_name FROM inventory.material_movements m
                                                JOIN inventory.warehouses w ON w.warehouse_id = m.warehouse_id
                                                WHERE m.storage_txn_id = :t ORDER BY m.movement_date, m.movement_id""", t=tid)]
    else:
        h['transport_trips'] = [J(r) for r in rows("""
            SELECT t.trip_id, t.trip_no, t.stage, t.pickup_date, t.started_at, t.ended_at, t.regn_no, f.name AS from_name, d.name AS to_name
              FROM inventory.transport_trips t JOIN inventory.locations f ON f.location_id = t.from_location_id
              JOIN inventory.locations d ON d.location_id = t.to_location_id
             WHERE t.txn_id = :t OR t.trip_id = :tt ORDER BY t.trip_id""", t=tid, tt=h.get('transport_trip_id') or 0)]
    return h


@billing_bp.route('/txns/<t>/<int:tid>', methods=['GET'])
@jwt_required()
@handled
def get_txn(t, tid):
    k = kind_of(t)
    B.retotal(k, tid)
    db.session.commit()
    return _ok(_detail(k, tid))


@billing_bp.route('/txns/<t>', methods=['POST'])
@jwt_required()
@handled
def create_manual(t):
    k = kind_of(t)
    d = request.get_json() or {}
    brand, wh = parse('int', d.get('brand_id'), 'customer'), parse('int', d.get('warehouse_id'), 'warehouse')
    if not brand or not wh:
        raise ApiError('customer and warehouse are required')
    on = parse('date', d.get('date'), 'date') or date.today()
    ag = run(B.agreement_for, k, brand, wh, user=who())
    extra = {'service_date': on} if k == 'transport' else {'start_date': on}
    tid = run(B.create_txn, k, source='manual', brand_id=brand, agreement_id=ag, period_month=B.month_start(on), warehouse_id=wh,
              city_id=B.city_of(wh), note=(d.get('note') or '').strip() or None, user=who(), **extra)
    db.session.commit()
    return _ok(_detail(k, tid))


@billing_bp.route('/txns/<t>/<int:tid>/lines', methods=['POST'])
@jwt_required()
@handled
def add_line(t, tid):
    k = kind_of(t)
    d = request.get_json() or {}
    qty = parse('num', d.get('qty'), 'quantity') or 1
    rate, amount = parse('num', d.get('rate'), 'rate'), parse('num', d.get('amount'), 'amount')
    if d.get('addon_code'):
        run(B.add_addon, k, tid, d['addon_code'], qty=qty, rate=rate, amount=amount, note=(d.get('note') or '').strip() or None, user=who())
    else:
        desc = (d.get('description') or '').strip()
        if not desc:
            raise ApiError('Say what the line is for.')
        h = rows(f'SELECT status FROM inventory.{B.TABLES[k][0]} WHERE txn_id = :t', t=tid)
        if not h or h[0]['status'] == 'cancelled':
            raise ApiError('This transaction is cancelled or missing.')
        run(B.add_line, k, tid, line_kind='other', description=desc, qty=qty, rate=rate or 0, amount=amount, unit=d.get('unit') or None,
            rate_source='manual' if amount is None else 'actuals', user=who())
    db.session.commit()
    return _ok(_detail(k, tid))


@billing_bp.route('/txns/<t>/<int:tid>/lines/<int:lid>/cover', methods=['POST'])
@jwt_required()
@handled
def cover(t, tid, lid):
    """Charge a line against the contract month it falls in (covered / over the committed quantity)."""
    k = kind_of(t)
    _h, lines, *_ = B.TABLES[k]
    if not rows(f'SELECT 1 FROM inventory.{lines} WHERE line_id = :l AND txn_id = :t', l=lid, t=tid):
        raise ApiError('line not found', 404)
    r = run(B.cover_line, k, lid, who())
    db.session.commit()
    return _ok(r or {'note': 'No contract in force for this line (or it is already charged against one): it stays as priced.'})


@billing_bp.route('/txns/<t>/<int:tid>/lines/<int:lid>', methods=['DELETE'])
@jwt_required()
@handled
def remove_line(t, tid, lid):
    k = kind_of(t)
    _h, lines, *_ = B.TABLES[k]
    ln = rows(f'SELECT line_kind FROM inventory.{lines} WHERE line_id = :l AND txn_id = :t', l=lid, t=tid)
    if not ln:
        raise ApiError('line not found', 404)
    if ln[0]['line_kind'] not in ('addon', 'other'):
        raise ApiError('Only add-ons and other lines you added can be removed; the trip / contract lines follow their source.')
    q(f'DELETE FROM inventory.{lines} WHERE line_id = :l', l=lid)
    B.retotal(k, tid)
    db.session.commit()
    return _ok(_detail(k, tid))


@billing_bp.route('/txns/<t>/<int:tid>/status', methods=['POST'])
@jwt_required()
@handled
def set_status(t, tid):
    k = kind_of(t)
    st = (request.get_json() or {}).get('status')
    run(B.set_status, k, tid, st, who())
    db.session.commit()
    return _ok(_detail(k, tid))


@billing_bp.route('/txns/<t>/<int:tid>/share', methods=['GET'])
@jwt_required()
@handled
def share(t, tid):
    return _ok(run(B.share, kind_of(t), tid))


@billing_bp.route('/seed', methods=['GET'])
@jwt_required()
@handled
def seed_list():
    month = request.args.get('month') or date.today().isoformat()
    return _ok({'month': B.month_start(month).isoformat(), 'lines': [J(r) for r in B.seed_candidates(month)]})


@billing_bp.route('/seed', methods=['POST'])
@jwt_required()
@handled
def seed_run():
    d = request.get_json() or {}
    month = d.get('month')
    picks = d.get('picks') or []
    if not month or not picks:
        raise ApiError('Pick a month and at least one contract line.')
    made = run(B.seed_month, month, picks, who(), bool(d.get('refresh')))
    if d.get('dry_run'):
        db.session.rollback()
        return _ok({'would_create': len(made), 'dry_run': True})
    db.session.commit()
    return _ok({'created': made})


@billing_bp.route('/movements', methods=['GET'])
@jwt_required()
@handled
def movements():
    a = request.args
    p, where = {}, ['TRUE']
    if a.get('month'):
        m = B.month_start(a['month'])
        p.update(m=m, e=B.month_end(m))
        where.append('m.movement_date BETWEEN :m AND :e')
    if a.get('q'):
        where.append('(b.brand_name ILIKE :q OR m.lr_no ILIKE :q OR t.txn_no ILIKE :q)')
        p['q'] = f"%{a['q'].strip()}%"
    return _ok([J(r) for r in rows(f"""
        SELECT m.*, b.brand_name, w.warehouse_name, t.txn_no, t.source AS txn_source, t.status AS txn_status
          FROM inventory.material_movements m JOIN inventory.brands b ON b.brand_id = m.brand_id
          JOIN inventory.warehouses w ON w.warehouse_id = m.warehouse_id JOIN inventory.storage_txns t ON t.txn_id = m.storage_txn_id
         WHERE {' AND '.join(where)} ORDER BY m.movement_date DESC, m.movement_id DESC LIMIT 500""", **p)])


@billing_bp.route('/storage-open', methods=['GET'])
@jwt_required()
@handled
def storage_open():
    b, w = request.args.get('brand_id'), request.args.get('warehouse_id')
    if not b or not w:
        return _ok([])
    return _ok([J(r) for r in rows("""
        SELECT t.txn_id, t.txn_no, t.source, t.period_month, t.status, t.amount, l.agreement_no
          FROM inventory.storage_txns t LEFT JOIN inventory.warehouse_agreement_lines l ON l.line_id = t.agreement_line_id
         WHERE t.brand_id = :b AND t.warehouse_id = :w AND t.status <> 'cancelled'
           AND (t.source <> 'contract_month' OR t.period_month >= date_trunc('month', CURRENT_DATE) - interval '1 month')
         ORDER BY t.period_month DESC, t.txn_id DESC LIMIT 30""", b=int(b), w=int(w))])


@billing_bp.route('/movements', methods=['POST'])
@jwt_required()
@handled
def add_movement():
    d = request.get_json() or {}
    for f in ('full_loads', 'pallets', 'cft'):
        d[f] = parse('num', d.get(f), f)
    for f in ('packages', 'boxes', 'brand_id', 'warehouse_id', 'storage_txn_id', 'primary_order_id', 'warehouse_order_id',
              'transport_trip_id'):
        d[f] = parse('int', d.get(f), f)
    res = run(B.record_movement, d, who())
    db.session.commit()
    return _ok({**res, 'txn': _detail('storage', res['storage_txn_id'])})


@billing_bp.route('/revenue', methods=['GET'])
@jwt_required()
@handled
def revenue():
    month = request.args.get('month') or date.today().isoformat()
    cur = B.revenue(month)
    m = B.month_start(month)
    prev_m = (m.replace(day=1) - __import__('datetime').timedelta(days=1)).replace(day=1)
    prev = B.revenue(prev_m)
    db.session.commit()
    return _ok({'current': cur, 'previous': {'month': prev['month'], 'total': prev['total'], 'days': prev['days']}})


@billing_bp.route('/capture-trips', methods=['POST'])
@jwt_required()
@handled
def capture_trips():
    n = run(B.capture_distribution_trips, None, who())
    db.session.commit()
    return _ok({'trips': n})
