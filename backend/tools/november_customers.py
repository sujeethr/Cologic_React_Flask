r"""Customers from the November 2026 bills (CoLo owns customers from 2026-12-11: no sync touches inventory.brands).

    venv\Scripts\python.exe -X utf8 tools\november_customers.py           dry run (prints what would change, rolls back)
    venv\Scripts\python.exe -X utf8 tools\november_customers.py --apply   write

 * Adds the 11 customers billed in November that CoLo didn't have (next brand id, next BR## code, colo_created).
 * Jitco and Joyco are two entities in November (bill 660 JOYCO, a firm; bill 664 JOYCO HYPER TRADE PRIVATE LIMITED).
   October's form called it "Jitco (Billing Name Changed to Joyco)" and its line was under Joyco: that line moves to Jitco.
 * Fills legal entity, billing GSTIN and address of existing customers from their November bill, only where empty;
   a value that differs from the bill is reported, never overwritten.
Idempotent: a customer already present (same legal entity + GSTIN) is not added again.
"""
import contextlib
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
with contextlib.redirect_stdout(io.StringIO()):
    import app as appmod
from sqlalchemy import text

from models import db

NEW = [  # (brand name, legal entity, billing GSTIN, address, November bill it was read from)
    ('Compassionate Choices', 'COMPASSIONATE CHOICES PRIVATE LIMITED', '06AAFCC2260A1ZD', 'Plot No-98,Sector-37,Pnak Industries, Pace City-1,Gurugram, Haryana-122001', '623'),
    ('Good Flippin Foods', 'GOOD FLIPPIN FOODS PRIVATE LIMITED', '27AAHCG8423H1ZG', 'GASPER ENCLAVE, SHOP NO.3, A WING, JN OF DR AMBEDKAR RD,AND ST JOHNS ROAD, PALI NAKA, BANDRA WEST', '638'),
    ('Hook Catch Seafood', 'Hook Catch Seafood Private Ltd', '27AAECH6371A1ZT', 'Ground Floor Unit No 02 C Wing, Tex Centre Premises co.op soc ltd, Chandivali Andheri Road Saki Vihar, Mumbai Surban, Maharashtra - 400072', '646'),
    ('Hunger Pangs (Bruma Bruma)', 'HUNGER PANGS LIMITED', '27AADCH2793M1Z3', '3rd Floor, Unit No. 3 SW, 29, The Ruby, Senapati Bapat Marg, Dadar West, Mumbai', '625'),
    ('Navona Food Solutions', 'NAVONA FOOD SOLUTIONS PRIVATE LIMITED', '27AAKCN4830E1ZH', 'B-1 Majithia Ind Estate WT Patil Marg, Deonar Mumbai', '640'),
    ('Genex Marketing', 'Genex Marketing', '27AVFPS8618E1Z9', 'Ground Floor, Unit No.02, C Wing, Tex Centre Premises Co-Op Society Ltd., Chandivali Andheri Road, Sakivihar, Sakinaka, Andheri(East), Mumbai 400072', '670'),
    ('Organicut Fresh', 'ORGANICUT FRESH PRIVATE LIMITED', '36AACCO8695A1ZA', '3-139, Nuthankal Village, Medchal Mandal, NUTHANKAL VILLAGE, Medchal, Hyderabad, Medchal Malkajgiri, Telangana, 501401', '659'),
    ('Jitco', 'JOYCO HYPER TRADE PRIVATE LIMITED', '27AAFCJ9066P2ZO', '2nd Floor, Plot no 35 A, Flat no 3,Shardha Saburi Niwas, Alvares Road, Vasant Vihar Thane:- 400610', '664'),
    ('Harleys India', 'HARLEYS INDIA PRIVATE LIMITED', '27AAFCH0754C1ZX', 'Ground Floor, 2A & 2B, Raja Bahadur, Mansion, Ambalal Doshi Marg, Bombay, Stock Exchange, Fort, Mumbai, Mumbai', '658'),
    ('FreezeSure Cold Chain', 'FreezeSure Cold Chain Logistics', '29BNOPS0924B2ZV', '19.325,5th Main Road,BEML19, Millenium Apartment, 5th Main, 1st Layout, Stage, BEML Layout,Basaveshwara nagar, Bengaluru Urban', '726'),
    ('Cold Fresh Logistics', 'Cold Fresh Logistics & Warehouse Services', '36AJUPR0011M1ZW', 'Plot No 17,Road No 2.Street No 2. Dwarka Venkat Sai, Nagar Colony,Munaganoor(Vii)Hyderabad-501511', '725'),
]
EXISTING = {  # brand_id: (legal entity, billing GSTIN, address, November bill)
    10: ('SKKY DESSERTS PRIVATE LIMITED', '27ABHCS4020P1Z0', 'Office no. 1106, Ashok Premises, olaswadi Road, Gundavali Gaothan, Andheri East, Mumbai', '661'),
    11: ('Fidelo Farms Private Limited', '08AABCF1130E1ZB', 'Khasara No 480-490-492,Village-Thikariya, Tehsil:- Kotputali, District : Jaipur', '671'),
    20: ('Andros Foods India Pvt Ltd', '27AAXCA7928D1Z6', 'Survey No. 13/1 & 13/2, Heritage Novandie Foods, Durves, Village, Silver Miles, Manor, Palghar, Maharashtra, 401403', '669'),
    23: ('Paksh products Pvt Ltd', '06AAOCP6877F1ZU', '1st floor, plot no 270, sector 8, IMT Manesar, Gurugram', '715'),
    25: ('PSI Food Enterprises Pvt Ltd', '27AAPCP3294B1Z8', 'CTS NO- C781,202-A,Dheeraj Pali, Arcade, Pali Naka, Pali hill Bandra', '700'),
    29: ('Tova Foods Private Limited', '29AALCT6301R1ZL', 'Floor No.: Dillfoods, 2nd Floor Building No./Flat No.: 20, 576/B, Incubex Road/Street: HSR Layout 6th Sector, Nearby Landmark: skoda car showroom Locality/Sub, Locality: Bommanahalli karnataka', '704'),
    30: ('Vega Industries', '27AAJFV1664Q1ZD', 'ground floor, flat no- 4, shivani chsl, Ambadi, Road vishal nagar, navaghar, Vasai Virar, Palghar, Maharashtra, 401202', '721'),
    31: ('Very Berry Fruits LLP', '29AASFV1697E1ZG', '13th Main, Lakshmaiah Bloce, 48/10, Shiva G, Ganganagar, Bangalore, Bengaluru Urban, Karnataka', '711'),
    35: ('JOYCO', '27AAQFJ7994Q1ZX', 'PLOT NO 5, GROUND FLOOR, SHOP RSC 4, NEW, MHADA COLONY, PAWAR NAGAR, THANE, Thane', '660'),
    38: ('SNA MILK & MILK PRODUCTS PVT LTD', '27AAXCS1478C1ZX', 'Gat No. 537, Khandale, Ranjangaon, Ganpati, Pune, Maharashtra', '628'),
    39: ('SLAPPIN FOODS PRIVATE LIMITED', '09ABOCS5700K1ZW', 'Ground Floor,D-391,Sector 10, Furniture Design & Decor- Noida', '693'),
    61: ('SKKY DESSERTS PRIVATE LIMITED', '27ABHCS4020P1Z0', 'Office no. 1106, Ashok Premises, olaswadi Road, Gundavali Gaothan, Andheri East, Mumbai', '662'),
    42: ('DELICIOSO GOURMET FOODS PRIVATE LIMITED', '27AAFCD5007N1ZI', '8, 1, Felthan House, JN Heredia Road, Swan Energy Ltd, Ballard Estate, Mumbai, Mumbai, Maharashtra, 400001', '709'),
    44: ('PUNJAB SIND FOODS (INDIA) PRIVATE LIMITED', '36AAFCP9597F1ZT', '8-2-277/9, UBI COLONY, ROAD 3, BANJARA HILLS, Hyderabad, Telangana, 500034', '665'),
    45: ('Shri Krishna Enterprises II', '27MOUPS3229F1Z5', '2nd Floor Flat No 210 CWing, Bldg No 11, Shivallek PArk, Bhiwandi', '710'),
    46: ('VDA Logistics', '27AOIPG4733N1ZL', 'Unit No E-56, Ground Floor , , Solaris 1, S V Road, Opp L & T Gt No 6, Powai Mumbai 400072', '639'),
    47: ('VEDTECH FOODS PRIVATE LIMITED', '27AAKCV5078L1ZK', '801, NAMAN CHAMERS, 32, BKC Road, Bandra Kurla Complex, Mumbai, Mumbai, Maharashtra, 400051', '675'),
    48: ('HUNGER INC HOSPITALITY PVT LTD', '27AADCH3020R1ZF', 'Unit No.1 JAK Compound, Dadoji Konddeo Cross, Lane, Suburban, Maharashtra, Dhaku Prabhuchi, Wadi, Byculla East, Mumbai, Maharashtra', '703'),
    49: ('ZENRIVA BRANDS PRIVATE LIMITED', '32AACCZ5150H1ZH', '62/1811 Ajay Vihar,Mahatama Gandhi Road, Kochi, Ernakulam, Kerla', '731'),
    50: ('PRABHA DAIRY INDUSTRIES', '27AACPM3835H1ZQ', 'Ground Floor, Gala no.1,Khetani Industrial Estate, Sonapur Lane, Kurla West', '656'),
    51: ('GUTSY FOODS PRIVATE LIMITED', '27AAMCG9993R1Z5', '10 Villa , Casa Morea,St. Leosroad, Near St. Andrews College, Bandra West', '718'),
    52: ('OXYMORON FOODS PRIVATE LIMITED', '27AAECO5086F1ZA', 'B-44, 1st Floor, Nand Bhavan Industrial Estate, Mahakali Caves Road, Andheri East, Mumbai', '713'),
    53: ('FIDELINE', '27KHGPK1964N1ZL', 'A/305, Shree Krupa, Sant Savata Mali marg, Hetal Lear Nation , Dahisar East', '672'),
    54: ('FITAMORE LIFESCIENCES PRIVATE LIMITED', '07AAECF2688J1ZA', 'SNEHA A-10, RANA PRATAP BAGH, DELHI', '673'),
    55: ('SURUCHI DAIRY INDUSTRIES P LTD', '27AACCS4190G1ZB', 'GUT NO 135/136/136, SURUCHI DAIRY, INDUSTRIES PVT LTD, PUNE NAGAR ROAD, KONDHAPURI, Pune, Maharashtra', '629'),
    56: ('Apsara Ice Creams LLP', '27ABNFA5943Q1ZM', 'Plot no. 360A, Road no 27, Wagle industrial estate, Near Wagle bus depot, Thane West 400604', '701'),
    57: ("Oliver's Foods Specialities Pvt Ltd", '27AACCO5711F1ZO', 'Village - Chargaon Taluka - Sakoli Dist - Bhandara State - Maharashtra', '637'),
    58: ('SIDS FARM PRIVATE LIMITED', '36AAXCS4667D1ZR', 'LIG, Plot-108, Dharma Reddy Colony, Hyderabad, Hyderabad, Telangana', '643'),
}
JOYCO = 35


def norm(s):
    return re.sub(r'[^a-z0-9]', '', (s or '').lower().replace('private', 'pvt').replace('limited', 'ltd'))


def main():
    apply = '--apply' in sys.argv
    with appmod.app.app_context():
        x = lambda sql, **p: db.session.execute(text(sql), p)
        # 1. new customers
        ids = {}
        for name, legal, gst, addr, bill in NEW:
            have = x('SELECT brand_id, customer_code FROM inventory.brands WHERE billing_gstin = :g OR lower(legal_entity) = lower(:l)',
                     g=gst, l=legal).first()
            if have:
                ids[name] = have[0]
                print(f'  = {name}: already brand {have[0]} ({have[1]})')
                continue
            bid = x('SELECT COALESCE(MAX(brand_id), 0) + 1 FROM inventory.brands').scalar()
            n = x(r"SELECT COALESCE(MAX(substring(customer_code FROM '^BR(\d+)$')::int), 0) + 1 FROM inventory.brands").scalar()
            code = f'BR{n:02d}'
            x("""INSERT INTO inventory.brands (brand_id, brand_name, legal_entity, billing_gstin, address, active, colo_created, customer_code)
                 VALUES (:i, :n, :l, :g, :a, true, true, :c)""", i=bid, n=name, l=legal, g=gst, a=addr, c=code)
            ids[name] = bid
            print(f'  + {name}: brand {bid}, {code}, {legal}, GSTIN {gst} (bill {bill})')
        # 2. Jitco / Joyco
        moved = x("UPDATE inventory.billed_reference SET brand_id = :j WHERE brand_id = :y AND bill_name ILIKE 'Jitco%%' RETURNING ref_id",
                  j=ids['Jitco'], y=JOYCO).fetchall()
        print(f"  Jitco: {len(moved)} October reference line(s) moved from Joyco (brand {JOYCO}) to Jitco (brand {ids['Jitco']})")
        # 3. legal names etc. of existing customers, only where empty
        for bid, (legal, gst, addr, bill) in EXISTING.items():
            r = x('SELECT brand_name, legal_entity, billing_gstin, address FROM inventory.brands WHERE brand_id = :b', b=bid).first()
            if not r:
                print(f'  ! brand {bid} not found'); continue
            sets = {}
            for col, cur_v, new_v in (('legal_entity', r[1], legal), ('billing_gstin', r[2], gst), ('address', r[3], addr)):
                if not (cur_v or '').strip():
                    sets[col] = new_v
                elif col != 'address' and norm(cur_v) != norm(new_v):
                    print(f'  ~ {r[0]} ({bid}): {col} is "{cur_v}", November bill {bill} says "{new_v}" (left as is)')
            if sets:
                x(f"UPDATE inventory.brands SET {', '.join(f'{c} = :{c}' for c in sets)} WHERE brand_id = :b", b=bid, **sets)
                print(f'  * {r[0]} ({bid}): set {", ".join(sets)} (bill {bill})')
        if apply:
            db.session.commit(); print('Applied.')
        else:
            db.session.rollback(); print('Dry run: nothing written (add --apply).')


if __name__ == '__main__':
    main()
