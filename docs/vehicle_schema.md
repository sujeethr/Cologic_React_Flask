# Vehicles, registrations and vendors — schema (built 2026-12-07: migration 025, `backend/vehicles_api.py`, Admin › Vehicles)

Goal: a vehicle list the team can run day to day (names, contractors, size, temperature), with long-term history of which
truck ran which trip, while contracted trucks keep changing. Only one thing is dated: **which registration a vehicle ID had
when**. Everything else is "current" and simply edited.

## 1. The idea in one picture

```
vendors ──< registrations ──< vehicle_regn_periods >── vehicles ──< trips
 (who owns /     (the physical truck:   (vehicle ID ↔ regn,      (the stable ID + name the
  supplies)       size, temp, make)      from / to dates)          team uses; contract, customer)
```

* **Vehicle ID** (`vehicles.vehicleid`, e.g. `MUM-01`) never changes; trips, contracts and stock point at it.
* **Name** is a label on the ID; rename it freely (e.g. "GZ Dedicated 1" → "Desi Farm 14ft 2"). Old trips keep the ID.
* **Registration** (`MH48CB3164`) is the physical truck. A vendor swaps the truck → close the old period, open a new one.
  Any trip on any date resolves to the truck that ran it: `trip_date BETWEEN from_date AND COALESCE(to_date, ∞)`.

## 2. Tables

### vendors (new) — who owns or supplies a vehicle
| column | type | notes |
|---|---|---|
| vendor_id | serial PK | |
| vendor_code | text unique | V001, V002 … (V000 = Cologic own) |
| name | text, required | "Shri Krishna Transport", "Ramesh (owner-driver)" |
| kind | own / transporter / individual | individual = owner-driver, often unregistered |
| registered | bool | false → GSTIN blank |
| gstin, pan | text | optional; PAN matters for TDS on payments |
| contact_name, phone | text | |
| city_id | FK cities | base city |
| gps_portal, gps_login | text | the vendor's GPS portal and user name (one login per vendor is the common case) |
| gps_password_enc | text | encrypted with the app's secret key, never shown back in plain text |
| active | bool | |

### registrations (new; replaces `fleet_vehicles`) — the physical truck
| column | type | notes |
|---|---|---|
| regn_no | text PK | stored upper-case without spaces |
| owner_vendor_id | FK vendors, required | Cologic own = V000 |
| size | FK transport_resources.code | B01 Tata Ace, B02 8 FT … 32 FT (the Price Book sizes) |
| temperature | FK price_lookups.code | TF Frozen / TC Chilled / TA Ambient (what the body can hold) |
| make, model | text | Tata, Ashok Leyland / Ace Gold, 1615 … |
| gps_device_id | text | IMEI / device no. if the truck has a tracker |
| active | bool | a truck no longer used: untick (history stays) |

### vehicles (existing live table `inventory.vehicles`, extra local columns) — the ID the team uses
| column | type | notes |
|---|---|---|
| vehicleid | text PK (exists) | live's IDs kept (MUM-01, MUM-VGZ-01 …); new ones `VH-0001` … |
| vehicle_name | text (new) | the label shown everywhere; editable |
| city_id | FK cities (exists) | where it operates |
| warehouse_id | FK warehouses (exists) | live's "vehicle stock" location; unchanged |
| use_type | dedicated / pool / ad-hoc (new) | pool = our own shared vehicles; ad-hoc = one-off hire |
| brand_id | FK brands (new) | dedicated customer (blank for pool / ad-hoc) |
| agreement_line_id | FK transport_agreement_lines (new) | the contract line it is deployed under; a line committing 3 vehicles has 3 vehicle IDs |
| active | bool (new) | |
| *(live's vehicletype, vehiclecapacity, vehicleownership, vehiclename)* | | left as live has them; superseded by the registration's size / owner |

Size, temperature and owner of a vehicle are **read from its current registration** (not typed twice). If the truck's size
differs from what its contract line is for, the screen warns.

### vehicle_regn_periods (new) — the only dated table
| column | type | notes |
|---|---|---|
| period_id | serial PK | |
| vehicleid | FK vehicles | |
| regn_no | FK registrations | |
| from_date | date, required | |
| to_date | date | blank = current |

Rules (checked by the API, with partial unique indexes as a backstop):
* one open period per vehicle ID; one open period per registration (a truck sits on one vehicle ID at a time);
* periods of the same vehicle / the same registration don't overlap;
* **Swap truck** = one action: pick the new registration (or create it) + "from" date → the old period ends the day before.
* **Remove truck** = end the period (vehicle ID stays, with no truck, e.g. while the vendor finds a replacement).

## 3. What the team does (the whole surface)

| Task | Where | Effort |
|---|---|---|
| Add a vendor | Vehicles › Vendors › + | name + kind; rest optional |
| Add a truck | Vehicles › Registrations › + (or from Swap truck) | regn + owner + size + temp |
| Add a vehicle | Vehicles › Vehicles › + | name + city + use (+ customer / contract if dedicated) + truck |
| Vendor changes the truck | Vehicles › Vehicles › Swap truck | new regn + from date |
| Rename / redeploy | edit name, customer, contract on the row | — |
| One-off hire for a trip | vehicle picker → "New hire" | regn + vendor + size → creates the truck and an ad-hoc vehicle ID named after the regn |

**One vehicle picker everywhere** (trips, planning, contracts, Vehicles screen): type a name, an ID, a registration or its last 4
digits; it shows `MUM-01 · Desi Farm 14ft 2 · MH48CB3164 · 14 FT Chilled · Shri Krishna`.

## 4. Starting data

* Vendor V000 "Cologic (own)".
* The 13 registrations from the October bills (fleet_vehicles) → `registrations` (owner left blank until known → V000 placeholder flagged).
* The 17 live vehicle IDs → `vehicles` with vehicle_name = their ID; JOYCO-MUM-1 / -2 get their real registrations
  (MH04LY8258, MH04LY8284) as periods; the "Regn No XXXX" placeholders are ignored.
* The dedicated Desi Farm trucks (C153 / C154) get vehicle IDs on their contract lines, one per truck, with periods from the
  first day seen on the bills.
* `fleet_vehicles` is retired (no screen or API; the table is kept for now, its "On October bills" and note columns unused).
* Seed: `backend/tools/vehicles_seed_once.py` (run 2026-12-07). Owners are V999 "Owner not recorded" until filled in.

## 5. Sync from live (until CoLo takes over)

No mapping logic: one ETL check (ETL08) lists vehicle IDs or names that are new or changed on live, so nothing is missed.

## 6. Deliberately left out

Maintenance, documents and compliance (RC, insurance, permits, fitness), fuel, drivers' details, odometer, telematics feeds,
dated history of names / customers / vendors (the trip's own date + the regn period is enough for now). Later, if wanted:
RC auto-fill from VAHAN (make, model, owner from the regn no., paid APIs), SIM-based tracking for hired trucks, vendor TDS category.
