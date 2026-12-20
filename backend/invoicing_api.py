"""
Billing › Invoices, Receipts, Customer accounts on contracting v2 (migration 045; services/invoicing.py). Mounted at
/api/v1/admin/invoicing.

GET  /invoices?month=&status=&party_id=     invoices of the month (by period) with balance
POST /build {month, party_id?}              rebuild the month's DRAFT invoices from agreements + usage (issued ones untouched)
GET  /invoices/<id>                         header, lines (each with its usage rows), credit notes, knock-offs, balance, company
POST /invoices/<id>/issue {invoice_date?}   number CL/26-27/0001, due date, usage confirmed
POST /invoices/<id>/cancel {reason}         issued -> cancelled (no knock-offs); its usage is free to bill again
PUT  /invoices/<id> {invoice_date, note}    a draft's date / note
POST /invoices/<id>/lines {description, amount, qty?, rate?, gst_rate?, hsn_sac?}   an 'other' line on a draft
DELETE /invoice-lines/<id>                  a draft's line (its usage is freed)
GET  /receipts?party_id=&month=             receipts with what is knocked off
POST /receipts {party_id, receipt_date, amount, tds_amount, mode, reference, note, allocations? | auto_allocate}
POST /receipts/<id>/allocate {allocations: [{invoice_id, amount}]}
DELETE /allocations/<id>
POST /receipts/<id>/cancel
POST /credit-notes {invoice_id, cn_date, reason, lines: [{description, amount, gst_rate?, invoice_line_id?}]}
POST /credit-notes/<id>/cancel
GET  /ledger?party_id=                      the customer's account: invoices / receipts / credit notes, running balance
GET  /outstanding                           per customer: owed, ageing by due date (not due, 1-30, 31-60, 61-90, 90+), unallocated
GET  /company   PUT /company                legal name, GSTIN, address, PAN, default payment days, bank details (settings)
"""
from datetime import date

from flask import Blueprint, request
from flask_jwt_extended import jwt_required

from admin_api import ApiError, _ok, clean, handled, parse, q, rows
from models import db
from services import invoicing as I

invoicing_bp = Blueprint('invoicing', __name__)


def _who():
    from transport_api import me_label
    return me_label()


def _run(fn, *a, **k):
    try:
        return fn(*a, **k)
    except I.InvoiceError as e:
        db.session.rollback()
        raise ApiError(str(e))


def _month():
    first, last = _run(I.month_bounds, request.args.get('month') or date.today().strftime('%Y-%m'))
    return first, last


INV_SQL = """
    SELECT i.*, p.name AS party_name, p.code AS party_code, a.code AS agreement_code, w.warehouse_name,
           COALESCE(b.balance, CASE WHEN i.status = 'issued' THEN i.total END) AS balance,
           (SELECT count(*) FROM inventory.invoice_lines l WHERE l.invoice_id = i.invoice_id) AS lines
      FROM inventory.invoices i
      JOIN inventory.parties p ON p.party_id = i.party_id
      LEFT JOIN inventory.agreements a ON a.agreement_id = i.agreement_id
      LEFT JOIN inventory.warehouses w ON w.warehouse_id = i.warehouse_id
      LEFT JOIN inventory.invoice_balances b ON b.invoice_id = i.invoice_id"""


@invoicing_bp.route('/invoices', methods=['GET'])
@jwt_required()
@handled
def list_invoices():
    first, last = _month()
    status = request.args.get('status') or ''
    return _ok(clean(rows(INV_SQL + """
        WHERE i.period_from <= :t AND i.period_to >= :f AND (:s = '' OR i.status = :s)
          AND (CAST(:p AS integer) IS NULL OR i.party_id = CAST(:p AS integer))
        ORDER BY p.name, i.category_code, i.period_from, i.invoice_id""", f=first, t=last, s=status, p=request.args.get('party_id') or None)))


@invoicing_bp.route('/build', methods=['POST'])
@jwt_required()
@handled
def build():
    d = request.get_json() or {}
    out = _run(I.build_month, d.get('month'), parse('int', d.get('party_id'), 'customer'), _who())
    db.session.commit()
    return _ok(out)


def _invoice(iid):
    h = rows(INV_SQL + ' WHERE i.invoice_id = :i', i=iid)
    if not h:
        raise ApiError('invoice not found', 404)
    h = clean(h)[0]
    lines = clean(rows("""SELECT l.*, i.code AS item_code, al.code AS agreement_line_code FROM inventory.invoice_lines l
                            LEFT JOIN inventory.items i ON i.item_id = l.item_id
                            LEFT JOIN inventory.agreement_lines al ON al.line_id = l.agreement_line_id
                           WHERE l.invoice_id = :i ORDER BY l.line_no""", i=iid))
    usage = clean(rows("""SELECT u.usage_id, u.invoice_line_id, u.usage_date, u.description, u.qty, u.sell_amount, u.rate_source, t.trip_no
                            FROM inventory.usage u LEFT JOIN inventory.colo_trips t ON t.trip_id = u.trip_id
                           WHERE u.invoice_line_id IN (SELECT line_id FROM inventory.invoice_lines WHERE invoice_id = :i)
                           ORDER BY u.usage_date, u.usage_id""", i=iid))
    for ln in lines:
        ln['usage'] = [u for u in usage if u['invoice_line_id'] == ln['line_id']]
    h['lines'] = lines
    h['credit_notes'] = clean(rows("""SELECT c.*, (SELECT json_agg(x ORDER BY x.line_id) FROM inventory.credit_note_lines x
                                              WHERE x.credit_note_id = c.credit_note_id) AS lines
                                        FROM inventory.credit_notes c WHERE c.invoice_id = :i ORDER BY c.credit_note_id""", i=iid))
    h['allocations'] = clean(rows("""SELECT a.*, r.receipt_no, r.receipt_date, r.status AS receipt_status, c.cn_no, c.status AS cn_status
                                       FROM inventory.invoice_allocations a LEFT JOIN inventory.receipts r ON r.receipt_id = a.receipt_id
                                       LEFT JOIN inventory.credit_notes c ON c.credit_note_id = a.credit_note_id
                                      WHERE a.invoice_id = :i ORDER BY a.allocation_id""", i=iid))
    h['customer'] = clean(rows("""SELECT name, code, legal_entity, gstin, state_code, pan, address, payment_terms_days FROM inventory.parties
                                   WHERE party_id = :p""", p=h['party_id']))[0]
    h['company'] = I.settings()
    return h


@invoicing_bp.route('/invoices/<int:iid>', methods=['GET'])
@jwt_required()
@handled
def get_invoice(iid):
    return _ok(_invoice(iid))


def _draft(iid):
    r = rows('SELECT status FROM inventory.invoices WHERE invoice_id = :i FOR UPDATE', i=iid)
    if not r:
        raise ApiError('invoice not found', 404)
    if r[0]['status'] != 'draft':
        raise ApiError('Only a draft invoice can be changed.')


@invoicing_bp.route('/invoices/<int:iid>', methods=['PUT'])
@jwt_required()
@handled
def edit_invoice(iid):
    _draft(iid)
    d = request.get_json() or {}
    if 'invoice_date' in d:
        q('UPDATE inventory.invoices SET invoice_date = :d, updated_at = now() WHERE invoice_id = :i',
          d=parse('date', d['invoice_date'], 'invoice date'), i=iid)
    if 'note' in d:
        q('UPDATE inventory.invoices SET note = :n, updated_at = now() WHERE invoice_id = :i', n=(d['note'] or '').strip() or None, i=iid)
    db.session.commit()
    return _ok(_invoice(iid))


@invoicing_bp.route('/invoices/<int:iid>/issue', methods=['POST'])
@jwt_required()
@handled
def issue(iid):
    d = request.get_json() or {}
    on = parse('date', d.get('invoice_date'), 'invoice date')
    if on and on > date.today():
        raise ApiError('The invoice date cannot be in the future.')
    no = _run(I.issue, iid, on, _who())
    db.session.commit()
    return _ok(_invoice(iid), message=f'Issued {no}')


@invoicing_bp.route('/invoices/<int:iid>/cancel', methods=['POST'])
@jwt_required()
@handled
def cancel(iid):
    _run(I.cancel, iid, (request.get_json() or {}).get('reason'), _who())
    db.session.commit()
    return _ok(_invoice(iid))


@invoicing_bp.route('/invoices/<int:iid>/lines', methods=['POST'])
@jwt_required()
@handled
def add_line(iid):
    _draft(iid)
    d = request.get_json() or {}
    amount = parse('num', d.get('amount'), 'amount')
    if not (d.get('description') or '').strip() or amount is None:
        raise ApiError('a line needs a description and an amount')
    n = q('SELECT COALESCE(max(line_no), 0) + 1 FROM inventory.invoice_lines WHERE invoice_id = :i', i=iid).scalar()
    q("""INSERT INTO inventory.invoice_lines (invoice_id, line_no, kind, description, qty, rate, amount, hsn_sac, gst_rate)
         VALUES (:i, :n, 'other', :d, :q, :r, :a, :h, :g)""", i=iid, n=n, d=d['description'].strip(), q=parse('num', d.get('qty'), 'qty'),
      r=parse('num', d.get('rate'), 'rate'), a=amount, h=(d.get('hsn_sac') or '').strip() or '996511',
      g=parse('num', d.get('gst_rate'), 'GST rate') if d.get('gst_rate') not in (None, '') else 18)
    I.totals(iid)
    db.session.commit()
    return _ok(_invoice(iid))


@invoicing_bp.route('/invoice-lines/<int:lid>', methods=['DELETE'])
@jwt_required()
@handled
def delete_line(lid):
    r = rows('SELECT invoice_id FROM inventory.invoice_lines WHERE line_id = :l', l=lid)
    if not r:
        raise ApiError('line not found', 404)
    iid = r[0]['invoice_id']
    _draft(iid)
    q('UPDATE inventory.usage SET invoice_line_id = NULL WHERE invoice_line_id = :l', l=lid)
    q('DELETE FROM inventory.invoice_lines WHERE line_id = :l', l=lid)
    I.totals(iid)
    db.session.commit()
    return _ok(_invoice(iid))


# ---------------------------------------------------------------- receipts
@invoicing_bp.route('/receipts', methods=['GET'])
@jwt_required()
@handled
def list_receipts():
    party = request.args.get('party_id') or None
    m = request.args.get('month') or ''
    first, last = I.month_bounds(m) if m else (date(1900, 1, 1), date(9999, 12, 31))
    out = clean(rows("""SELECT r.*, p.name AS party_name,
                               COALESCE((SELECT sum(a.amount) FROM inventory.invoice_allocations a WHERE a.receipt_id = r.receipt_id), 0)
                                   AS allocated,
                               (SELECT json_agg(json_build_object('allocation_id', a.allocation_id, 'invoice_id', a.invoice_id,
                                       'invoice_no', i.invoice_no, 'amount', a.amount) ORDER BY a.allocation_id)
                                  FROM inventory.invoice_allocations a JOIN inventory.invoices i ON i.invoice_id = a.invoice_id
                                 WHERE a.receipt_id = r.receipt_id) AS allocations
                          FROM inventory.receipts r JOIN inventory.parties p ON p.party_id = r.party_id
                         WHERE (CAST(:p AS integer) IS NULL OR r.party_id = CAST(:p AS integer)) AND r.receipt_date BETWEEN :f AND :t
                         ORDER BY r.receipt_date DESC, r.receipt_id DESC LIMIT 500""", p=party, f=first, t=last))
    for r in out:
        r['unallocated'] = round((r['amount'] or 0) + (r['tds_amount'] or 0) - (r['allocated'] or 0), 2) if r['status'] == 'active' else 0
    return _ok(out)


@invoicing_bp.route('/receipts', methods=['POST'])
@jwt_required()
@handled
def new_receipt():
    d = dict(request.get_json() or {})
    d['party_id'] = parse('int', d.get('party_id'), 'customer')
    d['receipt_date'] = parse('date', d.get('receipt_date'), 'receipt date') or date.today()
    rid = _run(I.new_receipt, d, _who())
    db.session.commit()
    return _ok({'receipt_id': rid, 'receipt_no': q('SELECT receipt_no FROM inventory.receipts WHERE receipt_id = :r', r=rid).scalar()})


@invoicing_bp.route('/receipts/<int:rid>/allocate', methods=['POST'])
@jwt_required()
@handled
def allocate(rid):
    d = request.get_json() or {}
    left = _run(I.auto_allocate, rid, _who()) if d.get('auto') else _run(I.allocate, rid, d.get('allocations') or [], _who())
    db.session.commit()
    return _ok({'unallocated': float(left or 0)})


@invoicing_bp.route('/allocations/<int:aid>', methods=['DELETE'])
@jwt_required()
@handled
def delete_allocation(aid):
    if not q('DELETE FROM inventory.invoice_allocations WHERE allocation_id = :a AND receipt_id IS NOT NULL', a=aid).rowcount:
        raise ApiError('knock-off not found (a credit note stays knocked off until it is cancelled)', 404)
    db.session.commit()
    return _ok({'allocation_id': aid})


@invoicing_bp.route('/receipts/<int:rid>/cancel', methods=['POST'])
@jwt_required()
@handled
def cancel_receipt(rid):
    _run(I.cancel_receipt, rid, _who())
    db.session.commit()
    return _ok({'receipt_id': rid})


# ---------------------------------------------------------------- credit notes
@invoicing_bp.route('/credit-notes', methods=['POST'])
@jwt_required()
@handled
def new_credit_note():
    d = dict(request.get_json() or {})
    d['invoice_id'] = parse('int', d.get('invoice_id'), 'invoice')
    d['cn_date'] = parse('date', d.get('cn_date'), 'credit note date') or date.today()
    cid = _run(I.new_credit_note, d, _who())
    db.session.commit()
    return _ok(_invoice(d['invoice_id']), message=f"Credit note {q('SELECT cn_no FROM inventory.credit_notes WHERE credit_note_id = :c', c=cid).scalar()}")


@invoicing_bp.route('/credit-notes/<int:cid>/cancel', methods=['POST'])
@jwt_required()
@handled
def cancel_credit_note(cid):
    _run(I.cancel_credit_note, cid, _who())
    db.session.commit()
    return _ok({'credit_note_id': cid})


# ---------------------------------------------------------------- accounts
@invoicing_bp.route('/ledger', methods=['GET'])
@jwt_required()
@handled
def ledger():
    party = parse('int', request.args.get('party_id'), 'customer')
    if not party:
        raise ApiError('pick the customer')
    return _ok(clean(rows("""SELECT * FROM inventory.customer_ledger WHERE party_id = :p
                              ORDER BY doc_date, doc_type <> 'invoice', doc_id""", p=party)))


@invoicing_bp.route('/outstanding', methods=['GET'])
@jwt_required()
@handled
def outstanding():
    return _ok(clean(rows("""
        WITH b AS (SELECT b.party_id, b.balance, i.due_date FROM inventory.invoice_balances b JOIN inventory.invoices i USING (invoice_id)
                    WHERE b.balance <> 0),
             u AS (SELECT r.party_id, sum(r.amount + r.tds_amount) - COALESCE(sum((SELECT sum(a.amount) FROM inventory.invoice_allocations a
                                                                                  WHERE a.receipt_id = r.receipt_id)), 0) AS unallocated
                     FROM inventory.receipts r WHERE r.status = 'active' GROUP BY 1)
        SELECT p.party_id, p.name AS party_name, p.code AS party_code,
               COALESCE(sum(b.balance), 0) AS owed,
               COALESCE(sum(b.balance) FILTER (WHERE b.due_date >= CURRENT_DATE OR b.due_date IS NULL), 0) AS not_due,
               COALESCE(sum(b.balance) FILTER (WHERE CURRENT_DATE - b.due_date BETWEEN 1 AND 30), 0) AS d1_30,
               COALESCE(sum(b.balance) FILTER (WHERE CURRENT_DATE - b.due_date BETWEEN 31 AND 60), 0) AS d31_60,
               COALESCE(sum(b.balance) FILTER (WHERE CURRENT_DATE - b.due_date BETWEEN 61 AND 90), 0) AS d61_90,
               COALESCE(sum(b.balance) FILTER (WHERE CURRENT_DATE - b.due_date > 90), 0) AS d90_plus,
               COALESCE(max(u.unallocated), 0) AS unallocated
          FROM inventory.parties p LEFT JOIN b ON b.party_id = p.party_id LEFT JOIN u ON u.party_id = p.party_id
         WHERE b.party_id IS NOT NULL OR COALESCE(u.unallocated, 0) > 0
         GROUP BY 1, 2, 3 ORDER BY owed DESC""")))


COMPANY = ['COMPANY_LEGAL_NAME', 'COMPANY_GSTIN', 'COMPANY_ADDRESS', 'COMPANY_PAN', 'INVOICE_DEFAULT_TERMS_DAYS', 'INVOICE_BANK_DETAILS']


@invoicing_bp.route('/company', methods=['GET'])
@jwt_required()
@handled
def get_company():
    return _ok(I.settings())


@invoicing_bp.route('/company', methods=['PUT'])
@jwt_required()
@handled
def put_company():
    d = request.get_json() or {}
    for k, v in d.items():
        if k not in COMPANY:
            raise ApiError(f'unknown setting {k}')
        v = str(v if v is not None else '').strip()
        if k == 'COMPANY_GSTIN' and v and len(v) != 15:
            raise ApiError('a GSTIN has 15 characters')
        if k == 'INVOICE_DEFAULT_TERMS_DAYS' and v and not v.isdigit():
            raise ApiError('payment days must be a whole number')
        q("""INSERT INTO inventory.settings (setting_code, setting_value) VALUES (:k, :v)
             ON CONFLICT (setting_code) DO UPDATE SET setting_value = EXCLUDED.setting_value""", k=k, v=v.upper() if k == 'COMPANY_GSTIN' else v)
    db.session.commit()
    return _ok(I.settings())
