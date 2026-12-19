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

### Masters
| Table | Purpose | Key columns |
|---|---|---|
| `parties` | Anyone we sell to or buy from | party_id, party_type (customer / vendor / both), code (BR## / V###), legal_name, gstin, pan, billing address, payment_terms_days, credit_limit, active |
| `party_contacts` | People at a party (and portal users) | party_id, name, phone, email, role, portal_login_id |
| `cities`, `warehouses`, `locations` | As today (locations = stores repurposed, `location_type_id`) | — |
| `service_categories` | T / WH / C / TR | code, name |
| `vehicle_types` | 8 FT, 14 FT, Tata Ace … | code, name, payload_kg, cft |
| `vehicles` | One table for every truck (own or vendor's) | vehicle_id, registration, vehicle_type, temperature, owner_party_id (vendor), home_warehouse_id, gps_device, active |
| `lookups` | Only true code lists: temperature, duration, unit | kind, code, name |

Brands and vendors become one `parties` table so agreements, usage, invoices and payments work the same on both sides.
(Existing `brands` ids are kept as party ids for customers.)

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

1. Masters: parties, vehicle_types, vehicles, items (map each current bundle / a-la-carte combination to one item).
2. Rate card and agreements (Desi Farm's book carried over line by line; prices into `agreement_line_prices`).
3. Usage: trip hooks write usage; October / December transactions converted.
4. Invoices and receivables; then the brand portal.
5. Buy side: vendor agreements, vendor bills, payables.
6. Switch distribution pricing to v2; drop the old tables.

## 6. Open points

- Extra drops on intra trips: per agreement line (`included_drops` + `extra_drop_rate`) — confirm this covers "may or may not be charged".
- Consumables (C): sold per unit from stock, or billed at actuals? Do they need stock tracking?
- Train (TR): item per box / consignment with pickup, delivery, freight add-ons — confirm.
- GST: one rate per item (HSN / SAC on `items`) or per customer?
- Invoice numbering: one series, or per category / per warehouse?
