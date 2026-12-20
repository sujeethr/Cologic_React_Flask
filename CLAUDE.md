# Cologic ERP (React + Flask) — notes for Claude

A local rebuild/practice copy of **Cologic ERP**, a logistics system that moves brands' products
(mostly frozen desserts) from brand warehouses into Cologic city warehouses (primary orders) and
on to retail stores (secondary orders). The **live system is a .NET/C# app** whose source is one
level up (`C:\Cologic_Skien\Cologic.Portal`, `Cologic.Erp`, …): read it to see how live behaves
(e.g. `TransactionBL.cs`, `WarehouseRepository.cs`, `OrderJournalController.cs`).

## Running it

- Backend: Flask, `backend/`, port 8000 — `backend\venv\Scripts\python.exe -X utf8 backend\app.py`
  (`-X utf8` is required: the logs print emoji). Debug reloader is on, but **`.env` changes need a
  full restart** (`load_dotenv` doesn't override variables already set).
- Frontend: React/TypeScript/MUI, `frontend/`, port 3000 — `npm start`.
- Both are defined in `.claude/launch.json` (start with the preview tools).
- Database: local PostgreSQL 17, `127.0.0.1:5432`, database `cologictest`.
- Live database (read-only login `uatuser_ro`, `LIVE_DB_*` in `.env`): it allows very few
  connections; "too many connections for role" means the user has pgAdmin connected — ask them.
- Type-check the frontend with `npx tsc --noEmit -p .` (in `frontend/`).

## `backend/.env` (gitignored — never print or commit values)

`DB_*` (local DB), `LIVE_DB_*` (live, read-only), `JWT_SECRET_KEY`, `SECRET_KEY`,
`JWT_ACCESS_TOKEN_HOURS` (0 = sign-ins never expire), `ANTHROPIC_API_KEY` (CoLo),
`ASSISTANT_DB_USER` / `ASSISTANT_DB_PASSWORD` (CoLo's read-only DB login `cologic_assistant_ro`:
SELECT on schema `inventory` only), `GOOGLE_MAPS_API_KEY`. The Vertex AI service-account key is in
`backend/config/credentials/` (also gitignored).

## Working agreement with the user

- **The user runs Replay, Catch-up, Total Sync and all planning activity** (creating orders,
  assigning trips, loadout, delivery, inwarding). Don't change their practice data. Verify with
  previews (`dry_run`), read-only queries, transactions you roll back, or a background browser tab
  where you don't commit. Ask before any test that must change data.
- Explain plans before large changes. Commit / push only when asked (they work directly on `master`).
- Never commit `backend/uploads/invoices/*.pdf` (customer invoices; 20 older ones are already in
  git) or `.claude/`.

## How the business data works (match live)

- **Statuses are numeric** (`inventory.status_codes`, `backend/services/statuses.py`, `migrations/005_status_codes.sql`):
  the app reads and writes `status_id` on `secondaryorders`, `primaryorders` and `trips` (local-only columns),
  never the text. Secondary: 10 Uploaded (saved from an uploaded invoice; needs Accept) → 20 Accepted → 30 Planned
  → 40 Loaded out → 50 Delivered → 60 Completed (90 Cancelled). Primary: 10/20/60/90. Trip: 30 Planned → 40 Loaded
  out → 50 Delivered (all orders delivered) → 60 Completed (only via "Complete trip", `POST /trips/<id>/complete`).
  Use the constants/helpers (`statuses.set_secondary`, `>= statuses.DELIVERED`, `sync_trip`); the app also writes
  the live text (`order_status` etc., e.g. Loaded out → 'Planned') for reports. Every Total Sync / Replay / Catch-up
  calls `statuses.refresh_from_text()` (keeps a finer local status while live's text still matches it).
  Reports may use the text until the one-time migration. Planned orders stay editable until the last moment.
  (`beat_management.py` still uses its own `trips.trip_status` text values.)
- `trips.trip_status` is **never updated** by the order flow (always `planned`); work out a trip's
  real state from its orders and warehouse orders (see `backend/trips_api.py`).
- **Order journal** (`inventory.orderjournal`) is the order's history; the app writes entries the way
  live does via `backend/services/order_journal.py` (booked / assigned a trip / removed from trip /
  dispatched / delivered / reached destination). Journal numbers = max + 1 under an advisory lock.
- **Warehouse, not city** (2026-12-07, migration 026, `backend/services/operating_warehouses.py`): trips are planned and run per
  Cologic warehouse (`wh_type = 'own'`); the city is derived from the warehouse. `trips.warehouse_id`, `vehicles.home_warehouse_id`
  (live's `vehicles.warehouse_id` stays the vehicle stock location) and `planning_rules.warehouse_id` are local; secondary orders
  use `origin_warehouse_id`. WH_Mum 01 (1) serves Mumbai + Pune; Bhiwandi Warehouse (113) is the old MumbaiB2B. Trip Planning,
  Vehicle Assignment, rules / Suggest, Trips, Driver Assignment (beats), Loadout and Admin › Vehicles pick a warehouse
  (`GET /orders/trip-planning/warehouses`, `warehouse_id` params); brand group keys are `brand_warehouse`. Don't add new
  filters on `trip_city` / `order_city` / `vehicles.city` text.
- Warehouse city comes from `warehouses.warehouse_parent_city_id` → `cities` (the text column
  `warehouse_parent_city` was dropped locally; `Warehouse.warehouse_parent_city` is now a property).
- Order attachments: `inventory.secondaryattachmentmaps.attachmentid` → `contents."ContentFiles"`
  (file bytes in the DB). Locally only ~950 old scans exist; live's `contents` schema isn't readable
  with `uatuser_ro`.
- Trip ids and warehouse-order ids are "max + 1" — allocate them under an advisory lock.
- JWT identity from the web app is the numeric login id (`admin."Logins"."LoginIID"`, e.g. "2"),
  not the email; use `models.user_label()` for logs and `_user_numeric_id()` for integer columns.

## Sync from Live (`backend/sync_api.py`, `backend/services/*_sync.py`, page "Sync from Live")

- **Total Sync** mirrors the synced tables (`total_sync.SYNC_TABLES`) from live; local-only tables
  and columns are kept. See `SCHEMA_COMPARISON.md`.
- **Replay from date** rewinds local data and stock to a date and brings live's orders from that
  date **up to today** back as Accepted practice orders (with their "booked" journal entries).
- **Catch-up from date** (screen name: **"Roll back and refresh from live"**) resets everything from a date (incl. older orders worked on after it) to
  live's current state. Finish practice with Catch-up from the replay's date.
- **Master-data ETL** (`backend/services/master_etl.py`, `TRANSFORMS` ETL01, ETL02 …): CoLo's corrections to live's master
  data, run at the end of every Catch-up / Replay / Total Sync (and `backend/tools/master_etl.py [--apply]`). Idempotent and
  guarded by name. ETL01 merges city MumbaiB2B (6) into Mumbai (4); ETL02 puts warehouse 113 in Mumbai; ETL03 keeps ids of
  rows created in CoLo (`brands.colo_created`, ids 40–60 + new ones max + 1): `master_etl.begin()` runs before a sync writes,
  gives a live row whose id is taken the next free id (`inventory.etl_id_map`), and `map_rows()` in every copy path switches
  that row and live rows pointing at it; colo_created rows are never deleted as missing. Covers cities (Ahmedabad 7),
  brands and warehouses (WH_Ahm 01 292); Admin-created rows are flagged. ETL04 marks test brands inactive; ETL05: a customer (partner)
  warehouse from live is active (`warehouses.active`, local) only when used = a primary order picked up from it (intercity
  deliveries to be added), else idle; CoLo-added ones are left to the user; a primary-order booking activates its origin; ETL06 trims warehouse names; ETL07 hides 7 unused vehicle-type warehouses; ETL08 lists new live vehicle IDs; ETL09 fills trips / vehicles / planning rules' warehouse where empty (trip: its orders' warehouse, else the vehicle's home; vehicle: its trips', else its city's main warehouse) and makes city text follow city ids; ETL10 adds new own / partner warehouses as locations (ETL03 also protects CoLo store / location ids).
  All live and CoLo brands are kept (no merging). Add new fixes there.
- Real runs are logged in `inventory.sync_history`; the page shows an active replay and pre-fills
  Catch-up's date. Backups: `C:\Cologic_Skien\db_backups\` (`pg_restore … --clean --if-exists`).

## Features added in 2026-11 (where to look)

- **AiCoLo** (in-app AI assistant, read-only; was "Ask CoLo"): `backend/assistant_api.py`, `backend/services/assistant/`,
  `frontend/src/components/assistant/AssistantPanel.tsx`. Claude Opus 5.5 via the Anthropic API
  (or Vertex fallback); every turn logged in `inventory.assistant_audit_log`. Its prompt (`agent.py`) carries the data model
  (incl. 006–028), screens and `docs/billing_rulebook.md`; `tools.py` `REPORT_TABLES` lists what it may read and hides
  sensitive columns (driver licence / Aadhaar, vendor GPS login) — the DB login can still read them until a REVOKE is run.
- **Planning assistant**: `backend/planning_api.py`, `backend/services/planning/suggest.py`,
  `TripPlanningPage.tsx` ("Suggest", "Rules"). Rules first (`inventory.planning_rules`), then past
  trips (a store's usual vehicle predicts 90–100%); suggestions are only staged, never committed.
- **Trips** screen: `backend/trips_api.py`, `TripsPage.tsx`, `TripDetailDialog.tsx`.
- **Order screens**: `OrderViewDialog.tsx` (order + invoice side by side), `OrderJournalDialog.tsx`,
  "Search all orders" on Secondary Orders.
- **Invoice extraction**: Vertex AI `gemini-2.5-flash-lite` (`backend/config/vertex_ai_config.py`;
  2.0-flash was retired); the prompt lives in `inventory.settings` (`VERTEX_SECONDARY_PROMPT`).

- **Old price book** (screens retired 2026-12-06; nothing prices on it since 2026-12-20; tables dropped at the clean-up): `backend/contracts.py`, `frontend/src/components/contracts/PriceCheckTab.tsx`
  (Items, City Rates, Rate Contracts, Contracts tabs); schema in `migrations/002_price_book.sql`.
  Items have `pricing_type` contract | rate (ad-hoc) | market, a unit, an "over the allowance" ad-hoc
  item and (per-drop items) vehicle types. City rates and rate contracts are dated rows (empty to_date =
  open-ended; a new value closes the old row; overlaps refused). Rate contracts = brand + item discount,
  same in every city. Contracts = header (brand, city, dates) + lines (item, qty/month, agreed rate,
  dedicated vehicle for hires). Price calculator: `backend/services/pricing.py` (`quote_item`,
  `quote_drop`, `quote_secondary_orders`; API `/contracts/quote/*`; "Price Check" tab). A drop = one
  store + trip + brand; dedicated contract vehicle → included, else per-drop item for the vehicle type
  (4W assumed before a vehicle is assigned) at city rate − rate-contract discount; no rate → warn only.
  The per-drop pricing (`services/pricing.py`, `order_charges.py`, table `order_charges`, the per-order Charges column) was removed
  2026-12-20: distribution is priced on v2 (see "Distribution on v2" below).

- **Store coordinates** (batch job): `backend/geocode_stores.py` + `backend/services/store_geocoding.py`,
  table `inventory.store_geocodes` (`migrations/004_store_geocodes.sql`). Per store: `stores.address` if
  Google places it precisely → the Ship To address Gemini reads from the store's invoices (live content
  store; 2 invoices agreeing wins; an invoice point shared by 3+ stores = head office, redone without
  invoices) → Places search by name near the locality → locality centre. Results 15+ km from the store's
  locality are `far`, 75+ km from every Cologic city `out_of_city`; only high/medium/low are copied into
  `stores.latitude/longitude` (never replacing live's own coordinates). **Total Sync overwrites them:
  run `geocode_stores.py --apply` after a sync.** `--check N` measures accuracy against live's coordinates.
  (The old address-only scripts `bulk_geocode_stores.py` / `manual_bulk_geocode.py` were removed 2026-12-19.)

Local-only tables the syncs never touch: `sync_history`, `planning_rules`, `assistant_audit_log`,
`trip_assignments` (route plans; cleared for trips that syncs reset), `store_geocodes`, plus contracts, price lists etc.

## Price book → CoLo (tables and screens done 2026-12-06; switch-over next)

The CoLo DB is the source of truth. Tables: migrations 006–021 (price_lookups, transport_* / warehouse_* resources, add-ons,
bundles, city rates, agreements + lines, service_terms, storage_capacity, fleet_vehicles; brands.customer_code / billing_*).
Screens: **Admin Operations** menu (Customers & Vendors (parties: customers BR##, vendors V###, contacts; `PartiesPage.tsx`), Cities & Warehouses, Price Book (v2: Items, Rate Card, Categories; see
below), Agreements, Vehicles (vehicle IDs + trucks + vendors, `backend/vehicles_api.py` at `/api/v1/admin/fleet`, `VehiclePicker.tsx`; docs/vehicle_schema.md; Trip Planning / Vehicle Assignment / Trips show name + the truck on the date via `vehicles_api.vehicle_extras()` and `trips_api`, searchable by registration), Distribution – Stores (`StoresManagement`), Distribution – Warehouses (customers'
partner warehouses + vehicle stock locations; live rows: only address / coordinates / active editable, `live_locked`)), `frontend/src/components/admin/pricebook/`, API `backend/admin_api.py`
(`/api/v1/admin/*`). The open screen is in the address (`#admin-agreements:warehouse`, `#admin-pricebook:rates`). Check after a
change: `backend/tools/admin_check.py [screen]` (in-process, every write rolled back) and `backend/tools/colo_smoke.py [--live]`.
The one-time form is retired. Its files (`forms/`, incl. `price_book_snapshot.json`) and `price_book_server.py` were moved to
`C:\Cologic_Skien\archive_2026-12-19\` on 2026-12-19; its builder, the October bills inputs and `master_import.py` were removed
2026-12-07 (in git history).
Plan and what is left (C: pricing / order charges on the new tables, then deactivate the old tables): `docs/price_book_schema.md`
§4; business rules: `docs/billing_rulebook.md`. Invoices will be generated in CoLo (October's are not imported).
Line numbers run in one sequence, brand by brand (renumbered 2026-12-09 by a one-time tool, now in git history); new lines take the next number. The header code (TH / ST) only groups a brand's lines per warehouse.
**Import of the 30 Sep book** (Agmt & Contracts › Import, `backend/services/agreement_import.py`, API `/admin/agreement-import/*`):
per brand, one proposed line per form line (item → bundle / a-la-carte, add-on under its line; consumables / train refused),
October evidence (tab 9 bill lines, tab 11 trips, 1–15 Oct) and CoLo's match (rate on 1 Oct); Dry run, then Import (new lines
+ headers from 1 Oct; optional correction of a 1 Oct rate). Reads `forms/price_book_snapshot.json` (`services/october_form.py`);
that file is archived (see above), so Import refuses until it is copied back.
**No more Total Sync** (Catch-up / Replay still upsert cities, warehouses, vehicles; new local rows use the next id after
the table's highest; live creating the same id later would overwrite ours). **Customers (brands) are CoLo's own from 2026-12-11**:
no sync reads or writes `inventory.brands` (`total_sync.LOCAL_OWNED_TABLES`); a live order of a brand CoLo lacks shows in the
sync's orphan report, to be added by hand. November's 11 new customers were added 2026-12-11 (tool in git history).

## Transport: quote → trip → bill (phase 1 built 2026-12-07)

Point-to-point trucks for customers, separate from distribution trips (`inventory.trips`). Menu **Transport** (Sales Dashboard,
Quotes, Trip Board, Rate Approvals, Transport Billing, Transport Settings), `frontend/src/components/transport/`, API
`backend/transport_api.py` at `/api/v1/transport`, rules / price-book pricing / e-way bill adapter in `backend/services/transport/`,
tables in migration 027. Rules from the developer brief (`primary-transport-quote-to-bill-react-brief.md`) copied as is; design
`docs/transport_trips_design.md`; every call taken while building, with alternatives: `docs/transport_decisions.md`.
- **Locations = stores repurposed**: `inventory.locations` is a view over `stores` with `location_type_id` (1 Cologic warehouse,
  2 customer warehouse, 3 store, 4 other address). Anything about retail stores (store screens, order matching, geocoding)
  must filter `location_type_id = 3` (`Store.STORE_TYPE`).
- Transport trips carry `city_id` (the pickup's city), not a warehouse. Rate check, buckets, money: `services/transport/rules.py`.
  Rate and extras come from the price book (agreement > city rate > truck rate; market add-ons at actuals).
- CoLo roles (`colo_roles`, `colo_login_roles`; admin@cologic.com = Admin + Transport approver) decide rate approvals; screens
  are open to all until "Limit screens by role" is on. E-way bill generate / verify refuse until a GST provider is set up.
- Check: `backend/tools/transport_check.py` (brief's acceptance tests, one rolled-back transaction with an isolation guard).
  Note `admin_check`-style "commit = flush" harnesses lose earlier work when the API rolls back on a refusal; use savepoints.

- Trip drawer GPS map (`TripMap.tsx`, `GET /trips/<id>/track`, `POST /trips/<id>/positions`, table `transport_trip_positions`);
  "Simulate GPS drive" until a device / driver app posts fixes. Places without coordinates are geocoded approximately (not saved).

## Billing stage 1: transactions (built 2026-12-07)

Design, the 12 points and every assumption: `docs/billing_design.md`. Migration 028; `backend/services/billing.py` (never commits;
hooks run through `billing.safe()` in a savepoint so billing never blocks operations), API `backend/billing_api.py` at
`/api/v1/billing`, menu **Billing** (Revenue Dashboard, Transactions, Inward / Outward),
`frontend/src/components/billing/`. Transport and storage txns (header + lines, TT- / ST-YYMM-####), sources contract_month /
transport_trip / distribution_trip / inward / manual; status draft (in progress) → completed / cancelled. Hooks: transport trip
start / end (`transport_api`, imported as `billing_svc`), distribution trip status (`statuses.sync_trip`, `complete_trip`).
Ids written back to `transport_trips.txn_id` and `trips.txn_ids[]`. Billing starts `BILLING_START_DATE` (2026-12-01).
Demo video: `docs/demo/` (not in git).
Agreement lines have from / to dates (migration 029; empty = the header's dates) and are **versioned** (migration 032): a change
from a date (rate, item, committed <-> actuals) = `POST /admin/agreement-lines/<model>/<id>/version`: the version in force is closed
the day before, a new row starts on the date with prev_line_id = the old one; versions share the number's digits (`line_no`,
generated; C86 -> A86), add-ons in force move to the new version, dedicated vehicles follow; refused in a month already billed.
Old versions stay (transactions point at the version they were priced on). **Versioning is off while a brand's book is set up**:
`/version` refuses and the dialog only corrects in place until the brand's book is confirmed (a row in `inventory.agreement_books`; the tool `confirm_agreement_book.py` was removed 2026-12-19, in git history; `inventory.agreement_books`, migration 035; settings AGREEMENT_VERSIONING = 'on' = all brands).
Until then main lines can be deleted too (with their add-ons). A new version also re-prices transaction lines dated from its start
(`billing.reprice_versioned`: trip add-ons, trips on rate lines). Included km: the line's Km, else the standard in `service_terms`
(`billing.included_km`); the Km / Hours lists have "Other…" (a typed value adds a price_lookups row KM<n>). Pricing and seeding take the version in force on the
date. Screen "Agmt & Contracts" (was Agreements): v1/2 chips, "All versions", change dialog (new version / correct in place).
Codes: brands BR##, agreement headers TH### (transport) / ST### (storage), lines C### / A###.
A contract month is one transaction per line number: each contract version in force gets its share (committed × share at its
rate; thirds on 10-day cycle boundaries, else days), and a new version re-seeds open months (`billing.reseed_versions`, called by
`/version`); trips are re-charged against the version in force on their date.
Use of a contract month (migration 033, `billing.cover_line`): the seeded contract line is the allowance (cost fixed); each trip stays its own transaction line with covered_by_line_id = the seeded line and covered_qty = what it uses. Covered: ₹0, rate_source 'included'; beyond the committed qty: the contract rate, 'overage' (a line split when only part fits); month hire (P1 / P2) is covered without counting down. Nothing is added to the seeded month; used = sum(covered_qty). invoice_id on lines is for invoices (not built). Trip start hook covers automatically; POST /billing/txns/<type>/<id>/lines/<lid>/cover re-applies. Train consignments (service 'train', resource B15; add-ons A11 pickup, A12 delivery, A16 freight at actuals) and transport
manpower (A17, at actuals) were added by migration 034. What was billed in October (the form's bill lines; for Desi Farm's Pune inter-city the SNA truck bills) is in `inventory.billed_reference`
(migration 036, loaded once; loader in git history); view `billed_vs_colo` compares it with CoLo's transactions.
One brand's book + billing can be saved / put back on its own: `tools/brand_extract.py export|restore` (Desi Farm after October:
`db_backups/desifarm_october_done_20261209.json`, full copy `cologictest_desifarm_october_done_20261209.dump`).
Desi Farm's October import was a one-time tool (git history). 2026-12-09: agreements rebuilt from
the October bills: only Desi Farm lines kept, all as rate agreements (A); every header 1 Oct 2026, open-ended.
2026-12-19: workspace cleaned (one-off scripts, one-time tools and old backups removed; only the desifarm_october_done backups kept).
**Redesign in progress:** `docs/contracting_model_v2.md` (one items / agreements / usage / invoices / receivables model for all
categories, vendor side included); table extract `docs/data_model/Contracting_Data_Model_2026-12-19.xlsx`.

## Contracting v2 build (from 2026-12-19)

Plan and spec: `docs/contracting_model_v2.md`, `docs/data_model/Contracting_Data_Model_2026-12-19.xlsx`; the last step deletes every
table / view / column the build made unused (§7 of the doc). Apply migrations with `backend/tools/apply_migration.py <file.sql> [more]`
(dry run = rolled back; `--apply` commits; take a pg_dump first).
- **Masters (037, done):** `inventory.brands` was renamed to **`parties`** (brand_id → party_id, brand_name → name, customer_code → code,
  billing_gstin → gstin; every FK followed). Customers keep party_id = live brand_id; **vendors are parties with party_id = 100000 + n**
  (old vendor_id 1 / 4 → 100001 / 100004), so a future live brand id never lands on a vendor. **`brands` and `vendors` are now views**
  over parties (brands: plain writable view; vendors: INSTEAD OF trigger `vendors_view_write`, GPS login in `vendor_gps_accounts`,
  which AiCoLo's login cannot read; on the vendors view it gets only non-GPS columns). Existing code still uses them; new code uses parties.
  New: `party_contacts`, `service_categories` (T / WH / C / TR), `lookups`, `vehicle_types` (`registrations.vehicle_type_id`, kept in step
  with `size` by a trigger), `cities.state_code`, `warehouses.gstin`. Vehicles stay as vehicle IDs (`vehicles`) + trucks (`registrations`)
  + `vehicle_regn_periods`. `master_etl._fk_columns` maps brands → parties. Undo: `migrations/037_v2_masters_down.sql`.
- **Masters on the screens (038, done):** Admin › **Customers & Vendors** (`PartiesPage.tsx`, `#admin-customers:customers|vendors|contacts`;
  customers via `/admin/t/customers` = parties, new id = max below 100000 + 1; contacts `/admin/t/contacts`; vendors via `/admin/fleet/vendors`,
  now reading parties + vendor_gps_accounts directly). Vendors left the Vehicles screen. Trucks save `vehicle_type_id` (sizes from
  `vehicle_types`); a trigger keeps the old `registrations.size` B-code in step both ways (v1 pricing still reads it). parties.state_code
  follows the GSTIN (trigger). `/admin/options` has `vehicle_types` and `parties`.

## One trips table + live from 1 Dec 2026 (built 2026-12-19)

What is old / live / kept / v2: `docs/schema_map.md`. **Only live's orders and inventory are real**; CoLo's agreements, Trip Board and
billing data are dev data (old billing / quote tables emptied by migration 040; the v1 billing hooks are gone).
- **`inventory.colo_trips`** (was transport_trips) + `colo_trip_stops` hold every trip: kind distribution / intra / inter, source live
  (live's id) / colo (ids from 1,000,001) / excel. Trip Planning, Vehicle Assignment, Loadout, Driver Assignment and the Trips screen
  read and write it (`models.Trip`); filter `kind = 'distribution'` where only vehicle runs with orders make sense. The order tables'
  trip ids point here (their FKs to `inventory.trips` were dropped). `inventory.trips` = live's raw copy, never written by CoLo.
- **Syncs start 1 Dec 2026** (`colo_trips.SYNC_START`; Catch-up / Replay refuse earlier dates, API and screen). After each one
  `colo_trips.load_live_trips` upserts live's trips from that date (and older ones still carrying orders), drops CoLo-only
  distribution trips in scope with nothing on them, rebuilds drops and re-flags duplicates.
- **Trip sheets:** `backend/tools/import_trips_excel.py <xlsx> [--sheet AdHoc] [--batch NAME] [--apply]` (rules in
  `services/trip_import.py`: a row = a trip; dates before Dec 2026 read as December; unknown suppliers / places created and flagged in
  `import_note`; blank customer held; re-run adds only new rows). The AdHoc sheet (226 trips, batch "AdHoc Dec 2026") was loaded
  2026-12-19. Possible duplicates (same date + city + customer as a distribution trip) are decided on the Trips screen: "Same trip"
  copies the sheet row onto the distribution trip and cancels the Excel one; nothing merges by itself.
- Trip Board (`transport_api.py`) shows only trips with a `stage`; its old `source` column is `booked_via`, `pickup_date` → `trip_date`.

## Price Book on v2 (2026-12-20)

Admin › Price Book = **Items** (main items + add-ons, the add-ons each main item allows, bold = offered by default), **Rate Card**
(rate per item × city, dated: a new amount closes the old row the day before, a future date schedules it, blank = not offered; the
terms columns (included km / hours / drops, extra rates, floor, note) correct every city's row in force) and **Categories** (T / WH / C / TR).
API `backend/catalogue_api.py` at `/api/v1/admin/catalogue`; screens `ItemsTab.tsx`, `RateCardTab.tsx`, `CategoriesTab.tsx`; check
`backend/tools/admin_check.py catalogue`. The old Transport / Storage / City Rates & Capacity / Price Check tabs were removed (git
history); the old catalogue tables are frozen (nothing on a screen reads them since 2026-12-20; dropped at the clean-up).

## Agreements on v2 (2026-12-20)

Migration 042: `agreements` (header: party, category T / WH, warehouse, dates, billing cycle monthly / 10-day, status; codes TH### / ST###
kept), `agreement_lines` (one item each; `line_no` stable for life, code C### when `min_qty` is set = contract, A### = rate agreement;
add-ons via `parent_line_id`; a line with `route_km` is priced per trip for that route; included km / hours / drops) and
`agreement_line_prices` (dated price rows, no overlaps: unit_rate, overage_rate, extra km / hour / drop rates). No line versions: a price
change from a date closes the price in force the day before; the line id stays. The v1 headers / lines were carried over (versions →
price rows; `legacy_line_ids`), `vehicles.agreement_line_id` and `colo_trips.agreement_line_id` now point at v2 lines. Undo:
`migrations/042_v2_agreements_down.sql` or `db_backups/cologictest_before_v2_agreements_20261220.dump`.
API `backend/agreements_api.py` at `/api/v1/admin/agmt`; screen `AgreementsPage.tsx` (rewritten; Transport / Warehousing, prices on a date,
price history dialog); check `admin_check.py agmt`. The v1 `/admin/agreements*` and `/admin/agreement-import*` routes have no screen any more
(removed at the clean-up). The agreement-book set-up mode and versioning described above are v1 only.

## Trip Board quotes on v2 (2026-12-20)

Migration 043: a quote line / Trip Board trip asks for `vehicle_type_id` + temperature + intra / inter = a v2 trip item (`items.duration
= 'TRIP'`, stored as `item_id`); `resource_code` and `city_rate_id` are gone. `services/transport/pricing.py`: suggestion = the customer's v2
agreement line for the item (a route line only for its route; per-km items x km) > Rate Card (item x pickup city) > typed by hand (no truck
per-km fallback any more). Extras at End: agreement add-on line (under the trip's line, else the customer's) > the agreement line's extra km /
hour / drop rate > Rate Card add-on row (this size first) > the trip item's Rate Card extra rate > at actuals > not billed;
`transport_trip_charges.item_id` = the add-on item (`addon_code` stays the short A05 / A04 code). Sizes in `/transport/options` come from
`vehicle_types`. Check `transport_check.py`. Undo: `migrations/043_v2_transport_quotes_down.sql` or
`db_backups/cologictest_before_v2_quotes_20261220.dump`. The v1 price book / agreement tables are now read by nothing on a screen.

## Usage on v2 (2026-12-20)

Migration 044: `inventory.usage` (one main row per trip, extras under it via `parent_usage_id`; sell / rate_source / book_amount /
cost / vendor; invoice_line_id for invoices later). Built from trips by `backend/services/usage.py` (cursor, never commits):
`build_for_trip` rebuilds a trip's draft usage (rows on an issued invoice / confirmed are never touched; a draft invoice holding it is dropped); called at Trip Board End and its
correction (`transport_api`), the duplicate decision (`trips_api`), the trip sheet import and every sync (`load_live_trips`).
Trip Board trip = quoted rate (agreement / quote / hail = manual) + its charges. Sheet row = billed AS WRITTEN (Amount = sell,
Cost = buy, extras matched to add-ons by name, `SHEET_EXTRAS`), with the price book's amount in `book_amount`; cancelled sheet trips and
open possible duplicates get none; "Same trip" moves the row (with its customer) onto the distribution trip. The 211 AdHoc trips got
usage 2026-12-20 (`tools/build_usage.py [--apply]` rebuilds all). Screen Billing › Usage (`UsagePage.tsx`, `usage_api.py` at
`/api/v1/admin/usage`). Checks: `tools/usage_check.py`, `admin_check.py usage`, `transport_check.py` §6. Distribution trips get
usage when distribution pricing moves to v2 (step 6). Sizes without a Price Book trip item (e.g. 8 FT Chilled inter-city) keep item empty.

## Invoices and receivables on v2 (2026-12-20)

Migration 045 (undo `045_v2_invoices_down.sql`): `invoices` + `invoice_lines`, `receipts`, `credit_notes` + lines, `invoice_allocations`,
`number_series`, views `invoice_balances`, `customer_ledger`; `items.hsn_sac` / `gst_rate` (18) filled; settings COMPANY_LEGAL_NAME / GSTIN /
ADDRESS / PAN, INVOICE_DEFAULT_TERMS_DAYS (30), INVOICE_BANK_DETAILS (empty: fill before real invoices; the cog on Invoices edits them).
`backend/services/invoicing.py` (never commits): `build_month` rebuilds a month's DRAFTS (issued never touched) per customer × category ×
billing period (agreement cycle monthly / 10-day thirds): contract lines bill their fee (min_qty × unit_rate, a third per 10-day bill, part
periods / price changes by days); usage on a month-hire contract = included ₹0, on a per-trip contract the first min_qty of the calendar month
included, the rest overage (overage_rate, else unit_rate); rate lines at their amount; ad-hoc usage (no agreement line) on the customer's
monthly invoice for that billing GSTIN / state; extras follow their trip as add-on lines. Billing GSTIN = warehouse gstin, else COMPANY_GSTIN;
CGST + SGST when the customer's state = that state, else IGST; total rounded. Issue numbers CL/26-27/0001 (per FY, one series), due = agreement
/ customer payment days, else the default; usage confirmed. Cancel only with nothing knocked off (usage freed). Receipts RC/ (+ TDS) knocked
off oldest due first; credit notes CN/ against an issued invoice (≤ its taxable value). API `backend/invoicing_api.py` at
`/api/v1/admin/invoicing`; screens Billing › Invoices (`InvoicesPage.tsx`, printable tax invoice) and Billing › Customer accounts
(`AccountsPage.tsx`: outstanding + ageing, receipts, ledger). Check `admin_check.py invoicing`.

## Buy side on v2 (2026-12-20)

Migration 046 (undo `046_v2_payables_down.sql`; backup `db_backups/cologictest_before_v2_payables_20261220.dump`): vendor agreements are
`agreements` with side 'buy' (codes VT### / VW###; `agreements_api` takes `side`, screen Agmt & Contracts › Customers | Vendors,
`#admin-agreements:transport:vendors`); a buy line may name `agreement_lines.vehicleid` (the vehicle it hires). Customer-side code must
filter `side = 'sell'` (invoicing, Vehicles' dedicated lines do). Trip cost: `usage.buy_source` typed (sheet / Trip Board) wins, else
`usage.cost_usage` (called by `build_for_trip` and the vendor bill build): a monthly hire of the trip's vehicle = included (₹0), else the
vendor's rate line for the item (per-km items × est km), else none. `backend/services/payables.py` (never commits): `build_month` rebuilds
DRAFT vendor bills per vendor × billing period (hire / minimum fees, included / overage, trips, extras; own trucks (vendor_kind 'own')
none; trips with no cost reported); approve (VB/26-27/0001, refused when dated in the future; due = agreement / vendor days, else
VENDOR_DEFAULT_TERMS_DAYS 15), the vendor's own bill no. / date / amount recorded (difference shown), cancel only with nothing paid;
payments PV/ knocked off oldest due first. No TDS / GST yet. A period already approved / issued gets no second fee on rebuild (same in
invoicing). `build_for_trip` leaves a trip on an approved vendor bill alone and drops a draft bill holding it. API
`backend/payables_api.py` at `/api/v1/admin/payables`; screens Billing › Vendor bills (`VendorBillsPage.tsx`) and Vendor accounts
(`VendorAccountsPage.tsx`). Check `admin_check.py payables`.

## Distribution on v2 (2026-12-20)

Distribution trips are priced **per trip by the truck's size, one charge per customer on the trip** (drops not counted): the intra-city
trip item (`items.duration = 'TRIP'`) for the truck on the trip date (`vehicle_regn_periods` → `registrations` size + temperature);
the customer's sell agreement line for it > Rate Card (item × the trip's city, from its warehouse) > not priced (no vehicle / truck /
item / rate, said in the note). A vehicle dedicated to the customer (`vehicles.agreement_line_id`) = included ₹0 on that line; other
customers on it still pay. `backend/services/distribution_pricing.py` (`quote`, `trip_charges`, `trip_totals`, `plan_charges`).
Usage: one main row per customer whose orders on the trip are all delivered (`usage._distribution`; a customer billed by a matched sheet
row is skipped), rebuilt by `statuses.sync_trip` / Complete trip (`statuses.usage_for_trip`, savepoint) and every sync. Shown in the
Trips detail (Trip charges per customer), Trip Planning / Vehicle Assignment (trip and staged plan via `POST /contracts/quote/plan`).
Migration 047 dropped `order_charges` (backup `db_backups/cologictest_before_drop_order_charges_20261220.dump`). Check
`tools/distribution_check.py`. **No December distribution vehicle has a truck recorded yet**: they price once trucks are added
on Admin › Vehicles.

## Known gaps / ideas not done yet

- Settle Routes page is a placeholder, so the end-of-day "received into warehouse" step (which makes
  orders Completed) can't be practised locally.
- Planning assistant phase B (AI for "needs you" orders, plain-English rules); capacity checks
  need product weights.
- CoLo phase 2 (actions with approval cards); Trips screen is read-only (apart from Complete trip and duplicate decisions).

## Shell gotchas (Windows)

- In Git Bash, prefix commands whose arguments start with `/` (e.g. `/sync/replay`) with
  `MSYS_NO_PATHCONV=1`.
- Use `backend\venv\Scripts\python.exe` (no system `python` on PATH; a bare `python -` hangs).
- psycopg2: don't pass an empty params tuple to a query containing `%` (it formats it).
