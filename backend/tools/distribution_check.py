"""Checks of distribution trip pricing on contracting v2 (services/distribution_pricing.py, usage for distribution trips), all in one
transaction that is rolled back.

    backend\\venv\\Scripts\\python.exe -X utf8 backend\\tools\\distribution_check.py

Per trip by the truck's size, one charge per customer: no truck -> not priced; Rate Card; the customer's agreement line wins;
a vehicle dedicated to the customer -> included; only customers whose orders on the trip are all delivered get usage; a staged plan.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '.env'))
import psycopg2  # noqa: E402

from services import distribution_pricing as dp, statuses, usage  # noqa: E402

fails = []


def check(ok, what):
    print(('ok   ' if ok else 'FAIL ') + what)
    if not ok:
        fails.append(what)


def main():
    c = psycopg2.connect(host=os.environ['DB_HOST'], port=os.environ.get('DB_PORT', 5432), dbname=os.environ['DB_NAME'],
                         user=os.environ['DB_USER'], password=os.environ['DB_PASSWORD'])
    cur = c.cursor()
    try:
        one = lambda sql, *p: (cur.execute(sql, p), cur.fetchone())[1]
        x = lambda sql, *p: cur.execute(sql, p)
        # a distribution trip planned in CoLo (built here: live's trips are not kept since 050) with December orders of 2
        # customers from one warehouse, on a vehicle with no truck recorded
        o1, o2, wh0 = one("""SELECT a.order_no, b.order_no, a.origin_warehouse_id FROM inventory.secondaryorders a
                                JOIN inventory.secondaryorders b ON b.origin_warehouse_id = a.origin_warehouse_id AND b.order_brand <> a.order_brand
                                 AND b.booking_date >= '2026-12-01'
                               WHERE a.booking_date >= '2026-12-01' AND a.origin_warehouse_id IS NOT NULL
                                 AND EXISTS (SELECT 1 FROM inventory.parties p WHERE p.party_id = a.order_brand)
                                 AND NOT EXISTS (SELECT 1 FROM inventory.agreements g WHERE g.party_id = a.order_brand AND g.side = 'sell')
                                 AND EXISTS (SELECT 1 FROM inventory.parties p WHERE p.party_id = b.order_brand)
                                 AND NOT EXISTS (SELECT 1 FROM inventory.agreements g WHERE g.party_id = b.order_brand AND g.side = 'sell')
                               ORDER BY a.order_no, b.order_no LIMIT 1""")
        veh = one("SELECT vehicleid FROM inventory.vehicles ORDER BY (home_warehouse_id = %s) DESC NULLS LAST, vehicleid LIMIT 1", wh0)[0]
        day = one("SELECT booking_date::date FROM inventory.secondaryorders WHERE order_no = %s", o1)[0]
        tid = one("SELECT nextval('inventory.colo_trips_trip_id_seq')")[0]
        x("""INSERT INTO inventory.colo_trips (trip_id, trip_no, kind, source, trip_date, trip_vehicle_id, warehouse_id, status_id)
             VALUES (%s, 'CHK-DIST', 'distribution', 'colo', %s, %s, %s, 30)""", tid, day, veh, wh0)
        x('UPDATE inventory.secondaryorders SET trip_assigned = %s WHERE order_no IN (%s, %s)', tid, o1, o2)
        x('DELETE FROM inventory.vehicle_regn_periods WHERE vehicleid = %s', veh)
        x('UPDATE inventory.vehicles SET agreement_line_id = NULL WHERE vehicleid = %s', veh)
        x('UPDATE inventory.secondaryorders SET status_id = %s WHERE trip_assigned = %s', statuses.DELIVERED, tid)
        ch = dp.trip_charges(cur, tid)
        custs = ch['customers']
        check(len(custs) >= 2 and all(cc['basis'] == 'no_truck' and cc['amount'] is None for cc in custs),
              f'no truck on {veh}: {len(custs)} customers, none priced')
        check(usage.build_for_trip(cur, tid) == len(custs), 'delivered customers each get a usage row (unpriced)')
        check(one("SELECT count(*) FROM inventory.usage WHERE trip_id = %s AND sell_amount IS NULL AND note IS NOT NULL", tid)[0] == len(custs),
              'unpriced rows say why')
        # a truck: 8 FT Frozen -> the Rate Card's intra-city trip in the trip's city
        vt = one("SELECT vehicle_type_id FROM inventory.items WHERE code = 'T-INTRA-T-8FT-F'")[0]
        x("INSERT INTO inventory.registrations (regn_no, vehicle_type_id, temperature, owner_vendor_id) VALUES ('MHCHK0001', %s, 'TF', 100004)", vt)
        x("INSERT INTO inventory.vehicle_regn_periods (vehicleid, regn_no, from_date) VALUES (%s, 'MHCHK0001', '2026-11-01')", veh)
        city = one(dp.TRIP_SQL.replace(':t', '%s'), tid)[6]
        card = one("""SELECT r.rate FROM inventory.rate_card r JOIN inventory.items i USING (item_id) WHERE i.code = 'T-INTRA-T-8FT-F'
                       AND r.city_id = %s AND r.to_date IS NULL AND r.vehicle_type_id IS NULL""", city)
        ch = dp.trip_charges(cur, tid)
        if card:
            check(all(cc['basis'] == 'rate_card' and cc['amount'] == card[0] for cc in ch['customers']),
                  f"every customer on the trip at the Rate Card {card[0]} ({[(cc['party_id'], cc['basis'], cc['amount']) for cc in ch['customers']]})")
            check(ch['amount'] == float(card[0]) * len(custs), 'trip total = one charge per customer')
        else:
            check(all(cc['basis'] == 'no_rate' for cc in ch['customers']), 'no Rate Card row in the city -> no rate')
        # the first customer's agreement line for the item wins
        p1, p2 = custs[0]['party_id'], custs[1]['party_id']
        item = one("SELECT item_id FROM inventory.items WHERE code = 'T-INTRA-T-8FT-F'")[0]
        wh = one("SELECT warehouse_id FROM inventory.warehouses WHERE wh_type = 'own' ORDER BY warehouse_id LIMIT 1")[0]
        aid = one("""INSERT INTO inventory.agreements (code, side, party_id, category_code, warehouse_id, start_date)
                     VALUES ('THCHK1', 'sell', %s, 'T', %s, '2026-11-01') RETURNING agreement_id""", p1, wh)[0]
        lid = one("INSERT INTO inventory.agreement_lines (agreement_id, item_id) VALUES (%s, %s) RETURNING line_id", aid, item)[0]
        x("INSERT INTO inventory.agreement_line_prices (line_id, from_date, unit_rate) VALUES (%s, '2026-11-01', 5555)", lid)
        q1 = dp.quote(cur, p1, city, veh, day)
        check((q1['basis'], q1['amount'], q1['sell_line_id']) == ('agreement', 5555, lid), f"agreement line wins: {q1['basis']} {q1['amount']}")
        # a vehicle dedicated to the second customer -> included for them, not for the first
        mline = one("""INSERT INTO inventory.agreement_lines (agreement_id, item_id, min_qty) SELECT %s, item_id, 1 FROM inventory.items
                       WHERE code = 'T-INTRA-M-8FT-F' RETURNING line_id""",
                    one("""INSERT INTO inventory.agreements (code, side, party_id, category_code, warehouse_id, start_date)
                           VALUES ('THCHK2', 'sell', %s, 'T', %s, '2026-11-01') RETURNING agreement_id""", p2, wh)[0])[0]
        x("INSERT INTO inventory.agreement_line_prices (line_id, from_date, unit_rate) VALUES (%s, '2026-11-01', 110000)", mline)
        x('UPDATE inventory.vehicles SET agreement_line_id = %s WHERE vehicleid = %s', mline, veh)
        q2 = dp.quote(cur, p2, city, veh, day)
        check((q2['basis'], q2['amount'], q2['sell_line_id']) == ('included', 0, mline), 'dedicated vehicle -> included, Rs 0, on the hire line')
        check(dp.quote(cur, p1, city, veh, day)['basis'] == 'agreement', "another customer on a dedicated vehicle still pays")
        # usage: rebuilt with the prices; a customer with an order not delivered is not charged yet
        x("""UPDATE inventory.secondaryorders SET status_id = %s WHERE order_no = (SELECT min(order_no) FROM inventory.secondaryorders
             WHERE trip_assigned = %s AND order_brand = %s)""", statuses.LOADED_OUT if hasattr(statuses, 'LOADED_OUT') else 40, tid, p1)
        n = usage.build_for_trip(cur, tid)
        check(n == len(custs) - 1, f'a customer with an order not delivered is not charged yet ({n} rows)')
        r2 = one("SELECT sell_amount, rate_source, sell_line_id FROM inventory.usage WHERE trip_id = %s AND party_id = %s", tid, p2)
        check(r2 == (0, 'agreement', mline), f'usage for the dedicated customer: {r2}')
        check(usage.build_for_trip(cur, tid) == n and one('SELECT count(*) FROM inventory.usage WHERE trip_id = %s', tid)[0] == n,
              'rebuilding replaces, never doubles')
        # a staged plan prices the orders as if they went on the vehicle
        nums = [r[0] for r in (cur.execute('SELECT order_number FROM inventory.secondaryorders WHERE trip_assigned = %s', (tid,)), cur.fetchall())[1]]
        plan = dp.plan_charges(cur, veh, day, nums)
        check(len(plan['customers']) == len(custs) and plan['included'] == 1, f"plan: {len(plan['customers'])} customers, 1 dedicated")
        check(dp.quote(cur, p1, city, None, day)['basis'] == 'no_vehicle', 'no vehicle yet -> priced once assigned')
    finally:
        c.rollback()
        c.close()
    print('\nALL OK' if not fails else f'\n{len(fails)} FAILED')
    return not fails


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
