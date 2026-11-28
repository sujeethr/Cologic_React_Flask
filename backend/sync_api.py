from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from sqlalchemy import create_engine, text, MetaData, Table
from sqlalchemy.orm import sessionmaker
from models import db, SecondaryOrder, SecondaryOrderDetail, Brand, Store, Product, Inventory
from datetime import datetime, UTC, timedelta
import os
from urllib.parse import quote_plus
from dotenv import load_dotenv

load_dotenv()

sync_bp = Blueprint('sync', __name__)

# Live database configuration (set LIVE_DB_* in backend/.env)
LIVE_DB_CONFIG = {
    'host': os.getenv('LIVE_DB_HOST'),
    'database': os.getenv('LIVE_DB_NAME'),
    'user': os.getenv('LIVE_DB_USER'),
    'password': os.getenv('LIVE_DB_PASSWORD'),
    'port': os.getenv('LIVE_DB_PORT', '5432')
}

# Total Sync Configuration - Tables ordered by dependencies (parents first)
TOTAL_SYNC_TABLES = {
    'append_tables': [
        # Transactional order tables - append only (historical data)
        {'name': 'primaryorders', 'id_column': 'primary_order_id'},
        {'name': 'primaryorderdetails', 'id_column': 'primary_order_detail_id'},
        {'name': 'primaryattachmentmaps', 'id_column': 'primary_attachment_iid'},
        
        {'name': 'secondaryorders', 'id_column': 'order_no'},
        {'name': 'secondaryorderdetails', 'id_column': 'order_detail_no'},
        {'name': 'secondaryattachmentmaps', 'id_column': 'secondary_attachment_iid'},
        
        {'name': 'warehouseorders', 'id_column': 'wh_order_id'},
        {'name': 'warehouseorderdetails', 'id_column': 'wh_order_detail_id'},
        {'name': 'warehouseattachmentmaps', 'id_column': 'warehouse_attachment_iid'}
    ],
    'rebuild_tables': [
        # Master data - rebuild to ensure completeness (in dependency order)
        'brands',
        'warehouses',
        'vehicles',
        'products',
        'stores',
        'trips',          # Note: assigned_driver FK may cause issues if employees/appusers doesn't exist
        
        # State/snapshot tables - rebuild for current state
        'city_trip_dates',
        'inventories', 
        'order_counter',
        'tripplannigs',
        
        # Journal tables - rebuild to ensure complete transaction history
        'inventoryjournal',
        'orderjournal'
    ]
}

def get_live_db_engine():
    """Create and return SQLAlchemy engine for live database"""
    missing = [k for k in ('host', 'database', 'user', 'password') if not LIVE_DB_CONFIG[k]]
    if missing:
        raise RuntimeError(
            "Live DB not configured: set "
            + ", ".join(f"LIVE_DB_{'NAME' if k == 'database' else k.upper()}" for k in missing)
            + " in backend/.env"
        )
    connection_string = (
        f"postgresql://{quote_plus(LIVE_DB_CONFIG['user'])}:"
        f"{quote_plus(LIVE_DB_CONFIG['password'])}@"
        f"{LIVE_DB_CONFIG['host']}:"
        f"{LIVE_DB_CONFIG['port']}/"
        f"{LIVE_DB_CONFIG['database']}"
    )
    
    engine = create_engine(
        connection_string,
        pool_timeout=30,
        pool_recycle=300,
        connect_args={
            'connect_timeout': 30,
            'application_name': 'Cologic_Sync_Client'
        }
    )
    return engine



@sync_bp.route('/preview-sync', methods=['POST'])
@jwt_required()
def preview_sync():
    """Preview what would be synced from live database without actually syncing"""
    try:
        # Get current user
        current_user_email = get_jwt_identity()
        
        # Parse request data
        data = request.get_json()
        sync_date = data.get('date')
        order_state = data.get('state')
        
        if not sync_date or not order_state:
            return jsonify({
                'isSuccess': False,
                'message': 'Date and state are required',
                'errors': {'validation': ['Date and state parameters are required']}
            }), 400
        
        # Parse the date
        try:
            parsed_date = datetime.strptime(sync_date, '%Y-%m-%d').date()
        except ValueError:
            return jsonify({
                'isSuccess': False,
                'message': 'Invalid date format. Use YYYY-MM-DD',
                'errors': {'date': ['Invalid date format']}
            }), 400
        
        print(f"🔍 Previewing sync from live DB for user: {current_user_email}")
        print(f"📅 Date: {sync_date}, State: {order_state}")
        
        # Step 1: Find the last order in local database
        last_local_order = db.session.query(SecondaryOrder)\
            .order_by(SecondaryOrder.order_no.desc())\
            .first()
        
        last_order_no = last_local_order.order_no if last_local_order else 0
        
        # Create live database session for preview
        live_engine = get_live_db_engine()
        LiveSession = sessionmaker(bind=live_engine)
        
        preview_data = {
            'last_local_order_no': last_order_no,
            'sync_criteria': {
                'date': sync_date,
                'state': order_state,
                'from_order_no': last_order_no + 1
            },
            'orders_to_sync': [],
            'total_orders': 0,
            'total_order_details': 0,
            'sample_orders': []
        }
        
        with LiveSession() as live_session:
            # Query live database for preview (same query as actual sync)
            if order_state == 'Order Received':
                live_query = text("""
                    SELECT 
                        so.order_no,
                        so.order_brand,
                        so.store_id,
                        so.booking_date,
                        so.delivery_reqd_date,
                        so.order_qty,
                        so.order_city,
                        so.order_locality,
                        so.order_number
                    FROM inventory.secondaryorders so
                    WHERE so.order_no > :last_order_no
                    AND DATE(so.booking_date) <= :sync_date 
                    ORDER BY so.order_no
                """)
                
                live_orders = live_session.execute(live_query, {
                    'last_order_no': last_order_no,
                    'sync_date': parsed_date
                }).fetchall()
            else:
                # For other states (to be implemented)
                live_orders = []
            
            preview_data['total_orders'] = len(live_orders)
            
            # Get sample of first 5 orders for preview
            for i, order in enumerate(live_orders[:5]):
                preview_data['sample_orders'].append({
                    'order_no': order.order_no,
                    'order_number': order.order_number or f'ORD-{order.order_no}',
                    'booking_date': order.booking_date.strftime('%Y-%m-%d') if order.booking_date else '',
                    'city': order.order_city or '',
                    'qty': order.order_qty or 0
                })
            
            # Count total order details for all orders
            if live_orders:
                order_nos = [order.order_no for order in live_orders]
                details_query = text("""
                    SELECT COUNT(*) as total_details
                    FROM inventory.secondaryorderdetails
                    WHERE order_no = ANY(:order_nos)
                """)
                
                details_result = live_session.execute(details_query, {
                    'order_nos': order_nos
                }).fetchone()
                
                preview_data['total_order_details'] = details_result.total_details if details_result else 0
        
        print(f"📊 Preview: {preview_data['total_orders']} orders, {preview_data['total_order_details']} details")
        
        return jsonify({
            'isSuccess': True,
            'message': f'Preview generated: {preview_data["total_orders"]} orders ready to sync',
            'data': preview_data
        }), 200
        
    except Exception as e:
        print(f"❌ Preview operation failed: {str(e)}")
        return jsonify({
            'isSuccess': False,
            'message': f'Preview operation failed: {str(e)}',
            'errors': {'preview': [str(e)]}
        }), 500

@sync_bp.route('/from-live', methods=['POST'])
@jwt_required()
def sync_from_live():
    """Sync data from live database based on selected date and state (actual import)"""
    try:
        # Get current user
        current_user_email = get_jwt_identity()
        
        # Parse request data
        data = request.get_json()
        sync_date = data.get('date')
        order_state = data.get('state')
        
        if not sync_date or not order_state:
            return jsonify({
                'isSuccess': False,
                'message': 'Date and state are required',
                'errors': {'validation': ['Date and state parameters are required']}
            }), 400
        
        # Parse the date
        try:
            parsed_date = datetime.strptime(sync_date, '%Y-%m-%d').date()
        except ValueError:
            return jsonify({
                'isSuccess': False,
                'message': 'Invalid date format. Use YYYY-MM-DD',
                'errors': {'date': ['Invalid date format']}
            }), 400
        
        # Map order states to database values
        state_mapping = {
            'Order Received': 'Order Received',
            'Trip Assigned': 'Trip Assigned', 
            'Loaded Out': 'Loaded Out',
            'Delivered': 'Delivered',
            'Settled': 'Settled'
        }
        
        if order_state not in state_mapping:
            return jsonify({
                'isSuccess': False,
                'message': f'Invalid order state. Must be one of: {list(state_mapping.keys())}',
                'errors': {'state': ['Invalid order state']}
            }), 400
        
        db_state = state_mapping[order_state]
        
        print(f"🔄 Starting sync from live DB for user: {current_user_email}")
        print(f"📅 Date: {sync_date}, State: {order_state} -> {db_state}")
        
        # Step 1: Find the last order in local database to determine sync starting point
        last_local_order = db.session.query(SecondaryOrder)\
            .order_by(SecondaryOrder.order_no.desc())\
            .first()
        
        last_order_no = last_local_order.order_no if last_local_order else 0
        print(f"📊 Last local order number: {last_order_no}")
        
        # Create live database session
        live_engine = get_live_db_engine()
        LiveSession = sessionmaker(bind=live_engine)
        
        synced_orders = 0
        synced_details = 0
        errors = []
        
        with LiveSession() as live_session:
            # Query live database for secondary orders matching criteria
            # For "Order Received" state, we sync orders that are newer than our last local order
            # and were booked up to the selected date
            if order_state == 'Order Received':
                live_query = text("""
                    SELECT 
                        so.order_no,
                        so.order_brand,
                        so.store_id,
                        so.booking_date,
                        so.delivery_reqd_date,
                        so.order_qty,
                        so.order_city,
                        so.order_locality,
                        so.trip_number,
                        so.invoice_date,
                        so.invoice_id,
                        so.invoice_amount,
                        so.cologic_charges,
                        so.order_city_id,
                        so.order_number,
                        so.origin_warehouse_id
                    FROM inventory.secondaryorders so
                    WHERE so.order_no > :last_order_no
                    AND DATE(so.booking_date) <= :sync_date 
                    ORDER BY so.order_no
                """)
                
                live_orders = live_session.execute(live_query, {
                    'last_order_no': last_order_no,
                    'sync_date': parsed_date
                }).fetchall()
            else:
                # For other states, use the original query (to be implemented later)
                live_query = text("""
                    SELECT 
                        so.order_no,
                        so.order_brand,
                        so.store_id,
                        so.booking_date,
                        so.delivery_reqd_date,
                        so.order_qty,
                        so.order_city,
                        so.order_locality,
                        so.trip_number,
                        so.trip_assigned,
                        so.invoice_date,
                        so.invoice_id,
                        so.invoice_amount,
                        so.cologic_charges,
                        so.order_status,
                        so.order_city_id,
                        so.order_number,
                        so.vehicle_id,
                        so.origin_warehouse_id
                    FROM inventory.secondaryorders so
                    WHERE DATE(so.booking_date) = :sync_date 
                    AND so.order_status = :order_state
                    ORDER BY so.order_no
                """)
                
                live_orders = live_session.execute(live_query, {
                    'sync_date': parsed_date,
                    'order_state': db_state
                }).fetchall()
            
            print(f"📦 Found {len(live_orders)} orders in live DB")
            
            for live_order in live_orders:
                try:
                    # Check if order already exists in dev DB
                    existing_order = db.session.query(SecondaryOrder).filter_by(
                        order_no=live_order.order_no
                    ).first()
                    
                    if existing_order:
                        print(f"⚠️  Order {live_order.order_no} already exists in dev DB, skipping...")
                        continue
                    
                    # Create new secondary order in dev DB with state-specific field handling
                    if order_state == 'Order Received':
                        # For "Order Received" state, simulate fresh orders
                        new_order = SecondaryOrder(
                            order_no=live_order.order_no,
                            order_brand=live_order.order_brand,
                            store_id=live_order.store_id,
                            booking_date=live_order.booking_date,
                            delivery_reqd_date=live_order.delivery_reqd_date,
                            order_qty=live_order.order_qty,
                            order_city=live_order.order_city,
                            order_locality=live_order.order_locality,
                            trip_number=live_order.trip_number,
                            invoice_date=live_order.invoice_date,
                            invoice_id=live_order.invoice_id,
                            invoice_amount=live_order.invoice_amount,
                            cologic_charges=live_order.cologic_charges,
                            order_city_id=live_order.order_city_id,
                            order_number=live_order.order_number,
                            origin_warehouse_id=live_order.origin_warehouse_id,
                            # Reset fields to simulate "Order Received" state
                            trip_assigned=None,  # No trip assigned yet
                            vehicle_id=None,     # No vehicle assigned yet  
                            order_status='planned'  # Status = planned for new orders
                        )
                    else:
                        # For other states, preserve the actual state from live DB
                        new_order = SecondaryOrder(
                            order_no=live_order.order_no,
                            order_brand=live_order.order_brand,
                            store_id=live_order.store_id,
                            booking_date=live_order.booking_date,
                            delivery_reqd_date=live_order.delivery_reqd_date,
                            order_qty=live_order.order_qty,
                            order_city=live_order.order_city,
                            order_locality=live_order.order_locality,
                            trip_number=live_order.trip_number,
                            trip_assigned=getattr(live_order, 'trip_assigned', None),
                            invoice_date=live_order.invoice_date,
                            invoice_id=live_order.invoice_id,
                            invoice_amount=live_order.invoice_amount,
                            cologic_charges=live_order.cologic_charges,
                            order_status=getattr(live_order, 'order_status', 'planned'),
                            order_city_id=live_order.order_city_id,
                            order_number=live_order.order_number,
                            vehicle_id=getattr(live_order, 'vehicle_id', None),
                            origin_warehouse_id=live_order.origin_warehouse_id
                        )
                    
                    db.session.add(new_order)
                    synced_orders += 1
                    
                    # Now sync order details for this order
                    live_details_query = text("""
                        SELECT 
                            order_detail_no,
                            order_no,
                            product_id,
                            qty,
                            unit_price,
                            actual_qty,
                            batch_code,
                            mfg_date,
                            exp_date
                        FROM inventory.secondaryorderdetails
                        WHERE order_no = :order_no
                        ORDER BY order_detail_no
                    """)
                    
                    live_details = live_session.execute(live_details_query, {
                        'order_no': live_order.order_no
                    }).fetchall()
                    
                    for live_detail in live_details:
                        # Check if detail already exists
                        existing_detail = db.session.query(SecondaryOrderDetail).filter_by(
                            order_detail_no=live_detail.order_detail_no
                        ).first()
                        
                        if existing_detail:
                            continue
                        
                        # Create order detail with state-specific handling
                        if order_state == 'Order Received':
                            # For "Order Received" state, set actual_qty = 0 (delivery pending)
                            new_detail = SecondaryOrderDetail(
                                order_detail_no=live_detail.order_detail_no,
                                order_no=live_detail.order_no,
                                product_id=live_detail.product_id,
                                qty=live_detail.qty,
                                unit_price=live_detail.unit_price,
                                actual_qty=0,  # Set to 0 for "Order Received" state
                                batch_code=live_detail.batch_code,
                                mfg_date=live_detail.mfg_date,
                                exp_date=live_detail.exp_date
                            )
                        else:
                            # For other states, preserve actual quantities
                            new_detail = SecondaryOrderDetail(
                                order_detail_no=live_detail.order_detail_no,
                                order_no=live_detail.order_no,
                                product_id=live_detail.product_id,
                                qty=live_detail.qty,
                                unit_price=live_detail.unit_price,
                                actual_qty=live_detail.actual_qty,
                                batch_code=live_detail.batch_code,
                                mfg_date=live_detail.mfg_date,
                                exp_date=live_detail.exp_date
                            )
                        
                        db.session.add(new_detail)
                        synced_details += 1
                    
                except Exception as e:
                    errors.append(f"Error syncing order {live_order.order_no}: {str(e)}")
                    print(f"❌ Error syncing order {live_order.order_no}: {str(e)}")
                    continue
            
            # Commit all changes
            db.session.commit()
            
        print(f"✅ Sync completed: {synced_orders} orders, {synced_details} order details")
        
        return jsonify({
            'isSuccess': True,
            'message': f'Successfully synced {synced_orders} orders and {synced_details} order details from live database',
            'data': {
                'synced_orders': synced_orders,
                'synced_order_details': synced_details,
                'sync_date': sync_date,
                'order_state': order_state,
                'errors': errors if errors else None
            }
        }), 200
        
    except Exception as e:
        print(f"❌ Sync operation failed: {str(e)}")
        db.session.rollback()
        return jsonify({
            'isSuccess': False,
            'message': f'Sync operation failed: {str(e)}',
            'errors': {'sync': [str(e)]}
        }), 500

@sync_bp.route('/total-sync/preview', methods=['POST'])
@jwt_required()
def preview_total_sync():
    """Preview total sync operation - show record counts for each table"""
    try:
        print("🔄 Starting total sync preview...")
        live_engine = get_live_db_engine()
        print("✅ Live database engine created successfully")
        
        preview_data = {
            'append_tables': [],
            'rebuild_tables': [],
            'estimated_duration': '5-15 minutes',
            'warnings': [
                'This will sync ALL data from live database',
                'Operation cannot be undone',
                'Database will be locked during sync'
            ]
        }
        
        # Check append tables
        print(f"📋 Checking {len(TOTAL_SYNC_TABLES['append_tables'])} append tables...")
        for table_info in TOTAL_SYNC_TABLES['append_tables']:
            table_name = table_info['name']
            id_column = table_info['id_column']
            
            try:
                print(f"  🔍 Checking table: {table_name} (ID: {id_column})")
                
                # Get max ID in local database
                local_max_query = text(f"SELECT COALESCE(MAX({id_column}), 0) as max_id FROM inventory.{table_name}")
                with db.engine.connect() as local_conn:
                    local_max_result = local_conn.execute(local_max_query).fetchone()
                    local_max_id = local_max_result.max_id if local_max_result else 0
                
                print(f"    📊 Local max ID: {local_max_id}")
                
                # Get count of new records in live database
                live_count_query = text(f"SELECT COUNT(*) as new_count FROM inventory.{table_name} WHERE {id_column} > :max_id")
                with live_engine.connect() as live_conn:
                    live_count_result = live_conn.execute(live_count_query, {'max_id': local_max_id}).fetchone()
                    new_records = live_count_result.new_count if live_count_result else 0
                
                print(f"    📈 New records available: {new_records}")
                
                preview_data['append_tables'].append({
                    'table': table_name,
                    'local_max_id': local_max_id,
                    'new_records': new_records,
                    'action': 'append'
                })
                
            except Exception as table_error:
                print(f"❌ Error checking table {table_name}: {str(table_error)}")
                preview_data['append_tables'].append({
                    'table': table_name,
                    'error': str(table_error),
                    'action': 'append'
                })
        
        # Check rebuild tables
        print(f"🗑️ Checking {len(TOTAL_SYNC_TABLES['rebuild_tables'])} rebuild tables...")
        for table_name in TOTAL_SYNC_TABLES['rebuild_tables']:
            try:
                print(f"  🔍 Checking table: {table_name}")
                
                # Get total count in live database
                live_total_query = text(f"SELECT COUNT(*) as total_count FROM inventory.{table_name}")
                with live_engine.connect() as live_conn:
                    live_total_result = live_conn.execute(live_total_query).fetchone()
                    total_records = live_total_result.total_count if live_total_result else 0
                
                print(f"    📊 Total records: {total_records}")
                
                preview_data['rebuild_tables'].append({
                    'table': table_name,
                    'total_records': total_records,
                    'action': 'rebuild'
                })
                
            except Exception as table_error:
                print(f"❌ Error checking table {table_name}: {str(table_error)}")
                preview_data['rebuild_tables'].append({
                    'table': table_name,
                    'error': str(table_error),
                    'action': 'rebuild'
                })
        
        print("✅ Total sync preview completed successfully")
        return jsonify({
            'isSuccess': True,
            'message': 'Total sync preview completed',
            'data': preview_data
        }), 200
        
    except Exception as e:
        print(f"❌ Total sync preview failed: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({
            'isSuccess': False,
            'message': f'Total sync preview failed: {str(e)}',
            'errors': {'preview': [str(e)]}
        }), 500

@sync_bp.route('/total-sync/execute', methods=['POST'])
@jwt_required()
def execute_total_sync():
    """Execute total sync operation with resilience and progress tracking"""
    try:
        live_engine = get_live_db_engine()
        
        sync_results = {
            'completed_tables': [],
            'failed_tables': [],
            'start_time': datetime.now(UTC).isoformat(),
            'total_records_synced': 0
        }
        
        # Phase 1: Rebuild Tables (MUST RUN FIRST - provides master data for append)
        print("🔄 Starting rebuild tables sync...")
        for table_name in TOTAL_SYNC_TABLES['rebuild_tables']:
            try:
                print(f"🗑️ Rebuilding table: {table_name}")
                
                # Truncate local table
                truncate_query = text(f"TRUNCATE TABLE inventory.{table_name} RESTART IDENTITY CASCADE")
                with db.engine.connect() as local_conn:
                    with local_conn.begin():
                        local_conn.execute(truncate_query)
                
                # Get all records from live database
                select_query = text(f"SELECT * FROM inventory.{table_name}")
                
                with live_engine.connect() as live_conn:
                    live_result = live_conn.execute(select_query)
                    all_records = live_result.fetchall()
                
                if all_records:
                    # Prepare column names
                    columns = [col.replace('inventory.', '') for col in all_records[0]._fields]
                    column_list = ', '.join(columns)
                    placeholder_list = ', '.join([f':{col}' for col in columns])
                    
                    # Insert all records
                    insert_query = text(f"INSERT INTO inventory.{table_name} ({column_list}) VALUES ({placeholder_list})")
                    
                    with db.engine.connect() as local_conn:
                        with local_conn.begin():  # Transaction for this table
                            for record in all_records:
                                # Convert record to dict
                                record_dict = {col: getattr(record, col) for col in columns}
                                
                                # Special handling for trips table - nullify assigned_driver to avoid FK errors
                                if table_name == 'trips' and 'assigned_driver' in record_dict:
                                    record_dict['assigned_driver'] = None
                                    print(f"  ⚠️ Nullified assigned_driver for trip_id {record_dict.get('trip_id')}")
                                
                                local_conn.execute(insert_query, record_dict)
                
                sync_results['completed_tables'].append({
                    'table': table_name,
                    'action': 'rebuild',
                    'records_synced': len(all_records) if all_records else 0
                })
                sync_results['total_records_synced'] += len(all_records) if all_records else 0
                print(f"✅ {table_name}: {len(all_records) if all_records else 0} records rebuilt")
                
            except Exception as table_error:
                error_msg = f"Failed to rebuild {table_name}: {str(table_error)}"
                print(f"❌ {error_msg}")
                sync_results['failed_tables'].append({
                    'table': table_name,
                    'action': 'rebuild',
                    'error': error_msg
                })
                # Continue with next table - resilient approach
                continue
        
        # Phase 2: Append Tables (runs after rebuild to ensure foreign keys exist)
        print("🔄 Starting append tables sync...")
        for table_info in TOTAL_SYNC_TABLES['append_tables']:
            table_name = table_info['name']
            id_column = table_info['id_column']
            
            try:
                print(f"📋 Processing table: {table_name}")
                
                # Get max ID in local database
                local_max_query = text(f"SELECT COALESCE(MAX({id_column}), 0) as max_id FROM inventory.{table_name}")
                with db.engine.connect() as local_conn:
                    local_max_result = local_conn.execute(local_max_query).fetchone()
                    local_max_id = local_max_result.max_id if local_max_result else 0
                
                # Get new records from live database
                sync_query = text(f"SELECT * FROM inventory.{table_name} WHERE {id_column} > :max_id ORDER BY {id_column}")
                
                with live_engine.connect() as live_conn:
                    live_result = live_conn.execute(sync_query, {'max_id': local_max_id})
                    new_records = live_result.fetchall()
                
                if new_records:
                    # Prepare column names (excluding schema prefix)
                    columns = [col.replace('inventory.', '') for col in new_records[0]._fields]
                    column_list = ', '.join(columns)
                    placeholder_list = ', '.join([f':{col}' for col in columns])
                    
                    # Insert new records
                    insert_query = text(f"INSERT INTO inventory.{table_name} ({column_list}) VALUES ({placeholder_list})")
                    
                    with db.engine.connect() as local_conn:
                        with local_conn.begin():  # Transaction for this table
                            for record in new_records:
                                # Convert record to dict
                                record_dict = {col: getattr(record, col) for col in columns}
                                local_conn.execute(insert_query, record_dict)
                    
                    sync_results['completed_tables'].append({
                        'table': table_name,
                        'action': 'append',
                        'records_synced': len(new_records),
                        'local_max_id_before': local_max_id
                    })
                    sync_results['total_records_synced'] += len(new_records)
                    print(f"✅ {table_name}: {len(new_records)} records appended")
                else:
                    sync_results['completed_tables'].append({
                        'table': table_name,
                        'action': 'append',
                        'records_synced': 0,
                        'local_max_id_before': local_max_id
                    })
                    print(f"ℹ️ {table_name}: No new records to sync")
                
            except Exception as table_error:
                error_msg = f"Failed to sync {table_name}: {str(table_error)}"
                print(f"❌ {error_msg}")
                
                # Check if it's a foreign key constraint error
                if "ForeignKeyViolation" in str(table_error) or "foreign key constraint" in str(table_error):
                    print(f"🔗 Foreign key constraint violation detected for {table_name}")
                    print(f"💡 This usually means a parent table needs to be synced first")
                
                sync_results['failed_tables'].append({
                    'table': table_name,
                    'action': 'append',
                    'error': error_msg
                })
                # Continue with next table - resilient approach
                continue
        
        sync_results['end_time'] = datetime.now(UTC).isoformat()
        success = len(sync_results['failed_tables']) == 0
        
        return jsonify({
            'isSuccess': success,
            'message': f'Total sync completed. {len(sync_results["completed_tables"])} tables synced, {len(sync_results["failed_tables"])} failed.',
            'data': sync_results
        }), 200 if success else 207  # 207 = Multi-Status for partial success
        
    except Exception as e:
        print(f"❌ Total sync operation failed: {str(e)}")
        return jsonify({
            'isSuccess': False,
            'message': f'Total sync operation failed: {str(e)}',
            'errors': {'sync': [str(e)]}
        }), 500

@sync_bp.route('/states', methods=['GET'])
@jwt_required()
def get_available_states():
    """Get list of available order states for sync"""
    try:
        # Updated to match actual database states and workflow
        states = [
            'Order Received',  # Initial state - orders just placed
            'Trip Assigned',   # Orders assigned to a trip
            'Loaded Out',      # Orders loaded into vehicle  
            'Delivered',       # Orders delivered to customer
            'Settled'          # Orders completed and paid
        ]
        
        return jsonify({
            'isSuccess': True,
            'message': 'Available order states retrieved successfully',
            'data': {'states': states}
        }), 200
        
    except Exception as e:
        print(f"❌ Error getting states: {str(e)}")
        return jsonify({
            'isSuccess': False,
            'message': f'Error retrieving states: {str(e)}',
            'errors': {'states': [str(e)]}
        }), 500

@sync_bp.route('/total-sync/preview-reset', methods=['POST'])
@jwt_required()
def preview_reset_by_date():
    """Preview what would be deleted in date-based reset"""
    try:
        data = request.get_json()
        reset_date = data.get('reset_date')
        
        if not reset_date:
            return jsonify({
                'isSuccess': False,
                'message': 'Reset date is required',
                'errors': {'validation': ['reset_date parameter is required']}
            }), 400
        
        try:
            parsed_date = datetime.strptime(reset_date, '%Y-%m-%d').date()
        except ValueError:
            return jsonify({
                'isSuccess': False,
                'message': 'Invalid date format. Use YYYY-MM-DD',
                'errors': {'date': ['Invalid date format']}
            }), 400
        
        print(f"🔍 Previewing date-based reset for date: {reset_date}")
        
        preview_data = {
            'reset_date': reset_date,
            'tables_affected': [],
            'warnings': [
                'This will DELETE all transactional data >= selected date',
                'Master data (stores, products, brands) will be preserved',
                'Operation is IRREVERSIBLE - make sure you have a backup!'
            ]
        }
        
        with db.engine.connect() as conn:
            # Preview warehouseorders
            result = conn.execute(text("""
                SELECT COUNT(*) as count FROM inventory.warehouseorders
                WHERE wh_current_date >= :reset_date
            """), {'reset_date': parsed_date}).fetchone()
            wh_orders = result.count if result else 0
            
            result = conn.execute(text("""
                SELECT COUNT(*) as count FROM inventory.warehouseorderdetails
                WHERE wh_order_id IN (
                    SELECT wh_order_id FROM inventory.warehouseorders
                    WHERE wh_current_date >= :reset_date
                )
            """), {'reset_date': parsed_date}).fetchone()
            wh_details = result.count if result else 0
            
            preview_data['tables_affected'].append({
                'table': 'warehouseorders',
                'records_to_delete': wh_orders,
                'date_field': 'wh_current_date'
            })
            preview_data['tables_affected'].append({
                'table': 'warehouseorderdetails',
                'records_to_delete': wh_details,
                'date_field': 'parent: warehouseorders.wh_current_date'
            })
            
            # Preview secondaryorders
            result = conn.execute(text("""
                SELECT COUNT(*) as count FROM inventory.secondaryorders
                WHERE booking_date >= :reset_date
            """), {'reset_date': parsed_date}).fetchone()
            so_orders = result.count if result else 0
            
            result = conn.execute(text("""
                SELECT COUNT(*) as count FROM inventory.secondaryorderdetails
                WHERE order_no IN (
                    SELECT order_no FROM inventory.secondaryorders
                    WHERE booking_date >= :reset_date
                )
            """), {'reset_date': parsed_date}).fetchone()
            so_details = result.count if result else 0
            
            preview_data['tables_affected'].append({
                'table': 'secondaryorders',
                'records_to_delete': so_orders,
                'date_field': 'booking_date'
            })
            preview_data['tables_affected'].append({
                'table': 'secondaryorderdetails',
                'records_to_delete': so_details,
                'date_field': 'parent: secondaryorders.booking_date'
            })
            
            # Preview secondaryattachmentmaps
            result = conn.execute(text("""
                SELECT COUNT(*) as count FROM inventory.secondaryattachmentmaps
                WHERE secondary_order_no IN (
                    SELECT order_no FROM inventory.secondaryorders
                    WHERE booking_date >= :reset_date
                )
            """), {'reset_date': parsed_date}).fetchone()
            so_attachments = result.count if result else 0
            
            preview_data['tables_affected'].append({
                'table': 'secondaryattachmentmaps',
                'records_to_delete': so_attachments,
                'date_field': 'parent: secondaryorders.booking_date'
            })
            
            # Preview primaryorders
            result = conn.execute(text("""
                SELECT COUNT(*) as count FROM inventory.primaryorders
                WHERE primary_order_booking_date >= :reset_date
            """), {'reset_date': parsed_date}).fetchone()
            po_orders = result.count if result else 0
            
            result = conn.execute(text("""
                SELECT COUNT(*) as count FROM inventory.primaryorderdetails
                WHERE primary_order_id IN (
                    SELECT primary_order_id FROM inventory.primaryorders
                    WHERE primary_order_booking_date >= :reset_date
                )
            """), {'reset_date': parsed_date}).fetchone()
            po_details = result.count if result else 0
            
            preview_data['tables_affected'].append({
                'table': 'primaryorders',
                'records_to_delete': po_orders,
                'date_field': 'primary_order_booking_date'
            })
            preview_data['tables_affected'].append({
                'table': 'primaryorderdetails',
                'records_to_delete': po_details,
                'date_field': 'parent: primaryorders.primary_order_booking_date'
            })
            
            # Preview primaryattachmentmaps
            result = conn.execute(text("""
                SELECT COUNT(*) as count FROM inventory.primaryattachmentmaps
                WHERE primary_order_id IN (
                    SELECT primary_order_id FROM inventory.primaryorders
                    WHERE primary_order_booking_date >= :reset_date
                )
            """), {'reset_date': parsed_date}).fetchone()
            po_attachments = result.count if result else 0
            
            preview_data['tables_affected'].append({
                'table': 'primaryattachmentmaps',
                'records_to_delete': po_attachments,
                'date_field': 'parent: primaryorders.primary_order_booking_date'
            })
            
            # Preview warehouseattachmentmaps
            result = conn.execute(text("""
                SELECT COUNT(*) as count FROM inventory.warehouseattachmentmaps
                WHERE wh_order_id NOT IN (SELECT wh_order_id FROM inventory.warehouseorders)
                   OR wh_order_id IN (
                       SELECT wh_order_id FROM inventory.warehouseorders
                       WHERE wh_current_date >= :reset_date
                          OR linked_secondary_order_id IN (
                              SELECT order_no FROM inventory.secondaryorders
                              WHERE booking_date >= :reset_date
                          )
                   )
            """), {'reset_date': parsed_date}).fetchone()
            wh_attachments = result.count if result else 0
            
            preview_data['tables_affected'].append({
                'table': 'warehouseattachmentmaps',
                'records_to_delete': wh_attachments,
                'date_field': 'parent: warehouseorders'
            })
            
            # Preview trip_assignments
            result = conn.execute(text("""
                SELECT COUNT(*) as count FROM inventory.trip_assignments
                WHERE assigned_date >= :reset_date
            """), {'reset_date': parsed_date}).fetchone()
            ta_count = result.count if result else 0
            
            preview_data['tables_affected'].append({
                'table': 'trip_assignments',
                'records_to_delete': ta_count,
                'date_field': 'assigned_date'
            })
            
            # Preview trips
            result = conn.execute(text("""
                SELECT COUNT(*) as count FROM inventory.trips
                WHERE trip_date >= :reset_date
            """), {'reset_date': parsed_date}).fetchone()
            trips_count = result.count if result else 0
            
            preview_data['tables_affected'].append({
                'table': 'trips',
                'records_to_delete': trips_count,
                'date_field': 'trip_date'
            })
        
        total_to_delete = sum(t['records_to_delete'] for t in preview_data['tables_affected'])
        preview_data['total_records_to_delete'] = total_to_delete
        
        print(f"📊 Preview: {total_to_delete} total records would be deleted")
        
        return jsonify({
            'isSuccess': True,
            'message': f'Preview completed: {total_to_delete} total records would be deleted',
            'data': preview_data
        }), 200
        
    except Exception as e:
        print(f"❌ Preview failed: {str(e)}")
        return jsonify({
            'isSuccess': False,
            'message': f'Preview failed: {str(e)}',
            'errors': {'preview': [str(e)]}
        }), 500

@sync_bp.route('/total-sync/reset-by-date', methods=['POST'])
@jwt_required()
def reset_by_date():
    """Reset transactional data from a specific date onwards before total sync"""
    try:
        current_user_email = get_jwt_identity()
        data = request.get_json()
        reset_date = data.get('reset_date')
        auto_sync = data.get('auto_sync', False)  # Optional: auto-trigger total sync after reset
        
        if not reset_date:
            return jsonify({
                'isSuccess': False,
                'message': 'Reset date is required',
                'errors': {'validation': ['reset_date parameter is required (format: YYYY-MM-DD)']}
            }), 400
        
        # Parse and validate date
        try:
            parsed_date = datetime.strptime(reset_date, '%Y-%m-%d').date()
        except ValueError:
            return jsonify({
                'isSuccess': False,
                'message': 'Invalid date format. Use YYYY-MM-DD',
                'errors': {'date': ['Invalid date format']}
            }), 400
        
        print(f"🗑️ Starting date-based reset for user: {current_user_email}")
        print(f"📅 Reset date: {reset_date} (all data >= this date will be deleted)")
        
        deletion_summary = {}
        
        with db.engine.connect() as conn:
            with conn.begin():  # Single transaction for all deletions
                
                # CORRECT DELETION ORDER: Delete children before parents, and tables with FKs before referenced tables
                
                # 1. Delete warehouseorderdetails (child of warehouseorders)
                # Must delete for ALL warehouseorders that link to secondaryorders >= reset_date
                print("  🗑️ Deleting warehouseorderdetails...")
                delete_whod = text("""
                    WITH orders_to_delete AS (
                        SELECT wh_order_id
                        FROM inventory.warehouseorders
                        WHERE wh_current_date >= :reset_date
                           OR linked_secondary_order_id IN (
                               SELECT order_no 
                               FROM inventory.secondaryorders 
                               WHERE booking_date >= :reset_date
                           )
                    )
                    DELETE FROM inventory.warehouseorderdetails
                    WHERE wh_order_id IN (SELECT wh_order_id FROM orders_to_delete)
                """)
                result = conn.execute(delete_whod, {'reset_date': parsed_date})
                deletion_summary['warehouseorderdetails'] = result.rowcount
                print(f"    ✅ Deleted {result.rowcount} warehouseorderdetails")
                
                # 2. Delete warehouseorders (references secondaryorders via FK)
                # Delete by date OR if they reference any secondaryorder being deleted
                print("  🗑️ Deleting warehouseorders...")
                delete_who = text("""
                    DELETE FROM inventory.warehouseorders
                    WHERE wh_current_date >= :reset_date
                       OR linked_secondary_order_id IN (
                           SELECT order_no 
                           FROM inventory.secondaryorders 
                           WHERE booking_date >= :reset_date
                       )
                """)
                result = conn.execute(delete_who, {'reset_date': parsed_date})
                deletion_summary['warehouseorders'] = result.rowcount
                print(f"    ✅ Deleted {result.rowcount} warehouseorders")
                
                # 3. Delete secondaryattachmentmaps (references secondaryorders)
                print("  🗑️ Deleting secondaryattachmentmaps...")
                delete_sam = text("""
                    WITH orders_to_delete AS (
                        SELECT order_no
                        FROM inventory.secondaryorders
                        WHERE booking_date >= :reset_date
                    )
                    DELETE FROM inventory.secondaryattachmentmaps
                    WHERE secondary_order_no IN (SELECT order_no FROM orders_to_delete)
                """)
                result = conn.execute(delete_sam, {'reset_date': parsed_date})
                deletion_summary['secondaryattachmentmaps'] = result.rowcount
                print(f"    ✅ Deleted {result.rowcount} secondaryattachmentmaps")
                
                # 4. Delete secondaryorderdetails (child of secondaryorders)
                print("  🗑️ Deleting secondaryorderdetails...")
                delete_sod = text("""
                    WITH orders_to_delete AS (
                        SELECT order_no
                        FROM inventory.secondaryorders
                        WHERE booking_date >= :reset_date
                    )
                    DELETE FROM inventory.secondaryorderdetails
                    WHERE order_no IN (SELECT order_no FROM orders_to_delete)
                """)
                result = conn.execute(delete_sod, {'reset_date': parsed_date})
                deletion_summary['secondaryorderdetails'] = result.rowcount
                print(f"    ✅ Deleted {result.rowcount} secondaryorderdetails")
                
                # 5. Delete secondaryorders (now safe after all FKs deleted)
                print("  🗑️ Deleting secondaryorders...")
                delete_so = text("""
                    DELETE FROM inventory.secondaryorders
                    WHERE booking_date >= :reset_date
                """)
                result = conn.execute(delete_so, {'reset_date': parsed_date})
                deletion_summary['secondaryorders'] = result.rowcount
                print(f"    ✅ Deleted {result.rowcount} secondaryorders")
                
                # 6. Delete primaryattachmentmaps (references primaryorders)
                print("  🗑️ Deleting primaryattachmentmaps...")
                delete_pam = text("""
                    WITH orders_to_delete AS (
                        SELECT primary_order_id
                        FROM inventory.primaryorders
                        WHERE primary_order_booking_date >= :reset_date
                    )
                    DELETE FROM inventory.primaryattachmentmaps
                    WHERE primary_order_id IN (SELECT primary_order_id FROM orders_to_delete)
                """)
                result = conn.execute(delete_pam, {'reset_date': parsed_date})
                deletion_summary['primaryattachmentmaps'] = result.rowcount
                print(f"    ✅ Deleted {result.rowcount} primaryattachmentmaps")
                
                # 7. Delete primaryorderdetails (child of primaryorders)
                print("  🗑️ Deleting primaryorderdetails...")
                delete_pod = text("""
                    WITH orders_to_delete AS (
                        SELECT primary_order_id
                        FROM inventory.primaryorders
                        WHERE primary_order_booking_date >= :reset_date
                    )
                    DELETE FROM inventory.primaryorderdetails
                    WHERE primary_order_id IN (SELECT primary_order_id FROM orders_to_delete)
                """)
                result = conn.execute(delete_pod, {'reset_date': parsed_date})
                deletion_summary['primaryorderdetails'] = result.rowcount
                print(f"    ✅ Deleted {result.rowcount} primaryorderdetails")
                
                # 8. Delete primaryorders (parent)
                print("  🗑️ Deleting primaryorders...")
                delete_po = text("""
                    DELETE FROM inventory.primaryorders
                    WHERE primary_order_booking_date >= :reset_date
                """)
                result = conn.execute(delete_po, {'reset_date': parsed_date})
                deletion_summary['primaryorders'] = result.rowcount
                print(f"    ✅ Deleted {result.rowcount} primaryorders")
                
                # 9. Delete warehouseattachmentmaps (references warehouseorders - already deleted above)
                print("  🗑️ Deleting warehouseattachmentmaps...")
                delete_wam = text("""
                    DELETE FROM inventory.warehouseattachmentmaps
                    WHERE wh_order_id NOT IN (SELECT wh_order_id FROM inventory.warehouseorders)
                """)
                result = conn.execute(delete_wam, {'reset_date': parsed_date})
                deletion_summary['warehouseattachmentmaps'] = result.rowcount
                print(f"    ✅ Deleted {result.rowcount} warehouseattachmentmaps")
                
                # 10. Delete trip_assignments first (before trips)
                print("  🗑️ Deleting trip_assignments...")
                delete_ta = text("""
                    DELETE FROM inventory.trip_assignments
                    WHERE assigned_date >= :reset_date
                       OR trip_id IN (
                           SELECT trip_id FROM inventory.trips
                           WHERE trip_date >= :reset_date
                       )
                """)
                result = conn.execute(delete_ta, {'reset_date': parsed_date})
                deletion_summary['trip_assignments'] = result.rowcount
                print(f"    ✅ Deleted {result.rowcount} trip_assignments")
                
                # 11. Update secondaryorders to remove trip references before deleting trips
                print("  🗑️ Nullifying trip references in remaining secondaryorders...")
                nullify_trips = text("""
                    UPDATE inventory.secondaryorders
                    SET trip_assigned = NULL
                    WHERE trip_assigned IN (
                        SELECT trip_id FROM inventory.trips
                        WHERE trip_date >= :reset_date
                    )
                """)
                result = conn.execute(nullify_trips, {'reset_date': parsed_date})
                print(f"    ✅ Nullified {result.rowcount} trip references")
                
                # 12. Delete trips (now safe after references removed)
                print("  🗑️ Deleting trips...")
                delete_trips = text("""
                    DELETE FROM inventory.trips
                    WHERE trip_date >= :reset_date
                """)
                result = conn.execute(delete_trips, {'reset_date': parsed_date})
                deletion_summary['trips'] = result.rowcount
                print(f"    ✅ Deleted {result.rowcount} trips")
        
        total_deleted = sum(deletion_summary.values())
        print(f"✅ Date-based reset completed: {total_deleted} total records deleted")
        
        message = f'Successfully reset data from {reset_date} onwards. {total_deleted} total records deleted.'
        if auto_sync:
            message += ' Auto-sync will be triggered next.'
        
        return jsonify({
            'isSuccess': True,
            'message': message,
            'data': {
                'reset_date': reset_date,
                'deletion_summary': deletion_summary,
                'total_records_deleted': total_deleted,
                'auto_sync': auto_sync  # Flag for frontend to trigger sync
            }
        }), 200
        
    except Exception as e:
        print(f"❌ Date-based reset failed: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({
            'isSuccess': False,
            'message': f'Date-based reset failed: {str(e)}',
            'errors': {'reset': [str(e)]}
        }), 500