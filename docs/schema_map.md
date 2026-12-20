# Schema map — what is old, what is CoLo's, what is defunct (2026-12-19)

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
| Trips (live's) | **trips** (trip id, date, vehicle id, driver), tripplannigs, city_trip_dates. Orders reach a trip through `warehouseorders.trip_id` → `linked_secondary_order_id`. **Read-only from now on:** CoLo plans trips in its own trips table (C) and copies live's trips there. |
| Places / fleet | cities, warehouses, stores (also CoLo's locations, `location_type_id`), vehicles (live's vehicle IDs; local columns `home_warehouse_id` etc.) |
| Live's other tables / views | appusers, brandstoremapping, file_dumps, and the `*searchview` / `*summary` / `secondaryorder(s)view` views |

Local-only columns on live tables (kept by the syncs): `status_id` on secondaryorders / primaryorders / trips, `trips.warehouse_id`,
`vehicles.home_warehouse_id`, `warehouses.active`, `warehouses.gstin`, `cities.state_code`, `stores.location_type_id`.

## B · Defunct — old CoLo pricing and billing (drop in the clean-up)

| Area | Tables | Replaced by |
|---|---|---|
| First price book | serviceitems, servicecategories, citypricelist, brandpricelist, brand_contracts, brand_contract_lines (order_charges dropped 2026-12-20, migration 047) | items, rate_card, agreements, usage |
| v1 catalogue | price_lookups, service_terms, transport_resources, warehouse_resources, transport_bundles, transport_bundle_components, warehouse_bundles, warehouse_bundle_components, transport_addons, warehouse_addons, transport_city_rates, warehouse_city_rates, storage_capacity | vehicle_types, items, item_addons, rate_card |
| v1 agreements | transport_agreements, transport_agreement_lines, warehouse_agreements, warehouse_agreement_lines, agreement_books | agreements, agreement_lines, agreement_line_prices |
| v1 billing | transport_txns, transport_txn_lines, storage_txns, storage_txn_lines, material_movements; columns `colo_trips.txn_id`, `trips.txn_ids` (emptied 19 Dec 2026, migration 040) | usage, invoices, invoice_lines |
| Trip Board pricing (on v2 since 043; tables kept until quotes move to v2 quotes) | transport_quotes, transport_quote_lines, transport_quote_history, transport_rate_decisions, transport_trip_charges; pricing columns of colo_trips (quoted_rate, all_inclusive, extras_billed, bill_value, cost, margin, rate_gap_pct, rate_approval, rate_reason) | quotes, quote_lines, approvals, usage |
| Reference / old fleet | billed_reference + view billed_vs_colo (October bills), fleet_vehicles | — / registrations |

Code that only serves B goes with it: `backend/contracts.py`, (`services/pricing.py`, `services/order_charges.py` deleted 2026-12-20),
`services/agreement_import.py`, `services/october_form.py`, the v1 parts of `billing.py`, `transport_api.py` (pricing) and
`admin_api.py`, PriceCheckTab and the v1 Price Book / Agmt & Contracts tabs.

## C · CoLo — kept

| Area | Tables |
|---|---|
| Parties | parties (views `brands`, `vendors` until all code reads parties), party_contacts, vendor_gps_accounts |
| Code tables | service_categories, lookups, vehicle_types, location_types, status_codes, status_text_map, settings |
| Fleet | registrations (trucks), vehicle_regn_periods, drivers |
| **Trips (all kinds, one table)** — built 19 Dec 2026 (migrations 040, 041) | **`colo_trips`** (was transport_trips): one row per vehicle run. `kind` distribution / intra / inter; `source` live (live's id, < 1,000,000) / colo (ids from 1,000,001, sequence `colo_trips_trip_id_seq`) / excel (trip sheets: `import_row` jsonb = the sheet's amount, cost, extras, status text; `import_batch`; `dup_of` + `dup_status` open / same_trip / different). Live's column names (trip_date, trip_vehicle_id, warehouse_id, status_id …); Trip Board columns kept (stage set only for Trip Board trips, `booked_via` quote / hail / contract_run). `colo_trip_stops`: pickups / drops (order_no, primary_order_id, brand_id, place_text); distribution drops rebuilt from the orders (`colo_trips.refresh_stops`). Order tables' trip ids point here. Also transport_trip_positions (GPS), transport_documents, transport_alerts, trip_assignments (route plans, FK → colo_trips). `inventory.trips` is live's raw copy only (group A): nothing in CoLo writes it. Code: `services/colo_trips.py` (sync load, ids, stops), `services/trip_import.py` + `tools/import_trips_excel.py` (sheets, duplicates). `stores.import_note` / `parties.import_note` flag rows an import created. |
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
