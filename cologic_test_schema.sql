--
-- PostgreSQL database dump
--

-- Dumped from database version 17.5
-- Dumped by pg_dump version 17.5

-- Started on 2025-11-11 12:14:33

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
-- TOC entry 5 (class 2615 OID 28393)
-- Name: admin; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA admin;


ALTER SCHEMA admin OWNER TO postgres;

--
-- TOC entry 6 (class 2615 OID 28394)
-- Name: ai; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA ai;


ALTER SCHEMA ai OWNER TO postgres;

--
-- TOC entry 7 (class 2615 OID 28395)
-- Name: catalog; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA catalog;


ALTER SCHEMA catalog OWNER TO postgres;

--
-- TOC entry 14 (class 2615 OID 28396)
-- Name: cms; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA cms;


ALTER SCHEMA cms OWNER TO postgres;

--
-- TOC entry 8 (class 2615 OID 28397)
-- Name: contents; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA contents;


ALTER SCHEMA contents OWNER TO postgres;

--
-- TOC entry 9 (class 2615 OID 28398)
-- Name: hr; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA hr;


ALTER SCHEMA hr OWNER TO postgres;

--
-- TOC entry 10 (class 2615 OID 28399)
-- Name: inventory; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA inventory;


ALTER SCHEMA inventory OWNER TO postgres;

--
-- TOC entry 11 (class 2615 OID 28400)
-- Name: mutual; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA mutual;


ALTER SCHEMA mutual OWNER TO postgres;

--
-- TOC entry 12 (class 2615 OID 2200)
-- Name: public; Type: SCHEMA; Schema: -; Owner: postgres
--

-- *not* creating schema, since initdb creates it


ALTER SCHEMA public OWNER TO postgres;

--
-- TOC entry 13 (class 2615 OID 28401)
-- Name: setting; Type: SCHEMA; Schema: -; Owner: postgres
--

CREATE SCHEMA setting;


ALTER SCHEMA setting OWNER TO postgres;

--
-- TOC entry 522 (class 1255 OID 28402)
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

--
-- TOC entry 523 (class 1255 OID 28403)
-- Name: fix_product_inventory(integer); Type: FUNCTION; Schema: public; Owner: postgres
--

CREATE FUNCTION public.fix_product_inventory(product_id_to_fix integer) RETURNS void
    LANGUAGE plpgsql
    AS $$
DECLARE
    correction_journal_id INTEGER;
    correction_amount INTEGER;
    current_stock INTEGER;
    rec RECORD;
    prev_journal_no INTEGER;
BEGIN
    -- Find the first journal entry with NULL batch for this product
    SELECT journal_no INTO correction_journal_id
    FROM inventory.inventoryjournal
    WHERE product_id = product_id_to_fix
      AND batch_code IS NULL
      AND movement_type = 'Receive Stock LoadIn'
    ORDER BY date_time, journal_no
    LIMIT 1;
    
    -- Exit if no NULL batch records found for this product
    IF correction_journal_id IS NULL THEN
        RAISE NOTICE 'No NULL batch records found for product_id %', product_id_to_fix;
        RETURN;
    END IF;
    
    -- Get the correction amount (inward_quantity from the problem record)
    SELECT inward_quantity INTO correction_amount
    FROM inventory.inventoryjournal
    WHERE journal_no = correction_journal_id;
    
    -- Get the journal_no of the record just before the problem record
    SELECT MAX(journal_no) INTO prev_journal_no
    FROM inventory.inventoryjournal 
    WHERE journal_no < correction_journal_id 
      AND product_id = product_id_to_fix;
    
    -- Get the correct stock value before the problem record
    IF prev_journal_no IS NOT NULL THEN
        SELECT updated_stock INTO current_stock
        FROM inventory.inventoryjournal
        WHERE journal_no = prev_journal_no;
    ELSE
        -- If no previous record, we'll need to handle this case
        RAISE NOTICE 'No previous record found for product_id %, starting from journal_no %', 
                     product_id_to_fix, correction_journal_id;
        SELECT updated_stock - inward_quantity INTO current_stock
        FROM inventory.inventoryjournal
        WHERE journal_no = correction_journal_id;
    END IF;
    
    RAISE NOTICE 'Correcting product_id % starting from journal_no % with base stock %', 
                 product_id_to_fix, correction_journal_id, current_stock;
    
    -- Update all subsequent records with correct calculations
    FOR rec IN (
        SELECT journal_no 
        FROM inventory.inventoryjournal
        WHERE product_id = product_id_to_fix
          AND journal_no >= correction_journal_id
        ORDER BY date_time, journal_no
    ) LOOP
        -- Calculate proper stock for each record
        SELECT 
            current_stock - COALESCE(outward_quantity, 0) + COALESCE(inward_quantity, 0)
        INTO current_stock
        FROM inventory.inventoryjournal
        WHERE journal_no = rec.journal_no;
        
        -- Update the record
        UPDATE inventory.inventoryjournal
        SET updated_stock = current_stock,
            batch_code = COALESCE(batch_code, '0') -- Fix NULL batch codes
        WHERE journal_no = rec.journal_no;
        
        RAISE NOTICE 'Updated journal_no % to stock %', rec.journal_no, current_stock;
    END LOOP;
    
    RAISE NOTICE 'Completed correction for product_id %', product_id_to_fix;
END;
$$;


ALTER FUNCTION public.fix_product_inventory(product_id_to_fix integer) OWNER TO postgres;

--
-- TOC entry 535 (class 1255 OID 28404)
-- Name: GenerateViewAndFilters(text, text, integer, text); Type: PROCEDURE; Schema: setting; Owner: postgres
--

CREATE PROCEDURE setting."GenerateViewAndFilters"(IN schema_name text, IN view_or_table_name text, IN view_id integer DEFAULT NULL::integer, IN view_name text DEFAULT NULL::text)
    LANGUAGE plpgsql
    AS $$
DECLARE
    view_column_id INTEGER;
    filter_column_id INTEGER;
    dynamic_sql TEXT;
BEGIN
    -- Step 1: Get max ViewColumnID and calculate the next starting point
    SELECT COALESCE(MAX("ViewColumnID"), 0) INTO view_column_id
    FROM "setting"."ViewColumns";
    
    view_column_id := CEIL(view_column_id / 100.0) * 100;

    -- Step 2: Get max FilterColumnID and calculate the next starting point
    SELECT COALESCE(MAX("FilterColumnID"), 0) INTO filter_column_id
    FROM "setting"."FilterColumns";

    filter_column_id := CEIL(filter_column_id / 100.0) * 100;

    -- Step 3: Insert into Views
    dynamic_sql := format(
	    'INSERT INTO setting."Views" ("ViewID", "ViewTypeID", "ViewName", "ViewFullPath", 
	    "IsMultiLine", "IsRowCategory", "PhysicalSchemaName", "HasChild", "IsRowClickForMultiSelect",
	    "ChildViewID", "ChildFilterField", "ControllerName", "IsMasterDetail", "IsEditable",
	    "IsGenericCRUDSave", "IsReloadSummarySmartViewAlways", "JsControllerName", "ViewDescription",
	    "ViewTitle", "IsDeletable", "LayoutId", "SystemFilter")
	    VALUES (%s, 1, %L, %L, TRUE, TRUE, %L, FALSE, NULL, NULL, NULL, NULL, NULL, TRUE, TRUE, NULL, NULL, NULL, NULL, NULL, NULL, NULL)',
	    view_id, view_name, view_name, schema_name || '.' || view_or_table_name
	);


    EXECUTE dynamic_sql;

    -- Insert summary view
    dynamic_sql := format(
        'INSERT INTO "setting"."Views" ("ViewID", "ViewTypeID", "ViewName", "ViewFullPath", 
        "IsMultiLine", "IsRowCategory", "PhysicalSchemaName", "HasChild", "IsRowClickForMultiSelect",
        "ChildViewID", "ChildFilterField", "ControllerName", "IsMasterDetail", "IsEditable",
        "IsGenericCRUDSave", "IsReloadSummarySmartViewAlways", "JsControllerName", "ViewDescription",
        "ViewTitle", "IsDeletable", "LayoutId", "SystemFilter")
        VALUES (%s, 2, %L, NULL, 0, 0, %L, 0, NULL, NULL, NULL, NULL, NULL, 1, 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL)',
        view_id + 1, view_name || ' Summary', REPLACE(schema_name || '.' || view_or_table_name, 'SearchView', 'SummarySearchView')
    );

    EXECUTE dynamic_sql;

    -- Step 4: Insert ViewColumns
    FOR dynamic_sql IN
        SELECT format(
            'INSERT INTO "setting"."ViewColumns" ("ViewColumnID", "ViewID", "ColumnName", 
            "DataType", "PhysicalColumnName", "IsDefault", "IsVisible", "IsSortable", 
            "IsQuickSearchable", "SortOrder", "IsExpression", "Expression", "FilterValue") 
            VALUES (%s, %s, %L, %L, %L, 1, %s, 1, NULL, %s, 0, NULL, NULL)',
            view_column_id + ROW_NUMBER() OVER (ORDER BY column_name) - 1,
            view_id,
            column_name,
            data_type,
            column_name,
            CASE WHEN column_name ILIKE '%ID%' THEN '0' ELSE '1' END,
            ROW_NUMBER() OVER (ORDER BY column_name)
        )
        FROM information_schema.columns
        WHERE table_schema = schema_name AND table_name = view_or_table_name
        ORDER BY 
            CASE 
                WHEN UPPER(column_name) LIKE '%IID%' THEN 1
                WHEN UPPER(column_name) LIKE '%ID%' THEN 2
                ELSE 3
            END, 
            column_name
    LOOP
        EXECUTE dynamic_sql;
    END LOOP;

    -- Remaining steps follow the same pattern.
END;
$$;


ALTER PROCEDURE setting."GenerateViewAndFilters"(IN schema_name text, IN view_or_table_name text, IN view_id integer, IN view_name text) OWNER TO postgres;

--
-- TOC entry 536 (class 1255 OID 28405)
-- Name: getviewcolumntitle(text); Type: FUNCTION; Schema: setting; Owner: postgres
--

CREATE FUNCTION setting.getviewcolumntitle(columnname text) RETURNS text
    LANGUAGE plpgsql
    AS $$
DECLARE
    Result TEXT := '';
    Index INT := 1;
    Char CHAR;
    CharWith2 TEXT;
    CharWith3 TEXT;
BEGIN
    -- Loop through each character of the column name
    WHILE Index <= LENGTH(ColumnName) LOOP
        Char := SUBSTRING(ColumnName FROM Index FOR 1);
        CharWith2 := SUBSTRING(ColumnName FROM Index FOR 2);
        CharWith3 := SUBSTRING(ColumnName FROM Index FOR 3);

        -- Check for special cases (ID and IID)
        IF UPPER(CharWith2) = 'ID' THEN
            Result := Result || ' ' || CharWith2;
            Index := Index + 2;
        ELSIF UPPER(CharWith3) = 'IID' THEN
            Result := Result || ' ' || CharWith3;
            Index := Index + 3;
        ELSE
            IF ASCII(Char) BETWEEN 65 AND 90 THEN -- Uppercase character check
                IF Index > 1 THEN
                    Result := Result || ' '; -- Add space before uppercase letter (except for the first character)
                    Result := Result || LOWER(Char);
                ELSE
                    Result := Result || UPPER(Char);
                END IF;
            ELSE
                Result := Result || LOWER(Char);
            END IF;
        END IF;

        Index := Index + 1;
    END LOOP;

    RETURN Result;
END;
$$;


ALTER FUNCTION setting.getviewcolumntitle(columnname text) OWNER TO postgres;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- TOC entry 226 (class 1259 OID 28406)
-- Name: ClaimLoginMaps; Type: TABLE; Schema: admin; Owner: postgres
--

CREATE TABLE admin."ClaimLoginMaps" (
    "ClaimLoginMapIID" bigint NOT NULL,
    "CompanyID" integer,
    "LoginID" bigint,
    "ClaimID" bigint,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE admin."ClaimLoginMaps" OWNER TO postgres;

--
-- TOC entry 227 (class 1259 OID 28409)
-- Name: ClaimLoginMaps_ClaimLoginMapIID_seq; Type: SEQUENCE; Schema: admin; Owner: postgres
--

CREATE SEQUENCE admin."ClaimLoginMaps_ClaimLoginMapIID_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE admin."ClaimLoginMaps_ClaimLoginMapIID_seq" OWNER TO postgres;

--
-- TOC entry 6683 (class 0 OID 0)
-- Dependencies: 227
-- Name: ClaimLoginMaps_ClaimLoginMapIID_seq; Type: SEQUENCE OWNED BY; Schema: admin; Owner: postgres
--

ALTER SEQUENCE admin."ClaimLoginMaps_ClaimLoginMapIID_seq" OWNED BY admin."ClaimLoginMaps"."ClaimLoginMapIID";


--
-- TOC entry 228 (class 1259 OID 28410)
-- Name: ClaimSetClaimMaps; Type: TABLE; Schema: admin; Owner: postgres
--

CREATE TABLE admin."ClaimSetClaimMaps" (
    "ClaimSetClaimMapIID" bigint NOT NULL,
    "ClaimSetID" bigint,
    "ClaimID" bigint,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE admin."ClaimSetClaimMaps" OWNER TO postgres;

--
-- TOC entry 229 (class 1259 OID 28413)
-- Name: ClaimSetClaimMaps_ClaimSetClaimMapIID_seq; Type: SEQUENCE; Schema: admin; Owner: postgres
--

ALTER TABLE admin."ClaimSetClaimMaps" ALTER COLUMN "ClaimSetClaimMapIID" ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME admin."ClaimSetClaimMaps_ClaimSetClaimMapIID_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 230 (class 1259 OID 28414)
-- Name: ClaimSetClaimSetMaps; Type: TABLE; Schema: admin; Owner: postgres
--

CREATE TABLE admin."ClaimSetClaimSetMaps" (
    "ClaimSetClaimSetMapIID" bigint NOT NULL,
    "ClaimSetID" bigint,
    "LinkedClaimSetID" bigint,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE admin."ClaimSetClaimSetMaps" OWNER TO postgres;

--
-- TOC entry 231 (class 1259 OID 28417)
-- Name: ClaimSetLoginMaps_ClaimSetLoginMapIID_seq; Type: SEQUENCE; Schema: admin; Owner: postgres
--

CREATE SEQUENCE admin."ClaimSetLoginMaps_ClaimSetLoginMapIID_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE admin."ClaimSetLoginMaps_ClaimSetLoginMapIID_seq" OWNER TO postgres;

--
-- TOC entry 232 (class 1259 OID 28418)
-- Name: ClaimSetLoginMaps; Type: TABLE; Schema: admin; Owner: postgres
--

CREATE TABLE admin."ClaimSetLoginMaps" (
    "ClaimSetLoginMapIID" bigint DEFAULT nextval('admin."ClaimSetLoginMaps_ClaimSetLoginMapIID_seq"'::regclass) NOT NULL,
    "CompanyID" integer,
    "LoginID" bigint,
    "ClaimSetID" bigint,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE admin."ClaimSetLoginMaps" OWNER TO postgres;

--
-- TOC entry 233 (class 1259 OID 28422)
-- Name: ClaimSets; Type: TABLE; Schema: admin; Owner: postgres
--

CREATE TABLE admin."ClaimSets" (
    "ClaimSetIID" bigint NOT NULL,
    "ClaimSetName" character varying(50),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "CompanyID" integer
);


ALTER TABLE admin."ClaimSets" OWNER TO postgres;

--
-- TOC entry 234 (class 1259 OID 28425)
-- Name: ClaimTypes; Type: TABLE; Schema: admin; Owner: postgres
--

CREATE TABLE admin."ClaimTypes" (
    "ClaimTypeID" integer NOT NULL,
    "ClaimTypeName" character varying(50)
);


ALTER TABLE admin."ClaimTypes" OWNER TO postgres;

--
-- TOC entry 235 (class 1259 OID 28428)
-- Name: Claims; Type: TABLE; Schema: admin; Owner: postgres
--

CREATE TABLE admin."Claims" (
    "ClaimIID" bigint NOT NULL,
    "ClaimName" character varying(500),
    "ResourceName" character varying(50),
    "ClaimTypeID" integer,
    "Rights" character varying(50),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "CompanyID" integer
);


ALTER TABLE admin."Claims" OWNER TO postgres;

--
-- TOC entry 236 (class 1259 OID 28433)
-- Name: Claims_ClaimIID_seq; Type: SEQUENCE; Schema: admin; Owner: postgres
--

ALTER TABLE admin."Claims" ALTER COLUMN "ClaimIID" ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME admin."Claims_ClaimIID_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 237 (class 1259 OID 28434)
-- Name: LoginImageMaps; Type: TABLE; Schema: admin; Owner: postgres
--

CREATE TABLE admin."LoginImageMaps" (
    "LoginImageMapIID" bigint NOT NULL,
    "LoginID" bigint,
    "ContentImageID" bigint,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE admin."LoginImageMaps" OWNER TO postgres;

--
-- TOC entry 238 (class 1259 OID 28437)
-- Name: LoginRoleMaps; Type: TABLE; Schema: admin; Owner: postgres
--

CREATE TABLE admin."LoginRoleMaps" (
    "LoginRoleMapIID" bigint NOT NULL,
    "LoginID" bigint,
    "RoleID" integer,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE admin."LoginRoleMaps" OWNER TO postgres;

--
-- TOC entry 239 (class 1259 OID 28440)
-- Name: LoginRoleMaps_LoginRoleMapIID_seq; Type: SEQUENCE; Schema: admin; Owner: postgres
--

CREATE SEQUENCE admin."LoginRoleMaps_LoginRoleMapIID_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE admin."LoginRoleMaps_LoginRoleMapIID_seq" OWNER TO postgres;

--
-- TOC entry 6684 (class 0 OID 0)
-- Dependencies: 239
-- Name: LoginRoleMaps_LoginRoleMapIID_seq; Type: SEQUENCE OWNED BY; Schema: admin; Owner: postgres
--

ALTER SEQUENCE admin."LoginRoleMaps_LoginRoleMapIID_seq" OWNED BY admin."LoginRoleMaps"."LoginRoleMapIID";


--
-- TOC entry 240 (class 1259 OID 28441)
-- Name: Logins_LoginIID_seq; Type: SEQUENCE; Schema: admin; Owner: postgres
--

CREATE SEQUENCE admin."Logins_LoginIID_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE admin."Logins_LoginIID_seq" OWNER TO postgres;

--
-- TOC entry 241 (class 1259 OID 28442)
-- Name: Logins; Type: TABLE; Schema: admin; Owner: postgres
--

CREATE TABLE admin."Logins" (
    "LoginIID" bigint DEFAULT nextval('admin."Logins_LoginIID_seq"'::regclass) NOT NULL,
    "LoginUserID" character varying(100),
    "LoginEmailID" character varying(100),
    "UserName" character varying(200),
    "ProfileFile" character varying(1000),
    "CustomerID" bigint,
    "SupplierID" bigint,
    "EmployeeID" bigint,
    "PasswordHint" character varying(50),
    "PasswordSalt" character varying(128),
    "Password" character varying(128),
    "StatusID" smallint,
    "RegisteredCountryID" integer,
    "RegisteredIP" character varying(20),
    "RegisteredIPCountry" character varying(20),
    "LastLoginDate" timestamp without time zone,
    "RequirePasswordReset" boolean,
    "SiteID" integer,
    "LastOTP" character varying(50),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "ExternalReference" character varying(100),
    "EnableForceLogout" boolean,
    "IsForceLogout" boolean,
    "OTPSentDateTime" timestamp without time zone,
    "EnableDeviceAccess" boolean,
    "TenenatID" bigint
);


ALTER TABLE admin."Logins" OWNER TO postgres;

--
-- TOC entry 242 (class 1259 OID 28448)
-- Name: PermissionCultureDatas; Type: TABLE; Schema: admin; Owner: postgres
--

CREATE TABLE admin."PermissionCultureDatas" (
    "PermissionID" integer NOT NULL,
    "CultureID" smallint NOT NULL,
    "PermissionName" character varying(50),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE admin."PermissionCultureDatas" OWNER TO postgres;

--
-- TOC entry 243 (class 1259 OID 28451)
-- Name: Permissions; Type: TABLE; Schema: admin; Owner: postgres
--

CREATE TABLE admin."Permissions" (
    "PermissionID" integer NOT NULL,
    "PermissionName" character varying(50)
);


ALTER TABLE admin."Permissions" OWNER TO postgres;

--
-- TOC entry 244 (class 1259 OID 28454)
-- Name: RoleCultureDatas; Type: TABLE; Schema: admin; Owner: postgres
--

CREATE TABLE admin."RoleCultureDatas" (
    "RoleID" integer NOT NULL,
    "CultureID" smallint NOT NULL,
    "RoleName" character varying(50),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE admin."RoleCultureDatas" OWNER TO postgres;

--
-- TOC entry 245 (class 1259 OID 28457)
-- Name: RolePermissionMaps; Type: TABLE; Schema: admin; Owner: postgres
--

CREATE TABLE admin."RolePermissionMaps" (
    "RolePermissionMapIID" bigint NOT NULL,
    "RoleID" integer,
    "PermissionID" integer,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE admin."RolePermissionMaps" OWNER TO postgres;

--
-- TOC entry 246 (class 1259 OID 28460)
-- Name: Roles; Type: TABLE; Schema: admin; Owner: postgres
--

CREATE TABLE admin."Roles" (
    "RoleID" integer NOT NULL,
    "RoleName" character varying(50)
);


ALTER TABLE admin."Roles" OWNER TO postgres;

--
-- TOC entry 247 (class 1259 OID 28463)
-- Name: claimsearchview; Type: VIEW; Schema: admin; Owner: postgres
--

CREATE VIEW admin.claimsearchview AS
 SELECT c."ClaimIID" AS claimiid,
    c."ClaimName" AS claimname,
    c."ResourceName" AS resourcename,
    ct."ClaimTypeName" AS claimtypename,
    c."CompanyID" AS companyid,
    c."CreatedBy" AS createdby,
    c."CreatedDate" AS createddate,
    c."UpdatedBy" AS updatedby,
    c."UpdatedDate" AS updateddate,
    createdby."LoginEmailID" AS createdusername,
    updatedby."LoginEmailID" AS updatedusername
   FROM (((admin."Claims" c
     JOIN admin."ClaimTypes" ct ON ((c."ClaimTypeID" = ct."ClaimTypeID")))
     LEFT JOIN admin."Logins" createdby ON ((createdby."LoginIID" = c."CreatedBy")))
     LEFT JOIN admin."Logins" updatedby ON ((updatedby."LoginIID" = c."UpdatedBy")));


ALTER VIEW admin.claimsearchview OWNER TO postgres;

--
-- TOC entry 248 (class 1259 OID 28468)
-- Name: claimsetsearchview; Type: VIEW; Schema: admin; Owner: postgres
--

CREATE VIEW admin.claimsetsearchview AS
 SELECT s."ClaimSetIID" AS claimsetiid,
    s."ClaimSetName" AS claimsetname,
    COALESCE(claimsetmap."Nos", (0)::bigint) AS noofclaimsets,
    COALESCE(claimmap."Nos", (0)::bigint) AS noofclaims,
    s."CompanyID" AS companyid,
    s."CreatedBy" AS createdby,
    s."CreatedDate" AS createddate,
    s."UpdatedBy" AS updatedby,
    s."UpdatedDate" AS updateddate,
    createdby."LoginEmailID" AS createdusername,
    updatedby."LoginEmailID" AS updatedusername
   FROM ((((admin."ClaimSets" s
     LEFT JOIN ( SELECT "ClaimSetClaimSetMaps"."ClaimSetID",
            count(*) AS "Nos"
           FROM admin."ClaimSetClaimSetMaps"
          GROUP BY "ClaimSetClaimSetMaps"."ClaimSetID") claimsetmap ON ((claimsetmap."ClaimSetID" = s."ClaimSetIID")))
     LEFT JOIN ( SELECT "ClaimSetClaimMaps"."ClaimSetID",
            count(*) AS "Nos"
           FROM admin."ClaimSetClaimMaps"
          GROUP BY "ClaimSetClaimMaps"."ClaimSetID") claimmap ON ((claimmap."ClaimSetID" = s."ClaimSetIID")))
     LEFT JOIN admin."Logins" createdby ON ((createdby."LoginIID" = s."CreatedBy")))
     LEFT JOIN admin."Logins" updatedby ON ((updatedby."LoginIID" = s."UpdatedBy")));


ALTER VIEW admin.claimsetsearchview OWNER TO postgres;

--
-- TOC entry 249 (class 1259 OID 28473)
-- Name: employees; Type: TABLE; Schema: hr; Owner: postgres
--

CREATE TABLE hr.employees (
    employeeiid bigint NOT NULL,
    employeealias character varying(50),
    employeename character varying(100),
    employeeroleid integer,
    designationid integer,
    branchid bigint,
    employeephoto character varying(500),
    workemail character varying(50),
    workphone character varying(20),
    workmobileno character varying(20),
    dateofjoining timestamp without time zone,
    dateofbirth timestamp without time zone,
    age integer,
    jobtypeid integer,
    genderid smallint,
    departmentid bigint,
    maritalstatusid integer,
    reportingemployeeid bigint,
    loginid bigint,
    createdby bigint,
    updatedby bigint,
    createddate timestamp without time zone,
    updateddate timestamp without time zone,
    timestamps bytea,
    companyid integer,
    personalmobileno character varying(20),
    civilidnumber character varying(20),
    civilidvalidity timestamp without time zone,
    sponsordetails character varying(50),
    salarymethodid integer,
    employeebankid bigint,
    aliasid integer,
    passportstatus integer,
    address character varying(250),
    residencycompanyid integer,
    status integer,
    vehicleid character varying(255)
);


ALTER TABLE hr.employees OWNER TO postgres;

--
-- TOC entry 250 (class 1259 OID 28478)
-- Name: Customers; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Customers" (
    "CustomerIID" bigint NOT NULL,
    "LoginID" bigint,
    "TitleID" bigint,
    "GroupID" bigint,
    "FirstName" character varying(255),
    "MiddleName" character varying(255),
    "LastName" character varying(255),
    "IsOfflineCustomer" boolean,
    "IsDifferentBillingAddress" boolean,
    "IsTermsAndConditions" boolean,
    "IsSubscribeForNewsLetter" boolean,
    "StatusID" smallint,
    "CivilIDNumber" character varying(100),
    "PassportIssueCountryID" bigint,
    "CustomerCR" character varying(50),
    "CRExpiryDate" date,
    "PassportNumber" character varying(100),
    "ParentCustomerID" bigint,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "HowKnowOptionID" bigint,
    "HowKnowText" character varying(200),
    "CountryID" bigint,
    "Telephone" character varying(20),
    "ProductManagerID" bigint,
    "IsMigrated" boolean,
    "CompanyID" integer,
    "CustomerCode" character varying(50),
    "CustomerEmail" character varying(200),
    "ShareHolderID" character varying(50),
    "CustomerAddress" character varying(1000),
    "AddressLatitude" character varying(100),
    "AddressLongitude" character varying(100),
    "GenderID" smallint,
    "DefaultBranchID" bigint,
    "IsVerified" boolean,
    "CompanyName" character varying(500),
    "Website" character varying(500),
    "AppID" character varying(50),
    "LoyaltyGroupID" bigint,
    "DesignationID" integer,
    "Landmark" character varying(1000),
    "DateOfBirth" timestamp without time zone,
    "DealerName" character varying(100),
    "PostalCode" character varying(100),
    "NationalityID" integer,
    "OtherCountry" character varying(100)
);


ALTER TABLE mutual."Customers" OWNER TO postgres;

--
-- TOC entry 251 (class 1259 OID 28483)
-- Name: loginsearchview; Type: VIEW; Schema: admin; Owner: postgres
--

CREATE VIEW admin.loginsearchview AS
 SELECT l."LoginIID" AS loginiid,
    l."LoginUserID" AS loginuserid,
    l."LoginEmailID" AS loginemailid,
    l."LastOTP" AS lastotp,
    emp.employeealias AS "EmployeeAlias",
    cus."Telephone",
    l."CreatedBy",
    l."CreatedDate",
    l."UpdatedBy",
    l."UpdatedDate",
    createdby."LoginEmailID" AS "CreatedUserName",
    updatedby."LoginEmailID" AS "UpdatedUserName",
    ( SELECT string_agg((r."RoleName")::text, ', '::text) AS string_agg
           FROM (admin."Roles" r
             LEFT JOIN admin."LoginRoleMaps" lrm ON ((r."RoleID" = lrm."RoleID")))
          WHERE (l."LoginIID" = lrm."LoginID")) AS rolename
   FROM ((((admin."Logins" l
     LEFT JOIN mutual."Customers" cus ON ((l."LoginIID" = cus."LoginID")))
     LEFT JOIN hr.employees emp ON ((l."LoginIID" = emp.loginid)))
     LEFT JOIN admin."Logins" createdby ON ((createdby."LoginIID" = l."CreatedBy")))
     LEFT JOIN admin."Logins" updatedby ON ((updatedby."LoginIID" = l."UpdatedBy")));


ALTER VIEW admin.loginsearchview OWNER TO postgres;

--
-- TOC entry 252 (class 1259 OID 28488)
-- Name: ai_prompt; Type: TABLE; Schema: ai; Owner: postgres
--

CREATE TABLE ai.ai_prompt (
    prompt_id bigint NOT NULL,
    prompt text NOT NULL
);


ALTER TABLE ai.ai_prompt OWNER TO postgres;

--
-- TOC entry 253 (class 1259 OID 28493)
-- Name: Brands; Type: TABLE; Schema: catalog; Owner: postgres
--

CREATE TABLE catalog."Brands" (
    "BrandIID" bigint NOT NULL,
    "BrandCode" character varying(50),
    "BrandName" character varying(50),
    "Descirption" character varying(1000),
    "LogoFile" character varying(300),
    "IsIncludeHomePage" bigint,
    "StatusID" smallint,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "SEOMetadataID" bigint,
    "SortOrder" integer
);


ALTER TABLE catalog."Brands" OWNER TO postgres;

--
-- TOC entry 254 (class 1259 OID 28498)
-- Name: ProductSKUMaps; Type: TABLE; Schema: catalog; Owner: postgres
--

CREATE TABLE catalog."ProductSKUMaps" (
    "ProductSKUMapIID" bigint NOT NULL,
    "ProductID" bigint,
    "Sequence" integer,
    "ProductSKUCode" character varying(150),
    "PartNo" character varying(50),
    "BarCode" character varying(50),
    "ProductPrice" numeric(18,3),
    "VariantsMap" character varying(200),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "IsHiddenFromList" boolean,
    "HideSKU" boolean,
    "SKUName" character varying(1000),
    "StatusID" smallint,
    "SeoMetadataID" bigint,
    "ProductSKUMapIIDTEXT" character varying(20),
    "CompanyID" integer,
    "ExternalCode" character varying(50),
    "ProductNos" numeric(10,3),
    "WarningMessage" character varying,
    "TooltipMessage" character varying,
    "IsOutOfStock" boolean,
    "IsBulk" boolean,
    "ProductOptionGroupID" integer,
    "ProductNosText" character varying(50),
    "RelevenceSortName" character varying(1000),
    "CountryOfOrigin" integer,
    "ProductSpecification" character varying,
    "HsCode" character varying(100),
    "ProductNumber" character varying(100),
    "IsDisplayPrice" boolean,
    "ProductWeight" numeric(16,3)
);


ALTER TABLE catalog."ProductSKUMaps" OWNER TO postgres;

--
-- TOC entry 255 (class 1259 OID 28503)
-- Name: Products; Type: TABLE; Schema: catalog; Owner: postgres
--

CREATE TABLE catalog."Products" (
    "ProductIID" bigint NOT NULL,
    "ProductCode" character varying(150) NOT NULL,
    "ProductTypeID" bigint,
    "ProductFamilyID" bigint,
    "BrandID" bigint,
    "ProductName" character varying(1000),
    "ProductDescription" character varying,
    "StatusID" smallint,
    "SeoMetadataIID" bigint,
    "Weight" numeric(18,3),
    "ManufactureID" bigint,
    "ManufactureCountryID" bigint,
    "UnitGroupID" bigint,
    "UnitID" bigint,
    "IsMultipleSKUEnabled" boolean,
    "IsOnline" boolean,
    "CreatedBy" integer,
    "UpdateBy" integer,
    "Created" timestamp without time zone,
    "Updated" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "ProductOwnderID" bigint,
    "TaxTemplateID" integer,
    "IsWeighingProduct" boolean,
    "BaseUnitID" bigint,
    "ProductSpecification" character varying,
    "ProductWeight" numeric(16,3)
);


ALTER TABLE catalog."Products" OWNER TO postgres;

--
-- TOC entry 256 (class 1259 OID 28508)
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
-- TOC entry 257 (class 1259 OID 28515)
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
-- TOC entry 258 (class 1259 OID 28520)
-- Name: productsearchview; Type: VIEW; Schema: catalog; Owner: postgres
--

CREATE VIEW catalog.productsearchview AS
 SELECT i.product_id AS productiid,
    i.sku_id AS productcode,
    NULL::text AS producttypeid,
    NULL::text AS productfamilyid,
    i.brand_id AS brandid,
    b.brand_name AS brandname,
    i.product_name AS productname,
    i.product_category AS productdescription,
    NULL::text AS statusid,
    NULL::text AS seometadataiid,
    NULL::text AS weight,
    NULL::text AS manufactureid,
    NULL::text AS manufacturecountryid,
    NULL::text AS unitgroupid,
    NULL::text AS unitid,
    NULL::text AS ismultipleskuenabled,
    NULL::text AS isonline,
    NULL::text AS createdby,
    NULL::text AS updateby,
    NULL::text AS created,
    NULL::text AS updated,
    NULL::text AS timestamps,
    NULL::text AS productownerid,
    NULL::text AS taxtemplateid,
    NULL::text AS isweighingproduct,
    NULL::text AS baseunitid,
    NULL::text AS productspecification,
    NULL::text AS productweight,
    i.gst_percentage,
    i.brand_master_link,
    i.mrp,
    i.sku_name,
    i.hsn_code
   FROM (inventory.products i
     LEFT JOIN inventory.brands b ON ((i.brand_id = b.brand_id)));


ALTER VIEW catalog.productsearchview OWNER TO postgres;

--
-- TOC entry 259 (class 1259 OID 28525)
-- Name: BannerBranchMaps; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."BannerBranchMaps" (
    "BannerBranchMapIID" bigint NOT NULL,
    "BannerID" bigint,
    "BranchID" bigint
);


ALTER TABLE cms."BannerBranchMaps" OWNER TO postgres;

--
-- TOC entry 260 (class 1259 OID 28528)
-- Name: BannerStatuses; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."BannerStatuses" (
    "BannerStatusID" integer NOT NULL,
    "BannerStatusName" character varying(100)
);


ALTER TABLE cms."BannerStatuses" OWNER TO postgres;

--
-- TOC entry 261 (class 1259 OID 28531)
-- Name: BannerTypes; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."BannerTypes" (
    "BannerTypeID" integer NOT NULL,
    "BannerTypeName" character varying(100)
);


ALTER TABLE cms."BannerTypes" OWNER TO postgres;

--
-- TOC entry 262 (class 1259 OID 28534)
-- Name: Banners; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."Banners" (
    "BannerIID" bigint NOT NULL,
    "BannerName" character varying(100),
    "BannerFile" character varying(255),
    "BannerTypeID" integer,
    "ReferenceID" character varying(50),
    "Frequency" smallint,
    "Link" character varying(255),
    "Target" character varying(10),
    "StatusID" integer,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "ActionLinkTypeID" integer,
    "BannerActionLinkParameters" character varying(300),
    "SerialNo" bigint,
    "CompanyID" integer,
    "TagValues" character varying(200),
    "SearchText" character varying(100),
    "CategoryId" bigint,
    "BrandId" bigint,
    "TagID" bigint,
    "PriceListID" bigint
);


ALTER TABLE cms."Banners" OWNER TO postgres;

--
-- TOC entry 263 (class 1259 OID 28539)
-- Name: BoilerPlateParameters; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."BoilerPlateParameters" (
    "BoilerPlateParameterID" integer NOT NULL,
    "BoilerPlateID" bigint,
    "ParameterName" character varying(50),
    "Description" character varying(2000),
    "LookUpUrl" character varying(2000)
);


ALTER TABLE cms."BoilerPlateParameters" OWNER TO postgres;

--
-- TOC entry 264 (class 1259 OID 28544)
-- Name: BoilerPlates; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."BoilerPlates" (
    "BoilerPlateID" bigint NOT NULL,
    "Name" character varying(50),
    "Description" character varying(100),
    "Template" character varying(50),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "ReferenceIDName" character varying(50),
    "ReferenceIDRequired" boolean,
    "CompanyID" integer,
    "DesignTemplate" character varying,
    "Compatibility" character varying(50)
);


ALTER TABLE cms."BoilerPlates" OWNER TO postgres;

--
-- TOC entry 265 (class 1259 OID 28549)
-- Name: CategoryPageBoilerPlatMaps; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."CategoryPageBoilerPlatMaps" (
    "CategoryPageBoilerPlatMapIID" bigint NOT NULL,
    "CategoryID" bigint,
    "PageBoilerplateMapID" bigint,
    "SerialNumber" integer,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE cms."CategoryPageBoilerPlatMaps" OWNER TO postgres;

--
-- TOC entry 266 (class 1259 OID 28552)
-- Name: CustomerFeedBacks; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."CustomerFeedBacks" (
    "CustomerFeedBackIID" bigint NOT NULL,
    "LoginID" bigint,
    "Message" character varying,
    "CustomerFeedbackTypeID" smallint,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone
);


ALTER TABLE cms."CustomerFeedBacks" OWNER TO postgres;

--
-- TOC entry 267 (class 1259 OID 28557)
-- Name: CustomerFeedbackTypes; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."CustomerFeedbackTypes" (
    "CustomerFeedbackTypeID" smallint NOT NULL,
    "TypeName" character varying(50)
);


ALTER TABLE cms."CustomerFeedbackTypes" OWNER TO postgres;

--
-- TOC entry 268 (class 1259 OID 28560)
-- Name: CustomerJustAsk; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."CustomerJustAsk" (
    "JustAskIID" bigint NOT NULL,
    "Name" character varying(100) NOT NULL,
    "EmailID" character varying(100) NOT NULL,
    "Telephone" character varying(100) NOT NULL,
    "Description" character varying(300) NOT NULL,
    "IPAddress" character varying(250) NOT NULL,
    "CultureID" smallint NOT NULL,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE cms."CustomerJustAsk" OWNER TO postgres;

--
-- TOC entry 269 (class 1259 OID 28565)
-- Name: CustomerSupportTicket; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."CustomerSupportTicket" (
    "TicketIID" bigint NOT NULL,
    "Name" character varying(250) NOT NULL,
    "EmailID" character varying(100) NOT NULL,
    "Telephone" character varying(100),
    "Subject" character varying(250) NOT NULL,
    "TransactionNo" character varying(50),
    "Comments" character varying(300) NOT NULL,
    "IPAddress" character varying(250) NOT NULL,
    "CultureID" smallint NOT NULL,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "CompanyID" integer
);


ALTER TABLE cms."CustomerSupportTicket" OWNER TO postgres;

--
-- TOC entry 270 (class 1259 OID 28570)
-- Name: DataListCultureDatas; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."DataListCultureDatas" (
    "DataListID" bigint NOT NULL,
    "CultureID" smallint NOT NULL,
    "ListName" character varying(100),
    "Title" character varying(200),
    "Tooltip" character varying(200)
);


ALTER TABLE cms."DataListCultureDatas" OWNER TO postgres;

--
-- TOC entry 271 (class 1259 OID 28575)
-- Name: DataListItemCultureDatas; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."DataListItemCultureDatas" (
    "DataListItemID" bigint NOT NULL,
    "CultureID" smallint NOT NULL,
    "Name" character varying(100),
    "Caption" character varying(500),
    "Title" character varying(1000),
    "Tooltip" character varying(1000),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE cms."DataListItemCultureDatas" OWNER TO postgres;

--
-- TOC entry 272 (class 1259 OID 28580)
-- Name: DataListItems; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."DataListItems" (
    "DataListItemIID" bigint NOT NULL,
    "DataListID" bigint,
    "ImageUrl" character varying(1000),
    "Name" character varying(100),
    "Caption" character varying(500),
    "Title" character varying(1000),
    "Tooltip" character varying(1000),
    "ActionLinkTypeID" integer,
    "ActionLinkParameters" character varying(300),
    "OrderPosition" integer,
    "StatusID" integer,
    "ReferenceID" character varying(50),
    "Frequency" integer,
    "Link" character varying(1000),
    "Target" character varying(10),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "CategoryId" bigint,
    "BrandId" bigint,
    "SearchText" character varying(500),
    "TagID" bigint,
    "PriceListID" bigint
);


ALTER TABLE cms."DataListItems" OWNER TO postgres;

--
-- TOC entry 273 (class 1259 OID 28585)
-- Name: DataLists; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."DataLists" (
    "DataListIID" bigint NOT NULL,
    "ListName" character varying(100),
    "Title" character varying(200),
    "Tooltip" character varying(200),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE cms."DataLists" OWNER TO postgres;

--
-- TOC entry 274 (class 1259 OID 28590)
-- Name: DeliveryTypeCategoryMaster; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."DeliveryTypeCategoryMaster" (
    "RefCategoryID" integer NOT NULL,
    "RefDeliveryTypeID" integer NOT NULL
);


ALTER TABLE cms."DeliveryTypeCategoryMaster" OWNER TO postgres;

--
-- TOC entry 275 (class 1259 OID 28593)
-- Name: DeliveryTypeMaster; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."DeliveryTypeMaster" (
    "DeliveryTypeID" integer NOT NULL,
    "Description" character varying(50) NOT NULL
);


ALTER TABLE cms."DeliveryTypeMaster" OWNER TO postgres;

--
-- TOC entry 276 (class 1259 OID 28596)
-- Name: KnowHowOption; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."KnowHowOption" (
    "KnowHowOptionIID" bigint NOT NULL,
    "KnowHowOptionText" character varying(100) NOT NULL,
    "IsEditable" boolean NOT NULL
);


ALTER TABLE cms."KnowHowOption" OWNER TO postgres;

--
-- TOC entry 277 (class 1259 OID 28599)
-- Name: News; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."News" (
    "NewsIID" bigint NOT NULL,
    "Title" character varying(500),
    "NewsContentShort" character varying(500),
    "NewsContent" character varying,
    "ThumbnailUrl" character varying(500),
    "NewsTypeID" integer,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "CompanyID" integer,
    "SiteID" integer
);


ALTER TABLE cms."News" OWNER TO postgres;

--
-- TOC entry 278 (class 1259 OID 28604)
-- Name: NewsTypes; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."NewsTypes" (
    "NewsTypeID" integer NOT NULL,
    "NewsTypeName" character varying(50)
);


ALTER TABLE cms."NewsTypes" OWNER TO postgres;

--
-- TOC entry 279 (class 1259 OID 28607)
-- Name: NewsletterSubscription; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."NewsletterSubscription" (
    "NewsletterSubscriptionID" bigint NOT NULL,
    "EmailID" character varying(100) NOT NULL,
    "CreatedDate" timestamp without time zone NOT NULL,
    "IPAddress" character varying(200) NOT NULL,
    "StatusID" smallint NOT NULL,
    "CultureID" smallint NOT NULL
);


ALTER TABLE cms."NewsletterSubscription" OWNER TO postgres;

--
-- TOC entry 280 (class 1259 OID 28610)
-- Name: PageBoilerplateMapParameterCultureDatas; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."PageBoilerplateMapParameterCultureDatas" (
    "CultureID" smallint NOT NULL,
    "PageBoilerplateMapParameterID" bigint NOT NULL,
    "ParameterValue" character varying(150) NOT NULL,
    "CreatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdateBy" integer,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE cms."PageBoilerplateMapParameterCultureDatas" OWNER TO postgres;

--
-- TOC entry 281 (class 1259 OID 28613)
-- Name: PageBoilerplateMapParameters; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."PageBoilerplateMapParameters" (
    "PageBoilerplateMapParameterIID" bigint NOT NULL,
    "PageBoilerplateMapID" bigint,
    "ParameterName" character varying(50),
    "ParameterValue" character varying(50),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE cms."PageBoilerplateMapParameters" OWNER TO postgres;

--
-- TOC entry 282 (class 1259 OID 28616)
-- Name: PageBoilerplateMaps; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."PageBoilerplateMaps" (
    "PageBoilerplateMapIID" bigint NOT NULL,
    "PageID" bigint,
    "ReferenceID" bigint,
    "BoilerplateID" bigint,
    "SerialNumber" integer,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "IsActive" boolean
);


ALTER TABLE cms."PageBoilerplateMaps" OWNER TO postgres;

--
-- TOC entry 283 (class 1259 OID 28619)
-- Name: PageTypes; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."PageTypes" (
    "PageTypeID" smallint NOT NULL,
    "TypeName" character varying(50)
);


ALTER TABLE cms."PageTypes" OWNER TO postgres;

--
-- TOC entry 284 (class 1259 OID 28622)
-- Name: Pages; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."Pages" (
    "PageID" bigint NOT NULL,
    "SiteID" integer,
    "PageName" character varying(50),
    "PageTypeID" smallint,
    "Title" character varying(100),
    "TemplateName" character varying(50),
    "PlaceHolder" character varying(50),
    "ParentPageID" bigint,
    "MasterPageID" bigint,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "IsCache" integer,
    "CompanyID" integer,
    "Compatibility" character varying(50)
);


ALTER TABLE cms."Pages" OWNER TO postgres;

--
-- TOC entry 285 (class 1259 OID 28625)
-- Name: PromotionBranchMaps; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."PromotionBranchMaps" (
    "PromotionBranchMapIID" bigint NOT NULL,
    "PromotionID" bigint,
    "BranchID" bigint,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone
);


ALTER TABLE cms."PromotionBranchMaps" OWNER TO postgres;

--
-- TOC entry 286 (class 1259 OID 28628)
-- Name: PromotionLogs; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."PromotionLogs" (
    "PromotionLogIID" bigint NOT NULL,
    "PromotionID" bigint,
    "LoginID" bigint,
    "PointsGiven" numeric(18,3),
    "CurrentTotalCount" integer,
    "CurrentRemainingCount" integer,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "ReferenceID" bigint
);


ALTER TABLE cms."PromotionLogs" OWNER TO postgres;

--
-- TOC entry 287 (class 1259 OID 28631)
-- Name: PromotionTypes; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."PromotionTypes" (
    "PromotionTypeID" smallint NOT NULL,
    "TypeName" character varying(50)
);


ALTER TABLE cms."PromotionTypes" OWNER TO postgres;

--
-- TOC entry 288 (class 1259 OID 28634)
-- Name: Promotions; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."Promotions" (
    "PromotionIID" bigint NOT NULL,
    "Description" character varying(200),
    "PromotionTypeID" smallint,
    "PromotionFile" character varying(500),
    "FromDate" timestamp without time zone,
    "ToDate" timestamp without time zone,
    "IsActive" boolean,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "TotalCount" integer,
    "RemainingCount" integer,
    "Points" numeric(18,3),
    "SortOrder" integer,
    "DiscountAmount" numeric(18,0),
    "DiscountPercentage" integer,
    "ReferenceID" bigint
);


ALTER TABLE cms."Promotions" OWNER TO postgres;

--
-- TOC entry 289 (class 1259 OID 28639)
-- Name: SiteCountryMaps; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."SiteCountryMaps" (
    "SiteCountryMapIID" integer NOT NULL,
    "SiteID" integer NOT NULL,
    "CountryID" integer NOT NULL,
    "IsLocal" boolean
);


ALTER TABLE cms."SiteCountryMaps" OWNER TO postgres;

--
-- TOC entry 290 (class 1259 OID 28642)
-- Name: Sites; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."Sites" (
    "SiteID" integer NOT NULL,
    "SiteName" character varying(50),
    "MasterPageID" bigint,
    "HomePageID" bigint,
    "CompanyID" integer
);


ALTER TABLE cms."Sites" OWNER TO postgres;

--
-- TOC entry 291 (class 1259 OID 28645)
-- Name: SocialMedias; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."SocialMedias" (
    "SocialMediaID" smallint NOT NULL,
    "Name" character varying(100),
    "Title" character varying(100),
    "ImagePath" character varying(100),
    "ActionUrl" character varying(500),
    "CssStyles" character varying(50),
    "IsStatus" boolean,
    "AppID" character varying(50)
);


ALTER TABLE cms."SocialMedias" OWNER TO postgres;

--
-- TOC entry 292 (class 1259 OID 28650)
-- Name: StaticContentDatas; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."StaticContentDatas" (
    "ContentDataIID" bigint NOT NULL,
    "ContentTypeID" integer,
    "Title" character varying(250),
    "Description" character varying,
    "ImageFilePath" character varying,
    "SerializedJsonParameters" character varying,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "TimeStamps" timestamp without time zone NOT NULL
);


ALTER TABLE cms."StaticContentDatas" OWNER TO postgres;

--
-- TOC entry 293 (class 1259 OID 28655)
-- Name: StaticContentTypes; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."StaticContentTypes" (
    "ContentTypeID" integer NOT NULL,
    "ContentTypeName" character varying(50),
    "Description" character varying(500),
    "ContentTemplateFilePath" character varying(500),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone NOT NULL
);


ALTER TABLE cms."StaticContentTypes" OWNER TO postgres;

--
-- TOC entry 294 (class 1259 OID 28660)
-- Name: Subscriptions; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."Subscriptions" (
    "SubscriptionIID" bigint NOT NULL,
    "SubscriptionEmail" character varying(200),
    "StatusID" smallint,
    "VarificationCode" character varying(200),
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE cms."Subscriptions" OWNER TO postgres;

--
-- TOC entry 295 (class 1259 OID 28663)
-- Name: TimeSlotMaster; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."TimeSlotMaster" (
    "TimeSlotID" integer NOT NULL,
    "SupplierID" integer,
    "Cutoff" smallint,
    "Monday" boolean,
    "Tuesday" boolean,
    "Wednesday" boolean,
    "Thursday" boolean,
    "Friday" boolean,
    "Saturday" boolean,
    "Sunday" boolean,
    "StartTime" time without time zone,
    "EndTime" time without time zone
);


ALTER TABLE cms."TimeSlotMaster" OWNER TO postgres;

--
-- TOC entry 296 (class 1259 OID 28666)
-- Name: TimeSlotOverRider; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."TimeSlotOverRider" (
    "OverrideID" integer NOT NULL,
    "SupplierID" integer,
    "Cutoff" integer,
    "StartDate" date,
    "StartTime" time without time zone,
    "EndDate" date,
    "EndTime" time without time zone,
    "Exclude" boolean
);


ALTER TABLE cms."TimeSlotOverRider" OWNER TO postgres;

--
-- TOC entry 297 (class 1259 OID 28669)
-- Name: UserJobApplications; Type: TABLE; Schema: cms; Owner: postgres
--

CREATE TABLE cms."UserJobApplications" (
    "JobApplicationIID" bigint NOT NULL,
    "JobID" bigint NOT NULL,
    "Name" character varying(100) NOT NULL,
    "Email" character varying(100) NOT NULL,
    "Telephone" character varying(100) NOT NULL,
    "Resume" character varying(150) NOT NULL,
    "IPAddress" character varying(250) NOT NULL,
    "CultureID" smallint NOT NULL,
    "CreatedBy" integer NOT NULL,
    "UpdatedBy" integer NOT NULL,
    "CreatedDate" timestamp without time zone NOT NULL,
    "UpdatedDate" timestamp without time zone NOT NULL,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE cms."UserJobApplications" OWNER TO postgres;

--
-- TOC entry 298 (class 1259 OID 28674)
-- Name: ContentFiles; Type: TABLE; Schema: contents; Owner: postgres
--

CREATE TABLE contents."ContentFiles" (
    "ContentFileIID" bigint NOT NULL,
    "ContentTypeID" integer,
    "ReferenceID" bigint,
    "ContentFileName" character varying(50),
    "ContentData" bytea,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" bytea
);


ALTER TABLE contents."ContentFiles" OWNER TO postgres;

--
-- TOC entry 299 (class 1259 OID 28679)
-- Name: ContentFiles_ContentFileIID_seq; Type: SEQUENCE; Schema: contents; Owner: postgres
--

CREATE SEQUENCE contents."ContentFiles_ContentFileIID_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE contents."ContentFiles_ContentFileIID_seq" OWNER TO postgres;

--
-- TOC entry 6724 (class 0 OID 0)
-- Dependencies: 299
-- Name: ContentFiles_ContentFileIID_seq; Type: SEQUENCE OWNED BY; Schema: contents; Owner: postgres
--

ALTER SEQUENCE contents."ContentFiles_ContentFileIID_seq" OWNED BY contents."ContentFiles"."ContentFileIID";


--
-- TOC entry 300 (class 1259 OID 28680)
-- Name: ContentTypes; Type: TABLE; Schema: contents; Owner: postgres
--

CREATE TABLE contents."ContentTypes" (
    "ContentTypeID" integer NOT NULL,
    "ContentName" character varying(50)
);


ALTER TABLE contents."ContentTypes" OWNER TO postgres;

--
-- TOC entry 301 (class 1259 OID 28683)
-- Name: ContentTypes_ContentTypeID_seq; Type: SEQUENCE; Schema: contents; Owner: postgres
--

CREATE SEQUENCE contents."ContentTypes_ContentTypeID_seq"
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE contents."ContentTypes_ContentTypeID_seq" OWNER TO postgres;

--
-- TOC entry 6725 (class 0 OID 0)
-- Dependencies: 301
-- Name: ContentTypes_ContentTypeID_seq; Type: SEQUENCE OWNED BY; Schema: contents; Owner: postgres
--

ALTER SEQUENCE contents."ContentTypes_ContentTypeID_seq" OWNED BY contents."ContentTypes"."ContentTypeID";


--
-- TOC entry 302 (class 1259 OID 28684)
-- Name: employee_role_maps; Type: TABLE; Schema: hr; Owner: postgres
--

CREATE TABLE hr.employee_role_maps (
    employee_role_map_id bigint NOT NULL,
    employee_id bigint,
    employee_role_id integer,
    created_by integer,
    updated_by integer,
    created_date timestamp without time zone,
    updated_date timestamp without time zone,
    timestamps bytea
);


ALTER TABLE hr.employee_role_maps OWNER TO postgres;

--
-- TOC entry 303 (class 1259 OID 28689)
-- Name: employee_role_maps_employee_role_map_id_seq; Type: SEQUENCE; Schema: hr; Owner: postgres
--

CREATE SEQUENCE hr.employee_role_maps_employee_role_map_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE hr.employee_role_maps_employee_role_map_id_seq OWNER TO postgres;

--
-- TOC entry 6726 (class 0 OID 0)
-- Dependencies: 303
-- Name: employee_role_maps_employee_role_map_id_seq; Type: SEQUENCE OWNED BY; Schema: hr; Owner: postgres
--

ALTER SEQUENCE hr.employee_role_maps_employee_role_map_id_seq OWNED BY hr.employee_role_maps.employee_role_map_id;


--
-- TOC entry 304 (class 1259 OID 28690)
-- Name: employee_roles; Type: TABLE; Schema: hr; Owner: postgres
--

CREATE TABLE hr.employee_roles (
    employee_role_id integer NOT NULL,
    employee_role_name character varying(50)
);


ALTER TABLE hr.employee_roles OWNER TO postgres;

--
-- TOC entry 305 (class 1259 OID 28693)
-- Name: employee_roles_employee_role_id_seq; Type: SEQUENCE; Schema: hr; Owner: postgres
--

CREATE SEQUENCE hr.employee_roles_employee_role_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE hr.employee_roles_employee_role_id_seq OWNER TO postgres;

--
-- TOC entry 6727 (class 0 OID 0)
-- Dependencies: 305
-- Name: employee_roles_employee_role_id_seq; Type: SEQUENCE OWNED BY; Schema: hr; Owner: postgres
--

ALTER SEQUENCE hr.employee_roles_employee_role_id_seq OWNED BY hr.employee_roles.employee_role_id;


--
-- TOC entry 306 (class 1259 OID 28694)
-- Name: employee_vehicle_maps; Type: TABLE; Schema: hr; Owner: postgres
--

CREATE TABLE hr.employee_vehicle_maps (
    employee_id bigint NOT NULL,
    vehicleid character varying(255) NOT NULL,
    assigned_date timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);


ALTER TABLE hr.employee_vehicle_maps OWNER TO postgres;

--
-- TOC entry 307 (class 1259 OID 28698)
-- Name: employees_employeeiid_seq; Type: SEQUENCE; Schema: hr; Owner: postgres
--

CREATE SEQUENCE hr.employees_employeeiid_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE hr.employees_employeeiid_seq OWNER TO postgres;

--
-- TOC entry 6728 (class 0 OID 0)
-- Dependencies: 307
-- Name: employees_employeeiid_seq; Type: SEQUENCE OWNED BY; Schema: hr; Owner: postgres
--

ALTER SEQUENCE hr.employees_employeeiid_seq OWNED BY hr.employees.employeeiid;


--
-- TOC entry 308 (class 1259 OID 28699)
-- Name: employeesearchview; Type: VIEW; Schema: hr; Owner: postgres
--

CREATE VIEW hr.employeesearchview AS
 SELECT employeeiid,
    employeealias,
    employeename,
    employeeroleid,
    branchid
   FROM hr.employees;


ALTER VIEW hr.employeesearchview OWNER TO postgres;

--
-- TOC entry 521 (class 1259 OID 31738)
-- Name: appusers; Type: TABLE; Schema: inventory; Owner: postgres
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


ALTER TABLE inventory.appusers OWNER TO postgres;

--
-- TOC entry 520 (class 1259 OID 31737)
-- Name: appusers_user_id_seq; Type: SEQUENCE; Schema: inventory; Owner: postgres
--

CREATE SEQUENCE inventory.appusers_user_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE inventory.appusers_user_id_seq OWNER TO postgres;

--
-- TOC entry 6729 (class 0 OID 0)
-- Dependencies: 520
-- Name: appusers_user_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: postgres
--

ALTER SEQUENCE inventory.appusers_user_id_seq OWNED BY inventory.appusers.user_id;


--
-- TOC entry 309 (class 1259 OID 28703)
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
    origin_warehouse_id integer,
    delivered_time timestamp without time zone
);


ALTER TABLE inventory.secondaryorders OWNER TO postgres;

--
-- TOC entry 6730 (class 0 OID 0)
-- Dependencies: 309
-- Name: COLUMN secondaryorders.delivered_time; Type: COMMENT; Schema: inventory; Owner: postgres
--

COMMENT ON COLUMN inventory.secondaryorders.delivered_time IS 'Timestamp when order was delivered by driver (mobile app)';


--
-- TOC entry 310 (class 1259 OID 28712)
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
    longitude numeric(12,8),
    google_place_id character varying(255)
);


ALTER TABLE inventory.stores OWNER TO postgres;

--
-- TOC entry 6731 (class 0 OID 0)
-- Dependencies: 310
-- Name: COLUMN stores.google_place_id; Type: COMMENT; Schema: inventory; Owner: postgres
--

COMMENT ON COLUMN inventory.stores.google_place_id IS 'Google Place ID - unique identifier for the location from Google Places API';


--
-- TOC entry 311 (class 1259 OID 28717)
-- Name: trips; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.trips (
    trip_id integer NOT NULL,
    trip_date timestamp without time zone,
    trip_city text,
    trip_type text,
    trip_vehicle_id character varying(255) DEFAULT NULL::character varying,
    assigned_driver bigint,
    trip_status text DEFAULT 'planned'::text,
    CONSTRAINT trip_status_check CHECK ((trip_status = ANY (ARRAY['planned'::text, 'assigned'::text, 'on-route'::text, 'ready_for_settlement'::text, 'settled'::text, 'cancelled'::text])))
);


ALTER TABLE inventory.trips OWNER TO postgres;

--
-- TOC entry 312 (class 1259 OID 28723)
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
-- TOC entry 313 (class 1259 OID 28728)
-- Name: warehouses; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.warehouses (
    warehouse_id integer NOT NULL,
    warehouse_name text,
    warehouse_parent_city text,
    wh_type text,
    brand_id integer,
    warehouse_parent_city_id integer,
    mapped_warehouse_id integer,
    latitude numeric(12,8),
    longitude numeric(12,8)
);


ALTER TABLE inventory.warehouses OWNER TO postgres;

--
-- TOC entry 314 (class 1259 OID 28733)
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
-- TOC entry 315 (class 1259 OID 28738)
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
-- TOC entry 316 (class 1259 OID 28743)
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
-- TOC entry 317 (class 1259 OID 28748)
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
-- TOC entry 318 (class 1259 OID 28753)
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
-- TOC entry 319 (class 1259 OID 28758)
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
-- TOC entry 6732 (class 0 OID 0)
-- Dependencies: 319
-- Name: TABLE brand_contracts; Type: COMMENT; Schema: inventory; Owner: testuser
--

COMMENT ON TABLE inventory.brand_contracts IS 'Manages quantity commitments and access control for agreement-required services';


--
-- TOC entry 6733 (class 0 OID 0)
-- Dependencies: 319
-- Name: COLUMN brand_contracts.committed_qty; Type: COMMENT; Schema: inventory; Owner: testuser
--

COMMENT ON COLUMN inventory.brand_contracts.committed_qty IS 'Minimum quantity commitment for the contract period';


--
-- TOC entry 6734 (class 0 OID 0)
-- Dependencies: 319
-- Name: COLUMN brand_contracts.committed_rate; Type: COMMENT; Schema: inventory; Owner: testuser
--

COMMENT ON COLUMN inventory.brand_contracts.committed_rate IS 'Negotiated rate for this service (optional, can use city rate)';


--
-- TOC entry 320 (class 1259 OID 28768)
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
-- TOC entry 6735 (class 0 OID 0)
-- Dependencies: 320
-- Name: brand_contracts_contract_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: testuser
--

ALTER SEQUENCE inventory.brand_contracts_contract_id_seq OWNED BY inventory.brand_contracts.contract_id;


--
-- TOC entry 321 (class 1259 OID 28769)
-- Name: brandpricelist; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.brandpricelist (
    brand_price_list_id integer NOT NULL,
    brand_id integer,
    service_item_id integer,
    discount_perc numeric(5,2),
    from_date date DEFAULT CURRENT_DATE,
    to_date date,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    created_by integer,
    updated_by integer,
    contract_reference character varying(255),
    city_id integer,
    CONSTRAINT check_brandpricelist_dates CHECK (((to_date IS NULL) OR (from_date <= to_date)))
);


ALTER TABLE inventory.brandpricelist OWNER TO postgres;

--
-- TOC entry 322 (class 1259 OID 28776)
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
-- TOC entry 323 (class 1259 OID 28780)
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
-- TOC entry 324 (class 1259 OID 28785)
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
-- TOC entry 325 (class 1259 OID 28796)
-- Name: city_trip_dates; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.city_trip_dates (
    city_id integer NOT NULL,
    allowed_trip_date date,
    city_trip_id integer NOT NULL
);


ALTER TABLE inventory.city_trip_dates OWNER TO postgres;

--
-- TOC entry 326 (class 1259 OID 28799)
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
-- TOC entry 327 (class 1259 OID 28809)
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
-- TOC entry 328 (class 1259 OID 28810)
-- Name: citysearchview; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.citysearchview AS
 SELECT city_id,
    city_name
   FROM inventory.cities;


ALTER VIEW inventory.citysearchview OWNER TO postgres;

--
-- TOC entry 329 (class 1259 OID 28814)
-- Name: warehouseattachmentmaps; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.warehouseattachmentmaps (
    warehouse_attachment_iid integer NOT NULL,
    wh_order_id integer,
    attachmentid integer
);


ALTER TABLE inventory.warehouseattachmentmaps OWNER TO postgres;

--
-- TOC entry 330 (class 1259 OID 28817)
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
-- TOC entry 331 (class 1259 OID 28822)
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
-- TOC entry 332 (class 1259 OID 28827)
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
-- TOC entry 333 (class 1259 OID 28831)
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
-- TOC entry 334 (class 1259 OID 28836)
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
-- TOC entry 335 (class 1259 OID 28840)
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
-- TOC entry 336 (class 1259 OID 28841)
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
-- TOC entry 337 (class 1259 OID 28846)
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
-- TOC entry 338 (class 1259 OID 28851)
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
-- TOC entry 339 (class 1259 OID 28856)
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
-- TOC entry 340 (class 1259 OID 28861)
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
-- TOC entry 341 (class 1259 OID 28866)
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
-- TOC entry 342 (class 1259 OID 28871)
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
-- TOC entry 343 (class 1259 OID 28876)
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
-- TOC entry 344 (class 1259 OID 28881)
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
-- TOC entry 345 (class 1259 OID 28886)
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
-- TOC entry 346 (class 1259 OID 28891)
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
-- TOC entry 347 (class 1259 OID 28895)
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
-- TOC entry 348 (class 1259 OID 28900)
-- Name: primaryattachmentmaps; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.primaryattachmentmaps (
    primary_attachment_iid integer NOT NULL,
    primary_order_id bigint,
    attachmentid integer
);


ALTER TABLE inventory.primaryattachmentmaps OWNER TO postgres;

--
-- TOC entry 349 (class 1259 OID 28903)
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
-- TOC entry 350 (class 1259 OID 28904)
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
-- TOC entry 351 (class 1259 OID 28911)
-- Name: Comments; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Comments" (
    "CommentIID" bigint NOT NULL,
    "ParentCommentID" bigint,
    "EntityTypeID" integer,
    "ReferenceID" bigint NOT NULL,
    "Comment" character varying,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "CreatedBy" bigint,
    "UpdatedBy" bigint,
    "TimeStamps" timestamp without time zone,
    "DepartmentID" bigint,
    "ContentID" bigint
);


ALTER TABLE mutual."Comments" OWNER TO postgres;

--
-- TOC entry 352 (class 1259 OID 28916)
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
-- TOC entry 353 (class 1259 OID 28921)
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
-- TOC entry 354 (class 1259 OID 28926)
-- Name: secondaryattachmentmaps; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.secondaryattachmentmaps (
    secondary_attachment_iid integer NOT NULL,
    secondary_order_no integer,
    attachmentid integer
);


ALTER TABLE inventory.secondaryattachmentmaps OWNER TO postgres;

--
-- TOC entry 355 (class 1259 OID 28929)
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
-- TOC entry 356 (class 1259 OID 28930)
-- Name: Branches; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Branches" (
    "BranchIID" bigint NOT NULL,
    "BranchName" character varying(255),
    "BranchGroupID" bigint,
    "WarehouseID" bigint,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "IsMarketPlace" boolean,
    "StatusID" smallint,
    "Logo" character varying(500),
    "CompanyID" integer,
    "Longitude" character varying(50),
    "Latitude" character varying(50),
    "IsVirtual" boolean,
    "BranchCode" character varying(50),
    "TransactionNoPrefix" character varying(50),
    "SortOrder" integer,
    "BranchType" character varying(20),
    "AppID" character varying(20),
    "BranchSubName" character varying(50),
    "Location" character varying(50),
    "IsDeliveryEnable" boolean,
    "TaxNumber" character varying(50)
);


ALTER TABLE mutual."Branches" OWNER TO postgres;

--
-- TOC entry 357 (class 1259 OID 28935)
-- Name: secondaryorder; Type: VIEW; Schema: inventory; Owner: postgres
--

CREATE VIEW inventory.secondaryorder AS
 SELECT "BranchName"
   FROM mutual."Branches";


ALTER VIEW inventory.secondaryorder OWNER TO postgres;

--
-- TOC entry 358 (class 1259 OID 28939)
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
-- TOC entry 359 (class 1259 OID 28944)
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
-- TOC entry 360 (class 1259 OID 28949)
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
-- TOC entry 361 (class 1259 OID 28954)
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
-- TOC entry 362 (class 1259 OID 28961)
-- Name: serviceitems; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.serviceitems (
    service_item_id integer NOT NULL,
    service_item_name text,
    service_cat_id integer,
    rate_agmt_reqd boolean,
    qty_agmt_reqd boolean,
    is_active boolean DEFAULT true,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP
);


ALTER TABLE inventory.serviceitems OWNER TO postgres;

--
-- TOC entry 363 (class 1259 OID 28968)
-- Name: settings; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.settings (
    setting_code text NOT NULL,
    setting_value text
);


ALTER TABLE inventory.settings OWNER TO postgres;

--
-- TOC entry 364 (class 1259 OID 28973)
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
-- TOC entry 519 (class 1259 OID 31620)
-- Name: trip_assignments; Type: TABLE; Schema: inventory; Owner: postgres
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


ALTER TABLE inventory.trip_assignments OWNER TO postgres;

--
-- TOC entry 518 (class 1259 OID 31619)
-- Name: trip_assignments_assignment_id_seq; Type: SEQUENCE; Schema: inventory; Owner: postgres
--

CREATE SEQUENCE inventory.trip_assignments_assignment_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE inventory.trip_assignments_assignment_id_seq OWNER TO postgres;

--
-- TOC entry 6736 (class 0 OID 0)
-- Dependencies: 518
-- Name: trip_assignments_assignment_id_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: postgres
--

ALTER SEQUENCE inventory.trip_assignments_assignment_id_seq OWNED BY inventory.trip_assignments.assignment_id;


--
-- TOC entry 365 (class 1259 OID 28977)
-- Name: tripplannigs; Type: TABLE; Schema: inventory; Owner: postgres
--

CREATE TABLE inventory.tripplannigs (
    city_id integer NOT NULL,
    planning_date date,
    start_time timestamp with time zone
);


ALTER TABLE inventory.tripplannigs OWNER TO postgres;

--
-- TOC entry 366 (class 1259 OID 28980)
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
-- TOC entry 367 (class 1259 OID 28985)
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
-- TOC entry 6737 (class 0 OID 0)
-- Dependencies: 367
-- Name: vehicles_vehicleiid_seq; Type: SEQUENCE OWNED BY; Schema: inventory; Owner: postgres
--

ALTER SEQUENCE inventory.vehicles_vehicleiid_seq OWNED BY inventory.vehicles.vehicleiid;


--
-- TOC entry 368 (class 1259 OID 28986)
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
-- TOC entry 369 (class 1259 OID 28990)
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
-- TOC entry 370 (class 1259 OID 28994)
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
-- TOC entry 371 (class 1259 OID 28998)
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
-- TOC entry 372 (class 1259 OID 28999)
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
-- TOC entry 373 (class 1259 OID 29013)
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
-- TOC entry 374 (class 1259 OID 29018)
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
-- TOC entry 375 (class 1259 OID 29023)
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
-- TOC entry 376 (class 1259 OID 29028)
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
-- TOC entry 377 (class 1259 OID 29033)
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
-- TOC entry 378 (class 1259 OID 29038)
-- Name: ActionLinkTypes; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."ActionLinkTypes" (
    "ActionLinkTypeID" integer NOT NULL,
    "ActionLinkTypeName" character varying(100)
);


ALTER TABLE mutual."ActionLinkTypes" OWNER TO postgres;

--
-- TOC entry 379 (class 1259 OID 29041)
-- Name: AreaCultureDatas; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."AreaCultureDatas" (
    "CultureID" smallint NOT NULL,
    "AreaID" integer NOT NULL,
    "AreaName" character varying(50)
);


ALTER TABLE mutual."AreaCultureDatas" OWNER TO postgres;

--
-- TOC entry 380 (class 1259 OID 29044)
-- Name: Areas; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Areas" (
    "AreaID" integer NOT NULL,
    "AreaName" character varying(50),
    "ZoneID" smallint,
    "CityID" integer,
    "IsActive" boolean,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "RouteID" integer,
    "CountryID" integer,
    "CompanyID" integer,
    "ParentAreaID" integer,
    "ExternalCode" character varying(50),
    "MinimumCapAmount" numeric(18,3),
    "BranchID" bigint
);


ALTER TABLE mutual."Areas" OWNER TO postgres;

--
-- TOC entry 381 (class 1259 OID 29047)
-- Name: Attachments; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Attachments" (
    "AttachmentIID" bigint NOT NULL,
    "EntityTypeID" integer NOT NULL,
    "ReferenceID" bigint NOT NULL,
    "AttachmentName" character varying NOT NULL,
    "FileName" character varying,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "CreatedBy" bigint,
    "UpdatedBy" bigint,
    "TimeStamps" timestamp without time zone,
    "DepartmentID" bigint
);


ALTER TABLE mutual."Attachments" OWNER TO postgres;

--
-- TOC entry 382 (class 1259 OID 29052)
-- Name: BloodGroups; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."BloodGroups" (
    "BloodGroupID" integer NOT NULL,
    "BloodGroupName" character varying(100)
);


ALTER TABLE mutual."BloodGroups" OWNER TO postgres;

--
-- TOC entry 383 (class 1259 OID 29055)
-- Name: BranchCultureDatas; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."BranchCultureDatas" (
    "CultureID" smallint NOT NULL,
    "BranchID" bigint NOT NULL,
    "BranchName" character varying(255),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "Location" character varying(50),
    "BranchSubName" character varying(50)
);


ALTER TABLE mutual."BranchCultureDatas" OWNER TO postgres;

--
-- TOC entry 384 (class 1259 OID 29058)
-- Name: BranchGroupStatuses; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."BranchGroupStatuses" (
    "BranchGroupStatusID" smallint NOT NULL,
    "StatusName" character varying(50)
);


ALTER TABLE mutual."BranchGroupStatuses" OWNER TO postgres;

--
-- TOC entry 385 (class 1259 OID 29061)
-- Name: BranchGroups; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."BranchGroups" (
    "BranchGroupIID" bigint NOT NULL,
    "GroupName" character varying(50),
    "CreatedBy" bigint,
    "UpdatedBy" bigint,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "StatusID" smallint,
    "CompanyID" integer
);


ALTER TABLE mutual."BranchGroups" OWNER TO postgres;

--
-- TOC entry 386 (class 1259 OID 29064)
-- Name: BranchStatuses; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."BranchStatuses" (
    "BranchStatusID" smallint NOT NULL,
    "StatusName" character varying(50)
);


ALTER TABLE mutual."BranchStatuses" OWNER TO postgres;

--
-- TOC entry 387 (class 1259 OID 29067)
-- Name: BusinessTypes; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."BusinessTypes" (
    "BusinessTypeID" integer NOT NULL,
    "BusinessTypeName" character varying(50)
);


ALTER TABLE mutual."BusinessTypes" OWNER TO postgres;

--
-- TOC entry 388 (class 1259 OID 29070)
-- Name: CardTypes; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."CardTypes" (
    "CardTypeID" integer NOT NULL,
    "CardName" character varying(50),
    "CardCode" character varying(10),
    "Description" character varying(100)
);


ALTER TABLE mutual."CardTypes" OWNER TO postgres;

--
-- TOC entry 389 (class 1259 OID 29073)
-- Name: Cities; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Cities" (
    "CityID" integer NOT NULL,
    "CountryID" integer,
    "CityName" character varying(50),
    "IsActive" boolean,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "CompanyID" integer
);


ALTER TABLE mutual."Cities" OWNER TO postgres;

--
-- TOC entry 390 (class 1259 OID 29076)
-- Name: Comments_CommentIID_seq; Type: SEQUENCE; Schema: mutual; Owner: postgres
--

ALTER TABLE mutual."Comments" ALTER COLUMN "CommentIID" ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME mutual."Comments_CommentIID_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- TOC entry 391 (class 1259 OID 29077)
-- Name: Companies; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Companies" (
    "CompanyID" integer NOT NULL,
    "CompanyName" character varying(100),
    "CompanyGroupID" integer,
    "CountryID" integer,
    "BaseCurrencyID" integer,
    "LanguageID" integer,
    "RegistraionNo" character varying(50),
    "RegistrationDate" timestamp without time zone,
    "ExpiryDate" timestamp without time zone,
    "Address" character varying(500),
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "CreatedBy" bigint,
    "UpdatedBy" bigint,
    "TimeStamps" timestamp without time zone,
    "StatusID" smallint
);


ALTER TABLE mutual."Companies" OWNER TO postgres;

--
-- TOC entry 392 (class 1259 OID 29082)
-- Name: CompanyCurrencyMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."CompanyCurrencyMaps" (
    "CompanyID" integer NOT NULL,
    "CurrencyID" integer NOT NULL,
    "ExchangeRate" numeric(18,3),
    "UpdatedDate" timestamp without time zone
);


ALTER TABLE mutual."CompanyCurrencyMaps" OWNER TO postgres;

--
-- TOC entry 393 (class 1259 OID 29085)
-- Name: CompanyGroups; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."CompanyGroups" (
    "CompanyGroupID" integer NOT NULL,
    "GroupName" character varying(50)
);


ALTER TABLE mutual."CompanyGroups" OWNER TO postgres;

--
-- TOC entry 394 (class 1259 OID 29088)
-- Name: CompanySectors; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."CompanySectors" (
    "CompanySectorID" integer NOT NULL,
    "CompanySectorName" character varying(100)
);


ALTER TABLE mutual."CompanySectors" OWNER TO postgres;

--
-- TOC entry 395 (class 1259 OID 29091)
-- Name: CompanyStatuses; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."CompanyStatuses" (
    "CompanyStatusID" smallint NOT NULL,
    "StatusName" character varying(50)
);


ALTER TABLE mutual."CompanyStatuses" OWNER TO postgres;

--
-- TOC entry 396 (class 1259 OID 29094)
-- Name: CompanySubSectors; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."CompanySubSectors" (
    "CompanySubSectorID" integer NOT NULL,
    "CompanySectorID" integer,
    "SubSectorName" character varying(100)
);


ALTER TABLE mutual."CompanySubSectors" OWNER TO postgres;

--
-- TOC entry 397 (class 1259 OID 29097)
-- Name: CompanyTypes; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."CompanyTypes" (
    "CompanyTypeID" smallint NOT NULL,
    "CompanyTypeName" character varying(100)
);


ALTER TABLE mutual."CompanyTypes" OWNER TO postgres;

--
-- TOC entry 398 (class 1259 OID 29100)
-- Name: Contacts; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Contacts" (
    "ContactIID" bigint NOT NULL,
    "LoginID" bigint,
    "TitleID" bigint,
    "SupplierID" bigint,
    "CustomerID" bigint,
    "FirstName" character varying(255),
    "MiddleName" character varying(255),
    "LastName" character varying(255),
    "Description" character varying(1000),
    "BuildingNo" character varying(1000),
    "Floor" character varying(20),
    "Flat" character varying(1000),
    "Block" character varying(1000),
    "AddressName" character varying(500),
    "AddressLine1" character varying(500),
    "AddressLine2" character varying(500),
    "State" character varying(100),
    "City" character varying(100),
    "CountryID" bigint,
    "PostalCode" character varying(100),
    "Street" character varying(50),
    "TelephoneCode" character varying(50),
    "MobileNo1" character varying(50),
    "MobileNo2" character varying(20),
    "PhoneNo1" character varying(50),
    "PhoneNo2" character varying(50),
    "PassportNumber" character varying(100),
    "CivilIDNumber" character varying(100),
    "PassportIssueCountryID" bigint,
    "AlternateEmailID1" character varying(50),
    "AlternateEmailID2" character varying(50),
    "WebsiteURL1" character varying(100),
    "WebsiteURL2" character varying(100),
    "IsBillingAddress" boolean,
    "IsShippingAddress" boolean,
    "Latitude" character varying(50),
    "Longitude" character varying(50),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "AreaID" integer,
    "Avenue" character varying(20),
    "District" character varying(200),
    "LandMark" character varying(200),
    "CityID" integer,
    "StatusID" integer,
    "IntlCity" character varying(200),
    "IntlArea" character varying(200),
    "LocationID" integer,
    "LocationName" character varying(200),
    "BranchID" bigint,
    "DealerName" character varying(1000)
);


ALTER TABLE mutual."Contacts" OWNER TO postgres;

--
-- TOC entry 399 (class 1259 OID 29105)
-- Name: ContentTypes; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."ContentTypes" (
    "ContentTypeID" integer NOT NULL,
    "ContentName" character varying(50)
);


ALTER TABLE mutual."ContentTypes" OWNER TO postgres;

--
-- TOC entry 400 (class 1259 OID 29108)
-- Name: Countries; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Countries" (
    "CountryID" integer NOT NULL,
    "CountryName" character varying(50),
    "TwoLetterCode" character varying(2),
    "ThreeLetterCode" character varying(3),
    "CurrencyID" integer,
    "LanguageID" integer,
    "Nationality" character varying(50)
);


ALTER TABLE mutual."Countries" OWNER TO postgres;

--
-- TOC entry 401 (class 1259 OID 29111)
-- Name: CroppingResolutions; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."CroppingResolutions" (
    "ResolutionID" integer NOT NULL,
    "Description" character varying(100),
    "Type" character varying(10),
    "CroppingWidth" integer,
    "CroppingHeight" integer
);


ALTER TABLE mutual."CroppingResolutions" OWNER TO postgres;

--
-- TOC entry 402 (class 1259 OID 29114)
-- Name: Cultures; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Cultures" (
    "CultureID" smallint NOT NULL,
    "CultureCode" character varying(50),
    "CultureName" character varying(100)
);


ALTER TABLE mutual."Cultures" OWNER TO postgres;

--
-- TOC entry 403 (class 1259 OID 29117)
-- Name: Currencies; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Currencies" (
    "CurrencyID" integer NOT NULL,
    "CompanyID" integer,
    "ISOCode" character varying(20),
    "AnsiCode" character varying(20),
    "NumericCode" integer,
    "Name" character varying(100),
    "Symbol" character varying(5),
    "DecimalPrecisions" smallint,
    "ExchangeRate" numeric(18,3),
    "IsEnabled" boolean,
    "DisplayCode" character varying(20)
);


ALTER TABLE mutual."Currencies" OWNER TO postgres;

--
-- TOC entry 404 (class 1259 OID 29120)
-- Name: CustomerCardLogs; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."CustomerCardLogs" (
    "CustomerCardLogIID" bigint NOT NULL,
    "CustomerCardID" bigint,
    "ReferenceID" bigint,
    "TransactionDate" timestamp without time zone,
    "Points" numeric(18,3),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone
);


ALTER TABLE mutual."CustomerCardLogs" OWNER TO postgres;

--
-- TOC entry 405 (class 1259 OID 29123)
-- Name: CustomerCards; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."CustomerCards" (
    "CustomerCardIID" bigint NOT NULL,
    "CardTypeID" integer,
    "LoginID" bigint,
    "CustomerID" bigint,
    "CardNumber" character varying(50),
    "Description" character varying(500),
    "ExternalCode1" character varying(50),
    "ExternalCode2" character varying(50),
    "CreatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdateBy" integer,
    "UpdatedDate" timestamp without time zone,
    "IsActive" boolean
);


ALTER TABLE mutual."CustomerCards" OWNER TO postgres;

--
-- TOC entry 406 (class 1259 OID 29128)
-- Name: CustomerGroups; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."CustomerGroups" (
    "CustomerGroupIID" bigint NOT NULL,
    "GroupName" character varying(50),
    "PointLimit" numeric(18,3),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."CustomerGroups" OWNER TO postgres;

--
-- TOC entry 407 (class 1259 OID 29131)
-- Name: CustomerSettings; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."CustomerSettings" (
    "CustomerSettingIID" bigint NOT NULL,
    "CustomerID" bigint,
    "CurrentLoyaltyPoints" numeric(18,3),
    "TotalLoyaltyPoints" numeric(18,3),
    "IsVerified" boolean,
    "IsConfirmed" boolean,
    "IsBlocked" boolean,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."CustomerSettings" OWNER TO postgres;

--
-- TOC entry 408 (class 1259 OID 29134)
-- Name: CustomerStatuses; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."CustomerStatuses" (
    "CustomerStatusID" smallint NOT NULL,
    "StatusName" character varying(50)
);


ALTER TABLE mutual."CustomerStatuses" OWNER TO postgres;

--
-- TOC entry 409 (class 1259 OID 29137)
-- Name: CustomerSupplierMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."CustomerSupplierMaps" (
    "CustomerSupplierMapIID" bigint NOT NULL,
    "CustomerID" bigint,
    "SupplierID" bigint,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."CustomerSupplierMaps" OWNER TO postgres;

--
-- TOC entry 410 (class 1259 OID 29140)
-- Name: DepartmentStatuses; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."DepartmentStatuses" (
    "DepartmentStatusID" smallint NOT NULL,
    "StatusName" character varying(50)
);


ALTER TABLE mutual."DepartmentStatuses" OWNER TO postgres;

--
-- TOC entry 411 (class 1259 OID 29143)
-- Name: Departments; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Departments" (
    "DepartmentID" bigint NOT NULL,
    "CompanyID" integer,
    "DepartmentName" character varying(50),
    "Logo" character varying(500),
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "CreatedBy" bigint,
    "UpdatedBy" bigint,
    "TimeStamps" timestamp without time zone,
    "StatusID" smallint
);


ALTER TABLE mutual."Departments" OWNER TO postgres;

--
-- TOC entry 412 (class 1259 OID 29148)
-- Name: DeviceTypes; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."DeviceTypes" (
    "DeviceTypeID" smallint NOT NULL,
    "TypeName" character varying(50)
);


ALTER TABLE mutual."DeviceTypes" OWNER TO postgres;

--
-- TOC entry 413 (class 1259 OID 29151)
-- Name: DocumentReferenceStatusMap; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."DocumentReferenceStatusMap" (
    "DocumentReferenceStatusMapID" bigint NOT NULL,
    "ReferenceTypeID" integer,
    "DocumentStatusID" bigint NOT NULL
);


ALTER TABLE mutual."DocumentReferenceStatusMap" OWNER TO postgres;

--
-- TOC entry 414 (class 1259 OID 29154)
-- Name: DocumentReferenceTypes; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."DocumentReferenceTypes" (
    "ReferenceTypeID" integer NOT NULL,
    "InventoryTypeName" character varying(50),
    "System" character varying(20)
);


ALTER TABLE mutual."DocumentReferenceTypes" OWNER TO postgres;

--
-- TOC entry 415 (class 1259 OID 29157)
-- Name: DocumentStatuses; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."DocumentStatuses" (
    "DocumentStatusID" bigint NOT NULL,
    "StatusName" character varying(50),
    "IsEditable" boolean
);


ALTER TABLE mutual."DocumentStatuses" OWNER TO postgres;

--
-- TOC entry 416 (class 1259 OID 29160)
-- Name: DocumentTypeTransactionNumbers; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."DocumentTypeTransactionNumbers" (
    "DocumentTypeID" integer NOT NULL,
    "Year" integer NOT NULL,
    "Month" integer NOT NULL,
    "LastTransactionNo" bigint
);


ALTER TABLE mutual."DocumentTypeTransactionNumbers" OWNER TO postgres;

--
-- TOC entry 417 (class 1259 OID 29163)
-- Name: DocumentTypeTypeMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."DocumentTypeTypeMaps" (
    "DocumentTypeTypeMapIID" bigint NOT NULL,
    "DocumentTypeID" integer,
    "DocumentTypeMapID" integer,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."DocumentTypeTypeMaps" OWNER TO postgres;

--
-- TOC entry 418 (class 1259 OID 29166)
-- Name: DocumentTypes; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."DocumentTypes" (
    "DocumentTypeID" integer NOT NULL,
    "ReferenceTypeID" integer,
    "TransactionTypeName" character varying(50),
    "System" character varying(20),
    "TransactionNoPrefix" character varying(50),
    "LastTransactionNo" bigint,
    "CreatedDate" date,
    "UpdatedDate" date,
    "CreatedBy" bigint,
    "UpdatedBy" bigint,
    "TimeStamps" timestamp without time zone,
    "CompanyID" integer,
    "TransactionSequenceType" integer,
    "TaxTemplateID" integer,
    "IgnoreInventoryCheck" boolean,
    "WorkflowID" bigint
);


ALTER TABLE mutual."DocumentTypes" OWNER TO postgres;

--
-- TOC entry 419 (class 1259 OID 29169)
-- Name: EntitlementMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."EntitlementMaps" (
    "EntitlementMapIID" bigint NOT NULL,
    "ReferenceID" bigint,
    "IsLocked" boolean,
    "EntitlementAmount" numeric(18,3),
    "EntitlementDays" smallint,
    "EntitlementID" smallint,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."EntitlementMaps" OWNER TO postgres;

--
-- TOC entry 420 (class 1259 OID 29172)
-- Name: EntityProperties; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."EntityProperties" (
    "EntityPropertyIID" bigint NOT NULL,
    "EntityPropertyTypeID" integer,
    "PropertyName" character varying(50),
    "PropertyDescription" character varying(100),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."EntityProperties" OWNER TO postgres;

--
-- TOC entry 421 (class 1259 OID 29175)
-- Name: EntityPropertyMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."EntityPropertyMaps" (
    "EntityPropertyMapIID" bigint NOT NULL,
    "EntityTypeID" smallint,
    "EntityPropertyTypeID" integer,
    "EntityPropertyID" bigint,
    "ReferenceID" bigint,
    "Sequence" smallint,
    "Value1" character varying(250),
    "Value2" character varying(250),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."EntityPropertyMaps" OWNER TO postgres;

--
-- TOC entry 422 (class 1259 OID 29180)
-- Name: EntityPropertyTypes; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."EntityPropertyTypes" (
    "EntityPropertyTypeID" integer NOT NULL,
    "EntityPropertyTypeName" character varying(150)
);


ALTER TABLE mutual."EntityPropertyTypes" OWNER TO postgres;

--
-- TOC entry 423 (class 1259 OID 29183)
-- Name: EntityTypeEntitlements; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."EntityTypeEntitlements" (
    "EntitlementID" smallint NOT NULL,
    "EntitlementName" character varying(50),
    "EntityTypeID" integer
);


ALTER TABLE mutual."EntityTypeEntitlements" OWNER TO postgres;

--
-- TOC entry 424 (class 1259 OID 29186)
-- Name: EntityTypePaymentMethodMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."EntityTypePaymentMethodMaps" (
    "EntityTypePaymentMethodMapIID" bigint NOT NULL,
    "EntityTypeID" integer,
    "PaymentMethodID" smallint,
    "ReferenceID" bigint,
    "EntityPropertyID" bigint,
    "EntityPropertyTypeID" integer,
    "AccountName" character varying(50),
    "AccountID" character varying(50),
    "BankName" character varying(50),
    "BankBranch" character varying(50),
    "IBANCode" character varying(50),
    "SWIFTCode" character varying(50),
    "IFSCCode" character varying(50),
    "NameOnCheque" character varying(50),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."EntityTypePaymentMethodMaps" OWNER TO postgres;

--
-- TOC entry 425 (class 1259 OID 29189)
-- Name: EntityTypeRelationMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."EntityTypeRelationMaps" (
    "EntityTypeRelationMapsIID" bigint NOT NULL,
    "FromEntityTypeID" integer,
    "ToEntityTypeID" integer,
    "FromRelationID" bigint,
    "ToRelationID" bigint,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."EntityTypeRelationMaps" OWNER TO postgres;

--
-- TOC entry 426 (class 1259 OID 29192)
-- Name: EntityTypes; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."EntityTypes" (
    "EntityTypeID" integer NOT NULL,
    "EntityName" character varying(150)
);


ALTER TABLE mutual."EntityTypes" OWNER TO postgres;

--
-- TOC entry 427 (class 1259 OID 29195)
-- Name: Genders; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Genders" (
    "GenderID" smallint NOT NULL,
    "Description" character varying(50)
);


ALTER TABLE mutual."Genders" OWNER TO postgres;

--
-- TOC entry 428 (class 1259 OID 29198)
-- Name: GeneralTags; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."GeneralTags" (
    "GeneralTagID" bigint NOT NULL,
    "TagType" character varying(20),
    "TagName" character varying(50)
);


ALTER TABLE mutual."GeneralTags" OWNER TO postgres;

--
-- TOC entry 429 (class 1259 OID 29201)
-- Name: GeoLocationLogs; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."GeoLocationLogs" (
    "GeoLocationLogIID" bigint NOT NULL,
    "Type" character varying(50),
    "Latitude" character varying(50),
    "Longitude" character varying(50),
    "ReferenceID1" character varying(50),
    "ReferenceID2" character varying(50),
    "ReferenceID3" character varying(50),
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."GeoLocationLogs" OWNER TO postgres;

--
-- TOC entry 430 (class 1259 OID 29204)
-- Name: ImageTypes; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."ImageTypes" (
    "ImageTypeID" smallint NOT NULL,
    "TypeName" character varying(50)
);


ALTER TABLE mutual."ImageTypes" OWNER TO postgres;

--
-- TOC entry 431 (class 1259 OID 29207)
-- Name: IndustryTypes; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."IndustryTypes" (
    "IndustryTypeID" integer NOT NULL,
    "IndustryTypeName" character varying(50)
);


ALTER TABLE mutual."IndustryTypes" OWNER TO postgres;

--
-- TOC entry 432 (class 1259 OID 29210)
-- Name: Landmarks; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Landmarks" (
    "LandmarkID" integer NOT NULL,
    "LandmarkDescription" character varying(500),
    "LocationID" integer,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."Landmarks" OWNER TO postgres;

--
-- TOC entry 433 (class 1259 OID 29215)
-- Name: Languages; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Languages" (
    "LanguageID" integer NOT NULL,
    "Language" character varying(50),
    "LanguageCodeTwoLetter" character varying(2),
    "LanguageCodeThreeLetter" character varying(3),
    "CultureID" smallint,
    "CountryID" integer,
    "IsEnabled" boolean
);


ALTER TABLE mutual."Languages" OWNER TO postgres;

--
-- TOC entry 434 (class 1259 OID 29218)
-- Name: LocationCultureDatas; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."LocationCultureDatas" (
    "LocationID" integer NOT NULL,
    "CultureID" smallint NOT NULL,
    "LocationName" character varying(100)
);


ALTER TABLE mutual."LocationCultureDatas" OWNER TO postgres;

--
-- TOC entry 435 (class 1259 OID 29221)
-- Name: Locations; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Locations" (
    "LocationID" integer NOT NULL,
    "LocationName" character varying(100),
    "AreaID" integer,
    "ParentLocationID" integer,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."Locations" OWNER TO postgres;

--
-- TOC entry 436 (class 1259 OID 29224)
-- Name: LoyaltyPoints; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."LoyaltyPoints" (
    "LoyaltyPointIID" bigint NOT NULL,
    "TotalPoint" numeric(18,3),
    "CurrentPoint" numeric(18,3),
    "Points" numeric(18,3),
    "RemainingPoints" numeric(18,0),
    "CustomerID" bigint,
    "CardNumber" character varying(50),
    "MobileNumber" character varying(50),
    "CustomerCardID" bigint,
    "CreatedBy" bigint,
    "UpdatedBy" bigint,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."LoyaltyPoints" OWNER TO postgres;

--
-- TOC entry 437 (class 1259 OID 29227)
-- Name: MaritalStatuses; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."MaritalStatuses" (
    "MaritalStatusID" integer NOT NULL,
    "StatusName" character varying(50)
);


ALTER TABLE mutual."MaritalStatuses" OWNER TO postgres;

--
-- TOC entry 438 (class 1259 OID 29230)
-- Name: MessageTemplateTypes; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."MessageTemplateTypes" (
    "TemplateTypeId" smallint NOT NULL,
    "TypeName" character varying(50)
);


ALTER TABLE mutual."MessageTemplateTypes" OWNER TO postgres;

--
-- TOC entry 439 (class 1259 OID 29233)
-- Name: MessageTemplates; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."MessageTemplates" (
    "TemplateID" bigint NOT NULL,
    "TemplateTypeID" smallint,
    "Name" character varying(50),
    "Description" character varying(1000),
    "Template" character varying
);


ALTER TABLE mutual."MessageTemplates" OWNER TO postgres;

--
-- TOC entry 440 (class 1259 OID 29238)
-- Name: NoOfEmployees; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."NoOfEmployees" (
    "NoOfEmployeeID" smallint NOT NULL,
    "NoOfEmployeeName" character varying(100)
);


ALTER TABLE mutual."NoOfEmployees" OWNER TO postgres;

--
-- TOC entry 441 (class 1259 OID 29241)
-- Name: PaymentGroupPaymentTypeMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."PaymentGroupPaymentTypeMaps" (
    "PaymentGroupID" integer NOT NULL,
    "PaymentMethodID" smallint NOT NULL
);


ALTER TABLE mutual."PaymentGroupPaymentTypeMaps" OWNER TO postgres;

--
-- TOC entry 442 (class 1259 OID 29244)
-- Name: PaymentGroups; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."PaymentGroups" (
    "PaymentGroupID" integer NOT NULL,
    "SiteID" integer,
    "IsCustomerBlocked" boolean,
    "IsLocal" boolean,
    "IsDigitalCart" boolean,
    "CreatedData" timestamp without time zone,
    "CreatedBy" bigint,
    "UpdatedOn" timestamp without time zone,
    "UpdatedBy" bigint,
    "Description" character varying(200)
);


ALTER TABLE mutual."PaymentGroups" OWNER TO postgres;

--
-- TOC entry 443 (class 1259 OID 29247)
-- Name: PaymentMethodCultureDatas; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."PaymentMethodCultureDatas" (
    "PaymentMethodID" smallint NOT NULL,
    "CultureID" smallint NOT NULL,
    "PaymentMethod" character varying(50),
    "Description" character varying(100),
    "ImageName" character varying(50),
    "DisplayName" character varying(100)
);


ALTER TABLE mutual."PaymentMethodCultureDatas" OWNER TO postgres;

--
-- TOC entry 444 (class 1259 OID 29250)
-- Name: PaymentMethodSiteMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."PaymentMethodSiteMaps" (
    "SiteID" integer NOT NULL,
    "PaymentMethodID" smallint NOT NULL,
    "SortOrder" integer,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."PaymentMethodSiteMaps" OWNER TO postgres;

--
-- TOC entry 445 (class 1259 OID 29253)
-- Name: PaymentMethods; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."PaymentMethods" (
    "PaymentMethodID" smallint NOT NULL,
    "PaymentMethod" character varying(50),
    "Description" character varying(100),
    "ImageName" character varying(50),
    "IsVirtual" boolean,
    "IsActive" boolean DEFAULT true,
    "ShowIfZero" boolean,
    "AppID" character varying(20),
    "ServiceCharge" numeric(18,3),
    "DisplayName" character varying(100)
);


ALTER TABLE mutual."PaymentMethods" OWNER TO postgres;

--
-- TOC entry 446 (class 1259 OID 29257)
-- Name: Relegions; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Relegions" (
    "RelegionID" smallint NOT NULL,
    "RelegionName" character varying(50)
);


ALTER TABLE mutual."Relegions" OWNER TO postgres;

--
-- TOC entry 447 (class 1259 OID 29260)
-- Name: SeoMetadataCultureDatas; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."SeoMetadataCultureDatas" (
    "CultureID" smallint NOT NULL,
    "SEOMetadataID" bigint NOT NULL,
    "PageTitle" character varying(900),
    "MetaKeywords" character varying(900),
    "MetaDescription" character varying(900),
    "UrlKey" character varying(100),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."SeoMetadataCultureDatas" OWNER TO postgres;

--
-- TOC entry 448 (class 1259 OID 29265)
-- Name: SeoMetadatas; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."SeoMetadatas" (
    "SEOMetadataIID" bigint NOT NULL,
    "PageTitle" character varying(900),
    "MetaKeywords" character varying(900),
    "MetaDescription" character varying(900),
    "UrlKey" character varying(900),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."SeoMetadatas" OWNER TO postgres;

--
-- TOC entry 449 (class 1259 OID 29270)
-- Name: SiteCountryMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."SiteCountryMaps" (
    "SiteCountryMapIID" integer NOT NULL,
    "SiteID" integer NOT NULL,
    "CountryID" integer NOT NULL
);


ALTER TABLE mutual."SiteCountryMaps" OWNER TO postgres;

--
-- TOC entry 450 (class 1259 OID 29273)
-- Name: SocialMediaAccountTypes; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."SocialMediaAccountTypes" (
    "SocialMediaAccountTypeID" smallint NOT NULL,
    "AccountTypeName" character varying(100)
);


ALTER TABLE mutual."SocialMediaAccountTypes" OWNER TO postgres;

--
-- TOC entry 451 (class 1259 OID 29276)
-- Name: Statuses; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Statuses" (
    "StatusID" smallint NOT NULL,
    "StatusName" character varying(50)
);


ALTER TABLE mutual."Statuses" OWNER TO postgres;

--
-- TOC entry 452 (class 1259 OID 29279)
-- Name: StatusesCultureDatas; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."StatusesCultureDatas" (
    "CultureID" smallint NOT NULL,
    "StatusID" smallint NOT NULL,
    "StatusName" character varying(50)
);


ALTER TABLE mutual."StatusesCultureDatas" OWNER TO postgres;

--
-- TOC entry 453 (class 1259 OID 29282)
-- Name: SupplierAddInfoTags; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."SupplierAddInfoTags" (
    "SupplierAddInfoTagIID" bigint NOT NULL,
    "GeneralTagID" bigint
);


ALTER TABLE mutual."SupplierAddInfoTags" OWNER TO postgres;

--
-- TOC entry 454 (class 1259 OID 29285)
-- Name: SupplierAdditioanInfos; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."SupplierAdditioanInfos" (
    "SupplierAdditioanInfoIID" bigint NOT NULL,
    "SupplierID" bigint,
    "ContactPersonFirstName" character varying(200),
    "ContactPersonMiddleName" character varying(200),
    "ContactPersonLastName" character varying(200),
    "ContactPersonEmailID" character varying(50),
    "ContactPersonalWhatsappNumber" character varying(25),
    "ContactPersonalPhoto" character varying(500),
    "CompanyName" character varying(100),
    "CompanyPhoneNumber" character varying(200),
    "CompanyWhatsappNumber" character varying(25),
    "RegistrationNumber" character varying(50),
    "NumberOfEmployeesID" smallint,
    "CompanyLogo" character varying(500),
    "CompanyTypeID" smallint,
    "SectorID" integer,
    "SubSectorID" integer,
    "YearEstblished" timestamp without time zone,
    "CompanyAddress1" character varying(200),
    "CompanyAddress2" character varying(200),
    "CompanyCountryID" integer,
    "AreaID" integer,
    "CityID" integer,
    "LocationID" integer,
    "ZipPostalCode" character varying(50),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "CompanyEmailID" character varying(50),
    "PhoneNumber" character varying(50),
    "Latitude" character varying(50),
    "Longitude" character varying(50),
    "AddressLine1" character varying(500)
);


ALTER TABLE mutual."SupplierAdditioanInfos" OWNER TO postgres;

--
-- TOC entry 455 (class 1259 OID 29290)
-- Name: SupplierBusinessTypeMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."SupplierBusinessTypeMaps" (
    "SupplierID" bigint NOT NULL,
    "BusinessTypeID" integer NOT NULL,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone
);


ALTER TABLE mutual."SupplierBusinessTypeMaps" OWNER TO postgres;

--
-- TOC entry 456 (class 1259 OID 29293)
-- Name: SupplierCountryMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."SupplierCountryMaps" (
    "SupplierID" bigint NOT NULL,
    "CountryID" integer NOT NULL,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone
);


ALTER TABLE mutual."SupplierCountryMaps" OWNER TO postgres;

--
-- TOC entry 457 (class 1259 OID 29296)
-- Name: SupplierGroups; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."SupplierGroups" (
    "SupplierGroupID" integer NOT NULL,
    "GroupName" character varying(100),
    "PointLimit" numeric(18,3),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."SupplierGroups" OWNER TO postgres;

--
-- TOC entry 458 (class 1259 OID 29299)
-- Name: SupplierImageMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."SupplierImageMaps" (
    "SupplierImageMapIID" bigint NOT NULL,
    "SupplierID" bigint,
    "ImageTypeID" smallint,
    "ImageFile" character varying,
    "ImageName" character varying(500)
);


ALTER TABLE mutual."SupplierImageMaps" OWNER TO postgres;

--
-- TOC entry 459 (class 1259 OID 29304)
-- Name: SupplierLanguageMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."SupplierLanguageMaps" (
    "SupplierID" bigint NOT NULL,
    "LanguageID" integer NOT NULL,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "CreatedBy" integer,
    "UpdatedBy" integer
);


ALTER TABLE mutual."SupplierLanguageMaps" OWNER TO postgres;

--
-- TOC entry 460 (class 1259 OID 29307)
-- Name: SupplierProductFamilyMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."SupplierProductFamilyMaps" (
    "SupplierID" bigint NOT NULL,
    "ProductFamilyID" bigint NOT NULL,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone
);


ALTER TABLE mutual."SupplierProductFamilyMaps" OWNER TO postgres;

--
-- TOC entry 461 (class 1259 OID 29310)
-- Name: SupplierSocialAccountMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."SupplierSocialAccountMaps" (
    "SupplierSocialAccountMapIID" bigint NOT NULL,
    "SupplierID" bigint,
    "SocialMediaAccontTypeID" smallint,
    "AccountID" character varying(100),
    "AdditionalInfo" character varying(500)
);


ALTER TABLE mutual."SupplierSocialAccountMaps" OWNER TO postgres;

--
-- TOC entry 462 (class 1259 OID 29315)
-- Name: SupplierStatuses; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."SupplierStatuses" (
    "SupplierStatusID" smallint NOT NULL,
    "StatusName" character varying(50)
);


ALTER TABLE mutual."SupplierStatuses" OWNER TO postgres;

--
-- TOC entry 463 (class 1259 OID 29318)
-- Name: SupplierTagMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."SupplierTagMaps" (
    "SupplierTagMapIID" bigint NOT NULL,
    "SupplierTagID" bigint,
    "SupplierID" bigint,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "CompanyID" integer
);


ALTER TABLE mutual."SupplierTagMaps" OWNER TO postgres;

--
-- TOC entry 464 (class 1259 OID 29321)
-- Name: SupplierTags; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."SupplierTags" (
    "SupplierTagIID" bigint NOT NULL,
    "TagName" character varying(50),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone
);


ALTER TABLE mutual."SupplierTags" OWNER TO postgres;

--
-- TOC entry 465 (class 1259 OID 29324)
-- Name: Suppliers; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Suppliers" (
    "SupplierIID" bigint NOT NULL,
    "CompanyID" integer,
    "LoginID" bigint,
    "SupplierCode" character varying(50),
    "TitleID" bigint,
    "FirstName" character varying(255),
    "MiddleName" character varying(255),
    "LastName" character varying(255),
    "VendorCR" character varying(50),
    "CRExpiry" date,
    "VendorNickName" character varying(255),
    "CompanyLocation" character varying(255),
    "StatusID" smallint,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdateDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "EmployeeID" bigint,
    "IsMarketPlace" boolean,
    "BranchID" bigint,
    "BlockedBranchID" bigint,
    "Profit" numeric(18,3),
    "AliasID" integer,
    "ReturnMethodID" integer,
    "ReceivingMethodID" integer,
    "Telephone" character varying(50),
    "SupplierEmail" character varying(100),
    "WebSitePageID" bigint,
    "MobileAppPageID" bigint,
    "LogoFile" character varying(600),
    "IsVerified" boolean,
    "SupplierGroupID" integer,
    "EnableEmailSubscriptions" boolean,
    "Description" character varying,
    "DescriptionTr" character varying
);


ALTER TABLE mutual."Suppliers" OWNER TO postgres;

--
-- TOC entry 466 (class 1259 OID 29329)
-- Name: Titles; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Titles" (
    "TitleID" smallint NOT NULL,
    "TitleName" character varying(50)
);


ALTER TABLE mutual."Titles" OWNER TO postgres;

--
-- TOC entry 467 (class 1259 OID 29332)
-- Name: UserDeviceChannelMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."UserDeviceChannelMaps" (
    "UserDeviceChannelMapIID" bigint NOT NULL,
    "UserDeviceMapID" bigint,
    "ChannelType" character varying(50),
    "ChannelName" character varying(500),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone
);


ALTER TABLE mutual."UserDeviceChannelMaps" OWNER TO postgres;

--
-- TOC entry 468 (class 1259 OID 29337)
-- Name: UserDeviceMaps; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."UserDeviceMaps" (
    "UserDeviceMapIID" bigint NOT NULL,
    "LoginID" bigint,
    "DeviceToken" character varying(200),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "IsActive" boolean,
    "RequestContentID" bigint,
    "DeviceDetails" character varying(50),
    "OSDetails" character varying(50),
    "IPAddress" character varying(50),
    "DeviceType" character varying(25),
    "AppVersion" character varying(50)
);


ALTER TABLE mutual."UserDeviceMaps" OWNER TO postgres;

--
-- TOC entry 469 (class 1259 OID 29340)
-- Name: VehicleOwnershipTypes; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."VehicleOwnershipTypes" (
    "VehicleOwnershipTypeID" smallint NOT NULL,
    "OwnershipTypeName" character varying(50),
    "Description" character varying(100),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."VehicleOwnershipTypes" OWNER TO postgres;

--
-- TOC entry 470 (class 1259 OID 29343)
-- Name: VehicleTypes; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."VehicleTypes" (
    "VehicleTypeID" smallint NOT NULL,
    "VehicleTypeName" character varying(50),
    "Capacity" character varying(50),
    "Dimensions" character varying(100),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE mutual."VehicleTypes" OWNER TO postgres;

--
-- TOC entry 471 (class 1259 OID 29346)
-- Name: Vehicles; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Vehicles" (
    "VehicleIID" bigint NOT NULL,
    "VehicleTypeID" smallint,
    "VehicleOwnershipTypeID" smallint,
    "RegistrationName" character varying(50),
    "VehicleCode" character varying(20),
    "Description" character varying(100),
    "RegistrationNo" character varying(50),
    "PurchaseDate" timestamp without time zone,
    "RegistrationExpire" timestamp without time zone,
    "InsuranceExpire" timestamp without time zone,
    "RigistrationCityID" integer,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "CompanyID" integer,
    "RigistrationCountryID" integer
);


ALTER TABLE mutual."Vehicles" OWNER TO postgres;

--
-- TOC entry 472 (class 1259 OID 29349)
-- Name: WarehouseStatuses; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."WarehouseStatuses" (
    "WarehouseStatusID" smallint NOT NULL,
    "StatusName" character varying(50)
);


ALTER TABLE mutual."WarehouseStatuses" OWNER TO postgres;

--
-- TOC entry 473 (class 1259 OID 29352)
-- Name: Warehouses; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Warehouses" (
    "WarehouseID" bigint NOT NULL,
    "WarehouseName" character varying(50),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "StatusID" smallint,
    "CompanyID" integer
);


ALTER TABLE mutual."Warehouses" OWNER TO postgres;

--
-- TOC entry 474 (class 1259 OID 29355)
-- Name: Zones; Type: TABLE; Schema: mutual; Owner: postgres
--

CREATE TABLE mutual."Zones" (
    "ZoneID" smallint NOT NULL,
    "ZoneName" character varying(50),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "CompanyID" integer,
    "CountryID" integer
);


ALTER TABLE mutual."Zones" OWNER TO postgres;

--
-- TOC entry 475 (class 1259 OID 29358)
-- Name: customersearchview; Type: VIEW; Schema: mutual; Owner: postgres
--

CREATE VIEW mutual.customersearchview AS
 SELECT "CustomerIID" AS customeriid,
    "LoginID" AS loginid,
    "TitleID" AS titleid,
    "GroupID" AS groupid,
    "FirstName" AS firstname,
    "MiddleName" AS middlename,
    "LastName" AS lastname,
    "IsOfflineCustomer" AS isofflinecustomer,
    "IsDifferentBillingAddress" AS isdifferentbillingaddress,
    "IsTermsAndConditions" AS istermsandconditions,
    "IsSubscribeForNewsLetter" AS issubscribefornewsletter,
    "StatusID" AS statusid,
    "CivilIDNumber" AS civilidnumber,
    "PassportIssueCountryID" AS passportissuecountryid,
    "CustomerCR" AS customercr,
    "CRExpiryDate" AS crexpirydate,
    "PassportNumber" AS passportnumber,
    "ParentCustomerID" AS parentcustomerid,
    "CreatedBy" AS createdby,
    "UpdatedBy" AS updatedby,
    "CreatedDate" AS createddate,
    "UpdatedDate" AS updateddate,
    "TimeStamps" AS timestamps,
    "HowKnowOptionID" AS howknowoptionid,
    "HowKnowText" AS howknowtext,
    "CountryID" AS countryid,
    "Telephone" AS telephone,
    "ProductManagerID" AS productmanagerid,
    "IsMigrated" AS ismigrated,
    "CompanyID" AS companyid,
    "CustomerCode" AS customercode,
    "CustomerEmail" AS customeremail,
    "ShareHolderID" AS shareholderid,
    "CustomerAddress" AS customeraddress,
    "AddressLatitude" AS addresslatitude,
    "AddressLongitude" AS addresslongitude,
    "GenderID" AS genderid,
    "DefaultBranchID" AS defaultbranchid,
    "IsVerified" AS isverified,
    "CompanyName" AS companyname,
    "Website" AS website,
    "AppID" AS appid,
    "LoyaltyGroupID" AS loyaltygroupid,
    "DesignationID" AS designationid,
    "Landmark" AS landmark,
    "DateOfBirth" AS dateofbirth,
    "DealerName" AS dealername,
    "PostalCode" AS postalcode,
    "NationalityID" AS nationalityid,
    "OtherCountry" AS othercountry
   FROM mutual."Customers";


ALTER VIEW mutual.customersearchview OWNER TO postgres;

--
-- TOC entry 476 (class 1259 OID 29363)
-- Name: inventories; Type: TABLE; Schema: public; Owner: testuser
--

CREATE TABLE public.inventories (
    id bigint NOT NULL,
    product_name character varying(255),
    brand_name character varying(255),
    store_name character varying(255),
    city character varying(255),
    locality character varying(255),
    quantity integer,
    price numeric(10,2),
    created_at timestamp without time zone,
    updated_at timestamp without time zone
);


ALTER TABLE public.inventories OWNER TO testuser;

--
-- TOC entry 477 (class 1259 OID 29368)
-- Name: inventories_id_seq; Type: SEQUENCE; Schema: public; Owner: testuser
--

CREATE SEQUENCE public.inventories_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.inventories_id_seq OWNER TO testuser;

--
-- TOC entry 6738 (class 0 OID 0)
-- Dependencies: 477
-- Name: inventories_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testuser
--

ALTER SEQUENCE public.inventories_id_seq OWNED BY public.inventories.id;


--
-- TOC entry 478 (class 1259 OID 29369)
-- Name: user_sessions; Type: TABLE; Schema: public; Owner: testuser
--

CREATE TABLE public.user_sessions (
    id integer NOT NULL,
    user_id bigint NOT NULL,
    session_id character varying(255) NOT NULL,
    ip_address character varying(45),
    is_active boolean,
    created_at timestamp without time zone,
    last_activity timestamp without time zone
);


ALTER TABLE public.user_sessions OWNER TO testuser;

--
-- TOC entry 479 (class 1259 OID 29372)
-- Name: user_sessions_id_seq; Type: SEQUENCE; Schema: public; Owner: testuser
--

CREATE SEQUENCE public.user_sessions_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;


ALTER SEQUENCE public.user_sessions_id_seq OWNER TO testuser;

--
-- TOC entry 6739 (class 0 OID 0)
-- Dependencies: 479
-- Name: user_sessions_id_seq; Type: SEQUENCE OWNED BY; Schema: public; Owner: testuser
--

ALTER SEQUENCE public.user_sessions_id_seq OWNED BY public.user_sessions.id;


--
-- TOC entry 480 (class 1259 OID 29373)
-- Name: ChartMetadatas; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."ChartMetadatas" (
    "ChartMetadataID" integer NOT NULL,
    "ChartName" character varying(100),
    "ChartType" character varying(10),
    "ChartPhysicalEntiy" character varying(200)
);


ALTER TABLE setting."ChartMetadatas" OWNER TO postgres;

--
-- TOC entry 481 (class 1259 OID 29376)
-- Name: Conditions; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."Conditions" (
    "ConditionID" smallint NOT NULL,
    "ConditionName" character varying(50)
);


ALTER TABLE setting."Conditions" OWNER TO postgres;

--
-- TOC entry 482 (class 1259 OID 29379)
-- Name: CultureDatas; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."CultureDatas" (
    "CultureDataIID" bigint NOT NULL,
    "TableName" character varying(50),
    "ColumnName" character varying(50),
    "CultureID" smallint,
    "Data" character varying(500),
    "CreatedBy" bigint,
    "UpdatedBy" bigint,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE setting."CultureDatas" OWNER TO postgres;

--
-- TOC entry 483 (class 1259 OID 29384)
-- Name: DataFormatTypes; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."DataFormatTypes" (
    "DataFormatTypeID" smallint NOT NULL,
    "Name" character varying(50),
    "Description" character varying(250)
);


ALTER TABLE setting."DataFormatTypes" OWNER TO postgres;

--
-- TOC entry 484 (class 1259 OID 29387)
-- Name: DataFormats; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."DataFormats" (
    "DataFormatID" integer NOT NULL,
    "DataFormatTypeID" smallint,
    "Format" character varying(100),
    "IsDefaultFormat" boolean
);


ALTER TABLE setting."DataFormats" OWNER TO postgres;

--
-- TOC entry 485 (class 1259 OID 29390)
-- Name: DataHistoryEntities; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."DataHistoryEntities" (
    "DataHistoryEntityID" integer NOT NULL,
    "Name" character varying(50),
    "Description" character varying(100),
    "TableName" character varying(200),
    "DBName" character varying(50),
    "SchemaName" character varying(50),
    "LoggerTableName" character varying(200),
    "LoggerDBName" character varying(50),
    "LoggerSchemaName" character varying(50)
);


ALTER TABLE setting."DataHistoryEntities" OWNER TO postgres;

--
-- TOC entry 486 (class 1259 OID 29395)
-- Name: DataTypes; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."DataTypes" (
    "DataTypeID" smallint NOT NULL,
    "DateTypeName" character varying(50)
);


ALTER TABLE setting."DataTypes" OWNER TO postgres;

--
-- TOC entry 487 (class 1259 OID 29398)
-- Name: FilterColumnConditionMaps; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."FilterColumnConditionMaps" (
    "FilterColumnConditionMapID" bigint NOT NULL,
    "DataTypeID" smallint,
    "FilterColumnID" bigint,
    "ConidtionID" smallint
);


ALTER TABLE setting."FilterColumnConditionMaps" OWNER TO postgres;

--
-- TOC entry 488 (class 1259 OID 29401)
-- Name: FilterColumnCultureDatas; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."FilterColumnCultureDatas" (
    "FilterColumnID" bigint NOT NULL,
    "CultureID" smallint NOT NULL,
    "ColumnCaption" character varying(50)
);


ALTER TABLE setting."FilterColumnCultureDatas" OWNER TO postgres;

--
-- TOC entry 489 (class 1259 OID 29404)
-- Name: FilterColumnUserValues; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."FilterColumnUserValues" (
    "FilterColumnUserValueIID" bigint NOT NULL,
    "ViewID" bigint,
    "LoginID" bigint,
    "FilterColumnID" bigint,
    "ConditionID" smallint,
    "Value1" character varying(500),
    "Value2" character varying(500),
    "Value3" character varying(500),
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "TimeStamps" timestamp without time zone,
    "CompanyID" integer
);


ALTER TABLE setting."FilterColumnUserValues" OWNER TO postgres;

--
-- TOC entry 490 (class 1259 OID 29409)
-- Name: FilterColumns; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."FilterColumns" (
    "FilterColumnID" bigint NOT NULL,
    "SequenceNo" integer,
    "ViewID" bigint,
    "ColumnCaption" character varying(50),
    "ColumnName" character varying(50),
    "DataTypeID" smallint,
    "UIControlTypeID" smallint,
    "DefaultValues" character varying,
    "IsQuickFilter" boolean DEFAULT false,
    "LookupID" integer,
    "Attribute1" character varying,
    "Attribute2" character varying,
    "IsLookupLazyLoad" boolean
);


ALTER TABLE setting."FilterColumns" OWNER TO postgres;

--
-- TOC entry 491 (class 1259 OID 29415)
-- Name: GlobalSettings; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."GlobalSettings" (
    "GlobalSettingIID" integer NOT NULL,
    "GlobalSettingKey" character varying(300),
    "GlobalSettingValue" character varying(300)
);


ALTER TABLE setting."GlobalSettings" OWNER TO postgres;

--
-- TOC entry 492 (class 1259 OID 29420)
-- Name: IntegrationParameters; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."IntegrationParameters" (
    "IntegrationParameterId" bigint NOT NULL,
    "ParameterType" character varying(50),
    "ParameterName" character varying(200),
    "ParameterValue" character varying(1000),
    "ParameterDataType" character varying(15)
);


ALTER TABLE setting."IntegrationParameters" OWNER TO postgres;

--
-- TOC entry 493 (class 1259 OID 29425)
-- Name: Lookups; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."Lookups" (
    "LookupID" integer NOT NULL,
    "LookupType" character(10),
    "LookupName" character varying(50),
    "Query" character varying(500),
    "Value1" character varying(500),
    "Value2" character varying(500)
);


ALTER TABLE setting."Lookups" OWNER TO postgres;

--
-- TOC entry 494 (class 1259 OID 29430)
-- Name: MenuLinkCultureDatas; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."MenuLinkCultureDatas" (
    "CultureID" smallint NOT NULL,
    "MenuLinkID" bigint NOT NULL,
    "MenuName" character varying(100),
    "MenuTitle" character varying(50),
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE setting."MenuLinkCultureDatas" OWNER TO postgres;

--
-- TOC entry 495 (class 1259 OID 29433)
-- Name: MenuLinkTypes; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."MenuLinkTypes" (
    "MenuLinkTypeID" smallint NOT NULL,
    "MenuLinkTypeName" character varying(100)
);


ALTER TABLE setting."MenuLinkTypes" OWNER TO postgres;

--
-- TOC entry 496 (class 1259 OID 29436)
-- Name: MenuLinks; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."MenuLinks" (
    "MenuLinkIID" bigint NOT NULL,
    "ParentMenuID" bigint,
    "MenuName" character varying(100),
    "MenuLinkTypeID" smallint,
    "ActionType" character varying(10),
    "ActionLink" character varying(500),
    "ActionLink1" character varying(500),
    "ActionLink2" character varying(500),
    "ActionLink3" character varying(500),
    "Parameters" character varying(1000),
    "SortOrder" integer,
    "MenuTitle" character varying(100),
    "MenuIcon" character varying(50),
    "CreatedBy" bigint,
    "UpdatedBy" bigint,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone,
    "CompanyID" integer,
    "SiteID" integer,
    "MenuGroup" character varying(20),
    "IsHidden" boolean
);


ALTER TABLE setting."MenuLinks" OWNER TO postgres;

--
-- TOC entry 497 (class 1259 OID 29441)
-- Name: ScreenFieldSettings; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."ScreenFieldSettings" (
    "ScreenFieldSettingID" bigint NOT NULL,
    "ScreenID" bigint,
    "ScreenFieldID" bigint,
    "ScreenFieldName" character varying(50),
    "DefaultValue" character varying(50),
    "DefaultFormat" character varying(50),
    "Prefix" character varying(50),
    "TextTransformTypeId" smallint,
    "SequenceID" integer
);


ALTER TABLE setting."ScreenFieldSettings" OWNER TO postgres;

--
-- TOC entry 498 (class 1259 OID 29444)
-- Name: ScreenFields; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."ScreenFields" (
    "ScreenFieldID" bigint NOT NULL,
    "FieldName" character varying(100),
    "ModelName" character varying(100),
    "PhysicalFieldName" character varying(100),
    "LookupName" character varying(50),
    "DateType" character varying(50)
);


ALTER TABLE setting."ScreenFields" OWNER TO postgres;

--
-- TOC entry 499 (class 1259 OID 29447)
-- Name: ScreenLookupMaps; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."ScreenLookupMaps" (
    "ScreenLookupMapID" bigint NOT NULL,
    "ScreenID" bigint,
    "IsOnInit" boolean,
    "LookUpName" character varying(50),
    "Url" character varying(1000),
    "CallBack" character varying(50)
);


ALTER TABLE setting."ScreenLookupMaps" OWNER TO postgres;

--
-- TOC entry 500 (class 1259 OID 29452)
-- Name: ScreenMetadatas; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."ScreenMetadatas" (
    "ScreenID" bigint NOT NULL,
    "ViewID" bigint,
    "Name" character varying(50),
    "ListActionName" character varying(50),
    "ListButtonDisplayName" character varying(50),
    "ModelAssembly" character varying(500),
    "ModelNamespace" character varying(1000),
    "ModelViewModel" character varying(1000),
    "MasterViewModel" character varying(1000),
    "DetailViewModel" character varying(1000),
    "SummaryViewModel" character varying(1000),
    "DisplayName" character varying(50),
    "JsControllerName" character varying(200),
    "IsCacheable" boolean,
    "IsSavePanelRequired" boolean,
    "IsGenericCRUDSave" boolean,
    "EntityMapperAssembly" character varying(500),
    "EntityMapperViewModel" character varying(500),
    "SaveCRUDMethod" character varying(50),
    "ScreenTypeID" integer,
    "IsCustomizationEnabled" boolean,
    "IsAIEnabled" boolean,
    "EntityType" character varying(50),
    "PrintPreviewReportName" character varying(500),
    "PostSaveScript" character varying
);


ALTER TABLE setting."ScreenMetadatas" OWNER TO postgres;

--
-- TOC entry 501 (class 1259 OID 29457)
-- Name: ScreenShortCuts; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."ScreenShortCuts" (
    "ScreenShortCutID" bigint NOT NULL,
    "ScreenID" bigint,
    "KeyCode" character varying(25),
    "ShortCutKey" character varying(50),
    "Action" character varying(100)
);


ALTER TABLE setting."ScreenShortCuts" OWNER TO postgres;

--
-- TOC entry 502 (class 1259 OID 29460)
-- Name: Settings; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."Settings" (
    "SettingCode" character varying(50) NOT NULL,
    "CompanyID" integer NOT NULL,
    "SiteID" integer,
    "SettingValue" character varying(1000),
    "Description" character varying(1000),
    "ShowProductImageForPOS" boolean,
    "GroupName" character varying(50),
    "ValueType" character varying(50),
    "LookupTypeID" integer,
    "UIControl" character varying(50),
    "SubGroupName" character varying
);


ALTER TABLE setting."Settings" OWNER TO postgres;

--
-- TOC entry 503 (class 1259 OID 29465)
-- Name: Sites; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."Sites" (
    "SiteID" bigint NOT NULL,
    "SiteName" character varying(100),
    "Created" integer,
    "Updated" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE setting."Sites" OWNER TO postgres;

--
-- TOC entry 504 (class 1259 OID 29468)
-- Name: UIControlTypes; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."UIControlTypes" (
    "UIControlTypeID" smallint NOT NULL,
    "ControlName" character varying(50)
);


ALTER TABLE setting."UIControlTypes" OWNER TO postgres;

--
-- TOC entry 505 (class 1259 OID 29471)
-- Name: UIControlValidations; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."UIControlValidations" (
    "UIControlValidationID" smallint NOT NULL,
    "ValidationName" character varying(50)
);


ALTER TABLE setting."UIControlValidations" OWNER TO postgres;

--
-- TOC entry 506 (class 1259 OID 29474)
-- Name: UserDataFormatMaps; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."UserDataFormatMaps" (
    "UserDataFormatIID" bigint NOT NULL,
    "LoginID" bigint,
    "DataFormatTypeID" smallint,
    "DataFormatID" integer,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE setting."UserDataFormatMaps" OWNER TO postgres;

--
-- TOC entry 507 (class 1259 OID 29477)
-- Name: UserScreenFieldSettings; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."UserScreenFieldSettings" (
    "UserScreenFieldSettingID" bigint NOT NULL,
    "LoginID" bigint,
    "ScreenID" bigint,
    "ScreenFieldID" bigint,
    "ScreenFieldName" character varying(100),
    "DefaultValue" character varying(50),
    "DefaultFormat" character varying(50)
);


ALTER TABLE setting."UserScreenFieldSettings" OWNER TO postgres;

--
-- TOC entry 508 (class 1259 OID 29480)
-- Name: UserSettings; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."UserSettings" (
    "LoginID" bigint NOT NULL,
    "SettingCode" character varying(50) NOT NULL,
    "CompanyID" integer NOT NULL,
    "SiteID" integer,
    "SettingValue" character varying(100),
    "Description" character varying(100),
    "ShowProductImageForPOS" boolean,
    "GroupName" character varying(50),
    "SubGroupName" character varying
);


ALTER TABLE setting."UserSettings" OWNER TO postgres;

--
-- TOC entry 509 (class 1259 OID 29485)
-- Name: UserViewColumnMaps; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."UserViewColumnMaps" (
    "UserViewColumnMapIID" bigint NOT NULL,
    "UserViewID" bigint,
    "ViewColumnID" bigint,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE setting."UserViewColumnMaps" OWNER TO postgres;

--
-- TOC entry 510 (class 1259 OID 29488)
-- Name: UserViews; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."UserViews" (
    "UserViewIID" bigint NOT NULL,
    "UserViewName" character varying(50),
    "LoginID" bigint,
    "ViewID" bigint,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE setting."UserViews" OWNER TO postgres;

--
-- TOC entry 511 (class 1259 OID 29491)
-- Name: ViewActions; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."ViewActions" (
    "ViewActionID" bigint NOT NULL,
    "ViewID" bigint,
    "ActionCaption" character varying(100),
    "ActionAttribute" character varying(1000),
    "ActionAttribute2" character varying(1000)
);


ALTER TABLE setting."ViewActions" OWNER TO postgres;

--
-- TOC entry 512 (class 1259 OID 29496)
-- Name: ViewColumnCultureDatas; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."ViewColumnCultureDatas" (
    "ViewColumnID" bigint NOT NULL,
    "CultureID" smallint NOT NULL,
    "ColumnName" character varying(50)
);


ALTER TABLE setting."ViewColumnCultureDatas" OWNER TO postgres;

--
-- TOC entry 513 (class 1259 OID 29499)
-- Name: ViewColumns; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."ViewColumns" (
    "ViewColumnID" bigint NOT NULL,
    "ViewID" bigint,
    "ColumnName" character varying(50),
    "DataType" character varying(20),
    "PhysicalColumnName" character varying(50),
    "IsDefault" boolean,
    "IsVisible" boolean,
    "IsSortable" boolean,
    "IsQuickSearchable" boolean,
    "SortOrder" integer,
    "IsExpression" boolean DEFAULT false,
    "Expression" character varying(1000),
    "FilterValue" character varying(1000),
    "ColumnWidth" integer,
    "IsGroupable" boolean
);


ALTER TABLE setting."ViewColumns" OWNER TO postgres;

--
-- TOC entry 514 (class 1259 OID 29505)
-- Name: ViewFilterCultureDatas; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."ViewFilterCultureDatas" (
    "ViewFilterID" bigint NOT NULL,
    "CultureID" smallint NOT NULL,
    "FilterName" character varying(2000)
);


ALTER TABLE setting."ViewFilterCultureDatas" OWNER TO postgres;

--
-- TOC entry 515 (class 1259 OID 29510)
-- Name: ViewFilters; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."ViewFilters" (
    "ViewFilterID" bigint NOT NULL,
    "ViewID" bigint,
    "FilterName" character varying(2000),
    "Filter" character varying,
    "LoginID" bigint,
    "CreatedDate" timestamp without time zone,
    "UpdatedDate" timestamp without time zone,
    "CreatedBy" integer,
    "UpdatedBy" integer,
    "TimeStamps" timestamp without time zone
);


ALTER TABLE setting."ViewFilters" OWNER TO postgres;

--
-- TOC entry 516 (class 1259 OID 29515)
-- Name: ViewTypes; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."ViewTypes" (
    "ViewTypeID" smallint NOT NULL,
    "ViewTypeName" character varying(50)
);


ALTER TABLE setting."ViewTypes" OWNER TO postgres;

--
-- TOC entry 517 (class 1259 OID 29518)
-- Name: Views; Type: TABLE; Schema: setting; Owner: postgres
--

CREATE TABLE setting."Views" (
    "ViewID" bigint NOT NULL,
    "ViewTypeID" smallint,
    "ViewName" character varying(50),
    "ViewFullPath" character varying(1000),
    "IsMultiLine" boolean,
    "IsRowCategory" boolean,
    "PhysicalSchemaName" character varying(50),
    "HasChild" boolean,
    "IsRowClickForMultiSelect" boolean,
    "ChildViewID" bigint,
    "ChildFilterField" character varying(100),
    "ControllerName" character varying(1000),
    "IsMasterDetail" boolean,
    "IsEditable" boolean,
    "IsGenericCRUDSave" boolean,
    "IsReloadSummarySmartViewAlways" boolean,
    "JsControllerName" character varying(1000),
    "ViewDescription" character varying(1000),
    "ViewTitle" character varying(100),
    "IsDeletable" boolean,
    "LayoutId" smallint,
    "SystemFilter" character varying
);


ALTER TABLE setting."Views" OWNER TO postgres;

--
-- TOC entry 5865 (class 2604 OID 29523)
-- Name: ClaimLoginMaps ClaimLoginMapIID; Type: DEFAULT; Schema: admin; Owner: postgres
--

ALTER TABLE ONLY admin."ClaimLoginMaps" ALTER COLUMN "ClaimLoginMapIID" SET DEFAULT nextval('admin."ClaimLoginMaps_ClaimLoginMapIID_seq"'::regclass);


--
-- TOC entry 5867 (class 2604 OID 29524)
-- Name: LoginRoleMaps LoginRoleMapIID; Type: DEFAULT; Schema: admin; Owner: postgres
--

ALTER TABLE ONLY admin."LoginRoleMaps" ALTER COLUMN "LoginRoleMapIID" SET DEFAULT nextval('admin."LoginRoleMaps_LoginRoleMapIID_seq"'::regclass);


--
-- TOC entry 5872 (class 2604 OID 29525)
-- Name: ContentFiles ContentFileIID; Type: DEFAULT; Schema: contents; Owner: postgres
--

ALTER TABLE ONLY contents."ContentFiles" ALTER COLUMN "ContentFileIID" SET DEFAULT nextval('contents."ContentFiles_ContentFileIID_seq"'::regclass);


--
-- TOC entry 5873 (class 2604 OID 29526)
-- Name: ContentTypes ContentTypeID; Type: DEFAULT; Schema: contents; Owner: postgres
--

ALTER TABLE ONLY contents."ContentTypes" ALTER COLUMN "ContentTypeID" SET DEFAULT nextval('contents."ContentTypes_ContentTypeID_seq"'::regclass);


--
-- TOC entry 5874 (class 2604 OID 29527)
-- Name: employee_role_maps employee_role_map_id; Type: DEFAULT; Schema: hr; Owner: postgres
--

ALTER TABLE ONLY hr.employee_role_maps ALTER COLUMN employee_role_map_id SET DEFAULT nextval('hr.employee_role_maps_employee_role_map_id_seq'::regclass);


--
-- TOC entry 5875 (class 2604 OID 29528)
-- Name: employee_roles employee_role_id; Type: DEFAULT; Schema: hr; Owner: postgres
--

ALTER TABLE ONLY hr.employee_roles ALTER COLUMN employee_role_id SET DEFAULT nextval('hr.employee_roles_employee_role_id_seq'::regclass);


--
-- TOC entry 5869 (class 2604 OID 29529)
-- Name: employees employeeiid; Type: DEFAULT; Schema: hr; Owner: postgres
--

ALTER TABLE ONLY hr.employees ALTER COLUMN employeeiid SET DEFAULT nextval('hr.employees_employeeiid_seq'::regclass);


--
-- TOC entry 5916 (class 2604 OID 31741)
-- Name: appusers user_id; Type: DEFAULT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.appusers ALTER COLUMN user_id SET DEFAULT nextval('inventory.appusers_user_id_seq'::regclass);


--
-- TOC entry 5884 (class 2604 OID 29530)
-- Name: brand_contracts contract_id; Type: DEFAULT; Schema: inventory; Owner: testuser
--

ALTER TABLE ONLY inventory.brand_contracts ALTER COLUMN contract_id SET DEFAULT nextval('inventory.brand_contracts_contract_id_seq'::regclass);


--
-- TOC entry 5912 (class 2604 OID 31623)
-- Name: trip_assignments assignment_id; Type: DEFAULT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.trip_assignments ALTER COLUMN assignment_id SET DEFAULT nextval('inventory.trip_assignments_assignment_id_seq'::regclass);


--
-- TOC entry 5883 (class 2604 OID 29532)
-- Name: vehicles vehicleiid; Type: DEFAULT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.vehicles ALTER COLUMN vehicleiid SET DEFAULT nextval('inventory.vehicles_vehicleiid_seq'::regclass);


--
-- TOC entry 5908 (class 2604 OID 29533)
-- Name: inventories id; Type: DEFAULT; Schema: public; Owner: testuser
--

ALTER TABLE ONLY public.inventories ALTER COLUMN id SET DEFAULT nextval('public.inventories_id_seq'::regclass);


--
-- TOC entry 5909 (class 2604 OID 29534)
-- Name: user_sessions id; Type: DEFAULT; Schema: public; Owner: testuser
--

ALTER TABLE ONLY public.user_sessions ALTER COLUMN id SET DEFAULT nextval('public.user_sessions_id_seq'::regclass);


--
-- TOC entry 5930 (class 2606 OID 30633)
-- Name: ClaimLoginMaps ClaimLoginMaps_pkey; Type: CONSTRAINT; Schema: admin; Owner: postgres
--

ALTER TABLE ONLY admin."ClaimLoginMaps"
    ADD CONSTRAINT "ClaimLoginMaps_pkey" PRIMARY KEY ("ClaimLoginMapIID");


--
-- TOC entry 5932 (class 2606 OID 30635)
-- Name: ClaimSetClaimMaps ClaimSetClaimMaps_pkey; Type: CONSTRAINT; Schema: admin; Owner: postgres
--

ALTER TABLE ONLY admin."ClaimSetClaimMaps"
    ADD CONSTRAINT "ClaimSetClaimMaps_pkey" PRIMARY KEY ("ClaimSetClaimMapIID");


--
-- TOC entry 5934 (class 2606 OID 30637)
-- Name: ClaimSetClaimSetMaps ClaimSetClaimSetMaps_pkey; Type: CONSTRAINT; Schema: admin; Owner: postgres
--

ALTER TABLE ONLY admin."ClaimSetClaimSetMaps"
    ADD CONSTRAINT "ClaimSetClaimSetMaps_pkey" PRIMARY KEY ("ClaimSetClaimSetMapIID");


--
-- TOC entry 5936 (class 2606 OID 30639)
-- Name: ClaimSetLoginMaps ClaimSetLoginMaps_pkey; Type: CONSTRAINT; Schema: admin; Owner: postgres
--

ALTER TABLE ONLY admin."ClaimSetLoginMaps"
    ADD CONSTRAINT "ClaimSetLoginMaps_pkey" PRIMARY KEY ("ClaimSetLoginMapIID");


--
-- TOC entry 5938 (class 2606 OID 30641)
-- Name: ClaimSets ClaimSets_pkey; Type: CONSTRAINT; Schema: admin; Owner: postgres
--

ALTER TABLE ONLY admin."ClaimSets"
    ADD CONSTRAINT "ClaimSets_pkey" PRIMARY KEY ("ClaimSetIID");


--
-- TOC entry 5940 (class 2606 OID 30643)
-- Name: ClaimTypes ClaimTypes_pkey; Type: CONSTRAINT; Schema: admin; Owner: postgres
--

ALTER TABLE ONLY admin."ClaimTypes"
    ADD CONSTRAINT "ClaimTypes_pkey" PRIMARY KEY ("ClaimTypeID");


--
-- TOC entry 5942 (class 2606 OID 30645)
-- Name: Claims Claims_pkey; Type: CONSTRAINT; Schema: admin; Owner: postgres
--

ALTER TABLE ONLY admin."Claims"
    ADD CONSTRAINT "Claims_pkey" PRIMARY KEY ("ClaimIID");


--
-- TOC entry 5944 (class 2606 OID 30647)
-- Name: LoginImageMaps LoginImageMaps_pkey; Type: CONSTRAINT; Schema: admin; Owner: postgres
--

ALTER TABLE ONLY admin."LoginImageMaps"
    ADD CONSTRAINT "LoginImageMaps_pkey" PRIMARY KEY ("LoginImageMapIID");


--
-- TOC entry 5946 (class 2606 OID 30649)
-- Name: LoginRoleMaps LoginRoleMaps_pkey; Type: CONSTRAINT; Schema: admin; Owner: postgres
--

ALTER TABLE ONLY admin."LoginRoleMaps"
    ADD CONSTRAINT "LoginRoleMaps_pkey" PRIMARY KEY ("LoginRoleMapIID");


--
-- TOC entry 5948 (class 2606 OID 30651)
-- Name: Logins Logins_pkey; Type: CONSTRAINT; Schema: admin; Owner: postgres
--

ALTER TABLE ONLY admin."Logins"
    ADD CONSTRAINT "Logins_pkey" PRIMARY KEY ("LoginIID");


--
-- TOC entry 5950 (class 2606 OID 30653)
-- Name: PermissionCultureDatas PermissionCultureDatas_pkey; Type: CONSTRAINT; Schema: admin; Owner: postgres
--

ALTER TABLE ONLY admin."PermissionCultureDatas"
    ADD CONSTRAINT "PermissionCultureDatas_pkey" PRIMARY KEY ("CultureID", "PermissionID");


--
-- TOC entry 5952 (class 2606 OID 30655)
-- Name: Permissions Permissions_pkey; Type: CONSTRAINT; Schema: admin; Owner: postgres
--

ALTER TABLE ONLY admin."Permissions"
    ADD CONSTRAINT "Permissions_pkey" PRIMARY KEY ("PermissionID");


--
-- TOC entry 5954 (class 2606 OID 30657)
-- Name: RoleCultureDatas RoleCultureDatas_pkey; Type: CONSTRAINT; Schema: admin; Owner: postgres
--

ALTER TABLE ONLY admin."RoleCultureDatas"
    ADD CONSTRAINT "RoleCultureDatas_pkey" PRIMARY KEY ("CultureID", "RoleID");


--
-- TOC entry 5956 (class 2606 OID 30659)
-- Name: RolePermissionMaps RolePermissionMaps_pkey; Type: CONSTRAINT; Schema: admin; Owner: postgres
--

ALTER TABLE ONLY admin."RolePermissionMaps"
    ADD CONSTRAINT "RolePermissionMaps_pkey" PRIMARY KEY ("RolePermissionMapIID");


--
-- TOC entry 5958 (class 2606 OID 30661)
-- Name: Roles Roles_pkey; Type: CONSTRAINT; Schema: admin; Owner: postgres
--

ALTER TABLE ONLY admin."Roles"
    ADD CONSTRAINT "Roles_pkey" PRIMARY KEY ("RoleID");


--
-- TOC entry 5964 (class 2606 OID 30663)
-- Name: ai_prompt ai_prompt_pkey; Type: CONSTRAINT; Schema: ai; Owner: postgres
--

ALTER TABLE ONLY ai.ai_prompt
    ADD CONSTRAINT ai_prompt_pkey PRIMARY KEY (prompt_id);


--
-- TOC entry 5966 (class 2606 OID 30665)
-- Name: Brands Brands_pkey; Type: CONSTRAINT; Schema: catalog; Owner: postgres
--

ALTER TABLE ONLY catalog."Brands"
    ADD CONSTRAINT "Brands_pkey" PRIMARY KEY ("BrandIID");


--
-- TOC entry 5968 (class 2606 OID 30667)
-- Name: ProductSKUMaps ProductSKUMaps_pkey; Type: CONSTRAINT; Schema: catalog; Owner: postgres
--

ALTER TABLE ONLY catalog."ProductSKUMaps"
    ADD CONSTRAINT "ProductSKUMaps_pkey" PRIMARY KEY ("ProductSKUMapIID");


--
-- TOC entry 5970 (class 2606 OID 30669)
-- Name: Products Products_pkey; Type: CONSTRAINT; Schema: catalog; Owner: postgres
--

ALTER TABLE ONLY catalog."Products"
    ADD CONSTRAINT "Products_pkey" PRIMARY KEY ("ProductIID");


--
-- TOC entry 5978 (class 2606 OID 30671)
-- Name: BannerBranchMaps BannerBranchMaps_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."BannerBranchMaps"
    ADD CONSTRAINT "BannerBranchMaps_pkey" PRIMARY KEY ("BannerBranchMapIID");


--
-- TOC entry 5980 (class 2606 OID 30673)
-- Name: BannerStatuses BannerStatuses_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."BannerStatuses"
    ADD CONSTRAINT "BannerStatuses_pkey" PRIMARY KEY ("BannerStatusID");


--
-- TOC entry 5982 (class 2606 OID 30675)
-- Name: BannerTypes BannerTypes_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."BannerTypes"
    ADD CONSTRAINT "BannerTypes_pkey" PRIMARY KEY ("BannerTypeID");


--
-- TOC entry 5984 (class 2606 OID 30677)
-- Name: Banners Banners_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."Banners"
    ADD CONSTRAINT "Banners_pkey" PRIMARY KEY ("BannerIID");


--
-- TOC entry 5986 (class 2606 OID 30679)
-- Name: BoilerPlateParameters BoilerPlateParameters_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."BoilerPlateParameters"
    ADD CONSTRAINT "BoilerPlateParameters_pkey" PRIMARY KEY ("BoilerPlateParameterID");


--
-- TOC entry 5988 (class 2606 OID 30681)
-- Name: BoilerPlates BoilerPlates_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."BoilerPlates"
    ADD CONSTRAINT "BoilerPlates_pkey" PRIMARY KEY ("BoilerPlateID");


--
-- TOC entry 5990 (class 2606 OID 30683)
-- Name: CategoryPageBoilerPlatMaps CategoryPageBoilerPlatMaps_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."CategoryPageBoilerPlatMaps"
    ADD CONSTRAINT "CategoryPageBoilerPlatMaps_pkey" PRIMARY KEY ("CategoryPageBoilerPlatMapIID");


--
-- TOC entry 5992 (class 2606 OID 30685)
-- Name: CustomerFeedBacks CustomerFeedBacks_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."CustomerFeedBacks"
    ADD CONSTRAINT "CustomerFeedBacks_pkey" PRIMARY KEY ("CustomerFeedBackIID");


--
-- TOC entry 5994 (class 2606 OID 30687)
-- Name: CustomerFeedbackTypes CustomerFeedbackTypes_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."CustomerFeedbackTypes"
    ADD CONSTRAINT "CustomerFeedbackTypes_pkey" PRIMARY KEY ("CustomerFeedbackTypeID");


--
-- TOC entry 5996 (class 2606 OID 30689)
-- Name: CustomerJustAsk CustomerJustAsk_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."CustomerJustAsk"
    ADD CONSTRAINT "CustomerJustAsk_pkey" PRIMARY KEY ("JustAskIID");


--
-- TOC entry 5998 (class 2606 OID 30691)
-- Name: CustomerSupportTicket CustomerSupportTicket_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."CustomerSupportTicket"
    ADD CONSTRAINT "CustomerSupportTicket_pkey" PRIMARY KEY ("TicketIID");


--
-- TOC entry 6000 (class 2606 OID 30693)
-- Name: DataListCultureDatas DataListCultureDatas_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."DataListCultureDatas"
    ADD CONSTRAINT "DataListCultureDatas_pkey" PRIMARY KEY ("CultureID", "DataListID");


--
-- TOC entry 6002 (class 2606 OID 30695)
-- Name: DataListItemCultureDatas DataListItemCultureDatas_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."DataListItemCultureDatas"
    ADD CONSTRAINT "DataListItemCultureDatas_pkey" PRIMARY KEY ("CultureID", "DataListItemID");


--
-- TOC entry 6004 (class 2606 OID 30697)
-- Name: DataListItems DataListItems_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."DataListItems"
    ADD CONSTRAINT "DataListItems_pkey" PRIMARY KEY ("DataListItemIID");


--
-- TOC entry 6006 (class 2606 OID 30699)
-- Name: DataLists DataLists_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."DataLists"
    ADD CONSTRAINT "DataLists_pkey" PRIMARY KEY ("DataListIID");


--
-- TOC entry 6008 (class 2606 OID 30701)
-- Name: DeliveryTypeMaster DeliveryTypeMaster_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."DeliveryTypeMaster"
    ADD CONSTRAINT "DeliveryTypeMaster_pkey" PRIMARY KEY ("DeliveryTypeID");


--
-- TOC entry 6010 (class 2606 OID 30703)
-- Name: KnowHowOption KnowHowOption_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."KnowHowOption"
    ADD CONSTRAINT "KnowHowOption_pkey" PRIMARY KEY ("KnowHowOptionIID");


--
-- TOC entry 6014 (class 2606 OID 30705)
-- Name: NewsTypes NewsTypes_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."NewsTypes"
    ADD CONSTRAINT "NewsTypes_pkey" PRIMARY KEY ("NewsTypeID");


--
-- TOC entry 6012 (class 2606 OID 30707)
-- Name: News News_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."News"
    ADD CONSTRAINT "News_pkey" PRIMARY KEY ("NewsIID");


--
-- TOC entry 6016 (class 2606 OID 30709)
-- Name: NewsletterSubscription NewsletterSubscription_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."NewsletterSubscription"
    ADD CONSTRAINT "NewsletterSubscription_pkey" PRIMARY KEY ("NewsletterSubscriptionID");


--
-- TOC entry 6018 (class 2606 OID 30711)
-- Name: PageBoilerplateMapParameterCultureDatas PageBoilerplateMapParameterCultureDatas_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."PageBoilerplateMapParameterCultureDatas"
    ADD CONSTRAINT "PageBoilerplateMapParameterCultureDatas_pkey" PRIMARY KEY ("CultureID", "PageBoilerplateMapParameterID");


--
-- TOC entry 6020 (class 2606 OID 30713)
-- Name: PageBoilerplateMapParameters PageBoilerplateMapParameters_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."PageBoilerplateMapParameters"
    ADD CONSTRAINT "PageBoilerplateMapParameters_pkey" PRIMARY KEY ("PageBoilerplateMapParameterIID");


--
-- TOC entry 6022 (class 2606 OID 30715)
-- Name: PageBoilerplateMaps PageBoilerplateMaps_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."PageBoilerplateMaps"
    ADD CONSTRAINT "PageBoilerplateMaps_pkey" PRIMARY KEY ("PageBoilerplateMapIID");


--
-- TOC entry 6024 (class 2606 OID 30717)
-- Name: PageTypes PageTypes_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."PageTypes"
    ADD CONSTRAINT "PageTypes_pkey" PRIMARY KEY ("PageTypeID");


--
-- TOC entry 6026 (class 2606 OID 30719)
-- Name: Pages Pages_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."Pages"
    ADD CONSTRAINT "Pages_pkey" PRIMARY KEY ("PageID");


--
-- TOC entry 6028 (class 2606 OID 30721)
-- Name: PromotionBranchMaps PromotionBranchMaps_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."PromotionBranchMaps"
    ADD CONSTRAINT "PromotionBranchMaps_pkey" PRIMARY KEY ("PromotionBranchMapIID");


--
-- TOC entry 6030 (class 2606 OID 30723)
-- Name: PromotionLogs PromotionLogs_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."PromotionLogs"
    ADD CONSTRAINT "PromotionLogs_pkey" PRIMARY KEY ("PromotionLogIID");


--
-- TOC entry 6032 (class 2606 OID 30725)
-- Name: PromotionTypes PromotionTypes_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."PromotionTypes"
    ADD CONSTRAINT "PromotionTypes_pkey" PRIMARY KEY ("PromotionTypeID");


--
-- TOC entry 6034 (class 2606 OID 30727)
-- Name: Promotions Promotions_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."Promotions"
    ADD CONSTRAINT "Promotions_pkey" PRIMARY KEY ("PromotionIID");


--
-- TOC entry 6036 (class 2606 OID 30729)
-- Name: SiteCountryMaps SiteCountryMaps_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."SiteCountryMaps"
    ADD CONSTRAINT "SiteCountryMaps_pkey" PRIMARY KEY ("SiteCountryMapIID");


--
-- TOC entry 6038 (class 2606 OID 30731)
-- Name: Sites Sites_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."Sites"
    ADD CONSTRAINT "Sites_pkey" PRIMARY KEY ("SiteID");


--
-- TOC entry 6040 (class 2606 OID 30733)
-- Name: SocialMedias SocialMedias_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."SocialMedias"
    ADD CONSTRAINT "SocialMedias_pkey" PRIMARY KEY ("SocialMediaID");


--
-- TOC entry 6042 (class 2606 OID 30735)
-- Name: StaticContentTypes StaticContentTypes_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."StaticContentTypes"
    ADD CONSTRAINT "StaticContentTypes_pkey" PRIMARY KEY ("ContentTypeID");


--
-- TOC entry 6044 (class 2606 OID 30737)
-- Name: Subscriptions Subscriptions_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."Subscriptions"
    ADD CONSTRAINT "Subscriptions_pkey" PRIMARY KEY ("SubscriptionIID");


--
-- TOC entry 6046 (class 2606 OID 30739)
-- Name: UserJobApplications UserJobApplications_pkey; Type: CONSTRAINT; Schema: cms; Owner: postgres
--

ALTER TABLE ONLY cms."UserJobApplications"
    ADD CONSTRAINT "UserJobApplications_pkey" PRIMARY KEY ("JobApplicationIID");


--
-- TOC entry 6048 (class 2606 OID 30741)
-- Name: ContentFiles ContentFiles_pkey; Type: CONSTRAINT; Schema: contents; Owner: postgres
--

ALTER TABLE ONLY contents."ContentFiles"
    ADD CONSTRAINT "ContentFiles_pkey" PRIMARY KEY ("ContentFileIID");


--
-- TOC entry 6050 (class 2606 OID 30743)
-- Name: ContentTypes ContentTypes_pkey; Type: CONSTRAINT; Schema: contents; Owner: postgres
--

ALTER TABLE ONLY contents."ContentTypes"
    ADD CONSTRAINT "ContentTypes_pkey" PRIMARY KEY ("ContentTypeID");


--
-- TOC entry 6052 (class 2606 OID 30745)
-- Name: employee_role_maps employee_role_maps_pkey; Type: CONSTRAINT; Schema: hr; Owner: postgres
--

ALTER TABLE ONLY hr.employee_role_maps
    ADD CONSTRAINT employee_role_maps_pkey PRIMARY KEY (employee_role_map_id);


--
-- TOC entry 6054 (class 2606 OID 30747)
-- Name: employee_roles employee_roles_pkey; Type: CONSTRAINT; Schema: hr; Owner: postgres
--

ALTER TABLE ONLY hr.employee_roles
    ADD CONSTRAINT employee_roles_pkey PRIMARY KEY (employee_role_id);


--
-- TOC entry 5960 (class 2606 OID 30749)
-- Name: employees employees_pkey; Type: CONSTRAINT; Schema: hr; Owner: postgres
--

ALTER TABLE ONLY hr.employees
    ADD CONSTRAINT employees_pkey PRIMARY KEY (employeeiid);


--
-- TOC entry 6056 (class 2606 OID 30751)
-- Name: employee_vehicle_maps pk_employee_vehicle_maps; Type: CONSTRAINT; Schema: hr; Owner: postgres
--

ALTER TABLE ONLY hr.employee_vehicle_maps
    ADD CONSTRAINT pk_employee_vehicle_maps PRIMARY KEY (employee_id, vehicleid);


--
-- TOC entry 6423 (class 2606 OID 31751)
-- Name: appusers appusers_email_key; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.appusers
    ADD CONSTRAINT appusers_email_key UNIQUE (email);


--
-- TOC entry 6425 (class 2606 OID 31788)
-- Name: appusers appusers_firebase_uid_key; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.appusers
    ADD CONSTRAINT appusers_firebase_uid_key UNIQUE (firebase_uid);


--
-- TOC entry 6427 (class 2606 OID 31749)
-- Name: appusers appusers_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.appusers
    ADD CONSTRAINT appusers_pkey PRIMARY KEY (user_id);


--
-- TOC entry 6079 (class 2606 OID 30753)
-- Name: brand_contracts brand_contracts_pkey; Type: CONSTRAINT; Schema: inventory; Owner: testuser
--

ALTER TABLE ONLY inventory.brand_contracts
    ADD CONSTRAINT brand_contracts_pkey PRIMARY KEY (contract_id);


--
-- TOC entry 5972 (class 2606 OID 30755)
-- Name: brands brand_id_unique; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brands
    ADD CONSTRAINT brand_id_unique UNIQUE (brand_id);


--
-- TOC entry 6087 (class 2606 OID 30757)
-- Name: brandpricelist brandpricelist_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brandpricelist
    ADD CONSTRAINT brandpricelist_pkey PRIMARY KEY (brand_price_list_id);


--
-- TOC entry 6099 (class 2606 OID 30763)
-- Name: citypricelist citypricelist_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.citypricelist
    ADD CONSTRAINT citypricelist_pkey PRIMARY KEY (city_price_list_id);


--
-- TOC entry 6109 (class 2606 OID 30765)
-- Name: file_dumps files_dump_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.file_dumps
    ADD CONSTRAINT files_dump_pkey PRIMARY KEY (file_id);


--
-- TOC entry 5974 (class 2606 OID 30767)
-- Name: brands pk_brands; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brands
    ADD CONSTRAINT pk_brands PRIMARY KEY (brand_id);


--
-- TOC entry 6091 (class 2606 OID 30769)
-- Name: brandstoremapping pk_brandstoremapping; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brandstoremapping
    ADD CONSTRAINT pk_brandstoremapping PRIMARY KEY (sr_no);


--
-- TOC entry 6095 (class 2606 OID 30771)
-- Name: cities pk_cities; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.cities
    ADD CONSTRAINT pk_cities PRIMARY KEY (city_id);


--
-- TOC entry 6097 (class 2606 OID 30773)
-- Name: city_trip_dates pk_city_trip_id; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.city_trip_dates
    ADD CONSTRAINT pk_city_trip_id PRIMARY KEY (city_trip_id);


--
-- TOC entry 6111 (class 2606 OID 30775)
-- Name: inventories pk_inventories; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.inventories
    ADD CONSTRAINT pk_inventories PRIMARY KEY (inventory_id);


--
-- TOC entry 6113 (class 2606 OID 30777)
-- Name: inventoryjournal pk_inventoryjournal; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.inventoryjournal
    ADD CONSTRAINT pk_inventoryjournal PRIMARY KEY (journal_no);


--
-- TOC entry 6115 (class 2606 OID 30779)
-- Name: order_counter pk_order_counter; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.order_counter
    ADD CONSTRAINT pk_order_counter PRIMARY KEY ("row");


--
-- TOC entry 6117 (class 2606 OID 30781)
-- Name: orderjournal pk_orderjournal; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.orderjournal
    ADD CONSTRAINT pk_orderjournal PRIMARY KEY (journal_no);


--
-- TOC entry 6119 (class 2606 OID 30783)
-- Name: primaryorderdetails pk_primaryorderdetails; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryorderdetails
    ADD CONSTRAINT pk_primaryorderdetails PRIMARY KEY (primary_order_detail_id);


--
-- TOC entry 6077 (class 2606 OID 30785)
-- Name: primaryorders pk_primaryorders; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryorders
    ADD CONSTRAINT pk_primaryorders PRIMARY KEY (primary_order_id);


--
-- TOC entry 5976 (class 2606 OID 30787)
-- Name: products pk_products; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.products
    ADD CONSTRAINT pk_products PRIMARY KEY (product_id);


--
-- TOC entry 6134 (class 2606 OID 30789)
-- Name: secondaryorderdetails pk_secondaryorderdetails; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryorderdetails
    ADD CONSTRAINT pk_secondaryorderdetails PRIMARY KEY (order_detail_no);


--
-- TOC entry 6061 (class 2606 OID 30791)
-- Name: secondaryorders pk_secondaryorders; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryorders
    ADD CONSTRAINT pk_secondaryorders PRIMARY KEY (order_no);


--
-- TOC entry 6065 (class 2606 OID 30793)
-- Name: stores pk_stores; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.stores
    ADD CONSTRAINT pk_stores PRIMARY KEY (store_id);


--
-- TOC entry 6068 (class 2606 OID 30795)
-- Name: trips pk_trips; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.trips
    ADD CONSTRAINT pk_trips PRIMARY KEY (trip_id);


--
-- TOC entry 6071 (class 2606 OID 30797)
-- Name: vehicles pk_vehicles; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.vehicles
    ADD CONSTRAINT pk_vehicles PRIMARY KEY (vehicleid);


--
-- TOC entry 6144 (class 2606 OID 30799)
-- Name: warehouseorderdetails pk_warehouseorderdetails; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorderdetails
    ADD CONSTRAINT pk_warehouseorderdetails PRIMARY KEY (wh_order_detail_id);


--
-- TOC entry 6107 (class 2606 OID 30801)
-- Name: warehouseorders pk_warehouseorders; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorders
    ADD CONSTRAINT pk_warehouseorders PRIMARY KEY (wh_order_id);


--
-- TOC entry 6074 (class 2606 OID 30803)
-- Name: warehouses pk_warehouses; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouses
    ADD CONSTRAINT pk_warehouses PRIMARY KEY (warehouse_id);


--
-- TOC entry 6122 (class 2606 OID 30805)
-- Name: primaryattachmentmaps primaryattachmentmaps_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryattachmentmaps
    ADD CONSTRAINT primaryattachmentmaps_pkey PRIMARY KEY (primary_attachment_iid);


--
-- TOC entry 6129 (class 2606 OID 30807)
-- Name: secondaryattachmentmaps secondaryattachmentmaps_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryattachmentmaps
    ADD CONSTRAINT secondaryattachmentmaps_pkey PRIMARY KEY (secondary_attachment_iid);


--
-- TOC entry 6136 (class 2606 OID 30809)
-- Name: servicecategories servicecategories_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.servicecategories
    ADD CONSTRAINT servicecategories_pkey PRIMARY KEY (service_cat_id);


--
-- TOC entry 6138 (class 2606 OID 30811)
-- Name: serviceitems serviceitems_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.serviceitems
    ADD CONSTRAINT serviceitems_pkey PRIMARY KEY (service_item_id);


--
-- TOC entry 6140 (class 2606 OID 30813)
-- Name: settings settings_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.settings
    ADD CONSTRAINT settings_pkey PRIMARY KEY (setting_code);


--
-- TOC entry 6093 (class 2606 OID 30815)
-- Name: brandstoremapping sr_no_unique; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brandstoremapping
    ADD CONSTRAINT sr_no_unique UNIQUE (sr_no);


--
-- TOC entry 6421 (class 2606 OID 31631)
-- Name: trip_assignments trip_assignments_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.trip_assignments
    ADD CONSTRAINT trip_assignments_pkey PRIMARY KEY (assignment_id);


--
-- TOC entry 6085 (class 2606 OID 30817)
-- Name: brand_contracts uk_brand_service_city_dates; Type: CONSTRAINT; Schema: inventory; Owner: testuser
--

ALTER TABLE ONLY inventory.brand_contracts
    ADD CONSTRAINT uk_brand_service_city_dates UNIQUE (brand_id, service_item_id, city_id, from_date, to_date);


--
-- TOC entry 6103 (class 2606 OID 30819)
-- Name: warehouseattachmentmaps warehouseattachmentmaps_pkey; Type: CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseattachmentmaps
    ADD CONSTRAINT warehouseattachmentmaps_pkey PRIMARY KEY (warehouse_attachment_iid);


--
-- TOC entry 6146 (class 2606 OID 30825)
-- Name: ActionLinkTypes ActionLinkTypes_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."ActionLinkTypes"
    ADD CONSTRAINT "ActionLinkTypes_pkey" PRIMARY KEY ("ActionLinkTypeID");


--
-- TOC entry 6148 (class 2606 OID 30827)
-- Name: AreaCultureDatas AreaCultureDatas_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."AreaCultureDatas"
    ADD CONSTRAINT "AreaCultureDatas_pkey" PRIMARY KEY ("AreaID", "CultureID");


--
-- TOC entry 6150 (class 2606 OID 30829)
-- Name: Areas Areas_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Areas"
    ADD CONSTRAINT "Areas_pkey" PRIMARY KEY ("AreaID");


--
-- TOC entry 6152 (class 2606 OID 30831)
-- Name: Attachments Attachments_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Attachments"
    ADD CONSTRAINT "Attachments_pkey" PRIMARY KEY ("AttachmentIID");


--
-- TOC entry 6154 (class 2606 OID 30833)
-- Name: BloodGroups BloodGroups_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."BloodGroups"
    ADD CONSTRAINT "BloodGroups_pkey" PRIMARY KEY ("BloodGroupID");


--
-- TOC entry 6156 (class 2606 OID 30835)
-- Name: BranchCultureDatas BranchCultureDatas_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."BranchCultureDatas"
    ADD CONSTRAINT "BranchCultureDatas_pkey" PRIMARY KEY ("BranchID", "CultureID");


--
-- TOC entry 6158 (class 2606 OID 30837)
-- Name: BranchGroupStatuses BranchGroupStatuses_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."BranchGroupStatuses"
    ADD CONSTRAINT "BranchGroupStatuses_pkey" PRIMARY KEY ("BranchGroupStatusID");


--
-- TOC entry 6160 (class 2606 OID 30839)
-- Name: BranchGroups BranchGroups_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."BranchGroups"
    ADD CONSTRAINT "BranchGroups_pkey" PRIMARY KEY ("BranchGroupIID");


--
-- TOC entry 6162 (class 2606 OID 30841)
-- Name: BranchStatuses BranchStatuses_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."BranchStatuses"
    ADD CONSTRAINT "BranchStatuses_pkey" PRIMARY KEY ("BranchStatusID");


--
-- TOC entry 6131 (class 2606 OID 30843)
-- Name: Branches Branches_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Branches"
    ADD CONSTRAINT "Branches_pkey" PRIMARY KEY ("BranchIID");


--
-- TOC entry 6164 (class 2606 OID 30845)
-- Name: BusinessTypes BusinessTypes_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."BusinessTypes"
    ADD CONSTRAINT "BusinessTypes_pkey" PRIMARY KEY ("BusinessTypeID");


--
-- TOC entry 6166 (class 2606 OID 30847)
-- Name: CardTypes CardTypes_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."CardTypes"
    ADD CONSTRAINT "CardTypes_pkey" PRIMARY KEY ("CardTypeID");


--
-- TOC entry 6168 (class 2606 OID 30849)
-- Name: Cities Cities_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Cities"
    ADD CONSTRAINT "Cities_pkey" PRIMARY KEY ("CityID");


--
-- TOC entry 6124 (class 2606 OID 30851)
-- Name: Comments Comments_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Comments"
    ADD CONSTRAINT "Comments_pkey" PRIMARY KEY ("CommentIID");


--
-- TOC entry 6170 (class 2606 OID 30853)
-- Name: Companies Companies_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Companies"
    ADD CONSTRAINT "Companies_pkey" PRIMARY KEY ("CompanyID");


--
-- TOC entry 6172 (class 2606 OID 30855)
-- Name: CompanyCurrencyMaps CompanyCurrencyMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."CompanyCurrencyMaps"
    ADD CONSTRAINT "CompanyCurrencyMaps_pkey" PRIMARY KEY ("CompanyID", "CurrencyID");


--
-- TOC entry 6174 (class 2606 OID 30857)
-- Name: CompanyGroups CompanyGroups_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."CompanyGroups"
    ADD CONSTRAINT "CompanyGroups_pkey" PRIMARY KEY ("CompanyGroupID");


--
-- TOC entry 6176 (class 2606 OID 30859)
-- Name: CompanySectors CompanySectors_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."CompanySectors"
    ADD CONSTRAINT "CompanySectors_pkey" PRIMARY KEY ("CompanySectorID");


--
-- TOC entry 6178 (class 2606 OID 30861)
-- Name: CompanyStatuses CompanyStatuses_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."CompanyStatuses"
    ADD CONSTRAINT "CompanyStatuses_pkey" PRIMARY KEY ("CompanyStatusID");


--
-- TOC entry 6180 (class 2606 OID 30863)
-- Name: CompanySubSectors CompanySubSectors_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."CompanySubSectors"
    ADD CONSTRAINT "CompanySubSectors_pkey" PRIMARY KEY ("CompanySubSectorID");


--
-- TOC entry 6182 (class 2606 OID 30865)
-- Name: CompanyTypes CompanyTypes_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."CompanyTypes"
    ADD CONSTRAINT "CompanyTypes_pkey" PRIMARY KEY ("CompanyTypeID");


--
-- TOC entry 6184 (class 2606 OID 30867)
-- Name: Contacts Contacts_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Contacts"
    ADD CONSTRAINT "Contacts_pkey" PRIMARY KEY ("ContactIID");


--
-- TOC entry 6186 (class 2606 OID 30869)
-- Name: ContentTypes ContentTypes_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."ContentTypes"
    ADD CONSTRAINT "ContentTypes_pkey" PRIMARY KEY ("ContentTypeID");


--
-- TOC entry 6188 (class 2606 OID 30871)
-- Name: Countries Countries_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Countries"
    ADD CONSTRAINT "Countries_pkey" PRIMARY KEY ("CountryID");


--
-- TOC entry 6190 (class 2606 OID 30873)
-- Name: CroppingResolutions CroppingResolutions_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."CroppingResolutions"
    ADD CONSTRAINT "CroppingResolutions_pkey" PRIMARY KEY ("ResolutionID");


--
-- TOC entry 6192 (class 2606 OID 30875)
-- Name: Cultures Cultures_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Cultures"
    ADD CONSTRAINT "Cultures_pkey" PRIMARY KEY ("CultureID");


--
-- TOC entry 6194 (class 2606 OID 30877)
-- Name: Currencies Currencies_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Currencies"
    ADD CONSTRAINT "Currencies_pkey" PRIMARY KEY ("CurrencyID");


--
-- TOC entry 6196 (class 2606 OID 30879)
-- Name: CustomerCardLogs CustomerCardLogs_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."CustomerCardLogs"
    ADD CONSTRAINT "CustomerCardLogs_pkey" PRIMARY KEY ("CustomerCardLogIID");


--
-- TOC entry 6198 (class 2606 OID 30881)
-- Name: CustomerCards CustomerCards_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."CustomerCards"
    ADD CONSTRAINT "CustomerCards_pkey" PRIMARY KEY ("CustomerCardIID");


--
-- TOC entry 6200 (class 2606 OID 30883)
-- Name: CustomerGroups CustomerGroups_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."CustomerGroups"
    ADD CONSTRAINT "CustomerGroups_pkey" PRIMARY KEY ("CustomerGroupIID");


--
-- TOC entry 6202 (class 2606 OID 30885)
-- Name: CustomerSettings CustomerSettings_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."CustomerSettings"
    ADD CONSTRAINT "CustomerSettings_pkey" PRIMARY KEY ("CustomerSettingIID");


--
-- TOC entry 6204 (class 2606 OID 30887)
-- Name: CustomerStatuses CustomerStatuses_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."CustomerStatuses"
    ADD CONSTRAINT "CustomerStatuses_pkey" PRIMARY KEY ("CustomerStatusID");


--
-- TOC entry 6206 (class 2606 OID 30889)
-- Name: CustomerSupplierMaps CustomerSupplierMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."CustomerSupplierMaps"
    ADD CONSTRAINT "CustomerSupplierMaps_pkey" PRIMARY KEY ("CustomerSupplierMapIID");


--
-- TOC entry 5962 (class 2606 OID 30891)
-- Name: Customers Customers_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Customers"
    ADD CONSTRAINT "Customers_pkey" PRIMARY KEY ("CustomerIID");


--
-- TOC entry 6208 (class 2606 OID 30893)
-- Name: DepartmentStatuses DepartmentStatuses_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."DepartmentStatuses"
    ADD CONSTRAINT "DepartmentStatuses_pkey" PRIMARY KEY ("DepartmentStatusID");


--
-- TOC entry 6210 (class 2606 OID 30895)
-- Name: Departments Departments_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Departments"
    ADD CONSTRAINT "Departments_pkey" PRIMARY KEY ("DepartmentID");


--
-- TOC entry 6212 (class 2606 OID 30897)
-- Name: DeviceTypes DeviceTypes_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."DeviceTypes"
    ADD CONSTRAINT "DeviceTypes_pkey" PRIMARY KEY ("DeviceTypeID");


--
-- TOC entry 6214 (class 2606 OID 30899)
-- Name: DocumentReferenceStatusMap DocumentReferenceStatusMap_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."DocumentReferenceStatusMap"
    ADD CONSTRAINT "DocumentReferenceStatusMap_pkey" PRIMARY KEY ("DocumentReferenceStatusMapID");


--
-- TOC entry 6216 (class 2606 OID 30901)
-- Name: DocumentReferenceTypes DocumentReferenceTypes_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."DocumentReferenceTypes"
    ADD CONSTRAINT "DocumentReferenceTypes_pkey" PRIMARY KEY ("ReferenceTypeID");


--
-- TOC entry 6218 (class 2606 OID 30903)
-- Name: DocumentStatuses DocumentStatuses_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."DocumentStatuses"
    ADD CONSTRAINT "DocumentStatuses_pkey" PRIMARY KEY ("DocumentStatusID");


--
-- TOC entry 6220 (class 2606 OID 30905)
-- Name: DocumentTypeTransactionNumbers DocumentTypeTransactionNumbers_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."DocumentTypeTransactionNumbers"
    ADD CONSTRAINT "DocumentTypeTransactionNumbers_pkey" PRIMARY KEY ("DocumentTypeID", "Month", "Year");


--
-- TOC entry 6222 (class 2606 OID 30907)
-- Name: DocumentTypeTypeMaps DocumentTypeTypeMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."DocumentTypeTypeMaps"
    ADD CONSTRAINT "DocumentTypeTypeMaps_pkey" PRIMARY KEY ("DocumentTypeTypeMapIID");


--
-- TOC entry 6224 (class 2606 OID 30909)
-- Name: DocumentTypes DocumentTypes_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."DocumentTypes"
    ADD CONSTRAINT "DocumentTypes_pkey" PRIMARY KEY ("DocumentTypeID");


--
-- TOC entry 6226 (class 2606 OID 30911)
-- Name: EntitlementMaps EntitlementMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."EntitlementMaps"
    ADD CONSTRAINT "EntitlementMaps_pkey" PRIMARY KEY ("EntitlementMapIID");


--
-- TOC entry 6228 (class 2606 OID 30913)
-- Name: EntityProperties EntityProperties_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."EntityProperties"
    ADD CONSTRAINT "EntityProperties_pkey" PRIMARY KEY ("EntityPropertyIID");


--
-- TOC entry 6230 (class 2606 OID 30915)
-- Name: EntityPropertyMaps EntityPropertyMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."EntityPropertyMaps"
    ADD CONSTRAINT "EntityPropertyMaps_pkey" PRIMARY KEY ("EntityPropertyMapIID");


--
-- TOC entry 6232 (class 2606 OID 30917)
-- Name: EntityPropertyTypes EntityPropertyTypes_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."EntityPropertyTypes"
    ADD CONSTRAINT "EntityPropertyTypes_pkey" PRIMARY KEY ("EntityPropertyTypeID");


--
-- TOC entry 6234 (class 2606 OID 30919)
-- Name: EntityTypeEntitlements EntityTypeEntitlements_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."EntityTypeEntitlements"
    ADD CONSTRAINT "EntityTypeEntitlements_pkey" PRIMARY KEY ("EntitlementID");


--
-- TOC entry 6236 (class 2606 OID 30921)
-- Name: EntityTypePaymentMethodMaps EntityTypePaymentMethodMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."EntityTypePaymentMethodMaps"
    ADD CONSTRAINT "EntityTypePaymentMethodMaps_pkey" PRIMARY KEY ("EntityTypePaymentMethodMapIID");


--
-- TOC entry 6238 (class 2606 OID 30923)
-- Name: EntityTypeRelationMaps EntityTypeRelationMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."EntityTypeRelationMaps"
    ADD CONSTRAINT "EntityTypeRelationMaps_pkey" PRIMARY KEY ("EntityTypeRelationMapsIID");


--
-- TOC entry 6240 (class 2606 OID 30925)
-- Name: EntityTypes EntityTypes_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."EntityTypes"
    ADD CONSTRAINT "EntityTypes_pkey" PRIMARY KEY ("EntityTypeID");


--
-- TOC entry 6242 (class 2606 OID 30927)
-- Name: Genders Genders_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Genders"
    ADD CONSTRAINT "Genders_pkey" PRIMARY KEY ("GenderID");


--
-- TOC entry 6244 (class 2606 OID 30929)
-- Name: GeneralTags GeneralTags_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."GeneralTags"
    ADD CONSTRAINT "GeneralTags_pkey" PRIMARY KEY ("GeneralTagID");


--
-- TOC entry 6246 (class 2606 OID 30931)
-- Name: GeoLocationLogs GeoLocationLogs_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."GeoLocationLogs"
    ADD CONSTRAINT "GeoLocationLogs_pkey" PRIMARY KEY ("GeoLocationLogIID");


--
-- TOC entry 6248 (class 2606 OID 30933)
-- Name: ImageTypes ImageTypes_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."ImageTypes"
    ADD CONSTRAINT "ImageTypes_pkey" PRIMARY KEY ("ImageTypeID");


--
-- TOC entry 6250 (class 2606 OID 30935)
-- Name: IndustryTypes IndustryTypes_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."IndustryTypes"
    ADD CONSTRAINT "IndustryTypes_pkey" PRIMARY KEY ("IndustryTypeID");


--
-- TOC entry 6252 (class 2606 OID 30937)
-- Name: Landmarks Landmarks_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Landmarks"
    ADD CONSTRAINT "Landmarks_pkey" PRIMARY KEY ("LandmarkID");


--
-- TOC entry 6254 (class 2606 OID 30939)
-- Name: Languages Languages_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Languages"
    ADD CONSTRAINT "Languages_pkey" PRIMARY KEY ("LanguageID");


--
-- TOC entry 6256 (class 2606 OID 30941)
-- Name: LocationCultureDatas LocationCultureDatas_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."LocationCultureDatas"
    ADD CONSTRAINT "LocationCultureDatas_pkey" PRIMARY KEY ("CultureID", "LocationID");


--
-- TOC entry 6258 (class 2606 OID 30943)
-- Name: Locations Locations_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Locations"
    ADD CONSTRAINT "Locations_pkey" PRIMARY KEY ("LocationID");


--
-- TOC entry 6260 (class 2606 OID 30945)
-- Name: LoyaltyPoints LoyaltyPoints_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."LoyaltyPoints"
    ADD CONSTRAINT "LoyaltyPoints_pkey" PRIMARY KEY ("LoyaltyPointIID");


--
-- TOC entry 6262 (class 2606 OID 30947)
-- Name: MaritalStatuses MaritalStatuses_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."MaritalStatuses"
    ADD CONSTRAINT "MaritalStatuses_pkey" PRIMARY KEY ("MaritalStatusID");


--
-- TOC entry 6264 (class 2606 OID 30949)
-- Name: MessageTemplateTypes MessageTemplateTypes_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."MessageTemplateTypes"
    ADD CONSTRAINT "MessageTemplateTypes_pkey" PRIMARY KEY ("TemplateTypeId");


--
-- TOC entry 6266 (class 2606 OID 30951)
-- Name: MessageTemplates MessageTemplates_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."MessageTemplates"
    ADD CONSTRAINT "MessageTemplates_pkey" PRIMARY KEY ("TemplateID");


--
-- TOC entry 6268 (class 2606 OID 30953)
-- Name: NoOfEmployees NoOfEmployees_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."NoOfEmployees"
    ADD CONSTRAINT "NoOfEmployees_pkey" PRIMARY KEY ("NoOfEmployeeID");


--
-- TOC entry 6270 (class 2606 OID 30955)
-- Name: PaymentGroupPaymentTypeMaps PaymentGroupPaymentTypeMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."PaymentGroupPaymentTypeMaps"
    ADD CONSTRAINT "PaymentGroupPaymentTypeMaps_pkey" PRIMARY KEY ("PaymentGroupID", "PaymentMethodID");


--
-- TOC entry 6272 (class 2606 OID 30957)
-- Name: PaymentGroups PaymentGroups_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."PaymentGroups"
    ADD CONSTRAINT "PaymentGroups_pkey" PRIMARY KEY ("PaymentGroupID");


--
-- TOC entry 6274 (class 2606 OID 30959)
-- Name: PaymentMethodCultureDatas PaymentMethodCultureDatas_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."PaymentMethodCultureDatas"
    ADD CONSTRAINT "PaymentMethodCultureDatas_pkey" PRIMARY KEY ("CultureID", "PaymentMethodID");


--
-- TOC entry 6276 (class 2606 OID 30961)
-- Name: PaymentMethodSiteMaps PaymentMethodSiteMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."PaymentMethodSiteMaps"
    ADD CONSTRAINT "PaymentMethodSiteMaps_pkey" PRIMARY KEY ("PaymentMethodID", "SiteID");


--
-- TOC entry 6278 (class 2606 OID 30963)
-- Name: PaymentMethods PaymentMethods_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."PaymentMethods"
    ADD CONSTRAINT "PaymentMethods_pkey" PRIMARY KEY ("PaymentMethodID");


--
-- TOC entry 6280 (class 2606 OID 30965)
-- Name: Relegions Relegions_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Relegions"
    ADD CONSTRAINT "Relegions_pkey" PRIMARY KEY ("RelegionID");


--
-- TOC entry 6282 (class 2606 OID 30967)
-- Name: SeoMetadataCultureDatas SeoMetadataCultureDatas_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."SeoMetadataCultureDatas"
    ADD CONSTRAINT "SeoMetadataCultureDatas_pkey" PRIMARY KEY ("CultureID", "SEOMetadataID");


--
-- TOC entry 6284 (class 2606 OID 30969)
-- Name: SeoMetadatas SeoMetadatas_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."SeoMetadatas"
    ADD CONSTRAINT "SeoMetadatas_pkey" PRIMARY KEY ("SEOMetadataIID");


--
-- TOC entry 6286 (class 2606 OID 30971)
-- Name: SiteCountryMaps SiteCountryMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."SiteCountryMaps"
    ADD CONSTRAINT "SiteCountryMaps_pkey" PRIMARY KEY ("SiteCountryMapIID");


--
-- TOC entry 6288 (class 2606 OID 30973)
-- Name: SocialMediaAccountTypes SocialMediaAccountTypes_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."SocialMediaAccountTypes"
    ADD CONSTRAINT "SocialMediaAccountTypes_pkey" PRIMARY KEY ("SocialMediaAccountTypeID");


--
-- TOC entry 6292 (class 2606 OID 30975)
-- Name: StatusesCultureDatas StatusesCultureDatas_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."StatusesCultureDatas"
    ADD CONSTRAINT "StatusesCultureDatas_pkey" PRIMARY KEY ("CultureID", "StatusID");


--
-- TOC entry 6290 (class 2606 OID 30977)
-- Name: Statuses Statuses_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Statuses"
    ADD CONSTRAINT "Statuses_pkey" PRIMARY KEY ("StatusID");


--
-- TOC entry 6294 (class 2606 OID 30979)
-- Name: SupplierAddInfoTags SupplierAddInfoTags_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."SupplierAddInfoTags"
    ADD CONSTRAINT "SupplierAddInfoTags_pkey" PRIMARY KEY ("SupplierAddInfoTagIID");


--
-- TOC entry 6296 (class 2606 OID 30981)
-- Name: SupplierAdditioanInfos SupplierAdditioanInfos_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."SupplierAdditioanInfos"
    ADD CONSTRAINT "SupplierAdditioanInfos_pkey" PRIMARY KEY ("SupplierAdditioanInfoIID");


--
-- TOC entry 6298 (class 2606 OID 30983)
-- Name: SupplierBusinessTypeMaps SupplierBusinessTypeMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."SupplierBusinessTypeMaps"
    ADD CONSTRAINT "SupplierBusinessTypeMaps_pkey" PRIMARY KEY ("BusinessTypeID", "SupplierID");


--
-- TOC entry 6300 (class 2606 OID 30985)
-- Name: SupplierCountryMaps SupplierCountryMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."SupplierCountryMaps"
    ADD CONSTRAINT "SupplierCountryMaps_pkey" PRIMARY KEY ("CountryID", "SupplierID");


--
-- TOC entry 6302 (class 2606 OID 30987)
-- Name: SupplierGroups SupplierGroups_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."SupplierGroups"
    ADD CONSTRAINT "SupplierGroups_pkey" PRIMARY KEY ("SupplierGroupID");


--
-- TOC entry 6304 (class 2606 OID 30989)
-- Name: SupplierImageMaps SupplierImageMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."SupplierImageMaps"
    ADD CONSTRAINT "SupplierImageMaps_pkey" PRIMARY KEY ("SupplierImageMapIID");


--
-- TOC entry 6306 (class 2606 OID 30991)
-- Name: SupplierLanguageMaps SupplierLanguageMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."SupplierLanguageMaps"
    ADD CONSTRAINT "SupplierLanguageMaps_pkey" PRIMARY KEY ("LanguageID", "SupplierID");


--
-- TOC entry 6308 (class 2606 OID 30993)
-- Name: SupplierProductFamilyMaps SupplierProductFamilyMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."SupplierProductFamilyMaps"
    ADD CONSTRAINT "SupplierProductFamilyMaps_pkey" PRIMARY KEY ("ProductFamilyID", "SupplierID");


--
-- TOC entry 6310 (class 2606 OID 30995)
-- Name: SupplierSocialAccountMaps SupplierSocialAccountMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."SupplierSocialAccountMaps"
    ADD CONSTRAINT "SupplierSocialAccountMaps_pkey" PRIMARY KEY ("SupplierSocialAccountMapIID");


--
-- TOC entry 6312 (class 2606 OID 30997)
-- Name: SupplierStatuses SupplierStatuses_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."SupplierStatuses"
    ADD CONSTRAINT "SupplierStatuses_pkey" PRIMARY KEY ("SupplierStatusID");


--
-- TOC entry 6314 (class 2606 OID 30999)
-- Name: SupplierTagMaps SupplierTagMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."SupplierTagMaps"
    ADD CONSTRAINT "SupplierTagMaps_pkey" PRIMARY KEY ("SupplierTagMapIID");


--
-- TOC entry 6316 (class 2606 OID 31001)
-- Name: SupplierTags SupplierTags_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."SupplierTags"
    ADD CONSTRAINT "SupplierTags_pkey" PRIMARY KEY ("SupplierTagIID");


--
-- TOC entry 6318 (class 2606 OID 31003)
-- Name: Suppliers Suppliers_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Suppliers"
    ADD CONSTRAINT "Suppliers_pkey" PRIMARY KEY ("SupplierIID");


--
-- TOC entry 6320 (class 2606 OID 31005)
-- Name: Titles Titles_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Titles"
    ADD CONSTRAINT "Titles_pkey" PRIMARY KEY ("TitleID");


--
-- TOC entry 6322 (class 2606 OID 31007)
-- Name: UserDeviceChannelMaps UserDeviceChannelMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."UserDeviceChannelMaps"
    ADD CONSTRAINT "UserDeviceChannelMaps_pkey" PRIMARY KEY ("UserDeviceChannelMapIID");


--
-- TOC entry 6324 (class 2606 OID 31009)
-- Name: UserDeviceMaps UserDeviceMaps_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."UserDeviceMaps"
    ADD CONSTRAINT "UserDeviceMaps_pkey" PRIMARY KEY ("UserDeviceMapIID");


--
-- TOC entry 6326 (class 2606 OID 31011)
-- Name: VehicleOwnershipTypes VehicleOwnershipTypes_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."VehicleOwnershipTypes"
    ADD CONSTRAINT "VehicleOwnershipTypes_pkey" PRIMARY KEY ("VehicleOwnershipTypeID");


--
-- TOC entry 6328 (class 2606 OID 31013)
-- Name: VehicleTypes VehicleTypes_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."VehicleTypes"
    ADD CONSTRAINT "VehicleTypes_pkey" PRIMARY KEY ("VehicleTypeID");


--
-- TOC entry 6330 (class 2606 OID 31015)
-- Name: Vehicles Vehicles_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Vehicles"
    ADD CONSTRAINT "Vehicles_pkey" PRIMARY KEY ("VehicleIID");


--
-- TOC entry 6332 (class 2606 OID 31017)
-- Name: WarehouseStatuses WarehouseStatuses_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."WarehouseStatuses"
    ADD CONSTRAINT "WarehouseStatuses_pkey" PRIMARY KEY ("WarehouseStatusID");


--
-- TOC entry 6334 (class 2606 OID 31019)
-- Name: Warehouses Warehouses_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Warehouses"
    ADD CONSTRAINT "Warehouses_pkey" PRIMARY KEY ("WarehouseID");


--
-- TOC entry 6336 (class 2606 OID 31021)
-- Name: Zones Zones_pkey; Type: CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Zones"
    ADD CONSTRAINT "Zones_pkey" PRIMARY KEY ("ZoneID");


--
-- TOC entry 6338 (class 2606 OID 31023)
-- Name: inventories inventories_pkey; Type: CONSTRAINT; Schema: public; Owner: testuser
--

ALTER TABLE ONLY public.inventories
    ADD CONSTRAINT inventories_pkey PRIMARY KEY (id);


--
-- TOC entry 6340 (class 2606 OID 31025)
-- Name: user_sessions user_sessions_pkey; Type: CONSTRAINT; Schema: public; Owner: testuser
--

ALTER TABLE ONLY public.user_sessions
    ADD CONSTRAINT user_sessions_pkey PRIMARY KEY (id);


--
-- TOC entry 6342 (class 2606 OID 31027)
-- Name: user_sessions user_sessions_session_id_key; Type: CONSTRAINT; Schema: public; Owner: testuser
--

ALTER TABLE ONLY public.user_sessions
    ADD CONSTRAINT user_sessions_session_id_key UNIQUE (session_id);


--
-- TOC entry 6344 (class 2606 OID 31029)
-- Name: ChartMetadatas ChartMetadatas_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."ChartMetadatas"
    ADD CONSTRAINT "ChartMetadatas_pkey" PRIMARY KEY ("ChartMetadataID");


--
-- TOC entry 6346 (class 2606 OID 31031)
-- Name: Conditions Conditions_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."Conditions"
    ADD CONSTRAINT "Conditions_pkey" PRIMARY KEY ("ConditionID");


--
-- TOC entry 6348 (class 2606 OID 31033)
-- Name: CultureDatas CultureDatas_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."CultureDatas"
    ADD CONSTRAINT "CultureDatas_pkey" PRIMARY KEY ("CultureDataIID");


--
-- TOC entry 6350 (class 2606 OID 31035)
-- Name: DataFormatTypes DataFormatTypes_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."DataFormatTypes"
    ADD CONSTRAINT "DataFormatTypes_pkey" PRIMARY KEY ("DataFormatTypeID");


--
-- TOC entry 6352 (class 2606 OID 31037)
-- Name: DataFormats DataFormats_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."DataFormats"
    ADD CONSTRAINT "DataFormats_pkey" PRIMARY KEY ("DataFormatID");


--
-- TOC entry 6354 (class 2606 OID 31039)
-- Name: DataHistoryEntities DataHistoryEntities_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."DataHistoryEntities"
    ADD CONSTRAINT "DataHistoryEntities_pkey" PRIMARY KEY ("DataHistoryEntityID");


--
-- TOC entry 6356 (class 2606 OID 31041)
-- Name: DataTypes DataTypes_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."DataTypes"
    ADD CONSTRAINT "DataTypes_pkey" PRIMARY KEY ("DataTypeID");


--
-- TOC entry 6358 (class 2606 OID 31043)
-- Name: FilterColumnConditionMaps FilterColumnConditionMaps_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."FilterColumnConditionMaps"
    ADD CONSTRAINT "FilterColumnConditionMaps_pkey" PRIMARY KEY ("FilterColumnConditionMapID");


--
-- TOC entry 6360 (class 2606 OID 31045)
-- Name: FilterColumnCultureDatas FilterColumnCultureDatas_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."FilterColumnCultureDatas"
    ADD CONSTRAINT "FilterColumnCultureDatas_pkey" PRIMARY KEY ("CultureID", "FilterColumnID");


--
-- TOC entry 6362 (class 2606 OID 31047)
-- Name: FilterColumnUserValues FilterColumnUserValues_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."FilterColumnUserValues"
    ADD CONSTRAINT "FilterColumnUserValues_pkey" PRIMARY KEY ("FilterColumnUserValueIID");


--
-- TOC entry 6364 (class 2606 OID 31049)
-- Name: FilterColumns FilterColumns_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."FilterColumns"
    ADD CONSTRAINT "FilterColumns_pkey" PRIMARY KEY ("FilterColumnID");


--
-- TOC entry 6366 (class 2606 OID 31051)
-- Name: IntegrationParameters IntegrationParameters_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."IntegrationParameters"
    ADD CONSTRAINT "IntegrationParameters_pkey" PRIMARY KEY ("IntegrationParameterId");


--
-- TOC entry 6368 (class 2606 OID 31053)
-- Name: Lookups Lookups_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."Lookups"
    ADD CONSTRAINT "Lookups_pkey" PRIMARY KEY ("LookupID");


--
-- TOC entry 6370 (class 2606 OID 31055)
-- Name: MenuLinkCultureDatas MenuLinkCultureDatas_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."MenuLinkCultureDatas"
    ADD CONSTRAINT "MenuLinkCultureDatas_pkey" PRIMARY KEY ("CultureID", "MenuLinkID");


--
-- TOC entry 6372 (class 2606 OID 31057)
-- Name: MenuLinkTypes MenuLinkTypes_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."MenuLinkTypes"
    ADD CONSTRAINT "MenuLinkTypes_pkey" PRIMARY KEY ("MenuLinkTypeID");


--
-- TOC entry 6374 (class 2606 OID 31059)
-- Name: MenuLinks MenuLinks_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."MenuLinks"
    ADD CONSTRAINT "MenuLinks_pkey" PRIMARY KEY ("MenuLinkIID");


--
-- TOC entry 6376 (class 2606 OID 31061)
-- Name: ScreenFieldSettings ScreenFieldSettings_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."ScreenFieldSettings"
    ADD CONSTRAINT "ScreenFieldSettings_pkey" PRIMARY KEY ("ScreenFieldSettingID");


--
-- TOC entry 6378 (class 2606 OID 31063)
-- Name: ScreenFields ScreenFields_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."ScreenFields"
    ADD CONSTRAINT "ScreenFields_pkey" PRIMARY KEY ("ScreenFieldID");


--
-- TOC entry 6380 (class 2606 OID 31065)
-- Name: ScreenLookupMaps ScreenLookupMaps_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."ScreenLookupMaps"
    ADD CONSTRAINT "ScreenLookupMaps_pkey" PRIMARY KEY ("ScreenLookupMapID");


--
-- TOC entry 6382 (class 2606 OID 31067)
-- Name: ScreenMetadatas ScreenMetadatas_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."ScreenMetadatas"
    ADD CONSTRAINT "ScreenMetadatas_pkey" PRIMARY KEY ("ScreenID");


--
-- TOC entry 6384 (class 2606 OID 31069)
-- Name: ScreenShortCuts ScreenShortCuts_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."ScreenShortCuts"
    ADD CONSTRAINT "ScreenShortCuts_pkey" PRIMARY KEY ("ScreenShortCutID");


--
-- TOC entry 6386 (class 2606 OID 31071)
-- Name: Settings Settings_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."Settings"
    ADD CONSTRAINT "Settings_pkey" PRIMARY KEY ("CompanyID", "SettingCode");


--
-- TOC entry 6388 (class 2606 OID 31073)
-- Name: Sites Sites_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."Sites"
    ADD CONSTRAINT "Sites_pkey" PRIMARY KEY ("SiteID");


--
-- TOC entry 6390 (class 2606 OID 31075)
-- Name: UIControlTypes UIControlTypes_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."UIControlTypes"
    ADD CONSTRAINT "UIControlTypes_pkey" PRIMARY KEY ("UIControlTypeID");


--
-- TOC entry 6392 (class 2606 OID 31077)
-- Name: UIControlValidations UIControlValidations_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."UIControlValidations"
    ADD CONSTRAINT "UIControlValidations_pkey" PRIMARY KEY ("UIControlValidationID");


--
-- TOC entry 6394 (class 2606 OID 31079)
-- Name: UserDataFormatMaps UserDataFormatMaps_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."UserDataFormatMaps"
    ADD CONSTRAINT "UserDataFormatMaps_pkey" PRIMARY KEY ("UserDataFormatIID");


--
-- TOC entry 6396 (class 2606 OID 31081)
-- Name: UserScreenFieldSettings UserScreenFieldSettings_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."UserScreenFieldSettings"
    ADD CONSTRAINT "UserScreenFieldSettings_pkey" PRIMARY KEY ("UserScreenFieldSettingID");


--
-- TOC entry 6398 (class 2606 OID 31083)
-- Name: UserSettings UserSettings_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."UserSettings"
    ADD CONSTRAINT "UserSettings_pkey" PRIMARY KEY ("CompanyID", "LoginID", "SettingCode");


--
-- TOC entry 6400 (class 2606 OID 31085)
-- Name: UserViewColumnMaps UserViewColumnMaps_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."UserViewColumnMaps"
    ADD CONSTRAINT "UserViewColumnMaps_pkey" PRIMARY KEY ("UserViewColumnMapIID");


--
-- TOC entry 6402 (class 2606 OID 31087)
-- Name: UserViews UserViews_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."UserViews"
    ADD CONSTRAINT "UserViews_pkey" PRIMARY KEY ("UserViewIID");


--
-- TOC entry 6404 (class 2606 OID 31089)
-- Name: ViewActions ViewActions_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."ViewActions"
    ADD CONSTRAINT "ViewActions_pkey" PRIMARY KEY ("ViewActionID");


--
-- TOC entry 6406 (class 2606 OID 31091)
-- Name: ViewColumnCultureDatas ViewColumnCultureDatas_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."ViewColumnCultureDatas"
    ADD CONSTRAINT "ViewColumnCultureDatas_pkey" PRIMARY KEY ("CultureID", "ViewColumnID");


--
-- TOC entry 6408 (class 2606 OID 31093)
-- Name: ViewColumns ViewColumns_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."ViewColumns"
    ADD CONSTRAINT "ViewColumns_pkey" PRIMARY KEY ("ViewColumnID");


--
-- TOC entry 6410 (class 2606 OID 31095)
-- Name: ViewFilterCultureDatas ViewFilterCultureDatas_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."ViewFilterCultureDatas"
    ADD CONSTRAINT "ViewFilterCultureDatas_pkey" PRIMARY KEY ("CultureID", "ViewFilterID");


--
-- TOC entry 6412 (class 2606 OID 31097)
-- Name: ViewFilters ViewFilters_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."ViewFilters"
    ADD CONSTRAINT "ViewFilters_pkey" PRIMARY KEY ("ViewFilterID");


--
-- TOC entry 6414 (class 2606 OID 31099)
-- Name: ViewTypes ViewTypes_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."ViewTypes"
    ADD CONSTRAINT "ViewTypes_pkey" PRIMARY KEY ("ViewTypeID");


--
-- TOC entry 6416 (class 2606 OID 31101)
-- Name: Views Views_pkey; Type: CONSTRAINT; Schema: setting; Owner: postgres
--

ALTER TABLE ONLY setting."Views"
    ADD CONSTRAINT "Views_pkey" PRIMARY KEY ("ViewID");


--
-- TOC entry 6066 (class 1259 OID 31102)
-- Name: fki_fk_assigned_driver; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_assigned_driver ON inventory.trips USING btree (assigned_driver);


--
-- TOC entry 6141 (class 1259 OID 31103)
-- Name: fki_fk_city_id; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_city_id ON inventory.tripplannigs USING btree (city_id);


--
-- TOC entry 6104 (class 1259 OID 31104)
-- Name: fki_fk_linked_primary_order_id; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_linked_primary_order_id ON inventory.warehouseorders USING btree (linked_primary_order_id);


--
-- TOC entry 6105 (class 1259 OID 31105)
-- Name: fki_fk_linked_secondary_order_id; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_linked_secondary_order_id ON inventory.warehouseorders USING btree (linked_secondary_order_id);


--
-- TOC entry 6120 (class 1259 OID 31106)
-- Name: fki_fk_primary_order_id; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_primary_order_id ON inventory.primaryattachmentmaps USING btree (primary_order_id);


--
-- TOC entry 6075 (class 1259 OID 31109)
-- Name: fki_fk_primaryorders_trip; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_primaryorders_trip ON inventory.primaryorders USING btree (trip_assigned);


--
-- TOC entry 6127 (class 1259 OID 31110)
-- Name: fki_fk_secondary_order_no; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_secondary_order_no ON inventory.secondaryattachmentmaps USING btree (secondary_order_no);


--
-- TOC entry 6132 (class 1259 OID 31111)
-- Name: fki_fk_secondaryorderdetails_secondaryorder; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_secondaryorderdetails_secondaryorder ON inventory.secondaryorderdetails USING btree (order_no);


--
-- TOC entry 6057 (class 1259 OID 31112)
-- Name: fki_fk_secondaryorders_city; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_secondaryorders_city ON inventory.secondaryorders USING btree (order_city_id);


--
-- TOC entry 6058 (class 1259 OID 31113)
-- Name: fki_fk_secondaryorders_trip; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_secondaryorders_trip ON inventory.secondaryorders USING btree (trip_assigned);


--
-- TOC entry 6062 (class 1259 OID 31114)
-- Name: fki_fk_store_city; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_store_city ON inventory.stores USING btree (city_id);


--
-- TOC entry 6069 (class 1259 OID 31115)
-- Name: fki_fk_vehicle_city; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_vehicle_city ON inventory.vehicles USING btree (city_id);


--
-- TOC entry 6072 (class 1259 OID 31116)
-- Name: fki_fk_warehouse_city; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_warehouse_city ON inventory.warehouses USING btree (warehouse_parent_city_id);


--
-- TOC entry 6142 (class 1259 OID 31119)
-- Name: fki_fk_warehouseorderdetails_wh_order; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX fki_fk_warehouseorderdetails_wh_order ON inventory.warehouseorderdetails USING btree (wh_order_id);


--
-- TOC entry 6428 (class 1259 OID 31761)
-- Name: idx_appusers_active; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX idx_appusers_active ON inventory.appusers USING btree (is_active);


--
-- TOC entry 6429 (class 1259 OID 31759)
-- Name: idx_appusers_city; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX idx_appusers_city ON inventory.appusers USING btree (city);


--
-- TOC entry 6430 (class 1259 OID 31757)
-- Name: idx_appusers_email; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX idx_appusers_email ON inventory.appusers USING btree (email);


--
-- TOC entry 6431 (class 1259 OID 31758)
-- Name: idx_appusers_role; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX idx_appusers_role ON inventory.appusers USING btree (role);


--
-- TOC entry 6432 (class 1259 OID 31760)
-- Name: idx_appusers_warehouse_id; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX idx_appusers_warehouse_id ON inventory.appusers USING btree (warehouse_id);


--
-- TOC entry 6080 (class 1259 OID 31126)
-- Name: idx_brand_contracts_brand_id; Type: INDEX; Schema: inventory; Owner: testuser
--

CREATE INDEX idx_brand_contracts_brand_id ON inventory.brand_contracts USING btree (brand_id);


--
-- TOC entry 6081 (class 1259 OID 31127)
-- Name: idx_brand_contracts_city_id; Type: INDEX; Schema: inventory; Owner: testuser
--

CREATE INDEX idx_brand_contracts_city_id ON inventory.brand_contracts USING btree (city_id);


--
-- TOC entry 6082 (class 1259 OID 31128)
-- Name: idx_brand_contracts_dates; Type: INDEX; Schema: inventory; Owner: testuser
--

CREATE INDEX idx_brand_contracts_dates ON inventory.brand_contracts USING btree (from_date, to_date);


--
-- TOC entry 6083 (class 1259 OID 31129)
-- Name: idx_brand_contracts_service_id; Type: INDEX; Schema: inventory; Owner: testuser
--

CREATE INDEX idx_brand_contracts_service_id ON inventory.brand_contracts USING btree (service_item_id);


--
-- TOC entry 6088 (class 1259 OID 31130)
-- Name: idx_brandpricelist_brand_service; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX idx_brandpricelist_brand_service ON inventory.brandpricelist USING btree (brand_id, service_item_id);


--
-- TOC entry 6089 (class 1259 OID 31131)
-- Name: idx_brandpricelist_effective_dates; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX idx_brandpricelist_effective_dates ON inventory.brandpricelist USING btree (from_date, to_date);


--
-- TOC entry 6100 (class 1259 OID 31132)
-- Name: idx_citypricelist_city_service; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX idx_citypricelist_city_service ON inventory.citypricelist USING btree (city_id, service_item_id);


--
-- TOC entry 6101 (class 1259 OID 31133)
-- Name: idx_citypricelist_effective_dates; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX idx_citypricelist_effective_dates ON inventory.citypricelist USING btree (from_date, to_date);


--
-- TOC entry 6059 (class 1259 OID 31924)
-- Name: idx_secondaryorders_delivered_time; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX idx_secondaryorders_delivered_time ON inventory.secondaryorders USING btree (delivered_time) WHERE (delivered_time IS NOT NULL);


--
-- TOC entry 6063 (class 1259 OID 31561)
-- Name: idx_stores_google_place_id; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX idx_stores_google_place_id ON inventory.stores USING btree (google_place_id);


--
-- TOC entry 6417 (class 1259 OID 31644)
-- Name: idx_trip_assignments_sequence; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX idx_trip_assignments_sequence ON inventory.trip_assignments USING btree (trip_id, delivery_sequence);


--
-- TOC entry 6418 (class 1259 OID 31643)
-- Name: idx_trip_assignments_status; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX idx_trip_assignments_status ON inventory.trip_assignments USING btree (assignment_status);


--
-- TOC entry 6419 (class 1259 OID 31642)
-- Name: idx_trip_assignments_trip_id; Type: INDEX; Schema: inventory; Owner: postgres
--

CREATE INDEX idx_trip_assignments_trip_id ON inventory.trip_assignments USING btree (trip_id);


--
-- TOC entry 6125 (class 1259 OID 31134)
-- Name: fki_FK_Comments_Comments; Type: INDEX; Schema: mutual; Owner: postgres
--

CREATE INDEX "fki_FK_Comments_Comments" ON mutual."Comments" USING btree ("ParentCommentID");


--
-- TOC entry 6126 (class 1259 OID 31135)
-- Name: fki_FK_Comments_EntityType; Type: INDEX; Schema: mutual; Owner: postgres
--

CREATE INDEX "fki_FK_Comments_EntityType" ON mutual."Comments" USING btree ("EntityTypeID");


--
-- TOC entry 6661 (class 2618 OID 28907)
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
-- TOC entry 6494 (class 2620 OID 31137)
-- Name: brand_contracts tr_brand_contracts_updated_at; Type: TRIGGER; Schema: inventory; Owner: testuser
--

CREATE TRIGGER tr_brand_contracts_updated_at BEFORE UPDATE ON inventory.brand_contracts FOR EACH ROW EXECUTE FUNCTION inventory.update_brand_contracts_updated_at();


--
-- TOC entry 6435 (class 2606 OID 31138)
-- Name: ContentFiles FK_ContentFiles_ContentTypes; Type: FK CONSTRAINT; Schema: contents; Owner: postgres
--

ALTER TABLE ONLY contents."ContentFiles"
    ADD CONSTRAINT "FK_ContentFiles_ContentTypes" FOREIGN KEY ("ContentTypeID") REFERENCES contents."ContentTypes"("ContentTypeID") ON DELETE CASCADE;


--
-- TOC entry 6436 (class 2606 OID 31143)
-- Name: employee_role_maps fk_employee_role_maps_employees; Type: FK CONSTRAINT; Schema: hr; Owner: postgres
--

ALTER TABLE ONLY hr.employee_role_maps
    ADD CONSTRAINT fk_employee_role_maps_employees FOREIGN KEY (employee_id) REFERENCES hr.employees(employeeiid);


--
-- TOC entry 6437 (class 2606 OID 31148)
-- Name: employee_role_maps fk_employee_role_maps_roles; Type: FK CONSTRAINT; Schema: hr; Owner: postgres
--

ALTER TABLE ONLY hr.employee_role_maps
    ADD CONSTRAINT fk_employee_role_maps_roles FOREIGN KEY (employee_role_id) REFERENCES hr.employee_roles(employee_role_id);


--
-- TOC entry 6438 (class 2606 OID 31153)
-- Name: employee_vehicle_maps fk_employee_vehicle_maps_employee; Type: FK CONSTRAINT; Schema: hr; Owner: postgres
--

ALTER TABLE ONLY hr.employee_vehicle_maps
    ADD CONSTRAINT fk_employee_vehicle_maps_employee FOREIGN KEY (employee_id) REFERENCES hr.employees(employeeiid);


--
-- TOC entry 6439 (class 2606 OID 31158)
-- Name: employee_vehicle_maps fk_employee_vehicle_maps_vehicle; Type: FK CONSTRAINT; Schema: hr; Owner: postgres
--

ALTER TABLE ONLY hr.employee_vehicle_maps
    ADD CONSTRAINT fk_employee_vehicle_maps_vehicle FOREIGN KEY (vehicleid) REFERENCES inventory.vehicles(vehicleid);


--
-- TOC entry 6433 (class 2606 OID 31163)
-- Name: employees fk_employees_vehicleid; Type: FK CONSTRAINT; Schema: hr; Owner: postgres
--

ALTER TABLE ONLY hr.employees
    ADD CONSTRAINT fk_employees_vehicleid FOREIGN KEY (vehicleid) REFERENCES inventory.vehicles(vehicleid) ON UPDATE CASCADE ON DELETE SET NULL;


--
-- TOC entry 6493 (class 2606 OID 31752)
-- Name: appusers appusers_warehouse_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.appusers
    ADD CONSTRAINT appusers_warehouse_id_fkey FOREIGN KEY (warehouse_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 6445 (class 2606 OID 31178)
-- Name: trips fk_assigned_driver; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.trips
    ADD CONSTRAINT fk_assigned_driver FOREIGN KEY (assigned_driver) REFERENCES hr.employees(employeeiid);


--
-- TOC entry 6455 (class 2606 OID 31183)
-- Name: brand_contracts fk_brand_contracts_brand; Type: FK CONSTRAINT; Schema: inventory; Owner: testuser
--

ALTER TABLE ONLY inventory.brand_contracts
    ADD CONSTRAINT fk_brand_contracts_brand FOREIGN KEY (brand_id) REFERENCES inventory.brands(brand_id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- TOC entry 6456 (class 2606 OID 31188)
-- Name: brand_contracts fk_brand_contracts_city; Type: FK CONSTRAINT; Schema: inventory; Owner: testuser
--

ALTER TABLE ONLY inventory.brand_contracts
    ADD CONSTRAINT fk_brand_contracts_city FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id) ON UPDATE CASCADE ON DELETE SET NULL;


--
-- TOC entry 6457 (class 2606 OID 31193)
-- Name: brand_contracts fk_brand_contracts_service; Type: FK CONSTRAINT; Schema: inventory; Owner: testuser
--

ALTER TABLE ONLY inventory.brand_contracts
    ADD CONSTRAINT fk_brand_contracts_service FOREIGN KEY (service_item_id) REFERENCES inventory.serviceitems(service_item_id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- TOC entry 6458 (class 2606 OID 31198)
-- Name: brandpricelist fk_brandpricelist_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brandpricelist
    ADD CONSTRAINT fk_brandpricelist_brands FOREIGN KEY (brand_id) REFERENCES inventory.brands(brand_id);


--
-- TOC entry 6459 (class 2606 OID 31203)
-- Name: brandpricelist fk_brandpricelist_city; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brandpricelist
    ADD CONSTRAINT fk_brandpricelist_city FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- TOC entry 6460 (class 2606 OID 31208)
-- Name: brandpricelist fk_brandpricelist_serviceitems; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brandpricelist
    ADD CONSTRAINT fk_brandpricelist_serviceitems FOREIGN KEY (service_item_id) REFERENCES inventory.serviceitems(service_item_id);


--
-- TOC entry 6461 (class 2606 OID 31213)
-- Name: brandstoremapping fk_brandstoremapping_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brandstoremapping
    ADD CONSTRAINT fk_brandstoremapping_brands FOREIGN KEY (brand_id) REFERENCES inventory.brands(brand_id);


--
-- TOC entry 6462 (class 2606 OID 31218)
-- Name: brandstoremapping fk_brandstoremapping_stores; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.brandstoremapping
    ADD CONSTRAINT fk_brandstoremapping_stores FOREIGN KEY (store_id) REFERENCES inventory.stores(store_id);


--
-- TOC entry 6464 (class 2606 OID 31223)
-- Name: citypricelist fk_city; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.citypricelist
    ADD CONSTRAINT fk_city FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- TOC entry 6487 (class 2606 OID 31228)
-- Name: tripplannigs fk_city_id; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.tripplannigs
    ADD CONSTRAINT fk_city_id FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- TOC entry 6463 (class 2606 OID 31233)
-- Name: city_trip_dates fk_city_trip_cities; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.city_trip_dates
    ADD CONSTRAINT fk_city_trip_cities FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- TOC entry 6472 (class 2606 OID 31238)
-- Name: inventories fk_inventories_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.inventories
    ADD CONSTRAINT fk_inventories_brands FOREIGN KEY (brand_id) REFERENCES inventory.brands(brand_id);


--
-- TOC entry 6473 (class 2606 OID 31243)
-- Name: inventories fk_inventories_products; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.inventories
    ADD CONSTRAINT fk_inventories_products FOREIGN KEY (product_id) REFERENCES inventory.products(product_id);


--
-- TOC entry 6474 (class 2606 OID 31248)
-- Name: inventories fk_inventories_warehouse; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.inventories
    ADD CONSTRAINT fk_inventories_warehouse FOREIGN KEY (warehouse_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 6475 (class 2606 OID 31253)
-- Name: inventoryjournal fk_inventoryjournal_products; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.inventoryjournal
    ADD CONSTRAINT fk_inventoryjournal_products FOREIGN KEY (product_id) REFERENCES inventory.products(product_id);


--
-- TOC entry 6476 (class 2606 OID 31258)
-- Name: inventoryjournal fk_inventoryjournal_warehouses1; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.inventoryjournal
    ADD CONSTRAINT fk_inventoryjournal_warehouses1 FOREIGN KEY (origin_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 6477 (class 2606 OID 31263)
-- Name: inventoryjournal fk_inventoryjournal_warehouses2; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.inventoryjournal
    ADD CONSTRAINT fk_inventoryjournal_warehouses2 FOREIGN KEY (destination_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 6467 (class 2606 OID 31268)
-- Name: warehouseorders fk_linked_primary_order_id; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorders
    ADD CONSTRAINT fk_linked_primary_order_id FOREIGN KEY (linked_primary_order_id) REFERENCES inventory.primaryorders(primary_order_id);


--
-- TOC entry 6468 (class 2606 OID 31273)
-- Name: warehouseorders fk_linked_secondary_order_id; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorders
    ADD CONSTRAINT fk_linked_secondary_order_id FOREIGN KEY (linked_secondary_order_id) REFERENCES inventory.secondaryorders(order_no);


--
-- TOC entry 6480 (class 2606 OID 31278)
-- Name: primaryattachmentmaps fk_primary_order_id; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryattachmentmaps
    ADD CONSTRAINT fk_primary_order_id FOREIGN KEY (primary_order_id) REFERENCES inventory.primaryorders(primary_order_id);


--
-- TOC entry 6478 (class 2606 OID 31283)
-- Name: primaryorderdetails fk_primaryorderdetails_primaryorders; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryorderdetails
    ADD CONSTRAINT fk_primaryorderdetails_primaryorders FOREIGN KEY (primary_order_id) REFERENCES inventory.primaryorders(primary_order_id);


--
-- TOC entry 6479 (class 2606 OID 31288)
-- Name: primaryorderdetails fk_primaryorderdetails_products; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryorderdetails
    ADD CONSTRAINT fk_primaryorderdetails_products FOREIGN KEY (product_id) REFERENCES inventory.products(product_id);


--
-- TOC entry 6451 (class 2606 OID 31293)
-- Name: primaryorders fk_primaryorders_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryorders
    ADD CONSTRAINT fk_primaryorders_brands FOREIGN KEY (primary_order_brand_id) REFERENCES inventory.brands(brand_id);


--
-- TOC entry 6452 (class 2606 OID 31298)
-- Name: primaryorders fk_primaryorders_trip; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryorders
    ADD CONSTRAINT fk_primaryorders_trip FOREIGN KEY (trip_assigned) REFERENCES inventory.trips(trip_id);


--
-- TOC entry 6453 (class 2606 OID 31303)
-- Name: primaryorders fk_primaryorders_warehouses1; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryorders
    ADD CONSTRAINT fk_primaryorders_warehouses1 FOREIGN KEY (origin_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 6454 (class 2606 OID 31308)
-- Name: primaryorders fk_primaryorders_warehouses2; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.primaryorders
    ADD CONSTRAINT fk_primaryorders_warehouses2 FOREIGN KEY (destination_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 6434 (class 2606 OID 31313)
-- Name: products fk_products_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.products
    ADD CONSTRAINT fk_products_brands FOREIGN KEY (brand_id) REFERENCES inventory.brands(brand_id);


--
-- TOC entry 6483 (class 2606 OID 31318)
-- Name: secondaryattachmentmaps fk_secondary_order_no; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryattachmentmaps
    ADD CONSTRAINT fk_secondary_order_no FOREIGN KEY (secondary_order_no) REFERENCES inventory.secondaryorders(order_no);


--
-- TOC entry 6484 (class 2606 OID 31323)
-- Name: secondaryorderdetails fk_secondaryorderdetails_products; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryorderdetails
    ADD CONSTRAINT fk_secondaryorderdetails_products FOREIGN KEY (product_id) REFERENCES inventory.products(product_id);


--
-- TOC entry 6485 (class 2606 OID 31328)
-- Name: secondaryorderdetails fk_secondaryorderdetails_secondaryorder; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryorderdetails
    ADD CONSTRAINT fk_secondaryorderdetails_secondaryorder FOREIGN KEY (order_no) REFERENCES inventory.secondaryorders(order_no);


--
-- TOC entry 6440 (class 2606 OID 31333)
-- Name: secondaryorders fk_secondaryorders_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryorders
    ADD CONSTRAINT fk_secondaryorders_brands FOREIGN KEY (order_brand) REFERENCES inventory.brands(brand_id);


--
-- TOC entry 6441 (class 2606 OID 31338)
-- Name: secondaryorders fk_secondaryorders_city; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryorders
    ADD CONSTRAINT fk_secondaryorders_city FOREIGN KEY (order_city_id) REFERENCES inventory.cities(city_id);


--
-- TOC entry 6442 (class 2606 OID 31343)
-- Name: secondaryorders fk_secondaryorders_stores; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryorders
    ADD CONSTRAINT fk_secondaryorders_stores FOREIGN KEY (store_id) REFERENCES inventory.stores(store_id);


--
-- TOC entry 6443 (class 2606 OID 31348)
-- Name: secondaryorders fk_secondaryorders_trip; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.secondaryorders
    ADD CONSTRAINT fk_secondaryorders_trip FOREIGN KEY (trip_assigned) REFERENCES inventory.trips(trip_id);


--
-- TOC entry 6486 (class 2606 OID 31353)
-- Name: serviceitems fk_service_category; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.serviceitems
    ADD CONSTRAINT fk_service_category FOREIGN KEY (service_cat_id) REFERENCES inventory.servicecategories(service_cat_id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- TOC entry 6465 (class 2606 OID 31358)
-- Name: citypricelist fk_service_item; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.citypricelist
    ADD CONSTRAINT fk_service_item FOREIGN KEY (service_item_id) REFERENCES inventory.serviceitems(service_item_id) ON UPDATE CASCADE ON DELETE RESTRICT;


--
-- TOC entry 6444 (class 2606 OID 31363)
-- Name: stores fk_store_city; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.stores
    ADD CONSTRAINT fk_store_city FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- TOC entry 6446 (class 2606 OID 31368)
-- Name: trips fk_trips_vehicles; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.trips
    ADD CONSTRAINT fk_trips_vehicles FOREIGN KEY (trip_vehicle_id) REFERENCES inventory.vehicles(vehicleid);


--
-- TOC entry 6447 (class 2606 OID 31373)
-- Name: vehicles fk_vehicle_city; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.vehicles
    ADD CONSTRAINT fk_vehicle_city FOREIGN KEY (city_id) REFERENCES inventory.cities(city_id);


--
-- TOC entry 6448 (class 2606 OID 31378)
-- Name: warehouses fk_warehouse_city; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouses
    ADD CONSTRAINT fk_warehouse_city FOREIGN KEY (warehouse_parent_city_id) REFERENCES inventory.cities(city_id);


--
-- TOC entry 6488 (class 2606 OID 31393)
-- Name: warehouseorderdetails fk_warehouseorderdetails_products; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorderdetails
    ADD CONSTRAINT fk_warehouseorderdetails_products FOREIGN KEY (product_id) REFERENCES inventory.products(product_id);


--
-- TOC entry 6489 (class 2606 OID 31398)
-- Name: warehouseorderdetails fk_warehouseorderdetails_wh_order; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorderdetails
    ADD CONSTRAINT fk_warehouseorderdetails_wh_order FOREIGN KEY (wh_order_id) REFERENCES inventory.warehouseorders(wh_order_id);


--
-- TOC entry 6469 (class 2606 OID 31403)
-- Name: warehouseorders fk_warehouseorders_trips; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorders
    ADD CONSTRAINT fk_warehouseorders_trips FOREIGN KEY (trip_id) REFERENCES inventory.trips(trip_id);


--
-- TOC entry 6470 (class 2606 OID 31408)
-- Name: warehouseorders fk_warehouseorders_warehouses1; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorders
    ADD CONSTRAINT fk_warehouseorders_warehouses1 FOREIGN KEY (origin_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 6471 (class 2606 OID 31413)
-- Name: warehouseorders fk_warehouseorders_warehouses2; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseorders
    ADD CONSTRAINT fk_warehouseorders_warehouses2 FOREIGN KEY (destination_wh_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 6449 (class 2606 OID 31418)
-- Name: warehouses fk_warehouses_brands; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouses
    ADD CONSTRAINT fk_warehouses_brands FOREIGN KEY (brand_id) REFERENCES inventory.brands(brand_id);


--
-- TOC entry 6466 (class 2606 OID 31428)
-- Name: warehouseattachmentmaps fk_wh_order_id; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouseattachmentmaps
    ADD CONSTRAINT fk_wh_order_id FOREIGN KEY (wh_order_id) REFERENCES inventory.warehouseorders(wh_order_id);


--
-- TOC entry 6491 (class 2606 OID 31637)
-- Name: trip_assignments trip_assignments_store_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.trip_assignments
    ADD CONSTRAINT trip_assignments_store_id_fkey FOREIGN KEY (store_id) REFERENCES inventory.stores(store_id);


--
-- TOC entry 6492 (class 2606 OID 31632)
-- Name: trip_assignments trip_assignments_trip_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.trip_assignments
    ADD CONSTRAINT trip_assignments_trip_id_fkey FOREIGN KEY (trip_id) REFERENCES inventory.trips(trip_id);


--
-- TOC entry 6450 (class 2606 OID 31545)
-- Name: warehouses warehouses_mapped_warehouse_id_fkey; Type: FK CONSTRAINT; Schema: inventory; Owner: postgres
--

ALTER TABLE ONLY inventory.warehouses
    ADD CONSTRAINT warehouses_mapped_warehouse_id_fkey FOREIGN KEY (mapped_warehouse_id) REFERENCES inventory.warehouses(warehouse_id);


--
-- TOC entry 6481 (class 2606 OID 31463)
-- Name: Comments FK_Comments_Comments; Type: FK CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Comments"
    ADD CONSTRAINT "FK_Comments_Comments" FOREIGN KEY ("ParentCommentID") REFERENCES mutual."Comments"("CommentIID");


--
-- TOC entry 6482 (class 2606 OID 31468)
-- Name: Comments FK_Comments_EntityType; Type: FK CONSTRAINT; Schema: mutual; Owner: postgres
--

ALTER TABLE ONLY mutual."Comments"
    ADD CONSTRAINT "FK_Comments_EntityType" FOREIGN KEY ("EntityTypeID") REFERENCES mutual."EntityTypes"("EntityTypeID");


--
-- TOC entry 6490 (class 2606 OID 31473)
-- Name: user_sessions user_sessions_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: testuser
--

ALTER TABLE ONLY public.user_sessions
    ADD CONSTRAINT user_sessions_user_id_fkey FOREIGN KEY (user_id) REFERENCES admin."Logins"("LoginIID");


--
-- TOC entry 6682 (class 0 OID 0)
-- Dependencies: 14
-- Name: SCHEMA cms; Type: ACL; Schema: -; Owner: postgres
--

GRANT USAGE ON SCHEMA cms TO testuser;


--
-- TOC entry 6685 (class 0 OID 0)
-- Dependencies: 259
-- Name: TABLE "BannerBranchMaps"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."BannerBranchMaps" TO testuser;


--
-- TOC entry 6686 (class 0 OID 0)
-- Dependencies: 260
-- Name: TABLE "BannerStatuses"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."BannerStatuses" TO testuser;


--
-- TOC entry 6687 (class 0 OID 0)
-- Dependencies: 261
-- Name: TABLE "BannerTypes"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."BannerTypes" TO testuser;


--
-- TOC entry 6688 (class 0 OID 0)
-- Dependencies: 262
-- Name: TABLE "Banners"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."Banners" TO testuser;


--
-- TOC entry 6689 (class 0 OID 0)
-- Dependencies: 263
-- Name: TABLE "BoilerPlateParameters"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."BoilerPlateParameters" TO testuser;


--
-- TOC entry 6690 (class 0 OID 0)
-- Dependencies: 264
-- Name: TABLE "BoilerPlates"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."BoilerPlates" TO testuser;


--
-- TOC entry 6691 (class 0 OID 0)
-- Dependencies: 265
-- Name: TABLE "CategoryPageBoilerPlatMaps"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."CategoryPageBoilerPlatMaps" TO testuser;


--
-- TOC entry 6692 (class 0 OID 0)
-- Dependencies: 266
-- Name: TABLE "CustomerFeedBacks"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."CustomerFeedBacks" TO testuser;


--
-- TOC entry 6693 (class 0 OID 0)
-- Dependencies: 267
-- Name: TABLE "CustomerFeedbackTypes"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."CustomerFeedbackTypes" TO testuser;


--
-- TOC entry 6694 (class 0 OID 0)
-- Dependencies: 268
-- Name: TABLE "CustomerJustAsk"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."CustomerJustAsk" TO testuser;


--
-- TOC entry 6695 (class 0 OID 0)
-- Dependencies: 269
-- Name: TABLE "CustomerSupportTicket"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."CustomerSupportTicket" TO testuser;


--
-- TOC entry 6696 (class 0 OID 0)
-- Dependencies: 270
-- Name: TABLE "DataListCultureDatas"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."DataListCultureDatas" TO testuser;


--
-- TOC entry 6697 (class 0 OID 0)
-- Dependencies: 271
-- Name: TABLE "DataListItemCultureDatas"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."DataListItemCultureDatas" TO testuser;


--
-- TOC entry 6698 (class 0 OID 0)
-- Dependencies: 272
-- Name: TABLE "DataListItems"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."DataListItems" TO testuser;


--
-- TOC entry 6699 (class 0 OID 0)
-- Dependencies: 273
-- Name: TABLE "DataLists"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."DataLists" TO testuser;


--
-- TOC entry 6700 (class 0 OID 0)
-- Dependencies: 274
-- Name: TABLE "DeliveryTypeCategoryMaster"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."DeliveryTypeCategoryMaster" TO testuser;


--
-- TOC entry 6701 (class 0 OID 0)
-- Dependencies: 275
-- Name: TABLE "DeliveryTypeMaster"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."DeliveryTypeMaster" TO testuser;


--
-- TOC entry 6702 (class 0 OID 0)
-- Dependencies: 276
-- Name: TABLE "KnowHowOption"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."KnowHowOption" TO testuser;


--
-- TOC entry 6703 (class 0 OID 0)
-- Dependencies: 277
-- Name: TABLE "News"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."News" TO testuser;


--
-- TOC entry 6704 (class 0 OID 0)
-- Dependencies: 278
-- Name: TABLE "NewsTypes"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."NewsTypes" TO testuser;


--
-- TOC entry 6705 (class 0 OID 0)
-- Dependencies: 279
-- Name: TABLE "NewsletterSubscription"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."NewsletterSubscription" TO testuser;


--
-- TOC entry 6706 (class 0 OID 0)
-- Dependencies: 280
-- Name: TABLE "PageBoilerplateMapParameterCultureDatas"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."PageBoilerplateMapParameterCultureDatas" TO testuser;


--
-- TOC entry 6707 (class 0 OID 0)
-- Dependencies: 281
-- Name: TABLE "PageBoilerplateMapParameters"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."PageBoilerplateMapParameters" TO testuser;


--
-- TOC entry 6708 (class 0 OID 0)
-- Dependencies: 282
-- Name: TABLE "PageBoilerplateMaps"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."PageBoilerplateMaps" TO testuser;


--
-- TOC entry 6709 (class 0 OID 0)
-- Dependencies: 283
-- Name: TABLE "PageTypes"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."PageTypes" TO testuser;


--
-- TOC entry 6710 (class 0 OID 0)
-- Dependencies: 284
-- Name: TABLE "Pages"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."Pages" TO testuser;


--
-- TOC entry 6711 (class 0 OID 0)
-- Dependencies: 285
-- Name: TABLE "PromotionBranchMaps"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."PromotionBranchMaps" TO testuser;


--
-- TOC entry 6712 (class 0 OID 0)
-- Dependencies: 286
-- Name: TABLE "PromotionLogs"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."PromotionLogs" TO testuser;


--
-- TOC entry 6713 (class 0 OID 0)
-- Dependencies: 287
-- Name: TABLE "PromotionTypes"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."PromotionTypes" TO testuser;


--
-- TOC entry 6714 (class 0 OID 0)
-- Dependencies: 288
-- Name: TABLE "Promotions"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."Promotions" TO testuser;


--
-- TOC entry 6715 (class 0 OID 0)
-- Dependencies: 289
-- Name: TABLE "SiteCountryMaps"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."SiteCountryMaps" TO testuser;


--
-- TOC entry 6716 (class 0 OID 0)
-- Dependencies: 290
-- Name: TABLE "Sites"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."Sites" TO testuser;


--
-- TOC entry 6717 (class 0 OID 0)
-- Dependencies: 291
-- Name: TABLE "SocialMedias"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."SocialMedias" TO testuser;


--
-- TOC entry 6718 (class 0 OID 0)
-- Dependencies: 292
-- Name: TABLE "StaticContentDatas"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."StaticContentDatas" TO testuser;


--
-- TOC entry 6719 (class 0 OID 0)
-- Dependencies: 293
-- Name: TABLE "StaticContentTypes"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."StaticContentTypes" TO testuser;


--
-- TOC entry 6720 (class 0 OID 0)
-- Dependencies: 294
-- Name: TABLE "Subscriptions"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."Subscriptions" TO testuser;


--
-- TOC entry 6721 (class 0 OID 0)
-- Dependencies: 295
-- Name: TABLE "TimeSlotMaster"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."TimeSlotMaster" TO testuser;


--
-- TOC entry 6722 (class 0 OID 0)
-- Dependencies: 296
-- Name: TABLE "TimeSlotOverRider"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."TimeSlotOverRider" TO testuser;


--
-- TOC entry 6723 (class 0 OID 0)
-- Dependencies: 297
-- Name: TABLE "UserJobApplications"; Type: ACL; Schema: cms; Owner: postgres
--

GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE cms."UserJobApplications" TO testuser;


--
-- TOC entry 3164 (class 826 OID 31484)
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: cms; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA cms GRANT USAGE ON SEQUENCES TO testuser;


--
-- TOC entry 3165 (class 826 OID 31485)
-- Name: DEFAULT PRIVILEGES FOR FUNCTIONS; Type: DEFAULT ACL; Schema: cms; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA cms GRANT ALL ON FUNCTIONS TO testuser;


--
-- TOC entry 3166 (class 826 OID 31486)
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: cms; Owner: postgres
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA cms GRANT SELECT,INSERT,DELETE,UPDATE ON TABLES TO testuser;


-- Completed on 2025-11-11 12:14:34

--
-- PostgreSQL database dump complete
--

