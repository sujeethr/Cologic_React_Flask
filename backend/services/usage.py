"""Usage (contracting v2, migration 044): what each customer used, priced. Built from the operations record, never typed in.

build_for_trip(cur, trip_id)  rebuilds one trip's draft usage from the trip as it stands now (rows already on an invoice are kept
                              and the trip is then left alone). Called by: Trip Board End / correction / drop (transport_api),
                              Complete trip / statuses.sync_trip (distribution) and every sync from live.

Sources (decided 2026-12-20):
* Trip Board trip, once Ended: main = its v2 trip item at the quoted rate (rate source 'agreement' when the quote was priced on the
  customer's agreement line, else 'quote'; a hailed trip 'manual'), cost = vendor rate; each extra (transport_trip_charges) an
  add-on row under it (billed amount; paid toll / labour = cost). Lost / not ended = no usage.
  Trip sheet rows are replayed on the Trip Board (sync/trip_board.py), so they are Trip Board trips here.
* Distribution trip: one row per customer whose orders on it are delivered (services/distribution_pricing.py).
Contract coverage (first min_qty of a line in a month included) is worked out at invoice time, not here.
Functions take a DB-API cursor and never commit.
"""
import re
from decimal import Decimal

def _named(sql):
    """SQLAlchemy-style :name params -> psycopg2 %(name)s (casts written CAST(x AS t), so no '::' clash)."""
    return re.sub(r'(?<![:\w]):(\w+)', r'%(\1)s', sql)


def _one(cur, sql, **p):
    cur.execute(_named(sql), p)
    r = cur.fetchone()
    return dict(zip([d[0] for d in cur.description], r)) if r else None


def _num(v):
    try:
        return Decimal(str(v)) if v not in (None, '') else None
    except Exception:
        return None


def _insert(cur, **v):
    v.setdefault('category_code', 'T')
    cur.execute(f"INSERT INTO inventory.usage ({', '.join(v)}) VALUES ({', '.join('%(' + k + ')s' for k in v)}) RETURNING usage_id", v)
    return cur.fetchone()[0]


def _trip_board(cur, t, user):
    """An Ended Trip Board trip -> main usage at the quoted rate + its extras."""
    ql = _one(cur, 'SELECT line_id, price_basis, agreement_line_id, suggested_rate, price_note FROM inventory.quote_lines '
                   'WHERE line_id = :l', l=t['quote_line_id']) if t['quote_line_id'] else None
    on_agmt = bool(ql and ql['price_basis'] == 'agreement' and ql['agreement_line_id'])
    source = 'agreement' if on_agmt else ('quote' if ql else 'manual')
    day = (t['trip_date'] or t['ended_at']).date() if hasattr(t['trip_date'] or t['ended_at'], 'date') else t['trip_date']
    cur.execute("""SELECT fl.name, tl.name FROM inventory.locations fl, inventory.locations tl
                    WHERE fl.location_id = %s AND tl.location_id = %s""", (t['from_location_id'], t['to_location_id']))
    names = cur.fetchone() or ('?', '?')
    main = _insert(cur, usage_date=day, party_id=t['brand_id'], item_id=t['item_id'], qty=1, unit='TRIP', source_type='trip',
                   source_id=t['trip_id'], trip_id=t['trip_id'], description=f"{t['trip_no']} · {names[0]} → {names[1]}",
                   sell_line_id=ql['agreement_line_id'] if on_agmt else None, quote_line_id=ql['line_id'] if ql else None,
                   sell_rate=t['quoted_rate'], sell_amount=t['quoted_rate'], rate_source=source,
                   book_amount=ql['suggested_rate'] if ql else None, book_note=ql['price_note'] if ql else None,
                   vendor_id=t['vendor_id'], vehicleid=t['trip_vehicle_id'], buy_rate=t['vendor_rate'], buy_amount=t['vendor_rate'],
                   created_by=user)
    cur.execute("""SELECT charge_id, item_id, name, qty, unit, rate, amount, billable, paid_amount, decided_by
                     FROM inventory.transport_trip_charges WHERE trip_id = %s ORDER BY charge_id""", (t['trip_id'],))
    cols = [d[0] for d in cur.description]
    for c in [dict(zip(cols, r)) for r in cur.fetchall()]:
        if not c['billable'] and not c['paid_amount']:
            continue
        by = (c['decided_by'] or '').lower()
        src = 'agreement' if by.startswith('agreement') else 'rate_card' if by.startswith('rate card') else 'actuals' if 'actuals' in by else 'none'
        _insert(cur, usage_date=day, party_id=t['brand_id'], item_id=c['item_id'], description=c['name'], qty=c['qty'], unit=c['unit'],
                parent_usage_id=main, source_type='trip_charge', source_id=c['charge_id'], trip_id=t['trip_id'],
                sell_line_id=ql['agreement_line_id'] if on_agmt and src == 'agreement' else None,
                sell_rate=c['rate'], sell_amount=c['amount'] if c['billable'] else 0, rate_source=src if c['billable'] else 'none',
                vendor_id=t['vendor_id'], buy_amount=c['paid_amount'] or None,
                note=None if c['billable'] else 'not billed (all-inclusive or no rate)', created_by=user)
    return main


BUY_LINES_SQL = """
    SELECT l.line_id, l.item_id, l.vehicleid, l.min_qty, i.duration, i.unit, p.unit_rate
      FROM inventory.agreement_lines l JOIN inventory.agreements a ON a.agreement_id = l.agreement_id
      JOIN inventory.items i ON i.item_id = l.item_id
      JOIN inventory.agreement_line_prices p ON p.line_id = l.line_id AND %(d)s BETWEEN p.from_date AND COALESCE(p.to_date, '9999-12-31')
     WHERE a.side = 'buy' AND a.party_id = %(v)s AND a.status <> 'closed' AND l.is_active AND l.parent_line_id IS NULL
       AND %(d)s BETWEEN a.start_date AND COALESCE(a.end_date, '9999-12-31')
       AND %(d)s BETWEEN COALESCE(l.from_date, a.start_date) AND COALESCE(l.to_date, a.end_date, '9999-12-31')
     ORDER BY l.vehicleid IS NULL, l.line_no"""


def cost_usage(cur, where='u.trip_id = %(t)s', **p):
    """Vendor cost from the vendor's agreement (side buy, migration 046) for main usage rows with a vendor and no typed cost:
    a monthly hire of the trip's vehicle covers it (included, Rs 0: the hire is paid as a fee on the vendor bill); else the vendor's
    line for the trip's item (per km items x km) at its rate; else no cost (buy_source 'none'). Rows on a vendor bill are left alone."""
    cur.execute(f"""SELECT u.usage_id, u.vendor_id, u.usage_date, u.item_id, u.qty, COALESCE(u.vehicleid, t.trip_vehicle_id) AS vehicle,
                           t.est_km FROM inventory.usage u LEFT JOIN inventory.colo_trips t ON t.trip_id = u.trip_id
                     WHERE {where} AND u.parent_usage_id IS NULL AND u.vendor_id IS NOT NULL AND u.vendor_bill_line_id IS NULL
                       AND COALESCE(u.buy_source, 'none') <> 'typed' AND u.status <> 'cancelled'""", p)
    n = 0
    for u in [dict(zip([d[0] for d in cur.description], r)) for r in cur.fetchall()]:
        cur.execute(BUY_LINES_SQL, {'d': u['usage_date'], 'v': u['vendor_id']})
        lines = [dict(zip([d[0] for d in cur.description], r)) for r in cur.fetchall()]
        hire = next((ln for ln in lines if ln['vehicleid'] and ln['vehicleid'] == u['vehicle'] and ln['min_qty'] is not None
                     and 'MONTH' in (ln['duration'], ln['unit'])), None)
        rate = next((ln for ln in lines if ln['item_id'] == u['item_id'] and u['item_id'] and ln['vehicleid'] in (None, u['vehicle'])
                     and ln['unit_rate'] is not None), None)
        if hire:
            vals = (hire['line_id'], None, 0, 'included')
        elif rate:
            qty = _num(u['est_km']) if rate['unit'] == 'KM' and rate['duration'] == 'TRIP' else (_num(u['qty']) or Decimal(1))
            vals = (rate['line_id'], rate['unit_rate'], (Decimal(str(rate['unit_rate'])) * qty).quantize(Decimal('0.01')) if qty else None,
                    'agreement' if qty else 'none')
        else:
            vals = (None, None, None, 'none')
        cur.execute("""UPDATE inventory.usage SET buy_line_id = %s, buy_rate = %s, buy_amount = %s, buy_source = %s, updated_at = now()
                        WHERE usage_id = %s""", (*vals, u['usage_id']))
        n += vals[3] != 'none'
    return n


def build_for_trip(cur, trip_id, user=None):
    """Rebuild the trip's draft usage. -> number of main usage rows now on the trip (None = left alone: on an issued invoice / confirmed,
    or on an approved vendor bill). A DRAFT invoice or vendor bill holding the trip is deleted (its other usage freed); the month's next
    "Build drafts" brings it back up to date."""
    cur.execute("""SELECT count(*) FROM inventory.usage u LEFT JOIN inventory.invoice_lines l ON l.line_id = u.invoice_line_id
                    LEFT JOIN inventory.invoices i ON i.invoice_id = l.invoice_id
                    LEFT JOIN inventory.vendor_bill_lines vl ON vl.line_id = u.vendor_bill_line_id
                    LEFT JOIN inventory.vendor_bills vb ON vb.bill_id = vl.bill_id
                    WHERE u.trip_id = %s AND (u.status <> 'draft' OR (u.invoice_line_id IS NOT NULL AND i.status <> 'draft')
                                              OR (u.vendor_bill_line_id IS NOT NULL AND vb.status <> 'draft'))""", (trip_id,))
    if cur.fetchone()[0]:
        return None
    cur.execute("""SELECT DISTINCT l.invoice_id FROM inventory.usage u JOIN inventory.invoice_lines l ON l.line_id = u.invoice_line_id
                    WHERE u.trip_id = %s""", (trip_id,))
    drafts = [r[0] for r in cur.fetchall()]
    if drafts:
        cur.execute("""UPDATE inventory.usage SET invoice_line_id = NULL WHERE invoice_line_id IN
                       (SELECT line_id FROM inventory.invoice_lines WHERE invoice_id = ANY(%s))""", (drafts,))
        cur.execute("DELETE FROM inventory.invoices WHERE invoice_id = ANY(%s) AND status = 'draft'", (drafts,))
    cur.execute("""SELECT DISTINCT l.bill_id FROM inventory.usage u JOIN inventory.vendor_bill_lines l ON l.line_id = u.vendor_bill_line_id
                    WHERE u.trip_id = %s""", (trip_id,))
    bills = [r[0] for r in cur.fetchall()]
    if bills:
        cur.execute("""UPDATE inventory.usage SET vendor_bill_line_id = NULL WHERE vendor_bill_line_id IN
                       (SELECT line_id FROM inventory.vendor_bill_lines WHERE bill_id = ANY(%s))""", (bills,))
        cur.execute("DELETE FROM inventory.vendor_bills WHERE bill_id = ANY(%s) AND status = 'draft'", (bills,))
    cur.execute("DELETE FROM inventory.usage WHERE trip_id = %s", (trip_id,))
    n = _build(cur, trip_id, user)
    cur.execute("UPDATE inventory.usage SET buy_source = 'typed' WHERE trip_id = %s AND buy_amount IS NOT NULL", (trip_id,))
    cost_usage(cur, t=trip_id)
    return n


def _build(cur, trip_id, user):
    t = _one(cur, """SELECT trip_id, trip_no, trip_date, kind, source, service, stage, status_id, brand_id, vehicle_type_id, temperature,
                            item_id, from_location_id, to_location_id, est_km, quote_line_id, quoted_rate, vendor_id, vendor_rate,
                            trip_vehicle_id, ended_at
                       FROM inventory.colo_trips WHERE trip_id = :t""", t=trip_id)
    if not t:
        return 0
    if t['stage'] is not None:                                   # Trip Board trip
        if not t['brand_id']:
            return 0
        return 1 if t['stage'] == 'Ended' and _trip_board(cur, t, user) else 0
    if t['kind'] == 'distribution' and t['status_id'] != 90:
        return _distribution(cur, t, user)
    return 0


def _distribution(cur, t, user):
    """A distribution trip: one usage row per customer whose orders on it are delivered, priced per trip by vehicle size
    (services/distribution_pricing.py)."""
    from services import distribution_pricing as dp
    trip = _one(cur, dp.TRIP_SQL, t=t['trip_id'])
    day = trip['trip_date'].date() if hasattr(trip['trip_date'], 'date') else trip['trip_date']
    tr = dp.truck(cur, t['trip_vehicle_id'], day)
    n = 0
    for c in dp.trip_customers(cur, t['trip_id']):
        if not c['delivered'] or not c['party_id']:
            continue
        q = dp.quote(cur, c['party_id'], trip['city_id'], t['trip_vehicle_id'], day)
        src = {'included': 'agreement', 'agreement': 'agreement', 'rate_card': 'rate_card'}.get(q['basis'], 'none')
        _insert(cur, usage_date=day, party_id=c['party_id'], item_id=q['item_id'], qty=1, unit='TRIP', source_type='trip',
                trip_id=t['trip_id'], description=f"Distribution trip {t['trip_no'] or t['trip_id']} · {c['drops']} drop{'s' if c['drops'] != 1 else ''}"
                + (f" · {q['truck']}" if q['truck'] else ''),
                sell_line_id=q['sell_line_id'], sell_rate=q['rate'], sell_amount=q['amount'], rate_source=src,
                book_note=q['warning'], vendor_id=t['vendor_id'] or (tr or {}).get('owner_vendor_id'), vehicleid=t['trip_vehicle_id'],
                note=None if q['amount'] is not None else q['basis_label'], created_by=user)
        n += 1
    return n


def build_distribution_trips(cur, since, user=None):
    """Rebuild usage of every distribution trip from `since` (syncs; a trip on an issued invoice / approved bill is left alone)."""
    cur.execute("""SELECT trip_id FROM inventory.colo_trips WHERE kind = 'distribution' AND trip_date >= %s ORDER BY trip_id""", (since,))
    out = {'trips': 0, 'usage rows': 0, 'left alone (invoiced)': 0}
    for (tid,) in cur.fetchall():
        n = build_for_trip(cur, tid, user)
        if n is None:
            out['left alone (invoiced)'] += 1
        elif n:
            out['trips'] += 1
            out['usage rows'] += n
    return out
