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
- **Catch-up from date** resets everything from a date (incl. older orders worked on after it) to
  live's current state. Finish practice with Catch-up from the replay's date.
- Real runs are logged in `inventory.sync_history`; the page shows an active replay and pre-fills
  Catch-up's date. Backups: `C:\Cologic_Skien\db_backups\` (`pg_restore … --clean --if-exists`).

## Features added in 2026-11 (where to look)

- **CoLo** (in-app AI assistant, read-only): `backend/assistant_api.py`, `backend/services/assistant/`,
  `frontend/src/components/assistant/AssistantPanel.tsx`. Claude Opus 5.5 via the Anthropic API
  (or Vertex fallback); every turn logged in `inventory.assistant_audit_log`.
- **Planning assistant**: `backend/planning_api.py`, `backend/services/planning/suggest.py`,
  `TripPlanningPage.tsx` ("Suggest", "Rules"). Rules first (`inventory.planning_rules`), then past
  trips (a store's usual vehicle predicts 90–100%); suggestions are only staged, never committed.
- **Trips** screen: `backend/trips_api.py`, `TripsPage.tsx`, `TripDetailDialog.tsx`.
- **Order screens**: `OrderViewDialog.tsx` (order + invoice side by side), `OrderJournalDialog.tsx`,
  "Search all orders" on Secondary Orders.
- **Invoice extraction**: Vertex AI `gemini-2.5-flash-lite` (`backend/config/vertex_ai_config.py`;
  2.0-flash was retired); the prompt lives in `inventory.settings` (`VERTEX_SECONDARY_PROMPT`).

- **Contract Management** (price book): `backend/contracts.py`, `frontend/src/components/contracts/`
  (Items, City Rates, Rate Contracts, Contracts tabs); schema in `migrations/002_price_book.sql`.
  Items have `pricing_type` contract | rate (ad-hoc) | market, a unit, an "over the allowance" ad-hoc
  item and (per-drop items) vehicle types. City rates and rate contracts are dated rows (empty to_date =
  open-ended; a new value closes the old row; overlaps refused). Rate contracts = brand + item discount,
  same in every city. Contracts = header (brand, city, dates) + lines (item, qty/month, agreed rate,
  dedicated vehicle for hires). Price calculator: `backend/services/pricing.py` (`quote_item`,
  `quote_drop`, `quote_secondary_orders`; API `/contracts/quote/*`; "Price Check" tab). A drop = one
  store + trip + brand; dedicated contract vehicle → included, else per-drop item for the vehicle type
  (4W assumed before a vehicle is assigned) at city rate − rate-contract discount; no rate → warn only.
  Charges per order: `inventory.order_charges` (local-only, `migrations/003_order_charges.sql`),
  kept by `backend/services/order_charges.py` (`charges_for`, `trip_totals`, `quote_plan`): recomputed
  whenever orders are shown, frozen once Delivered/Completed and priced; a synced/replaced order is
  detected (order_number/status/trip) and recomputed, so syncs need no cleanup. Shown in the Secondary
  Orders "Charges" column, order view, booking form (estimate), Trip Planning (groups, trips, staged
  plan via `/contracts/quote/plan`) and the Trips detail. `secondaryorders.cologic_charges` (live, 0) is unused.

- **Store coordinates** (batch job): `backend/geocode_stores.py` + `backend/services/store_geocoding.py`,
  table `inventory.store_geocodes` (`migrations/004_store_geocodes.sql`). Per store: `stores.address` if
  Google places it precisely → the Ship To address Gemini reads from the store's invoices (live content
  store; 2 invoices agreeing wins; an invoice point shared by 3+ stores = head office, redone without
  invoices) → Places search by name near the locality → locality centre. Results 15+ km from the store's
  locality are `far`, 75+ km from every Cologic city `out_of_city`; only high/medium/low are copied into
  `stores.latitude/longitude` (never replacing live's own coordinates). **Total Sync overwrites them:
  run `geocode_stores.py --apply` after a sync.** `--check N` measures accuracy against live's coordinates.
  The old `bulk_geocode_stores.py` / `manual_bulk_geocode.py` (address only, writes stores directly) are superseded.

Local-only tables the syncs never touch: `sync_history`, `planning_rules`, `assistant_audit_log`,
`trip_assignments` (route plans; cleared for trips that syncs reset), `store_geocodes`, plus contracts, price lists etc.

## Known gaps / ideas not done yet

- Settle Routes page is a placeholder, so the end-of-day "received into warehouse" step (which makes
  orders Completed) can't be practised locally.
- Planning assistant phase B (AI for "needs you" orders, plain-English rules); capacity checks
  need product weights.
- CoLo phase 2 (actions with approval cards); Trips screen is read-only.

## Shell gotchas (Windows)

- In Git Bash, prefix commands whose arguments start with `/` (e.g. `/sync/replay`) with
  `MSYS_NO_PATHCONV=1`.
- Use `backend\venv\Scripts\python.exe` (no system `python` on PATH; a bare `python -` hangs).
- psycopg2: don't pass an empty params tuple to a query containing `%` (it formats it).
