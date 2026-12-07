# Transport (quote → trip → bill): calls taken while building, 2026-12-07

Built from the developer brief (`primary-transport-quote-to-bill-react-brief.md`), `docs/transport_trips_design.md` and
the decisions agreed so far (customer quick add, billing = CSV export, CoLo roles approve, pickup / drop = locations,
quoted rate and extras from the price book, locations = stores repurposed, a city on trips, e-way bill generate /
verify). Where something had not been discussed I took a call. Each is listed below with why and the alternatives,
so any of them can be changed.

## Data

| # | Call | Why | Alternatives |
|---|---|---|---|
| D1 | **Locations = `inventory.stores` repurposed, exposed as the view `inventory.locations`** (not a physical rename). New columns: `location_type_id` (1 Cologic warehouse, 2 customer warehouse, 3 store, 4 other address), `warehouse_id`, `brand_id`, `pincode`, contacts, `active`, `colo_created`, `last_used`. | Catch-up / Replay still upsert `stores` from live; a rename would break them and the ~30 places that read `stores`. The view gives the new name without that risk. | Physically rename to `locations` and leave a `stores` view for compatibility once CoLo replaces live (one migration, later). |
| D2 | **All 7 Cologic and 192 customer warehouses were copied in as locations** (ids after the highest store id, `colo_created`); ETL10 keeps new ones in step after every sync. Vehicle-stock warehouses and the 2 untyped ones are left out. | A trip touching our own facility must say so (the Trip Board shows "via WH_Mum 01"); customers' factories are the usual pickups. Vehicle stock places are not pickup / drop points. | Only customer warehouses (then "is it a Cologic facility?" needs a second lookup); include vehicle stock places. |
| D3 | **Store screens, order matching and the geocoding job only see `location_type_id = 3`.** | Distribution – Stores and secondary orders mean retail stores; warehouses there would confuse matching and Trip Planning. | Show all types in Distribution – Stores with a type filter (a Locations screen is a natural next step). |
| D4 | **New places from Transport can only be "customer warehouse" (2) or "other address" (4).** | Stores come from live (a CoLo store could later collide with a live id, ETL03 handles it but it is noise) and Cologic warehouses belong in Admin › Cities & Warehouses. A duplicate name in the same city is refused. | Allow adding stores too; add a merge-duplicates screen (planned with Locations). |
| D5 | **A trip carries `city_id` = its pickup's city**, not a warehouse. The Cologic warehouse is derived when the pickup or drop is a type-1 location. | Your call (a point-to-point truck often never enters our warehouse). | Also store the drop city for inter-city reporting (easy to derive, so not stored). |
| D6 | **Intra / inter-city is worked out from the two cities** (same city = intra) instead of being asked. | One less field; the price book needs it and it cannot be wrong. | Let the user override it (the API accepts `service`, the screen does not show it). |
| D7 | **Transport trips are their own table (`transport_trips`)**, not rows in the distribution `inventory.trips`. | Distribution trips are multi-drop secondary-order runs synced from live; these are customer-billed point-to-point trucks with a vendor side. Mixing them would touch every distribution screen and the syncs. | Merge later when CoLo replaces live (open question in the design doc). |
| D8 | **Numbers: quotes `TQ-00001`, trips `TRP-00001`** (from the table's serial). | Readable, short, local tables only (no live ids to collide with). | Year-based (`TRP-2026-0001`) or per-city prefixes. |
| D9 | **Drivers without a mobile get a placeholder phone** (`unknown-…`) so the unique-mobile rule can stay. Only the last 4 Aadhaar digits are kept; CoLo (the assistant) cannot read licence or Aadhaar columns. | The brief requires driver name; the mobile is often missing on the day. Uniqueness stops duplicate drivers. | Make the mobile mandatory on Assign. |

## Pricing

| # | Call | Why | Alternatives |
|---|---|---|---|
| P1 | **Quoted-rate suggestion order: the customer's agreement trip line (service, size, temperature; inter-city also from / to city names) → the pickup city's trip rate (per trip, or per km × km) → the truck's per-km rate × km (inter-city only) → typed by hand.** The rate chip says which one and how it was worked out; the quoted rate stays editable and the screen shows "quoted vs price book" when they differ. | Matches `docs/billing_rulebook.md` (agreement > city rate > resource rate). | Refuse quotes below the price book without approval (a later rule if wanted). |
| P2 | **Km: the agreement line's trip km, else straight line × 1.25 from the two points' coordinates**, editable. | No routing API is wired yet; × 1.25 is a common road-distance factor for Indian highways. | Google Distance Matrix (key already in .env; costs per call). |
| P3 | **Extras at End (replaces the brief's rule table): agreement add-on line → city-rate add-on row (or the trip rate's extra km / extra hour rate) → the truck's per km / per hour → market add-ons (toll, loading, unloading, mathadi) billed at actuals → otherwise not billed.** An add-on under an agreement line for the same truck size wins. | Your call (extras from the price book); keeps one source of rates. | Keep the brief's separate extras rules table (System / Branch / City / Customer). |
| P4 | **All-inclusive quotes record extras but bill none; what we paid still counts as cost.** | That is what all-inclusive means; margin stays honest. | Bill market extras (toll) even on all-inclusive. |
| P5 | **End asks for waiting hours, extra km, extra drop points, toll, unloading, loading and mathadi** (the brief's four plus three add-ons the price book already has). | They exist in the price book (A01, A08, A10). | Only the brief's four. |

## Rules, roles, alerts

| # | Call | Why | Alternatives |
|---|---|---|---|
| R1 | **Approver = any login holding a role listed in `TRANSPORT_RATE_APPROVER_ROLES` (default `transport_approver`)**; admin@cologic.com was given Admin + Transport approver. Roles are CoLo's own (`colo_roles`, `colo_login_roles`), not live's `admin."Roles"`. | Your call (CoLo roles approve). Live's roles are app-access roles, not business ones. | Approval limits per role (e.g. ops head up to 20 %). |
| R2 | **Screens are open to every login unless "Limit screens by role" is switched on** (Transport Settings). When on: Quotes and Dashboard = Sales, Trip Board = Operations, Approvals = Approver or Operations, Billing = Finance, Settings = Admin; Admin opens everything. | Only one login is used today; switching it on is one tick. The check runs on the server (403). | Always enforce from day one. |
| R3 | **A truck hailed without a confirmed quote ("Trip without a quote…") always needs rate approval** while `TRANSPORT_HAIL_NEEDS_APPROVAL` is on, whatever the gap. | The design doc's rule; no customer commitment yet. | Only when above the limit. |
| R4 | **A truck whose size or temperature differs from the trip only warns** (the sentence is in the rate reason). | Ops sometimes sends a bigger truck; the approver sees it. | Force approval on a mismatch. |
| R5 | **Alerts go to the quote's sales owner (else the person who created the trip); email stays off** (`TRANSPORT_ALERT_EMAIL_ENABLED` false, no mail server). Alerts show on the Sales Dashboard with unread counts. | No mail set up yet; nothing fails if it is off. | Wire SMTP / SES and send after commit (the brief's rule). |
| R6 | **Dashboard period = last N days on quotes confirmed / lost and trips created; open quotes and overdue follow-ups ignore the period.** "Mine" = quotes I own, or trips I created without a quote. Each figure is computed from its own drill-down rows, so the totals always match. | The brief does not say which date the period applies to. | Period on pickup date; or on the stage-change date. |
| R7 | **"Trip date" in the CSV = pickup date; a note column joins billing / end / start notes.** | The brief lists the columns but not their sources. | Use the end date. |
| R8 | **An ended trip can be corrected until billed; the correction recomputes everything and raises no new alert.** | The brief allows correction; an alert per correction would be noise. | Alert on every correction. |

## E-way bill

| # | Call | Why | Alternatives |
|---|---|---|---|
| E1 | **Generate / verify go through a GST Suvidha Provider (GSP) adapter (`services/transport/eway.py`); none is configured, so both refuse with a plain message, and the number can be recorded by hand.** Provider and our GSTIN are settings; API credentials go in `backend/.env` only. | NIC's e-way bill API is reachable only through a GSP (or a direct NIC registration with a static IP). Needs a contract + credentials we do not have. | Pick a GSP now (e.g. one we already use for GST filing) and implement its client: about a day's work once credentials exist. |
| E2 | **Recorded by hand: 12-digit check; validity estimated by the rule (1 day per 200 km or part, ends at midnight)** when not typed. | Lets ops track expiry before the API exists. | Make validity mandatory. |

## Placement in the app

| # | Call | Why | Alternatives |
|---|---|---|---|
| M1 | **New top-level menu "Transport"** between Trip Planning and Inventory Operations: Sales Dashboard, Quotes, Trip Board, Rate Approvals, Transport Billing, Transport Settings (with roles and drivers). | Your call that Vehicle Assignment suits multi-drop secondary deliveries; this is a separate business line (point-to-point trucks for customers) with its own sales → ops → finance flow. | Put Quotes / Dashboard under a "Sales" menu and Billing under a "Finance" menu. |
| M2 | **Drivers live in Transport Settings** for now. | Only transport uses them today. | A Drivers tab in Admin › Vehicles once distribution trips use drivers too. |

## Not built yet (phase 2 / 3)

Contract runs (trips from dedicated / monthly agreement lines, `billing_mode = monthly`, no rate approval); journey plans
with several stops on the screen (the table and API take `stops`); document upload with LR reading (Gemini);
a Locations screen (list, edit, merge duplicates); phone OTP for drivers; email alerts; e-way bill API client;
"inventory accounted" links to primary / warehouse orders; vendor monthly payments.

## How it was checked

`backend/tools/transport_check.py`: the brief's 10 acceptance tests, adapted (132 checks), in one transaction rolled
back at the end (a guard aborts the run if writes would not be isolated). Screens opened in a background tab; the quote
editor priced Guttsy, WH_Mum 01 → WH_Pun 01, 14 FT frozen as "Agreement A26 · ₹13,500 per trip, 300 km". No practice
data was changed.
