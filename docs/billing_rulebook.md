# Cologic billing rule book

How Cologic prices and bills its customers, as worked out on the Price Book Update form
(`forms/Cologic_Price_Book_Form_Oct2026.html`, built by `backend/tools/price_book_form.py`) in Nov–Dec 2026.
This is the knowledge AiCoLo (the agent inside CoLo, the Cologic app) is given. Plain language first;
the form's tab names are in brackets.

## 1. The building blocks

- **Cities** (tab 1): Cologic's operating cities (Mumbai, Pune, Bengaluru, Hyderabad, Delhi, …).
- **Customers** (tab 2): the brands Cologic bills, e.g. Desi farm (SNA Milk), Andros Foods.
- **Categories** (tab 3): Transportation (T), Warehousing (WH), Consumables (C), Train Transportation (TR).
- **Base items**: what is being sold in a category.
  - Transport: vehicles — Tata Ace, 8 FT, 10 FT, 14 FT, 18 FT, 20 FT, 22 FT, 24 FT, 32 FT.
    Each vehicle has a **per km** rate (extra km, inter-city) and a **per hour** rate (extra hours).
  - Warehousing: measures — Pallet, CFT, Sq Ft.
  - Consumables: Dry ice, Thermocol, Packaging materials, Printing and stationery.
  - Train: station to station.
- **Temperature**: Ambient, Chilled, Frozen.
- **Service** (transport): Intra-city or Inter-city.
- **Duration** (how a resource is booked): Month, Week, Day, Trip.
- **Included km / hours**: what a booking includes before extra km / hours are charged
  (e.g. 9,000 km a month, 80 km a day, 10 hours a day; "Variable" = set per agreement, e.g. km a trip).

## 2. Bundles (tabs 4, 5, 6)

A **bundle** is one sellable combination:
- **Transport bundle** = service + duration + vehicle + temperature + included km + included hours.
  Popular ones have an ID and a name, e.g. `Intra-T-8-C` (intra-city, trip, 8 FT, chilled), `Inter-M-24-C`
  (inter-city, month, 24 FT, chilled). Anything else is built **a-la-carte** from the same parts.
- **Storage bundle** = duration + measure + temperature (e.g. pallet per month, chilled).
- **Other items**: consumables, train, and the add-ons.

## 3. Add-ons

Extras charged on top of a bundle. Each belongs to **one category** and is counted in a unit:

| Category | Add-on | Unit |
|---|---|---|
| Transport | Additional drop point | drops |
| Transport | Delivery boy | persons |
| Transport | Toll | at actuals (an amount) |
| Transport | Extra km / Pre-booked extra km | km |
| Transport | Extra hours / Pre-booked extra hours | hours |
| Transport | Unloading | trips |
| Transport | Loading (Mathadi) | trips |
| Warehousing | Overage | unit-days |
| Warehousing | Inward (unloading) / Outward (loading) | pallets / boxes |
| Warehousing | Picking, sorting and packaging | boxes |
| Warehousing | Matadi (loading / unloading labour) | at actuals |
| Warehousing | Inventory management | months |
| Train | Pickup / Delivery (drop) | trips |

Rules:
- A transport bundle only takes transport add-ons; a storage bundle only storage add-ons.
- **Discretionary add-ons** (loading, unloading, Mathadi, toll) are charged per trip **on actuals**: they never
  have a committed quantity.
- Extra km / extra hours are **not** agreed as separate lines; they appear on the bill when a vehicle runs over
  its included km / hours, at the vehicle's per km / per hour rate (or the contract's own ₹/km where the
  customer is billed that way, e.g. SNA).

## 4. City rate card (tab 12)

The standard price of each bundle and add-on in each city. A customer's agreed rate is compared with it
(the **discount**, negative = below the card).

## 5. Customer agreements (tab 7)

One row per **customer × city × item** (bundle, add-on, consumable, train): what was agreed.

- **Rate agreement (A)** = a rate only, no quantity guarantee. **Contract (C)** = a rate **and a committed
  quantity**. The ID is the letter + the row number, e.g. `C153`, `A156`. One contract = one ID.
- **Agreed rate for transport = the amount a vehicle-month or a trip** (user, 2026-12-05), never typed per km: e.g. ₹3,19,500
  a month for a 14 FT with 9,000 km, ₹6,500 a trip for an 8 FT with 80 km a day. The ₹/km is worked out (amount ÷ bundled km)
  for the discount against the city card and for extra km. Inter-city trips carry their own **km a trip** (e.g.
  Pune–Hyderabad 1,120 km at ₹52,500 = ₹46.88/km).
- **A monthly transport hire is always a contract**: at least 1 vehicle committed.
- **Committed** = the booked quantity a month. For a Month bundle: the **number of vehicles** (transport) or the
  **pallets / CFT / sq ft** (storage, priced per pallet-month etc.).
- **Total** = agreed rate (× bundled km) × committed quantity; a contract with committed add-ons also shows its
  total with them.
- **Billing cycle** (how often it is invoiced; its own column) is separate from the rate's basis (per pallet-month, per
  trip, per box: the item's): only Monthly, Every 15 days, Every 10 days or Weekly. Per trip / per day / at actuals are
  rate bases, not cycles. **Billing periods are not separate contracts.** An attached add-on is invoiced with its contract.
- **Add-ons on an agreement need an agreed rate.** An add-on with no agreed rate is not an agreement row: it is billed at
  the city rate on its contract's invoices (no city rate, e.g. additional drop point: as October billed it; toll at actuals).
- **Add-ons belong to their contract**: an add-on row is attached under the contract it applies to (e.g.
  unloading ₹1,200 a trip on the 14 FT contract; inward / outward under the storage contract). Its add-on picker lists only
  the add-ons of that contract's category (and that vehicle's / measure's own list). Use **+ Add-on** on the contract's row; each add-on once, or **once per basis** when the card has several
  (Inward / Outward: per pallet ₹250 and per box ₹10 are two rows, each with its own rate and discount). Discretionary
  add-ons billed on actual volume (inward / outward boxes) carry no commitment.
- **Discount**: typing the discount sets the rate and vice versa. Once a row is confirmed (OK ✓) the discount is
  **fixed**: future bills = city rate × (1 + discount).
- Rows with no city rate stay at a fixed agreed rate.

- **Reading October's bills (assumptions noted on the row until the user accepts them):** a storage bill with only an
  amount = that amount ÷ the city card (e.g. ₹42,000 = 1,000 CFT at ₹42); one pallet off the card where the amount is far
  from it. A trip price that changed in the month: the later price. Several routes on one per-trip row: one ₹/km over
  their average km a trip. Inward / outward at ₹10 = per box; at ₹30 = taken as per box (unit unclear). The bills'
  "Manpower" under storage = inventory management.

### Agreement types (all 152 rows fall into these, 2026-12-05)

| Type | Rate is | Committed | Rows |
|---|---|---|---|
| Transport month hire (intra 3,000 km / inter 9,000 km a month) | ₹ a vehicle-month | vehicles, ≥ 1 (always a contract) | 11 |
| Transport intra-city trip (80 km / 10 hrs a day) | ₹ a trip | none: rate agreement | 34 |
| Transport inter-city trip (km a trip per agreement) | ₹ a trip | none (rate agreement); trips if committed (C156) | 18 |
| Storage month (pallet / CFT) | ₹ a pallet- / CFT-month | pallets / CFT (contract), or none: billed on actual (C65, C66, A169) | 26 |
| Add-on, monthly fee (inventory management, delivery boy, picking) | ₹ a month | 1 | 10 |
| Add-on on actual volume (inward / outward, per box) | ₹ a box | none | 12 |
| Add-on per trip on actuals (unloading, Mathadi) | ₹ a trip | none | 5 |
| Consumables (dry ice, thermocol, packaging, stationery) | ₹ a unit | none | 20 |
| Train (station to station) + pickup / delivery add-ons | ₹ a consignment / trip | none | 16 |

## 6. October bill lines (tab 9)

What was actually invoiced in October 2026, line by line, kept **as is** (the record).
- Each line carries the **Contract / Agreement No** it bills (first column). Lines on no agreement are
  "Uncategorised" (search `none`).
- A line can be **split** (⧉) into parts with editable amounts; all parts keep the same contract No.
- Extra km / extra hours lines are separate "extra" lines, not part of the contracted amount.

## 7. Generated bills (tab 10)

What the bills **should** have been under the agreements — rebuilt, never touching tab 9.
- **Bill** on an agreement row makes its invoices: one per billing cycle
  (every 10 days → 3 invoices 1–10 / 11–20 / 21–31; every 15 days → 2; weekly → 4; otherwise 1).
  **Billed (n) ↻** rebuilds them (after asking; changes on them are lost).
- **Main line**: Committed (copied from the contract) and **Actual** (editable).
  - Month bundle: vehicles × (₹/km × bundled km) × the cycle's share of the month (⅓ for 10-day bills).
  - Per trip / per unit: the October trips spread over the cycles.
- **More vehicles ran than committed** → the contract line bills the committed vehicles; the rest go on their own
  line **"Additional vehicles (over the contract, ad-hoc)"** at the city card rate (editable).
- Add-ons used in October with no agreement row are added automatically (marked *city rate* / *as billed*).
- **+ Add-on** per invoice: only the contract's category, each add-on once per invoice. Its rate defaults to, in
  order: the customer's own agreement for that add-on (on this vehicle), the city rate card, the vehicle's per km
  (extra km) / per hour (extra hours). At-actuals add-ons (toll) take an amount.
- **Billed in Oct (actual)** = what October's bills charged for that contract and cycle, with the difference
  ("+ / − generated").

## 8. Customer notes

### SNA Milk (Desi farm), Pune primary vehicles — October 2026
Source: `forms/SNA_Primary_Oct2026_Tabulated.xlsx`, `forms/SNA_Milk_Oct2026_Summary.xlsx`.
- Three 10-day bills a month; "Per KG Charge" on their bills is per km.
- **C153** 14 FT chilled, inter-city, 9,000 km a month at ₹35.50/km (3,000 km a bill); 2 vehicles committed
  (4 ran in October → 2 on the ad-hoc line). Unloading ₹1,200 a trip; one Mathadi ₹2,500 (18 Oct).
- **C154** 24 FT, 9,000 km a month at ₹50/km (was ₹51/₹52 until 20 Oct), 3 vehicles; always billed on actual km;
  unloading ₹2,400 (was ₹1,800).
- **C155** 32 FT, 7,500 km a month at ₹73/km; ran only in 1–10 Oct.
- **A156** 20 FT per trip Ranjangaon–Hyderabad, ₹52,500 a trip (₹53,000 until 20 Oct), unloading ₹1,200.
- Extra km on generated bills = km run over 3,000 per vehicle per bill, at the contract ₹/km.
- October billed in all: ₹42,42,971 (₹13,88,248 + ₹14,06,298 + ₹14,48,425).
- Until SNA / Desi farm is concluded, work only on it.

## 9. Working conventions

- Every field accepts **Excel-like formulas** (`=SUM(...)`, `=C153*1.05`, `ROUND`, `%`); references are contract
  IDs (`C153`, `C153.qty`, `.commit`, `.km`).
- Filters: city, customer, category, contract vs rate agreement, OK or not; tab 9 and tab 10 search by
  contract No (`C153` or `153`).
- **OK ✓** marks a row as checked by a person.
- The form auto-saves to disk when opened from `http://localhost:8765` (served by
  `backend/tools/price_book_server.py`); "Export form" downloads a copy to send.
