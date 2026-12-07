"""One-time (2026-12-07): starting data for vehicles / registrations / vendors (docs/vehicle_schema.md §4).

 * Vendor V999 "Owner not recorded" for trucks whose owner is not known yet (the screen flags them).
 * The 13 trucks from the October bills (fleet_vehicles) -> registrations, each on a new vehicle ID (VH-0001 ...) named
   "<customer> <size> <n>"; dedicated ones are put on the customer's monthly contract line of the same size when there is one.
 * live's 17 vehicle IDs get vehicle_name = their ID (use: pool); JOYCO-MUM-1 / -2 get their real registrations.
Dry run by default; --apply commits. Stops if registrations already exist.
"""
import os
import sys
from datetime import date

import psycopg2
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(os.path.dirname(HERE), '.env'))
TODAY = date.today()


def main():
    apply = '--apply' in sys.argv
    E = os.environ
    conn = psycopg2.connect(host=E['DB_HOST'], port=E.get('DB_PORT', 5432), dbname=E['DB_NAME'], user=E['DB_USER'],
                            password=E['DB_PASSWORD'])
    cur = conn.cursor()
    try:
        cur.execute('SELECT COUNT(*) FROM inventory.registrations')
        if cur.fetchone()[0]:
            sys.exit('Already seeded: registrations exist.')
        cur.execute("""INSERT INTO inventory.vendors (vendor_code, name, kind, registered)
                       VALUES ('V999', 'Owner not recorded', 'transporter', false)
                       ON CONFLICT (vendor_code) DO UPDATE SET name = EXCLUDED.name RETURNING vendor_id""")
        unknown = cur.fetchone()[0]

        # live's vehicle IDs: a name for each
        cur.execute("UPDATE inventory.vehicles SET vehicle_name = vehicleid, use_type = 'pool' WHERE vehicle_name IS NULL")
        print('live vehicle IDs named:', cur.rowcount)
        for vid, regn in (('JOYCO-MUM-1', 'MH04LY8258'), ('JOYCO-MUM-2', 'MH04LY8284')):
            cur.execute('INSERT INTO inventory.registrations (regn_no, owner_vendor_id) VALUES (%s, %s)', (regn, unknown))
            cur.execute("UPDATE inventory.vehicles SET use_type = 'dedicated', brand_id = 35 WHERE vehicleid = %s", (vid,))
            cur.execute('INSERT INTO inventory.vehicle_regn_periods (vehicleid, regn_no, from_date) VALUES (%s, %s, %s)',
                        (vid, regn, TODAY))
            print(f'{vid} <- {regn}')

        # monthly contract lines per customer and size
        cur.execute("""SELECT h.brand_id, l.line_id,
                              COALESCE(l.resource_code, (SELECT c.resource_code FROM inventory.transport_bundle_components c
                                                          WHERE c.bundle_id = b.bundle_id AND c.resource_code IS NOT NULL LIMIT 1)),
                              COALESCE(l.duration, (SELECT c.lookup_code FROM inventory.transport_bundle_components c
                                                     WHERE c.bundle_id = b.bundle_id AND c.lookup_code LIKE 'P%%' LIMIT 1))
                         FROM inventory.transport_agreement_lines l
                         JOIN inventory.transport_agreements h USING (agreement_id)
                         LEFT JOIN inventory.transport_bundles b ON b.code = l.bundle_code
                        WHERE l.is_active AND l.line_type <> 'addon' AND l.commit_qty IS NOT NULL""")
        lines = {(bid, r): lid for bid, lid, r, d in cur.fetchall() if r and d == 'P1'}
        cur.execute("SELECT code, name FROM inventory.transport_resources")
        size_name = dict(cur.fetchall())
        cur.execute("""SELECT f.registration, f.resource_code, f.temperature, f.use_type, f.brand_id, f.model, f.gps_device, f.seen_from,
                              b.brand_name, w.warehouse_parent_city_id, c.city_name
                         FROM inventory.fleet_vehicles f
                         LEFT JOIN inventory.brands b ON b.brand_id = f.brand_id
                         LEFT JOIN inventory.warehouses w ON w.warehouse_id = f.warehouse_id
                         LEFT JOIN inventory.cities c ON c.city_id = w.warehouse_parent_city_id
                        ORDER BY f.brand_id, f.resource_code, f.use_type = 'ad-hoc', f.registration""")
        cur2 = conn.cursor()
        cur2.execute('SELECT COALESCE(MAX(vehicleiid), 0) FROM inventory.vehicles')
        iid = cur2.fetchone()[0]
        n_by_name = {}
        for i, (regn, size, temp, use, brand, model, gps, seen, bname, city_id, city) in enumerate(cur.fetchall(), 1):
            cur2.execute("""INSERT INTO inventory.registrations (regn_no, owner_vendor_id, size, temperature, model, gps_device_id)
                            VALUES (%s, %s, %s, %s, %s, %s)""", (regn, unknown, size, temp, model, gps))
            base = f"{(bname or 'Pool').split(' (')[0]} {size_name.get(size, '')}".strip()
            n_by_name[base] = n_by_name.get(base, 0) + 1
            name = f'{base} {n_by_name[base]}' + (' (ad-hoc)' if use == 'ad-hoc' else '')
            line = lines.get((brand, size)) if use == 'dedicated' else None
            vid = f'VH-{i:04d}'
            iid += 1
            cur2.execute("""INSERT INTO inventory.vehicles (vehicleid, vehicleiid, vehicle_name, city, city_id, use_type, brand_id,
                                                            agreement_line_id, active, colo_created)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, true, true)""",
                         (vid, iid, name, city, city_id, use, brand, line))
            cur2.execute('INSERT INTO inventory.vehicle_regn_periods (vehicleid, regn_no, from_date) VALUES (%s, %s, %s)',
                         (vid, regn, seen or TODAY))
            print(f'{vid} {name:28} <- {regn} line {line}')
        if apply:
            conn.commit()
            print('Committed.')
        else:
            conn.rollback()
            print('Dry run: rolled back (use --apply to commit).')
    finally:
        conn.close()


if __name__ == '__main__':
    main()
