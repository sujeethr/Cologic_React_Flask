# Contracting, usage, billing and receivables — data model v2 (draft, 2026-12-19)

Replaces the parallel transport_* / warehouse_* catalogue, agreement and transaction tables (44 tables today, see
`docs/data_model/Contracting_Data_Model_2026-12-19.xlsx`) with one set that serves every service category.
Nothing is built until this draft is approved. **Column-level spec** (every column, type, key, reference, plus proposed
starting rows for code tables and the 39 items mapped from today's catalogue): `docs/data_model/Contracting_Data_Model_2026-12-19.xlsx`
(the extract of today's 44 tables was replaced by it; its builder is not kept).

## 1. Business rules this model follows (agreed 2026-12-19)

1. Four service categories: **T** Transport, **WH** Warehousing, **C** Consumables, **TR** Train.
2. Transport and Warehousing run in two modes: **contract** or **adhoc**.
3. A contract bills a **fixed fee per month per item**. One contract can hold **several items**; an item may carry add-ons.
4. Transport is **intra**-city (starts and ends in one city, 1..n drops; extra drops may or may not be charged) or **inter**-city.
5. One run of a vehicle = one **trip**.
6. **Contract** vs **rate agreement** differ only by a minimum quantity: contract has `min_qty`, a rate agreement has none.
7. Every movement / use of a vehicle or storage is recorded as **usage**, including ₹0 use covered by a contract.
   An invoice has **main lines** (one per item) and **detail** (the date-wise usage under each line).
8. Add-ons used on a main item are recorded and billed.
9. Adhoc trips go through **quote → approval**.
10. **Sourcing** is recorded in full: vendor, vehicle, vendor's rate, cost — and vendors have their own agreements (buy side).
11. Brands see their own charges (self service).
12. Payments received are knocked off against invoices; every usage row knows its invoice.
13. **Accounts receivable** is new (invoices, receipts, allocations, credit notes, ledger).
14. Storage fees are **entered manually** for now (usage rows with source `manual`), until the team is ready for automatic storage metering.

## 2. Tables

### Masters — **built 2026-12-19 (migration 037)**
| Table | Purpose | Key columns |
|---|---|---|
| `parties` | Anyone we sell to or buy from (`brands` renamed) | party_id (customers = live brand_id; vendors = 100000 + n), party_type, code (BR## / V###), name, legal_entity, gstin, state_code, pan, city_id, contact_name, phone, payment_terms_days, credit_limit, tds_rate, vendor_kind, gst_registered, active |
| `party_contacts` | People at a party (and portal users) | party_id, name, role, phone, email, receives_invoices, portal_login_id |
| `vendor_gps_accounts` | A vendor's GPS portal login (kept out of parties; AiCoLo's login can't read it) | party_id, gps_portal, gps_login, gps_password_enc |
| `cities`, `warehouses`, `locations` | As today; + `cities.state_code`, `warehouses.gstin` | — |
| `service_categories` | T / WH / C / TR | category_code, name, has_modes |
| `lookups` | Only true code lists: temperature, duration, unit, trip type | kind, code, name |
| `vehicle_types` | Tata Ace, 8 FT … 32 FT | code, name, payload_kg, cft, legacy_code (B01…) |
| `vehicles` (kept) | The vehicle ID the team uses (e.g. MUM-01); trips, contracts, stock point at it | vehicleid, vehicle_name, use_type, brand_id, home_warehouse_id |
| `registrations` (kept) | The physical truck; owner = a vendor party | regn_no, owner_vendor_id, vehicle_type_id, temperature |
| `vehicle_regn_periods` (kept) | Which truck a vehicle ID carried when | vehicleid, regn_no, from_date, to_date |

Correction to the first draft: vehicles are **not** merged into one table. Live's vehicle ID and the physical truck are different
things (a vendor swaps trucks under the same ID), and the 2026-12-07 design already records that history. Usage records both
the vehicle ID and the truck (`regn_no`).

Compatibility until the clean-up (§7): views `brands` (customers in parties; plain view, writable) and `vendors` (vendors +
GPS login, written through an INSTEAD OF trigger), so today's screens and code work unchanged; live's `brandsearchview` reads
`brands`; `registrations.size` stays, with a trigger keeping `vehicle_type_id` in step. Undo: `migrations/037_v2_masters_down.sql`
or the backup `db_backups/cologictest_before_v2_masters_20261219.dump`.

### Catalogue
| Table | Purpose | Key columns |
|---|---|---|
| `items` | **The item list** — every billable thing, main or add-on | item_id, code, name, category (T/WH/C/TR), kind (main / addon), trip_type (intra / inter / null), vehicle_type, temperature, unit (trip, month, km, hour, drop, pallet, box, at-actuals), billing_basis (fixed / per-unit / actuals) |
| `item_addons` | Which add-ons may go with which main item | main_item_id, addon_item_id, default_included_qty |
| `rate_card` | Standard price for adhoc work, per city, dated | item_id, city_id, rate, extra_km_rate, extra_hour_rate, extra_drop_rate, from_date, to_date |

An item replaces today's resource + bundle + bundle components + a-la-carte combinations (e.g. `Intra-M-8-C` = intra, month, 8 FT, chilled).

### Agreements (both sides)
| Table | Purpose | Key columns |
|---|---|---|
| `agreements` | Header: who, where, when | agreement_id, code, side (sell / buy), party_id, category, warehouse_id / city_id, start_date, end_date, payment_terms, billing_cycle (monthly / 10-day), status (draft / active / closed) |
| `agreement_lines` | One item on the agreement | line_id, agreement_id, line_no (stable, never re-coded), item_id, parent_line_id (add-on under its main), min_qty (**empty = rate agreement**), included_km, included_hours, included_drops, dedicated_vehicle_id, from_date, to_date |
| `agreement_line_prices` | Price history of a line (no line versions) | line_id, from_date, to_date, monthly_fee, unit_rate, overage_rate, extra_km_rate, extra_hour_rate, extra_drop_rate |

A change of price from a date = a new `agreement_line_prices` row; the line id stays, so usage keeps pointing at the same line.
Buy side: the same tables with side = buy and party = vendor (vendor's monthly hire, per-trip or per-km rate, minimum trips).

### Adhoc
| Table | Purpose |
|---|---|
| `quotes`, `quote_lines` | Customer quote: item, from / to, date, quoted rate (from rate card), margin |
| `approvals` | Generic approval log (quote below floor rate, manual usage, credit note …): object, requested_by, decided_by, decision, reason |

### Operations (unchanged role)
`trips` (distribution, synced from live) and `transport_trips` (from quotes) stay the operational record, with their stops.
They are **sources** of usage, not billing tables.

### Usage — the core
| Column | Meaning |
|---|---|
| usage_id, usage_date, category | — |
| customer_id, item_id | what was used, by whom |
| qty, unit | e.g. 1 trip, 3 extra drops, 420 km |
| parent_usage_id | add-on usage under its main usage |
| source_type, source_id | trip / transport_trip / stop / quote_line / manual |
| sell_line_id or quote_line_id | the customer agreement line or quote it is priced on (empty = rate card) |
| sell_rate, sell_amount, rate_source | rate_source: contract-included (₹0) / overage / rate agreement / quote / rate card |
| vendor_id, vehicle_id, buy_line_id, buy_rate, buy_amount | sourcing and cost (margin = sell − buy) |
| invoice_line_id | which of our invoice lines bills it (empty = not yet invoiced) |
| vendor_bill_line_id | which vendor bill line it was charged on (buy side) |
| status | draft / confirmed / cancelled |

Price lookup order: customer agreement line in force on the date → approved quote → rate card.
Contract coverage is worked out at invoice time: the first `min_qty` units of a line in the month are ₹0 (included), the rest at
the overage rate. No allowance rows, no pointers between usage rows.

### Billing and receivables (sell side)
| Table | Purpose |
|---|---|
| `invoices` | invoice_id, number, customer_id, period, invoice_date, due_date, gst amounts, total, status (draft / issued / cancelled), balance |
| `invoice_lines` | One main line per item per agreement line: monthly fee, overage, rate-agreement total, add-ons; detail = the usage rows pointing at it |
| `receipts` | Money received: customer, date, amount, mode, bank reference, TDS |
| `invoice_allocations` | Knock-off: a receipt or credit note → invoice, amount (part payments, one receipt over many invoices) |
| `credit_notes` + `credit_note_lines` | Corrections after an invoice is issued, allocated like receipts |
| view `customer_ledger` | Invoices, receipts, credit notes in date order with running balance and ageing |

### Payables (buy side, same shape)
`vendor_bills` + `vendor_bill_lines` (matched to usage via `vendor_bill_line_id`), `payments`, `bill_allocations`, view `vendor_ledger`.

### Shared
`number_series` (invoice / credit note / receipt / quote numbering per financial year) and `documents` (signed agreements, PODs,
vendor bill scans, invoice PDFs).

### Self service
Portal logins (`party_contacts.portal_login_id`) see only their party's usage, invoices, receipts and ledger.

## 3. Diagram

```mermaid
erDiagram
  parties ||--o{ agreements : has
  agreements ||--o{ agreement_lines : contains
  agreement_lines ||--o{ agreement_lines : "add-on of"
  agreement_lines ||--o{ agreement_line_prices : priced_by
  items ||--o{ agreement_lines : "sold as"
  items ||--o{ item_addons : allows
  items ||--o{ rate_card : "standard price"
  parties ||--o{ quotes : requests
  quotes ||--o{ quote_lines : contains
  quote_lines ||--o{ transport_trips : becomes
  transport_trips ||--o{ usage : produces
  trips ||--o{ usage : produces
  usage ||--o{ usage : "add-on of"
  agreement_lines ||--o{ usage : "priced on (sell / buy)"
  vehicles ||--o{ usage : used
  invoices ||--o{ invoice_lines : contains
  invoice_lines ||--o{ usage : details
  receipts ||--o{ invoice_allocations : split
  invoices ||--o{ invoice_allocations : "knocked off"
  vendor_bills ||--o{ vendor_bill_lines : contains
  vendor_bill_lines ||--o{ usage : details
```

## 4. What goes away

| Today | v2 |
|---|---|
| transport_ / warehouse_ resources, addons, bundles, bundle_components | `items`, `item_addons` |
| transport_city_rates, warehouse_city_rates | `rate_card` |
| transport_ / warehouse_ agreements + lines, line versions (prev_line_id, C→A re-coding), agreement_books | `agreements`, `agreement_lines`, `agreement_line_prices` |
| price_lookups (km / hour codes), service_terms | numbers on the line; `lookups` keeps temperature / duration / unit |
| transport_ / storage_ txns + lines, covered_by_line_id, seeded contract months | `usage` + `invoice_lines` |
| fleet_vehicles + vehicles + registrations + vehicle_regn_periods | `vehicles` (+ registration history if needed) |
| brands + vendors | `parties` |
| old price book (serviceitems, citypricelist, brandpricelist, brand_contracts + lines, order_charges) | retired once distribution pricing reads v2 |
| storage_capacity, material_movements (empty) | dropped for now (storage is manual) |

36 tables (incl. 2 views and 4 existing operations / location tables), against 44 today.

## 5. Migration (proposed order)

1. Masters: parties, contacts, code tables, vehicle types — **done 2026-12-19 (037)**; Admin › Customers & Vendors and trucks on vehicle
   types — **done (038)**.
1b. Catalogue: items, item_addons, rate card — **done (039, 45 items); Price Book screens on them 2026-12-20** (`catalogue_api.py`).
2. Rate card and agreements — **done 2026-12-20 (042)**: every v1 line number carried over as one line, versions as price rows; route lines priced per trip; Agmt & Contracts screen on v2 (`agreements_api.py`).
2b. Trip Board quotes priced from v2 — **done 2026-12-20 (043)**: quote lines / trips carry the vehicle type and v2 trip item; agreement > Rate Card > typed.
3. Usage — **done 2026-12-20 (044)**: `usage` table, `services/usage.py` builds it from Trip Board trips (at End) and trip-sheet rows (as written; 211 AdHoc trips); Billing › Usage screen. Old transactions were dev data emptied by 040, so nothing to convert. Distribution trips follow at step 6.
4. Invoices and receivables — **done 2026-12-20 (045)**: `services/invoicing.py` builds the month's drafts per customer × category × billing period (contract fees, included / overage, rate lines, ad-hoc trips on a monthly invoice), issue (CL/26-27/0001), cancel, credit notes (CN/), receipts with TDS (RC/) knocked off oldest due first, ledger and ageing; items carry SAC + 18% GST; screens Billing › Invoices and Billing › Customer accounts (`invoicing_api.py`). Then the brand portal.
5. Buy side — **done 2026-12-20 (046)**: vendor agreements = agreements side 'buy' (VT### / VW###; a line may name the vehicle it hires) on Agmt & Contracts › Vendors; trip cost = typed (sheet / Trip Board), else the vendor's agreement (`usage.cost_usage`: a monthly hire covers the vehicle's trips, else the rate line for the item); `services/payables.py` builds draft vendor bills per vendor × period (hire fees, included / overage, trips, extras; own trucks none), approve (VB/26-27/0001) with the vendor's own bill recorded and the difference shown, payments (PV/) knocked off oldest due first, ledger and ageing; screens Billing › Vendor bills / Vendor accounts (`payables_api.py`). No TDS / GST yet (decided 2026-12-20).
6. Switch distribution pricing to v2. **Done 2026-12-20**: per trip by the truck's size, one charge per customer, dedicated vehicle included
   (`services/distribution_pricing.py`, usage for delivered customers); per-drop pricing and `order_charges` removed (migration 047).
7. **Clean-up: delete every table, view, column, setting and file the build made unused** (§7). **Done 2026-12-20** (migration 048; the rest
   is listed under §7 → Result).
8. Adhoc quotes on v2 — **done 2026-12-20 (049)**: the Trip Board's quote tables became `quotes` (party_id, category, approval),
   `quote_lines` (+ floor_rate) and `quote_versions`; the generic `approvals` log replaced `transport_rate_decisions` (a quote line below
   the Rate Card floor needs approval before Send / Confirm, a line on the customer's agreement does not; vendor rates above the limit as
   before). Transport Billing and the trip bill columns (extras_billed, bill_value, cost, margin, invoice_no, billed_date, billing_note) and
   the stage 'Billed' are gone: a trip's bill / cost / margin come from its usage, and it shows as Billed once that usage is on an issued
   invoice. Screens stay Transport (Trip Board); quote lines can carry any v2 item later.

## 7. Clean-up at the end of the build (last step)

Nothing is dropped while it is still read or written. After step 6, for each candidate:

1. **Data carried over**: row counts / totals match between the old table and its v2 home (a check script, kept in the run log).
2. **No code uses it**: no reference in `backend/` or `frontend/src/` (grep), in AiCoLo's `REPORT_TABLES` / prompt, in the syncs
   (`total_sync`, Catch-up, Replay, `master_etl`), or in a view / foreign key in the database.
3. **Backup**: a full dump plus a per-table export of the candidates, then one migration drops them all; an undo is the restore.
4. Screens, API routes and services that only served the dropped tables are deleted in the same change; CLAUDE.md, the AiCoLo
   prompt and this doc are updated; old migrations are folded into one baseline schema file.

Candidates (as of 2026-12-19; re-checked when the step runs):

| Area | Tables / objects |
|---|---|
| Old price book | serviceitems, citypricelist, brandpricelist, brand_contracts, brand_contract_lines, order_charges, servicecategories |
| v1 catalogue | price_lookups, service_terms, transport_resources, warehouse_resources, transport_bundles, transport_bundle_components, warehouse_bundles, warehouse_bundle_components, transport_addons, warehouse_addons, transport_city_rates, warehouse_city_rates, storage_capacity |
| v1 agreements | transport_agreements, transport_agreement_lines, warehouse_agreements, warehouse_agreement_lines, agreement_books, setting AGREEMENT_VERSIONING |
| v1 billing | transport_txns, transport_txn_lines, storage_txns, storage_txn_lines, material_movements, columns `transport_trips.txn_id`, `trips.txn_ids` |
| v1 transport | transport_quotes, transport_quote_lines, transport_quote_history, transport_rate_decisions, transport_trip_charges |
| Masters | views `brands` and `vendors` + function `vendors_view_write` (once all code reads parties), fleet_vehicles, `registrations.size` + trigger `registrations_vehicle_type` (038 two-way); `brandsearchview` back to reading parties (customers) |
| Reference | billed_reference + view billed_vs_colo (once October is reconciled in v2) |
| Code | `backend/contracts.py`, `services/pricing.py`, `services/order_charges.py`, `services/agreement_import.py`, `services/october_form.py`, v1 parts of `billing.py` / `admin_api.py`, PriceCheckTab and the v1 Price Book / Agmt & Contracts screens |

Also at that point: a sweep of the whole `inventory` schema for any other local-only table with no reader (live's own tables are
left alone — the syncs own them).

**Result (2026-12-20, migration 048, backup `db_backups/cologictest_before_v2_cleanup_20261220.dump`):** dropped every candidate in the
old price book, v1 catalogue, v1 agreements, v1 billing and reference rows above, plus fleet_vehicles, `registrations.size` + its trigger
(temperature now CHECK TA / TC / TF), `agreement_lines.legacy_line_ids` and settings BILLING_START_DATE / BILLING_UPI_*; order_charges went
in 047. The code in the Code row went with them (plus `billing_api.py`, `tools/brand_extract.py` and the Transactions / Revenue / Inward-Outward
screens). Data check: the v1 lines had been carried into v2 by 042 (`legacy_line_ids` held the link until now); the v1 transactions were
empty since 040. **Kept by decision:** the views `brands` / `vendors` + `vendors_view_write` (about 54 queries in 15 files still read them;
`brandsearchview` too), and the Trip Board quote tables + Transport Billing (v1 transport row) until quotes move to v2 (step 3, Adhoc).
Sweep: the other local-only objects without a reader are live's own views / tables (left to the syncs) and `transport_documents`
(Trip Board, kept). Migrations 001–048 were folded into `migrations/000_baseline.sql` (schema + code-table rows); the old files are in
`migrations/archive/`.

## 6. Open points

- Extra drops on intra trips: per agreement line (`included_drops` + `extra_drop_rate`) — confirm this covers "may or may not be charged".
- Consumables (C): sold per unit from stock, or billed at actuals? Do they need stock tracking?
- Train (TR): item per box / consignment with pickup, delivery, freight add-ons — confirm.
- GST: **decided 2026-12-20** — per item (`items.hsn_sac`, `gst_rate` 18 as November); CGST + SGST when the customer's state = the billing GSTIN's state, else IGST; total rounded to the rupee.
- Invoice numbering: **decided 2026-12-20** — one series per financial year for all customers (CL/26-27/0001, CN/…, RC/…; `number_series`).
- Billing GSTIN: a warehouse's `gstin`, else settings COMPANY_GSTIN — both empty for now: fill before real invoices.
