# Price book: data to review (2026-12-04)

A review of all pages (the user's saved edits as of 13:14) found these **values** to check. The form's code was cleaned up in v89
(storage units, "per box", tab numbers, reconciliation, help text); nothing below was changed: each needs your decision.

## Generated bills (tab 10): rebuild these first
- **C153 / C154 / C156 (SNA):** built before the latest rules. Click **Billed ↻** on each. That adds the 2 additional 14 FT vehicles on
  C153 (about ₹2.1 lakh a cycle), and brings extra km, unloading and trips back to the SNA vehicle bills. Your formulas stay, for example
  C154/1 `=11763-9000`. But the SNA bills give 3,153 km for C154/1 (12,153 − 9,000), so check that formula.
- **C84, C71, C4:** "Billed in Oct" left out the extras split out under the bill lines, such as inventory management (C84: ₹71,000, not
  ₹36,000) and the delivery boy (C4). **Billed ↻** refreshes it.
- **C155 (SNA 32 FT, MH48BM8185, ₹1,85,500, 1–10 Oct)** is in the rule book but has no agreement or invoice.
- **C156 unloading:** ₹1,800 a trip on /1 and /2, ₹1,200 on /3. The vehicle bills say ₹1,200. **C154:** the rates changed on
  20 Oct (unloading ₹1,800 → ₹2,400, ₹51/52 → ₹50 a km), but one rate is used for the whole month.
- **A169/1** (Pallet · Ambient, 0 pallets) = ₹0 and nothing billed in October: delete it, or enter the quantity.
- **A3** Punjab Sind: 15 trips × ₹33,333, but tab 9 has 1 line of ₹5,33,333 (= 16 × ₹33,333?) at 7,207 km and no To city.
- **C71** storage: the actual 30,533 CFT comes from tab 9 estimates (mixed temperatures / days / overage), so the 28,533 CFT
  "Additional CFT" line (₹11.98 lakh) is probably wrong.

## Agreements (tab 7)
- **Lump sums entered as unit rates:** C84 and C71 "Picking, sorting and packaging" = 1 box × ₹20,000. Inventory management:
  C84 ₹15,000, C71 ₹40,000, C108 ₹1,200, C111 ₹1,800, against a ₹35,000 card.
- **Inward / Outward** card ₹250 (pallet) vs agreed ₹6–30 (box). That gives −88% to −97.6% (C93/94, C96/97). Split into a pallet item and a box item?
- **Add-ons not under their contract:** inventory management standalone in C92, C98, C108, C111, C112, C115; inward/outward
  pairs C93/94 (next to C64), C96/97 (next to C67); C113 delivery boy should sit under C11.
- **C71 Matadi** (warehouse): ₹2,000 with committed 1 (₹2,000 a month). Should loading labour have a commitment?
- **Implausible:** C6 Suruchi ₹236.67/km × 3,000 km = ₹7.1 lakh for one 8 FT, probably several vehicles. A3 14,414 km a trip.
  Check A46 (4,300 km) and A18 (2,800 km).
- **Discounts to check:** A38 +70.95%, C67 −57.67%, C5 −53.85%, A129 −63%, A46 −39.62%, C9 +30.73%.
- **No rate:** A109 and A110 dry ice (cards ₹40 / ₹30); train A95, A140, A144, A147, A151.
- **No billing cycle:** about 30 rows, e.g. A118–A152 and A169.
- **Duplicate?** Paul and Mike A55 ("Not stated") and A57 (8 FT): same city, rate and km.
- **Vehicle "Not stated"** on A37, A40, A51, A52, A55, A58, A60, so there is no discount check.

## Reconciliation (tab 8)
- **SLAPPIN:** Bengaluru +₹1,35,000 / Delhi −₹1,31,000 off-agreement. A city mix-up?
- **Pleasure (Mumbai):** −₹5,000 off-agreement.
- **Desi farm Pune:** ₹17.7 lakh off-agreement (intra-city per trip, manpower).

## City rates (tab 12)
- **No rate at all:** 8 FT Chilled Intra Trip (7 agreements); 8 FT Chilled Month in Mumbai / Hyderabad (C4, C10).
  Also Train, Pickup, Delivery (drop), Additional drop point, Printing and stationery.
- **Extra km ₹26 on 14 FT inter-city** next to a ₹37/km rate. The cell is now hidden there; the value is still stored.
- **Tata Ace Month, Delhi:** ₹60,000 + delivery boy ₹20,000, against ₹65,000 + ₹15,000 elsewhere.
- **Capacity:** empty everywhere. Chilled / Ambient Pallet and Ambient Sq Ft have capacity rows but no rates.

## Masters (tabs 2–6)
- **Customers:** "Fideline" vs "Fidelo Farms Private Limited" (same?). Capitalisation is mixed (SEASPIRE…, SLAPPIN…, Desi farm).
- **Included km:** "10000 per month" is listed twice; "7500" is unused.
- **10 FT** has the same rates as 8 FT (₹24/km, ₹250/hour).
- **Tab 6:** "Counted in" is blank for Dry ice, Thermocol, Packaging materials, Printing and stationery, Train. Dry ice is per kg on the
  card but per unit on its agreements.
- **Train item** "station to station" vs its note "train-to-train". Pickup / Delivery have Own line unticked.
- **Spelling:** "Loading (Mathadi)" (transport) vs "Matadi (loading / unloading labour)" (warehouse): pick one.
- **Storage add-ons:** "Overage" counted in "unit-days"; "Inward / Outward" in "pallets / boxes" (two units on one rate).
