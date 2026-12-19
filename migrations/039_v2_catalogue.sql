-- 039 · Contracting v2: catalogue (docs/contracting_model_v2.md §2 Catalogue).
-- * items: one list of every billable thing, main or add-on, for T / WH / C / TR. Built from today's catalogue:
--   transport and warehouse bundles, a-la-carte agreement lines and city-rate combinations (one item per trip type × duration ×
--   vehicle type × temperature), the train consignment, and the add-ons. legacy_code keeps the old code for the agreement move.
--   Inter-city trip items are priced per KM (today's city rates for them are per km); month items are fixed monthly fees.
--   Warehouse Inward / Outward (A07 / A08) were priced per box or per pallet: they become two items each.
-- * item_addons: which add-ons go with which main item (default ones are offered on a new agreement line).
-- * rate_card: the standard (adhoc) price per item × city (× vehicle type for add-ons priced by vehicle size), dated, no overlaps.
--   Every transport / warehouse city rate is copied; included km / hours come from service_terms.
-- The old tables stay until the clean-up (§7). Nothing reads the new ones yet.

CREATE TABLE inventory.items (
    item_id serial PRIMARY KEY,
    code text NOT NULL UNIQUE,
    name text NOT NULL,
    category_code text NOT NULL REFERENCES inventory.service_categories,
    kind text NOT NULL CHECK (kind IN ('main', 'addon')),
    trip_type text CHECK (trip_type IN ('INTRA', 'INTER')),
    vehicle_type_id integer REFERENCES inventory.vehicle_types,
    temperature text CHECK (temperature IN ('TA', 'TC', 'TF')),
    duration text CHECK (duration IN ('MONTH', 'WEEK', 'DAY', 'TRIP')),
    unit text NOT NULL,
    billing_basis text NOT NULL CHECK (billing_basis IN ('fixed', 'per_unit', 'actuals')),
    hsn_sac text,
    gst_rate numeric(5,2),
    legacy_code text,
    rank integer,
    is_active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (kind = 'main' OR (trip_type IS NULL AND vehicle_type_id IS NULL))
);

CREATE TABLE inventory.item_addons (
    main_item_id integer NOT NULL REFERENCES inventory.items ON DELETE CASCADE,
    addon_item_id integer NOT NULL REFERENCES inventory.items ON DELETE CASCADE,
    is_default boolean NOT NULL DEFAULT false,
    PRIMARY KEY (main_item_id, addon_item_id)
);

CREATE TABLE inventory.rate_card (
    rate_card_id serial PRIMARY KEY,
    item_id integer NOT NULL REFERENCES inventory.items,
    city_id integer NOT NULL REFERENCES inventory.cities,
    vehicle_type_id integer REFERENCES inventory.vehicle_types,    -- add-ons priced by vehicle size (e.g. delivery boy)
    rate numeric(12,2) NOT NULL CHECK (rate >= 0),                 -- per item unit
    floor_rate numeric(12,2),                                      -- below this a quote needs approval
    included_km numeric,
    included_hours numeric,
    included_drops integer,
    extra_km_rate numeric(10,2),
    extra_hour_rate numeric(10,2),
    extra_drop_rate numeric(10,2),                                 -- 0 / empty = extra drops not charged
    from_date date NOT NULL,
    to_date date,                                                  -- empty = open-ended
    note text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (to_date IS NULL OR to_date >= from_date)
);
CREATE INDEX rate_card_item_city ON inventory.rate_card (item_id, city_id);

CREATE OR REPLACE FUNCTION inventory.rate_card_no_overlap() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM inventory.rate_card r
              WHERE r.rate_card_id <> NEW.rate_card_id AND r.item_id = NEW.item_id AND r.city_id = NEW.city_id
                AND r.vehicle_type_id IS NOT DISTINCT FROM NEW.vehicle_type_id
                AND daterange(r.from_date, r.to_date, '[]') && daterange(NEW.from_date, NEW.to_date, '[]')) THEN
    RAISE EXCEPTION 'A rate for this item and city already covers part of % – %', NEW.from_date, coalesce(NEW.to_date::text, 'open')
      USING ERRCODE = 'exclusion_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER rate_card_no_overlap BEFORE INSERT OR UPDATE ON inventory.rate_card
    FOR EACH ROW EXECUTE FUNCTION inventory.rate_card_no_overlap();

-- ---------------------------------------------------------------- transport main items
CREATE TEMP TABLE _tmain ON COMMIT DROP AS
WITH b AS (
    SELECT b.code AS legacy,
           max(coalesce(c.lookup_code, c.resource_code)) FILTER (WHERE c.component = 'service') AS service,
           max(coalesce(c.lookup_code, c.resource_code)) FILTER (WHERE c.component = 'duration') AS duration,
           max(coalesce(c.lookup_code, c.resource_code)) FILTER (WHERE c.component = 'resource') AS resource,
           max(coalesce(c.lookup_code, c.resource_code)) FILTER (WHERE c.component = 'temperature') AS temperature, 1 AS pri
      FROM inventory.transport_bundles b JOIN inventory.transport_bundle_components c USING (bundle_id) GROUP BY b.code),
all_ AS (
    SELECT * FROM b
    UNION ALL SELECT DISTINCT NULL, service, duration, resource_code, temperature, 2 FROM inventory.transport_agreement_lines
     WHERE line_type = 'a-la-carte' AND service IN ('intra', 'inter')
    UNION ALL SELECT DISTINCT NULL, service, duration, resource_code, temperature, 3 FROM inventory.transport_city_rates
     WHERE addon_code IS NULL AND service IN ('intra', 'inter'))
SELECT DISTINCT ON (service, duration, resource, temperature)
       coalesce(legacy, service || '/' || duration || '/' || resource || '/' || temperature) AS legacy, service, duration, resource, temperature
  FROM all_ ORDER BY service, duration, resource, temperature, pri;

INSERT INTO inventory.items (code, name, category_code, kind, trip_type, vehicle_type_id, temperature, duration, unit, billing_basis,
                             legacy_code, rank)
SELECT 'T-' || upper(t.service) || '-' || CASE t.duration WHEN 'P1' THEN 'M' WHEN 'P2' THEN 'W' WHEN 'P3' THEN 'D' ELSE 'T' END
           || '-' || vt.code || '-' || substr(t.temperature, 2, 1),
       vt.name || ' ' || tl.name || ' · ' || initcap(t.service) || '-city '
           || CASE t.duration WHEN 'P1' THEN 'month' WHEN 'P2' THEN 'week' WHEN 'P3' THEN 'day' ELSE 'trip' END,
       'T', 'main', upper(t.service), vt.vehicle_type_id, t.temperature,
       CASE t.duration WHEN 'P1' THEN 'MONTH' WHEN 'P2' THEN 'WEEK' WHEN 'P3' THEN 'DAY' ELSE 'TRIP' END,
       CASE WHEN t.duration = 'P1' THEN 'MONTH' WHEN t.service = 'inter' THEN 'KM' ELSE 'TRIP' END,
       CASE WHEN t.duration = 'P1' THEN 'fixed' ELSE 'per_unit' END,
       t.legacy, row_number() OVER (ORDER BY t.service DESC, t.duration, vt.rank, t.temperature)
  FROM _tmain t
  JOIN inventory.vehicle_types vt ON vt.legacy_code = t.resource
  JOIN inventory.lookups tl ON tl.kind = 'temperature' AND tl.code = t.temperature;

-- train consignment (service 'train', resource B15) — priced per box
INSERT INTO inventory.items (code, name, category_code, kind, temperature, duration, unit, billing_basis, legacy_code, rank)
VALUES ('TR-BOX-C', 'Train consignment (boxes) · Chilled', 'TR', 'main', 'TC', 'TRIP', 'BOX', 'per_unit', 'train/P4/B15/TC', 200);

-- ---------------------------------------------------------------- transport add-ons (train ones under TR)
INSERT INTO inventory.items (code, name, category_code, kind, unit, billing_basis, legacy_code, rank)
SELECT CASE WHEN a.code IN ('A11', 'A12', 'A16') THEN 'TR-' ELSE 'T-' END || a.code, a.name,
       CASE WHEN a.code IN ('A11', 'A12', 'A16') THEN 'TR' ELSE 'T' END, 'addon',
       CASE a.unit WHEN 'drops' THEN 'DROP' WHEN 'persons' THEN 'PERSON' WHEN 'km' THEN 'KM' WHEN 'hours' THEN 'HOUR'
                   WHEN 'trips' THEN 'TRIP' WHEN 'pickups' THEN 'PICKUP' WHEN 'consignments' THEN 'CONSIGNMENT' ELSE 'ACTUALS' END,
       CASE WHEN a.pricing_type = 'market' THEN 'actuals' ELSE 'per_unit' END, a.code,
       300 + row_number() OVER (ORDER BY a.code)
  FROM inventory.transport_addons a;

-- ---------------------------------------------------------------- warehouse main items
CREATE TEMP TABLE _wmain ON COMMIT DROP AS
WITH b AS (
    SELECT b.code AS legacy,
           max(coalesce(c.lookup_code, c.resource_code)) FILTER (WHERE c.component = 'duration') AS duration,
           max(coalesce(c.lookup_code, c.resource_code)) FILTER (WHERE c.component = 'resource') AS resource,
           max(coalesce(c.lookup_code, c.resource_code)) FILTER (WHERE c.component = 'temperature') AS temperature, 1 AS pri
      FROM inventory.warehouse_bundles b JOIN inventory.warehouse_bundle_components c USING (bundle_id) GROUP BY b.code),
all_ AS (
    SELECT * FROM b
    UNION ALL SELECT DISTINCT NULL, duration, resource_code, temperature, 2 FROM inventory.warehouse_agreement_lines WHERE line_type = 'a-la-carte'
    UNION ALL SELECT DISTINCT NULL, duration, resource_code, temperature, 3 FROM inventory.warehouse_city_rates WHERE addon_code IS NULL)
SELECT DISTINCT ON (duration, resource, temperature)
       coalesce(legacy, duration || '/' || resource || '/' || temperature) AS legacy, duration, resource, temperature
  FROM all_ ORDER BY duration, resource, temperature, pri;

INSERT INTO inventory.items (code, name, category_code, kind, temperature, duration, unit, billing_basis, legacy_code, rank)
SELECT 'WH-' || u.unit || '-' || CASE w.duration WHEN 'P1' THEN 'M' WHEN 'P2' THEN 'W' WHEN 'P3' THEN 'D' ELSE 'T' END
           || '-' || substr(w.temperature, 2, 1),
       r.name || ' · ' || tl.name || ' · ' || CASE w.duration WHEN 'P1' THEN 'Month' WHEN 'P2' THEN 'Week' WHEN 'P3' THEN 'Day' ELSE 'Trip' END,
       'WH', 'main', w.temperature,
       CASE w.duration WHEN 'P1' THEN 'MONTH' WHEN 'P2' THEN 'WEEK' WHEN 'P3' THEN 'DAY' ELSE 'TRIP' END,
       u.unit, CASE WHEN w.duration = 'P1' THEN 'fixed' ELSE 'per_unit' END, w.legacy,
       100 + row_number() OVER (ORDER BY r.rank, w.temperature)
  FROM _wmain w
  JOIN inventory.warehouse_resources r ON r.code = w.resource
  JOIN (VALUES ('B08', 'CFT'), ('B09', 'SQFT'), ('B10', 'PALLET')) u (resource, unit) ON u.resource = w.resource
  JOIN inventory.lookups tl ON tl.kind = 'temperature' AND tl.code = w.temperature;

-- ---------------------------------------------------------------- warehouse add-ons (Inward / Outward split per pallet and per box)
INSERT INTO inventory.items (code, name, category_code, kind, unit, billing_basis, legacy_code, rank)
SELECT 'WH-' || a.code || coalesce('-' || s.unit, ''), a.name || coalesce(' · per ' || lower(s.unit), ''), 'WH', 'addon',
       coalesce(s.unit, CASE a.unit WHEN 'unit-days' THEN 'UNIT_DAY' WHEN 'boxes' THEN 'BOX' WHEN 'months' THEN 'MONTH' ELSE 'ACTUALS' END),
       CASE WHEN a.pricing_type = 'market' THEN 'actuals' ELSE 'per_unit' END, a.code,
       400 + row_number() OVER (ORDER BY a.code, s.unit DESC)
  FROM inventory.warehouse_addons a
  LEFT JOIN (VALUES ('A07', 'PALLET'), ('A07', 'BOX'), ('A08', 'PALLET'), ('A08', 'BOX')) s (code, unit) ON s.code = a.code;

-- ---------------------------------------------------------------- add-ons allowed per main item
-- same category; pre-booked extra km / hours (A14 / A15) only with month items; drop, extra km, extra hours offered by default
INSERT INTO inventory.item_addons (main_item_id, addon_item_id, is_default)
SELECT m.item_id, a.item_id, m.category_code = 'T' AND a.legacy_code IN ('A01', 'A04', 'A05')
  FROM inventory.items m JOIN inventory.items a ON a.kind = 'addon' AND a.category_code = m.category_code
 WHERE m.kind = 'main' AND NOT (m.category_code = 'T' AND a.legacy_code IN ('A14', 'A15') AND m.duration <> 'MONTH');

-- ---------------------------------------------------------------- rate card from today's city rates
INSERT INTO inventory.rate_card (item_id, city_id, rate, included_km, included_hours, extra_km_rate, extra_hour_rate, from_date, to_date, note)
SELECT i.item_id, r.city_id, r.amount, km.value, hr.value, r.extra_km_rate, r.extra_hour_rate, r.from_date, r.to_date,
       concat_ws(' · ', r.note, 'was ' || r.unit)
  FROM inventory.transport_city_rates r
  JOIN inventory.vehicle_types vt ON vt.legacy_code = r.resource_code
  JOIN inventory.items i ON i.category_code = 'T' AND i.kind = 'main' AND i.trip_type = upper(r.service) AND i.vehicle_type_id = vt.vehicle_type_id
       AND i.temperature = r.temperature AND i.duration = CASE r.duration WHEN 'P1' THEN 'MONTH' WHEN 'P2' THEN 'WEEK' WHEN 'P3' THEN 'DAY' ELSE 'TRIP' END
  LEFT JOIN inventory.service_terms st ON st.service = r.service AND st.duration = r.duration AND st.is_active
  LEFT JOIN inventory.price_lookups km ON km.kind = 'included_km' AND km.code = st.incl_km
  LEFT JOIN inventory.price_lookups hr ON hr.kind = 'included_hours' AND hr.code = st.incl_hours
 WHERE r.addon_code IS NULL;

INSERT INTO inventory.rate_card (item_id, city_id, vehicle_type_id, rate, from_date, to_date, note)
SELECT i.item_id, r.city_id, vt.vehicle_type_id, r.amount, r.from_date, r.to_date,
       concat_ws(' · ', r.note, 'was ' || r.unit || CASE WHEN r.temperature IS NOT NULL THEN ' (' || r.temperature || ')' ELSE '' END)
  FROM inventory.transport_city_rates r
  JOIN inventory.items i ON i.legacy_code = r.addon_code AND i.kind = 'addon' AND i.category_code IN ('T', 'TR')
  LEFT JOIN inventory.vehicle_types vt ON vt.legacy_code = r.resource_code
 WHERE r.addon_code IS NOT NULL;

INSERT INTO inventory.rate_card (item_id, city_id, rate, from_date, to_date, note)
SELECT i.item_id, r.city_id, r.amount, r.from_date, r.to_date, concat_ws(' · ', r.note, 'was ' || r.unit)
  FROM inventory.warehouse_city_rates r
  JOIN (VALUES ('B08', 'CFT'), ('B09', 'SQFT'), ('B10', 'PALLET')) u (resource, unit) ON u.resource = r.resource_code
  JOIN inventory.items i ON i.category_code = 'WH' AND i.kind = 'main' AND i.unit = u.unit AND i.temperature = r.temperature
       AND i.duration = CASE r.duration WHEN 'P1' THEN 'MONTH' WHEN 'P2' THEN 'WEEK' WHEN 'P3' THEN 'DAY' ELSE 'TRIP' END
 WHERE r.addon_code IS NULL;

INSERT INTO inventory.rate_card (item_id, city_id, rate, from_date, to_date, note)
SELECT i.item_id, r.city_id, r.amount, r.from_date, r.to_date, concat_ws(' · ', r.note, 'was ' || r.unit)
  FROM inventory.warehouse_city_rates r
  JOIN inventory.items i ON i.category_code = 'WH' AND i.kind = 'addon' AND i.legacy_code = r.addon_code
       AND (i.unit NOT IN ('PALLET', 'BOX') OR i.unit = CASE WHEN r.unit ILIKE '%box%' THEN 'BOX' ELSE 'PALLET' END)
 WHERE r.addon_code IS NOT NULL;

-- every old city rate must have landed exactly once
DO $$ DECLARE old_n int; new_n int; BEGIN
  SELECT (SELECT count(*) FROM inventory.transport_city_rates) + (SELECT count(*) FROM inventory.warehouse_city_rates) INTO old_n;
  SELECT count(*) FROM inventory.rate_card INTO new_n;
  IF old_n <> new_n THEN RAISE EXCEPTION 'rate card has % rows, old city rates %', new_n, old_n; END IF;
END $$;

-- ---------------------------------------------------------------- AiCoLo's read-only login
DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cologic_assistant_ro') THEN
    GRANT SELECT ON inventory.items, inventory.item_addons, inventory.rate_card TO cologic_assistant_ro;
  END IF;
END $$;
