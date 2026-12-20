-- 000 baseline (2026-12-20, after the contracting v2 clean-up, migration 048): the whole `inventory` schema of the local
-- database cologictest as one file, plus the rows of the code tables (status_codes, status_text_map, lookups, service_categories, vehicle_types, location_types, colo_roles, settings).
-- Live's tables come with their local-only columns; their rows come from live (Catch-up / Replay). Migrations 001-048 that
-- built it are in migrations/archive/. New changes: 049_... on top of this file.

--
-- PostgreSQL database dump
--

-- Dumped from database version 17.5
-- Dumped by pg_dump version 17.5

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: inventory; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA inventory;


--
-- Name: agreement_line_prices_no_overlap(); Type: FUNCTION; Schema: inventory; Owner: -
--

CREATE FUNCTION inventory.agreement_line_prices_no_overlap() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
  IF EXISTS (SELECT 1 FROM inventory.agreement_line_prices p
              WHERE p.price_id <> NEW.price_id AND p.line_id = NEW.line_id
                AND daterange(p.from_date, p.to_date, '[]') && daterange(NEW.from_date, NEW.to_date, '[]')) THEN
    RAISE EXCEPTION 'A price for this line already covers part of % – %', NEW.from_date, coalesce(NEW.to_date::text, 'open')
      USING ERRCODE = 'exclusion_violation';
  END IF;
  RETURN NEW;
END $$;


--
-- Name: parties_state_code(); Type: FUNCTION; Schema: inventory; Owner: -
--

CREATE FUNCTION inventory.parties_state_code() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
  IF NEW.gstin ~ '^[0-9]{2}' THEN
    NEW.state_code := left(NEW.gstin, 2);
  END IF;
  RETURN NEW;
END $$;


--
-- Name: rate_card_no_overlap(); Type: FUNCTION; Schema: inventory; Owner: -
--

CREATE FUNCTION inventory.rate_card_no_overlap() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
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


--
-- Name: vendors_view_write(); Type: FUNCTION; Schema: inventory; Owner: -
--

CREATE FUNCTION inventory.vendors_view_write() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
DECLARE pid integer;
BEGIN
  IF TG_OP = 'DELETE' THEN
    DELETE FROM inventory.parties WHERE party_id = OLD.vendor_id AND party_type = 'vendor';
    RETURN OLD;
  END IF;
  IF TG_OP = 'INSERT' THEN
    PERFORM pg_advisory_xact_lock(hashtext('inventory.parties.vendor_id'));
    pid := COALESCE(NEW.vendor_id, (SELECT GREATEST(100000, COALESCE(MAX(party_id), 100000)) + 1
                                      FROM inventory.parties WHERE party_id > 100000));
    INSERT INTO inventory.parties (party_id, party_type, code, name, vendor_kind, gst_registered, gstin, pan, contact_name, phone,
                                   city_id, active, state_code)
    VALUES (pid, 'vendor', NEW.vendor_code, NEW.name, COALESCE(NEW.kind, 'transporter'), COALESCE(NEW.registered, true), NEW.gstin,
            NEW.pan, NEW.contact_name, NEW.phone, NEW.city_id, COALESCE(NEW.active, true),
            CASE WHEN NEW.gstin ~ '^[0-9]{2}' THEN left(NEW.gstin, 2) END);
  ELSE
    pid := OLD.vendor_id;
    UPDATE inventory.parties
       SET code = NEW.vendor_code, name = NEW.name, vendor_kind = NEW.kind, gst_registered = NEW.registered, gstin = NEW.gstin,
           pan = NEW.pan, contact_name = NEW.contact_name, phone = NEW.phone, city_id = NEW.city_id, active = NEW.active,
           state_code = CASE WHEN NEW.gstin ~ '^[0-9]{2}' THEN left(NEW.gstin, 2) ELSE state_code END, updated_at = now()
     WHERE party_id = pid;
  END IF;
  IF NEW.gps_portal IS NOT NULL OR NEW.gps_login IS NOT NULL OR NEW.gps_password_enc IS NOT NULL
     OR EXISTS (SELECT 1 FROM inventory.vendor_gps_accounts WHERE party_id = pid) THEN
    INSERT INTO inventory.vendor_gps_accounts (party_id, gps_portal, gps_login, gps_password_enc)
    VALUES (pid, NEW.gps_portal, NEW.gps_login, NEW.gps_password_enc)
    ON CONFLICT (party_id) DO UPDATE SET gps_portal = EXCLUDED.gps_portal, gps_login = EXCLUDED.gps_login,
                                         gps_password_enc = EXCLUDED.gps_password_enc, updated_at = now();
  END IF;
  NEW.vendor_id := pid;
  RETURN NEW;
END $$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: parties; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.parties (
    party_id integer NOT NULL,
    name text,
    address text,
    gstno text,
    contactno integer,
    billing_method text,
    billing_rate numeric(10,0) DEFAULT NULL::numeric,
    legal_entity text,
    fssai_no text,
    active boolean DEFAULT true,
    code text,
    gstin text,
    billing_accounts text[],
    colo_created boolean DEFAULT false NOT NULL,
    party_type text DEFAULT 'customer'::text NOT NULL,
    pan text,
    state_code text,
    city_id integer,
    contact_name text,
    phone text,
    payment_terms_days integer,
    credit_limit numeric(14,2),
    tds_rate numeric(5,2),
    vendor_kind text,
    gst_registered boolean,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    import_note text,
    CONSTRAINT parties_party_type_check CHECK ((party_type = ANY (ARRAY['customer'::text, 'vendor'::text, 'both'::text]))),
    CONSTRAINT parties_vendor_kind_check CHECK ((vendor_kind = ANY (ARRAY['own'::text, 'transporter'::text, 'individual'::text])))
);


--
-- Name: TABLE parties; Type: COMMENT; Schema: inventory; Owner: -
--

COMMENT ON TABLE inventory.parties IS 'v2: customers (brands, party_id = live brand_id) and vendors (party_id >= 100000)';


--
-- Name: COLUMN parties.gstno; Type: COMMENT; Schema: inventory; Owner: -
--

COMMENT ON COLUMN inventory.parties.gstno IS 'Live''s GSTIN text (old); use gstin';


--
-- Name: COLUMN parties.code; Type: COMMENT; Schema: inventory; Owner: -
--

COMMENT ON COLUMN inventory.parties.code IS 'BR## customers, V### vendors';


--
-- Name: products; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.products (
    product_id integer NOT NULL,
    brand_id integer,
    product_name text,
    gst_percentage text,
    brand_master_link text,
    product_category text,
    mrp text,
    sku_id text,
    sku_name text,
    hsn_code text
);


--
-- Name: agreement_lines; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.agreement_lines (
    line_id integer NOT NULL,
    agreement_id integer NOT NULL,
    line_no integer NOT NULL,
    item_id integer NOT NULL,
    parent_line_id integer,
    min_qty numeric,
    code text GENERATED ALWAYS AS ((
CASE
    WHEN (min_qty IS NULL) THEN 'A'::text
    ELSE 'C'::text
END || lpad((line_no)::text, 3, '0'::text))) STORED,
    route_from text,
    route_to text,
    route_km numeric,
    included_km numeric,
    included_hours numeric,
    included_drops integer,
    from_date date,
    to_date date,
    note text,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    vehicleid character varying,
    CONSTRAINT agreement_lines_check CHECK (((to_date IS NULL) OR (from_date IS NULL) OR (to_date >= from_date))),
    CONSTRAINT agreement_lines_min_qty_check CHECK (((min_qty IS NULL) OR (min_qty > (0)::numeric)))
);


--
-- Name: COLUMN agreement_lines.vehicleid; Type: COMMENT; Schema: inventory; Owner: -
--

COMMENT ON COLUMN inventory.agreement_lines.vehicleid IS 'buy side: the vehicle ID this line hires (a monthly hire covers its trips)';


--
-- Name: agreement_line_no_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.agreement_line_no_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: agreement_line_no_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.agreement_line_no_seq OWNED BY inventory.agreement_lines.line_no;


--
-- Name: agreement_line_prices; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.agreement_line_prices (
    price_id integer NOT NULL,
    line_id integer NOT NULL,
    from_date date NOT NULL,
    to_date date,
    unit_rate numeric(12,2),
    overage_rate numeric(12,2),
    extra_km_rate numeric(10,2),
    extra_hour_rate numeric(10,2),
    extra_drop_rate numeric(10,2),
    note text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT agreement_line_prices_check CHECK (((to_date IS NULL) OR (to_date >= from_date))),
    CONSTRAINT agreement_line_prices_overage_rate_check CHECK ((overage_rate >= (0)::numeric)),
    CONSTRAINT agreement_line_prices_unit_rate_check CHECK ((unit_rate >= (0)::numeric))
);


--
-- Name: agreement_line_prices_price_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.agreement_line_prices_price_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: agreement_line_prices_price_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.agreement_line_prices_price_id_seq OWNED BY inventory.agreement_line_prices.price_id;


--
-- Name: agreement_lines_line_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.agreement_lines_line_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: agreement_lines_line_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.agreement_lines_line_id_seq OWNED BY inventory.agreement_lines.line_id;


--
-- Name: agreements; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.agreements (
    agreement_id integer NOT NULL,
    code text NOT NULL,
    side text DEFAULT 'sell'::text NOT NULL,
    party_id integer NOT NULL,
    category_code text NOT NULL,
    warehouse_id integer,
    city_id integer,
    start_date date NOT NULL,
    end_date date,
    billing_cycle text DEFAULT 'monthly'::text NOT NULL,
    payment_terms_days integer,
    status text DEFAULT 'active'::text NOT NULL,
    note text,
    legacy_model text,
    legacy_agreement_id integer,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT agreements_billing_cycle_check CHECK ((billing_cycle = ANY (ARRAY['monthly'::text, '10-day'::text]))),
    CONSTRAINT agreements_category_code_check CHECK ((category_code = ANY (ARRAY['T'::text, 'WH'::text]))),
    CONSTRAINT agreements_check CHECK (((end_date IS NULL) OR (end_date >= start_date))),
    CONSTRAINT agreements_side_check CHECK ((side = ANY (ARRAY['sell'::text, 'buy'::text]))),
    CONSTRAINT agreements_status_check CHECK ((status = ANY (ARRAY['draft'::text, 'active'::text, 'closed'::text])))
);


--
-- Name: agreements_agreement_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.agreements_agreement_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: agreements_agreement_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.agreements_agreement_id_seq OWNED BY inventory.agreements.agreement_id;


--
-- Name: appusers; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.appusers (
    user_id integer NOT NULL,
    email character varying(255) NOT NULL,
    name character varying(255) NOT NULL,
    role character varying(50) NOT NULL,
    city character varying(100),
    city_id integer,
    warehouse_id integer,
    phone character varying(20),
    photo_url text,
    is_active boolean DEFAULT true,
    last_login timestamp with time zone,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    created_by integer,
    updated_by integer,
    firebase_uid character varying(255),
    auth_provider character varying(50) DEFAULT 'firebase'::character varying,
    CONSTRAINT appusers_role_check CHECK (((role)::text = ANY ((ARRAY['admin'::character varying, 'warehouse_manager'::character varying, 'driver'::character varying, 'salesman'::character varying])::text[])))
);


--
-- Name: appusers_user_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.appusers_user_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: appusers_user_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.appusers_user_id_seq OWNED BY inventory.appusers.user_id;


--
-- Name: secondaryorders; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.secondaryorders (
    order_no integer NOT NULL,
    order_brand integer,
    booking_date timestamp without time zone,
    store_id integer,
    delivery_reqd_date date,
    order_qty integer,
    order_city text,
    order_locality text,
    trip_number text,
    trip_assigned integer,
    invoice_date date,
    invoice_id character varying(45) DEFAULT NULL::character varying,
    invoice_amount numeric(10,0) DEFAULT NULL::numeric,
    cologic_charges numeric(10,0) DEFAULT NULL::numeric,
    order_status character varying(45) DEFAULT NULL::character varying,
    order_city_id integer,
    order_number text,
    vehicle_id text,
    origin_warehouse_id integer,
    delivered_time timestamp without time zone,
    status_id smallint
);


--
-- Name: COLUMN secondaryorders.delivered_time; Type: COMMENT; Schema: inventory; Owner: -
--

COMMENT ON COLUMN inventory.secondaryorders.delivered_time IS 'Timestamp when order was delivered by driver (mobile app)';


--
-- Name: stores; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.stores (
    store_id integer NOT NULL,
    store_name text,
    store_locality text,
    address text,
    city_id integer,
    brand_master text,
    locality_1 text,
    salesman_name text,
    status text,
    warehouse_master text,
    latitude numeric(12,8),
    longitude numeric(12,8),
    google_place_id character varying(255),
    location_type_id smallint DEFAULT 3 NOT NULL,
    warehouse_id integer,
    brand_id integer,
    pincode text,
    contact_name text,
    contact_phone text,
    active boolean DEFAULT true NOT NULL,
    colo_created boolean DEFAULT false NOT NULL,
    last_used timestamp with time zone,
    import_note text
);


--
-- Name: COLUMN stores.google_place_id; Type: COMMENT; Schema: inventory; Owner: -
--

COMMENT ON COLUMN inventory.stores.google_place_id IS 'Google Place ID - unique identifier for the location from Google Places API';


--
-- Name: COLUMN stores.location_type_id; Type: COMMENT; Schema: inventory; Owner: -
--

COMMENT ON COLUMN inventory.stores.location_type_id IS 'Locations (027): 1 Cologic warehouse, 2 customer warehouse, 3 store, 4 other address';


--
-- Name: trips; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.trips (
    trip_id integer NOT NULL,
    trip_date timestamp without time zone,
    trip_city text,
    trip_type text,
    trip_vehicle_id character varying(255) DEFAULT NULL::character varying,
    assigned_driver bigint,
    trip_status text DEFAULT 'planned'::text,
    status_id smallint,
    warehouse_id integer,
    CONSTRAINT trip_status_check CHECK ((trip_status = ANY (ARRAY['planned'::text, 'assigned'::text, 'on-route'::text, 'ready_for_settlement'::text, 'settled'::text, 'cancelled'::text])))
);


--
-- Name: COLUMN trips.warehouse_id; Type: COMMENT; Schema: inventory; Owner: -
--

COMMENT ON COLUMN inventory.trips.warehouse_id IS 'Cologic warehouse the trip leaves from (local). City = its warehouse_parent_city_id.';


--
-- Name: vehicles; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.vehicles (
    city text,
    vehicleid character varying(255) NOT NULL,
    vehiclename text,
    vehicletype text,
    vehiclecapacity integer,
    vehicleownership text,
    city_id integer,
    warehouse_id integer,
    vehicleiid integer NOT NULL,
    vehicle_name text,
    use_type text,
    brand_id integer,
    agreement_line_id integer,
    active boolean DEFAULT true NOT NULL,
    colo_created boolean DEFAULT false NOT NULL,
    home_warehouse_id integer,
    CONSTRAINT vehicles_use_type_check CHECK ((use_type = ANY (ARRAY['dedicated'::text, 'pool'::text, 'ad-hoc'::text])))
);


--
-- Name: COLUMN vehicles.home_warehouse_id; Type: COMMENT; Schema: inventory; Owner: -
--

COMMENT ON COLUMN inventory.vehicles.home_warehouse_id IS 'Cologic warehouse the vehicle works from (local); vehicles.warehouse_id stays live''s vehicle stock location.';


--
-- Name: warehouses; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.warehouses (
    warehouse_id integer NOT NULL,
    warehouse_name text,
    wh_type text,
    brand_id integer,
    warehouse_parent_city_id integer,
    mapped_warehouse_id integer,
    latitude numeric(12,8),
    longitude numeric(12,8),
    colo_created boolean DEFAULT false NOT NULL,
    active boolean DEFAULT true NOT NULL,
    address text,
    gstin text
);


--
-- Name: assignvehiclebrandsearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.assignvehiclebrandsearchview AS
 SELECT so.order_no,
    so.order_city AS city,
    b.name AS brandname,
    so.delivery_reqd_date AS requireddeliverydate,
    so.invoice_id AS noofinvoices,
    so.order_locality AS nooflocalities,
    so.order_qty AS totalquantity,
    json_build_object('Key', trp.trip_vehicle_id, 'Value', veh.vehiclename) AS assigned_vehicle,
    COALESCE(wh.warehouse_parent_city_id, so.order_city_id) AS city_id,
    str.store_name
   FROM (((((inventory.secondaryorders so
     LEFT JOIN inventory.parties b ON ((so.order_brand = b.party_id)))
     LEFT JOIN inventory.trips trp ON ((trp.trip_id = so.trip_assigned)))
     LEFT JOIN inventory.vehicles veh ON (((trp.trip_vehicle_id)::text = (veh.vehicleid)::text)))
     LEFT JOIN inventory.stores str ON ((str.store_id = so.store_id)))
     LEFT JOIN inventory.warehouses wh ON ((wh.warehouse_id = so.origin_warehouse_id)))
  WHERE ((so.order_status)::text = ANY (ARRAY['Accepted'::text, 'Planned'::text]));


--
-- Name: assignvehiclelocalitysearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.assignvehiclelocalitysearchview AS
 SELECT so.order_no,
    so.order_city AS city,
    so.order_locality,
    so.delivery_reqd_date,
    so.invoice_id,
    so.store_id,
    so.order_qty,
    so.trip_assigned,
    json_build_object('Key', trp.trip_vehicle_id, 'Value', veh.vehiclename) AS assigned_vehicle,
    COALESCE(wh.warehouse_parent_city_id, so.order_city_id) AS city_id,
    str.store_name
   FROM ((((inventory.secondaryorders so
     LEFT JOIN inventory.trips trp ON ((trp.trip_id = so.trip_assigned)))
     LEFT JOIN inventory.vehicles veh ON (((trp.trip_vehicle_id)::text = (veh.vehicleid)::text)))
     LEFT JOIN inventory.stores str ON ((str.store_id = so.store_id)))
     LEFT JOIN inventory.warehouses wh ON ((wh.warehouse_id = so.origin_warehouse_id)))
  WHERE ((so.order_status)::text = ANY (ARRAY['Accepted'::text, 'Planned'::text]));


--
-- Name: primaryorders; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.primaryorders (
    primary_order_id bigint NOT NULL,
    origin_wh_id integer,
    destination_wh_id integer,
    primary_movement_type text,
    primary_order_brand_id integer,
    primary_order_planned_date timestamp without time zone,
    primary_order_total_qty bigint,
    primary_order_status text,
    primary_order_booking_date timestamp without time zone,
    primary_order_actual_date timestamp without time zone,
    trip_assigned integer,
    order_type_id integer,
    order_type_name text,
    order_number text,
    vehicle_id text,
    status_id smallint
);


--
-- Name: assignvehicleprimarysearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.assignvehicleprimarysearchview AS
 SELECT p.primary_order_id AS order_no,
    p.primary_order_planned_date AS delivery_reqd_date,
    p.order_number,
    p.primary_order_booking_date,
    p.primary_order_brand_id AS order_brand,
    b.name AS brand_name,
    p.primary_movement_type,
    p.trip_assigned,
    veh.vehiclename AS assigned_vehicle_name,
    json_build_object('Key', trp.trip_vehicle_id, 'Value', veh.vehiclename) AS assigned_vehicle,
    origin_wh.warehouse_name AS origin_warehouse,
    dest_wh.warehouse_name AS destination_warehouse,
    origin_wh.warehouse_parent_city_id AS city_id
   FROM (((((inventory.primaryorders p
     LEFT JOIN inventory.parties b ON ((p.primary_order_brand_id = b.party_id)))
     LEFT JOIN inventory.trips trp ON ((trp.trip_id = p.trip_assigned)))
     LEFT JOIN inventory.vehicles veh ON (((trp.trip_vehicle_id)::text = (veh.vehicleid)::text)))
     LEFT JOIN inventory.warehouses origin_wh ON ((p.origin_wh_id = origin_wh.warehouse_id)))
     LEFT JOIN inventory.warehouses dest_wh ON ((p.destination_wh_id = dest_wh.warehouse_id)))
  WHERE ((p.order_type_id = 1) AND (p.primary_order_status = 'Accepted'::text));


--
-- Name: assignvehiclesearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.assignvehiclesearchview AS
 SELECT ord.order_no,
    ord.order_city,
    COALESCE(wh.warehouse_parent_city_id, ord.order_city_id) AS city_id,
    ord.delivery_reqd_date AS delivery_required_date,
    ord.order_brand,
    ord.order_qty AS order_quantity,
    ord.trip_assigned,
    b.name AS brand_name,
    veh.vehiclename AS assigned_vehicle_name,
    trp.trip_vehicle_id AS assigned_vehicle_id,
    json_build_object('Key', trp.trip_vehicle_id, 'Value', veh.vehiclename) AS assigned_vehicle,
    str.store_name
   FROM (((((inventory.secondaryorders ord
     LEFT JOIN inventory.trips trp ON ((trp.trip_id = ord.trip_assigned)))
     LEFT JOIN inventory.parties b ON ((ord.order_brand = b.party_id)))
     LEFT JOIN inventory.vehicles veh ON (((trp.trip_vehicle_id)::text = (veh.vehicleid)::text)))
     LEFT JOIN inventory.stores str ON ((str.store_id = ord.store_id)))
     LEFT JOIN inventory.warehouses wh ON ((wh.warehouse_id = ord.origin_warehouse_id)))
  WHERE ((ord.order_status)::text = ANY (ARRAY['Accepted'::text, 'Planned'::text]));


--
-- Name: assistant_audit_log; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.assistant_audit_log (
    id bigint NOT NULL,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    user_email text,
    question text,
    answer text,
    tool_calls jsonb,
    model text,
    provider text,
    input_tokens integer,
    output_tokens integer,
    error text
);


--
-- Name: assistant_audit_log_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.assistant_audit_log_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: assistant_audit_log_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.assistant_audit_log_id_seq OWNED BY inventory.assistant_audit_log.id;


--
-- Name: bill_allocations; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.bill_allocations (
    allocation_id integer NOT NULL,
    bill_id integer NOT NULL,
    payment_id integer NOT NULL,
    amount numeric(14,2) NOT NULL,
    allocated_on date DEFAULT CURRENT_DATE NOT NULL,
    created_by text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT bill_allocations_amount_check CHECK ((amount > (0)::numeric))
);


--
-- Name: bill_allocations_allocation_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.bill_allocations_allocation_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: bill_allocations_allocation_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.bill_allocations_allocation_id_seq OWNED BY inventory.bill_allocations.allocation_id;


--
-- Name: payments; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.payments (
    payment_id integer NOT NULL,
    payment_no text NOT NULL,
    party_id integer NOT NULL,
    payment_date date NOT NULL,
    amount numeric(14,2) NOT NULL,
    mode text DEFAULT 'bank'::text NOT NULL,
    reference text,
    note text,
    status text DEFAULT 'active'::text NOT NULL,
    created_by text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT payments_amount_check CHECK ((amount > (0)::numeric)),
    CONSTRAINT payments_mode_check CHECK ((mode = ANY (ARRAY['bank'::text, 'upi'::text, 'cheque'::text, 'cash'::text, 'other'::text]))),
    CONSTRAINT payments_status_check CHECK ((status = ANY (ARRAY['active'::text, 'cancelled'::text])))
);


--
-- Name: vendor_bills; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.vendor_bills (
    bill_id integer NOT NULL,
    bill_no text,
    party_id integer NOT NULL,
    agreement_id integer,
    city_id integer,
    period_from date NOT NULL,
    period_to date NOT NULL,
    bill_date date NOT NULL,
    due_date date,
    total numeric(14,2) DEFAULT 0 NOT NULL,
    vendor_bill_no text,
    vendor_bill_date date,
    vendor_amount numeric(14,2),
    status text DEFAULT 'draft'::text NOT NULL,
    note text,
    cancel_reason text,
    created_by text,
    approved_by text,
    approved_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT vendor_bills_check CHECK ((period_to >= period_from)),
    CONSTRAINT vendor_bills_status_check CHECK ((status = ANY (ARRAY['draft'::text, 'approved'::text, 'cancelled'::text])))
);


--
-- Name: bill_balances; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.bill_balances AS
 SELECT b.bill_id,
    b.party_id,
    b.bill_no,
    b.bill_date,
    b.due_date,
    b.total,
    COALESCE(s.paid, (0)::numeric) AS paid,
    (b.total - COALESCE(s.paid, (0)::numeric)) AS balance
   FROM (inventory.vendor_bills b
     LEFT JOIN ( SELECT a.bill_id,
            sum(a.amount) AS paid
           FROM (inventory.bill_allocations a
             JOIN inventory.payments p ON (((p.payment_id = a.payment_id) AND (p.status = 'active'::text))))
          GROUP BY a.bill_id) s ON ((s.bill_id = b.bill_id)))
  WHERE (b.status = 'approved'::text);


--
-- Name: brands; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.brands AS
 SELECT party_id AS brand_id,
    name AS brand_name,
    address,
    gstno,
    contactno,
    billing_method,
    billing_rate,
    legal_entity,
    fssai_no,
    active,
    code AS customer_code,
    gstin AS billing_gstin,
    billing_accounts,
    colo_created
   FROM inventory.parties
  WHERE (party_type = ANY (ARRAY['customer'::text, 'both'::text]));


--
-- Name: VIEW brands; Type: COMMENT; Schema: inventory; Owner: -
--

COMMENT ON VIEW inventory.brands IS 'v2 compatibility: customers in parties. Dropped once all code reads parties.';


--
-- Name: brandsearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.brandsearchview AS
 SELECT brand_id,
    brand_name,
    address,
    gstno,
    contactno,
    billing_method,
    legal_entity,
    billing_rate
   FROM inventory.brands;


--
-- Name: brandstoremapping; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.brandstoremapping (
    sr_no integer NOT NULL,
    brand_id integer,
    store_id integer,
    billing_method text
);


--
-- Name: cities; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.cities (
    city_id integer NOT NULL,
    city_name text,
    state character varying(100),
    country character varying(100) DEFAULT 'India'::character varying,
    is_active boolean DEFAULT true,
    colo_created boolean DEFAULT false NOT NULL,
    state_code text
);


--
-- Name: city_trip_dates; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.city_trip_dates (
    city_id integer NOT NULL,
    allowed_trip_date date,
    city_trip_id integer NOT NULL
);


--
-- Name: citysearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.citysearchview AS
 SELECT city_id,
    city_name
   FROM inventory.cities;


--
-- Name: colo_login_roles; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.colo_login_roles (
    login_id integer NOT NULL,
    role_code text NOT NULL,
    granted_by text,
    granted_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: colo_roles; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.colo_roles (
    role_code text NOT NULL,
    name text NOT NULL,
    note text
);


--
-- Name: colo_trip_stops; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.colo_trip_stops (
    stop_id integer NOT NULL,
    trip_id integer NOT NULL,
    seq integer NOT NULL,
    location_id integer,
    kind text NOT NULL,
    arrived_at timestamp with time zone,
    left_at timestamp with time zone,
    note text,
    order_no integer,
    primary_order_id bigint,
    brand_id integer,
    place_text text,
    CONSTRAINT transport_trip_stops_kind_check CHECK ((kind = ANY (ARRAY['pickup'::text, 'drop'::text])))
);


--
-- Name: colo_trip_stops_stop_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.colo_trip_stops_stop_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: colo_trip_stops_stop_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.colo_trip_stops_stop_id_seq OWNED BY inventory.colo_trip_stops.stop_id;


--
-- Name: colo_trips; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.colo_trips (
    trip_id integer NOT NULL,
    trip_no text,
    booked_via text,
    quote_line_id integer,
    agreement_line_id integer,
    brand_id integer,
    city_id integer,
    service text,
    from_location_id integer,
    to_location_id integer,
    temperature text,
    product_type text,
    quantity text,
    trip_date timestamp without time zone,
    pickup_time time without time zone,
    est_km numeric(10,1),
    inventory_accounted boolean DEFAULT false NOT NULL,
    billing_mode text DEFAULT 'individual'::text NOT NULL,
    stage text,
    quoted_rate numeric(14,2) DEFAULT 0 NOT NULL,
    all_inclusive boolean DEFAULT false NOT NULL,
    extras_billed numeric(14,2),
    bill_value numeric(14,2),
    cost numeric(14,2),
    margin numeric(14,2),
    trip_vehicle_id text,
    regn_no text,
    vendor_id integer,
    driver_id integer,
    vendor_rate numeric(14,2),
    vendor_pay_basis text DEFAULT 'per_trip'::text NOT NULL,
    advance_paid numeric(14,2) DEFAULT 0 NOT NULL,
    rate_gap_pct numeric(8,2),
    rate_approval text,
    rate_reason text,
    assigned_by text,
    assigned_at timestamp with time zone,
    started_at timestamp with time zone,
    start_km numeric(10,1),
    start_note text,
    ended_at timestamp with time zone,
    end_km numeric(10,1),
    end_note text,
    lr_no text,
    eway_bill_no text,
    eway_valid_until timestamp with time zone,
    eway_status text,
    invoice_no text,
    billed_date date,
    billing_note text,
    lost_reason text,
    created_by text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    kind text DEFAULT 'distribution'::text NOT NULL,
    source text DEFAULT 'colo'::text NOT NULL,
    trip_city text,
    trip_type text,
    assigned_driver bigint,
    trip_status text DEFAULT 'planned'::text,
    status_id smallint,
    warehouse_id integer,
    vehicle_type_id integer,
    vendor_name text,
    import_row jsonb,
    import_batch text,
    dup_of integer,
    dup_status text,
    synced_at timestamp with time zone,
    item_id integer,
    CONSTRAINT colo_trips_dup_status_check CHECK ((dup_status = ANY (ARRAY['open'::text, 'same_trip'::text, 'different'::text]))),
    CONSTRAINT colo_trips_kind_check CHECK ((kind = ANY (ARRAY['distribution'::text, 'intra'::text, 'inter'::text]))),
    CONSTRAINT colo_trips_live_ids CHECK (((source <> 'live'::text) OR (trip_id < 1000000))),
    CONSTRAINT colo_trips_source_check CHECK ((source = ANY (ARRAY['live'::text, 'colo'::text, 'excel'::text]))),
    CONSTRAINT transport_trips_billing_mode_check CHECK ((billing_mode = ANY (ARRAY['individual'::text, 'monthly'::text]))),
    CONSTRAINT transport_trips_rate_approval_check CHECK ((rate_approval = ANY (ARRAY['Auto'::text, 'Pending'::text, 'Approved'::text, 'Renegotiate'::text, 'Dropped'::text, 'NotNeeded'::text]))),
    CONSTRAINT transport_trips_source_check CHECK ((booked_via = ANY (ARRAY['quote'::text, 'contract_run'::text, 'hail'::text]))),
    CONSTRAINT transport_trips_stage_check CHECK ((stage = ANY (ARRAY['Confirmed'::text, 'Started'::text, 'Ended'::text, 'Billed'::text, 'Lost'::text]))),
    CONSTRAINT transport_trips_vendor_pay_basis_check CHECK ((vendor_pay_basis = ANY (ARRAY['per_trip'::text, 'in_month'::text])))
);


--
-- Name: COLUMN colo_trips.item_id; Type: COMMENT; Schema: inventory; Owner: -
--

COMMENT ON COLUMN inventory.colo_trips.item_id IS 'v2 trip item a Trip Board trip is billed as (043)';


--
-- Name: colo_trips_trip_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.colo_trips_trip_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: colo_trips_trip_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.colo_trips_trip_id_seq OWNED BY inventory.colo_trips.trip_id;


--
-- Name: credit_note_lines; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.credit_note_lines (
    line_id integer NOT NULL,
    credit_note_id integer NOT NULL,
    invoice_line_id integer,
    description text NOT NULL,
    amount numeric(14,2) NOT NULL,
    hsn_sac text,
    gst_rate numeric(5,2) DEFAULT 0 NOT NULL,
    tax_amount numeric(14,2) DEFAULT 0 NOT NULL,
    CONSTRAINT credit_note_lines_amount_check CHECK ((amount > (0)::numeric))
);


--
-- Name: credit_note_lines_line_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.credit_note_lines_line_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: credit_note_lines_line_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.credit_note_lines_line_id_seq OWNED BY inventory.credit_note_lines.line_id;


--
-- Name: credit_notes; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.credit_notes (
    credit_note_id integer NOT NULL,
    cn_no text,
    party_id integer NOT NULL,
    invoice_id integer NOT NULL,
    cn_date date NOT NULL,
    reason text NOT NULL,
    taxable numeric(14,2) DEFAULT 0 NOT NULL,
    cgst numeric(14,2) DEFAULT 0 NOT NULL,
    sgst numeric(14,2) DEFAULT 0 NOT NULL,
    igst numeric(14,2) DEFAULT 0 NOT NULL,
    round_off numeric(6,2) DEFAULT 0 NOT NULL,
    total numeric(14,2) DEFAULT 0 NOT NULL,
    status text DEFAULT 'issued'::text NOT NULL,
    created_by text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT credit_notes_status_check CHECK ((status = ANY (ARRAY['issued'::text, 'cancelled'::text])))
);


--
-- Name: credit_notes_credit_note_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.credit_notes_credit_note_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: credit_notes_credit_note_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.credit_notes_credit_note_id_seq OWNED BY inventory.credit_notes.credit_note_id;


--
-- Name: invoices; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.invoices (
    invoice_id integer NOT NULL,
    invoice_no text,
    party_id integer NOT NULL,
    category_code text NOT NULL,
    agreement_id integer,
    warehouse_id integer,
    period_from date NOT NULL,
    period_to date NOT NULL,
    invoice_date date NOT NULL,
    due_date date,
    supplier_gstin text,
    supplier_state text,
    customer_gstin text,
    place_of_supply text,
    taxable numeric(14,2) DEFAULT 0 NOT NULL,
    cgst numeric(14,2) DEFAULT 0 NOT NULL,
    sgst numeric(14,2) DEFAULT 0 NOT NULL,
    igst numeric(14,2) DEFAULT 0 NOT NULL,
    round_off numeric(6,2) DEFAULT 0 NOT NULL,
    total numeric(14,2) DEFAULT 0 NOT NULL,
    status text DEFAULT 'draft'::text NOT NULL,
    note text,
    cancel_reason text,
    created_by text,
    issued_by text,
    issued_at timestamp with time zone,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT invoices_check CHECK ((period_to >= period_from)),
    CONSTRAINT invoices_status_check CHECK ((status = ANY (ARRAY['draft'::text, 'issued'::text, 'cancelled'::text])))
);


--
-- Name: receipts; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.receipts (
    receipt_id integer NOT NULL,
    receipt_no text NOT NULL,
    party_id integer NOT NULL,
    receipt_date date NOT NULL,
    amount numeric(14,2) NOT NULL,
    tds_amount numeric(14,2) DEFAULT 0 NOT NULL,
    mode text DEFAULT 'bank'::text NOT NULL,
    reference text,
    note text,
    status text DEFAULT 'active'::text NOT NULL,
    created_by text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT receipts_amount_check CHECK ((amount >= (0)::numeric)),
    CONSTRAINT receipts_check CHECK (((amount + tds_amount) > (0)::numeric)),
    CONSTRAINT receipts_mode_check CHECK ((mode = ANY (ARRAY['bank'::text, 'upi'::text, 'cheque'::text, 'cash'::text, 'other'::text]))),
    CONSTRAINT receipts_status_check CHECK ((status = ANY (ARRAY['active'::text, 'cancelled'::text]))),
    CONSTRAINT receipts_tds_amount_check CHECK ((tds_amount >= (0)::numeric))
);


--
-- Name: customer_ledger; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.customer_ledger AS
 WITH e AS (
         SELECT invoices.party_id,
            invoices.invoice_date AS doc_date,
            'invoice'::text AS doc_type,
            invoices.invoice_id AS doc_id,
            invoices.invoice_no AS doc_no,
            invoices.total AS debit,
            (0)::numeric AS credit,
            invoices.due_date
           FROM inventory.invoices
          WHERE (invoices.status = 'issued'::text)
        UNION ALL
         SELECT receipts.party_id,
            receipts.receipt_date,
            'receipt'::text,
            receipts.receipt_id,
            receipts.receipt_no,
            0,
            (receipts.amount + receipts.tds_amount),
            NULL::date
           FROM inventory.receipts
          WHERE (receipts.status = 'active'::text)
        UNION ALL
         SELECT credit_notes.party_id,
            credit_notes.cn_date,
            'credit_note'::text,
            credit_notes.credit_note_id,
            credit_notes.cn_no,
            0,
            credit_notes.total,
            NULL::date
           FROM inventory.credit_notes
          WHERE (credit_notes.status = 'issued'::text)
        )
 SELECT party_id,
    doc_date,
    doc_type,
    doc_id,
    doc_no,
    debit,
    credit,
    due_date,
    sum((debit - credit)) OVER (PARTITION BY party_id ORDER BY doc_date, (doc_type <> 'invoice'::text), doc_id ROWS UNBOUNDED PRECEDING) AS balance
   FROM e;


--
-- Name: warehouseattachmentmaps; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.warehouseattachmentmaps (
    warehouse_attachment_iid integer NOT NULL,
    wh_order_id integer,
    attachmentid integer
);


--
-- Name: warehouseorders; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.warehouseorders (
    wh_order_id integer NOT NULL,
    origin_wh_id integer,
    destination_wh_id integer,
    wh_movement_type text,
    wh_order_brand_name text,
    wh_order_planned_date timestamp without time zone,
    wh_order_total_qty integer,
    wh_order_status text,
    wh_order_booking_date timestamp without time zone,
    wh_order_actual_date timestamp without time zone,
    wh_movement_reference text,
    trip_id integer,
    wh_linked_order_no integer,
    order_type text,
    linked_primary_order_id bigint,
    linked_secondary_order_id integer,
    wh_order_type text,
    wh_current_date timestamp without time zone
);


--
-- Name: directdropsearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.directdropsearchview AS
 SELECT po.order_number AS primary_order_id,
    w.warehouse_name AS origin_wh_name,
    po.origin_wh_id,
    w2.warehouse_name AS destination_wh_name,
    po.destination_wh_id,
    po.primary_movement_type,
    b.name AS primary_order_brand_name,
    po.primary_order_brand_id,
    po.primary_order_planned_date,
    po.primary_order_total_qty AS primary_order_actual_qty,
    po.primary_order_status,
    po.primary_order_booking_date,
    po.primary_order_actual_date,
    po.trip_assigned,
    COALESCE(attachmentcounts.attachmentcount, (0)::bigint) AS "AttachmentCounts"
   FROM (((((inventory.warehouseorders wo
     JOIN inventory.primaryorders po ON ((wo.linked_primary_order_id = po.primary_order_id)))
     LEFT JOIN inventory.warehouses w ON ((w.warehouse_id = po.origin_wh_id)))
     LEFT JOIN inventory.warehouses w2 ON ((w2.warehouse_id = po.destination_wh_id)))
     LEFT JOIN inventory.parties b ON ((b.party_id = po.primary_order_brand_id)))
     LEFT JOIN ( SELECT warehouseattachmentmaps.wh_order_id,
            count(*) AS attachmentcount
           FROM inventory.warehouseattachmentmaps
          GROUP BY warehouseattachmentmaps.wh_order_id) attachmentcounts ON ((attachmentcounts.wh_order_id = wo.wh_order_id)))
  WHERE (wo.wh_order_type = 'DirectDrop'::text);


--
-- Name: drivers; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.drivers (
    driver_id integer NOT NULL,
    name text NOT NULL,
    phone text NOT NULL,
    phone_verified_at timestamp with time zone,
    vendor_id integer,
    licence_no text,
    licence_valid_until date,
    aadhaar_last4 text,
    active boolean DEFAULT true NOT NULL,
    note text,
    created_by text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT drivers_aadhaar_last4_check CHECK ((aadhaar_last4 ~ '^[0-9]{4}$'::text))
);


--
-- Name: drivers_driver_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.drivers_driver_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: drivers_driver_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.drivers_driver_id_seq OWNED BY inventory.drivers.driver_id;


--
-- Name: employeesearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.employeesearchview AS
 SELECT employeeiid,
    employeealias,
    employeename,
    employeeroleid,
    branchid
   FROM hr.employees;


--
-- Name: etl_id_map; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.etl_id_map (
    entity text NOT NULL,
    live_id integer NOT NULL,
    colo_id integer NOT NULL,
    live_name text,
    mapped_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: file_dumps; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.file_dumps (
    file_id bigint NOT NULL,
    file_name text,
    file_content text,
    reference_id bigint
);


--
-- Name: inventories; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.inventories (
    inventory_id bigint NOT NULL,
    warehouse_id integer,
    brand_id integer,
    product_id integer,
    quantity_available integer,
    quantity_booked_inward integer,
    quantity_booked_outward integer,
    batch_code character varying(45) DEFAULT '0'::character varying,
    mfg_date date,
    exp_date date
);


--
-- Name: inventories_inventory_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

ALTER TABLE inventory.inventories ALTER COLUMN inventory_id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME inventory.inventories_inventory_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: inventoryjournal; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.inventoryjournal (
    journal_no bigint NOT NULL,
    order_no bigint,
    date_time timestamp without time zone,
    origin_wh_id integer,
    destination_wh_id integer,
    product_id integer,
    qty bigint,
    order_type text,
    description text,
    movement_type text,
    inward_quantity bigint,
    outward_quantity bigint,
    batch_code text,
    updated_stock numeric
);


--
-- Name: inventorysearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.inventorysearchview AS
 SELECT inv.inventory_id,
    p.product_name,
    br.name AS brand,
    inv.quantity_available AS available_quantity,
    inv.quantity_booked_inward AS booked_inward,
    inv.quantity_booked_outward AS booked_outward,
    w.warehouse_name,
    inv.batch_code,
    inv.brand_id,
    inv.product_id,
    c.city_id AS cityid,
    w.warehouse_id
   FROM ((((inventory.inventories inv
     LEFT JOIN inventory.products p ON ((inv.product_id = p.product_id)))
     JOIN inventory.warehouses w ON (((w.warehouse_id = inv.warehouse_id) AND (w.wh_type = 'own'::text))))
     LEFT JOIN inventory.cities c ON ((c.city_id = w.warehouse_parent_city_id)))
     LEFT JOIN inventory.parties br ON ((p.brand_id = br.party_id)));


--
-- Name: invoice_allocations; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.invoice_allocations (
    allocation_id integer NOT NULL,
    invoice_id integer NOT NULL,
    receipt_id integer,
    credit_note_id integer,
    amount numeric(14,2) NOT NULL,
    allocated_on date DEFAULT CURRENT_DATE NOT NULL,
    created_by text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT invoice_allocations_amount_check CHECK ((amount > (0)::numeric)),
    CONSTRAINT invoice_allocations_check CHECK (((receipt_id IS NULL) <> (credit_note_id IS NULL)))
);


--
-- Name: invoice_allocations_allocation_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.invoice_allocations_allocation_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: invoice_allocations_allocation_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.invoice_allocations_allocation_id_seq OWNED BY inventory.invoice_allocations.allocation_id;


--
-- Name: invoice_balances; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.invoice_balances AS
 SELECT invoice_id,
    party_id,
    total,
    COALESCE(( SELECT sum(a.amount) AS sum
           FROM ((inventory.invoice_allocations a
             LEFT JOIN inventory.receipts r ON ((r.receipt_id = a.receipt_id)))
             LEFT JOIN inventory.credit_notes c ON ((c.credit_note_id = a.credit_note_id)))
          WHERE ((a.invoice_id = i.invoice_id) AND (COALESCE(r.status, c.status) <> 'cancelled'::text))), (0)::numeric) AS settled,
    (total - COALESCE(( SELECT sum(a.amount) AS sum
           FROM ((inventory.invoice_allocations a
             LEFT JOIN inventory.receipts r ON ((r.receipt_id = a.receipt_id)))
             LEFT JOIN inventory.credit_notes c ON ((c.credit_note_id = a.credit_note_id)))
          WHERE ((a.invoice_id = i.invoice_id) AND (COALESCE(r.status, c.status) <> 'cancelled'::text))), (0)::numeric)) AS balance
   FROM inventory.invoices i
  WHERE (status = 'issued'::text);


--
-- Name: invoice_lines; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.invoice_lines (
    line_id integer NOT NULL,
    invoice_id integer NOT NULL,
    line_no integer NOT NULL,
    kind text NOT NULL,
    item_id integer,
    agreement_line_id integer,
    description text NOT NULL,
    qty numeric(12,2),
    unit text,
    rate numeric(14,2),
    amount numeric(14,2) DEFAULT 0 NOT NULL,
    hsn_sac text,
    gst_rate numeric(5,2) DEFAULT 0 NOT NULL,
    tax_amount numeric(14,2) DEFAULT 0 NOT NULL,
    CONSTRAINT invoice_lines_kind_check CHECK ((kind = ANY (ARRAY['fee'::text, 'included'::text, 'overage'::text, 'usage'::text, 'addon'::text, 'other'::text])))
);


--
-- Name: invoice_lines_line_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.invoice_lines_line_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: invoice_lines_line_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.invoice_lines_line_id_seq OWNED BY inventory.invoice_lines.line_id;


--
-- Name: invoices_invoice_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.invoices_invoice_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: invoices_invoice_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.invoices_invoice_id_seq OWNED BY inventory.invoices.invoice_id;


--
-- Name: item_addons; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.item_addons (
    main_item_id integer NOT NULL,
    addon_item_id integer NOT NULL,
    is_default boolean DEFAULT false NOT NULL
);


--
-- Name: items; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.items (
    item_id integer NOT NULL,
    code text NOT NULL,
    name text NOT NULL,
    category_code text NOT NULL,
    kind text NOT NULL,
    trip_type text,
    vehicle_type_id integer,
    temperature text,
    duration text,
    unit text NOT NULL,
    billing_basis text NOT NULL,
    hsn_sac text,
    gst_rate numeric(5,2),
    legacy_code text,
    rank integer,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT items_billing_basis_check CHECK ((billing_basis = ANY (ARRAY['fixed'::text, 'per_unit'::text, 'actuals'::text]))),
    CONSTRAINT items_check CHECK (((kind = 'main'::text) OR ((trip_type IS NULL) AND (vehicle_type_id IS NULL)))),
    CONSTRAINT items_duration_check CHECK ((duration = ANY (ARRAY['MONTH'::text, 'WEEK'::text, 'DAY'::text, 'TRIP'::text]))),
    CONSTRAINT items_kind_check CHECK ((kind = ANY (ARRAY['main'::text, 'addon'::text]))),
    CONSTRAINT items_temperature_check CHECK ((temperature = ANY (ARRAY['TA'::text, 'TC'::text, 'TF'::text]))),
    CONSTRAINT items_trip_type_check CHECK ((trip_type = ANY (ARRAY['INTRA'::text, 'INTER'::text])))
);


--
-- Name: items_item_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.items_item_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: items_item_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.items_item_id_seq OWNED BY inventory.items.item_id;


--
-- Name: loadoutsearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.loadoutsearchview AS
 SELECT so.order_no,
    so.order_number,
    wh.warehouse_name AS warehouse,
    b.name AS brand,
    c.city_name AS city,
    s.store_name AS store,
    wo.wh_order_total_qty AS order_qty,
    wo.wh_order_actual_date AS loadout_date,
    t.trip_vehicle_id AS assigned_vehicle,
    t.trip_id AS trip,
    COALESCE(attachmentcounts.attachmentcount, (0)::bigint) AS "AttachmentCounts"
   FROM (((((((inventory.warehouseorders wo
     LEFT JOIN inventory.secondaryorders so ON ((so.order_no = wo.linked_secondary_order_id)))
     LEFT JOIN inventory.warehouses wh ON ((wo.origin_wh_id = wh.warehouse_id)))
     LEFT JOIN inventory.parties b ON ((so.order_brand = b.party_id)))
     LEFT JOIN inventory.cities c ON ((so.order_city_id = c.city_id)))
     LEFT JOIN inventory.stores s ON ((so.store_id = s.store_id)))
     LEFT JOIN inventory.trips t ON ((so.trip_assigned = t.trip_id)))
     LEFT JOIN ( SELECT warehouseattachmentmaps.wh_order_id,
            count(*) AS attachmentcount
           FROM inventory.warehouseattachmentmaps
          GROUP BY warehouseattachmentmaps.wh_order_id) attachmentcounts ON ((attachmentcounts.wh_order_id = wo.wh_order_id)))
  WHERE (wo.wh_order_type = 'Load-out'::text);


--
-- Name: location_types; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.location_types (
    location_type_id smallint NOT NULL,
    code text NOT NULL,
    name text NOT NULL,
    note text
);


--
-- Name: locations; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.locations AS
 SELECT s.store_id AS location_id,
    s.location_type_id,
    t.name AS location_type,
    s.store_name AS name,
    s.address,
    s.pincode,
    s.city_id,
    c.city_name,
    s.store_locality AS locality,
    s.latitude,
    s.longitude,
    s.warehouse_id,
    COALESCE(s.brand_id, w.brand_id) AS brand_id,
    s.contact_name,
    s.contact_phone,
    s.active,
    s.colo_created,
    s.last_used
   FROM (((inventory.stores s
     JOIN inventory.location_types t ON ((t.location_type_id = s.location_type_id)))
     LEFT JOIN inventory.cities c ON ((c.city_id = s.city_id)))
     LEFT JOIN inventory.warehouses w ON ((w.warehouse_id = s.warehouse_id)));


--
-- Name: lookups; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.lookups (
    kind text NOT NULL,
    code text NOT NULL,
    name text NOT NULL,
    rank integer,
    is_active boolean DEFAULT true NOT NULL,
    CONSTRAINT lookups_kind_check CHECK ((kind = ANY (ARRAY['temperature'::text, 'duration'::text, 'unit'::text, 'trip_type'::text])))
);


--
-- Name: myloadoutordersummarysearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.myloadoutordersummarysearchview AS
 SELECT emp.loginid,
    COALESCE(count(ord.*), (0)::bigint) AS order_count,
    COALESCE(count(*) FILTER (WHERE ((ord.order_status)::text = 'Accepted'::text)), (0)::bigint) AS accepted_count,
    COALESCE(count(*) FILTER (WHERE ((ord.order_status)::text = 'Planned'::text)), (0)::bigint) AS planned_count,
    COALESCE(count(*) FILTER (WHERE ((ord.order_status)::text = 'Load-out'::text)), (0)::bigint) AS loadout_count,
    COALESCE(count(*) FILTER (WHERE ((ord.order_status)::text = 'Out for Delivery'::text)), (0)::bigint) AS outfordelivery_count,
    COALESCE(count(*) FILTER (WHERE ((ord.order_status)::text = 'Delivered'::text)), (0)::bigint) AS delivered_count
   FROM ((inventory.secondaryorders ord
     LEFT JOIN inventory.trips trp ON ((trp.trip_id = ord.trip_assigned)))
     LEFT JOIN hr.employees emp ON ((emp.employeeiid = trp.assigned_driver)))
  GROUP BY emp.loginid;


--
-- Name: mypickkuporderstatuswise; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.mypickkuporderstatuswise AS
 SELECT emp.loginid,
    COALESCE(count(ord.*), (0)::bigint) AS order_count,
    ord.primary_order_status,
    wr.warehouse_id,
    wr.warehouse_name,
    COALESCE(count(*) FILTER (WHERE (ord.primary_order_status = 'Accepted'::text)), (0)::bigint) AS accepted_count,
    COALESCE(count(*) FILTER (WHERE (ord.primary_order_status = 'Planned'::text)), (0)::bigint) AS planned_count,
    COALESCE(count(*) FILTER (WHERE (ord.primary_order_status = 'Picked-up'::text)), (0)::bigint) AS pickedup_count,
    COALESCE(count(*) FILTER (WHERE (ord.primary_order_status = 'Inwarded'::text)), (0)::bigint) AS inwarded_count
   FROM (((inventory.primaryorders ord
     LEFT JOIN inventory.warehouses wr ON ((wr.warehouse_id = ord.origin_wh_id)))
     LEFT JOIN inventory.trips trp ON ((trp.trip_id = ord.trip_assigned)))
     LEFT JOIN hr.employees emp ON ((emp.employeeiid = trp.assigned_driver)))
  GROUP BY emp.loginid, ord.primary_order_status, wr.warehouse_name, wr.warehouse_id;


--
-- Name: mypickkupordersummarysearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.mypickkupordersummarysearchview AS
 SELECT emp.loginid,
    COALESCE(count(ord.*), (0)::bigint) AS order_count,
    COALESCE(count(*) FILTER (WHERE (ord.primary_order_status = 'Accepted'::text)), (0)::bigint) AS accepted_count,
    COALESCE(count(*) FILTER (WHERE (ord.primary_order_status = 'Planned'::text)), (0)::bigint) AS planned_count,
    COALESCE(count(*) FILTER (WHERE (ord.primary_order_status = 'Picked-up'::text)), (0)::bigint) AS pickedup_count,
    COALESCE(count(*) FILTER (WHERE (ord.primary_order_status = 'Inwarded'::text)), (0)::bigint) AS inwarded_count
   FROM (((inventory.primaryorders ord
     LEFT JOIN inventory.warehouses wr ON ((wr.warehouse_id = ord.origin_wh_id)))
     LEFT JOIN inventory.trips trp ON ((trp.trip_id = ord.trip_assigned)))
     LEFT JOIN hr.employees emp ON ((emp.employeeiid = trp.assigned_driver)))
  GROUP BY emp.loginid;


--
-- Name: mypickkupordersummarywarehousewise; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.mypickkupordersummarywarehousewise AS
 SELECT wr.warehouse_id,
    wr.warehouse_name,
    emp.loginid,
    count(*) AS order_count,
    count(*) FILTER (WHERE (ord.primary_order_status = 'Accepted'::text)) AS accepted_count,
    count(*) FILTER (WHERE (ord.primary_order_status = 'Planned'::text)) AS planned_count,
    count(*) FILTER (WHERE (ord.primary_order_status = 'Picked-up'::text)) AS pickedup_count,
    count(*) FILTER (WHERE (ord.primary_order_status = 'Inwarded'::text)) AS invwarded_count
   FROM (((inventory.primaryorders ord
     LEFT JOIN inventory.warehouses wr ON ((wr.warehouse_id = ord.origin_wh_id)))
     LEFT JOIN inventory.trips trp ON ((trp.trip_id = ord.trip_assigned)))
     LEFT JOIN hr.employees emp ON ((emp.employeeiid = trp.assigned_driver)))
  GROUP BY wr.warehouse_id, wr.warehouse_name, emp.loginid;


--
-- Name: number_series; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.number_series (
    doc_type text NOT NULL,
    fy text NOT NULL,
    last_no integer DEFAULT 0 NOT NULL,
    CONSTRAINT number_series_doc_type_check CHECK ((doc_type = ANY (ARRAY['invoice'::text, 'credit_note'::text, 'receipt'::text, 'vendor_bill'::text, 'payment'::text])))
);


--
-- Name: order_counter; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.order_counter (
    "row" integer NOT NULL,
    order_no integer,
    order_type text,
    prefix text
);


--
-- Name: orderjournal; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.orderjournal (
    journal_no bigint NOT NULL,
    order_no bigint,
    date_time timestamp without time zone,
    description_text text,
    ordertype character varying(50)
);


--
-- Name: orderjournalsearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.orderjournalsearchview AS
 SELECT oj.journal_no,
    oj.order_no,
    oj.date_time,
    oj.description_text,
    oj.ordertype,
        CASE
            WHEN ((oj.ordertype)::text = 'Primary'::text) THEN po.order_number
            ELSE so.order_number
        END AS order_number
   FROM ((inventory.orderjournal oj
     LEFT JOIN inventory.primaryorders po ON (((po.primary_order_id = oj.order_no) AND ((oj.ordertype)::text = 'Primary'::text))))
     LEFT JOIN inventory.secondaryorders so ON (((so.order_no = oj.order_no) AND ((oj.ordertype)::text = 'Secondary'::text))));


--
-- Name: party_contacts; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.party_contacts (
    contact_id integer NOT NULL,
    party_id integer NOT NULL,
    name text NOT NULL,
    role text,
    phone text,
    email text,
    receives_invoices boolean DEFAULT false NOT NULL,
    portal_login_id integer,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: party_contacts_contact_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.party_contacts_contact_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: party_contacts_contact_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.party_contacts_contact_id_seq OWNED BY inventory.party_contacts.contact_id;


--
-- Name: payments_payment_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.payments_payment_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: payments_payment_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.payments_payment_id_seq OWNED BY inventory.payments.payment_id;


--
-- Name: primaryorderdetails; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.primaryorderdetails (
    primary_order_detail_id bigint NOT NULL,
    primary_order_id bigint,
    product_id integer,
    planned_qty bigint,
    actual_qty bigint,
    batch_code character varying(45) DEFAULT '0'::character varying,
    mfg_date date,
    exp_date date
);


--
-- Name: pickupsearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.pickupsearchview AS
 SELECT po.order_number AS primary_order_id,
    w.warehouse_name AS pickup_location,
    b.name AS brand,
    c.city_name AS city,
    pod.batch_code,
    pod.planned_qty AS quantity,
    po.primary_order_planned_date AS delivery_reqd_date,
    po.primary_order_status AS order_status,
    e.employeename AS driver_name
   FROM ((((((inventory.primaryorders po
     LEFT JOIN inventory.primaryorderdetails pod ON ((po.primary_order_id = pod.primary_order_id)))
     LEFT JOIN inventory.warehouses w ON ((po.origin_wh_id = w.warehouse_id)))
     LEFT JOIN inventory.parties b ON ((po.primary_order_brand_id = b.party_id)))
     LEFT JOIN inventory.cities c ON ((po.destination_wh_id = c.city_id)))
     LEFT JOIN inventory.trips t ON ((po.trip_assigned = t.trip_id)))
     LEFT JOIN hr.employees e ON ((t.assigned_driver = e.employeeiid)))
  WHERE (po.primary_order_status = 'Picked-up'::text);


--
-- Name: planning_rules; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.planning_rules (
    rule_id integer NOT NULL,
    rule_type text NOT NULL,
    city text,
    vehicle_id text,
    brand_id integer,
    store_id integer,
    locality text,
    value_int integer,
    value_list text[],
    on_date date,
    priority integer DEFAULT 100 NOT NULL,
    active boolean DEFAULT true NOT NULL,
    note text,
    created_by text,
    created_at timestamp without time zone DEFAULT now() NOT NULL,
    updated_at timestamp without time zone DEFAULT now() NOT NULL,
    warehouse_id integer
);


--
-- Name: COLUMN planning_rules.warehouse_id; Type: COMMENT; Schema: inventory; Owner: -
--

COMMENT ON COLUMN inventory.planning_rules.warehouse_id IS 'Warehouse the rule applies to (blank = all); replaces the city text.';


--
-- Name: planning_rules_rule_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.planning_rules_rule_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: planning_rules_rule_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.planning_rules_rule_id_seq OWNED BY inventory.planning_rules.rule_id;


--
-- Name: primaryattachmentmaps; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.primaryattachmentmaps (
    primary_attachment_iid integer NOT NULL,
    primary_order_id bigint,
    attachmentid integer
);


--
-- Name: primaryattachmentmaps_primary_attachment_iid_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

ALTER TABLE inventory.primaryattachmentmaps ALTER COLUMN primary_attachment_iid ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME inventory.primaryattachmentmaps_primary_attachment_iid_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: primaryinwardigsearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.primaryinwardigsearchview AS
SELECT
    NULL::bigint AS order_id,
    NULL::text AS primary_order_id,
    NULL::text AS origin_wh_name,
    NULL::integer AS origin_wh_id,
    NULL::text AS destination_wh_name,
    NULL::integer AS destination_wh_id,
    NULL::text AS primary_movement_type,
    NULL::text AS primary_order_brand_name,
    NULL::integer AS primary_order_brand_id,
    NULL::timestamp without time zone AS primary_order_planned_date,
    NULL::numeric AS primary_order_actual_qty,
    NULL::text AS primary_order_status,
    NULL::timestamp without time zone AS primary_order_booking_date,
    NULL::timestamp without time zone AS primary_order_actual_date,
    NULL::integer AS trip_assigned,
    NULL::bigint AS "AttachmentCounts";


--
-- Name: primaryordersearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.primaryordersearchview AS
 SELECT primaryorders.order_number AS primary_order_id,
    primaryorders.primary_order_id AS order_id,
    w.warehouse_name AS origin_wh_name,
    primaryorders.origin_wh_id,
    w2.warehouse_name AS destination_wh_name,
    primaryorders.destination_wh_id,
    primaryorders.primary_movement_type,
    b.name AS primary_order_brand_name,
    primaryorders.primary_order_brand_id,
    primaryorders.primary_order_brand_id AS brandid,
    primaryorders.primary_order_planned_date,
    primaryorders.primary_order_total_qty AS primary_order_actual_qty,
    primaryorders.primary_order_status,
    primaryorders.primary_order_booking_date,
    primaryorders.primary_order_actual_date,
    primaryorders.trip_assigned,
    e.employeename AS assigned_driver_name,
    w.warehouse_parent_city_id AS cityid,
    primaryorders.order_type_name AS order_type,
    COALESCE(commentcounts.noofcomments, (0)::bigint) AS "CommentCounts",
    COALESCE(attachmentcounts.attachmentcount, (0)::bigint) AS "AttachmentCounts"
   FROM ((((((((inventory.primaryorders
     LEFT JOIN inventory.warehouses w ON ((w.warehouse_id = primaryorders.origin_wh_id)))
     LEFT JOIN inventory.warehouses w2 ON ((w2.warehouse_id = primaryorders.destination_wh_id)))
     LEFT JOIN inventory.parties b ON ((b.party_id = primaryorders.primary_order_brand_id)))
     LEFT JOIN inventory.trips t ON ((t.trip_id = primaryorders.trip_assigned)))
     LEFT JOIN hr.employees e ON ((e.employeeiid = t.assigned_driver)))
     LEFT JOIN inventory.vehicles vh ON (((vh.vehicleid)::text = (t.trip_vehicle_id)::text)))
     LEFT JOIN ( SELECT "Comments"."ReferenceID",
            count(*) AS noofcomments
           FROM mutual."Comments"
          WHERE ("Comments"."EntityTypeID" = 300)
          GROUP BY "Comments"."ReferenceID") commentcounts ON ((commentcounts."ReferenceID" = primaryorders.primary_order_id)))
     LEFT JOIN ( SELECT primaryattachmentmaps.primary_order_id,
            count(*) AS attachmentcount
           FROM inventory.primaryattachmentmaps
          GROUP BY primaryattachmentmaps.primary_order_id) attachmentcounts ON ((attachmentcounts.primary_order_id = primaryorders.primary_order_id)));


--
-- Name: rate_card; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.rate_card (
    rate_card_id integer NOT NULL,
    item_id integer NOT NULL,
    city_id integer NOT NULL,
    vehicle_type_id integer,
    rate numeric(12,2) NOT NULL,
    floor_rate numeric(12,2),
    included_km numeric,
    included_hours numeric,
    included_drops integer,
    extra_km_rate numeric(10,2),
    extra_hour_rate numeric(10,2),
    extra_drop_rate numeric(10,2),
    from_date date NOT NULL,
    to_date date,
    note text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT rate_card_check CHECK (((to_date IS NULL) OR (to_date >= from_date))),
    CONSTRAINT rate_card_rate_check CHECK ((rate >= (0)::numeric))
);


--
-- Name: rate_card_rate_card_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.rate_card_rate_card_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: rate_card_rate_card_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.rate_card_rate_card_id_seq OWNED BY inventory.rate_card.rate_card_id;


--
-- Name: receipts_receipt_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.receipts_receipt_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: receipts_receipt_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.receipts_receipt_id_seq OWNED BY inventory.receipts.receipt_id;


--
-- Name: receivestockloadinsearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.receivestockloadinsearchview AS
 SELECT so.order_no,
    b.name AS brand_name,
    s.store_name,
    s.store_locality AS store_address,
    ci.city_name,
    so.delivery_reqd_date AS delivery_date,
    w.warehouse_name AS warehouse,
    wo.wh_order_total_qty AS total_quantity_available,
    t.trip_id AS trip,
    t.trip_vehicle_id AS vehicle,
    emp.employeename AS assigned_driver,
    COALESCE(attachmentcounts.attachmentcount, (0)::bigint) AS "AttachmentCounts"
   FROM ((((((((inventory.secondaryorders so
     LEFT JOIN inventory.parties b ON ((so.order_brand = b.party_id)))
     LEFT JOIN inventory.stores s ON ((so.store_id = s.store_id)))
     LEFT JOIN inventory.cities ci ON ((s.city_id = ci.city_id)))
     LEFT JOIN inventory.warehouseorders wo ON ((wo.linked_secondary_order_id = so.order_no)))
     LEFT JOIN inventory.warehouses w ON ((wo.origin_wh_id = w.warehouse_id)))
     LEFT JOIN inventory.trips t ON ((so.trip_assigned = t.trip_id)))
     LEFT JOIN hr.employees emp ON ((emp.employeeiid = t.assigned_driver)))
     LEFT JOIN ( SELECT warehouseattachmentmaps.wh_order_id,
            count(*) AS attachmentcount
           FROM inventory.warehouseattachmentmaps
          GROUP BY warehouseattachmentmaps.wh_order_id) attachmentcounts ON ((attachmentcounts.wh_order_id = wo.wh_order_id)))
  WHERE (wo.wh_order_type = 'ReceiveStockLoadIn'::text);


--
-- Name: registrations; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.registrations (
    regn_no text NOT NULL,
    owner_vendor_id integer NOT NULL,
    temperature text,
    make text,
    model text,
    gps_device_id text,
    active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    vehicle_type_id integer,
    CONSTRAINT registrations_temperature_check CHECK ((temperature = ANY (ARRAY['TA'::text, 'TC'::text, 'TF'::text])))
);


--
-- Name: secondaryattachmentmaps; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.secondaryattachmentmaps (
    secondary_attachment_iid integer NOT NULL,
    secondary_order_no integer,
    attachmentid integer
);


--
-- Name: secondaryattachmentmaps_secondary_attachment_iid_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

ALTER TABLE inventory.secondaryattachmentmaps ALTER COLUMN secondary_attachment_iid ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME inventory.secondaryattachmentmaps_secondary_attachment_iid_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: secondaryorder; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.secondaryorder AS
 SELECT "BranchName"
   FROM mutual."Branches";


--
-- Name: secondaryorderdetails; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.secondaryorderdetails (
    order_detail_no integer NOT NULL,
    order_no integer,
    product_id integer,
    qty integer,
    unit_price numeric(10,0) DEFAULT NULL::numeric,
    batch_code character varying(45) DEFAULT '0'::character varying,
    mfg_date date,
    exp_date date,
    actual_qty integer
);


--
-- Name: secondaryorderssearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.secondaryorderssearchview AS
 SELECT s.order_no AS orderiid,
    s.order_no,
    s.order_number,
    s.order_brand,
    b.name AS brand_name,
    s.store_id,
    st.store_name,
    s.order_city AS city,
    s.order_city_id AS cityid,
    st.store_locality AS locality,
    s.invoice_date,
    s.trip_assigned,
    s.delivery_reqd_date AS orderdate,
    s.invoice_id AS invoicenumber,
    s.order_qty AS orderquantity,
    s.invoice_amount AS inviceamount,
    s.cologic_charges,
    s.order_status AS status,
    e.employeename AS assigned_driver_name,
    COALESCE(commentcounts.noofcomments, (0)::bigint) AS "CommentCounts",
    COALESCE(attachmentcounts.attachmentcount, (0)::bigint) AS "AttachmentCounts"
   FROM (((((((inventory.secondaryorders s
     JOIN inventory.parties b ON ((s.order_brand = b.party_id)))
     JOIN inventory.stores st ON ((st.store_id = s.store_id)))
     LEFT JOIN inventory.trips t ON ((t.trip_id = s.trip_assigned)))
     LEFT JOIN hr.employees e ON ((e.employeeiid = t.assigned_driver)))
     LEFT JOIN inventory.vehicles vh ON (((vh.vehicleid)::text = (t.trip_vehicle_id)::text)))
     LEFT JOIN ( SELECT "Comments"."ReferenceID",
            count(*) AS noofcomments
           FROM mutual."Comments"
          WHERE ("Comments"."EntityTypeID" = 301)
          GROUP BY "Comments"."ReferenceID") commentcounts ON ((commentcounts."ReferenceID" = s.order_no)))
     LEFT JOIN ( SELECT secondaryattachmentmaps.secondary_order_no,
            count(*) AS attachmentcount
           FROM inventory.secondaryattachmentmaps
          GROUP BY secondaryattachmentmaps.secondary_order_no) attachmentcounts ON ((attachmentcounts.secondary_order_no = s.order_no)));


--
-- Name: secondaryordersview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.secondaryordersview AS
 SELECT ord.order_no,
    ord.order_brand,
    b.name AS brand_name,
    ord.store_id,
    s.store_name,
    ord.order_city,
    ord.order_locality,
    ord.order_qty,
    ord.invoice_date,
    ord.invoice_id,
    ord.invoice_amount,
    ord.cologic_charges,
    ord.order_status
   FROM ((inventory.secondaryorders ord
     JOIN inventory.parties b ON ((ord.order_brand = b.party_id)))
     JOIN inventory.stores s ON ((ord.store_id = s.store_id)));


--
-- Name: service_categories; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.service_categories (
    category_code text NOT NULL,
    name text NOT NULL,
    has_modes boolean DEFAULT false NOT NULL,
    rank integer,
    is_active boolean DEFAULT true NOT NULL
);


--
-- Name: settings; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.settings (
    setting_code text NOT NULL,
    setting_value text
);


--
-- Name: status_codes; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.status_codes (
    entity character varying(20) NOT NULL,
    status_id smallint NOT NULL,
    code character varying(30) NOT NULL,
    label character varying(40) NOT NULL,
    category character varying(10) NOT NULL,
    live_text character varying(45),
    description text,
    CONSTRAINT chk_status_codes_category CHECK (((category)::text = ANY ((ARRAY['open'::character varying, 'done'::character varying, 'cancelled'::character varying])::text[])))
);


--
-- Name: status_text_map; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.status_text_map (
    entity character varying(20) NOT NULL,
    text_value character varying(45) NOT NULL,
    status_id smallint NOT NULL
);


--
-- Name: store_geocodes; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.store_geocodes (
    store_id integer NOT NULL,
    latitude numeric(12,8),
    longitude numeric(12,8),
    google_place_id text,
    source character varying(20),
    confidence character varying(20) NOT NULL,
    query text,
    location_type character varying(30),
    formatted_address text,
    distance_city_km numeric(8,1),
    invoice_file_id integer,
    invoice_address text,
    error text,
    applied_latitude numeric(12,8),
    applied_longitude numeric(12,8),
    applied_at timestamp without time zone,
    updated_at timestamp without time zone DEFAULT now() NOT NULL
);


--
-- Name: storesearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.storesearchview AS
 SELECT s.store_id,
    s.store_name,
    c.city_name AS store_city,
    s.store_locality,
    s.address
   FROM (inventory.stores s
     LEFT JOIN inventory.cities c ON ((s.city_id = c.city_id)));


--
-- Name: sync_history; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.sync_history (
    id bigint NOT NULL,
    run_at timestamp without time zone DEFAULT now() NOT NULL,
    kind text NOT NULL,
    from_date date,
    to_date date,
    run_by text,
    summary jsonb
);


--
-- Name: sync_history_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.sync_history_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: sync_history_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.sync_history_id_seq OWNED BY inventory.sync_history.id;


--
-- Name: transport_alerts; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.transport_alerts (
    alert_id integer NOT NULL,
    trip_id integer,
    quote_id integer,
    stage text NOT NULL,
    recipient integer,
    headline text NOT NULL,
    details text,
    acted_by text,
    emailed boolean DEFAULT false NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    read_at timestamp with time zone,
    read_by text
);


--
-- Name: transport_alerts_alert_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.transport_alerts_alert_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: transport_alerts_alert_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.transport_alerts_alert_id_seq OWNED BY inventory.transport_alerts.alert_id;


--
-- Name: transport_documents; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.transport_documents (
    document_id integer NOT NULL,
    trip_id integer NOT NULL,
    kind text NOT NULL,
    file_name text NOT NULL,
    mime_type text,
    file_bytes bytea NOT NULL,
    extracted jsonb,
    uploaded_by text,
    uploaded_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT transport_documents_kind_check CHECK ((kind = ANY (ARRAY['lr'::text, 'manifest'::text, 'eway_bill'::text, 'pod'::text, 'other'::text])))
);


--
-- Name: transport_documents_document_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.transport_documents_document_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: transport_documents_document_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.transport_documents_document_id_seq OWNED BY inventory.transport_documents.document_id;


--
-- Name: transport_quote_history; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.transport_quote_history (
    history_id integer NOT NULL,
    quote_id integer NOT NULL,
    version_no integer NOT NULL,
    total_rate numeric(14,2),
    snapshot jsonb NOT NULL,
    note text,
    changed_by text,
    changed_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: transport_quote_history_history_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.transport_quote_history_history_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: transport_quote_history_history_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.transport_quote_history_history_id_seq OWNED BY inventory.transport_quote_history.history_id;


--
-- Name: transport_quote_lines; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.transport_quote_lines (
    line_id integer NOT NULL,
    quote_id integer NOT NULL,
    line_no integer NOT NULL,
    service text NOT NULL,
    from_location_id integer NOT NULL,
    to_location_id integer NOT NULL,
    stops integer[] DEFAULT '{}'::integer[] NOT NULL,
    temperature text,
    product_type text,
    quantity text,
    pickup_date date,
    pickup_time time without time zone,
    est_km numeric(10,1),
    price_basis text DEFAULT 'manual'::text NOT NULL,
    agreement_line_id integer,
    suggested_rate numeric(14,2),
    price_note text,
    quoted_rate numeric(14,2) NOT NULL,
    all_inclusive boolean DEFAULT false NOT NULL,
    trip_id integer,
    vehicle_type_id integer NOT NULL,
    item_id integer,
    rate_card_id integer,
    CONSTRAINT transport_quote_lines_price_basis_check CHECK ((price_basis = ANY (ARRAY['agreement'::text, 'rate_card'::text, 'manual'::text]))),
    CONSTRAINT transport_quote_lines_quoted_rate_check CHECK (((quoted_rate > (0)::numeric) AND (quoted_rate <= (100000000)::numeric))),
    CONSTRAINT transport_quote_lines_service_check CHECK ((service = ANY (ARRAY['intra'::text, 'inter'::text])))
);


--
-- Name: COLUMN transport_quote_lines.item_id; Type: COMMENT; Schema: inventory; Owner: -
--

COMMENT ON COLUMN inventory.transport_quote_lines.item_id IS 'v2 trip item (vehicle type + temperature + intra / inter); empty = no Price Book item';


--
-- Name: transport_quote_lines_line_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.transport_quote_lines_line_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: transport_quote_lines_line_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.transport_quote_lines_line_id_seq OWNED BY inventory.transport_quote_lines.line_id;


--
-- Name: transport_quotes; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.transport_quotes (
    quote_id integer NOT NULL,
    quote_no text,
    brand_id integer NOT NULL,
    contact_name text,
    contact_phone text,
    sales_owner integer,
    stage text DEFAULT 'Draft'::text NOT NULL,
    followup_date date,
    lost_reason text,
    note text,
    total_rate numeric(14,2) DEFAULT 0 NOT NULL,
    created_by text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    confirmed_at timestamp with time zone,
    CONSTRAINT transport_quotes_stage_check CHECK ((stage = ANY (ARRAY['Draft'::text, 'Sent'::text, 'Confirmed'::text, 'Lost'::text])))
);


--
-- Name: transport_quotes_quote_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.transport_quotes_quote_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: transport_quotes_quote_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.transport_quotes_quote_id_seq OWNED BY inventory.transport_quotes.quote_id;


--
-- Name: transport_rate_decisions; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.transport_rate_decisions (
    decision_id integer NOT NULL,
    trip_id integer NOT NULL,
    quoted_rate numeric(14,2),
    vendor_rate numeric(14,2),
    gap_pct numeric(8,2),
    limit_pct numeric(8,2),
    decision text NOT NULL,
    decided_by text,
    decided_at timestamp with time zone DEFAULT now() NOT NULL,
    note text,
    CONSTRAINT transport_rate_decisions_decision_check CHECK ((decision = ANY (ARRAY['Auto'::text, 'Pending'::text, 'Approved'::text, 'Renegotiate'::text, 'Dropped'::text])))
);


--
-- Name: transport_rate_decisions_decision_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.transport_rate_decisions_decision_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: transport_rate_decisions_decision_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.transport_rate_decisions_decision_id_seq OWNED BY inventory.transport_rate_decisions.decision_id;


--
-- Name: transport_trip_charges; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.transport_trip_charges (
    charge_id integer NOT NULL,
    trip_id integer NOT NULL,
    addon_code text NOT NULL,
    name text NOT NULL,
    qty numeric(12,2),
    unit text,
    rate numeric(14,2),
    amount numeric(14,2) DEFAULT 0 NOT NULL,
    billable boolean NOT NULL,
    paid_amount numeric(14,2) DEFAULT 0 NOT NULL,
    decided_by text,
    why text,
    item_id integer
);


--
-- Name: transport_trip_charges_charge_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.transport_trip_charges_charge_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: transport_trip_charges_charge_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.transport_trip_charges_charge_id_seq OWNED BY inventory.transport_trip_charges.charge_id;


--
-- Name: transport_trip_positions; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.transport_trip_positions (
    position_id bigint NOT NULL,
    trip_id integer NOT NULL,
    at timestamp with time zone DEFAULT now() NOT NULL,
    lat numeric(10,6) NOT NULL,
    lng numeric(10,6) NOT NULL,
    speed_kmh numeric(6,1),
    source text DEFAULT 'simulated'::text NOT NULL,
    CONSTRAINT transport_trip_positions_source_check CHECK ((source = ANY (ARRAY['device'::text, 'driver_app'::text, 'simulated'::text])))
);


--
-- Name: transport_trip_positions_position_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.transport_trip_positions_position_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: transport_trip_positions_position_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.transport_trip_positions_position_id_seq OWNED BY inventory.transport_trip_positions.position_id;


--
-- Name: trip_assignments; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.trip_assignments (
    assignment_id integer NOT NULL,
    trip_id integer NOT NULL,
    store_id integer NOT NULL,
    invoice_id character varying(50) NOT NULL,
    delivery_sequence integer NOT NULL,
    assignment_status character varying(20) DEFAULT 'assigned'::character varying,
    estimated_arrival_time timestamp without time zone,
    actual_arrival_time timestamp without time zone,
    delivery_notes text,
    assigned_date timestamp without time zone DEFAULT now(),
    assigned_by integer,
    last_updated timestamp without time zone DEFAULT now(),
    updated_by integer,
    CONSTRAINT trip_assignments_assignment_status_check CHECK (((assignment_status)::text = ANY ((ARRAY['assigned'::character varying, 'loaded-out'::character varying, 'completed'::character varying, 'cancelled'::character varying])::text[])))
);


--
-- Name: trip_assignments_assignment_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.trip_assignments_assignment_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: trip_assignments_assignment_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.trip_assignments_assignment_id_seq OWNED BY inventory.trip_assignments.assignment_id;


--
-- Name: tripplannigs; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.tripplannigs (
    city_id integer NOT NULL,
    planning_date date,
    start_time timestamp with time zone
);


--
-- Name: tripplanningsearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.tripplanningsearchview AS
 SELECT t.city_id,
    c.city_name,
    t.planning_date,
    t.start_time,
        CASE
            WHEN ((now() - t.start_time) < '00:01:00'::interval) THEN 'Just now'::text
            WHEN ((now() - t.start_time) < '01:00:00'::interval) THEN concat(EXTRACT(minute FROM (now() - t.start_time)), ' minutes ago')
            WHEN ((now() - t.start_time) < '1 day'::interval) THEN concat(EXTRACT(hour FROM (now() - t.start_time)), ' hours ago')
            WHEN ((now() - t.start_time) < '7 days'::interval) THEN concat(EXTRACT(day FROM (now() - t.start_time)), ' days ago')
            ELSE to_char(t.start_time, 'YYYY-MM-DD HH24:MI'::text)
        END AS relative_time
   FROM (inventory.tripplannigs t
     LEFT JOIN inventory.cities c ON ((t.city_id = c.city_id)));


--
-- Name: usage; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.usage (
    usage_id integer NOT NULL,
    usage_date date NOT NULL,
    category_code text NOT NULL,
    party_id integer NOT NULL,
    item_id integer,
    description text,
    qty numeric(12,2),
    unit text,
    parent_usage_id integer,
    source_type text NOT NULL,
    source_id integer,
    trip_id integer,
    sell_line_id integer,
    quote_line_id integer,
    sell_rate numeric(14,2),
    sell_amount numeric(14,2),
    rate_source text,
    book_amount numeric(14,2),
    book_note text,
    vendor_id integer,
    vehicleid text,
    buy_rate numeric(14,2),
    buy_amount numeric(14,2),
    buy_line_id integer,
    invoice_line_id integer,
    vendor_bill_line_id integer,
    status text DEFAULT 'draft'::text NOT NULL,
    note text,
    created_by text,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    buy_source text,
    CONSTRAINT usage_buy_source_check CHECK ((buy_source = ANY (ARRAY['typed'::text, 'agreement'::text, 'included'::text, 'overage'::text, 'none'::text]))),
    CONSTRAINT usage_rate_source_check CHECK ((rate_source = ANY (ARRAY['agreement'::text, 'quote'::text, 'rate_card'::text, 'sheet'::text, 'actuals'::text, 'manual'::text, 'none'::text]))),
    CONSTRAINT usage_source_type_check CHECK ((source_type = ANY (ARRAY['trip'::text, 'trip_charge'::text, 'sheet_row'::text, 'manual'::text]))),
    CONSTRAINT usage_status_check CHECK ((status = ANY (ARRAY['draft'::text, 'confirmed'::text, 'cancelled'::text])))
);


--
-- Name: TABLE usage; Type: COMMENT; Schema: inventory; Owner: -
--

COMMENT ON TABLE inventory.usage IS 'v2 usage (044): what each customer used, priced; built from trips by services/usage.py';


--
-- Name: usage_usage_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.usage_usage_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: usage_usage_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.usage_usage_id_seq OWNED BY inventory.usage.usage_id;


--
-- Name: vehicle_regn_periods; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.vehicle_regn_periods (
    period_id integer NOT NULL,
    vehicleid character varying NOT NULL,
    regn_no text NOT NULL,
    from_date date NOT NULL,
    to_date date,
    CONSTRAINT vehicle_regn_periods_check CHECK (((to_date IS NULL) OR (to_date >= from_date)))
);


--
-- Name: vehicle_regn_periods_period_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.vehicle_regn_periods_period_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: vehicle_regn_periods_period_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.vehicle_regn_periods_period_id_seq OWNED BY inventory.vehicle_regn_periods.period_id;


--
-- Name: vehicle_types; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.vehicle_types (
    vehicle_type_id integer NOT NULL,
    code text NOT NULL,
    name text NOT NULL,
    payload_kg numeric,
    cft numeric,
    legacy_code text,
    rank integer,
    is_active boolean DEFAULT true NOT NULL
);


--
-- Name: vehicles_vehicleiid_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.vehicles_vehicleiid_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: vehicles_vehicleiid_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.vehicles_vehicleiid_seq OWNED BY inventory.vehicles.vehicleiid;


--
-- Name: vehiclesearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.vehiclesearchview AS
 SELECT city,
    vehicleiid,
    vehicleid,
    vehiclename,
    vehicletype,
    vehiclecapacity,
    vehicleownership
   FROM inventory.vehicles;


--
-- Name: vendor_bill_lines; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.vendor_bill_lines (
    line_id integer NOT NULL,
    bill_id integer NOT NULL,
    line_no integer NOT NULL,
    kind text NOT NULL,
    item_id integer,
    agreement_line_id integer,
    vehicleid character varying,
    description text NOT NULL,
    qty numeric(12,2),
    unit text,
    rate numeric(12,2),
    amount numeric(14,2) NOT NULL,
    CONSTRAINT vendor_bill_lines_kind_check CHECK ((kind = ANY (ARRAY['fee'::text, 'included'::text, 'overage'::text, 'trip'::text, 'extra'::text, 'other'::text])))
);


--
-- Name: vendor_bill_lines_line_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.vendor_bill_lines_line_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: vendor_bill_lines_line_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.vendor_bill_lines_line_id_seq OWNED BY inventory.vendor_bill_lines.line_id;


--
-- Name: vendor_bills_bill_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

CREATE SEQUENCE inventory.vendor_bills_bill_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


--
-- Name: vendor_bills_bill_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: -
--

ALTER SEQUENCE inventory.vendor_bills_bill_id_seq OWNED BY inventory.vendor_bills.bill_id;


--
-- Name: vendor_gps_accounts; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.vendor_gps_accounts (
    party_id integer NOT NULL,
    gps_portal text,
    gps_login text,
    gps_password_enc text,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);


--
-- Name: vendor_ledger; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.vendor_ledger AS
 WITH d AS (
         SELECT vendor_bills.party_id,
            vendor_bills.bill_date AS doc_date,
            'bill'::text AS doc_type,
            vendor_bills.bill_id AS doc_id,
            vendor_bills.bill_no AS doc_no,
            vendor_bills.due_date,
            (0)::numeric AS debit,
            vendor_bills.total AS credit,
            vendor_bills.vendor_bill_no AS ref
           FROM inventory.vendor_bills
          WHERE (vendor_bills.status = 'approved'::text)
        UNION ALL
         SELECT payments.party_id,
            payments.payment_date,
            'payment'::text,
            payments.payment_id,
            payments.payment_no,
            NULL::date,
            payments.amount,
            0,
            payments.reference
           FROM inventory.payments
          WHERE (payments.status = 'active'::text)
        )
 SELECT party_id,
    doc_date,
    doc_type,
    doc_id,
    doc_no,
    due_date,
    debit,
    credit,
    ref,
    sum((credit - debit)) OVER (PARTITION BY party_id ORDER BY doc_date, (doc_type <> 'bill'::text), doc_id) AS balance
   FROM d;


--
-- Name: vendors; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.vendors AS
 SELECT p.party_id AS vendor_id,
    p.code AS vendor_code,
    p.name,
    COALESCE(p.vendor_kind, 'transporter'::text) AS kind,
    COALESCE(p.gst_registered, true) AS registered,
    p.gstin,
    p.pan,
    p.contact_name,
    p.phone,
    p.city_id,
    g.gps_portal,
    g.gps_login,
    g.gps_password_enc,
    p.active,
    p.created_at
   FROM (inventory.parties p
     LEFT JOIN inventory.vendor_gps_accounts g ON ((g.party_id = p.party_id)))
  WHERE (p.party_type = ANY (ARRAY['vendor'::text, 'both'::text]));


--
-- Name: VIEW vendors; Type: COMMENT; Schema: inventory; Owner: -
--

COMMENT ON VIEW inventory.vendors IS 'v2 compatibility: vendors in parties (+ vendor_gps_accounts). Dropped once all code reads parties.';


--
-- Name: warehouseattachmentmaps_warehouse_attachment_iid_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

ALTER TABLE inventory.warehouseattachmentmaps ALTER COLUMN warehouse_attachment_iid ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME inventory.warehouseattachmentmaps_warehouse_attachment_iid_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: warehouseorderdetails; Type: TABLE; Schema: inventory; Owner: -
--

CREATE TABLE inventory.warehouseorderdetails (
    wh_order_detail_id integer NOT NULL,
    wh_order_id integer,
    product_id integer,
    planned_qty integer,
    actual_qty bigint,
    batch_code character varying(45) DEFAULT NULL::character varying,
    mfg_date date,
    exp_date date,
    linked_primary_order_id integer,
    linked_secondary_order_id integer
);


--
-- Name: warehouseorderdetails_wh_order_detail_id_seq; Type: SEQUENCE; Schema: inventory; Owner: -
--

ALTER TABLE inventory.warehouseorderdetails ALTER COLUMN wh_order_detail_id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME inventory.warehouseorderdetails_wh_order_detail_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: warehouseorderdetailssearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.warehouseorderdetailssearchview AS
 SELECT prd.product_id,
    prd.product_name,
    sum(ord.qty) AS quantity
   FROM ((inventory.secondaryorderdetails ord
     LEFT JOIN inventory.products prd ON ((prd.product_id = ord.product_id)))
     LEFT JOIN inventory.secondaryorders sec ON ((sec.order_no = ord.order_no)))
  WHERE (((sec.order_status)::text = 'Planned'::text) OR ((sec.order_status)::text = 'planned'::text))
  GROUP BY prd.product_id, prd.product_name;


--
-- Name: warehouseordersearch; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.warehouseordersearch AS
 SELECT tp.assigned_driver,
    wo.wh_order_status,
    emp.loginid
   FROM ((inventory.warehouseorders wo
     LEFT JOIN inventory.trips tp ON ((wo.trip_id = tp.trip_id)))
     LEFT JOIN hr.employees emp ON ((emp.employeeiid = tp.assigned_driver)));


--
-- Name: warehouseorderstorewisesummary; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.warehouseorderstorewisesummary AS
 SELECT st.store_id,
    st.store_name,
    ord.order_status,
    emp.loginid,
    count(*) AS order_count
   FROM (((inventory.secondaryorders ord
     LEFT JOIN inventory.stores st ON ((ord.store_id = st.store_id)))
     LEFT JOIN inventory.trips trp ON ((trp.trip_id = ord.trip_assigned)))
     LEFT JOIN hr.employees emp ON ((emp.employeeiid = trp.assigned_driver)))
  GROUP BY st.store_id, st.store_name, emp.loginid, ord.order_status;


--
-- Name: warehouseordersummary; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.warehouseordersummary AS
 SELECT tp.assigned_driver,
    emp.loginid,
    wo.primary_order_status AS wh_order_status,
    count(*) AS order_count
   FROM ((inventory.primaryorders wo
     LEFT JOIN inventory.trips tp ON ((wo.trip_assigned = tp.trip_id)))
     LEFT JOIN hr.employees emp ON ((emp.employeeiid = tp.assigned_driver)))
  GROUP BY tp.assigned_driver, wo.primary_order_status, emp.loginid;


--
-- Name: warehouseorderwarehousewisesummary; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.warehouseorderwarehousewisesummary AS
 SELECT wr.warehouse_id,
    wr.warehouse_name,
    emp.loginid,
    ord.primary_order_status,
    count(*) AS order_count
   FROM (((inventory.primaryorders ord
     LEFT JOIN inventory.warehouses wr ON ((wr.warehouse_id = ord.origin_wh_id)))
     LEFT JOIN inventory.trips trp ON ((trp.trip_id = ord.trip_assigned)))
     LEFT JOIN hr.employees emp ON ((emp.employeeiid = trp.assigned_driver)))
  GROUP BY wr.warehouse_id, wr.warehouse_name, emp.loginid, ord.primary_order_status;


--
-- Name: warehousesearchview; Type: VIEW; Schema: inventory; Owner: -
--

CREATE VIEW inventory.warehousesearchview AS
 SELECT w.warehouse_id,
    w.warehouse_name,
    w.wh_type,
    c.city_name AS warehouse_parent_city,
    c.city_name,
    b.name AS brand_name
   FROM ((inventory.warehouses w
     LEFT JOIN inventory.cities c ON ((w.warehouse_parent_city_id = c.city_id)))
     LEFT JOIN inventory.parties b ON ((w.brand_id = b.party_id)));


--
-- Name: agreement_line_prices price_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.agreement_line_prices ALTER COLUMN price_id SET DEFAULT nextval('inventory.agreement_line_prices_price_id_seq'::regclass);


--
-- Name: agreement_lines line_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.agreement_lines ALTER COLUMN line_id SET DEFAULT nextval('inventory.agreement_lines_line_id_seq'::regclass);


--
-- Name: agreement_lines line_no; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.agreement_lines ALTER COLUMN line_no SET DEFAULT nextval('inventory.agreement_line_no_seq'::regclass);


--
-- Name: agreements agreement_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.agreements ALTER COLUMN agreement_id SET DEFAULT nextval('inventory.agreements_agreement_id_seq'::regclass);


--
-- Name: appusers user_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.appusers ALTER COLUMN user_id SET DEFAULT nextval('inventory.appusers_user_id_seq'::regclass);


--
-- Name: assistant_audit_log id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.assistant_audit_log ALTER COLUMN id SET DEFAULT nextval('inventory.assistant_audit_log_id_seq'::regclass);


--
-- Name: bill_allocations allocation_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.bill_allocations ALTER COLUMN allocation_id SET DEFAULT nextval('inventory.bill_allocations_allocation_id_seq'::regclass);


--
-- Name: colo_trip_stops stop_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trip_stops ALTER COLUMN stop_id SET DEFAULT nextval('inventory.colo_trip_stops_stop_id_seq'::regclass);


--
-- Name: colo_trips trip_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trips ALTER COLUMN trip_id SET DEFAULT nextval('inventory.colo_trips_trip_id_seq'::regclass);


--
-- Name: credit_note_lines line_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.credit_note_lines ALTER COLUMN line_id SET DEFAULT nextval('inventory.credit_note_lines_line_id_seq'::regclass);


--
-- Name: credit_notes credit_note_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.credit_notes ALTER COLUMN credit_note_id SET DEFAULT nextval('inventory.credit_notes_credit_note_id_seq'::regclass);


--
-- Name: drivers driver_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.drivers ALTER COLUMN driver_id SET DEFAULT nextval('inventory.drivers_driver_id_seq'::regclass);


--
-- Name: invoice_allocations allocation_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.invoice_allocations ALTER COLUMN allocation_id SET DEFAULT nextval('inventory.invoice_allocations_allocation_id_seq'::regclass);


--
-- Name: invoice_lines line_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.invoice_lines ALTER COLUMN line_id SET DEFAULT nextval('inventory.invoice_lines_line_id_seq'::regclass);


--
-- Name: invoices invoice_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.invoices ALTER COLUMN invoice_id SET DEFAULT nextval('inventory.invoices_invoice_id_seq'::regclass);


--
-- Name: items item_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.items ALTER COLUMN item_id SET DEFAULT nextval('inventory.items_item_id_seq'::regclass);


--
-- Name: party_contacts contact_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.party_contacts ALTER COLUMN contact_id SET DEFAULT nextval('inventory.party_contacts_contact_id_seq'::regclass);


--
-- Name: payments payment_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.payments ALTER COLUMN payment_id SET DEFAULT nextval('inventory.payments_payment_id_seq'::regclass);


--
-- Name: planning_rules rule_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.planning_rules ALTER COLUMN rule_id SET DEFAULT nextval('inventory.planning_rules_rule_id_seq'::regclass);


--
-- Name: rate_card rate_card_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.rate_card ALTER COLUMN rate_card_id SET DEFAULT nextval('inventory.rate_card_rate_card_id_seq'::regclass);


--
-- Name: receipts receipt_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.receipts ALTER COLUMN receipt_id SET DEFAULT nextval('inventory.receipts_receipt_id_seq'::regclass);


--
-- Name: sync_history id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.sync_history ALTER COLUMN id SET DEFAULT nextval('inventory.sync_history_id_seq'::regclass);


--
-- Name: transport_alerts alert_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_alerts ALTER COLUMN alert_id SET DEFAULT nextval('inventory.transport_alerts_alert_id_seq'::regclass);


--
-- Name: transport_documents document_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_documents ALTER COLUMN document_id SET DEFAULT nextval('inventory.transport_documents_document_id_seq'::regclass);


--
-- Name: transport_quote_history history_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_quote_history ALTER COLUMN history_id SET DEFAULT nextval('inventory.transport_quote_history_history_id_seq'::regclass);


--
-- Name: transport_quote_lines line_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_quote_lines ALTER COLUMN line_id SET DEFAULT nextval('inventory.transport_quote_lines_line_id_seq'::regclass);


--
-- Name: transport_quotes quote_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_quotes ALTER COLUMN quote_id SET DEFAULT nextval('inventory.transport_quotes_quote_id_seq'::regclass);


--
-- Name: transport_rate_decisions decision_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_rate_decisions ALTER COLUMN decision_id SET DEFAULT nextval('inventory.transport_rate_decisions_decision_id_seq'::regclass);


--
-- Name: transport_trip_charges charge_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_trip_charges ALTER COLUMN charge_id SET DEFAULT nextval('inventory.transport_trip_charges_charge_id_seq'::regclass);


--
-- Name: transport_trip_positions position_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_trip_positions ALTER COLUMN position_id SET DEFAULT nextval('inventory.transport_trip_positions_position_id_seq'::regclass);


--
-- Name: trip_assignments assignment_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.trip_assignments ALTER COLUMN assignment_id SET DEFAULT nextval('inventory.trip_assignments_assignment_id_seq'::regclass);


--
-- Name: usage usage_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.usage ALTER COLUMN usage_id SET DEFAULT nextval('inventory.usage_usage_id_seq'::regclass);


--
-- Name: vehicle_regn_periods period_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vehicle_regn_periods ALTER COLUMN period_id SET DEFAULT nextval('inventory.vehicle_regn_periods_period_id_seq'::regclass);


--
-- Name: vehicles vehicleiid; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vehicles ALTER COLUMN vehicleiid SET DEFAULT nextval('inventory.vehicles_vehicleiid_seq'::regclass);


--
-- Name: vendor_bill_lines line_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vendor_bill_lines ALTER COLUMN line_id SET DEFAULT nextval('inventory.vendor_bill_lines_line_id_seq'::regclass);


--
-- Name: vendor_bills bill_id; Type: DEFAULT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vendor_bills ALTER COLUMN bill_id SET DEFAULT nextval('inventory.vendor_bills_bill_id_seq'::regclass);


--
-- Name: agreement_line_prices agreement_line_prices_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.agreement_line_prices
    ADD CONSTRAINT agreement_line_prices_pkey PRIMARY KEY (price_id);


--
-- Name: agreement_lines agreement_lines_line_no_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.agreement_lines
    ADD CONSTRAINT agreement_lines_line_no_key UNIQUE (line_no);


--
-- Name: agreement_lines agreement_lines_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.agreement_lines
    ADD CONSTRAINT agreement_lines_pkey PRIMARY KEY (line_id);


--
-- Name: agreements agreements_code_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.agreements
    ADD CONSTRAINT agreements_code_key UNIQUE (code);


--
-- Name: agreements agreements_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.agreements
    ADD CONSTRAINT agreements_pkey PRIMARY KEY (agreement_id);


--
-- Name: appusers appusers_email_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.appusers
    ADD CONSTRAINT appusers_email_key UNIQUE (email);


--
-- Name: appusers appusers_firebase_uid_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.appusers
    ADD CONSTRAINT appusers_firebase_uid_key UNIQUE (firebase_uid);


--
-- Name: appusers appusers_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.appusers
    ADD CONSTRAINT appusers_pkey PRIMARY KEY (user_id);


--
-- Name: assistant_audit_log assistant_audit_log_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.assistant_audit_log
    ADD CONSTRAINT assistant_audit_log_pkey PRIMARY KEY (id);


--
-- Name: bill_allocations bill_allocations_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.bill_allocations
    ADD CONSTRAINT bill_allocations_pkey PRIMARY KEY (allocation_id);


--
-- Name: parties brand_id_unique; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.parties
    ADD CONSTRAINT brand_id_unique UNIQUE (party_id);


--
-- Name: colo_login_roles colo_login_roles_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_login_roles
    ADD CONSTRAINT colo_login_roles_pkey PRIMARY KEY (login_id, role_code);


--
-- Name: colo_roles colo_roles_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_roles
    ADD CONSTRAINT colo_roles_pkey PRIMARY KEY (role_code);


--
-- Name: credit_note_lines credit_note_lines_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.credit_note_lines
    ADD CONSTRAINT credit_note_lines_pkey PRIMARY KEY (line_id);


--
-- Name: credit_notes credit_notes_cn_no_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.credit_notes
    ADD CONSTRAINT credit_notes_cn_no_key UNIQUE (cn_no);


--
-- Name: credit_notes credit_notes_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.credit_notes
    ADD CONSTRAINT credit_notes_pkey PRIMARY KEY (credit_note_id);


--
-- Name: drivers drivers_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.drivers
    ADD CONSTRAINT drivers_pkey PRIMARY KEY (driver_id);


--
-- Name: etl_id_map etl_id_map_entity_colo_id_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.etl_id_map
    ADD CONSTRAINT etl_id_map_entity_colo_id_key UNIQUE (entity, colo_id);


--
-- Name: etl_id_map etl_id_map_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.etl_id_map
    ADD CONSTRAINT etl_id_map_pkey PRIMARY KEY (entity, live_id);


--
-- Name: file_dumps files_dump_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.file_dumps
    ADD CONSTRAINT files_dump_pkey PRIMARY KEY (file_id);


--
-- Name: invoice_allocations invoice_allocations_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.invoice_allocations
    ADD CONSTRAINT invoice_allocations_pkey PRIMARY KEY (allocation_id);


--
-- Name: invoice_lines invoice_lines_invoice_id_line_no_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.invoice_lines
    ADD CONSTRAINT invoice_lines_invoice_id_line_no_key UNIQUE (invoice_id, line_no);


--
-- Name: invoice_lines invoice_lines_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.invoice_lines
    ADD CONSTRAINT invoice_lines_pkey PRIMARY KEY (line_id);


--
-- Name: invoices invoices_invoice_no_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.invoices
    ADD CONSTRAINT invoices_invoice_no_key UNIQUE (invoice_no);


--
-- Name: invoices invoices_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.invoices
    ADD CONSTRAINT invoices_pkey PRIMARY KEY (invoice_id);


--
-- Name: item_addons item_addons_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.item_addons
    ADD CONSTRAINT item_addons_pkey PRIMARY KEY (main_item_id, addon_item_id);


--
-- Name: items items_code_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.items
    ADD CONSTRAINT items_code_key UNIQUE (code);


--
-- Name: items items_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.items
    ADD CONSTRAINT items_pkey PRIMARY KEY (item_id);


--
-- Name: location_types location_types_code_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.location_types
    ADD CONSTRAINT location_types_code_key UNIQUE (code);


--
-- Name: location_types location_types_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.location_types
    ADD CONSTRAINT location_types_pkey PRIMARY KEY (location_type_id);


--
-- Name: lookups lookups_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.lookups
    ADD CONSTRAINT lookups_pkey PRIMARY KEY (kind, code);


--
-- Name: number_series number_series_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.number_series
    ADD CONSTRAINT number_series_pkey PRIMARY KEY (doc_type, fy);


--
-- Name: party_contacts party_contacts_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.party_contacts
    ADD CONSTRAINT party_contacts_pkey PRIMARY KEY (contact_id);


--
-- Name: party_contacts party_contacts_portal_login_id_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.party_contacts
    ADD CONSTRAINT party_contacts_portal_login_id_key UNIQUE (portal_login_id);


--
-- Name: payments payments_payment_no_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.payments
    ADD CONSTRAINT payments_payment_no_key UNIQUE (payment_no);


--
-- Name: payments payments_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.payments
    ADD CONSTRAINT payments_pkey PRIMARY KEY (payment_id);


--
-- Name: parties pk_brands; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.parties
    ADD CONSTRAINT pk_brands PRIMARY KEY (party_id);


--
-- Name: brandstoremapping pk_brandstoremapping; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.brandstoremapping
    ADD CONSTRAINT pk_brandstoremapping PRIMARY KEY (sr_no);


--
-- Name: cities pk_cities; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.cities
    ADD CONSTRAINT pk_cities PRIMARY KEY (city_id);


--
-- Name: city_trip_dates pk_city_trip_id; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.city_trip_dates
    ADD CONSTRAINT pk_city_trip_id PRIMARY KEY (city_trip_id);


--
-- Name: inventories pk_inventories; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.inventories
    ADD CONSTRAINT pk_inventories PRIMARY KEY (inventory_id);


--
-- Name: inventoryjournal pk_inventoryjournal; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.inventoryjournal
    ADD CONSTRAINT pk_inventoryjournal PRIMARY KEY (journal_no);


--
-- Name: order_counter pk_order_counter; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.order_counter
    ADD CONSTRAINT pk_order_counter PRIMARY KEY ("row");


--
-- Name: orderjournal pk_orderjournal; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.orderjournal
    ADD CONSTRAINT pk_orderjournal PRIMARY KEY (journal_no);


--
-- Name: primaryorderdetails pk_primaryorderdetails; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.primaryorderdetails
    ADD CONSTRAINT pk_primaryorderdetails PRIMARY KEY (primary_order_detail_id);


--
-- Name: primaryorders pk_primaryorders; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.primaryorders
    ADD CONSTRAINT pk_primaryorders PRIMARY KEY (primary_order_id);


--
-- Name: products pk_products; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.products
    ADD CONSTRAINT pk_products PRIMARY KEY (product_id);


--
-- Name: secondaryorderdetails pk_secondaryorderdetails; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.secondaryorderdetails
    ADD CONSTRAINT pk_secondaryorderdetails PRIMARY KEY (order_detail_no);


--
-- Name: secondaryorders pk_secondaryorders; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.secondaryorders
    ADD CONSTRAINT pk_secondaryorders PRIMARY KEY (order_no);


--
-- Name: stores pk_stores; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.stores
    ADD CONSTRAINT pk_stores PRIMARY KEY (store_id);


--
-- Name: trips pk_trips; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.trips
    ADD CONSTRAINT pk_trips PRIMARY KEY (trip_id);


--
-- Name: vehicles pk_vehicles; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vehicles
    ADD CONSTRAINT pk_vehicles PRIMARY KEY (vehicleid);


--
-- Name: warehouseorderdetails pk_warehouseorderdetails; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.warehouseorderdetails
    ADD CONSTRAINT pk_warehouseorderdetails PRIMARY KEY (wh_order_detail_id);


--
-- Name: warehouseorders pk_warehouseorders; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.warehouseorders
    ADD CONSTRAINT pk_warehouseorders PRIMARY KEY (wh_order_id);


--
-- Name: warehouses pk_warehouses; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.warehouses
    ADD CONSTRAINT pk_warehouses PRIMARY KEY (warehouse_id);


--
-- Name: planning_rules planning_rules_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.planning_rules
    ADD CONSTRAINT planning_rules_pkey PRIMARY KEY (rule_id);


--
-- Name: primaryattachmentmaps primaryattachmentmaps_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.primaryattachmentmaps
    ADD CONSTRAINT primaryattachmentmaps_pkey PRIMARY KEY (primary_attachment_iid);


--
-- Name: rate_card rate_card_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.rate_card
    ADD CONSTRAINT rate_card_pkey PRIMARY KEY (rate_card_id);


--
-- Name: receipts receipts_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.receipts
    ADD CONSTRAINT receipts_pkey PRIMARY KEY (receipt_id);


--
-- Name: receipts receipts_receipt_no_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.receipts
    ADD CONSTRAINT receipts_receipt_no_key UNIQUE (receipt_no);


--
-- Name: registrations registrations_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.registrations
    ADD CONSTRAINT registrations_pkey PRIMARY KEY (regn_no);


--
-- Name: secondaryattachmentmaps secondaryattachmentmaps_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.secondaryattachmentmaps
    ADD CONSTRAINT secondaryattachmentmaps_pkey PRIMARY KEY (secondary_attachment_iid);


--
-- Name: service_categories service_categories_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.service_categories
    ADD CONSTRAINT service_categories_pkey PRIMARY KEY (category_code);


--
-- Name: settings settings_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.settings
    ADD CONSTRAINT settings_pkey PRIMARY KEY (setting_code);


--
-- Name: brandstoremapping sr_no_unique; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.brandstoremapping
    ADD CONSTRAINT sr_no_unique UNIQUE (sr_no);


--
-- Name: status_codes status_codes_entity_code_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.status_codes
    ADD CONSTRAINT status_codes_entity_code_key UNIQUE (entity, code);


--
-- Name: status_codes status_codes_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.status_codes
    ADD CONSTRAINT status_codes_pkey PRIMARY KEY (entity, status_id);


--
-- Name: status_text_map status_text_map_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.status_text_map
    ADD CONSTRAINT status_text_map_pkey PRIMARY KEY (entity, text_value);


--
-- Name: store_geocodes store_geocodes_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.store_geocodes
    ADD CONSTRAINT store_geocodes_pkey PRIMARY KEY (store_id);


--
-- Name: sync_history sync_history_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.sync_history
    ADD CONSTRAINT sync_history_pkey PRIMARY KEY (id);


--
-- Name: transport_alerts transport_alerts_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_alerts
    ADD CONSTRAINT transport_alerts_pkey PRIMARY KEY (alert_id);


--
-- Name: transport_documents transport_documents_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_documents
    ADD CONSTRAINT transport_documents_pkey PRIMARY KEY (document_id);


--
-- Name: transport_quote_history transport_quote_history_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_quote_history
    ADD CONSTRAINT transport_quote_history_pkey PRIMARY KEY (history_id);


--
-- Name: transport_quote_history transport_quote_history_quote_id_version_no_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_quote_history
    ADD CONSTRAINT transport_quote_history_quote_id_version_no_key UNIQUE (quote_id, version_no);


--
-- Name: transport_quote_lines transport_quote_lines_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_quote_lines
    ADD CONSTRAINT transport_quote_lines_pkey PRIMARY KEY (line_id);


--
-- Name: transport_quote_lines transport_quote_lines_quote_id_line_no_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_quote_lines
    ADD CONSTRAINT transport_quote_lines_quote_id_line_no_key UNIQUE (quote_id, line_no);


--
-- Name: transport_quotes transport_quotes_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_quotes
    ADD CONSTRAINT transport_quotes_pkey PRIMARY KEY (quote_id);


--
-- Name: transport_quotes transport_quotes_quote_no_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_quotes
    ADD CONSTRAINT transport_quotes_quote_no_key UNIQUE (quote_no);


--
-- Name: transport_rate_decisions transport_rate_decisions_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_rate_decisions
    ADD CONSTRAINT transport_rate_decisions_pkey PRIMARY KEY (decision_id);


--
-- Name: transport_trip_charges transport_trip_charges_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_trip_charges
    ADD CONSTRAINT transport_trip_charges_pkey PRIMARY KEY (charge_id);


--
-- Name: transport_trip_positions transport_trip_positions_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_trip_positions
    ADD CONSTRAINT transport_trip_positions_pkey PRIMARY KEY (position_id);


--
-- Name: colo_trip_stops transport_trip_stops_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trip_stops
    ADD CONSTRAINT transport_trip_stops_pkey PRIMARY KEY (stop_id);


--
-- Name: colo_trip_stops transport_trip_stops_trip_id_seq_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trip_stops
    ADD CONSTRAINT transport_trip_stops_trip_id_seq_key UNIQUE (trip_id, seq);


--
-- Name: colo_trips transport_trips_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trips
    ADD CONSTRAINT transport_trips_pkey PRIMARY KEY (trip_id);


--
-- Name: colo_trips transport_trips_trip_no_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trips
    ADD CONSTRAINT transport_trips_trip_no_key UNIQUE (trip_no);


--
-- Name: trip_assignments trip_assignments_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.trip_assignments
    ADD CONSTRAINT trip_assignments_pkey PRIMARY KEY (assignment_id);


--
-- Name: usage usage_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.usage
    ADD CONSTRAINT usage_pkey PRIMARY KEY (usage_id);


--
-- Name: vehicle_regn_periods vehicle_regn_periods_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vehicle_regn_periods
    ADD CONSTRAINT vehicle_regn_periods_pkey PRIMARY KEY (period_id);


--
-- Name: vehicle_types vehicle_types_code_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vehicle_types
    ADD CONSTRAINT vehicle_types_code_key UNIQUE (code);


--
-- Name: vehicle_types vehicle_types_legacy_code_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vehicle_types
    ADD CONSTRAINT vehicle_types_legacy_code_key UNIQUE (legacy_code);


--
-- Name: vehicle_types vehicle_types_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vehicle_types
    ADD CONSTRAINT vehicle_types_pkey PRIMARY KEY (vehicle_type_id);


--
-- Name: vendor_bill_lines vendor_bill_lines_bill_id_line_no_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vendor_bill_lines
    ADD CONSTRAINT vendor_bill_lines_bill_id_line_no_key UNIQUE (bill_id, line_no);


--
-- Name: vendor_bill_lines vendor_bill_lines_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vendor_bill_lines
    ADD CONSTRAINT vendor_bill_lines_pkey PRIMARY KEY (line_id);


--
-- Name: vendor_bills vendor_bills_bill_no_key; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vendor_bills
    ADD CONSTRAINT vendor_bills_bill_no_key UNIQUE (bill_no);


--
-- Name: vendor_bills vendor_bills_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vendor_bills
    ADD CONSTRAINT vendor_bills_pkey PRIMARY KEY (bill_id);


--
-- Name: vendor_gps_accounts vendor_gps_accounts_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vendor_gps_accounts
    ADD CONSTRAINT vendor_gps_accounts_pkey PRIMARY KEY (party_id);


--
-- Name: warehouseattachmentmaps warehouseattachmentmaps_pkey; Type: CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.warehouseattachmentmaps
    ADD CONSTRAINT warehouseattachmentmaps_pkey PRIMARY KEY (warehouse_attachment_iid);


--
-- Name: agreement_line_prices_line; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX agreement_line_prices_line ON inventory.agreement_line_prices USING btree (line_id, from_date);


--
-- Name: agreement_lines_agreement; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX agreement_lines_agreement ON inventory.agreement_lines USING btree (agreement_id);


--
-- Name: agreements_party; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX agreements_party ON inventory.agreements USING btree (party_id);


--
-- Name: brands_customer_code_key; Type: INDEX; Schema: inventory; Owner: -
--

CREATE UNIQUE INDEX brands_customer_code_key ON inventory.parties USING btree (code) WHERE (code IS NOT NULL);


--
-- Name: colo_trip_stops_order; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX colo_trip_stops_order ON inventory.colo_trip_stops USING btree (order_no);


--
-- Name: colo_trips_date; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX colo_trips_date ON inventory.colo_trips USING btree (trip_date);


--
-- Name: colo_trips_source; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX colo_trips_source ON inventory.colo_trips USING btree (source, kind);


--
-- Name: colo_trips_vehicle; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX colo_trips_vehicle ON inventory.colo_trips USING btree (trip_vehicle_id, trip_date);


--
-- Name: drivers_phone_uq; Type: INDEX; Schema: inventory; Owner: -
--

CREATE UNIQUE INDEX drivers_phone_uq ON inventory.drivers USING btree (phone);


--
-- Name: fki_fk_assigned_driver; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX fki_fk_assigned_driver ON inventory.trips USING btree (assigned_driver);


--
-- Name: fki_fk_city_id; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX fki_fk_city_id ON inventory.tripplannigs USING btree (city_id);


--
-- Name: fki_fk_linked_primary_order_id; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX fki_fk_linked_primary_order_id ON inventory.warehouseorders USING btree (linked_primary_order_id);


--
-- Name: fki_fk_linked_secondary_order_id; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX fki_fk_linked_secondary_order_id ON inventory.warehouseorders USING btree (linked_secondary_order_id);


--
-- Name: fki_fk_primary_order_id; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX fki_fk_primary_order_id ON inventory.primaryattachmentmaps USING btree (primary_order_id);


--
-- Name: fki_fk_primaryorders_trip; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX fki_fk_primaryorders_trip ON inventory.primaryorders USING btree (trip_assigned);


--
-- Name: fki_fk_secondary_order_no; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX fki_fk_secondary_order_no ON inventory.secondaryattachmentmaps USING btree (secondary_order_no);


--
-- Name: fki_fk_secondaryorderdetails_secondaryorder; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX fki_fk_secondaryorderdetails_secondaryorder ON inventory.secondaryorderdetails USING btree (order_no);


--
-- Name: fki_fk_secondaryorders_city; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX fki_fk_secondaryorders_city ON inventory.secondaryorders USING btree (order_city_id);


--
-- Name: fki_fk_secondaryorders_trip; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX fki_fk_secondaryorders_trip ON inventory.secondaryorders USING btree (trip_assigned);


--
-- Name: fki_fk_store_city; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX fki_fk_store_city ON inventory.stores USING btree (city_id);


--
-- Name: fki_fk_vehicle_city; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX fki_fk_vehicle_city ON inventory.vehicles USING btree (city_id);


--
-- Name: fki_fk_warehouse_city; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX fki_fk_warehouse_city ON inventory.warehouses USING btree (warehouse_parent_city_id);


--
-- Name: fki_fk_warehouseorderdetails_wh_order; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX fki_fk_warehouseorderdetails_wh_order ON inventory.warehouseorderdetails USING btree (wh_order_id);


--
-- Name: idx_appusers_active; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX idx_appusers_active ON inventory.appusers USING btree (is_active);


--
-- Name: idx_appusers_city; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX idx_appusers_city ON inventory.appusers USING btree (city);


--
-- Name: idx_appusers_email; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX idx_appusers_email ON inventory.appusers USING btree (email);


--
-- Name: idx_appusers_role; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX idx_appusers_role ON inventory.appusers USING btree (role);


--
-- Name: idx_appusers_warehouse_id; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX idx_appusers_warehouse_id ON inventory.appusers USING btree (warehouse_id);


--
-- Name: idx_primaryorders_status_id; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX idx_primaryorders_status_id ON inventory.primaryorders USING btree (status_id);


--
-- Name: idx_secondaryorders_delivered_time; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX idx_secondaryorders_delivered_time ON inventory.secondaryorders USING btree (delivered_time) WHERE (delivered_time IS NOT NULL);


--
-- Name: idx_secondaryorders_status_id; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX idx_secondaryorders_status_id ON inventory.secondaryorders USING btree (status_id);


--
-- Name: idx_stores_google_place_id; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX idx_stores_google_place_id ON inventory.stores USING btree (google_place_id);


--
-- Name: idx_trip_assignments_sequence; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX idx_trip_assignments_sequence ON inventory.trip_assignments USING btree (trip_id, delivery_sequence);


--
-- Name: idx_trip_assignments_status; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX idx_trip_assignments_status ON inventory.trip_assignments USING btree (assignment_status);


--
-- Name: idx_trip_assignments_trip_id; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX idx_trip_assignments_trip_id ON inventory.trip_assignments USING btree (trip_id);


--
-- Name: idx_trips_status_id; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX idx_trips_status_id ON inventory.trips USING btree (status_id);


--
-- Name: invoice_allocations_invoice; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX invoice_allocations_invoice ON inventory.invoice_allocations USING btree (invoice_id);


--
-- Name: invoices_party; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX invoices_party ON inventory.invoices USING btree (party_id, invoice_date);


--
-- Name: party_contacts_party_idx; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX party_contacts_party_idx ON inventory.party_contacts USING btree (party_id);


--
-- Name: rate_card_item_city; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX rate_card_item_city ON inventory.rate_card USING btree (item_id, city_id);


--
-- Name: store_geocodes_confidence_idx; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX store_geocodes_confidence_idx ON inventory.store_geocodes USING btree (confidence);


--
-- Name: stores_warehouse_uq; Type: INDEX; Schema: inventory; Owner: -
--

CREATE UNIQUE INDEX stores_warehouse_uq ON inventory.stores USING btree (warehouse_id) WHERE (warehouse_id IS NOT NULL);


--
-- Name: transport_trip_positions_trip_idx; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX transport_trip_positions_trip_idx ON inventory.transport_trip_positions USING btree (trip_id, at);


--
-- Name: transport_trips_stage_idx; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX transport_trips_stage_idx ON inventory.colo_trips USING btree (stage, rate_approval);


--
-- Name: trips_warehouse_idx; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX trips_warehouse_idx ON inventory.trips USING btree (warehouse_id);


--
-- Name: usage_parent; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX usage_parent ON inventory.usage USING btree (parent_usage_id);


--
-- Name: usage_party_date; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX usage_party_date ON inventory.usage USING btree (party_id, usage_date);


--
-- Name: usage_trip; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX usage_trip ON inventory.usage USING btree (trip_id);


--
-- Name: vehicle_regn_periods_open_regn; Type: INDEX; Schema: inventory; Owner: -
--

CREATE UNIQUE INDEX vehicle_regn_periods_open_regn ON inventory.vehicle_regn_periods USING btree (regn_no) WHERE (to_date IS NULL);


--
-- Name: vehicle_regn_periods_open_vehicle; Type: INDEX; Schema: inventory; Owner: -
--

CREATE UNIQUE INDEX vehicle_regn_periods_open_vehicle ON inventory.vehicle_regn_periods USING btree (vehicleid) WHERE (to_date IS NULL);


--
-- Name: vehicle_regn_periods_vehicle; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX vehicle_regn_periods_vehicle ON inventory.vehicle_regn_periods USING btree (vehicleid, from_date);


--
-- Name: vendor_bills_party; Type: INDEX; Schema: inventory; Owner: -
--

CREATE INDEX vendor_bills_party ON inventory.vendor_bills USING btree (party_id, period_from);


--
-- Name: primaryinwardigsearchview _RETURN; Type: RULE; Schema: inventory; Owner: -
--

CREATE OR REPLACE VIEW inventory.primaryinwardigsearchview AS
 SELECT primaryorders.primary_order_id AS order_id,
    primaryorders.order_number AS primary_order_id,
    w.warehouse_name AS origin_wh_name,
    primaryorders.origin_wh_id,
    w2.warehouse_name AS destination_wh_name,
    primaryorders.destination_wh_id,
    primaryorders.primary_movement_type,
    b.name AS primary_order_brand_name,
    primaryorders.primary_order_brand_id,
    primaryorders.primary_order_planned_date,
    COALESCE(sum(pod.actual_qty), (0)::numeric) AS primary_order_actual_qty,
    primaryorders.primary_order_status,
    primaryorders.primary_order_booking_date,
    primaryorders.primary_order_actual_date,
    primaryorders.trip_assigned,
    COALESCE(attachmentcounts.attachmentcount, (0)::bigint) AS "AttachmentCounts"
   FROM (((((inventory.primaryorders
     LEFT JOIN inventory.warehouses w ON ((w.warehouse_id = primaryorders.origin_wh_id)))
     LEFT JOIN inventory.warehouses w2 ON ((w2.warehouse_id = primaryorders.destination_wh_id)))
     LEFT JOIN inventory.parties b ON ((b.party_id = primaryorders.primary_order_brand_id)))
     LEFT JOIN inventory.primaryorderdetails pod ON ((pod.primary_order_id = primaryorders.primary_order_id)))
     LEFT JOIN ( SELECT primaryattachmentmaps.primary_order_id,
            count(*) AS attachmentcount
           FROM inventory.primaryattachmentmaps
          GROUP BY primaryattachmentmaps.primary_order_id) attachmentcounts ON ((attachmentcounts.primary_order_id = primaryorders.primary_order_id)))
  WHERE ((primaryorders.primary_order_status = 'Completed'::text) AND (primaryorders.order_type_name = 'Primary Trip'::text))
  GROUP BY primaryorders.primary_order_id, w.warehouse_name, w2.warehouse_name, b.name, primaryorders.origin_wh_id, primaryorders.destination_wh_id, primaryorders.primary_movement_type, primaryorders.primary_order_brand_id, primaryorders.primary_order_planned_date, primaryorders.primary_order_status, primaryorders.primary_order_booking_date, primaryorders.primary_order_actual_date, primaryorders.trip_assigned, attachmentcounts.attachmentcount;


--
-- Name: agreement_line_prices agreement_line_prices_no_overlap; Type: TRIGGER; Schema: inventory; Owner: -
--

CREATE TRIGGER agreement_line_prices_no_overlap BEFORE INSERT OR UPDATE ON inventory.agreement_line_prices FOR EACH ROW EXECUTE FUNCTION inventory.agreement_line_prices_no_overlap();


--
-- Name: parties parties_state_code; Type: TRIGGER; Schema: inventory; Owner: -
--

CREATE TRIGGER parties_state_code BEFORE INSERT OR UPDATE OF gstin ON inventory.parties FOR EACH ROW EXECUTE FUNCTION inventory.parties_state_code();


--
-- Name: rate_card rate_card_no_overlap; Type: TRIGGER; Schema: inventory; Owner: -
--

CREATE TRIGGER rate_card_no_overlap BEFORE INSERT OR UPDATE ON inventory.rate_card FOR EACH ROW EXECUTE FUNCTION inventory.rate_card_no_overlap();


--
-- Name: vendors vendors_view_write; Type: TRIGGER; Schema: inventory; Owner: -
--

CREATE TRIGGER vendors_view_write INSTEAD OF INSERT OR DELETE OR UPDATE ON inventory.vendors FOR EACH ROW EXECUTE FUNCTION inventory.vendors_view_write();


--
-- Name: agreement_line_prices agreement_line_prices_line_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.agreement_line_prices
    ADD CONSTRAINT agreement_line_prices_line_id_fkey FOREIGN KEY (line_id) REFERENCES inventory.agreement_lines(line_id) ON DELETE CASCADE;


--
-- Name: agreement_lines agreement_lines_agreement_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.agreement_lines
    ADD CONSTRAINT agreement_lines_agreement_id_fkey FOREIGN KEY (agreement_id) REFERENCES inventory.agreements(agreement_id) ON DELETE CASCADE;


--
-- Name: agreement_lines agreement_lines_item_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.agreement_lines
    ADD CONSTRAINT agreement_lines_item_id_fkey FOREIGN KEY (item_id) REFERENCES inventory.items(item_id);


--
-- Name: agreement_lines agreement_lines_parent_line_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.agreement_lines
    ADD CONSTRAINT agreement_lines_parent_line_id_fkey FOREIGN KEY (parent_line_id) REFERENCES inventory.agreement_lines(line_id) ON DELETE CASCADE;


--
-- Name: agreement_lines agreement_lines_vehicleid_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.agreement_lines
    ADD CONSTRAINT agreement_lines_vehicleid_fkey FOREIGN KEY (vehicleid) REFERENCES inventory.vehicles(vehicleid) ON DELETE SET NULL;


--
-- Name: agreements agreements_category_code_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.agreements
    ADD CONSTRAINT agreements_category_code_fkey FOREIGN KEY (category_code) REFERENCES inventory.service_categories(category_code);


--
-- Name: agreements agreements_city_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.agreements
    ADD CONSTRAINT agreements_city_id_fkey FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- Name: agreements agreements_party_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.agreements
    ADD CONSTRAINT agreements_party_id_fkey FOREIGN KEY (party_id) REFERENCES inventory.parties(party_id);


--
-- Name: agreements agreements_warehouse_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.agreements
    ADD CONSTRAINT agreements_warehouse_id_fkey FOREIGN KEY (warehouse_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- Name: appusers appusers_warehouse_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.appusers
    ADD CONSTRAINT appusers_warehouse_id_fkey FOREIGN KEY (warehouse_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- Name: bill_allocations bill_allocations_bill_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.bill_allocations
    ADD CONSTRAINT bill_allocations_bill_id_fkey FOREIGN KEY (bill_id) REFERENCES inventory.vendor_bills(bill_id);


--
-- Name: bill_allocations bill_allocations_payment_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.bill_allocations
    ADD CONSTRAINT bill_allocations_payment_id_fkey FOREIGN KEY (payment_id) REFERENCES inventory.payments(payment_id);


--
-- Name: colo_login_roles colo_login_roles_role_code_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_login_roles
    ADD CONSTRAINT colo_login_roles_role_code_fkey FOREIGN KEY (role_code) REFERENCES inventory.colo_roles(role_code);


--
-- Name: colo_trip_stops colo_trip_stops_brand_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trip_stops
    ADD CONSTRAINT colo_trip_stops_brand_id_fkey FOREIGN KEY (brand_id) REFERENCES inventory.parties(party_id);


--
-- Name: colo_trips colo_trips_agreement_line_fk; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trips
    ADD CONSTRAINT colo_trips_agreement_line_fk FOREIGN KEY (agreement_line_id) REFERENCES inventory.agreement_lines(line_id) ON DELETE SET NULL;


--
-- Name: colo_trips colo_trips_item_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trips
    ADD CONSTRAINT colo_trips_item_id_fkey FOREIGN KEY (item_id) REFERENCES inventory.items(item_id);


--
-- Name: colo_trips colo_trips_vehicle_type_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trips
    ADD CONSTRAINT colo_trips_vehicle_type_id_fkey FOREIGN KEY (vehicle_type_id) REFERENCES inventory.vehicle_types(vehicle_type_id);


--
-- Name: colo_trips colo_trips_warehouse_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trips
    ADD CONSTRAINT colo_trips_warehouse_id_fkey FOREIGN KEY (warehouse_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- Name: credit_note_lines credit_note_lines_credit_note_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.credit_note_lines
    ADD CONSTRAINT credit_note_lines_credit_note_id_fkey FOREIGN KEY (credit_note_id) REFERENCES inventory.credit_notes(credit_note_id) ON DELETE CASCADE;


--
-- Name: credit_note_lines credit_note_lines_invoice_line_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.credit_note_lines
    ADD CONSTRAINT credit_note_lines_invoice_line_id_fkey FOREIGN KEY (invoice_line_id) REFERENCES inventory.invoice_lines(line_id);


--
-- Name: credit_notes credit_notes_invoice_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.credit_notes
    ADD CONSTRAINT credit_notes_invoice_id_fkey FOREIGN KEY (invoice_id) REFERENCES inventory.invoices(invoice_id);


--
-- Name: credit_notes credit_notes_party_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.credit_notes
    ADD CONSTRAINT credit_notes_party_id_fkey FOREIGN KEY (party_id) REFERENCES inventory.parties(party_id);


--
-- Name: drivers drivers_vendor_party_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.drivers
    ADD CONSTRAINT drivers_vendor_party_fkey FOREIGN KEY (vendor_id) REFERENCES inventory.parties(party_id);


--
-- Name: trips fk_assigned_driver; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.trips
    ADD CONSTRAINT fk_assigned_driver FOREIGN KEY (assigned_driver) REFERENCES hr.employees(employeeiid);


--
-- Name: brandstoremapping fk_brandstoremapping_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.brandstoremapping
    ADD CONSTRAINT fk_brandstoremapping_brands FOREIGN KEY (brand_id) REFERENCES inventory.parties(party_id);


--
-- Name: brandstoremapping fk_brandstoremapping_stores; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.brandstoremapping
    ADD CONSTRAINT fk_brandstoremapping_stores FOREIGN KEY (store_id) REFERENCES inventory.stores(store_id);


--
-- Name: tripplannigs fk_city_id; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.tripplannigs
    ADD CONSTRAINT fk_city_id FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- Name: city_trip_dates fk_city_trip_cities; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.city_trip_dates
    ADD CONSTRAINT fk_city_trip_cities FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- Name: inventories fk_inventories_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.inventories
    ADD CONSTRAINT fk_inventories_brands FOREIGN KEY (brand_id) REFERENCES inventory.parties(party_id);


--
-- Name: inventories fk_inventories_products; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.inventories
    ADD CONSTRAINT fk_inventories_products FOREIGN KEY (product_id) REFERENCES inventory.products(product_id);


--
-- Name: inventories fk_inventories_warehouse; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.inventories
    ADD CONSTRAINT fk_inventories_warehouse FOREIGN KEY (warehouse_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- Name: inventoryjournal fk_inventoryjournal_products; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.inventoryjournal
    ADD CONSTRAINT fk_inventoryjournal_products FOREIGN KEY (product_id) REFERENCES inventory.products(product_id);


--
-- Name: inventoryjournal fk_inventoryjournal_warehouses1; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.inventoryjournal
    ADD CONSTRAINT fk_inventoryjournal_warehouses1 FOREIGN KEY (origin_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- Name: inventoryjournal fk_inventoryjournal_warehouses2; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.inventoryjournal
    ADD CONSTRAINT fk_inventoryjournal_warehouses2 FOREIGN KEY (destination_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- Name: warehouseorders fk_linked_primary_order_id; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.warehouseorders
    ADD CONSTRAINT fk_linked_primary_order_id FOREIGN KEY (linked_primary_order_id) REFERENCES inventory.primaryorders(primary_order_id);


--
-- Name: warehouseorders fk_linked_secondary_order_id; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.warehouseorders
    ADD CONSTRAINT fk_linked_secondary_order_id FOREIGN KEY (linked_secondary_order_id) REFERENCES inventory.secondaryorders(order_no);


--
-- Name: primaryattachmentmaps fk_primary_order_id; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.primaryattachmentmaps
    ADD CONSTRAINT fk_primary_order_id FOREIGN KEY (primary_order_id) REFERENCES inventory.primaryorders(primary_order_id);


--
-- Name: primaryorderdetails fk_primaryorderdetails_primaryorders; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.primaryorderdetails
    ADD CONSTRAINT fk_primaryorderdetails_primaryorders FOREIGN KEY (primary_order_id) REFERENCES inventory.primaryorders(primary_order_id);


--
-- Name: primaryorderdetails fk_primaryorderdetails_products; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.primaryorderdetails
    ADD CONSTRAINT fk_primaryorderdetails_products FOREIGN KEY (product_id) REFERENCES inventory.products(product_id);


--
-- Name: primaryorders fk_primaryorders_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.primaryorders
    ADD CONSTRAINT fk_primaryorders_brands FOREIGN KEY (primary_order_brand_id) REFERENCES inventory.parties(party_id);


--
-- Name: primaryorders fk_primaryorders_warehouses1; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.primaryorders
    ADD CONSTRAINT fk_primaryorders_warehouses1 FOREIGN KEY (origin_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- Name: primaryorders fk_primaryorders_warehouses2; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.primaryorders
    ADD CONSTRAINT fk_primaryorders_warehouses2 FOREIGN KEY (destination_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- Name: products fk_products_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.products
    ADD CONSTRAINT fk_products_brands FOREIGN KEY (brand_id) REFERENCES inventory.parties(party_id);


--
-- Name: secondaryattachmentmaps fk_secondary_order_no; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.secondaryattachmentmaps
    ADD CONSTRAINT fk_secondary_order_no FOREIGN KEY (secondary_order_no) REFERENCES inventory.secondaryorders(order_no);


--
-- Name: secondaryorderdetails fk_secondaryorderdetails_products; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.secondaryorderdetails
    ADD CONSTRAINT fk_secondaryorderdetails_products FOREIGN KEY (product_id) REFERENCES inventory.products(product_id);


--
-- Name: secondaryorderdetails fk_secondaryorderdetails_secondaryorder; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.secondaryorderdetails
    ADD CONSTRAINT fk_secondaryorderdetails_secondaryorder FOREIGN KEY (order_no) REFERENCES inventory.secondaryorders(order_no);


--
-- Name: secondaryorders fk_secondaryorders_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.secondaryorders
    ADD CONSTRAINT fk_secondaryorders_brands FOREIGN KEY (order_brand) REFERENCES inventory.parties(party_id);


--
-- Name: secondaryorders fk_secondaryorders_city; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.secondaryorders
    ADD CONSTRAINT fk_secondaryorders_city FOREIGN KEY (order_city_id) REFERENCES inventory.cities(city_id);


--
-- Name: secondaryorders fk_secondaryorders_stores; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.secondaryorders
    ADD CONSTRAINT fk_secondaryorders_stores FOREIGN KEY (store_id) REFERENCES inventory.stores(store_id);


--
-- Name: stores fk_store_city; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.stores
    ADD CONSTRAINT fk_store_city FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- Name: trips fk_trips_vehicles; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.trips
    ADD CONSTRAINT fk_trips_vehicles FOREIGN KEY (trip_vehicle_id) REFERENCES inventory.vehicles(vehicleid);


--
-- Name: vehicles fk_vehicle_city; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vehicles
    ADD CONSTRAINT fk_vehicle_city FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- Name: warehouses fk_warehouse_city; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.warehouses
    ADD CONSTRAINT fk_warehouse_city FOREIGN KEY (warehouse_parent_city_id) REFERENCES inventory.cities(city_id);


--
-- Name: warehouseorderdetails fk_warehouseorderdetails_products; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.warehouseorderdetails
    ADD CONSTRAINT fk_warehouseorderdetails_products FOREIGN KEY (product_id) REFERENCES inventory.products(product_id);


--
-- Name: warehouseorderdetails fk_warehouseorderdetails_wh_order; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.warehouseorderdetails
    ADD CONSTRAINT fk_warehouseorderdetails_wh_order FOREIGN KEY (wh_order_id) REFERENCES inventory.warehouseorders(wh_order_id);


--
-- Name: warehouseorders fk_warehouseorders_warehouses1; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.warehouseorders
    ADD CONSTRAINT fk_warehouseorders_warehouses1 FOREIGN KEY (origin_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- Name: warehouseorders fk_warehouseorders_warehouses2; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.warehouseorders
    ADD CONSTRAINT fk_warehouseorders_warehouses2 FOREIGN KEY (destination_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- Name: warehouses fk_warehouses_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.warehouses
    ADD CONSTRAINT fk_warehouses_brands FOREIGN KEY (brand_id) REFERENCES inventory.parties(party_id);


--
-- Name: warehouseattachmentmaps fk_wh_order_id; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.warehouseattachmentmaps
    ADD CONSTRAINT fk_wh_order_id FOREIGN KEY (wh_order_id) REFERENCES inventory.warehouseorders(wh_order_id);


--
-- Name: invoice_allocations invoice_allocations_credit_note_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.invoice_allocations
    ADD CONSTRAINT invoice_allocations_credit_note_id_fkey FOREIGN KEY (credit_note_id) REFERENCES inventory.credit_notes(credit_note_id) ON DELETE CASCADE;


--
-- Name: invoice_allocations invoice_allocations_invoice_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.invoice_allocations
    ADD CONSTRAINT invoice_allocations_invoice_id_fkey FOREIGN KEY (invoice_id) REFERENCES inventory.invoices(invoice_id);


--
-- Name: invoice_allocations invoice_allocations_receipt_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.invoice_allocations
    ADD CONSTRAINT invoice_allocations_receipt_id_fkey FOREIGN KEY (receipt_id) REFERENCES inventory.receipts(receipt_id) ON DELETE CASCADE;


--
-- Name: invoice_lines invoice_lines_agreement_line_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.invoice_lines
    ADD CONSTRAINT invoice_lines_agreement_line_id_fkey FOREIGN KEY (agreement_line_id) REFERENCES inventory.agreement_lines(line_id) ON DELETE SET NULL;


--
-- Name: invoice_lines invoice_lines_invoice_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.invoice_lines
    ADD CONSTRAINT invoice_lines_invoice_id_fkey FOREIGN KEY (invoice_id) REFERENCES inventory.invoices(invoice_id) ON DELETE CASCADE;


--
-- Name: invoice_lines invoice_lines_item_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.invoice_lines
    ADD CONSTRAINT invoice_lines_item_id_fkey FOREIGN KEY (item_id) REFERENCES inventory.items(item_id);


--
-- Name: invoices invoices_agreement_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.invoices
    ADD CONSTRAINT invoices_agreement_id_fkey FOREIGN KEY (agreement_id) REFERENCES inventory.agreements(agreement_id);


--
-- Name: invoices invoices_category_code_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.invoices
    ADD CONSTRAINT invoices_category_code_fkey FOREIGN KEY (category_code) REFERENCES inventory.service_categories(category_code);


--
-- Name: invoices invoices_party_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.invoices
    ADD CONSTRAINT invoices_party_id_fkey FOREIGN KEY (party_id) REFERENCES inventory.parties(party_id);


--
-- Name: invoices invoices_warehouse_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.invoices
    ADD CONSTRAINT invoices_warehouse_id_fkey FOREIGN KEY (warehouse_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- Name: item_addons item_addons_addon_item_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.item_addons
    ADD CONSTRAINT item_addons_addon_item_id_fkey FOREIGN KEY (addon_item_id) REFERENCES inventory.items(item_id) ON DELETE CASCADE;


--
-- Name: item_addons item_addons_main_item_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.item_addons
    ADD CONSTRAINT item_addons_main_item_id_fkey FOREIGN KEY (main_item_id) REFERENCES inventory.items(item_id) ON DELETE CASCADE;


--
-- Name: items items_category_code_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.items
    ADD CONSTRAINT items_category_code_fkey FOREIGN KEY (category_code) REFERENCES inventory.service_categories(category_code);


--
-- Name: items items_vehicle_type_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.items
    ADD CONSTRAINT items_vehicle_type_id_fkey FOREIGN KEY (vehicle_type_id) REFERENCES inventory.vehicle_types(vehicle_type_id);


--
-- Name: parties parties_city_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.parties
    ADD CONSTRAINT parties_city_id_fkey FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- Name: party_contacts party_contacts_party_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.party_contacts
    ADD CONSTRAINT party_contacts_party_id_fkey FOREIGN KEY (party_id) REFERENCES inventory.parties(party_id) ON DELETE CASCADE;


--
-- Name: payments payments_party_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.payments
    ADD CONSTRAINT payments_party_id_fkey FOREIGN KEY (party_id) REFERENCES inventory.parties(party_id);


--
-- Name: planning_rules planning_rules_warehouse_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.planning_rules
    ADD CONSTRAINT planning_rules_warehouse_id_fkey FOREIGN KEY (warehouse_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- Name: rate_card rate_card_city_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.rate_card
    ADD CONSTRAINT rate_card_city_id_fkey FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- Name: rate_card rate_card_item_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.rate_card
    ADD CONSTRAINT rate_card_item_id_fkey FOREIGN KEY (item_id) REFERENCES inventory.items(item_id);


--
-- Name: rate_card rate_card_vehicle_type_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.rate_card
    ADD CONSTRAINT rate_card_vehicle_type_id_fkey FOREIGN KEY (vehicle_type_id) REFERENCES inventory.vehicle_types(vehicle_type_id);


--
-- Name: receipts receipts_party_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.receipts
    ADD CONSTRAINT receipts_party_id_fkey FOREIGN KEY (party_id) REFERENCES inventory.parties(party_id);


--
-- Name: registrations registrations_owner_party_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.registrations
    ADD CONSTRAINT registrations_owner_party_fkey FOREIGN KEY (owner_vendor_id) REFERENCES inventory.parties(party_id);


--
-- Name: registrations registrations_vehicle_type_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.registrations
    ADD CONSTRAINT registrations_vehicle_type_id_fkey FOREIGN KEY (vehicle_type_id) REFERENCES inventory.vehicle_types(vehicle_type_id);


--
-- Name: status_text_map status_text_map_entity_status_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.status_text_map
    ADD CONSTRAINT status_text_map_entity_status_id_fkey FOREIGN KEY (entity, status_id) REFERENCES inventory.status_codes(entity, status_id);


--
-- Name: stores stores_brand_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.stores
    ADD CONSTRAINT stores_brand_id_fkey FOREIGN KEY (brand_id) REFERENCES inventory.parties(party_id);


--
-- Name: stores stores_location_type_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.stores
    ADD CONSTRAINT stores_location_type_id_fkey FOREIGN KEY (location_type_id) REFERENCES inventory.location_types(location_type_id);


--
-- Name: stores stores_warehouse_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.stores
    ADD CONSTRAINT stores_warehouse_id_fkey FOREIGN KEY (warehouse_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- Name: transport_alerts transport_alerts_quote_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_alerts
    ADD CONSTRAINT transport_alerts_quote_id_fkey FOREIGN KEY (quote_id) REFERENCES inventory.transport_quotes(quote_id) ON DELETE CASCADE;


--
-- Name: transport_alerts transport_alerts_trip_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_alerts
    ADD CONSTRAINT transport_alerts_trip_id_fkey FOREIGN KEY (trip_id) REFERENCES inventory.colo_trips(trip_id) ON DELETE CASCADE;


--
-- Name: transport_documents transport_documents_trip_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_documents
    ADD CONSTRAINT transport_documents_trip_id_fkey FOREIGN KEY (trip_id) REFERENCES inventory.colo_trips(trip_id) ON DELETE CASCADE;


--
-- Name: transport_quote_history transport_quote_history_quote_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_quote_history
    ADD CONSTRAINT transport_quote_history_quote_id_fkey FOREIGN KEY (quote_id) REFERENCES inventory.transport_quotes(quote_id) ON DELETE CASCADE;


--
-- Name: transport_quote_lines transport_quote_lines_agreement_line_fk; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_quote_lines
    ADD CONSTRAINT transport_quote_lines_agreement_line_fk FOREIGN KEY (agreement_line_id) REFERENCES inventory.agreement_lines(line_id) ON DELETE SET NULL;


--
-- Name: transport_quote_lines transport_quote_lines_from_location_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_quote_lines
    ADD CONSTRAINT transport_quote_lines_from_location_id_fkey FOREIGN KEY (from_location_id) REFERENCES inventory.stores(store_id);


--
-- Name: transport_quote_lines transport_quote_lines_item_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_quote_lines
    ADD CONSTRAINT transport_quote_lines_item_id_fkey FOREIGN KEY (item_id) REFERENCES inventory.items(item_id);


--
-- Name: transport_quote_lines transport_quote_lines_quote_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_quote_lines
    ADD CONSTRAINT transport_quote_lines_quote_id_fkey FOREIGN KEY (quote_id) REFERENCES inventory.transport_quotes(quote_id) ON DELETE CASCADE;


--
-- Name: transport_quote_lines transport_quote_lines_rate_card_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_quote_lines
    ADD CONSTRAINT transport_quote_lines_rate_card_id_fkey FOREIGN KEY (rate_card_id) REFERENCES inventory.rate_card(rate_card_id) ON DELETE SET NULL;


--
-- Name: transport_quote_lines transport_quote_lines_to_location_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_quote_lines
    ADD CONSTRAINT transport_quote_lines_to_location_id_fkey FOREIGN KEY (to_location_id) REFERENCES inventory.stores(store_id);


--
-- Name: transport_quote_lines transport_quote_lines_vehicle_type_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_quote_lines
    ADD CONSTRAINT transport_quote_lines_vehicle_type_id_fkey FOREIGN KEY (vehicle_type_id) REFERENCES inventory.vehicle_types(vehicle_type_id);


--
-- Name: transport_quotes transport_quotes_brand_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_quotes
    ADD CONSTRAINT transport_quotes_brand_id_fkey FOREIGN KEY (brand_id) REFERENCES inventory.parties(party_id);


--
-- Name: transport_rate_decisions transport_rate_decisions_trip_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_rate_decisions
    ADD CONSTRAINT transport_rate_decisions_trip_id_fkey FOREIGN KEY (trip_id) REFERENCES inventory.colo_trips(trip_id) ON DELETE CASCADE;


--
-- Name: transport_trip_charges transport_trip_charges_item_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_trip_charges
    ADD CONSTRAINT transport_trip_charges_item_id_fkey FOREIGN KEY (item_id) REFERENCES inventory.items(item_id);


--
-- Name: transport_trip_charges transport_trip_charges_trip_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_trip_charges
    ADD CONSTRAINT transport_trip_charges_trip_id_fkey FOREIGN KEY (trip_id) REFERENCES inventory.colo_trips(trip_id) ON DELETE CASCADE;


--
-- Name: transport_trip_positions transport_trip_positions_trip_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.transport_trip_positions
    ADD CONSTRAINT transport_trip_positions_trip_id_fkey FOREIGN KEY (trip_id) REFERENCES inventory.colo_trips(trip_id) ON DELETE CASCADE;


--
-- Name: colo_trip_stops transport_trip_stops_location_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trip_stops
    ADD CONSTRAINT transport_trip_stops_location_id_fkey FOREIGN KEY (location_id) REFERENCES inventory.stores(store_id);


--
-- Name: colo_trip_stops transport_trip_stops_trip_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trip_stops
    ADD CONSTRAINT transport_trip_stops_trip_id_fkey FOREIGN KEY (trip_id) REFERENCES inventory.colo_trips(trip_id) ON DELETE CASCADE;


--
-- Name: colo_trips transport_trips_brand_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trips
    ADD CONSTRAINT transport_trips_brand_id_fkey FOREIGN KEY (brand_id) REFERENCES inventory.parties(party_id);


--
-- Name: colo_trips transport_trips_city_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trips
    ADD CONSTRAINT transport_trips_city_id_fkey FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- Name: colo_trips transport_trips_driver_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trips
    ADD CONSTRAINT transport_trips_driver_id_fkey FOREIGN KEY (driver_id) REFERENCES inventory.drivers(driver_id);


--
-- Name: colo_trips transport_trips_from_location_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trips
    ADD CONSTRAINT transport_trips_from_location_id_fkey FOREIGN KEY (from_location_id) REFERENCES inventory.stores(store_id);


--
-- Name: colo_trips transport_trips_quote_line_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trips
    ADD CONSTRAINT transport_trips_quote_line_id_fkey FOREIGN KEY (quote_line_id) REFERENCES inventory.transport_quote_lines(line_id);


--
-- Name: colo_trips transport_trips_to_location_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trips
    ADD CONSTRAINT transport_trips_to_location_id_fkey FOREIGN KEY (to_location_id) REFERENCES inventory.stores(store_id);


--
-- Name: colo_trips transport_trips_vendor_party_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.colo_trips
    ADD CONSTRAINT transport_trips_vendor_party_fkey FOREIGN KEY (vendor_id) REFERENCES inventory.parties(party_id);


--
-- Name: trip_assignments trip_assignments_store_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.trip_assignments
    ADD CONSTRAINT trip_assignments_store_id_fkey FOREIGN KEY (store_id) REFERENCES inventory.stores(store_id);


--
-- Name: trip_assignments trip_assignments_trip_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.trip_assignments
    ADD CONSTRAINT trip_assignments_trip_id_fkey FOREIGN KEY (trip_id) REFERENCES inventory.colo_trips(trip_id) ON DELETE CASCADE;


--
-- Name: trips trips_warehouse_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.trips
    ADD CONSTRAINT trips_warehouse_id_fkey FOREIGN KEY (warehouse_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- Name: usage usage_buy_line_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.usage
    ADD CONSTRAINT usage_buy_line_id_fkey FOREIGN KEY (buy_line_id) REFERENCES inventory.agreement_lines(line_id) ON DELETE SET NULL;


--
-- Name: usage usage_category_code_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.usage
    ADD CONSTRAINT usage_category_code_fkey FOREIGN KEY (category_code) REFERENCES inventory.service_categories(category_code);


--
-- Name: usage usage_invoice_line_fk; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.usage
    ADD CONSTRAINT usage_invoice_line_fk FOREIGN KEY (invoice_line_id) REFERENCES inventory.invoice_lines(line_id) ON DELETE SET NULL;


--
-- Name: usage usage_item_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.usage
    ADD CONSTRAINT usage_item_id_fkey FOREIGN KEY (item_id) REFERENCES inventory.items(item_id);


--
-- Name: usage usage_parent_usage_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.usage
    ADD CONSTRAINT usage_parent_usage_id_fkey FOREIGN KEY (parent_usage_id) REFERENCES inventory.usage(usage_id) ON DELETE CASCADE;


--
-- Name: usage usage_party_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.usage
    ADD CONSTRAINT usage_party_id_fkey FOREIGN KEY (party_id) REFERENCES inventory.parties(party_id);


--
-- Name: usage usage_quote_line_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.usage
    ADD CONSTRAINT usage_quote_line_id_fkey FOREIGN KEY (quote_line_id) REFERENCES inventory.transport_quote_lines(line_id) ON DELETE SET NULL;


--
-- Name: usage usage_sell_line_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.usage
    ADD CONSTRAINT usage_sell_line_id_fkey FOREIGN KEY (sell_line_id) REFERENCES inventory.agreement_lines(line_id) ON DELETE SET NULL;


--
-- Name: usage usage_trip_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.usage
    ADD CONSTRAINT usage_trip_id_fkey FOREIGN KEY (trip_id) REFERENCES inventory.colo_trips(trip_id) ON DELETE CASCADE;


--
-- Name: usage usage_vendor_bill_line_fk; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.usage
    ADD CONSTRAINT usage_vendor_bill_line_fk FOREIGN KEY (vendor_bill_line_id) REFERENCES inventory.vendor_bill_lines(line_id) ON DELETE SET NULL;


--
-- Name: usage usage_vendor_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.usage
    ADD CONSTRAINT usage_vendor_id_fkey FOREIGN KEY (vendor_id) REFERENCES inventory.parties(party_id);


--
-- Name: vehicle_regn_periods vehicle_regn_periods_regn_no_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vehicle_regn_periods
    ADD CONSTRAINT vehicle_regn_periods_regn_no_fkey FOREIGN KEY (regn_no) REFERENCES inventory.registrations(regn_no);


--
-- Name: vehicle_regn_periods vehicle_regn_periods_vehicleid_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vehicle_regn_periods
    ADD CONSTRAINT vehicle_regn_periods_vehicleid_fkey FOREIGN KEY (vehicleid) REFERENCES inventory.vehicles(vehicleid);


--
-- Name: vehicles vehicles_agreement_line_fk; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vehicles
    ADD CONSTRAINT vehicles_agreement_line_fk FOREIGN KEY (agreement_line_id) REFERENCES inventory.agreement_lines(line_id) ON DELETE SET NULL;


--
-- Name: vehicles vehicles_brand_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vehicles
    ADD CONSTRAINT vehicles_brand_id_fkey FOREIGN KEY (brand_id) REFERENCES inventory.parties(party_id);


--
-- Name: vehicles vehicles_home_warehouse_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vehicles
    ADD CONSTRAINT vehicles_home_warehouse_id_fkey FOREIGN KEY (home_warehouse_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- Name: vendor_bill_lines vendor_bill_lines_agreement_line_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vendor_bill_lines
    ADD CONSTRAINT vendor_bill_lines_agreement_line_id_fkey FOREIGN KEY (agreement_line_id) REFERENCES inventory.agreement_lines(line_id) ON DELETE SET NULL;


--
-- Name: vendor_bill_lines vendor_bill_lines_bill_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vendor_bill_lines
    ADD CONSTRAINT vendor_bill_lines_bill_id_fkey FOREIGN KEY (bill_id) REFERENCES inventory.vendor_bills(bill_id) ON DELETE CASCADE;


--
-- Name: vendor_bill_lines vendor_bill_lines_item_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vendor_bill_lines
    ADD CONSTRAINT vendor_bill_lines_item_id_fkey FOREIGN KEY (item_id) REFERENCES inventory.items(item_id);


--
-- Name: vendor_bills vendor_bills_agreement_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vendor_bills
    ADD CONSTRAINT vendor_bills_agreement_id_fkey FOREIGN KEY (agreement_id) REFERENCES inventory.agreements(agreement_id);


--
-- Name: vendor_bills vendor_bills_city_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vendor_bills
    ADD CONSTRAINT vendor_bills_city_id_fkey FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- Name: vendor_bills vendor_bills_party_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vendor_bills
    ADD CONSTRAINT vendor_bills_party_id_fkey FOREIGN KEY (party_id) REFERENCES inventory.parties(party_id);


--
-- Name: vendor_gps_accounts vendor_gps_accounts_party_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.vendor_gps_accounts
    ADD CONSTRAINT vendor_gps_accounts_party_id_fkey FOREIGN KEY (party_id) REFERENCES inventory.parties(party_id) ON DELETE CASCADE;


--
-- Name: warehouses warehouses_mapped_warehouse_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: -
--

ALTER TABLE ONLY inventory.warehouses
    ADD CONSTRAINT warehouses_mapped_warehouse_id_fkey FOREIGN KEY (mapped_warehouse_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- PostgreSQL database dump complete
--


-- code tables
--
-- PostgreSQL database dump
--

-- Dumped from database version 17.5
-- Dumped by pg_dump version 17.5

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Data for Name: colo_roles; Type: TABLE DATA; Schema: inventory; Owner: -
--

INSERT INTO inventory.colo_roles VALUES ('admin', 'Admin', 'Everything, including settings');
INSERT INTO inventory.colo_roles VALUES ('sales', 'Sales', 'Quotes; owner of the alerts for their quotes');
INSERT INTO inventory.colo_roles VALUES ('operations', 'Operations', 'Trip Board: vendor, vehicle, driver, start / end');
INSERT INTO inventory.colo_roles VALUES ('transport_approver', 'Transport approver', 'Decides vendor rates outside the limit and truck hails');
INSERT INTO inventory.colo_roles VALUES ('finance', 'Finance', 'Transport billing');


--
-- Data for Name: location_types; Type: TABLE DATA; Schema: inventory; Owner: -
--

INSERT INTO inventory.location_types VALUES (1, 'cologic_wh', 'Cologic warehouse', 'Our own facility (warehouses.wh_type = own)');
INSERT INTO inventory.location_types VALUES (2, 'customer_wh', 'Customer warehouse', 'A customer''s (brand''s) warehouse / factory (warehouses.wh_type = partner)');
INSERT INTO inventory.location_types VALUES (3, 'store', 'Store', 'Retail outlet a customer''s goods are delivered to (live''s stores)');
INSERT INTO inventory.location_types VALUES (4, 'address', 'Other address', 'Any other pickup / drop place, added from a quote or trip');


--
-- Data for Name: lookups; Type: TABLE DATA; Schema: inventory; Owner: -
--

INSERT INTO inventory.lookups VALUES ('temperature', 'TA', 'Ambient', 1, true);
INSERT INTO inventory.lookups VALUES ('temperature', 'TC', 'Chilled', 2, true);
INSERT INTO inventory.lookups VALUES ('temperature', 'TF', 'Frozen', 3, true);
INSERT INTO inventory.lookups VALUES ('duration', 'MONTH', 'Month', 1, true);
INSERT INTO inventory.lookups VALUES ('duration', 'WEEK', 'Week', 2, true);
INSERT INTO inventory.lookups VALUES ('duration', 'DAY', 'Day', 3, true);
INSERT INTO inventory.lookups VALUES ('duration', 'TRIP', 'Trip', 4, true);
INSERT INTO inventory.lookups VALUES ('trip_type', 'INTRA', 'Intra-city', 1, true);
INSERT INTO inventory.lookups VALUES ('trip_type', 'INTER', 'Inter-city', 2, true);
INSERT INTO inventory.lookups VALUES ('unit', 'TRIP', 'Trip', 1, true);
INSERT INTO inventory.lookups VALUES ('unit', 'MONTH', 'Month', 2, true);
INSERT INTO inventory.lookups VALUES ('unit', 'KM', 'Km', 3, true);
INSERT INTO inventory.lookups VALUES ('unit', 'HOUR', 'Hour', 4, true);
INSERT INTO inventory.lookups VALUES ('unit', 'DROP', 'Drop point', 5, true);
INSERT INTO inventory.lookups VALUES ('unit', 'PERSON', 'Person', 6, true);
INSERT INTO inventory.lookups VALUES ('unit', 'PALLET', 'Pallet', 7, true);
INSERT INTO inventory.lookups VALUES ('unit', 'CFT', 'CFT', 8, true);
INSERT INTO inventory.lookups VALUES ('unit', 'SQFT', 'Sq ft', 9, true);
INSERT INTO inventory.lookups VALUES ('unit', 'BOX', 'Box', 10, true);
INSERT INTO inventory.lookups VALUES ('unit', 'PICKUP', 'Pickup', 11, true);
INSERT INTO inventory.lookups VALUES ('unit', 'CONSIGNMENT', 'Consignment', 12, true);
INSERT INTO inventory.lookups VALUES ('unit', 'UNIT_DAY', 'Unit-day', 13, true);
INSERT INTO inventory.lookups VALUES ('unit', 'ACTUALS', 'At actuals', 14, true);


--
-- Data for Name: service_categories; Type: TABLE DATA; Schema: inventory; Owner: -
--

INSERT INTO inventory.service_categories VALUES ('T', 'Transportation', true, 1, true);
INSERT INTO inventory.service_categories VALUES ('WH', 'Warehousing', true, 2, true);
INSERT INTO inventory.service_categories VALUES ('C', 'Consumables', false, 3, true);
INSERT INTO inventory.service_categories VALUES ('TR', 'Train transportation', false, 4, true);


--
-- Data for Name: settings; Type: TABLE DATA; Schema: inventory; Owner: -
--

INSERT INTO inventory.settings VALUES ('COMPANY_LEGAL_NAME', '');
INSERT INTO inventory.settings VALUES ('COMPANY_GSTIN', '');
INSERT INTO inventory.settings VALUES ('COMPANY_ADDRESS', '');
INSERT INTO inventory.settings VALUES ('COMPANY_PAN', '');
INSERT INTO inventory.settings VALUES ('INVOICE_DEFAULT_TERMS_DAYS', '30');
INSERT INTO inventory.settings VALUES ('INVOICE_BANK_DETAILS', '');
INSERT INTO inventory.settings VALUES ('VENDOR_DEFAULT_TERMS_DAYS', '15');
INSERT INTO inventory.settings VALUES ('VERTEX_SECONDARY_PROMPT', 'Extract the following fields from the uploaded document and tabulate it: header, table, table summary, and remarks as separate tables. 

IMPORTANT: For each extracted field, include COMPACT bounding box coordinates in this format:
"field": {"v": "value", "b": [x, y, w, h, p]}

Where:
- v = value (extracted text)
- b = [x, y, width, height, page] in normalized 0.0-1.0 range
- x: horizontal position (0=left, 1=right)
- y: vertical position (0=top, 1=bottom)
- w: width of box (fraction of page width)
- h: height of box (fraction of page height)
- p: page number (1-indexed)

If a field is not found, use: {"v": null, "b": [0, 0, 0, 0, 1]}

Header
"Biller" field represented variably as Biller / Shipper / Billed for / Consignor / Bill From
"Biller Address" for the above
"Billed to" field represented variably as Billed to / Consignee / Ship to Buyer / Buy to / Vendor Name / Consignee (Ship to)
- IMPORTANT: Extract ONLY the store/location name by intelligently removing the brand/company name
- The "Billed to" section often contains:
  Line 1: Company/Brand name (matches the Biller)
  Line 2: Store/Branch/Location name
- Instructions:
  * If Line 1 contains the brand name from "Biller", extract ONLY Line 2 (the store/location name)
  * If the line contains "Brand Name - Location", extract only the part after the last hyphen/dash
  * Look for location identifiers like city names, area names, branch names (e.g., "Worli-Kytchen", "Bandra Store", "DC Warehouse")
- Examples:
  * "SKKY DESSERTS PRIVATE LIMITED - DC" + "Worli-Kytchen" → Extract: "Worli-Kytchen"
  * "Go Zero Ice Creams - Mumbai Warehouse" → Extract: "Mumbai Warehouse"
  * "Company Name - Bandra-Store" → Extract: "Bandra-Store"
"Billed to Address" for the same
"Invoice Number" represented variably as Inv No / INV / Invoice # as an Alpha numeric Value
"Invoice Date" represented variably as Inv / INV / INVOICE Date / "Dated" / Date as a Date Value mostly in DD-MM-YYY format
"GSTIN" represented variably as GSTIN/UIN or GSTIN No or GSTIN as a 15 char alphanumeric
"City" - Extract the city name from the "Billed to Address" field. Look for city names like Mumbai, Pune, Bengaluru, Delhi, Hyderabad, Chennai, Kolkata, etc. Extract ONLY the city name as a single word, not the full address. If the address contains ''Greater Mumbai'' or ''Mumbai'', return ''Mumbai''. This field is CRITICAL for matching stores

Table Body (extract only these key fields to reduce size)
"Item" represented variablly as Item / Product / SKU / Description / Details / Goods as a text field
"HSN" represented variably as HSN / HSN/SAC as an Integer
"Qty" represented variably as Qty / InventoryQuantity / Units / Nos as Integers
"Rate" represented variably as Rate / Unit Rate / Price as a Rupee Value

Table summary
"Total Amount"
"CGST"
"SGST"

Remarks
If there is a field or line labeled ''Remarks'' (often found at the bottom after ''Total Amount in Words''), extract its value as ''Remarks''.

Follow the COMPACT structure below:
{
  "Header": {
    "Biller": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
    "Biller Address": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
    "Billed to": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
    "Billed to Address": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
    "Invoice Number": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
    "Invoice Date": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
    "GSTIN": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
    "City": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]}
  },
  "Table Body": [
    {
      "Item": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
      "HSN": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
      "Qty": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
      "Rate": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]}
    }
  ],
  "Table Summary": {
    "Total Amount": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
    "CGST": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]},
    "SGST": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]}
  },
  "Remarks": {"v": "", "b": [0.0, 0.0, 0.0, 0.0, 1]}
}

CRITICAL:
1. Use COMPACT format: "b": [x, y, w, h, p] NOT {"x": x, "y": y, ...}
2. Use "v" for value NOT "value"
3. Extract ONLY Item, HSN, Qty, Rate from table (skip MRP, UoM, Discount to reduce size)
4. Ensure valid JSON - close all brackets properly
5. Omit optional fields like Telephone, Email to save space
');
INSERT INTO inventory.settings VALUES ('TRANSPORT_LOW_RATE_LIMIT_PCT', '20');
INSERT INTO inventory.settings VALUES ('TRANSPORT_HAIL_NEEDS_APPROVAL', 'true');
INSERT INTO inventory.settings VALUES ('TRANSPORT_ALERT_EMAIL_ENABLED', 'false');
INSERT INTO inventory.settings VALUES ('TRANSPORT_ALERT_STAGES', 'Confirmed,Started,Ended');
INSERT INTO inventory.settings VALUES ('EWAY_PROVIDER', '');
INSERT INTO inventory.settings VALUES ('EWAY_GSTIN', '');
INSERT INTO inventory.settings VALUES ('TRANSPORT_APPROVE_LOW_RATES', 'false');
INSERT INTO inventory.settings VALUES ('TRANSPORT_RATE_APPROVER_ROLES', 'transport_approver');
INSERT INTO inventory.settings VALUES ('TRANSPORT_RATE_APPROVAL_LIMIT_PCT', '10');


--
-- Data for Name: status_codes; Type: TABLE DATA; Schema: inventory; Owner: -
--

INSERT INTO inventory.status_codes VALUES ('secondary', 10, 'uploaded', 'Uploaded', 'open', 'Accepted', 'Saved from an uploaded invoice; needs review and Accept before planning');
INSERT INTO inventory.status_codes VALUES ('secondary', 20, 'accepted', 'Accepted', 'open', 'Accepted', 'Booked, not on a trip');
INSERT INTO inventory.status_codes VALUES ('secondary', 30, 'planned', 'Planned', 'open', 'Planned', 'On a trip');
INSERT INTO inventory.status_codes VALUES ('secondary', 40, 'loaded_out', 'Loaded out', 'open', 'Planned', 'Stock loaded onto the trip vehicle');
INSERT INTO inventory.status_codes VALUES ('secondary', 50, 'delivered', 'Delivered', 'open', 'Delivered', 'Delivered to the store');
INSERT INTO inventory.status_codes VALUES ('secondary', 60, 'completed', 'Completed', 'done', 'Completed', 'Trip completed: vehicle back, returns received');
INSERT INTO inventory.status_codes VALUES ('secondary', 90, 'cancelled', 'Cancelled', 'cancelled', 'Cancelled', 'Cancelled');
INSERT INTO inventory.status_codes VALUES ('primary', 10, 'uploaded', 'Uploaded', 'open', 'Accepted', 'Saved from an uploaded document; needs review and Accept');
INSERT INTO inventory.status_codes VALUES ('primary', 20, 'accepted', 'Accepted', 'open', 'Accepted', 'Booked, not yet received');
INSERT INTO inventory.status_codes VALUES ('primary', 60, 'completed', 'Completed', 'done', 'Completed', 'Inwarded into the Cologic warehouse');
INSERT INTO inventory.status_codes VALUES ('primary', 90, 'cancelled', 'Cancelled', 'cancelled', 'Cancelled', 'Cancelled');
INSERT INTO inventory.status_codes VALUES ('trip', 30, 'planned', 'Planned', 'open', NULL, 'Orders assigned');
INSERT INTO inventory.status_codes VALUES ('trip', 40, 'loaded_out', 'Loaded out', 'open', NULL, 'Loaded and dispatched');
INSERT INTO inventory.status_codes VALUES ('trip', 50, 'delivered', 'Delivered', 'open', NULL, 'All its orders delivered');
INSERT INTO inventory.status_codes VALUES ('trip', 60, 'completed', 'Completed', 'done', NULL, 'Closed by a user (vehicle back)');
INSERT INTO inventory.status_codes VALUES ('trip', 90, 'cancelled', 'Cancelled', 'cancelled', NULL, 'Cancelled');


--
-- Data for Name: status_text_map; Type: TABLE DATA; Schema: inventory; Owner: -
--

INSERT INTO inventory.status_text_map VALUES ('secondary', 'accepted', 20);
INSERT INTO inventory.status_text_map VALUES ('secondary', 'pending', 20);
INSERT INTO inventory.status_text_map VALUES ('secondary', 'planned', 30);
INSERT INTO inventory.status_text_map VALUES ('secondary', 'in progress', 30);
INSERT INTO inventory.status_text_map VALUES ('secondary', 'delivered', 50);
INSERT INTO inventory.status_text_map VALUES ('secondary', 'completed', 60);
INSERT INTO inventory.status_text_map VALUES ('secondary', 'closed', 60);
INSERT INTO inventory.status_text_map VALUES ('secondary', 'cancelled', 90);
INSERT INTO inventory.status_text_map VALUES ('primary', 'accepted', 20);
INSERT INTO inventory.status_text_map VALUES ('primary', 'pending', 20);
INSERT INTO inventory.status_text_map VALUES ('primary', 'completed', 60);
INSERT INTO inventory.status_text_map VALUES ('primary', 'closed', 60);
INSERT INTO inventory.status_text_map VALUES ('primary', 'cancelled', 90);


--
-- Data for Name: vehicle_types; Type: TABLE DATA; Schema: inventory; Owner: -
--

INSERT INTO inventory.vehicle_types VALUES (1, 'ACE', 'Tata Ace', 750, NULL, 'B01', 1, true);
INSERT INTO inventory.vehicle_types VALUES (2, '8FT', '8 FT', NULL, NULL, 'B02', 2, true);
INSERT INTO inventory.vehicle_types VALUES (3, '10FT', '10 FT', NULL, NULL, 'B03', 3, true);
INSERT INTO inventory.vehicle_types VALUES (4, '14FT', '14 FT', NULL, NULL, 'B04', 4, true);
INSERT INTO inventory.vehicle_types VALUES (5, '18FT', '18 FT', NULL, NULL, 'B05', 5, true);
INSERT INTO inventory.vehicle_types VALUES (6, '20FT', '20 FT', NULL, NULL, 'B16', 6, true);
INSERT INTO inventory.vehicle_types VALUES (7, '22FT', '22 FT', NULL, NULL, 'B17', 7, true);
INSERT INTO inventory.vehicle_types VALUES (8, '24FT', '24 FT', NULL, NULL, 'B06', 8, true);
INSERT INTO inventory.vehicle_types VALUES (9, '32FT', '32 FT', NULL, NULL, 'B18', 9, true);


--
-- PostgreSQL database dump complete
--

