--
-- PostgreSQL database dump
--

-- Dumped from database version 17.5
-- Dumped by pg_dump version 17.5

-- Started on 2025-10-31 12:32:02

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
-- TOC entry 7 (class 2615 OID 118366)
-- Name: inventory; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA inventory;


ALTER SCHEMA inventory OWNER TO postgres;

--
-- TOC entry 525 (class 1255 OID 121582)
-- Name: update_brand_contracts_updated_at(); Type: FUNCTION; Schema: inventory; Owner: testuser
--

CREATE FUNCTION inventory.update_brand_contracts_updated_at() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$;


ALTER FUNCTION inventory.update_brand_contracts_updated_at() OWNER TO testuser;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- TOC entry 256 (class 1259 OID 118474)
-- Name: brands; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.brands (
    brand_id integer NOT NULL,
    brand_name text,
    address text,
    gstno text,
    contactno integer,
    billing_method text,
    billing_rate numeric(10,0) DEFAULT NULL::numeric,
    legal_entity text,
    fssai_no text,
    active boolean DEFAULT true
);


ALTER TABLE inventory.brands OWNER TO postgres;

--
-- TOC entry 257 (class 1259 OID 118480)
-- Name: products; Type: TABLE; Schema: inventory; Owner: postgres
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


ALTER TABLE inventory.products OWNER TO postgres;

--
-- TOC entry 309 (class 1259 OID 118668)
-- Name: secondaryorders; Type: TABLE; Schema: inventory; Owner: postgres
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
    origin_warehouse_id integer
);


ALTER TABLE inventory.secondaryorders OWNER TO postgres;

--
-- TOC entry 310 (class 1259 OID 118677)
-- Name: stores; Type: TABLE; Schema: inventory; Owner: postgres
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
    longitude numeric(12,8)
);


ALTER TABLE inventory.stores OWNER TO postgres;

--
-- TOC entry 311 (class 1259 OID 118682)
-- Name: trips; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.trips (
    trip_id integer NOT NULL,
    trip_date timestamp without time zone,
    trip_city text,
    trip_type text,
    trip_vehicle_id character varying(255) DEFAULT NULL::character varying,
    assigned_driver bigint
);


ALTER TABLE inventory.trips OWNER TO postgres;

--
-- TOC entry 312 (class 1259 OID 118688)
-- Name: vehicles; Type: TABLE; Schema: inventory; Owner: postgres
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
    vehicleiid integer NOT NULL
);


ALTER TABLE inventory.vehicles OWNER TO postgres;

--
-- TOC entry 313 (class 1259 OID 118693)
-- Name: warehouses; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.warehouses (
    warehouse_id integer NOT NULL,
    warehouse_name text,
    warehouse_parent_city text,
    wh_type text,
    brand_id integer,
    warehouse_parent_city_id integer
);


ALTER TABLE inventory.warehouses OWNER TO postgres;

--
-- TOC entry 314 (class 1259 OID 118698)
-- Name: assignvehiclebrandsearchview; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.assignvehiclebrandsearchview AS
 SELECT so.order_no,
    so.order_city AS city,
    b.brand_name AS brandname,
    so.delivery_reqd_date AS requireddeliverydate,
    so.invoice_id AS noofinvoices,
    so.order_locality AS nooflocalities,
    so.order_qty AS totalquantity,
    json_build_object('Key', trp.trip_vehicle_id, 'Value', veh.vehiclename) AS assigned_vehicle,
    COALESCE(wh.warehouse_parent_city_id, so.order_city_id) AS city_id,
    str.store_name
   FROM (((((inventory.secondaryorders so
     LEFT JOIN inventory.brands b ON ((so.order_brand = b.brand_id)))
     LEFT JOIN inventory.trips trp ON ((trp.trip_id = so.trip_assigned)))
     LEFT JOIN inventory.vehicles veh ON (((trp.trip_vehicle_id)::text = (veh.vehicleid)::text)))
     LEFT JOIN inventory.stores str ON ((str.store_id = so.store_id)))
     LEFT JOIN inventory.warehouses wh ON ((wh.warehouse_id = so.origin_warehouse_id)))
  WHERE ((so.order_status)::text = ANY (ARRAY['Accepted'::text, 'Planned'::text]));


ALTER VIEW inventory.assignvehiclebrandsearchview OWNER TO postgres;

--
-- TOC entry 315 (class 1259 OID 118703)
-- Name: assignvehiclelocalitysearchview; Type: VIEW; Schema: inventory; Owner: postgres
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


ALTER VIEW inventory.assignvehiclelocalitysearchview OWNER TO postgres;

--
-- TOC entry 316 (class 1259 OID 118708)
-- Name: primaryorders; Type: TABLE; Schema: inventory; Owner: postgres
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
    vehicle_id text
);


ALTER TABLE inventory.primaryorders OWNER TO postgres;

--
-- TOC entry 317 (class 1259 OID 118713)
-- Name: assignvehicleprimarysearchview; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.assignvehicleprimarysearchview AS
 SELECT p.primary_order_id AS order_no,
    p.primary_order_planned_date AS delivery_reqd_date,
    p.order_number,
    p.primary_order_booking_date,
    p.primary_order_brand_id AS order_brand,
    b.brand_name,
    p.primary_movement_type,
    p.trip_assigned,
    veh.vehiclename AS assigned_vehicle_name,
    json_build_object('Key', trp.trip_vehicle_id, 'Value', veh.vehiclename) AS assigned_vehicle,
    origin_wh.warehouse_name AS origin_warehouse,
    dest_wh.warehouse_name AS destination_warehouse,
    origin_wh.warehouse_parent_city_id AS city_id
   FROM (((((inventory.primaryorders p
     LEFT JOIN inventory.brands b ON ((p.primary_order_brand_id = b.brand_id)))
     LEFT JOIN inventory.trips trp ON ((trp.trip_id = p.trip_assigned)))
     LEFT JOIN inventory.vehicles veh ON (((trp.trip_vehicle_id)::text = (veh.vehicleid)::text)))
     LEFT JOIN inventory.warehouses origin_wh ON ((p.origin_wh_id = origin_wh.warehouse_id)))
     LEFT JOIN inventory.warehouses dest_wh ON ((p.destination_wh_id = dest_wh.warehouse_id)))
  WHERE ((p.order_type_id = 1) AND (p.primary_order_status = 'Accepted'::text));


ALTER VIEW inventory.assignvehicleprimarysearchview OWNER TO postgres;

--
-- TOC entry 318 (class 1259 OID 118718)
-- Name: assignvehiclesearchview; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.assignvehiclesearchview AS
 SELECT ord.order_no,
    ord.order_city,
    COALESCE(wh.warehouse_parent_city_id, ord.order_city_id) AS city_id,
    ord.delivery_reqd_date AS delivery_required_date,
    ord.order_brand,
    ord.order_qty AS order_quantity,
    ord.trip_assigned,
    b.brand_name,
    veh.vehiclename AS assigned_vehicle_name,
    trp.trip_vehicle_id AS assigned_vehicle_id,
    json_build_object('Key', trp.trip_vehicle_id, 'Value', veh.vehiclename) AS assigned_vehicle,
    str.store_name
   FROM (((((inventory.secondaryorders ord
     LEFT JOIN inventory.trips trp ON ((trp.trip_id = ord.trip_assigned)))
     LEFT JOIN inventory.brands b ON ((ord.order_brand = b.brand_id)))
     LEFT JOIN inventory.vehicles veh ON (((trp.trip_vehicle_id)::text = (veh.vehicleid)::text)))
     LEFT JOIN inventory.stores str ON ((str.store_id = ord.store_id)))
     LEFT JOIN inventory.warehouses wh ON ((wh.warehouse_id = ord.origin_warehouse_id)))
  WHERE ((ord.order_status)::text = ANY (ARRAY['Accepted'::text, 'Planned'::text]));


ALTER VIEW inventory.assignvehiclesearchview OWNER TO postgres;

--
-- TOC entry 524 (class 1259 OID 121551)
-- Name: brand_contracts; Type: TABLE; Schema: inventory; Owner: testuser
--

CREATE TABLE inventory.brand_contracts (
    contract_id integer NOT NULL,
    brand_id integer NOT NULL,
    service_item_id integer NOT NULL,
    committed_qty integer NOT NULL,
    committed_rate numeric(15,4),
    from_date date DEFAULT CURRENT_DATE NOT NULL,
    to_date date,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    created_by integer,
    updated_by integer,
    contract_reference character varying(255),
    approval_status character varying(50) DEFAULT 'active'::character varying,
    city_id integer,
    CONSTRAINT check_contract_dates CHECK (((to_date IS NULL) OR (from_date <= to_date))),
    CONSTRAINT check_positive_qty CHECK ((committed_qty > 0)),
    CONSTRAINT check_positive_rate CHECK ((committed_rate >= (0)::numeric))
);


ALTER TABLE inventory.brand_contracts OWNER TO testuser;

--
-- TOC entry 5995 (class 0 OID 0)
-- Dependencies: 524
-- Name: TABLE brand_contracts; Type: COMMENT; Schema: inventory; Owner: testuser
--

COMMENT ON TABLE inventory.brand_contracts IS 'Manages quantity commitments and access control for agreement-required services';


--
-- TOC entry 5996 (class 0 OID 0)
-- Dependencies: 524
-- Name: COLUMN brand_contracts.committed_qty; Type: COMMENT; Schema: inventory; Owner: testuser
--

COMMENT ON COLUMN inventory.brand_contracts.committed_qty IS 'Minimum quantity commitment for the contract period';


--
-- TOC entry 5997 (class 0 OID 0)
-- Dependencies: 524
-- Name: COLUMN brand_contracts.committed_rate; Type: COMMENT; Schema: inventory; Owner: testuser
--

COMMENT ON COLUMN inventory.brand_contracts.committed_rate IS 'Negotiated rate for this service (optional, can use city rate)';


--
-- TOC entry 523 (class 1259 OID 121550)
-- Name: brand_contracts_contract_id_seq; Type: SEQUENCE; Schema: inventory; Owner: testuser
--

CREATE SEQUENCE inventory.brand_contracts_contract_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE inventory.brand_contracts_contract_id_seq OWNER TO testuser;

--
-- TOC entry 5999 (class 0 OID 0)
-- Dependencies: 523
-- Name: brand_contracts_contract_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: testuser
--

ALTER SEQUENCE inventory.brand_contracts_contract_id_seq OWNED BY inventory.brand_contracts.contract_id;


--
-- TOC entry 319 (class 1259 OID 118723)
-- Name: brandpricelist; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.brandpricelist (
    brand_price_list_id integer NOT NULL,
    brand_id integer,
    brand_name text,
    service_item_id integer,
    service_item_name text,
    discount_perc numeric(5,2),
    from_date date DEFAULT CURRENT_DATE,
    to_date date,
    is_active boolean DEFAULT true,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    created_by integer,
    updated_by integer,
    approval_status character varying(50) DEFAULT 'active'::character varying,
    contract_reference character varying(255),
    CONSTRAINT check_brandpricelist_dates CHECK (((to_date IS NULL) OR (from_date <= to_date)))
);


ALTER TABLE inventory.brandpricelist OWNER TO postgres;

--
-- TOC entry 320 (class 1259 OID 118728)
-- Name: brandsearchview; Type: VIEW; Schema: inventory; Owner: postgres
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


ALTER VIEW inventory.brandsearchview OWNER TO postgres;

--
-- TOC entry 321 (class 1259 OID 118732)
-- Name: brandstoremapping; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.brandstoremapping (
    sr_no integer NOT NULL,
    brand_id integer,
    store_id integer,
    billing_method text
);


ALTER TABLE inventory.brandstoremapping OWNER TO postgres;

--
-- TOC entry 322 (class 1259 OID 118737)
-- Name: cities; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.cities (
    city_id integer NOT NULL,
    city_name text,
    state character varying(100),
    country character varying(100) DEFAULT 'India'::character varying,
    is_active boolean DEFAULT true
);


ALTER TABLE inventory.cities OWNER TO postgres;

--
-- TOC entry 323 (class 1259 OID 118742)
-- Name: city_own_warehouses; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.city_own_warehouses (
    city_wh_id integer NOT NULL,
    city_id integer NOT NULL,
    warehouse_id integer NOT NULL
);


ALTER TABLE inventory.city_own_warehouses OWNER TO postgres;

--
-- TOC entry 324 (class 1259 OID 118745)
-- Name: city_own_warehouses_city_wh_id_seq; Type: SEQUENCE; Schema: inventory; Owner: postgres
--

CREATE SEQUENCE inventory.city_own_warehouses_city_wh_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE inventory.city_own_warehouses_city_wh_id_seq OWNER TO postgres;

--
-- TOC entry 6006 (class 0 OID 0)
-- Dependencies: 324
-- Name: city_own_warehouses_city_wh_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: postgres
--

ALTER SEQUENCE inventory.city_own_warehouses_city_wh_id_seq OWNED BY inventory.city_own_warehouses.city_wh_id;


--
-- TOC entry 325 (class 1259 OID 118746)
-- Name: city_trip_dates; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.city_trip_dates (
    city_id integer NOT NULL,
    allowed_trip_date date,
    city_trip_id integer NOT NULL
);


ALTER TABLE inventory.city_trip_dates OWNER TO postgres;

--
-- TOC entry 326 (class 1259 OID 118749)
-- Name: citypricelist; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.citypricelist (
    city_price_list_id integer NOT NULL,
    service_item_id integer,
    service_item_name text,
    city_id integer,
    city_name text,
    rate numeric(10,2),
    from_date date DEFAULT CURRENT_DATE,
    to_date date,
    is_active boolean DEFAULT true,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    created_by integer,
    updated_by integer,
    CONSTRAINT check_citypricelist_dates CHECK (((to_date IS NULL) OR (from_date <= to_date)))
);


ALTER TABLE inventory.citypricelist OWNER TO postgres;

--
-- TOC entry 522 (class 1259 OID 121549)
-- Name: citypricelist_city_price_list_id_seq; Type: SEQUENCE; Schema: inventory; Owner: postgres
--

ALTER TABLE inventory.citypricelist ALTER COLUMN city_price_list_id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME inventory.citypricelist_city_price_list_id_seq
    START WITH 100
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 327 (class 1259 OID 118754)
-- Name: citysearchview; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.citysearchview AS
 SELECT city_id,
    city_name
   FROM inventory.cities;


ALTER VIEW inventory.citysearchview OWNER TO postgres;

--
-- TOC entry 328 (class 1259 OID 118758)
-- Name: warehouseattachmentmaps; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.warehouseattachmentmaps (
    warehouse_attachment_iid integer NOT NULL,
    wh_order_id integer,
    attachmentid integer
);


ALTER TABLE inventory.warehouseattachmentmaps OWNER TO postgres;

--
-- TOC entry 329 (class 1259 OID 118761)
-- Name: warehouseorders; Type: TABLE; Schema: inventory; Owner: postgres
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


ALTER TABLE inventory.warehouseorders OWNER TO postgres;

--
-- TOC entry 330 (class 1259 OID 118766)
-- Name: directdropsearchview; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.directdropsearchview AS
 SELECT po.order_number AS primary_order_id,
    w.warehouse_name AS origin_wh_name,
    po.origin_wh_id,
    w2.warehouse_name AS destination_wh_name,
    po.destination_wh_id,
    po.primary_movement_type,
    b.brand_name AS primary_order_brand_name,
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
     LEFT JOIN inventory.brands b ON ((b.brand_id = po.primary_order_brand_id)))
     LEFT JOIN ( SELECT warehouseattachmentmaps.wh_order_id,
            count(*) AS attachmentcount
           FROM inventory.warehouseattachmentmaps
          GROUP BY warehouseattachmentmaps.wh_order_id) attachmentcounts ON ((attachmentcounts.wh_order_id = wo.wh_order_id)))
  WHERE (wo.wh_order_type = 'DirectDrop'::text);


ALTER VIEW inventory.directdropsearchview OWNER TO postgres;

--
-- TOC entry 331 (class 1259 OID 118771)
-- Name: employeesearchview; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.employeesearchview AS
 SELECT employeeiid,
    employeealias,
    employeename,
    employeeroleid,
    branchid
   FROM hr.employees;


ALTER VIEW inventory.employeesearchview OWNER TO postgres;

--
-- TOC entry 332 (class 1259 OID 118775)
-- Name: file_dumps; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.file_dumps (
    file_id bigint NOT NULL,
    file_name text,
    file_content text,
    reference_id bigint
);


ALTER TABLE inventory.file_dumps OWNER TO postgres;

--
-- TOC entry 333 (class 1259 OID 118780)
-- Name: inventories; Type: TABLE; Schema: inventory; Owner: postgres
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


ALTER TABLE inventory.inventories OWNER TO postgres;

--
-- TOC entry 334 (class 1259 OID 118784)
-- Name: inventories_inventory_id_seq; Type: SEQUENCE; Schema: inventory; Owner: postgres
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
-- TOC entry 335 (class 1259 OID 118785)
-- Name: inventoryjournal; Type: TABLE; Schema: inventory; Owner: postgres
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


ALTER TABLE inventory.inventoryjournal OWNER TO postgres;

--
-- TOC entry 336 (class 1259 OID 118790)
-- Name: inventorysearchview; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.inventorysearchview AS
 SELECT inv.inventory_id,
    p.product_name,
    br.brand_name AS brand,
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
     LEFT JOIN inventory.brands br ON ((p.brand_id = br.brand_id)));


ALTER VIEW inventory.inventorysearchview OWNER TO postgres;

--
-- TOC entry 337 (class 1259 OID 118795)
-- Name: loadoutsearchview; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.loadoutsearchview AS
 SELECT so.order_no,
    so.order_number,
    wh.warehouse_name AS warehouse,
    b.brand_name AS brand,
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
     LEFT JOIN inventory.brands b ON ((so.order_brand = b.brand_id)))
     LEFT JOIN inventory.cities c ON ((so.order_city_id = c.city_id)))
     LEFT JOIN inventory.stores s ON ((so.store_id = s.store_id)))
     LEFT JOIN inventory.trips t ON ((so.trip_assigned = t.trip_id)))
     LEFT JOIN ( SELECT warehouseattachmentmaps.wh_order_id,
            count(*) AS attachmentcount
           FROM inventory.warehouseattachmentmaps
          GROUP BY warehouseattachmentmaps.wh_order_id) attachmentcounts ON ((attachmentcounts.wh_order_id = wo.wh_order_id)))
  WHERE (wo.wh_order_type = 'Load-out'::text);


ALTER VIEW inventory.loadoutsearchview OWNER TO postgres;

--
-- TOC entry 338 (class 1259 OID 118800)
-- Name: myloadoutordersummarysearchview; Type: VIEW; Schema: inventory; Owner: postgres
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


ALTER VIEW inventory.myloadoutordersummarysearchview OWNER TO postgres;

--
-- TOC entry 339 (class 1259 OID 118805)
-- Name: mypickkuporderstatuswise; Type: VIEW; Schema: inventory; Owner: postgres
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


ALTER VIEW inventory.mypickkuporderstatuswise OWNER TO postgres;

--
-- TOC entry 340 (class 1259 OID 118810)
-- Name: mypickkupordersummarysearchview; Type: VIEW; Schema: inventory; Owner: postgres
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


ALTER VIEW inventory.mypickkupordersummarysearchview OWNER TO postgres;

--
-- TOC entry 341 (class 1259 OID 118815)
-- Name: mypickkupordersummarywarehousewise; Type: VIEW; Schema: inventory; Owner: postgres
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


ALTER VIEW inventory.mypickkupordersummarywarehousewise OWNER TO postgres;

--
-- TOC entry 342 (class 1259 OID 118820)
-- Name: order_counter; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.order_counter (
    "row" integer NOT NULL,
    order_no integer,
    order_type text,
    prefix text
);


ALTER TABLE inventory.order_counter OWNER TO postgres;

--
-- TOC entry 343 (class 1259 OID 118825)
-- Name: orderjournal; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.orderjournal (
    journal_no bigint NOT NULL,
    order_no bigint,
    date_time timestamp without time zone,
    description_text text,
    ordertype character varying(50)
);


ALTER TABLE inventory.orderjournal OWNER TO postgres;

--
-- TOC entry 344 (class 1259 OID 118830)
-- Name: orderjournalsearchview; Type: VIEW; Schema: inventory; Owner: postgres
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


ALTER VIEW inventory.orderjournalsearchview OWNER TO postgres;

--
-- TOC entry 345 (class 1259 OID 118835)
-- Name: primaryorderdetails; Type: TABLE; Schema: inventory; Owner: postgres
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


ALTER TABLE inventory.primaryorderdetails OWNER TO postgres;

--
-- TOC entry 346 (class 1259 OID 118839)
-- Name: pickupsearchview; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.pickupsearchview AS
 SELECT po.order_number AS primary_order_id,
    w.warehouse_name AS pickup_location,
    b.brand_name AS brand,
    c.city_name AS city,
    pod.batch_code,
    pod.planned_qty AS quantity,
    po.primary_order_planned_date AS delivery_reqd_date,
    po.primary_order_status AS order_status,
    e.employeename AS driver_name
   FROM ((((((inventory.primaryorders po
     LEFT JOIN inventory.primaryorderdetails pod ON ((po.primary_order_id = pod.primary_order_id)))
     LEFT JOIN inventory.warehouses w ON ((po.origin_wh_id = w.warehouse_id)))
     LEFT JOIN inventory.brands b ON ((po.primary_order_brand_id = b.brand_id)))
     LEFT JOIN inventory.cities c ON ((po.destination_wh_id = c.city_id)))
     LEFT JOIN inventory.trips t ON ((po.trip_assigned = t.trip_id)))
     LEFT JOIN hr.employees e ON ((t.assigned_driver = e.employeeiid)))
  WHERE (po.primary_order_status = 'Picked-up'::text);


ALTER VIEW inventory.pickupsearchview OWNER TO postgres;

--
-- TOC entry 347 (class 1259 OID 118844)
-- Name: primaryattachmentmaps; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.primaryattachmentmaps (
    primary_attachment_iid integer NOT NULL,
    primary_order_id bigint,
    attachmentid integer
);


ALTER TABLE inventory.primaryattachmentmaps OWNER TO postgres;

--
-- TOC entry 348 (class 1259 OID 118847)
-- Name: primaryattachmentmaps_primary_attachment_iid_seq; Type: SEQUENCE; Schema: inventory; Owner: postgres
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
-- TOC entry 349 (class 1259 OID 118848)
-- Name: primaryinwardigsearchview; Type: VIEW; Schema: inventory; Owner: postgres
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


ALTER VIEW inventory.primaryinwardigsearchview OWNER TO postgres;

--
-- TOC entry 350 (class 1259 OID 118852)
-- Name: primaryorderdetails_deleted; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.primaryorderdetails_deleted (
    primary_order_detail_id bigint NOT NULL,
    primary_order_id bigint,
    product_id bigint,
    planned_qty bigint,
    actual_qty bigint,
    batch_code character varying(45),
    mfg_date date,
    exp_date date
);


ALTER TABLE inventory.primaryorderdetails_deleted OWNER TO postgres;

--
-- TOC entry 352 (class 1259 OID 118860)
-- Name: primaryordersearchview; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.primaryordersearchview AS
 SELECT primaryorders.order_number AS primary_order_id,
    primaryorders.primary_order_id AS order_id,
    w.warehouse_name AS origin_wh_name,
    primaryorders.origin_wh_id,
    w2.warehouse_name AS destination_wh_name,
    primaryorders.destination_wh_id,
    primaryorders.primary_movement_type,
    b.brand_name AS primary_order_brand_name,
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
     LEFT JOIN inventory.brands b ON ((b.brand_id = primaryorders.primary_order_brand_id)))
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


ALTER VIEW inventory.primaryordersearchview OWNER TO postgres;

--
-- TOC entry 353 (class 1259 OID 118865)
-- Name: receivestockloadinsearchview; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.receivestockloadinsearchview AS
 SELECT so.order_no,
    b.brand_name,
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
     LEFT JOIN inventory.brands b ON ((so.order_brand = b.brand_id)))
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


ALTER VIEW inventory.receivestockloadinsearchview OWNER TO postgres;

--
-- TOC entry 354 (class 1259 OID 118870)
-- Name: secondaryattachmentmaps; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.secondaryattachmentmaps (
    secondary_attachment_iid integer NOT NULL,
    secondary_order_no integer,
    attachmentid integer
);


ALTER TABLE inventory.secondaryattachmentmaps OWNER TO postgres;

--
-- TOC entry 355 (class 1259 OID 118873)
-- Name: secondaryattachmentmaps_secondary_attachment_iid_seq; Type: SEQUENCE; Schema: inventory; Owner: postgres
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
-- TOC entry 357 (class 1259 OID 118879)
-- Name: secondaryorder; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.secondaryorder AS
 SELECT "BranchName"
   FROM mutual."Branches";


ALTER VIEW inventory.secondaryorder OWNER TO postgres;

--
-- TOC entry 358 (class 1259 OID 118883)
-- Name: secondaryorderdetails; Type: TABLE; Schema: inventory; Owner: postgres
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


ALTER TABLE inventory.secondaryorderdetails OWNER TO postgres;

--
-- TOC entry 359 (class 1259 OID 118888)
-- Name: secondaryorderssearchview; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.secondaryorderssearchview AS
 SELECT s.order_no AS orderiid,
    s.order_no,
    s.order_number,
    s.order_brand,
    b.brand_name,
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
     JOIN inventory.brands b ON ((s.order_brand = b.brand_id)))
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


ALTER VIEW inventory.secondaryorderssearchview OWNER TO postgres;

--
-- TOC entry 360 (class 1259 OID 118893)
-- Name: secondaryordersview; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.secondaryordersview AS
 SELECT ord.order_no,
    ord.order_brand,
    b.brand_name,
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
     JOIN inventory.brands b ON ((ord.order_brand = b.brand_id)))
     JOIN inventory.stores s ON ((ord.store_id = s.store_id)));


ALTER VIEW inventory.secondaryordersview OWNER TO postgres;

--
-- TOC entry 361 (class 1259 OID 118898)
-- Name: servicecategories; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.servicecategories (
    service_cat_id integer NOT NULL,
    service_cat_name text,
    description text,
    is_active boolean DEFAULT true,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP
);


ALTER TABLE inventory.servicecategories OWNER TO postgres;

--
-- TOC entry 362 (class 1259 OID 118903)
-- Name: serviceitems; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.serviceitems (
    service_item_id integer NOT NULL,
    service_item_name text,
    service_cat_id integer,
    rate_agmt_reqd boolean,
    qty_agmt_reqd boolean,
    service_category text,
    description text,
    unit_of_measure character varying(50) DEFAULT 'per_unit'::character varying,
    default_rate numeric(15,4) DEFAULT 0.00,
    is_active boolean DEFAULT true,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP
);


ALTER TABLE inventory.serviceitems OWNER TO postgres;

--
-- TOC entry 363 (class 1259 OID 118908)
-- Name: settings; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.settings (
    setting_code text NOT NULL,
    setting_value text
);


ALTER TABLE inventory.settings OWNER TO postgres;

--
-- TOC entry 364 (class 1259 OID 118913)
-- Name: storesearchview; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.storesearchview AS
 SELECT s.store_id,
    s.store_name,
    c.city_name AS store_city,
    s.store_locality,
    s.address
   FROM (inventory.stores s
     LEFT JOIN inventory.cities c ON ((s.city_id = c.city_id)));


ALTER VIEW inventory.storesearchview OWNER TO postgres;

--
-- TOC entry 365 (class 1259 OID 118917)
-- Name: tripplannigs; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.tripplannigs (
    city_id integer NOT NULL,
    planning_date date,
    start_time timestamp with time zone
);


ALTER TABLE inventory.tripplannigs OWNER TO postgres;

--
-- TOC entry 366 (class 1259 OID 118920)
-- Name: tripplanningsearchview; Type: VIEW; Schema: inventory; Owner: postgres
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


ALTER VIEW inventory.tripplanningsearchview OWNER TO postgres;

--
-- TOC entry 367 (class 1259 OID 118925)
-- Name: vehicles_vehicleiid_seq; Type: SEQUENCE; Schema: inventory; Owner: postgres
--

CREATE SEQUENCE inventory.vehicles_vehicleiid_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE inventory.vehicles_vehicleiid_seq OWNER TO postgres;

--
-- TOC entry 6049 (class 0 OID 0)
-- Dependencies: 367
-- Name: vehicles_vehicleiid_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: postgres
--

ALTER SEQUENCE inventory.vehicles_vehicleiid_seq OWNED BY inventory.vehicles.vehicleiid;


--
-- TOC entry 368 (class 1259 OID 118926)
-- Name: vehiclesearchview; Type: VIEW; Schema: inventory; Owner: postgres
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


ALTER VIEW inventory.vehiclesearchview OWNER TO postgres;

--
-- TOC entry 369 (class 1259 OID 118930)
-- Name: warehouseattachmentmaps_warehouse_attachment_iid_seq; Type: SEQUENCE; Schema: inventory; Owner: postgres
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
-- TOC entry 370 (class 1259 OID 118931)
-- Name: warehouseorderdetail_reference_maps; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.warehouseorderdetail_reference_maps (
    wh_order_detail_id integer NOT NULL,
    wh_order_id integer NOT NULL,
    reference_order_id integer NOT NULL
);


ALTER TABLE inventory.warehouseorderdetail_reference_maps OWNER TO postgres;

--
-- TOC entry 371 (class 1259 OID 118934)
-- Name: warehouseorderdetails; Type: TABLE; Schema: inventory; Owner: postgres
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


ALTER TABLE inventory.warehouseorderdetails OWNER TO postgres;

--
-- TOC entry 372 (class 1259 OID 118938)
-- Name: warehouseorderdetails_wh_order_detail_id_seq; Type: SEQUENCE; Schema: inventory; Owner: postgres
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
-- TOC entry 373 (class 1259 OID 118939)
-- Name: warehouseorderdetailssearchview; Type: VIEW; Schema: inventory; Owner: postgres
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


ALTER VIEW inventory.warehouseorderdetailssearchview OWNER TO postgres;

--
-- TOC entry 374 (class 1259 OID 118944)
-- Name: warehouseordermaps; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.warehouseordermaps (
    wh_order_map_id bigint NOT NULL,
    wh_order_detail_id integer,
    wh_order_id integer,
    linked_primary_order_id bigint,
    linked_secondary_order_id integer,
    actual_qty integer,
    qty integer
);


ALTER TABLE inventory.warehouseordermaps OWNER TO postgres;

--
-- TOC entry 375 (class 1259 OID 118947)
-- Name: warehouseordermaps_wh_order_map_id_seq; Type: SEQUENCE; Schema: inventory; Owner: postgres
--

ALTER TABLE inventory.warehouseordermaps ALTER COLUMN wh_order_map_id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME inventory.warehouseordermaps_wh_order_map_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 376 (class 1259 OID 118948)
-- Name: warehouseordersbackup; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.warehouseordersbackup (
    wh_order_id integer,
    origin_wh_name text,
    origin_wh_id integer,
    destination_wh_name text,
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
    wh_linked_order_no integer
);


ALTER TABLE inventory.warehouseordersbackup OWNER TO postgres;

--
-- TOC entry 377 (class 1259 OID 118953)
-- Name: warehouseordersearch; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.warehouseordersearch AS
 SELECT tp.assigned_driver,
    wo.wh_order_status,
    emp.loginid
   FROM ((inventory.warehouseorders wo
     LEFT JOIN inventory.trips tp ON ((wo.trip_id = tp.trip_id)))
     LEFT JOIN hr.employees emp ON ((emp.employeeiid = tp.assigned_driver)));


ALTER VIEW inventory.warehouseordersearch OWNER TO postgres;

--
-- TOC entry 378 (class 1259 OID 118958)
-- Name: warehouseorderstorewisesummary; Type: VIEW; Schema: inventory; Owner: postgres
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


ALTER VIEW inventory.warehouseorderstorewisesummary OWNER TO postgres;

--
-- TOC entry 379 (class 1259 OID 118963)
-- Name: warehouseordersummary; Type: VIEW; Schema: inventory; Owner: postgres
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


ALTER VIEW inventory.warehouseordersummary OWNER TO postgres;

--
-- TOC entry 380 (class 1259 OID 118968)
-- Name: warehouseorderwarehousewisesummary; Type: VIEW; Schema: inventory; Owner: postgres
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


ALTER VIEW inventory.warehouseorderwarehousewisesummary OWNER TO postgres;

--
-- TOC entry 381 (class 1259 OID 118973)
-- Name: warehousesearchview; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.warehousesearchview AS
 SELECT w.warehouse_id,
    w.warehouse_name,
    w.wh_type,
    w.warehouse_parent_city,
    c.city_name,
    b.brand_name
   FROM ((inventory.warehouses w
     LEFT JOIN inventory.cities c ON ((w.warehouse_parent_city_id = c.city_id)))
     LEFT JOIN inventory.brands b ON ((w.brand_id = b.brand_id)));


ALTER VIEW inventory.warehousesearchview OWNER TO postgres;

--
-- TOC entry 5622 (class 2604 OID 121554)
-- Name: brand_contracts contract_id; Type: DEFAULT; Schema: inventory; Owner: testuser
--

ALTER TABLE ONLY inventory.brand_contracts ALTER COLUMN contract_id SET DEFAULT nextval('inventory.brand_contracts_contract_id_seq'::regclass);


--
-- TOC entry 5606 (class 2604 OID 119459)
-- Name: city_own_warehouses city_wh_id; Type: DEFAULT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.city_own_warehouses ALTER COLUMN city_wh_id SET DEFAULT nextval('inventory.city_own_warehouses_city_wh_id_seq'::regclass);


--
-- TOC entry 5598 (class 2604 OID 119460)
-- Name: vehicles vehicleiid; Type: DEFAULT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.vehicles ALTER COLUMN vehicleiid SET DEFAULT nextval('inventory.vehicles_vehicleiid_seq'::regclass);


--
-- TOC entry 5729 (class 2606 OID 121564)
-- Name: brand_contracts brand_contracts_pkey; Type: CONSTRAINT; Schema: inventory; Owner: testuser
--

ALTER TABLE ONLY inventory.brand_contracts
    ADD CONSTRAINT brand_contracts_pkey PRIMARY KEY (contract_id);


--
-- TOC entry 5633 (class 2606 OID 120680)
-- Name: brands brand_id_unique; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brands
    ADD CONSTRAINT brand_id_unique UNIQUE (brand_id);


--
-- TOC entry 5658 (class 2606 OID 120682)
-- Name: brandpricelist brandpricelist_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brandpricelist
    ADD CONSTRAINT brandpricelist_pkey PRIMARY KEY (brand_price_list_id);


--
-- TOC entry 5668 (class 2606 OID 120684)
-- Name: city_own_warehouses city_own_warehouses_city_id_warehouse_id_key; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.city_own_warehouses
    ADD CONSTRAINT city_own_warehouses_city_id_warehouse_id_key UNIQUE (city_id, warehouse_id);


--
-- TOC entry 5670 (class 2606 OID 120686)
-- Name: city_own_warehouses city_own_warehouses_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.city_own_warehouses
    ADD CONSTRAINT city_own_warehouses_pkey PRIMARY KEY (city_wh_id);


--
-- TOC entry 5674 (class 2606 OID 120688)
-- Name: citypricelist citypricelist_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.citypricelist
    ADD CONSTRAINT citypricelist_pkey PRIMARY KEY (city_price_list_id);


--
-- TOC entry 5684 (class 2606 OID 120690)
-- Name: file_dumps files_dump_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.file_dumps
    ADD CONSTRAINT files_dump_pkey PRIMARY KEY (file_id);


--
-- TOC entry 5635 (class 2606 OID 120692)
-- Name: brands pk_brands; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brands
    ADD CONSTRAINT pk_brands PRIMARY KEY (brand_id);


--
-- TOC entry 5662 (class 2606 OID 120694)
-- Name: brandstoremapping pk_brandstoremapping; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brandstoremapping
    ADD CONSTRAINT pk_brandstoremapping PRIMARY KEY (sr_no);


--
-- TOC entry 5666 (class 2606 OID 120696)
-- Name: cities pk_cities; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.cities
    ADD CONSTRAINT pk_cities PRIMARY KEY (city_id);


--
-- TOC entry 5672 (class 2606 OID 120698)
-- Name: city_trip_dates pk_city_trip_id; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.city_trip_dates
    ADD CONSTRAINT pk_city_trip_id PRIMARY KEY (city_trip_id);


--
-- TOC entry 5686 (class 2606 OID 120700)
-- Name: inventories pk_inventories; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.inventories
    ADD CONSTRAINT pk_inventories PRIMARY KEY (inventory_id);


--
-- TOC entry 5688 (class 2606 OID 120702)
-- Name: inventoryjournal pk_inventoryjournal; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.inventoryjournal
    ADD CONSTRAINT pk_inventoryjournal PRIMARY KEY (journal_no);


--
-- TOC entry 5690 (class 2606 OID 120704)
-- Name: order_counter pk_order_counter; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.order_counter
    ADD CONSTRAINT pk_order_counter PRIMARY KEY ("row");


--
-- TOC entry 5692 (class 2606 OID 120706)
-- Name: orderjournal pk_orderjournal; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.orderjournal
    ADD CONSTRAINT pk_orderjournal PRIMARY KEY (journal_no);


--
-- TOC entry 5694 (class 2606 OID 120708)
-- Name: primaryorderdetails pk_primaryorderdetails; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryorderdetails
    ADD CONSTRAINT pk_primaryorderdetails PRIMARY KEY (primary_order_detail_id);


--
-- TOC entry 5656 (class 2606 OID 120710)
-- Name: primaryorders pk_primaryorders; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryorders
    ADD CONSTRAINT pk_primaryorders PRIMARY KEY (primary_order_id);


--
-- TOC entry 5637 (class 2606 OID 120712)
-- Name: products pk_products; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.products
    ADD CONSTRAINT pk_products PRIMARY KEY (product_id);


--
-- TOC entry 5705 (class 2606 OID 120714)
-- Name: secondaryorderdetails pk_secondaryorderdetails; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryorderdetails
    ADD CONSTRAINT pk_secondaryorderdetails PRIMARY KEY (order_detail_no);


--
-- TOC entry 5641 (class 2606 OID 120716)
-- Name: secondaryorders pk_secondaryorders; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryorders
    ADD CONSTRAINT pk_secondaryorders PRIMARY KEY (order_no);


--
-- TOC entry 5644 (class 2606 OID 120718)
-- Name: stores pk_stores; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.stores
    ADD CONSTRAINT pk_stores PRIMARY KEY (store_id);


--
-- TOC entry 5647 (class 2606 OID 120720)
-- Name: trips pk_trips; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.trips
    ADD CONSTRAINT pk_trips PRIMARY KEY (trip_id);


--
-- TOC entry 5650 (class 2606 OID 120722)
-- Name: vehicles pk_vehicles; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.vehicles
    ADD CONSTRAINT pk_vehicles PRIMARY KEY (vehicleid);


--
-- TOC entry 5719 (class 2606 OID 120724)
-- Name: warehouseorderdetails pk_warehouseorderdetails; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorderdetails
    ADD CONSTRAINT pk_warehouseorderdetails PRIMARY KEY (wh_order_detail_id);


--
-- TOC entry 5682 (class 2606 OID 120726)
-- Name: warehouseorders pk_warehouseorders; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorders
    ADD CONSTRAINT pk_warehouseorders PRIMARY KEY (wh_order_id);


--
-- TOC entry 5653 (class 2606 OID 120728)
-- Name: warehouses pk_warehouses; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouses
    ADD CONSTRAINT pk_warehouses PRIMARY KEY (warehouse_id);


--
-- TOC entry 5697 (class 2606 OID 120730)
-- Name: primaryattachmentmaps primaryattachmentmaps_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryattachmentmaps
    ADD CONSTRAINT primaryattachmentmaps_pkey PRIMARY KEY (primary_attachment_iid);


--
-- TOC entry 5702 (class 2606 OID 120732)
-- Name: secondaryattachmentmaps secondaryattachmentmaps_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryattachmentmaps
    ADD CONSTRAINT secondaryattachmentmaps_pkey PRIMARY KEY (secondary_attachment_iid);


--
-- TOC entry 5707 (class 2606 OID 120734)
-- Name: servicecategories servicecategories_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.servicecategories
    ADD CONSTRAINT servicecategories_pkey PRIMARY KEY (service_cat_id);


--
-- TOC entry 5709 (class 2606 OID 120736)
-- Name: serviceitems serviceitems_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.serviceitems
    ADD CONSTRAINT serviceitems_pkey PRIMARY KEY (service_item_id);


--
-- TOC entry 5711 (class 2606 OID 120738)
-- Name: settings settings_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.settings
    ADD CONSTRAINT settings_pkey PRIMARY KEY (setting_code);


--
-- TOC entry 5664 (class 2606 OID 120740)
-- Name: brandstoremapping sr_no_unique; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brandstoremapping
    ADD CONSTRAINT sr_no_unique UNIQUE (sr_no);


--
-- TOC entry 5735 (class 2606 OID 121603)
-- Name: brand_contracts uk_brand_service_city_dates; Type: CONSTRAINT; Schema: inventory; Owner: testuser
--

ALTER TABLE ONLY inventory.brand_contracts
    ADD CONSTRAINT uk_brand_service_city_dates UNIQUE (brand_id, service_item_id, city_id, from_date, to_date);


--
-- TOC entry 5678 (class 2606 OID 120742)
-- Name: warehouseattachmentmaps warehouseattachmentmaps_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseattachmentmaps
    ADD CONSTRAINT warehouseattachmentmaps_pkey PRIMARY KEY (warehouse_attachment_iid);


--
-- TOC entry 5716 (class 2606 OID 120744)
-- Name: warehouseorderdetail_reference_maps warehouseorderdetail_reference_maps_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorderdetail_reference_maps
    ADD CONSTRAINT warehouseorderdetail_reference_maps_pkey PRIMARY KEY (wh_order_detail_id, wh_order_id, reference_order_id);


--
-- TOC entry 5724 (class 2606 OID 120746)
-- Name: warehouseordermaps warehouseordermaps_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseordermaps
    ADD CONSTRAINT warehouseordermaps_pkey PRIMARY KEY (wh_order_map_id);


--
-- TOC entry 5645 (class 1259 OID 121019)
-- Name: fki_fk_assigned_driver; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_assigned_driver ON inventory.trips USING btree (assigned_driver);


--
-- TOC entry 5712 (class 1259 OID 121020)
-- Name: fki_fk_city_id; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_city_id ON inventory.tripplannigs USING btree (city_id);


--
-- TOC entry 5679 (class 1259 OID 121021)
-- Name: fki_fk_linked_primary_order_id; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_linked_primary_order_id ON inventory.warehouseorders USING btree (linked_primary_order_id);


--
-- TOC entry 5680 (class 1259 OID 121022)
-- Name: fki_fk_linked_secondary_order_id; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_linked_secondary_order_id ON inventory.warehouseorders USING btree (linked_secondary_order_id);


--
-- TOC entry 5695 (class 1259 OID 121023)
-- Name: fki_fk_primary_order_id; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_primary_order_id ON inventory.primaryattachmentmaps USING btree (primary_order_id);


--
-- TOC entry 5698 (class 1259 OID 121024)
-- Name: fki_fk_primaryorder; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_primaryorder ON inventory.primaryorderdetails_deleted USING btree (primary_order_id);


--
-- TOC entry 5699 (class 1259 OID 121025)
-- Name: fki_fk_primaryorderdetailsdeleted_primaryorders; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_primaryorderdetailsdeleted_primaryorders ON inventory.primaryorderdetails_deleted USING btree (primary_order_id);


--
-- TOC entry 5654 (class 1259 OID 121026)
-- Name: fki_fk_primaryorders_trip; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_primaryorders_trip ON inventory.primaryorders USING btree (trip_assigned);


--
-- TOC entry 5700 (class 1259 OID 121027)
-- Name: fki_fk_secondary_order_no; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_secondary_order_no ON inventory.secondaryattachmentmaps USING btree (secondary_order_no);


--
-- TOC entry 5703 (class 1259 OID 121028)
-- Name: fki_fk_secondaryorderdetails_secondaryorder; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_secondaryorderdetails_secondaryorder ON inventory.secondaryorderdetails USING btree (order_no);


--
-- TOC entry 5638 (class 1259 OID 121029)
-- Name: fki_fk_secondaryorders_city; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_secondaryorders_city ON inventory.secondaryorders USING btree (order_city_id);


--
-- TOC entry 5639 (class 1259 OID 121030)
-- Name: fki_fk_secondaryorders_trip; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_secondaryorders_trip ON inventory.secondaryorders USING btree (trip_assigned);


--
-- TOC entry 5642 (class 1259 OID 121031)
-- Name: fki_fk_store_city; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_store_city ON inventory.stores USING btree (city_id);


--
-- TOC entry 5648 (class 1259 OID 121032)
-- Name: fki_fk_vehicle_city; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_vehicle_city ON inventory.vehicles USING btree (city_id);


--
-- TOC entry 5651 (class 1259 OID 121033)
-- Name: fki_fk_warehouse_city; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_warehouse_city ON inventory.warehouses USING btree (warehouse_parent_city_id);


--
-- TOC entry 5725 (class 1259 OID 121034)
-- Name: fki_fk_warehouseorderbackup_dest_wh_id; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_warehouseorderbackup_dest_wh_id ON inventory.warehouseordersbackup USING btree (destination_wh_id);


--
-- TOC entry 5726 (class 1259 OID 121035)
-- Name: fki_fk_warehouseorderbackup_orgin_wh_id; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_warehouseorderbackup_orgin_wh_id ON inventory.warehouseordersbackup USING btree (origin_wh_id);


--
-- TOC entry 5717 (class 1259 OID 121036)
-- Name: fki_fk_warehouseorderdetails_wh_order; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_warehouseorderdetails_wh_order ON inventory.warehouseorderdetails USING btree (wh_order_id);


--
-- TOC entry 5727 (class 1259 OID 121037)
-- Name: fki_fk_wh_order_id; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_wh_order_id ON inventory.warehouseordersbackup USING btree (wh_order_id);


--
-- TOC entry 5720 (class 1259 OID 121038)
-- Name: fki_linked_primary_order_id_fk; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_linked_primary_order_id_fk ON inventory.warehouseordermaps USING btree (linked_primary_order_id);


--
-- TOC entry 5721 (class 1259 OID 121039)
-- Name: fki_linked_secondary_order_id_fk; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_linked_secondary_order_id_fk ON inventory.warehouseordermaps USING btree (linked_secondary_order_id);


--
-- TOC entry 5713 (class 1259 OID 121040)
-- Name: fki_warehoue_order; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_warehoue_order ON inventory.warehouseorderdetail_reference_maps USING btree (wh_order_id);


--
-- TOC entry 5714 (class 1259 OID 121041)
-- Name: fki_wh_order_detail_id_fk; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_wh_order_detail_id_fk ON inventory.warehouseorderdetail_reference_maps USING btree (wh_order_detail_id);


--
-- TOC entry 5722 (class 1259 OID 121042)
-- Name: fki_wh_order_id_fk; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_wh_order_id_fk ON inventory.warehouseordermaps USING btree (wh_order_id);


--
-- TOC entry 5730 (class 1259 OID 121578)
-- Name: idx_brand_contracts_brand_id; Type: INDEX; Schema: inventory; Owner: testuser
--

CREATE INDEX idx_brand_contracts_brand_id ON inventory.brand_contracts USING btree (brand_id);


--
-- TOC entry 5731 (class 1259 OID 121601)
-- Name: idx_brand_contracts_city_id; Type: INDEX; Schema: inventory; Owner: testuser
--

CREATE INDEX idx_brand_contracts_city_id ON inventory.brand_contracts USING btree (city_id);


--
-- TOC entry 5732 (class 1259 OID 121581)
-- Name: idx_brand_contracts_dates; Type: INDEX; Schema: inventory; Owner: testuser
--

CREATE INDEX idx_brand_contracts_dates ON inventory.brand_contracts USING btree (from_date, to_date);


--
-- TOC entry 5733 (class 1259 OID 121579)
-- Name: idx_brand_contracts_service_id; Type: INDEX; Schema: inventory; Owner: testuser
--

CREATE INDEX idx_brand_contracts_service_id ON inventory.brand_contracts USING btree (service_item_id);


--
-- TOC entry 5659 (class 1259 OID 121506)
-- Name: idx_brandpricelist_brand_service; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX idx_brandpricelist_brand_service ON inventory.brandpricelist USING btree (brand_id, service_item_id);


--
-- TOC entry 5660 (class 1259 OID 121507)
-- Name: idx_brandpricelist_effective_dates; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX idx_brandpricelist_effective_dates ON inventory.brandpricelist USING btree (from_date, to_date);


--
-- TOC entry 5675 (class 1259 OID 121508)
-- Name: idx_citypricelist_city_service; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX idx_citypricelist_city_service ON inventory.citypricelist USING btree (city_id, service_item_id);


--
-- TOC entry 5676 (class 1259 OID 121509)
-- Name: idx_citypricelist_effective_dates; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX idx_citypricelist_effective_dates ON inventory.citypricelist USING btree (from_date, to_date);


--
-- TOC entry 5961 (class 2618 OID 118851)
-- Name: primaryinwardigsearchview _RETURN; Type: RULE; Schema: inventory; Owner: postgres
--

CREATE OR REPLACE VIEW inventory.primaryinwardigsearchview AS
 SELECT primaryorders.primary_order_id AS order_id,
    primaryorders.order_number AS primary_order_id,
    w.warehouse_name AS origin_wh_name,
    primaryorders.origin_wh_id,
    w2.warehouse_name AS destination_wh_name,
    primaryorders.destination_wh_id,
    primaryorders.primary_movement_type,
    b.brand_name AS primary_order_brand_name,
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
     LEFT JOIN inventory.brands b ON ((b.brand_id = primaryorders.primary_order_brand_id)))
     LEFT JOIN inventory.primaryorderdetails pod ON ((pod.primary_order_id = primaryorders.primary_order_id)))
     LEFT JOIN ( SELECT primaryattachmentmaps.primary_order_id,
            count(*) AS attachmentcount
           FROM inventory.primaryattachmentmaps
          GROUP BY primaryattachmentmaps.primary_order_id) attachmentcounts ON ((attachmentcounts.primary_order_id = primaryorders.primary_order_id)))
  WHERE ((primaryorders.primary_order_status = 'Completed'::text) AND (primaryorders.order_type_name = 'Primary Trip'::text))
  GROUP BY primaryorders.primary_order_id, w.warehouse_name, w2.warehouse_name, b.brand_name, primaryorders.origin_wh_id, primaryorders.destination_wh_id, primaryorders.primary_movement_type, primaryorders.primary_order_brand_id, primaryorders.primary_order_planned_date, primaryorders.primary_order_status, primaryorders.primary_order_booking_date, primaryorders.primary_order_actual_date, primaryorders.trip_assigned, attachmentcounts.attachmentcount;


--
-- TOC entry 5794 (class 2620 OID 121583)
-- Name: brand_contracts tr_brand_contracts_updated_at; Type: TRIGGER; Schema: inventory; Owner: testuser
--

CREATE TRIGGER tr_brand_contracts_updated_at BEFORE UPDATE ON inventory.brand_contracts FOR EACH ROW EXECUTE FUNCTION inventory.update_brand_contracts_updated_at();


--
-- TOC entry 5755 (class 2606 OID 121076)
-- Name: city_own_warehouses city_own_warehouses_city_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.city_own_warehouses
    ADD CONSTRAINT city_own_warehouses_city_id_fkey FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- TOC entry 5756 (class 2606 OID 121081)
-- Name: city_own_warehouses city_own_warehouses_warehouse_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.city_own_warehouses
    ADD CONSTRAINT city_own_warehouses_warehouse_id_fkey FOREIGN KEY (warehouse_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 5742 (class 2606 OID 121086)
-- Name: trips fk_assigned_driver; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.trips
    ADD CONSTRAINT fk_assigned_driver FOREIGN KEY (assigned_driver) REFERENCES hr.employees(employeeiid);


--
-- TOC entry 5791 (class 2606 OID 121568)
-- Name: brand_contracts fk_brand_contracts_brand; Type: FK CONSTRAINT; Schema: inventory; Owner: testuser
--

ALTER TABLE ONLY inventory.brand_contracts
    ADD CONSTRAINT fk_brand_contracts_brand FOREIGN KEY (brand_id) REFERENCES inventory.brands(brand_id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- TOC entry 5792 (class 2606 OID 121596)
-- Name: brand_contracts fk_brand_contracts_city; Type: FK CONSTRAINT; Schema: inventory; Owner: testuser
--

ALTER TABLE ONLY inventory.brand_contracts
    ADD CONSTRAINT fk_brand_contracts_city FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id) ON UPDATE CASCADE ON DELETE SET NULL;


--
-- TOC entry 5793 (class 2606 OID 121573)
-- Name: brand_contracts fk_brand_contracts_service; Type: FK CONSTRAINT; Schema: inventory; Owner: testuser
--

ALTER TABLE ONLY inventory.brand_contracts
    ADD CONSTRAINT fk_brand_contracts_service FOREIGN KEY (service_item_id) REFERENCES inventory.serviceitems(service_item_id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- TOC entry 5751 (class 2606 OID 121091)
-- Name: brandpricelist fk_brandpricelist_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brandpricelist
    ADD CONSTRAINT fk_brandpricelist_brands FOREIGN KEY (brand_id) REFERENCES inventory.brands(brand_id);


--
-- TOC entry 5752 (class 2606 OID 121096)
-- Name: brandpricelist fk_brandpricelist_serviceitems; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brandpricelist
    ADD CONSTRAINT fk_brandpricelist_serviceitems FOREIGN KEY (service_item_id) REFERENCES inventory.serviceitems(service_item_id);


--
-- TOC entry 5753 (class 2606 OID 121101)
-- Name: brandstoremapping fk_brandstoremapping_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brandstoremapping
    ADD CONSTRAINT fk_brandstoremapping_brands FOREIGN KEY (brand_id) REFERENCES inventory.brands(brand_id);


--
-- TOC entry 5754 (class 2606 OID 121106)
-- Name: brandstoremapping fk_brandstoremapping_stores; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brandstoremapping
    ADD CONSTRAINT fk_brandstoremapping_stores FOREIGN KEY (store_id) REFERENCES inventory.stores(store_id);


--
-- TOC entry 5758 (class 2606 OID 121111)
-- Name: citypricelist fk_city; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.citypricelist
    ADD CONSTRAINT fk_city FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- TOC entry 5779 (class 2606 OID 121116)
-- Name: tripplannigs fk_city_id; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.tripplannigs
    ADD CONSTRAINT fk_city_id FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- TOC entry 5757 (class 2606 OID 121121)
-- Name: city_trip_dates fk_city_trip_cities; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.city_trip_dates
    ADD CONSTRAINT fk_city_trip_cities FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- TOC entry 5766 (class 2606 OID 121126)
-- Name: inventories fk_inventories_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.inventories
    ADD CONSTRAINT fk_inventories_brands FOREIGN KEY (brand_id) REFERENCES inventory.brands(brand_id);


--
-- TOC entry 5767 (class 2606 OID 121131)
-- Name: inventories fk_inventories_products; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.inventories
    ADD CONSTRAINT fk_inventories_products FOREIGN KEY (product_id) REFERENCES inventory.products(product_id);


--
-- TOC entry 5768 (class 2606 OID 121136)
-- Name: inventories fk_inventories_warehouse; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.inventories
    ADD CONSTRAINT fk_inventories_warehouse FOREIGN KEY (warehouse_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 5769 (class 2606 OID 121141)
-- Name: inventoryjournal fk_inventoryjournal_products; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.inventoryjournal
    ADD CONSTRAINT fk_inventoryjournal_products FOREIGN KEY (product_id) REFERENCES inventory.products(product_id);


--
-- TOC entry 5770 (class 2606 OID 121146)
-- Name: inventoryjournal fk_inventoryjournal_warehouses1; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.inventoryjournal
    ADD CONSTRAINT fk_inventoryjournal_warehouses1 FOREIGN KEY (origin_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 5771 (class 2606 OID 121151)
-- Name: inventoryjournal fk_inventoryjournal_warehouses2; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.inventoryjournal
    ADD CONSTRAINT fk_inventoryjournal_warehouses2 FOREIGN KEY (destination_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 5761 (class 2606 OID 121156)
-- Name: warehouseorders fk_linked_primary_order_id; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorders
    ADD CONSTRAINT fk_linked_primary_order_id FOREIGN KEY (linked_primary_order_id) REFERENCES inventory.primaryorders(primary_order_id);


--
-- TOC entry 5762 (class 2606 OID 121161)
-- Name: warehouseorders fk_linked_secondary_order_id; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorders
    ADD CONSTRAINT fk_linked_secondary_order_id FOREIGN KEY (linked_secondary_order_id) REFERENCES inventory.secondaryorders(order_no);


--
-- TOC entry 5774 (class 2606 OID 121166)
-- Name: primaryattachmentmaps fk_primary_order_id; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryattachmentmaps
    ADD CONSTRAINT fk_primary_order_id FOREIGN KEY (primary_order_id) REFERENCES inventory.primaryorders(primary_order_id);


--
-- TOC entry 5772 (class 2606 OID 121171)
-- Name: primaryorderdetails fk_primaryorderdetails_primaryorders; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryorderdetails
    ADD CONSTRAINT fk_primaryorderdetails_primaryorders FOREIGN KEY (primary_order_id) REFERENCES inventory.primaryorders(primary_order_id);


--
-- TOC entry 5773 (class 2606 OID 121176)
-- Name: primaryorderdetails fk_primaryorderdetails_products; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryorderdetails
    ADD CONSTRAINT fk_primaryorderdetails_products FOREIGN KEY (product_id) REFERENCES inventory.products(product_id);


--
-- TOC entry 5747 (class 2606 OID 121181)
-- Name: primaryorders fk_primaryorders_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryorders
    ADD CONSTRAINT fk_primaryorders_brands FOREIGN KEY (primary_order_brand_id) REFERENCES inventory.brands(brand_id);


--
-- TOC entry 5748 (class 2606 OID 121186)
-- Name: primaryorders fk_primaryorders_trip; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryorders
    ADD CONSTRAINT fk_primaryorders_trip FOREIGN KEY (trip_assigned) REFERENCES inventory.trips(trip_id);


--
-- TOC entry 5749 (class 2606 OID 121191)
-- Name: primaryorders fk_primaryorders_warehouses1; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryorders
    ADD CONSTRAINT fk_primaryorders_warehouses1 FOREIGN KEY (origin_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 5750 (class 2606 OID 121196)
-- Name: primaryorders fk_primaryorders_warehouses2; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryorders
    ADD CONSTRAINT fk_primaryorders_warehouses2 FOREIGN KEY (destination_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 5736 (class 2606 OID 121201)
-- Name: products fk_products_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.products
    ADD CONSTRAINT fk_products_brands FOREIGN KEY (brand_id) REFERENCES inventory.brands(brand_id);


--
-- TOC entry 5775 (class 2606 OID 121206)
-- Name: secondaryattachmentmaps fk_secondary_order_no; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryattachmentmaps
    ADD CONSTRAINT fk_secondary_order_no FOREIGN KEY (secondary_order_no) REFERENCES inventory.secondaryorders(order_no);


--
-- TOC entry 5776 (class 2606 OID 121211)
-- Name: secondaryorderdetails fk_secondaryorderdetails_products; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryorderdetails
    ADD CONSTRAINT fk_secondaryorderdetails_products FOREIGN KEY (product_id) REFERENCES inventory.products(product_id);


--
-- TOC entry 5777 (class 2606 OID 121216)
-- Name: secondaryorderdetails fk_secondaryorderdetails_secondaryorder; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryorderdetails
    ADD CONSTRAINT fk_secondaryorderdetails_secondaryorder FOREIGN KEY (order_no) REFERENCES inventory.secondaryorders(order_no);


--
-- TOC entry 5737 (class 2606 OID 121221)
-- Name: secondaryorders fk_secondaryorders_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryorders
    ADD CONSTRAINT fk_secondaryorders_brands FOREIGN KEY (order_brand) REFERENCES inventory.brands(brand_id);


--
-- TOC entry 5738 (class 2606 OID 121226)
-- Name: secondaryorders fk_secondaryorders_city; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryorders
    ADD CONSTRAINT fk_secondaryorders_city FOREIGN KEY (order_city_id) REFERENCES inventory.cities(city_id);


--
-- TOC entry 5739 (class 2606 OID 121231)
-- Name: secondaryorders fk_secondaryorders_stores; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryorders
    ADD CONSTRAINT fk_secondaryorders_stores FOREIGN KEY (store_id) REFERENCES inventory.stores(store_id);


--
-- TOC entry 5740 (class 2606 OID 121236)
-- Name: secondaryorders fk_secondaryorders_trip; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryorders
    ADD CONSTRAINT fk_secondaryorders_trip FOREIGN KEY (trip_assigned) REFERENCES inventory.trips(trip_id);


--
-- TOC entry 5778 (class 2606 OID 121241)
-- Name: serviceitems fk_service_category; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.serviceitems
    ADD CONSTRAINT fk_service_category FOREIGN KEY (service_cat_id) REFERENCES inventory.servicecategories(service_cat_id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- TOC entry 5759 (class 2606 OID 121246)
-- Name: citypricelist fk_service_item; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.citypricelist
    ADD CONSTRAINT fk_service_item FOREIGN KEY (service_item_id) REFERENCES inventory.serviceitems(service_item_id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- TOC entry 5741 (class 2606 OID 121251)
-- Name: stores fk_store_city; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.stores
    ADD CONSTRAINT fk_store_city FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- TOC entry 5743 (class 2606 OID 121256)
-- Name: trips fk_trips_vehicles; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.trips
    ADD CONSTRAINT fk_trips_vehicles FOREIGN KEY (trip_vehicle_id) REFERENCES inventory.vehicles(vehicleid);


--
-- TOC entry 5744 (class 2606 OID 121261)
-- Name: vehicles fk_vehicle_city; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.vehicles
    ADD CONSTRAINT fk_vehicle_city FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- TOC entry 5745 (class 2606 OID 121266)
-- Name: warehouses fk_warehouse_city; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouses
    ADD CONSTRAINT fk_warehouse_city FOREIGN KEY (warehouse_parent_city_id) REFERENCES inventory.cities(city_id);


--
-- TOC entry 5788 (class 2606 OID 121271)
-- Name: warehouseordersbackup fk_warehouseorderbackup_dest_wh_id; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseordersbackup
    ADD CONSTRAINT fk_warehouseorderbackup_dest_wh_id FOREIGN KEY (destination_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 5789 (class 2606 OID 121276)
-- Name: warehouseordersbackup fk_warehouseorderbackup_orgin_wh_id; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseordersbackup
    ADD CONSTRAINT fk_warehouseorderbackup_orgin_wh_id FOREIGN KEY (origin_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 5782 (class 2606 OID 121281)
-- Name: warehouseorderdetails fk_warehouseorderdetails_products; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorderdetails
    ADD CONSTRAINT fk_warehouseorderdetails_products FOREIGN KEY (product_id) REFERENCES inventory.products(product_id);


--
-- TOC entry 5783 (class 2606 OID 121286)
-- Name: warehouseorderdetails fk_warehouseorderdetails_wh_order; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorderdetails
    ADD CONSTRAINT fk_warehouseorderdetails_wh_order FOREIGN KEY (wh_order_id) REFERENCES inventory.warehouseorders(wh_order_id);


--
-- TOC entry 5763 (class 2606 OID 121291)
-- Name: warehouseorders fk_warehouseorders_trips; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorders
    ADD CONSTRAINT fk_warehouseorders_trips FOREIGN KEY (trip_id) REFERENCES inventory.trips(trip_id);


--
-- TOC entry 5764 (class 2606 OID 121296)
-- Name: warehouseorders fk_warehouseorders_warehouses1; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorders
    ADD CONSTRAINT fk_warehouseorders_warehouses1 FOREIGN KEY (origin_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 5765 (class 2606 OID 121301)
-- Name: warehouseorders fk_warehouseorders_warehouses2; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorders
    ADD CONSTRAINT fk_warehouseorders_warehouses2 FOREIGN KEY (destination_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 5746 (class 2606 OID 121306)
-- Name: warehouses fk_warehouses_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouses
    ADD CONSTRAINT fk_warehouses_brands FOREIGN KEY (brand_id) REFERENCES inventory.brands(brand_id);


--
-- TOC entry 5790 (class 2606 OID 121311)
-- Name: warehouseordersbackup fk_wh_order_id; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseordersbackup
    ADD CONSTRAINT fk_wh_order_id FOREIGN KEY (wh_order_id) REFERENCES inventory.warehouseorders(wh_order_id);


--
-- TOC entry 5760 (class 2606 OID 121316)
-- Name: warehouseattachmentmaps fk_wh_order_id; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseattachmentmaps
    ADD CONSTRAINT fk_wh_order_id FOREIGN KEY (wh_order_id) REFERENCES inventory.warehouseorders(wh_order_id);


--
-- TOC entry 5784 (class 2606 OID 121321)
-- Name: warehouseordermaps linked_primary_order_id_fk; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseordermaps
    ADD CONSTRAINT linked_primary_order_id_fk FOREIGN KEY (linked_primary_order_id) REFERENCES inventory.primaryorders(primary_order_id);


--
-- TOC entry 5785 (class 2606 OID 121326)
-- Name: warehouseordermaps linked_secondary_order_id_fk; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseordermaps
    ADD CONSTRAINT linked_secondary_order_id_fk FOREIGN KEY (linked_secondary_order_id) REFERENCES inventory.secondaryorders(order_no);


--
-- TOC entry 5780 (class 2606 OID 121331)
-- Name: warehouseorderdetail_reference_maps wh_order_detail_id_fk; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorderdetail_reference_maps
    ADD CONSTRAINT wh_order_detail_id_fk FOREIGN KEY (wh_order_detail_id) REFERENCES inventory.warehouseorderdetails(wh_order_detail_id);


--
-- TOC entry 5786 (class 2606 OID 121336)
-- Name: warehouseordermaps wh_order_detail_id_fk; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseordermaps
    ADD CONSTRAINT wh_order_detail_id_fk FOREIGN KEY (wh_order_detail_id) REFERENCES inventory.warehouseorderdetails(wh_order_detail_id);


--
-- TOC entry 5781 (class 2606 OID 121341)
-- Name: warehouseorderdetail_reference_maps wh_order_id_fk; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorderdetail_reference_maps
    ADD CONSTRAINT wh_order_id_fk FOREIGN KEY (wh_order_id) REFERENCES inventory.warehouseorders(wh_order_id);


--
-- TOC entry 5787 (class 2606 OID 121346)
-- Name: warehouseordermaps wh_order_id_fk; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseordermaps
    ADD CONSTRAINT wh_order_id_fk FOREIGN KEY (wh_order_id) REFERENCES inventory.warehouseorders(wh_order_id);


--
-- TOC entry 5982 (class 0 OID 0)
-- Dependencies: 7
-- Name: SCHEMA inventory; Type: ACL; Schema: -; Owner: postgres
--

GRANT USAGE ON SCHEMA inventory TO testuser;
GRANT USAGE ON SCHEMA inventory TO uatuser;


--
-- TOC entry 5983 (class 0 OID 0)
-- Dependencies: 256
-- Name: TABLE brands; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.brands TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.brands TO uatuser;


--
-- TOC entry 5984 (class 0 OID 0)
-- Dependencies: 257
-- Name: TABLE products; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.products TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.products TO uatuser;


--
-- TOC entry 5985 (class 0 OID 0)
-- Dependencies: 309
-- Name: TABLE secondaryorders; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.secondaryorders TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.secondaryorders TO uatuser;


--
-- TOC entry 5986 (class 0 OID 0)
-- Dependencies: 310
-- Name: TABLE stores; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.stores TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.stores TO uatuser;


--
-- TOC entry 5987 (class 0 OID 0)
-- Dependencies: 311
-- Name: TABLE trips; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.trips TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.trips TO uatuser;


--
-- TOC entry 5988 (class 0 OID 0)
-- Dependencies: 312
-- Name: TABLE vehicles; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.vehicles TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.vehicles TO uatuser;


--
-- TOC entry 5989 (class 0 OID 0)
-- Dependencies: 313
-- Name: TABLE warehouses; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouses TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouses TO uatuser;


--
-- TOC entry 5990 (class 0 OID 0)
-- Dependencies: 314
-- Name: TABLE assignvehiclebrandsearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.assignvehiclebrandsearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.assignvehiclebrandsearchview TO uatuser;


--
-- TOC entry 5991 (class 0 OID 0)
-- Dependencies: 315
-- Name: TABLE assignvehiclelocalitysearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.assignvehiclelocalitysearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.assignvehiclelocalitysearchview TO uatuser;


--
-- TOC entry 5992 (class 0 OID 0)
-- Dependencies: 316
-- Name: TABLE primaryorders; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.primaryorders TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.primaryorders TO uatuser;


--
-- TOC entry 5993 (class 0 OID 0)
-- Dependencies: 317
-- Name: TABLE assignvehicleprimarysearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.assignvehicleprimarysearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.assignvehicleprimarysearchview TO uatuser;


--
-- TOC entry 5994 (class 0 OID 0)
-- Dependencies: 318
-- Name: TABLE assignvehiclesearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.assignvehiclesearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.assignvehiclesearchview TO uatuser;


--
-- TOC entry 5998 (class 0 OID 0)
-- Dependencies: 524
-- Name: TABLE brand_contracts; Type: ACL; Schema: inventory; Owner: testuser
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.brand_contracts TO uatuser;


--
-- TOC entry 6000 (class 0 OID 0)
-- Dependencies: 523
-- Name: SEQUENCE brand_contracts_contract_id_seq; Type: ACL; Schema: inventory; Owner: testuser
--

GRANT USAGE ON SEQUENCE inventory.brand_contracts_contract_id_seq TO uatuser;


--
-- TOC entry 6001 (class 0 OID 0)
-- Dependencies: 319
-- Name: TABLE brandpricelist; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.brandpricelist TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.brandpricelist TO uatuser;


--
-- TOC entry 6002 (class 0 OID 0)
-- Dependencies: 320
-- Name: TABLE brandsearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.brandsearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.brandsearchview TO uatuser;


--
-- TOC entry 6003 (class 0 OID 0)
-- Dependencies: 321
-- Name: TABLE brandstoremapping; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.brandstoremapping TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.brandstoremapping TO uatuser;


--
-- TOC entry 6004 (class 0 OID 0)
-- Dependencies: 322
-- Name: TABLE cities; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.cities TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.cities TO uatuser;


--
-- TOC entry 6005 (class 0 OID 0)
-- Dependencies: 323
-- Name: TABLE city_own_warehouses; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.city_own_warehouses TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.city_own_warehouses TO uatuser;


--
-- TOC entry 6007 (class 0 OID 0)
-- Dependencies: 324
-- Name: SEQUENCE city_own_warehouses_city_wh_id_seq; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT USAGE ON SEQUENCE inventory.city_own_warehouses_city_wh_id_seq TO testuser;
GRANT ALL ON SEQUENCE inventory.city_own_warehouses_city_wh_id_seq TO uatuser;


--
-- TOC entry 6008 (class 0 OID 0)
-- Dependencies: 325
-- Name: TABLE city_trip_dates; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.city_trip_dates TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.city_trip_dates TO uatuser;


--
-- TOC entry 6009 (class 0 OID 0)
-- Dependencies: 326
-- Name: TABLE citypricelist; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.citypricelist TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.citypricelist TO uatuser;


--
-- TOC entry 6010 (class 0 OID 0)
-- Dependencies: 522
-- Name: SEQUENCE citypricelist_city_price_list_id_seq; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT USAGE ON SEQUENCE inventory.citypricelist_city_price_list_id_seq TO testuser;
GRANT ALL ON SEQUENCE inventory.citypricelist_city_price_list_id_seq TO uatuser;


--
-- TOC entry 6011 (class 0 OID 0)
-- Dependencies: 327
-- Name: TABLE citysearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.citysearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.citysearchview TO uatuser;


--
-- TOC entry 6012 (class 0 OID 0)
-- Dependencies: 328
-- Name: TABLE warehouseattachmentmaps; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseattachmentmaps TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseattachmentmaps TO uatuser;


--
-- TOC entry 6013 (class 0 OID 0)
-- Dependencies: 329
-- Name: TABLE warehouseorders; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseorders TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseorders TO uatuser;


--
-- TOC entry 6014 (class 0 OID 0)
-- Dependencies: 330
-- Name: TABLE directdropsearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.directdropsearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.directdropsearchview TO uatuser;


--
-- TOC entry 6015 (class 0 OID 0)
-- Dependencies: 331
-- Name: TABLE employeesearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.employeesearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.employeesearchview TO uatuser;


--
-- TOC entry 6016 (class 0 OID 0)
-- Dependencies: 332
-- Name: TABLE file_dumps; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.file_dumps TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.file_dumps TO uatuser;


--
-- TOC entry 6017 (class 0 OID 0)
-- Dependencies: 333
-- Name: TABLE inventories; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.inventories TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.inventories TO uatuser;


--
-- TOC entry 6018 (class 0 OID 0)
-- Dependencies: 334
-- Name: SEQUENCE inventories_inventory_id_seq; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT USAGE ON SEQUENCE inventory.inventories_inventory_id_seq TO testuser;
GRANT ALL ON SEQUENCE inventory.inventories_inventory_id_seq TO uatuser;


--
-- TOC entry 6019 (class 0 OID 0)
-- Dependencies: 335
-- Name: TABLE inventoryjournal; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.inventoryjournal TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.inventoryjournal TO uatuser;


--
-- TOC entry 6020 (class 0 OID 0)
-- Dependencies: 336
-- Name: TABLE inventorysearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.inventorysearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.inventorysearchview TO uatuser;


--
-- TOC entry 6021 (class 0 OID 0)
-- Dependencies: 337
-- Name: TABLE loadoutsearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.loadoutsearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.loadoutsearchview TO uatuser;


--
-- TOC entry 6022 (class 0 OID 0)
-- Dependencies: 338
-- Name: TABLE myloadoutordersummarysearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.myloadoutordersummarysearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.myloadoutordersummarysearchview TO uatuser;


--
-- TOC entry 6023 (class 0 OID 0)
-- Dependencies: 339
-- Name: TABLE mypickkuporderstatuswise; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.mypickkuporderstatuswise TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.mypickkuporderstatuswise TO uatuser;


--
-- TOC entry 6024 (class 0 OID 0)
-- Dependencies: 340
-- Name: TABLE mypickkupordersummarysearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.mypickkupordersummarysearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.mypickkupordersummarysearchview TO uatuser;


--
-- TOC entry 6025 (class 0 OID 0)
-- Dependencies: 341
-- Name: TABLE mypickkupordersummarywarehousewise; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.mypickkupordersummarywarehousewise TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.mypickkupordersummarywarehousewise TO uatuser;


--
-- TOC entry 6026 (class 0 OID 0)
-- Dependencies: 342
-- Name: TABLE order_counter; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.order_counter TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.order_counter TO uatuser;


--
-- TOC entry 6027 (class 0 OID 0)
-- Dependencies: 343
-- Name: TABLE orderjournal; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.orderjournal TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.orderjournal TO uatuser;


--
-- TOC entry 6028 (class 0 OID 0)
-- Dependencies: 344
-- Name: TABLE orderjournalsearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.orderjournalsearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.orderjournalsearchview TO uatuser;


--
-- TOC entry 6029 (class 0 OID 0)
-- Dependencies: 345
-- Name: TABLE primaryorderdetails; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.primaryorderdetails TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.primaryorderdetails TO uatuser;


--
-- TOC entry 6030 (class 0 OID 0)
-- Dependencies: 346
-- Name: TABLE pickupsearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.pickupsearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.pickupsearchview TO uatuser;


--
-- TOC entry 6031 (class 0 OID 0)
-- Dependencies: 347
-- Name: TABLE primaryattachmentmaps; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.primaryattachmentmaps TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.primaryattachmentmaps TO uatuser;


--
-- TOC entry 6032 (class 0 OID 0)
-- Dependencies: 348
-- Name: SEQUENCE primaryattachmentmaps_primary_attachment_iid_seq; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT USAGE ON SEQUENCE inventory.primaryattachmentmaps_primary_attachment_iid_seq TO testuser;
GRANT USAGE ON SEQUENCE inventory.primaryattachmentmaps_primary_attachment_iid_seq TO uatuser;


--
-- TOC entry 6033 (class 0 OID 0)
-- Dependencies: 349
-- Name: TABLE primaryinwardigsearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.primaryinwardigsearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.primaryinwardigsearchview TO uatuser;


--
-- TOC entry 6034 (class 0 OID 0)
-- Dependencies: 350
-- Name: TABLE primaryorderdetails_deleted; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.primaryorderdetails_deleted TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.primaryorderdetails_deleted TO uatuser;


--
-- TOC entry 6035 (class 0 OID 0)
-- Dependencies: 352
-- Name: TABLE primaryordersearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.primaryordersearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.primaryordersearchview TO uatuser;


--
-- TOC entry 6036 (class 0 OID 0)
-- Dependencies: 353
-- Name: TABLE receivestockloadinsearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.receivestockloadinsearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.receivestockloadinsearchview TO uatuser;


--
-- TOC entry 6037 (class 0 OID 0)
-- Dependencies: 354
-- Name: TABLE secondaryattachmentmaps; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.secondaryattachmentmaps TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.secondaryattachmentmaps TO uatuser;


--
-- TOC entry 6038 (class 0 OID 0)
-- Dependencies: 355
-- Name: SEQUENCE secondaryattachmentmaps_secondary_attachment_iid_seq; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT USAGE ON SEQUENCE inventory.secondaryattachmentmaps_secondary_attachment_iid_seq TO testuser;
GRANT USAGE ON SEQUENCE inventory.secondaryattachmentmaps_secondary_attachment_iid_seq TO uatuser;


--
-- TOC entry 6039 (class 0 OID 0)
-- Dependencies: 357
-- Name: TABLE secondaryorder; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.secondaryorder TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.secondaryorder TO uatuser;


--
-- TOC entry 6040 (class 0 OID 0)
-- Dependencies: 358
-- Name: TABLE secondaryorderdetails; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.secondaryorderdetails TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.secondaryorderdetails TO uatuser;


--
-- TOC entry 6041 (class 0 OID 0)
-- Dependencies: 359
-- Name: TABLE secondaryorderssearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.secondaryorderssearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.secondaryorderssearchview TO uatuser;


--
-- TOC entry 6042 (class 0 OID 0)
-- Dependencies: 360
-- Name: TABLE secondaryordersview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.secondaryordersview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.secondaryordersview TO uatuser;


--
-- TOC entry 6043 (class 0 OID 0)
-- Dependencies: 361
-- Name: TABLE servicecategories; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.servicecategories TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.servicecategories TO uatuser;


--
-- TOC entry 6044 (class 0 OID 0)
-- Dependencies: 362
-- Name: TABLE serviceitems; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.serviceitems TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.serviceitems TO uatuser;


--
-- TOC entry 6045 (class 0 OID 0)
-- Dependencies: 363
-- Name: TABLE settings; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.settings TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.settings TO uatuser;


--
-- TOC entry 6046 (class 0 OID 0)
-- Dependencies: 364
-- Name: TABLE storesearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.storesearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.storesearchview TO uatuser;


--
-- TOC entry 6047 (class 0 OID 0)
-- Dependencies: 365
-- Name: TABLE tripplannigs; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.tripplannigs TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.tripplannigs TO uatuser;


--
-- TOC entry 6048 (class 0 OID 0)
-- Dependencies: 366
-- Name: TABLE tripplanningsearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.tripplanningsearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.tripplanningsearchview TO uatuser;


--
-- TOC entry 6050 (class 0 OID 0)
-- Dependencies: 367
-- Name: SEQUENCE vehicles_vehicleiid_seq; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT USAGE ON SEQUENCE inventory.vehicles_vehicleiid_seq TO testuser;
GRANT USAGE ON SEQUENCE inventory.vehicles_vehicleiid_seq TO uatuser;


--
-- TOC entry 6051 (class 0 OID 0)
-- Dependencies: 368
-- Name: TABLE vehiclesearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.vehiclesearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.vehiclesearchview TO uatuser;


--
-- TOC entry 6052 (class 0 OID 0)
-- Dependencies: 369
-- Name: SEQUENCE warehouseattachmentmaps_warehouse_attachment_iid_seq; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT USAGE ON SEQUENCE inventory.warehouseattachmentmaps_warehouse_attachment_iid_seq TO testuser;
GRANT USAGE ON SEQUENCE inventory.warehouseattachmentmaps_warehouse_attachment_iid_seq TO uatuser;


--
-- TOC entry 6053 (class 0 OID 0)
-- Dependencies: 370
-- Name: TABLE warehouseorderdetail_reference_maps; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseorderdetail_reference_maps TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseorderdetail_reference_maps TO uatuser;


--
-- TOC entry 6054 (class 0 OID 0)
-- Dependencies: 371
-- Name: TABLE warehouseorderdetails; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseorderdetails TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseorderdetails TO uatuser;


--
-- TOC entry 6055 (class 0 OID 0)
-- Dependencies: 372
-- Name: SEQUENCE warehouseorderdetails_wh_order_detail_id_seq; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT USAGE ON SEQUENCE inventory.warehouseorderdetails_wh_order_detail_id_seq TO testuser;
GRANT USAGE ON SEQUENCE inventory.warehouseorderdetails_wh_order_detail_id_seq TO uatuser;


--
-- TOC entry 6056 (class 0 OID 0)
-- Dependencies: 373
-- Name: TABLE warehouseorderdetailssearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseorderdetailssearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseorderdetailssearchview TO uatuser;


--
-- TOC entry 6057 (class 0 OID 0)
-- Dependencies: 374
-- Name: TABLE warehouseordermaps; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseordermaps TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseordermaps TO uatuser;


--
-- TOC entry 6058 (class 0 OID 0)
-- Dependencies: 375
-- Name: SEQUENCE warehouseordermaps_wh_order_map_id_seq; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT USAGE ON SEQUENCE inventory.warehouseordermaps_wh_order_map_id_seq TO testuser;
GRANT USAGE ON SEQUENCE inventory.warehouseordermaps_wh_order_map_id_seq TO uatuser;


--
-- TOC entry 6059 (class 0 OID 0)
-- Dependencies: 376
-- Name: TABLE warehouseordersbackup; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseordersbackup TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseordersbackup TO uatuser;


--
-- TOC entry 6060 (class 0 OID 0)
-- Dependencies: 377
-- Name: TABLE warehouseordersearch; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseordersearch TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseordersearch TO uatuser;


--
-- TOC entry 6061 (class 0 OID 0)
-- Dependencies: 378
-- Name: TABLE warehouseorderstorewisesummary; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseorderstorewisesummary TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseorderstorewisesummary TO uatuser;


--
-- TOC entry 6062 (class 0 OID 0)
-- Dependencies: 379
-- Name: TABLE warehouseordersummary; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseordersummary TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseordersummary TO uatuser;


--
-- TOC entry 6063 (class 0 OID 0)
-- Dependencies: 380
-- Name: TABLE warehouseorderwarehousewisesummary; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseorderwarehousewisesummary TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehouseorderwarehousewisesummary TO uatuser;


--
-- TOC entry 6064 (class 0 OID 0)
-- Dependencies: 381
-- Name: TABLE warehousesearchview; Type: ACL; Schema: inventory; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehousesearchview TO testuser;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE inventory.warehousesearchview TO uatuser;


--
-- TOC entry 2977 (class 826 OID 121376)
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: inventory; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA inventory GRANT USAGE ON SEQUENCES TO testuser;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA inventory GRANT ALL ON SEQUENCES TO uatuser;


--
-- TOC entry 2986 (class 826 OID 121377)
-- Name: DEFAULT PRIVILEGES FOR FUNCTIONS; Type: DEFAULT ACL; Schema: inventory; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA inventory GRANT ALL ON FUNCTIONS TO testuser;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA inventory GRANT ALL ON FUNCTIONS TO uatuser;


--
-- TOC entry 2968 (class 826 OID 121378)
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: inventory; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA inventory GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO testuser;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA inventory GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO uatuser;


-- Completed on 2025-10-31 12:32:31

--
-- PostgreSQL database dump complete
--

