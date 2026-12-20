-- 042 · Contracting v2: agreements (docs/contracting_model_v2.md §2 Agreements).
-- * agreements: header (side sell / buy, party, category T or WH, warehouse, dates, billing cycle, status). Train lines sit on
--   transport (T) agreements. Header codes kept (TH### / ST###).
-- * agreement_lines: one item per line; line_no stable for life (numbers carried over); code C### (contract: min_qty set) /
--   A### (rate agreement: no min_qty), generated. A line with a route (route_km) is priced per trip for that route (decided
--   2026-12-20); extra km beyond the route at the price row's extra-km rate.
-- * agreement_line_prices: the line's price history (no line versions). A price change from a date = a new row; the line id stays.
--   Monthly fee of a contract line = min_qty × unit_rate. overage_rate empty = unit_rate. unit_rate empty = at actuals / as quoted.
-- Carried over from transport_ / warehouse_agreements (+ lines): every line number becomes one line, its versions become price
-- rows (decided 2026-12-20). Dedicated vehicles (vehicles.agreement_line_id) and colo_trips.agreement_line_id now point at v2 lines.
-- The v1 tables stay (frozen) until the clean-up; Trip Board pricing still reads them until quotes move to v2.

CREATE TABLE inventory.agreements (
    agreement_id serial PRIMARY KEY,
    code text NOT NULL UNIQUE,
    side text NOT NULL DEFAULT 'sell' CHECK (side IN ('sell', 'buy')),
    party_id integer NOT NULL REFERENCES inventory.parties,
    category_code text NOT NULL REFERENCES inventory.service_categories CHECK (category_code IN ('T', 'WH')),
    warehouse_id integer REFERENCES inventory.warehouses,
    city_id integer REFERENCES inventory.cities,
    start_date date NOT NULL,
    end_date date,
    billing_cycle text NOT NULL DEFAULT 'monthly' CHECK (billing_cycle IN ('monthly', '10-day')),
    payment_terms_days integer,
    status text NOT NULL DEFAULT 'active' CHECK (status IN ('draft', 'active', 'closed')),
    note text,
    legacy_model text,                 -- transport / warehouse (v1 table it came from)
    legacy_agreement_id integer,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (end_date IS NULL OR end_date >= start_date)
);
CREATE INDEX agreements_party ON inventory.agreements (party_id);

CREATE SEQUENCE inventory.agreement_line_no_seq;
CREATE TABLE inventory.agreement_lines (
    line_id serial PRIMARY KEY,
    agreement_id integer NOT NULL REFERENCES inventory.agreements ON DELETE CASCADE,
    line_no integer NOT NULL UNIQUE DEFAULT nextval('inventory.agreement_line_no_seq'),
    item_id integer NOT NULL REFERENCES inventory.items,
    parent_line_id integer REFERENCES inventory.agreement_lines ON DELETE CASCADE,
    min_qty numeric,                   -- empty = rate agreement
    code text GENERATED ALWAYS AS ((CASE WHEN min_qty IS NULL THEN 'A' ELSE 'C' END) || lpad(line_no::text, 3, '0')) STORED,
    route_from text,                   -- a line priced per trip on a route
    route_to text,
    route_km numeric,
    included_km numeric,
    included_hours numeric,
    included_drops integer,
    from_date date,                    -- empty = the header's dates
    to_date date,
    note text,
    is_active boolean NOT NULL DEFAULT true,
    legacy_line_ids integer[],
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (min_qty IS NULL OR min_qty > 0),
    CHECK (to_date IS NULL OR from_date IS NULL OR to_date >= from_date)
);
ALTER SEQUENCE inventory.agreement_line_no_seq OWNED BY inventory.agreement_lines.line_no;
CREATE INDEX agreement_lines_agreement ON inventory.agreement_lines (agreement_id);

CREATE TABLE inventory.agreement_line_prices (
    price_id serial PRIMARY KEY,
    line_id integer NOT NULL REFERENCES inventory.agreement_lines ON DELETE CASCADE,
    from_date date NOT NULL,
    to_date date,
    unit_rate numeric(12,2) CHECK (unit_rate >= 0),
    overage_rate numeric(12,2) CHECK (overage_rate >= 0),
    extra_km_rate numeric(10,2),
    extra_hour_rate numeric(10,2),
    extra_drop_rate numeric(10,2),
    note text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (to_date IS NULL OR to_date >= from_date)
);
CREATE INDEX agreement_line_prices_line ON inventory.agreement_line_prices (line_id, from_date);

CREATE OR REPLACE FUNCTION inventory.agreement_line_prices_no_overlap() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM inventory.agreement_line_prices p
              WHERE p.price_id <> NEW.price_id AND p.line_id = NEW.line_id
                AND daterange(p.from_date, p.to_date, '[]') && daterange(NEW.from_date, NEW.to_date, '[]')) THEN
    RAISE EXCEPTION 'A price for this line already covers part of % – %', NEW.from_date, coalesce(NEW.to_date::text, 'open')
      USING ERRCODE = 'exclusion_violation';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER agreement_line_prices_no_overlap BEFORE INSERT OR UPDATE ON inventory.agreement_line_prices
    FOR EACH ROW EXECUTE FUNCTION inventory.agreement_line_prices_no_overlap();

-- ---------------------------------------------------------------- headers
INSERT INTO inventory.agreements (code, party_id, category_code, warehouse_id, city_id, start_date, end_date, billing_cycle,
                                  payment_terms_days, status, note, legacy_model, legacy_agreement_id)
SELECT a.code, a.brand_id, m.cat, a.warehouse_id, w.warehouse_parent_city_id, a.start_date, a.end_date,
       CASE WHEN EXISTS (SELECT 1 FROM inventory.transport_agreement_lines l WHERE m.model = 'transport' AND l.agreement_id = a.agreement_id
                           AND l.billing_cycle = 'Every 10 days')
              OR EXISTS (SELECT 1 FROM inventory.warehouse_agreement_lines l WHERE m.model = 'warehouse' AND l.agreement_id = a.agreement_id
                           AND l.billing_cycle = 'Every 10 days') THEN '10-day' ELSE 'monthly' END,
       CASE WHEN a.payment_terms ~ '^\s*[0-9]+' THEN substring(a.payment_terms FROM '[0-9]+')::int END,
       CASE WHEN a.is_active THEN 'active' ELSE 'closed' END,
       concat_ws(' · ', CASE WHEN a.payment_terms !~ '^\s*[0-9]+' THEN nullif(a.payment_terms, '') END,
                 CASE WHEN a.penalty IS NOT NULL THEN 'penalty ' || a.penalty::text END),
       m.model, a.agreement_id
  FROM (SELECT 'transport' AS model, 'T' AS cat, agreement_id, code, brand_id, warehouse_id, start_date, end_date, payment_terms::text,
               penalty, is_active FROM inventory.transport_agreements
        UNION ALL
        SELECT 'warehouse', 'WH', agreement_id, code, brand_id, warehouse_id, start_date, end_date, payment_terms::text,
               penalty, is_active FROM inventory.warehouse_agreements) a
  JOIN (VALUES ('transport', 'T'), ('warehouse', 'WH')) m(model, cat) ON m.model = a.model
  LEFT JOIN inventory.warehouses w ON w.warehouse_id = a.warehouse_id;

-- ---------------------------------------------------------------- old lines, each with its v2 item
CREATE TEMP TABLE _old ON COMMIT DROP AS
SELECT 'transport' AS model, l.line_id, l.agreement_id, l.line_no, l.kind, l.line_type, l.parent_line_id, l.commit_qty, l.rate,
       l.trip_km, l.from_city, l.to_city, l.incl_km, l.incl_hours, l.note, l.is_active, l.from_date, l.to_date,
       CASE WHEN l.line_type = 'bundle' THEN l.bundle_code
            WHEN l.line_type = 'a-la-carte' THEN l.service || '/' || l.duration || '/' || l.resource_code || '/' || l.temperature END AS legacy,
       l.addon_code, NULL::text AS per
  FROM inventory.transport_agreement_lines l
UNION ALL
SELECT 'warehouse', l.line_id, l.agreement_id, l.line_no, l.kind, l.line_type, l.parent_line_id, l.commit_qty, l.rate,
       NULL, NULL, NULL, NULL, NULL, l.note, l.is_active, l.from_date, l.to_date,
       CASE WHEN l.line_type = 'bundle' THEN l.bundle_code
            WHEN l.line_type = 'a-la-carte' THEN l.duration || '/' || l.resource_code || '/' || l.temperature END,
       l.addon_code, l.per
  FROM inventory.warehouse_agreement_lines l;

ALTER TABLE _old ADD COLUMN item_id integer;
UPDATE _old o SET item_id = (
    SELECT i.item_id FROM inventory.items i
     WHERE CASE WHEN o.addon_code IS NOT NULL
                THEN i.kind = 'addon' AND i.legacy_code = o.addon_code
                     AND i.category_code = ANY (CASE o.model WHEN 'transport' THEN ARRAY['T', 'TR'] ELSE ARRAY['WH'] END)
                ELSE i.kind = 'main' AND i.legacy_code = o.legacy END
     ORDER BY (i.unit = upper(coalesce(o.per, 'PALLET'))) DESC, i.item_id LIMIT 1);   -- WH A07 / A08: per pallet unless per box

DO $$
DECLARE missing text;
BEGIN
  SELECT string_agg(DISTINCT model || ' line ' || line_no || ' (' || coalesce(legacy, addon_code) || ')', ', ') INTO missing
    FROM _old WHERE item_id IS NULL;
  IF missing IS NOT NULL THEN RAISE EXCEPTION 'No v2 item for: %', missing; END IF;
END $$;

-- one v2 line per line number: fields from the latest version
INSERT INTO inventory.agreement_lines (agreement_id, line_no, item_id, min_qty, route_from, route_to, route_km, included_km,
                                       included_hours, note, is_active, legacy_line_ids)
SELECT DISTINCT ON (o.model, o.line_no)
       a.agreement_id, o.line_no, o.item_id, CASE WHEN o.kind = 'contract' THEN o.commit_qty END,
       o.from_city, o.to_city, o.trip_km,
       (SELECT value FROM inventory.price_lookups WHERE kind = 'included_km' AND code = o.incl_km),
       (SELECT value FROM inventory.price_lookups WHERE kind = 'included_hours' AND code = o.incl_hours),
       o.note, o.is_active,
       (SELECT array_agg(x.line_id ORDER BY x.line_id) FROM _old x WHERE x.model = o.model AND x.line_no = o.line_no)
  FROM _old o
  JOIN inventory.agreements a ON a.legacy_model = o.model AND a.legacy_agreement_id = o.agreement_id
 ORDER BY o.model, o.line_no, coalesce(o.from_date, '0001-01-01') DESC, o.line_id DESC;

-- add-ons under their main line
UPDATE inventory.agreement_lines c SET parent_line_id = p.line_id
  FROM _old o JOIN _old po ON po.model = o.model AND po.line_id = o.parent_line_id
  JOIN inventory.agreement_lines p ON po.line_id = ANY (p.legacy_line_ids)
 WHERE o.line_id = ANY (c.legacy_line_ids) AND o.parent_line_id IS NOT NULL
   AND o.model = (SELECT legacy_model FROM inventory.agreements WHERE agreement_id = c.agreement_id);

-- versions -> price rows (an open first version starts on the header's start date)
INSERT INTO inventory.agreement_line_prices (line_id, from_date, to_date, unit_rate, note)
SELECT n.line_id, coalesce(o.from_date, a.start_date), o.to_date, o.rate,
       CASE WHEN o.to_date IS NOT NULL AND (o.incl_km IS DISTINCT FROM latest.incl_km OR o.commit_qty IS DISTINCT FROM latest.commit_qty)
            THEN concat_ws(' · ', 'until then', CASE WHEN o.commit_qty IS DISTINCT FROM latest.commit_qty THEN 'min qty ' || o.commit_qty END,
                           CASE WHEN o.incl_km IS DISTINCT FROM latest.incl_km
                                THEN coalesce((SELECT name FROM inventory.price_lookups WHERE kind = 'included_km' AND code = o.incl_km), 'no')
                                     || ' km included' END) END
  FROM _old o
  JOIN inventory.agreement_lines n ON o.line_id = ANY (n.legacy_line_ids)
  JOIN inventory.agreements a ON a.agreement_id = n.agreement_id AND a.legacy_model = o.model
  CROSS JOIN LATERAL (SELECT x.incl_km, x.commit_qty FROM _old x WHERE x.model = o.model AND x.line_no = o.line_no
                       ORDER BY coalesce(x.from_date, '0001-01-01') DESC, x.line_id DESC LIMIT 1) latest;

-- dedicated vehicles and Trip Board trips point at the v2 line
DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT conname, conrelid::regclass AS tbl FROM pg_constraint
            WHERE contype = 'f' AND confrelid = 'inventory.transport_agreement_lines'::regclass
              AND conrelid IN ('inventory.vehicles'::regclass, 'inventory.colo_trips'::regclass) LOOP
    EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I', r.tbl, r.conname);
  END LOOP;
END $$;
UPDATE inventory.vehicles v SET agreement_line_id = n.line_id
  FROM inventory.agreement_lines n JOIN inventory.agreements a ON a.agreement_id = n.agreement_id AND a.legacy_model = 'transport'
 WHERE v.agreement_line_id = ANY (n.legacy_line_ids);
UPDATE inventory.colo_trips t SET agreement_line_id = n.line_id
  FROM inventory.agreement_lines n JOIN inventory.agreements a ON a.agreement_id = n.agreement_id AND a.legacy_model = 'transport'
 WHERE t.agreement_line_id = ANY (n.legacy_line_ids);
ALTER TABLE inventory.vehicles ADD CONSTRAINT vehicles_agreement_line_fk FOREIGN KEY (agreement_line_id)
    REFERENCES inventory.agreement_lines ON DELETE SET NULL;
ALTER TABLE inventory.colo_trips ADD CONSTRAINT colo_trips_agreement_line_fk FOREIGN KEY (agreement_line_id)
    REFERENCES inventory.agreement_lines ON DELETE SET NULL;

SELECT setval('inventory.agreement_line_no_seq', (SELECT max(line_no) FROM inventory.agreement_lines));

-- checks: every old line number carried, every version priced
DO $$
DECLARE n_old int; n_new int; v_old int; v_new int;
BEGIN
  SELECT count(DISTINCT (model, line_no)), count(*) INTO n_old, v_old FROM _old;
  SELECT count(*) INTO n_new FROM inventory.agreement_lines;
  SELECT count(*) INTO v_new FROM inventory.agreement_line_prices;
  IF n_old <> n_new OR v_old <> v_new THEN
    RAISE EXCEPTION 'carry-over mismatch: % line numbers -> % lines, % versions -> % prices', n_old, n_new, v_old, v_new;
  END IF;
  IF EXISTS (SELECT 1 FROM inventory.vehicles WHERE agreement_line_id IS NOT NULL
              AND agreement_line_id NOT IN (SELECT line_id FROM inventory.agreement_lines)) THEN
    RAISE EXCEPTION 'a dedicated vehicle lost its line';
  END IF;
END $$;

GRANT SELECT ON inventory.agreements, inventory.agreement_lines, inventory.agreement_line_prices TO cologic_assistant_ro;
