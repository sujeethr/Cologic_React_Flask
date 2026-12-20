"""
Billing › Usage on contracting v2 (migration 044; services/usage.py). Mounted at /api/v1/admin/usage. Read-only: usage is built
from trips (End on the Trip Board, the trip sheet import, duplicate decisions, syncs), never typed in here.

GET /?month=YYYY-MM&party_id=&flag=   main usage rows of the month with their extras under them; flag: diff (sheet amount differs
                                      from the price book) | noitem (no Price Book item) | nocost | noamount
GET /summary?month=YYYY-MM            per customer: trips, extras, sell, cost, margin, flags
"""
from datetime import date

from flask import Blueprint, request
from flask_jwt_extended import jwt_required

from admin_api import ApiError, _ok, clean, handled, rows

usage_bp = Blueprint('usage', __name__)

FLAGS = {'diff': 'u.book_amount IS NOT NULL AND u.sell_amount IS DISTINCT FROM u.book_amount',
         'noitem': 'u.item_id IS NULL', 'nocost': 'u.buy_amount IS NULL', 'noamount': 'u.sell_amount IS NULL'}


def _month():
    m = request.args.get('month') or date.today().strftime('%Y-%m')
    try:
        first = date.fromisoformat(m + '-01')
    except ValueError:
        raise ApiError('month must be YYYY-MM')
    nxt = date(first.year + first.month // 12, first.month % 12 + 1, 1)
    return first, nxt


ROW_SQL = """
    SELECT u.*, p.name AS party_name, p.code AS party_code, i.code AS item_code, i.name AS item_name, v.name AS vendor_name,
           t.trip_no, t.kind AS trip_kind, t.source AS trip_source, al.code AS sell_line_code
      FROM inventory.usage u
      JOIN inventory.parties p ON p.party_id = u.party_id
      LEFT JOIN inventory.items i ON i.item_id = u.item_id
      LEFT JOIN inventory.parties v ON v.party_id = u.vendor_id
      LEFT JOIN inventory.colo_trips t ON t.trip_id = u.trip_id
      LEFT JOIN inventory.agreement_lines al ON al.line_id = u.sell_line_id"""


@usage_bp.route('', methods=['GET'])
@usage_bp.route('/', methods=['GET'])
@jwt_required()
@handled
def list_usage():
    first, nxt = _month()
    party = request.args.get('party_id') or None
    flag = request.args.get('flag') or ''
    if flag and flag not in FLAGS:
        raise ApiError('flag must be diff, noitem, nocost or noamount')
    mains = clean(rows(ROW_SQL + f"""
        WHERE u.parent_usage_id IS NULL AND u.status <> 'cancelled' AND u.usage_date >= :f AND u.usage_date < :n
          AND (CAST(:p AS integer) IS NULL OR u.party_id = CAST(:p AS integer)) {('AND ' + FLAGS[flag]) if flag else ''}
        ORDER BY u.usage_date, p.name, u.usage_id""", f=first, n=nxt, p=party))
    ids = [m['usage_id'] for m in mains]
    kids = clean(rows(ROW_SQL + ' WHERE u.parent_usage_id = ANY(:ids) ORDER BY u.usage_id', ids=ids)) if ids else []
    for m in mains:
        m['extras'] = [k for k in kids if k['parent_usage_id'] == m['usage_id']]
        m['extras_sell'] = sum(k['sell_amount'] or 0 for k in m['extras'])
        m['extras_buy'] = sum(k['buy_amount'] or 0 for k in m['extras'])
    return _ok(mains)


@usage_bp.route('/summary', methods=['GET'])
@jwt_required()
@handled
def summary():
    first, nxt = _month()
    return _ok(clean(rows(f"""
        SELECT u.party_id, p.name AS party_name, p.code AS party_code,
               count(*) FILTER (WHERE u.parent_usage_id IS NULL) AS trips,
               count(*) FILTER (WHERE u.parent_usage_id IS NOT NULL) AS extras,
               COALESCE(sum(u.sell_amount), 0) AS sell, COALESCE(sum(u.buy_amount), 0) AS cost,
               COALESCE(sum(u.sell_amount), 0) - COALESCE(sum(u.buy_amount), 0) AS margin,
               count(*) FILTER (WHERE u.parent_usage_id IS NULL AND {FLAGS['diff']}) AS diff,
               count(*) FILTER (WHERE u.parent_usage_id IS NULL AND {FLAGS['noitem']}) AS noitem,
               count(*) FILTER (WHERE u.parent_usage_id IS NULL AND {FLAGS['nocost']}) AS nocost,
               count(*) FILTER (WHERE u.parent_usage_id IS NULL AND {FLAGS['noamount']}) AS noamount
          FROM inventory.usage u JOIN inventory.parties p ON p.party_id = u.party_id
         WHERE u.status <> 'cancelled' AND u.usage_date >= :f AND u.usage_date < :n
         GROUP BY 1, 2, 3 ORDER BY sell DESC""", f=first, n=nxt)))
