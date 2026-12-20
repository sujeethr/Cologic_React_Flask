"""
Read-only tools for the Cologic AI assistant (phase 1).

Every tool runs on the dedicated read-only database login (ASSISTANT_DB_USER), which can
only SELECT from the inventory schema; writes, server files and other schemas are refused
by PostgreSQL itself, whatever SQL the model writes.
"""
import datetime
import decimal
import json
import os
import re

import psycopg2

MAX_ROWS = 200  # rows returned to the model per tool call

# Tables described to the model for report queries (columns are read live from the database)
REPORT_TABLES = [
    'secondaryorders', 'secondaryorderdetails', 'primaryorders', 'primaryorderdetails',
    'warehouseorders', 'warehouseorderdetails', 'stores', 'products', 'brands', 'warehouses',
    'cities', 'inventories', 'inventoryjournal', 'trips', 'vehicles',
    # Contract Management (price book)
    'servicecategories', 'serviceitems', 'citypricelist', 'brandpricelist',
    'brand_contracts', 'brand_contract_lines', 'order_charges', 'status_codes', 'orderjournal', 'planning_rules',
    # New price book (migrations 007-021)
    'price_lookups', 'service_terms', 'billed_reference', 'billed_vs_colo', 'transport_resources', 'transport_addons', 'transport_bundles',
    'transport_bundle_components', 'transport_city_rates', 'transport_agreements', 'transport_agreement_lines',
    'warehouse_resources', 'warehouse_addons', 'warehouse_bundles', 'warehouse_bundle_components',
    'warehouse_city_rates', 'storage_capacity', 'warehouse_agreements', 'warehouse_agreement_lines', 'fleet_vehicles',
    # Vehicle IDs, trucks, vendors (025)
    'registrations', 'vehicle_regn_periods', 'vendors',
    # Transport: quote -> trip -> bill (027)
    'location_types', 'locations', 'drivers', 'transport_quotes', 'transport_quote_lines', 'transport_quote_history',
    'usage',                                  # v2 usage (044)
    'invoices', 'invoice_lines', 'receipts', 'credit_notes', 'credit_note_lines', 'invoice_allocations',   # v2 invoices (045)
    'invoice_balances', 'customer_ledger', 'number_series',
    'vendor_bills', 'vendor_bill_lines', 'payments', 'bill_allocations', 'bill_balances', 'vendor_ledger',   # v2 payables (046)
    'colo_trips', 'colo_trip_stops', 'transport_trip_charges', 'transport_rate_decisions', 'transport_alerts',
    'colo_roles', 'colo_login_roles',
    # Billing transactions (028)
    'transport_txns', 'transport_txn_lines', 'storage_txns', 'storage_txn_lines', 'material_movements',
    'transport_trip_positions',
    # Contracting v2 masters (037): parties = customers (party_id = brand_id) + vendors (party_id >= 100000);
    # brands / vendors are now views over parties
    'parties', 'party_contacts', 'service_categories', 'lookups', 'vehicle_types',
    # v2 catalogue (039)
    'items', 'item_addons', 'rate_card',
    # v2 agreements (042)
    'agreements', 'agreement_lines', 'agreement_line_prices',
]

# Personal / secret columns the assistant must not see. The database login should not be able to read them
# (migrations 025 / 027 grant column lists), but a schema-wide grant can widen that, so they are also left out of the
# schema description, refused in report SQL and masked in any result.
SENSITIVE_COLUMNS = {'licence_no', 'aadhaar_last4', 'gps_login', 'gps_password_enc', 'file_bytes'}
_SENSITIVE_RE = re.compile(r'\b(' + '|'.join(SENSITIVE_COLUMNS) + r')\b', re.IGNORECASE)

_SHORT_TYPES = {
    'character varying': 'varchar', 'timestamp without time zone': 'timestamp',
    'timestamp with time zone': 'timestamptz', 'time without time zone': 'time', 'double precision': 'float',
    'ARRAY': 'array',
}


def _conn():
    return psycopg2.connect(
        host=os.getenv('DB_HOST', '127.0.0.1'),
        port=os.getenv('DB_PORT', '5432'),
        dbname=os.getenv('DB_NAME', 'cologictest'),
        user=os.getenv('ASSISTANT_DB_USER'),
        password=os.getenv('ASSISTANT_DB_PASSWORD'),
        options='-c default_transaction_read_only=on -c statement_timeout=15000',
        connect_timeout=10,
    )


def _jsonable(v):
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (datetime.datetime, datetime.date)):
        return v.isoformat()
    return v


def _query(sql, params=None, limit=MAX_ROWS):
    conn = _conn()
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        columns = [d[0] for d in cur.description]
        rows = cur.fetchmany(limit + 1)
        truncated = len(rows) > limit
        rows = [[_jsonable(v) for v in r] for r in rows[:limit]]
        return {'columns': columns, 'rows': rows, 'row_count': len(rows), 'truncated': truncated}
    finally:
        conn.rollback()
        conn.close()


def schema_description():
    """Columns of the report tables, for the system prompt."""
    lines = []
    conn = _conn()
    try:
        cur = conn.cursor()
        for t in REPORT_TABLES:
            cur.execute(
                """SELECT column_name, data_type FROM information_schema.columns
                   WHERE table_schema = 'inventory' AND table_name = %s ORDER BY ordinal_position""", (t,))
            cols = ', '.join(f'{c} ({_SHORT_TYPES.get(ty, ty)})' for c, ty in cur.fetchall()
                             if c not in SENSITIVE_COLUMNS)
            if cols:   # a table the login cannot read (or not created yet) is left out
                lines.append(f'inventory.{t}: {cols}')
    finally:
        conn.close()
    return '\n'.join(lines)


# --------------------------------------------------------------------------- tools

def find_master_data(kind, search, limit=20):
    limit = max(1, min(int(limit or 20), 50))
    like = f'%{search}%'
    queries = {
        'store': ("""SELECT s.store_id, s.store_name, s.store_locality, c.city_name AS city, s.brand_master, s.status
                     FROM inventory.stores s LEFT JOIN inventory.cities c ON c.city_id = s.city_id
                     WHERE s.store_name ILIKE %s OR s.store_locality ILIKE %s OR s.address ILIKE %s
                     ORDER BY s.store_name""", (like, like, like)),
        'product': ("""SELECT p.product_id, p.product_name, b.brand_name, p.sku_id, p.product_category, p.mrp
                       FROM inventory.products p LEFT JOIN inventory.brands b ON b.brand_id = p.brand_id
                       WHERE p.product_name ILIKE %s OR p.sku_id ILIKE %s OR p.sku_name ILIKE %s
                       ORDER BY p.product_name""", (like, like, like)),
        'brand': ("""SELECT brand_id, brand_name, legal_entity, active FROM inventory.brands
                     WHERE brand_name ILIKE %s OR legal_entity ILIKE %s ORDER BY brand_name""", (like, like)),
        'warehouse': ("""SELECT w.warehouse_id, w.warehouse_name, w.wh_type, c.city_name AS city, b.brand_name
                         FROM inventory.warehouses w
                         LEFT JOIN inventory.cities c ON c.city_id = w.warehouse_parent_city_id
                         LEFT JOIN inventory.brands b ON b.brand_id = w.brand_id
                         WHERE w.warehouse_name ILIKE %s OR c.city_name ILIKE %s ORDER BY w.warehouse_name""",
                      (like, like)),
        'vehicle': ("""SELECT vehicleiid, vehicleid, vehiclename, vehicletype, vehiclecapacity, city
                       FROM inventory.vehicles WHERE vehicleid ILIKE %s OR vehiclename ILIKE %s OR city ILIKE %s
                       ORDER BY vehicleid""", (like, like, like)),
    }
    if kind not in queries:
        return {'error': f'kind must be one of {", ".join(queries)}'}
    sql, params = queries[kind]
    return _query(sql + f' LIMIT {limit + 1}', params, limit)


def get_order(order_number):
    """A secondary (S-...) or primary (P-...) order with its lines."""
    num = str(order_number).strip()
    head = _query(
        """SELECT o.order_no, o.order_number, o.order_status, o.booking_date, o.delivery_reqd_date,
                  b.brand_name, s.store_name, o.order_city, o.order_locality, o.invoice_id, o.invoice_amount,
                  o.order_qty, o.trip_assigned, t.trip_date, t.trip_status, o.vehicle_id, o.delivered_time,
                  (SELECT COUNT(*) FROM inventory.secondaryattachmentmaps m WHERE m.secondary_order_no = o.order_no) AS attachments
           FROM inventory.secondaryorders o
           LEFT JOIN inventory.brands b ON b.brand_id = o.order_brand
           LEFT JOIN inventory.stores s ON s.store_id = o.store_id
           LEFT JOIN inventory.colo_trips t ON t.trip_id = o.trip_assigned
           WHERE o.order_number = %s OR o.order_no::text = %s""", (num, num), 5)
    if head['rows']:
        order_no = head['rows'][0][0]
        lines = _query(
            """SELECT d.product_id, p.product_name, d.qty, d.actual_qty, d.unit_price, d.batch_code
               FROM inventory.secondaryorderdetails d LEFT JOIN inventory.products p ON p.product_id = d.product_id
               WHERE d.order_no = %s ORDER BY d.order_detail_no""", (order_no,))
        return {'type': 'secondary', 'header': head, 'lines': lines}
    head = _query(
        """SELECT o.primary_order_id, o.order_number, o.primary_order_status, o.primary_order_booking_date,
                  o.primary_order_planned_date, o.primary_order_actual_date, b.brand_name,
                  ow.warehouse_name AS origin, dw.warehouse_name AS destination, c.city_name AS city,
                  o.primary_order_total_qty, o.trip_assigned, o.order_type_name
           FROM inventory.primaryorders o
           LEFT JOIN inventory.brands b ON b.brand_id = o.primary_order_brand_id
           LEFT JOIN inventory.warehouses ow ON ow.warehouse_id = o.origin_wh_id
           LEFT JOIN inventory.warehouses dw ON dw.warehouse_id = o.destination_wh_id
           LEFT JOIN inventory.cities c ON c.city_id = dw.warehouse_parent_city_id
           WHERE o.order_number = %s OR o.primary_order_id::text = %s""", (num, num), 5)
    if head['rows']:
        oid = head['rows'][0][0]
        lines = _query(
            """SELECT d.product_id, p.product_name, d.planned_qty, d.actual_qty, d.batch_code
               FROM inventory.primaryorderdetails d LEFT JOIN inventory.products p ON p.product_id = d.product_id
               WHERE d.primary_order_id = %s ORDER BY d.primary_order_detail_id""", (oid,))
        return {'type': 'primary', 'header': head, 'lines': lines}
    return {'error': f'No secondary or primary order found for "{num}"'}


def stock_on_hand(product_search=None, warehouse_search=None, city=None, include_zero=False):
    where, params = [], []
    if product_search:
        where.append('(p.product_name ILIKE %s OR p.sku_id ILIKE %s)')
        params += [f'%{product_search}%'] * 2
    if warehouse_search:
        where.append('w.warehouse_name ILIKE %s')
        params.append(f'%{warehouse_search}%')
    if city:
        where.append('c.city_name ILIKE %s')
        params.append(f'%{city}%')
    if not include_zero:
        where.append('COALESCE(i.quantity_available, 0) <> 0')
    sql = f"""SELECT w.warehouse_name, c.city_name AS city, b.brand_name, p.product_name, i.batch_code,
                     i.quantity_available, i.quantity_booked_inward, i.quantity_booked_outward, i.exp_date
              FROM inventory.inventories i
              LEFT JOIN inventory.products p ON p.product_id = i.product_id
              LEFT JOIN inventory.brands b ON b.brand_id = COALESCE(i.brand_id, p.brand_id)
              LEFT JOIN inventory.warehouses w ON w.warehouse_id = i.warehouse_id
              LEFT JOIN inventory.cities c ON c.city_id = w.warehouse_parent_city_id
              {'WHERE ' + ' AND '.join(where) if where else ''}
              ORDER BY w.warehouse_name, p.product_name"""
    return _query(sql, params)


_SQL_START = re.compile(r'^\s*(select|with)\b', re.IGNORECASE)


def run_report_query(sql, title=''):
    text = sql.strip().rstrip(';').strip()
    if not _SQL_START.match(text):
        return {'error': 'Only a single SELECT (or WITH ... SELECT) query is allowed.'}
    if ';' in text:
        return {'error': 'Only one statement is allowed (remove the extra ";").'}
    if _SENSITIVE_RE.search(text) or re.search(r'\btransport_documents\b', text, re.IGNORECASE):
        return {'error': 'Driver licence / Aadhaar numbers, vendor GPS logins and uploaded documents are not '
                         'available to the assistant.'}
    try:
        result = _query(text)
    except psycopg2.Error as e:
        return {'error': f'SQL error: {str(e).strip()}'}
    hidden = [i for i, c in enumerate(result['columns']) if c.lower() in SENSITIVE_COLUMNS]
    for row in result['rows']:
        for i in hidden:
            row[i] = '(hidden)'
    result['title'] = title
    return result


# --------------------------------------------------------------------------- definitions

def _schema(properties, required):
    return {'type': 'object', 'properties': properties, 'required': required, 'additionalProperties': False}


TOOL_DEFINITIONS = [
    {
        'name': 'find_master_data',
        'description': ('Search master data by partial name (case-insensitive): stores, products, brands, '
                        'warehouses or vehicles. Use it to resolve names a user mentions, or to check whether '
                        'something exists before reporting on it.'),
        'strict': True,
        'input_schema': _schema({
            'kind': {'type': 'string', 'enum': ['store', 'product', 'brand', 'warehouse', 'vehicle']},
            'search': {'type': 'string', 'description': 'Part of the name, locality, SKU or city'},
            'limit': {'type': 'integer', 'description': 'Max rows, 1-50 (default 20)'},
        }, ['kind', 'search', 'limit']),
    },
    {
        'name': 'get_order',
        'description': ('Get one order with its line items, by order number (e.g. S-11-2026-8620 for a secondary '
                        'order, P-11-2026-585 for a primary order) or by internal order id.'),
        'strict': True,
        'input_schema': _schema({
            'order_number': {'type': 'string'},
        }, ['order_number']),
    },
    {
        'name': 'stock_on_hand',
        'description': ('Current stock (inventories) by warehouse, product and batch. All filters are optional '
                        'partial matches; pass an empty string to skip one.'),
        'strict': True,
        'input_schema': _schema({
            'product_search': {'type': 'string'},
            'warehouse_search': {'type': 'string'},
            'city': {'type': 'string'},
            'include_zero': {'type': 'boolean', 'description': 'Include rows with zero quantity'},
        }, ['product_search', 'warehouse_search', 'city', 'include_zero']),
    },
    {
        'name': 'run_report_query',
        'description': ('Run one read-only PostgreSQL SELECT against the inventory schema for counts, totals, '
                        'lists and reports. Always use schema-qualified names (inventory.secondaryorders) and add '
                        f'ORDER BY. At most {MAX_ROWS} rows come back (truncated=true means there were more: '
                        'aggregate instead). The rows are also shown to the user as a downloadable table, '
                        'so give it a short human title.'),
        'strict': True,
        'input_schema': _schema({
            'sql': {'type': 'string'},
            'title': {'type': 'string', 'description': 'Short title for the result table'},
        }, ['sql', 'title']),
    },
]

_IMPLEMENTATIONS = {
    'find_master_data': lambda a: find_master_data(a['kind'], a['search'], a.get('limit', 20)),
    'get_order': lambda a: get_order(a['order_number']),
    'stock_on_hand': lambda a: stock_on_hand(a.get('product_search') or None, a.get('warehouse_search') or None,
                                             a.get('city') or None, bool(a.get('include_zero'))),
    'run_report_query': lambda a: run_report_query(a['sql'], a.get('title', '')),
}


def execute(name, args):
    """Run a tool; returns (result_dict, is_error)."""
    fn = _IMPLEMENTATIONS.get(name)
    if not fn:
        return {'error': f'Unknown tool {name}'}, True
    try:
        result = fn(args or {})
    except Exception as e:  # report to the model instead of failing the chat
        return {'error': f'{type(e).__name__}: {e}'}, True
    return result, 'error' in result


def to_text(result):
    return json.dumps(result, default=str, ensure_ascii=False)
