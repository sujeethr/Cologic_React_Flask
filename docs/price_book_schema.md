# Price book → CoLo: target schema (proposal, 2026-12-05)

**Scope (user, 2026-12-05):** the form is a one-time tool to make the **master data** for the contract / invoicing part of
CoLo. Only the **final result** moves into the app, as its starting data. Nothing about how it got there moves: no edit history,
backups, formula log or October working (tab 9 bill lines, tab 11 trips).

Source of the result: the form's final state (`window.priceBook.calc.state()`). It is read from a rebuilt form, not from the
edits file directly, because the form derives part of its data while it runs (e.g. 158 agreements from 70 stored rows).
Counts below are from 2026-12-05.

All tables are in schema `inventory` and are **local-only** (no sync touches them), except the three marked *synced*.

## 1. Mapping

| Form list (tab) | Rows | App table | Action |
|---|---|---|---|
| `cities` (1) | 6 | `cities` *(synced)* | **Use as is**: all 6 already mapped (`app_city_id`). The app city "MumbaiB2B" is not a city: it is Mumbai's second warehouse (below). |
| `warehouses` (1) | 6 | `warehouses` *(synced; `wh_type = 'own'`)* | **Use as is + map** (added 2026-12-06): Cologic's own warehouses, `app_warehouse_id`. A city can have several: Mumbai = WH_Mum 01 + Bhiwandi Warehouse (113, app city MumbaiB2B). Contract lines and storage capacity point to a warehouse. "On bills as" (e.g. "Mumbai B2B") is only for reading October's bills. |
| `customers` (2) | 33 | `brands` *(synced)* + **new** `billing_customers` | **New table**. Billing name, GSTIN, accounts and sheet names, `brand_id` when the customer is an app brand (nullable: customers not in live yet). It is needed because Total Sync rewrites `brands`. |
| `categories` (3) | 4 | `servicecategories` (5) | **Update**: add `code` (T / WH / C / TR) and the missing *Train Transportation*. "Inventory_Management_Charges" and "Reimbursements" become add-ons (WH / T): deactivate them. |
| `bases` (4–6) | 18 | **new** `resources` | **New table**: vehicles (8 FT … 32 FT, Tata Ace), storage measures (Pallet, CFT, Sq Ft), consumables, train. Category, name, counted in, uses temperature, ₹/km, ₹/hour, payload kg, inside size, CFT, rank. |
| `bases[].addons` | — | — | **Not migrated** (2026-12-06): every resource offers exactly the add-ons of its category (all vehicles: the 9 transport add-ons; measures: the 6 storage ones; train: 2), so the add-on's `category` decides. A `resource_addons` exception table only if a resource ever needs a different set. |
| `vehicles` *(app)* | 17 | `vehicles` *(synced)* + **new** `vehicle_resources` | **New table**: links an app vehicle (`vehicleid`) to its size (resource), e.g. MH48AY9699 → 14 FT. Today the app only knows 2W / 4W / Reefer Truck. |
| `temperatures`, `pricing` (durations), `services`, `incl_km`, `incl_hours` | 3 / 4 / 2 / 9 / 2 | **new** `price_lookups` | **New table**: one small table (`kind`, `code`, `name`, `value`, `per`, `applies_to`, `needs_contract`) instead of five. |
| `service_terms` (4) | 4 | **new** `service_terms` | **New table**: default included km / hours per service × duration. |
| `t_items` (4), `s_items` (5) | — | — | **No items table** (2026-12-06). Checked against all 95 main agreement lines: an item only repeated its components, so it goes. City rates are already keyed on resource × temperature × service × duration, and every item's included km / hours equal the service terms for its service × duration. The 29 old `serviceitems` are deactivated, but their IDs stay for existing `order_charges`. |
| `popular` (4), storage bundles (5) | 11 | **new** `bundles` + `bundle_items` | **New tables**: a bundle is a short named combination of **resource + temperature + service + duration** (storage: measure + temperature + duration). Included km / hours are not in the bundle: they follow `service_terms`. Add-ons are never in a bundle; they are linked to the agreement. `bundles`: code (Intra-M-Ace-A, WH-M-Pallet-F), name, category. `bundle_items`: one row per component, each a foreign key to `resources` or `price_lookups`. |
| `addons` (4–6) | 15 | `serviceitems` | **Update**: `kind = addon`, `unit` (blank = at actuals → `pricing_type = market`), `own_line`, `needs_contract`, `only_duration`, `is_common`. **Common** add-ons (2026-12-06) serve transport and storage: Inward (unloading), Outward (loading), Mathadi; transport's Unloading and Loading (Mathadi) were merged into them. On a transport contract they are per trip on actuals with no storage card. |
| `rate_card` (12) | 21 rows × 6 cities | `citypricelist` (45) | **Update**: one row per resource × temperature × service × duration (or add-on) × city (rate, `from_date` = go-live). Add `rate_basis` (unit / per_km) and `extra_km_rate` / `extra_hour_rate`. Today's 45 rows are closed. |
| `capacity` (12) | 5 | **new** `storage_capacity` | **New table**: **warehouse** × measure × temperature → capacity booked (our minimum commitment to the warehouse supplier, see `price_book_migration.md` §7). |
| `cust_items` (7) | 158 | `brand_contracts` (2) + `brand_contract_lines` (2) | **Update / redesign** (only 2 test rows today). **Header** = customer × city (`customer_id`, not `brand_id`; dates, cancellation penalty, status). **Line** = one agreement: `agreement_no` (C153 / A156), either `bundle_id` or its components (`resource_id`, temperature, service, duration: a-la-carte; 73 bundle and 22 a-la-carte main lines on 2026-12-06), `warehouse_id` (the city's warehouse; add-ons follow their contract), kind (contract / rate), item, `commit_qty`, rate, `rate_basis` (per km), `trip_km`, `incl_km` override, billing `cycle`, `discount_perc` + `discount_ref_rate` (fixed on confirm), `parent_line_id` (add-on attached to a contract, `for_agr`), `for_resource_id` (`for_vehicle`), `vehicle_id` (dedicated), confirmed, note. |
| — | — | `brandpricelist` (2) | **Keep** for ad-hoc brand-wide discounts. The form's discounts sit on each agreement line instead. |
| `gen_bills` (10) | 17 | **new** `invoices` + `invoice_lines` | **New tables** (the app has none). Header: invoice No (C153/1), customer, city, contract, period from / to, status (draft / approved / exported), totals. Lines: kind (main / additional / add-on), item, committed, qty, rate, share of month, amount. **Import October's 17 or not: to decide.** |
| `bill_lines` (9), `trips` (11) | 223 / 631 | — | **Not migrated**: October working, not master data. The form and the Excel keep them for reference. |
| `meta`, edits, backups, formula log, AiCoLo log | — | — | **Not migrated**. |
| — | — | `order_charges` | **Keep**. Afterwards: price delivered orders from the new contract lines (per-km bundles, add-ons) and feed `invoice_lines`. |

### Shape agreed 2026-12-06 (overrides the rows above where they differ)

- **Scope:** transport and warehousing (storage) only, with their add-ons. Consumables and train are left out for now (36 agreement rows).
- **Two separate models:** each has its own resources, add-ons, bundles, bundle components, city rates, agreement headers and lines.
  - **Transport:** `transport_resources` (vehicle sizes), `transport_addons`, `service_terms`, `transport_bundles` + `transport_bundle_components`
    (service, duration, resource, temperature), `transport_city_rates`, `transport_agreements` + `transport_agreement_lines`.
  - **Warehouse:** `warehouse_resources` (measures), `warehouse_addons`, `warehouse_bundles` + `warehouse_bundle_components` (duration, resource,
    temperature), `warehouse_city_rates`, `storage_capacity`, `warehouse_agreements` + `warehouse_agreement_lines`.
  - **Common add-ons** (Inward, Outward, Mathadi) are listed in both add-on tables. On a transport agreement they are per trip.
- **Codes only:** tables store codes (foreign keys), never names or anything that can be derived.
  - City comes from the warehouse. The add-on/bundle/component columns replace "what". The parent replaces for_vehicle.
  - "Agreements per bundle" counts and committed totals are worked out when needed, not stored.
- **Agreement header** = customer × **warehouse** (the city comes from the warehouse). It holds start, end and penalty, which are empty today.
  This replaces "header per city, warehouse on each line" (confirmed).
- **Agreement line:** agreement_no, header, kind (contract / rate), line_type (bundle / a-la-carte / addon), bundle *or* components, addon,
  per (warehouse add-on basis), parent (the contract an add-on belongs to), commit_qty, rate, `billing_cycle` (always a cycle value; add-ons
  take their contract's), discount. Transport lines also have trip_km and from / to city (variable-km inter-city trips), plus
  incl_km / incl_hours (an agreed override only).
- On 2026-12-06: transport 35 headers, 78 lines (49 bundle, 20 a-la-carte, 9 add-on); warehouse 25 headers, 47 lines (24 bundle, 2 a-la-carte, 21 add-on).

## 2. Decisions

**Settled (user, 2026-12-05)**
- **No more Total Sync** once CoLo has the contract segment; only Catch-up and Replay (practice). Catch-up and Replay *upsert*
  `cities`, `brands`, `vehicles` from live (`delete_missing=False`): local-only rows and columns survive, but a row whose id
  also exists in live gets overwritten. New local rows get the **next id after the table's highest** (user, 2026-12-06; a row live later creates with the same id would overwrite ours),
  or live is the place to create them. CoLo can therefore extend `brands` (GSTIN, billing name) instead of a separate table:
  `billing_customers` is dropped from the plan if the user agrees.
- **Vehicles: three kinds**
  - **Own:** registration No; owner = "Own".
  - **Contracted:** registration No; owner = the vendor.
  - **Day hire:** no fixed record. Only per hire: the trip it was hailed for, GPS and temperature-tracking login, and the
    registration No if known.
  - So own and contracted vehicles = `vehicles` (owner in `vehicleownership`) plus their size (resource) and vendor. Day hire =
    a per-trip table **`trip_hired_vehicles`** (trip, size, vendor, registration No, GPS / temperature tracking credentials).
    The credentials need storing securely (not plain text in reports); to design with that table.

- **Warehouses (2026-12-06):** city rates stay **per city** (the same in every warehouse of a city). The agreement header is
  **customer × warehouse** (confirmed by the user, 2026-12-06): the city comes from the warehouse, and lines inherit the warehouse from their header.

**Open**
1. ~~Inventory management and reimbursements: add-ons or categories?~~ **Add-ons** (user, 2026-12-06): A13 Inventory management (warehouse, per month) and A03 Toll (transport, at actuals; replaces the old "Toll or Other Reimbursements"). Categories 3 and 5 are deactivated with the old items (15, 16, 21) at the switch-over.
2. October's 17 generated invoices: import, or start invoicing from go-live?
3. ~~Go-live date~~ **2026-11-01** (user, 2026-12-06): `from_date` of the imported rates and agreements.
4. Old 29 items: deactivate (proposed) or map each to a new bundle?
5. MumbaiB2B in the app: keep it as a city for now (live uses it), map its orders to Mumbai + Bhiwandi in reports; retire once CoLo
   carries the warehouse layer.

## 3. Process: one table at a time (agreed 2026-12-05)

The master Excel **`forms/Cologic_Master_Data.xlsx`** (one sheet per table) becomes the source of truth, replacing the
Excel seed (`CoLogic_ERP_Final.xlsx`) plus the edits file. The user can open it and check. For each table:

1. **Extract.** Read the table's final values from the running form (headless read of `priceBook.calc.state()`: the form derives part
   of its data while running), and write its sheet in the master Excel. Columns: the form key (B04, CI153…) as the stable ID, the
   fields, and `app_id` (filled after import). Nothing about history.
2. **Check.** The user opens the sheet and confirms or corrects it. Corrections can be made in Excel.
3. **Re-wire the form.** The generator reads that table from the master Excel instead of the old seed. The table's old entries in
   `price_book_user_edits.json` are dropped (they are now in the sheet). The form is rebuilt; it must look the same (compare the
   page snapshots before and after).
   Further edits to that table in the form go to the edits file again and are folded back into the sheet by re-running step 1.
4. **Import into CoLo** (local DB), done by Claude:
   - Back up the target tables first (`pg_dump -t … > C:\Cologic_Skien\db_backups\`).
   - Migration SQL for any new columns or tables (one transaction).
   - Upsert script with a `--dry-run` report (insert / update / unchanged / not mapped).
   - Real run, then write `app_id` back to the sheet.
5. **Verify CoLo.** Backend starts; Contract Management, the price calculator (`/contracts/quote/*`), Secondary Orders charges and
   Trip Planning still work; `npx tsc --noEmit`; Catch-up preview (`dry_run`) still runs. A new rate changes the charge estimates
   of orders not yet delivered (delivered ones are frozen). Fix anything broken before the next table.
6. **Next table.**

**Sequence for the 2026-12-06 shape** (progress detail; the current plan is §4)

Tools (removed 2026-12-07, in git history): `backend/tools/master_import.py <table> [--apply]` (dry run by default; `--apply` backs up the target tables to
`C:\Cologic_Skien\db_backups\`, imports, writes the new app ids back into the sheet) and `backend/tools/colo_smoke.py [--live]`
(main CoLo read APIs on the running backend; `--live` adds a Catch-up preview). New tables are created next to the old ones,
so the existing pricing (serviceitems / citypricelist / brand_contracts) keeps working until the code is switched over.

| # | Table(s) | Depends on | Status |
|---|---|---|---|
| 1 | Cities, warehouses | — | **Done 2026-12-06**: 11 matched; Ahmedabad (city 7) and WH_Ahm 01 (warehouse 292) inserted; smoke 22/22 |
| 2 | Categories (`servicecategories` + `code`) | — | **Done 2026-12-06**: `migrations/006_master_categories.sql`; T = 1 Transportation, WH = 2 (Storage renamed Warehousing); 3–5 left for the old items |
| 3 | Lookups (`price_lookups`) | — | **Done 2026-12-06**: `migrations/007_price_lookups.sql`; 17 rows; KM1940 deactivated after the form dropped it |
| 4 | Customers (`brands` + billing columns; new ones max + 1) | — | **Done 2026-12-06**: `migrations/008_brand_billing.sql` (local columns `customer_code`, `billing_gstin`, `billing_accounts`); 12 linked, 21 new brands (40–60); the form links customers by `customer_code` (v112) |
| 5 | Transport: resources → add-ons → service terms → bundles + components → city rates → agreements + lines | 1–4 | Resources **done 2026-12-06** (`009_transport_resources.sql`, 9 sizes; B07 "Not stated" left out, unused); add-ons **done** (`010_transport_addons.sql`, 10 incl. the 3 common ones, per trip at actuals); service terms **done** (`011_service_terms.sql`, 4); bundles **done** (`012_transport_bundles.sql`, 9 bundles × 4 components) |
| 6 | Warehouse: resources → add-ons → bundles + components → city rates → storage capacity → agreements + lines | 1–4 (common add-ons: 5) | |
| 7 | Later: vehicle sizes (`vehicle_resources`), invoices | 5 | |

**Order (easiest first)** — superseded by §4, kept for reference

| # | Table | Into CoLo | Note |
|---|---|---|---|
| 1 | Cities, warehouses | `cities` (6, already mapped), `warehouses` (own, mapped by `app_warehouse_id`) | Proves the pipeline end to end; no data change expected |
| 2 | Categories | `servicecategories` (+ code, Train) | Small; needs open decision 1 |
| 3 | Lookups: temperatures, durations, services, included km / hours, service terms | new `price_lookups`, `service_terms` | New tables only, nothing in CoLo uses them yet |
| 4 | Resources: vehicle sizes, storage measures, consumables, train | new `resources` (add-ons follow the category) | ₹/km, ₹/hour, payload |
| 5 | Customers | `brands` (+ GSTIN / billing columns; new ones max + 1) | Match by `app_brand_id`; check names |
| 6 | Add-ons | `serviceitems` (kind = add-on) | |
| 7 | Bundles | new `bundles`, `bundle_items` (no items table; the old 29 `serviceitems` deactivated) | Open decision 4; pricing code must handle both until step 5 of the migration plan |
| 8 | City rates, storage capacity | `citypricelist` (+ rate basis, extra km / hour), new `storage_capacity` | Changes charge estimates: verify carefully |
| 9 | Own and contracted vehicles | `vehicles` (owner / vendor) + new `vehicle_resources` | Day hire comes with trips (`trip_hired_vehicles`) |
| 10 | Customer agreements | `brand_contracts` + `brand_contract_lines` (redesigned) | The big one; after the data review is done |
| 11 | Generated invoices | new `invoices`, `invoice_lines` | Only if open decision 2 says import |

After the last table: backend and screens on the new tables (pricing, order charges, invoice generation, the agreements grid and
the Invoices page), then AiCoLo and Tally (`docs/price_book_migration.md` §5–6). Then retire the form; the edit backups, formula
log and edits file can go.

## 4. Plan from 2026-12-06: CoLo is the system of record (supersedes §3 steps 3 and 6 and the old order table)

**Decided (user, 2026-12-06):** from here on all work is on CoLo. The form becomes part of CoLo's **Admin** segment: once the
tables are migrated, its tabs are rebuilt there (the user will ask). So:

- **The CoLo DB is the source of truth** for every migrated table. The master Excel is only the hand-over file (form → Excel →
  DB); the form is **not** re-wired to read it.
- **Until a tab moves into Admin, the form stays the editing tool** for its tables. Edits made there after an import are brought
  in by re-running `master_import.py <table>` (idempotent: upsert by code, rows gone from the sheet are deactivated). Right
  before a form tab is retired, all its tables are re-imported once more; after that the tab is read-only.
- New ids: next after the table's highest (no more Total Sync). New tables sit next to the old ones until the switch-over (C).

### A. Finish the tables (form → Excel → DB, foreign keys first)

| # | Table(s) | Depends on | Status |
|---|---|---|---|
| A0 | Cities, warehouses · categories · lookups · customers | — | Done |
| A1 | Transport resources · add-ons · service terms · bundles + components | A0 | Done |
| A2 | Transport city rates | A1, cities | **Done 2026-12-06**: `013_transport_city_rates.sql`; 56 rows (11 rates; R10 / R12 Mumbai only), from 2026-11-01, open-ended. No city rate for bundles Inter-M-24-C, Inter-T-8-F, Intra-M-8-C, Intra-T-8-C (Intra-T-14-C: Mumbai only): their agreements carry the agreed rate |
| A3 | Transport agreement headers (customer × warehouse) + lines (bundle or components, add-ons → parent line) | A1, A2, customers, warehouses | **Done 2026-12-06**: `014_transport_agreements.sql`; 35 headers, 78 lines (50 bundle, 19 a-la-carte, 9 add-on); start / end / penalty empty (to fill in CoLo); C179's formula qty = 461.47 km |
| A4 | Warehouse resources · add-ons (common ones share their transport code) · bundles + components | A0 | **Done 2026-12-06**: `015`–`017`; 3 measures (CFT, Sq Ft, Pallet), 6 add-ons (A07 / A08 / A10 common: per pallet / box here), 2 bundles × 3 components |
| A5 | Warehouse city rates · storage capacity (warehouse × measure × temperature) | A4 | **Done 2026-12-06**: `018`, `019`; 37 rates from 2026-11-01 (R15 pallet: no Ahmedabad; R16 CFT: Mumbai and Ahmedabad only); storage capacity table ready, **all 23 slots empty** (to enter in CoLo or the form) |
| A6 | Warehouse agreement headers + lines | A4, A5 | **Done 2026-12-06**: `020_warehouse_agreements.sql`; 25 headers, 47 lines (24 bundle, 2 a-la-carte, 21 add-on); no agreement number in both models |
| A7 | Vehicles: `fleet_vehicles` (registration → size, temperature, customer, base warehouse, agreement line, ownership / vendor / model / GPS; `app_vehicleid` links to live's `vehicles`) | A1 | **First fill 2026-12-06** from the October bills (`backend/tools/vehicles_from_bills.py`, migration 021): 13 vehicles (Desi Farm Pune 11, Shri Krishna Mumbai 2). Ownership, vendor, GPS to be filled by the user. Day hire comes later with trips |
| A8 | October's generated invoices (`invoices`, `invoice_lines`) | A3, A6 | **Not imported** (user, 2026-12-06): invoices will be generated in CoLo |

Each step: dry run → apply (backup) → re-run shows no change → `colo_smoke.py` (`--live` now and then).

### B. Form tabs → CoLo Admin (**done 2026-12-06**: Admin Operations menu; API `backend/admin_api.py`, screens `frontend/src/components/admin/pricebook/`, check `backend/tools/admin_check.py`)

| Form tab | Becomes in CoLo | Tables |
|---|---|---|
| 1 Cities (+ warehouses) | Admin › Distribution Network (exists): own warehouses per city | cities, warehouses |
| 2 Customers | Admin › Brands (exists) + billing fields (code, GSTIN, accounts) | brands |
| 3 Categories | Admin › Price Book › Categories | servicecategories |
| 4 Transport bundles | Admin › Price Book › Transport: resources, add-ons, service terms, bundles | transport_* , service_terms, price_lookups |
| 5 Storage bundles | Admin › Price Book › Warehouse: measures, add-ons, bundles | warehouse_* |
| 12 City rates & capacity | Admin › Price Book › City rates (transport / warehouse) and Storage capacity | *_city_rates, storage_capacity |
| 7 Customer agreements | Admin › Agreements: headers per customer × warehouse, lines (bundle or a-la-carte, add-ons under their contract), search | *_agreements, *_agreement_lines |
| 10 Generated bills | Invoices: generated from agreements + delivered orders / trips; draft → approved → exported (Tally) | invoices, invoice_lines |
| AiCoLo | Merged into CoLo (the assistant), with invoicing tools | — |
| 6 Other items (consumables, train) | Not moved now (out of scope); kept in the archived form / Excel | — |
| 8 Reconciliation, 9 October bill lines, 11 Trips, 13 Review & save | Not moved: October working / not needed (the DB saves) | — |

The old **Contract Management** screens (Categories, Items, City Rates, Rate Contracts, Contracts) were **retired 2026-12-06** (components deleted; menu item removed). Price Check is kept as a Price Book tab, still on the old pricing until C1.

**Built (2026-12-06):** Customers (brands + code, billing GSTIN, billing accounts; replaces the empty Brands menu item), Cities & Warehouses (own warehouses; stores stay on Distribution Network), Price Book (Categories · Transport: bundles, service terms, vehicles, components, add-ons · Warehouse: bundles, measures, durations, add-ons · City Rates & Capacity: amount per city, dated (a change closes the current row the day before; a future date schedules it) · Price Check), Agreements (headers per customer × warehouse, lines bundle / a-la-carte / add-on under its contract, city card and discount, search by A37 / C153 / 37 or text, contract dates), Vehicles (`fleet_vehicles`). Each screen: edits save per cell; new ids max + 1, new codes next in the shared series (B## resources, A## add-ons, R## rates, K## capacity, C### / A### agreement lines, TH### / WH### headers, C## customers). Bundles are create-only (note and active flag editable). `master_import.py --apply` now refuses without `--force` (it would overwrite edits made in CoLo); dry runs still compare.

### C. Switch-over (after the catalogue and agreement screens exist)

1. Pricing on the new tables: `pricing.py` / `order_charges` read bundles, service terms, city rates, agreement lines and
   add-ons (per-km inter-city trips, extra km / hours, common add-ons per trip at actuals). Delivered + priced charges stay frozen.
2. Trip Planning, Secondary Orders, Trips and the booking form show charges from the new pricing; the CoLo assistant's prompt
   and tools move to the new tables.
3. Deactivate the old `serviceitems` (29), `citypricelist`, `brandpricelist`, `brand_contracts` and categories 3 and 5 (ids kept
   for existing `order_charges`).
4. Archive the form, the master Excel, the edits file, backups and formula log.

**Open decisions still needed:** 4 (old items: deactivate, proposed; part of C3),
5 (MumbaiB2B).
