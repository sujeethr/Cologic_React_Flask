# Transport quotes → trips → bill: schema and screens (2026-12-07; phase 1 built)

**Status:** phase 1 is built (migration 027, `backend/transport_api.py`, `backend/services/transport/`, menu Transport,
`frontend/src/components/transport/`, check `backend/tools/transport_check.py`). The calls taken while building, with
the alternatives, are in `docs/transport_decisions.md`; where they differ from this proposal, that file wins.

Sources: the developer brief (`primary-transport-quote-to-bill-react-brief.md`, rules copied as is), the
"Vehicle assignment requirements" note, and the decisions of 2026-12-07:

| Question | Decision |
|---|---|
| Customer of a quote | From Customers (brands with a customer code), with **quick add** for a new one |
| Billing | **CSV export**; the invoice is raised outside CoLo (no Tally format yet) |
| Approvers | **CoLo roles**; a login holding an approver role can decide |
| Pickup / drop | **Locations = stores repurposed** (`inventory.locations` view over `stores` + `location_type_id`); all Cologic and customer warehouses copied in |
| Trip's place | **A city** (`city_id` = the pickup's city); the Cologic warehouse shows when the pickup or drop is one |
| E-way bill | **Generate / verify** through a GST provider adapter (refuses until a provider is set up); the number can be recorded by hand |
| Quoted rate | **Suggested from the price book** (agreement line, else city rate); the user can change it |
| Extras | **Priced from the price book add-ons** (not a separate rules table) |

The brief's state machines, rate check, money formulas, validations and refusal messages are kept exactly (§4–§5
of the brief). What changes is where customers, places, vehicles, rates and extras come from.

---

## 1. The model in one picture

```
brands (customer) ─< transport_quotes ─< transport_quote_lines ──confirm──> transport_trips ─< transport_trip_stops >─ locations
                                                                              │   ├─< transport_trip_charges (extras, from the price book)
 transport_agreement_lines (contract runs) ───────────────create────────────>│   ├─< transport_rate_decisions
                                                                              │   ├─< transport_documents (LR, e-way bill, POD)
 vehicles / registrations / vendors (Admin › Vehicles) ── vehicle side ──────>│   └─< transport_alerts
 drivers ─────────────────────────────────────────────────────────────────────┘
```

A **trip** has two sides: **customer side** (quoted rate, extras billed, bill value) and **vendor side** (vendor, truck,
driver, vendor rate, advance, costs). Confirming a quote fills the customer side; operations fills the vendor side.
These transport trips are a new table, separate from the distribution trips (`inventory.trips`, synced from live).

## 2. Tables (all local, schema `inventory`, never touched by syncs)

### locations — every pickup / drop place gets an id (built as: stores repurposed)
`inventory.stores` gained `location_type_id` (→ `location_types`: 1 Cologic warehouse, 2 customer warehouse, 3 store,
4 other address), `warehouse_id`, `brand_id`, `pincode`, `contact_name`, `contact_phone`, `active`, `colo_created`,
`last_used`; the view `inventory.locations` exposes it as location_id, location_type, name, city … Store screens and
order matching filter `location_type_id = 3`. ETL10 adds new own / partner warehouses after each sync.

Suggestions in a pickup / drop box: this customer's locations in that city ordered by last use, then our
warehouses in the city, then their partner warehouses; "+ New address" creates a row.

### transport_quotes — the quote header
| column | notes |
|---|---|
| quote_id, quote_no | `Q-` + number |
| brand_id | customer; quick add creates the brand with a customer code (`colo_created`) |
| contact_name, contact_phone | |
| sales_owner | login id |
| stage | `Draft` / `Sent` / `Confirmed` / `Lost` |
| followup_date, lost_reason, note | |
| total_rate | sum of the lines |

`transport_quote_history`: version, total, snapshot (JSON of the old lines), note, changed_by, changed_at.

### transport_quote_lines — one per trip on the quote
| column | notes |
|---|---|
| line_id, quote_id, line_no | |
| service | `intra` / `inter` (price lookups) |
| from_location_id, to_location_id | more stops go in `stops` (JSON list of location ids) for a journey plan |
| resource_code, temperature | truck size (B01…), TF / TC / TA |
| product_type, quantity | |
| pickup_date, pickup_time | |
| est_km, est_hours | for per-km / per-hour rates |
| price_basis | `agreement` / `city_rate` / `manual` |
| agreement_line_id, city_rate_id | where the suggestion came from |
| suggested_rate | what the price book gave |
| quoted_rate | what we quote (defaults to the suggestion) |
| all_inclusive | true = extras are not billed separately (standard terms: extras are extra) |
| trip_id | set on confirm |

### transport_trips — our LR: one trip, customer side + vendor side
| column | notes |
|---|---|
| trip_id, trip_no | `TRP-` + number |
| source | `quote` / `contract_run` |
| quote_line_id | for quote trips |
| agreement_line_id | for contract runs (dedicated / monthly) |
| brand_id | customer |
| city_id | the pickup's city (decided 2026-12-07); the Cologic warehouse is derived when the pickup or drop is one |
| service, resource_code, temperature | the trip's qualities; the vehicle must match (warning if it doesn't) |
| pickup_date, pickup_time | |
| inventory_accounted | true when the goods are in our stock books (links to primary / warehouse orders later) |
| billing_mode | `individual` (billed per trip) / `monthly` (in the agreement's month bill) |
| stage | `Confirmed` / `Started` / `Ended` / `Billed` / `Lost` |
| **Customer side** | |
| quoted_rate, all_inclusive | |
| extras_billed, bill_value, margin | computed at End |
| **Vendor side** | |
| vehicleid | vehicle picker (Admin › Vehicles); a one-off truck uses "New hire" (creates an ad-hoc vehicle ID) |
| regn_no | the truck on the trip date (from `vehicle_regn_periods`) |
| vendor_id | from the truck's owner; editable |
| driver_id | `drivers` |
| vendor_rate, vendor_pay_basis | `per_trip` / `in_month` (contracted vehicle paid monthly) |
| advance_paid | |
| rate_gap_pct, rate_approval | `Auto` / `Pending` / `Approved` / `Renegotiate` / `Dropped` / `NotNeeded` (contract run) |
| assigned_by, assigned_at | |
| **Execution** | |
| started_at, start_km, start_note | stored UTC, entered and shown in IST |
| ended_at, end_km, end_note | |
| lr_no, eway_bill_no, eway_valid_until | |
| **Billing** | |
| invoice_no, billed_date, billing_note, lost_reason | |

Bucket (computed, as in the brief): Lost / Billed / Delivered / On road / Pending approval / Ready to start /
Needs vendor. A contract run starts as "Ready to start" (`NotNeeded`) once its dedicated vehicle is on it.

### transport_trip_stops — journey plans (several stops)
seq, location_id, kind (`pickup` / `drop`), qty, lr_no, arrived_at, left_at, note. A point-to-point trip has two
stops. Extra drops are priced with the add-on A01 "Additional drop point".

### transport_trip_charges — extras (lines priced from the price book)
| column | notes |
|---|---|
| trip_id, addon_code | A03 toll, A04 extra km, A05 extra hours / waiting, A07 unloading, A08 loading, A10 mathadi, A01 extra drop |
| qty, unit | |
| rate, amount | what we bill |
| billable | false when all-inclusive, or when no rate is found |
| paid_amount | what we paid (toll, labour): a cost even when not billed |
| decided_by | `agreement line C31` / `city rate Mumbai` / `at actuals` / `no rate` |
| why | the sentence shown on screen |

Pricing an extra (replaces the brief's rules table, same outcomes):
1. the customer's agreement has a line for that add-on → its rate;
2. else the city rate for that add-on (or the vehicle rate's `extra_km_rate` / `extra_hour_rate`) on the trip date;
3. add-on priced `market` (toll, mathadi, loading / unloading) → the amount typed, at actuals;
4. none → not billed, "No rate for this extra in the price book, so it is not billed."

Money at End (brief §5.4, unchanged): billValue = quoted + billable extras; cost = vendor rate + paid amounts;
margin = billValue − cost.

### transport_rate_decisions — audit + "last rates paid on this route"
trip_id, quoted_rate, vendor_rate, gap_pct, limit_pct, decision, decided_by, decided_at, note.

### drivers
driver_id, name, phone, phone_verified_at, vendor_id (blank = our employee), licence_no, licence_valid_until,
aadhaar_last4 (only the last 4 digits kept), active. A trip's driver is picked or quick-added.

### transport_documents — LR, manifest, e-way bill, POD
trip_id, kind, file (bytes), uploaded_by, uploaded_at, extracted (JSON). Uploading an LR runs Gemini (as for invoices)
to read consignor, consignee, LR no, packages, weight, e-way bill no; the user accepts the fields onto the trip.

### transport_alerts
trip_id, quote_id, stage, recipient (sales owner), headline, details, acted_by, emailed, created_at, read_at.

### Roles (new, small)
`colo_roles` (code, name) seeded with **Sales**, **Operations**, **Transport approver**, **Finance**, **Admin**;
`colo_login_roles` (login_id, role_code). Approving needs a role listed in `TRANSPORT_RATE_APPROVER_ROLES`.
Screens are open to every login at first (one admin today); role-gating screens can be switched on later.

### Settings (existing `inventory.settings`, group Transport)
`TRANSPORT_RATE_APPROVAL_LIMIT_PCT` 10, `TRANSPORT_APPROVE_LOW_RATES` false, `TRANSPORT_LOW_RATE_LIMIT_PCT` 20,
`TRANSPORT_RATE_APPROVER_ROLES` 'Transport approver', `TRANSPORT_HAIL_NEEDS_APPROVAL` true,
`TRANSPORT_ALERT_EMAIL_ENABLED` false (no mail set up yet), `TRANSPORT_ALERT_STAGES` Confirmed,Started,Ended.

## 3. Rules added to the brief's

* **Contract runs** (dedicated / monthly agreement lines): created from the agreement (Trip Board "+ Contract run"),
  vehicle = the line's dedicated vehicle, no vendor confirmation or rate approval, `billing_mode = monthly`,
  `vendor_pay_basis = in_month`. Extras still priced at End (standard terms exclude them).
* **Hailing a truck** before the customer has confirmed (a trip without a confirmed quote) needs approval when
  `TRANSPORT_HAIL_NEEDS_APPROVAL` is on.
* **Vehicle takes the trip's qualities**: picking a vehicle whose truck size or temperature differs from the trip warns
  (approval reason shows it).
* **Quick add customer**: name + customer code (next free) + billing contact; flagged `colo_created`; completed later in
  Admin › Customers.

## 4. Screens — new menu "Transport"

| Screen | Main parts |
|---|---|
| **Quotes** | List (stage chips, follow-ups due, search). Editor: customer picker with "+ New customer"; lines grid — from / to location pickers (suggestions, "+ New address", more stops), size, temperature, date / time, km; a **rate chip** "Agreement C31 · ₹14,500" or "City rate Mumbai 37/km × 820 km = ₹30,340" that fills the quoted rate; all-inclusive tick; history drawer; Send / Confirm / Lost / Reopen |
| **Trip Board** | Tabs with counts (Needs vendor, Pending approval, Ready to start, On road, Delivered, Billed, Lost) + "Contract runs" filter; each row says what to do. Trip drawer in two columns: **Customer** (quote, route + stops, rate, extras billed, bill) and **Vendor** (vehicle picker / New hire, truck, vendor, driver picker with quick add, vendor rate → live rate check sentence, advance). Start / End dialogs (IST), extras entry with the price-book line that decided each one, Documents tab (upload LR → review extracted fields; e-way bill no) |
| **Rate Approvals** | Pending trips: quote, vendor rate, gap %, who / when, days waiting, renegotiations, last refused rate, last 5 rates on the same route + size. Approve / Renegotiate (reason) / Drop (reason); a login without the role sees why it can't decide |
| **Transport Billing** | To bill / Billed tabs, filters, days unbilled, tick trips, Export CSV (brief's columns, formula-safe), enter invoice no + date, Mark billed. Monthly trips shown apart ("in the month's bill for agreement …") |
| **Sales Dashboard** | The brief's 11 figures, each opening its records (total = sum); alerts list with unread count (also a bell in the top bar) |
| **Transport Settings** | The settings above + approver roles |
| Admin additions | **Roles** (give logins roles); **Drivers** tab on Admin › Vehicles; **Locations** (Distribution – Locations: list, edit, merge duplicates) |

## 5. Suggested phases

1. **Core quote → bill** (the brief + decisions): locations, quick-add customer, quotes with price-book rates, trips
   with vehicle picker / hire, drivers (no OTP), rate approvals with roles, start / end with price-book extras, billing
   export, alerts on screen, dashboard, settings. Acceptance: the brief's 10 tests, adapted.
2. **Contract runs, journey plans, documents**: trips from agreement lines, multi-stop trips, LR upload + extraction,
   e-way bill number, vendor monthly payments view.
3. **Later**: phone OTP (needs an SMS provider), driver app capture (km, temperature, photos, POD with GPS), e-way bill
   generation through the government API, WhatsApp, Tally, "inventory accounted" links to primary / warehouse orders.

## 6. Still open
* SMS provider for OTP (phase 3) and email sending for alerts (off until set up).
* E-way bill: decided — generate / verify via a GST provider; which provider (and its credentials) is still open.
* Should transport trips later merge with the distribution trips table once CoLo replaces live?
