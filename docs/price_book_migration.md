# Price book migration into CoLo (checklist)

**Agreed 2026-12-03:** we will move the one-time Price Book Update form (`forms/Cologic_Price_Book_Form_Oct2026.html`)
into the Cologic app (CoLo), and build **AiCoLo** (the in-app agent) at the same time.
What the business rules are: [billing_rulebook.md](billing_rulebook.md). Target schema and table mapping: [price_book_schema.md](price_book_schema.md) (only the final result migrates, no edit history). This file lists what the migration needs.

## 0. Sources of truth at migration time

- `forms/price_book_user_edits.json`: the user's edits, auto-saved from `http://localhost:8765`. Rebuild the form once
  more (`backend/tools/price_book_form.py`) and read the final state (lists below) from it, or from an "Export form"
  copy. Generated bills (`gen_bills`) live there too.
- `CoLogic_ERP_Final.xlsx` (Downloads): the seed the form was built from.
- SNA: `forms/SNA_Primary_Oct2026_Tabulated.xlsx`, `forms/SNA_Milk_Oct2026_Summary.xlsx` (also embedded in the form as `SNA_OCT`).
- Today's app schema: `migrations/002_price_book.sql` (serviceitems, servicecategories, citypricelist, brandpricelist,
  brand_contracts, brand_contract_lines), `migrations/003_order_charges.sql`, `backend/contracts.py`,
  `backend/services/pricing.py`, `backend/services/order_charges.py`.

## 1. Master data to update / create

| Form list | App table | Notes |
|---|---|---|
| `cities` | `inventory.cities` | already mapped (`app_city_id`; `new` = to create) |
| `customers` | `inventory.brands` | mapped by `app_brand_id`; status `new` = brand to create (GSTIN, sheet names) |
| `categories` T / WH / C / TR | `servicecategories` | Train Transportation (TR) has no category yet |
| `bases` (vehicles 8 FT…32 FT, Tata Ace; Pallet, CFT, Sq Ft; consumables; train) | **new** "resource" master | app vehicles only know `vehicletype` 2W / 4W / Reefer Truck: need vehicle **size** + per km / per hour rates |
| `temperatures`, `services`, `pricing` (Month/Week/Day/Trip), `incl_km`, `incl_hours` | **new** small lookups | or enums |
| `t_items`, `s_items` (bundles), `popular` (IDs like `Inter-M-24-C`) | `serviceitems` + **new** component columns | service, vehicle size, temperature, duration, included km, included hours; storage: measure, temperature, duration; bundle code |
| `addons` | `serviceitems` (category + unit, pricing `rate` or `market`) | + which add-ons a base allows (`bases[].addons`); "Pre-booked extra km/hours" |
| `rate_card` | `citypricelist` | per city per item / add-on; dated rows |
| `capacity`, `trips` (tab 11), `service_terms` | decide | itemised trips were for checking October only |

## 2. Agreements → schema gaps

The app's model today: rate contracts = brand discount **same in every city** (`brandpricelist`), contracts = header +
lines with monthly qty (`brand_contracts` / `_lines`). The form's agreements need more:
- One row per **customer × city × item**, agreed **rate** (not only a discount); **A** (rate agreement) vs **C**
  (contract, committed qty) and its **ID** (`C153`), quoted on bills.
- Transport rate **per km × bundled km**; per-trip agreements with their own **km a trip** (`trip_km`).
- **Billing cycle** (Monthly / 15 days / 10 days / Weekly / Per day / Per trip / At actuals), separate from duration.
- **Discount fixed on confirm** (`discount`, `discount_ref`): bills then follow city rate × (1 + discount).
- **Add-on rows attached to a contract** (`for_agr`, `for_vehicle`), discretionary per-trip add-ons with no commit.
- Contract dates, cancellation penalty, OK / confirmed, note.
- Probably: extend `brand_contracts` / `brand_contract_lines` (city on the line, kind, rate basis, cycle, parent line)
  rather than a new table; keep `brandpricelist` for ad-hoc discounts.

## 3. Bills

- **October bill lines** (`bill_lines`, tab 9): import as the historical record (customer, city, item, qty, rates,
  discount, total, extra lines, the contract No `agr`, split groups `split_grp` / `split_total`).
- **Generated bills** (`gen_bills`, tab 10) → **new** invoice + invoice line tables: invoice No (`C153/1`), period,
  per line committed / actual qty, rate, share of month, add-on, "additional vehicles (ad-hoc)" line, at-actuals amount,
  October billed for comparison, OK.
- Rules to port from the form's JS (`price_book_form_template.html`): `billAgreement`, `addonRateFor`, `genLineAmt`,
  `agrKm`, `agrCard`, cycles (`CYCLE_PERIODS`), extra-vehicle split, add-on category / once-only rules.
- Link to `order_charges` (per-drop charges) so delivered orders feed the invoices.

## 4. Form features to keep in the app

Excel-like formulas in fields (`=C153*1.05`, SUM/ROUND, `%`) with a formula log (`forms/formula_log.json`: every formula typed, where, kept after rebuilds), filters (city, customer, category, C/A, OK), search by
contract No (`C153` / `153` / `none`), colour coding (contract vs rate agreement), add-on rows under their contract,
+ Add-on pickers, Bill / Billed ↻, split bill lines, Total column (rate × committed), scroll that settles on whole
blocks, auto-save, export.

## 5. AiCoLo (built with the migration)

**Prototype already in the form (v85, 2026-12-03):** chat panel "✦ AiCoLo" on the served form only. `POST /aicolo` in
`backend/tools/price_book_server.py` (key from `backend/.env`; Claude Opus 5.5, structured output `AI_SCHEMA`:
reply + navigate + actions; system prompt `AI_SYSTEM` + this rule book; log `forms/aicolo_log.jsonl`). The form sends
`aiContext()` (agreements, invoices, screen); `aiNavigate` opens tab / filter / search / focus at once; `aiApply` runs
proposed changes to generated bills only after Apply (bill, add_addon, set_line, remove_line, set_oct_billed).
Port this pattern into CoLo's assistant.

1. Rename the assistant CoLo → **AiCoLo**; friendlier wording; "try asking…" suggestions per page.
2. Load `docs/billing_rulebook.md` into its system prompt (`backend/services/assistant/agent.py`); stays read-only.
3. Navigation tool: AiCoLo answers with a **Take me there** button that opens a page with tab / filters / record
   pre-selected (pages read query params). Start: Contract Management, Secondary Orders, Trips, Trip Planning, and the
   new price book / billing pages.
4. Page awareness: the panel sends the current page and selection.
5. Keep the rule book current as rules change (it is AiCoLo's training).
6. Later (phase 2, actions with approval cards): workflows — invoice drafts per billing cycle on a schedule with
   "needs you" stops (more vehicles than committed, no rate, big gap vs last cycle); receipts matched to invoices,
   ageing and reminder drafts. AiCoLo proposes, a person approves; it never moves money itself.

## 6. Tally (accounting) link — agreed 2026-12-04

Goal: approved invoices from CoLo land in the user's **TallyPrime** as Sales vouchers without retyping; later, receipts come
back for payment matching. Open questions for the user: TallyPrime version, and whether Tally runs on an office PC CoLo can reach.

1. **Masters mapping (first):** customer → Tally **party ledger** (exact name; table `customer_tally_ledger` or a column
   on brands), service item / add-on → **income ledger**, GST ledgers (CGST/SGST/IGST by state), place of supply per city,
   GSTIN from the customers list. Screen to fix unmapped names; nothing posts while a ledger is missing.
2. **Phase A — file:** "Export to Tally" on approved invoices → Tally XML (`ENVELOPE / IMPORTDATA / VOUCHER
   VCHTYPE="Sales"`: date, voucher No = invoice No e.g. `C153/1`, party ledger, one line per invoice line, GST, narration with
   the period and contract ID). The user imports it (Import → Transactions). Optional Excel layout (TallyPrime 4+). Keep an
   export log so an invoice is never exported twice; a changed invoice is exported as an alteration (same voucher No).
3. **Phase B — direct:** TallyPrime acting as server (Connectivity settings, default port 9000, local network). CoLo posts
   the same XML over HTTP and reads Tally's response (created / altered / errors); a retry queue when Tally is closed.
   Remote: Tally on Cloud or a small connector on the Tally PC.
4. **Phase C — payments back:** read receipts and outstanding bills (XML export requests / reports) → match to CoLo
   invoices → ageing and reminder drafts (AiCoLo phase-2 workflow, §5.6). Read-only from Tally; no payments made by CoLo.
5. AiCoLo: "which invoices aren't in Tally yet", "why didn't C153/2 post" (from the export log); exporting stays a
   person's click (approval card).

## 7. Cost side: supplier agreements (agreed 2026-12-05, built in CoLo after the migration)

Goal: margin per contract, per trip, per lane and per drop. Not part of the form; built in CoLo once the price book is in.

1. **Transport — back to back.** Every customer **contract** (monthly hire) is locked with an **identical contract with a
   vehicle supplier**: same vehicle type, temperature, city, months and bundled km / hours, so the cost is known before the
   first trip. Every **trip** (incl. inter-city trips quoted per trip with From → To and km) is likewise matched with a supplier
   trip. Schema: supplier agreements mirror customer agreements (header + lines, supplier instead of customer), and each
   customer agreement / trip carries a link to its supplier counterpart; add-ons that cost us something (delivery boy,
   extra km / hours, tolls, loading) carry the supplier's rate too.
2. **Storage — not back to back.** We commit a **minimum inventory (space) to our warehouse suppliers**, independent of any
   one customer. Cost = the supplier commitment (fixed) plus anything above it; customers' storage contracts and rate
   agreements share that space. Margin is worked out per warehouse / city (utilisation of the committed space), then spread
   to customers by their use (pallets, boxes).
3. **Margin views:** revenue (invoices, `order_charges`) minus the linked supplier cost — per contract, trip, lane
   (From → To, vehicle type), store drop, brand and warehouse. Unlinked customer agreements / trips are flagged.
4. **Quoting baseline:** past trips per customer and lane (route, km, our price, supplier cost) seed the next quote; the
   agreement's From / To captured in the form is the starting point.
5. AiCoLo: "which contracts have no supplier match", "margin on the Mumbai → Bengaluru lane last month", "how full is our
   committed space in Pune".

## 8. n8n as glue around CoLo (idea, 2026-12-06)

n8n (self-hosted workflow automation) is for the edges only: triggers, messages, connectors and schedules. Pricing,
billing rules, the price book, planning and statuses stay in CoLo's code (versioned, tested, visible to AiCoLo).

1. **Tally connector (§6 Phase B) — first to try:** an n8n instance on the Tally PC picks up CoLo's approved invoices,
   posts the XML to TallyPrime (port 9000), retries while Tally is closed and reports created / altered / errors back to CoLo.
   Replaces a custom connector.
2. **Order intake:** watch an email inbox / WhatsApp for brands' invoices and POs → CoLo's upload endpoint (Vertex
   extraction) → orders saved as Uploaded (10), waiting for Accept.
3. **Notifications:** Loaded out / Delivered messages to stores and brands, end-of-day summaries, alerts (e.g. orders
   still Planned in the evening).
4. **Supplier side (§7):** send the back-to-back request to the vehicle supplier when a contract or trip is booked, and
   bring the confirmation back.
5. **Schedules:** nightly backups, monthly invoice emails with PDFs, payment reminders once Tally receipts come back (§6 Phase C).

Rules: n8n only calls CoLo's APIs (never writes to the database); it never gets the live DB login; every run is logged in
CoLo (like `assistant_audit_log`).
