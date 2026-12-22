# Schema map — what is old, what is CoLo's, what is defunct (2026-12-19; clean-up 2026-12-20)

Schema `inventory` in the local database `cologictest`. Four groups:

| Group | Meaning | Rule |
|---|---|---|
| **A · Live (old code base)** | Tables of the live .NET system: orders, inventory, stock, live's trips. The only production data. | Copied from live by Catch-up / Replay (`total_sync.SYNC_TABLES`). Never change their structure; local-only columns are allowed. |
| **B · Defunct (old CoLo pricing / billing)** | CoLo's first price book, agreements, transactions and Trip Board pricing. Dev data only. | Nothing new reads or writes them. Emptied freely; dropped at the end of the v2 build (`contracting_model_v2.md` §7). |
| **C · CoLo (kept)** | CoLo's own masters, operations and housekeeping. Dev, but the design stays. | New code builds on these. |
| **D · v2 (built / to build)** | The contracting v2 model: catalogue, agreements, usage, invoices, receivables, payables. | See `contracting_model_v2.md`. |

From **1 Dec 2026** live is read only for transactions booked on or after that date (orders, trips).

## A · Live (old code base) — synced, structure owned by live

| Area | Tables |
|---|---|
| Orders | secondaryorders, secondaryorderdetails, secondaryattachmentmaps, primaryorders, primaryorderdetails, primaryattachmentmaps, orderjournal, order_counter |
| Warehouse / stock | warehouseorders, warehouseorderdetails, warehouseattachmentmaps, inventories, inventoryjournal, products |
| Trips (live's) | **Dropped 22 Dec 2026 (migration 050):** trips, tripplannigs, trip_assignments. Live's trips are ignored; orders keep live's trip numbers (`trip_assigned`, `trip_number`, `warehouseorders.trip_id`) as plain references. city_trip_dates stays. |
| Places / fleet | cities, warehouses, stores (also CoLo's locations, `location_type_id`), vehicles (live's vehicle IDs; local columns `home_warehouse_id` etc.) |
| Live's other tables / views | appusers, brandstoremapping, file_dumps, and the `*searchview` / `*summary` / `secondaryorder(s)view` views |

Local-only columns on live tables (kept by the syncs): `status_id` on secondaryorders / primaryorders / trips, `trips.warehouse_id`,
`vehicles.home_warehouse_id`, `warehouses.active`, `warehouses.gstin`, `cities.state_code`, `stores.location_type_id`.

## B · Defunct — old CoLo pricing and billing

Dropped at the v2 clean-up on 2026-12-20 (migration 048; order_charges in 047): the first price book, the v1 catalogue, v1 agreements,
v1 billing transactions, fleet_vehicles and billed_reference (list in `contracting_model_v2.md` §7 → Result), with their code and screens.
Quotes moved to v2 on 2026-12-20 (049): quotes, quote_lines, quote_versions, approvals (transport_rate_decisions dropped; Transport
Billing and colo_trips' extras_billed / bill_value / cost / margin / invoice_no / billed_date / billing_note dropped: worked out from usage
and issued invoices). Kept as trip state: transport_trip_charges (extras recorded at End) and colo_trips quoted_rate, all_inclusive,
rate_gap_pct, rate_approval, rate_reason.

## C · CoLo — kept

| Area | Tables |
|---|---|
| Parties | parties (views `brands`, `vendors` until all code reads parties), party_contacts, vendor_gps_accounts |
| Code tables | service_categories, lookups, vehicle_types, location_types, status_codes, status_text_map, settings |
| Fleet | registrations (trucks: vehicle_type_id = size, temperature TA / TC / TF), vehicle_regn_periods, drivers |
| **Trips (all kinds, one table)** — built 19 Dec 2026 (040, 041), rebuilt from the Google Sheet 22 Dec 2026 (050) | **`colo_trips`** (was transport_trips): one row per vehicle run; CoLo is the master of all trips. `kind` distribution / intra / inter; `source` sheet (the field team's Google Sheet: `sheet_row_id` = Row_ID, unique; `sheet_source`; each row replayed on the Trip Board as if done on the screen (051 dropped the duplicate columns); `import_row` jsonb = the row as written: amount, cost, extras, status text, fingerprint) / colo (planned or booked in CoLo). Ids from 1,000,001 (sequence `colo_trips_trip_id_seq`). Live's column names (trip_date, trip_vehicle_id, warehouse_id, status_id …); Trip Board columns kept (stage set only for Trip Board trips, `booked_via` quote / hail / contract_run). `colo_trip_stops`: pickups / drops (order_no, primary_order_id, brand_id, place_text); distribution drops rebuilt from the orders (`colo_trips.refresh_stops`). Also transport_trip_positions (GPS), transport_documents, transport_alerts. Code: `services/colo_trips.py` (ids, stops), `backend/sync/trip_sheet.py` (read) + `trip_board.py` (replay), `-m sync.run trips`. `stores.import_note` / `parties.import_note` flag rows an import created. |
| Planning / AI / sync | planning_rules, assistant_audit_log, store_geocodes, sync_history, etl_id_map |
| Access | colo_roles, colo_login_roles |
| View | locations (over stores) |

## D · v2 — built / to build

| Step | Tables | State |
|---|---|---|
| Masters | parties, party_contacts, vendor_gps_accounts, service_categories, lookups, vehicle_types | built (037, 038) |
| Catalogue | items, item_addons, rate_card | built (039); Price Book › Items / Rate Card / Categories (2026-12-20) |
| Agreements | agreements, agreement_lines, agreement_line_prices | built (042); Agmt & Contracts on them (2026-12-20); v1 agreement tables frozen |
| Adhoc | quotes, quote_lines, approvals | to build |
| Usage | usage | built (044); Billing › Usage; from Trip Board trips and trip sheets (distribution at step 6) |
| Sell side | invoices, invoice_lines, credit_notes (+ lines), receipts, invoice_allocations, views invoice_balances, customer_ledger | built (045); Billing › Invoices, Customer accounts |
| Buy side | vendor_bills (+ lines), payments, bill_allocations, views bill_balances, vendor_ledger; agreements side 'buy', agreement_lines.vehicleid, usage.buy_source | built (046); Billing › Vendor bills, Vendor accounts |
| Shared | number_series, documents | number_series built (045); documents to build |
