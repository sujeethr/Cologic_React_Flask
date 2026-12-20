"""
Billing › Vendor bills and Vendor accounts on contracting v2 (migration 046; services/payables.py). Mounted at /api/v1/admin/payables.

GET  /bills?month=&status=&party_id=        vendor bills of the month (by period) with what is left to pay
POST /build {month, party_id?}              re-price trip costs from vendor agreements, rebuild the month's DRAFT bills
GET  /bills/<id>                            header, lines (each with its trips), payments knocked off, balance
PUT  /bills/<id> {bill_date (draft), vendor_bill_no, vendor_bill_date, vendor_amount, note}
POST /bills/<id>/lines {description, amount, qty?, rate?}   an 'other' line on a draft (negative = a deduction)
DELETE /bill-lines/<id>                     a draft's line (its trips are freed)
POST /bills/<id>/approve                    number VB/26-27/0001, due date
POST /bills/<id>/cancel {reason}            approved -> cancelled (nothing paid against it); its trips are free to bill again
GET  /payments?party_id=  POST /payments {party_id, payment_date, amount, mode, reference, note, allocations? | auto_allocate}
POST /payments/<id>/allocate {allocations | auto}   DELETE /bill-allocations/<id>   POST /payments/<id>/cancel
GET  /ledger?party_id=                      the vendor's account: bills (credit) and payments (debit), running balance = what we owe
GET  /outstanding                           per vendor: owed, ageing by due date, not knocked off
"""
from datetime import date

from flask import Blueprint, request
from flask_jwt_extended import jwt_required

from admin_api import ApiError, _ok, clean, handled, parse, q, rows
from models import db
from services import payables as P

payables_bp = Blueprint('payables', __name__)


def _who():
    from transport_api import me_label
    return me_label()


def _run(fn, *a, **k):
    try:
        return fn(*a, **k)
    except P.PayablesError as e:
        db.session.rollback()
        raise ApiError(str(e))


BILL_SQL = """
    SELECT b.*, p.name AS party_name, p.code AS party_code, a.code AS agreement_code, c.city_name,
           COALESCE(bb.balance, CASE WHEN b.status = 'approved' THEN b.total END) AS balance,
           CASE WHEN b.vendor_amount IS NOT NULL THEN b.vendor_amount - b.total END AS difference,
           (SELECT count(*) FROM inventory.vendor_bill_lines l WHERE l.bill_id = b.bill_id) AS lines
      FROM inventory.vendor_bills b
      JOIN inventory.parties p ON p.party_id = b.party_id
      LEFT JOIN inventory.agreements a ON a.agreement_id = b.agreement_id
      LEFT JOIN inventory.cities c ON c.city_id = b.city_id
      LEFT JOIN inventory.bill_balances bb ON bb.bill_id = b.bill_id"""


@payables_bp.route('/bills', methods=['GET'])
@jwt_required()
@handled
def list_bills():
    first, last = _run(P.month_bounds, request.args.get('month') or date.today().strftime('%Y-%m'))
    return _ok(clean(rows(BILL_SQL + """
        WHERE b.period_from <= :t AND b.period_to >= :f AND (:s = '' OR b.status = :s)
          AND (CAST(:p AS integer) IS NULL OR b.party_id = CAST(:p AS integer))
        ORDER BY p.name, b.period_from, b.bill_id""", f=first, t=last, s=request.args.get('status') or '',
                          p=request.args.get('party_id') or None)))


@payables_bp.route('/build', methods=['POST'])
@jwt_required()
@handled
def build():
    d = request.get_json() or {}
    out = _run(P.build_month, d.get('month'), parse('int', d.get('party_id'), 'vendor'), _who())
    db.session.commit()
    return _ok(out)


def _bill(bid):
    h = rows(BILL_SQL + ' WHERE b.bill_id = :b', b=bid)
    if not h:
        raise ApiError('bill not found', 404)
    h = clean(h)[0]
    lines = clean(rows("""SELECT l.*, i.code AS item_code FROM inventory.vendor_bill_lines l LEFT JOIN inventory.items i ON i.item_id = l.item_id
                           WHERE l.bill_id = :b ORDER BY l.line_no""", b=bid))
    usage = clean(rows("""SELECT u.usage_id, u.vendor_bill_line_id, u.usage_date, u.description, u.qty, u.buy_amount, u.buy_source,
                                 u.sell_amount, t.trip_no, pc.name AS customer
                            FROM inventory.usage u LEFT JOIN inventory.colo_trips t ON t.trip_id = u.trip_id
                            LEFT JOIN inventory.parties pc ON pc.party_id = u.party_id
                           WHERE u.vendor_bill_line_id IN (SELECT line_id FROM inventory.vendor_bill_lines WHERE bill_id = :b)
                           ORDER BY u.usage_date, u.usage_id""", b=bid))
    for ln in lines:
        ln['usage'] = [u for u in usage if u['vendor_bill_line_id'] == ln['line_id']]
    h['lines'] = lines
    h['allocations'] = clean(rows("""SELECT a.*, p.payment_no, p.payment_date, p.status AS payment_status FROM inventory.bill_allocations a
                                       JOIN inventory.payments p ON p.payment_id = a.payment_id WHERE a.bill_id = :b
                                      ORDER BY a.allocation_id""", b=bid))
    return h


@payables_bp.route('/bills/<int:bid>', methods=['GET'])
@jwt_required()
@handled
def get_bill(bid):
    return _ok(_bill(bid))


def _status(bid):
    r = rows('SELECT status FROM inventory.vendor_bills WHERE bill_id = :b FOR UPDATE', b=bid)
    if not r:
        raise ApiError('bill not found', 404)
    return r[0]['status']


@payables_bp.route('/bills/<int:bid>', methods=['PUT'])
@jwt_required()
@handled
def edit_bill(bid):
    st = _status(bid)
    d = request.get_json() or {}
    if st == 'cancelled':
        raise ApiError('This bill is cancelled.')
    if 'bill_date' in d:
        if st != 'draft':
            raise ApiError('The bill date changes only on a draft.')
        q('UPDATE inventory.vendor_bills SET bill_date = :d WHERE bill_id = :b', d=parse('date', d['bill_date'], 'bill date'), b=bid)
    for k, t in (('vendor_bill_no', 'text'), ('vendor_bill_date', 'date'), ('vendor_amount', 'num'), ('note', 'text')):
        if k in d:
            v = parse(t, d[k], k.replace('_', ' '))
            if k == 'vendor_amount' and v is not None and v < 0:
                raise ApiError("the vendor's amount cannot be negative")
            q(f'UPDATE inventory.vendor_bills SET {k} = :v, updated_at = now() WHERE bill_id = :b', v=v, b=bid)
    db.session.commit()
    return _ok(_bill(bid))


@payables_bp.route('/bills/<int:bid>/lines', methods=['POST'])
@jwt_required()
@handled
def add_line(bid):
    if _status(bid) != 'draft':
        raise ApiError('Only a draft bill can be changed.')
    d = request.get_json() or {}
    amount = parse('num', d.get('amount'), 'amount')
    if not (d.get('description') or '').strip() or amount is None:
        raise ApiError('a line needs a description and an amount (negative = a deduction)')
    n = q('SELECT COALESCE(max(line_no), 0) + 1 FROM inventory.vendor_bill_lines WHERE bill_id = :b', b=bid).scalar()
    q("""INSERT INTO inventory.vendor_bill_lines (bill_id, line_no, kind, description, qty, rate, amount)
         VALUES (:b, :n, 'other', :d, :q, :r, :a)""", b=bid, n=n, d=d['description'].strip(), q=parse('num', d.get('qty'), 'qty'),
      r=parse('num', d.get('rate'), 'rate'), a=amount)
    P.total(bid)
    db.session.commit()
    return _ok(_bill(bid))


@payables_bp.route('/bill-lines/<int:lid>', methods=['DELETE'])
@jwt_required()
@handled
def delete_line(lid):
    r = rows('SELECT bill_id FROM inventory.vendor_bill_lines WHERE line_id = :l', l=lid)
    if not r:
        raise ApiError('line not found', 404)
    bid = r[0]['bill_id']
    if _status(bid) != 'draft':
        raise ApiError('Only a draft bill can be changed.')
    q('UPDATE inventory.usage SET vendor_bill_line_id = NULL WHERE vendor_bill_line_id = :l', l=lid)
    q('DELETE FROM inventory.vendor_bill_lines WHERE line_id = :l', l=lid)
    P.total(bid)
    db.session.commit()
    return _ok(_bill(bid))


@payables_bp.route('/bills/<int:bid>/approve', methods=['POST'])
@jwt_required()
@handled
def approve(bid):
    no = _run(P.approve, bid, _who())
    db.session.commit()
    return _ok(_bill(bid), message=f'Approved {no}')


@payables_bp.route('/bills/<int:bid>/cancel', methods=['POST'])
@jwt_required()
@handled
def cancel(bid):
    _run(P.cancel, bid, (request.get_json() or {}).get('reason'), _who())
    db.session.commit()
    return _ok(_bill(bid))


# ---------------------------------------------------------------- payments
@payables_bp.route('/payments', methods=['GET'])
@jwt_required()
@handled
def list_payments():
    out = clean(rows("""SELECT pm.*, p.name AS party_name,
                               COALESCE((SELECT sum(a.amount) FROM inventory.bill_allocations a WHERE a.payment_id = pm.payment_id), 0) AS allocated,
                               (SELECT json_agg(json_build_object('allocation_id', a.allocation_id, 'bill_id', a.bill_id,
                                       'bill_no', b.bill_no, 'amount', a.amount) ORDER BY a.allocation_id)
                                  FROM inventory.bill_allocations a JOIN inventory.vendor_bills b ON b.bill_id = a.bill_id
                                 WHERE a.payment_id = pm.payment_id) AS allocations
                          FROM inventory.payments pm JOIN inventory.parties p ON p.party_id = pm.party_id
                         WHERE (CAST(:p AS integer) IS NULL OR pm.party_id = CAST(:p AS integer))
                         ORDER BY pm.payment_date DESC, pm.payment_id DESC LIMIT 500""", p=request.args.get('party_id') or None))
    for r in out:
        r['unallocated'] = round((r['amount'] or 0) - (r['allocated'] or 0), 2) if r['status'] == 'active' else 0
    return _ok(out)


@payables_bp.route('/payments', methods=['POST'])
@jwt_required()
@handled
def new_payment():
    d = dict(request.get_json() or {})
    d['party_id'] = parse('int', d.get('party_id'), 'vendor')
    d['payment_date'] = parse('date', d.get('payment_date'), 'payment date') or date.today()
    pid = _run(P.new_payment, d, _who())
    db.session.commit()
    return _ok({'payment_id': pid, 'payment_no': q('SELECT payment_no FROM inventory.payments WHERE payment_id = :p', p=pid).scalar()})


@payables_bp.route('/payments/<int:pid>/allocate', methods=['POST'])
@jwt_required()
@handled
def allocate(pid):
    d = request.get_json() or {}
    left = _run(P.auto_allocate, pid, _who()) if d.get('auto') else _run(P.allocate, pid, d.get('allocations') or [], _who())
    db.session.commit()
    return _ok({'unallocated': float(left or 0)})


@payables_bp.route('/bill-allocations/<int:aid>', methods=['DELETE'])
@jwt_required()
@handled
def delete_allocation(aid):
    if not q('DELETE FROM inventory.bill_allocations WHERE allocation_id = :a', a=aid).rowcount:
        raise ApiError('knock-off not found', 404)
    db.session.commit()
    return _ok({'allocation_id': aid})


@payables_bp.route('/payments/<int:pid>/cancel', methods=['POST'])
@jwt_required()
@handled
def cancel_payment(pid):
    _run(P.cancel_payment, pid, _who())
    db.session.commit()
    return _ok({'payment_id': pid})


# ---------------------------------------------------------------- accounts
@payables_bp.route('/ledger', methods=['GET'])
@jwt_required()
@handled
def ledger():
    party = parse('int', request.args.get('party_id'), 'vendor')
    if not party:
        raise ApiError('pick the vendor')
    return _ok(clean(rows("SELECT * FROM inventory.vendor_ledger WHERE party_id = :p ORDER BY doc_date, doc_type <> 'bill', doc_id", p=party)))


@payables_bp.route('/outstanding', methods=['GET'])
@jwt_required()
@handled
def outstanding():
    return _ok(clean(rows("""
        WITH b AS (SELECT party_id, balance, due_date FROM inventory.bill_balances WHERE balance <> 0),
             u AS (SELECT pm.party_id, sum(pm.amount - COALESCE((SELECT sum(a.amount) FROM inventory.bill_allocations a
                                                                  WHERE a.payment_id = pm.payment_id), 0)) AS unallocated
                     FROM inventory.payments pm WHERE pm.status = 'active' GROUP BY 1)
        SELECT p.party_id, p.name AS party_name, p.code AS party_code,
               COALESCE(sum(b.balance), 0) AS owed,
               COALESCE(sum(b.balance) FILTER (WHERE b.due_date >= CURRENT_DATE OR b.due_date IS NULL), 0) AS not_due,
               COALESCE(sum(b.balance) FILTER (WHERE CURRENT_DATE - b.due_date BETWEEN 1 AND 30), 0) AS d1_30,
               COALESCE(sum(b.balance) FILTER (WHERE CURRENT_DATE - b.due_date BETWEEN 31 AND 60), 0) AS d31_60,
               COALESCE(sum(b.balance) FILTER (WHERE CURRENT_DATE - b.due_date > 60), 0) AS d60_plus,
               COALESCE(max(u.unallocated), 0) AS unallocated
          FROM inventory.parties p LEFT JOIN b ON b.party_id = p.party_id LEFT JOIN u ON u.party_id = p.party_id
         WHERE b.party_id IS NOT NULL OR COALESCE(u.unallocated, 0) > 0
         GROUP BY 1, 2, 3 ORDER BY owed DESC""")))
