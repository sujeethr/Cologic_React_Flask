# Billing stage 1: transaction records (built 2026-12-07)

Every service Cologic gives becomes a **transaction** on the customer's agreement. Invoices (stage 2) will be built from these.
Code: `migrations/028_billing.sql`, `backend/services/billing.py` (nothing in it commits), `backend/billing_api.py`
(`/api/v1/billing`), screens in `frontend/src/components/billing/` (menu **Billing**). Check: rolled-back service test
(`bcheck.py` style: seed, trips, inward / outward, revenue, share).

## Tables (028)

| Table | What |
|---|---|
| `transport_txns` / `transport_txn_lines` | Transport header + lines. `txn_no` TT-YYMM-#### |
| `storage_txns` / `storage_txn_lines` | Storage header + lines. `txn_no` ST-YYMM-#### |
| `material_movements` | Inward / outward: itemised or bulk (LR only, in full loads), booked on a storage txn |
| `transport_trip_positions` | GPS fixes of a transport trip (device / driver_app / simulated) |

Headers carry `brand_id`, `agreement_id` (+ `agreement_line_id` for contract months), `city_id`, `warehouse_id`, `period_month`,
`service_date`, `source`, `status` (draft = in progress, completed, cancelled), `amount` (= sum of lines).
Sources: `contract_month`, `transport_trip`, `distribution_trip`, `inward`, `manual`.
Write-back: `transport_trips.txn_id`, `trips.txn_ids integer[]` (one txn per customer on a distribution trip).
Agreement headers gained `is_standard` (card-rate agreement made automatically) and `payment_terms` (free text).
Numbers are max + 1 under an advisory lock. Settings: `BILLING_START_DATE`, `BILLING_UPI_ID`, `BILLING_UPI_NAME`,
`BILLING_PALLETS_PER_FULL_LOAD`.

## The flow (the 12 points)

1. **Seed contract month** (Admin › Agreements, Seed per line; the Billing › Seed Contract Month screen was removed 2026-12-09): every in-force contract line is listed, ticked; untick what does not
   carry forward; each becomes one `contract_month` txn at committed qty × agreed rate + committed add-ons. Re-seeding skips lines
   already seeded. Seeding a month that has started is allowed (December).
2. **Transport trip started** → draft txn (or, on a monthly-contract line, a `trip_on_contract` line on that month's txn).
   **Ended** → extras added as lines, txn completed. Distribution trips: one txn per trip × customer, captured when the trip is
   loaded out / delivered / completed (and "Capture distribution trips" on the Transactions screen).
3. **Storage**: separate header / lines tables; per-day storage without a contract.
4. Txn ids written back to the trip tables.
5. / 6. **Inward / Outward** screen: itemised (an order) or bulk (LR, full loads).
7. A movement goes on the chosen storage txn, else the contract month, else the open per-day storage, else a new one.
8. **Revenue Dashboard**: contract months in full on the 1st, trips on the day they end, storage per day day by day, lines added
   later on the day they are added; trips on the road are "in progress", not accrued; last month dashed for comparison.
9. **Add-ons** at trip end or later: open the txn (search on Transactions) → Add a service performed.
10. Headers carry the agreement id (and line for contract months).
11. A customer with no agreement gets a **standard (card-rate) agreement** the first time a txn needs one (TH### / ST###).
12. **Send / UPI QR**: UPI QR (sample UPI id), WhatsApp link, email (mailto) from the txn dialog.

## Assumptions (decided without asking; change any)

- **Billing starts 2026-12-01** (`BILLING_START_DATE`): older trips create nothing.
- **Full load = 12 pallets** for handling and storage of bulk (LR-only) loads (`BILLING_PALLETS_PER_FULL_LOAD`).
- **Per-day storage rate** = the agreement's pallet line (day rate, else week ÷ 7, else month ÷ 30), else the city card pallet
  rate ÷ 30. Days = out date (or today) − in date + 1; outward closes the oldest lots first (FIFO).
- **Handling** (A07 inward / A08 outward) per pallet when pallets are known, else per box; agreement add-on, else city card.
- **Distribution drops** are priced by the existing order charges (old price book) until the price-book switch-over.
- **Monthly-contract transport trips** add a ₹0 `trip_on_contract` line plus their extras to the month's txn.
- **Draft trips are not accrued** in revenue; a completed trip counts on its service date.
- **Payment terms** are a free-text field on the agreement (no due-date logic yet).
- **UPI** is a sample id until you give the real one (setting `BILLING_UPI_ID`); email uses mailto (no mail server);
  the phone for WhatsApp is the latest quote contact (brands have no phone / email column).
- "At actuals" lines (toll, unloading paid) show rate = amount ÷ qty.
- December contract months are **not seeded** yet: that choice (which contracts carry forward) is yours on the Seed screen.

## GPS map (Trip Board)

The trip drawer shows a Google map once a trip starts: A pickup, B drop, the road (Directions), the green trail of GPS fixes and
the truck. `GET /transport/trips/<id>/track`, `POST /transport/trips/<id>/positions` (only while Started). Until a GPS device or
driver app posts fixes, "Simulate GPS drive" posts them along the road. Places without a saved map point are placed approximately
from their address / city (warning shown, nothing saved): our warehouses have no coordinates yet.

## Demo recording

`docs/demo/transport_quote_to_bill_demo.webm` (2:37, kept out of git): quote → confirm → vendor → start → GPS → end with extras
→ transaction + UPI QR → revenue → inward / outward → seed screen. Data it left: quote TQ-00017, trip TRP-00026, TT-2612-0002
(customer Guttsy, driver "Santosh (demo)"). Recorded with Playwright (venv, 1.47) against the local app.

## Use of a contract month (2026-12-09)

Use of a contract month (migration 033, `billing.cover_line`): the seeded contract line is the allowance (cost fixed); each trip stays its own transaction line with covered_by_line_id = the seeded line and covered_qty = what it uses. Covered: ₹0, rate_source 'included'; beyond the committed qty: the contract rate, 'overage' (a line split when only part fits); month hire (P1 / P2) is covered without counting down. Nothing is added to the seeded month; used = sum(covered_qty). invoice_id on lines is for invoices (not built). Trip start hook covers automatically; POST /billing/txns/<type>/<id>/lines/<lid>/cover re-applies.
A trip on a contract no longer adds a `trip_on_contract` line to the seeded month.
