from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from sqlalchemy import create_engine, text, MetaData, Table
from sqlalchemy.orm import sessionmaker
from models import db, SecondaryOrder, SecondaryOrderDetail, Brand, Store, Product, Inventory
from datetime import datetime, UTC, timedelta
import os
from dotenv import load_dotenv

load_dotenv()

sync_bp = Blueprint('sync', __name__)

# Live database configuration
LIVE_DB_CONFIG = {
    'host': '34.121.161.198',
    'database': 'UATCologic',
    'user': 'uatuser_ro',
    'password': 'gE5RtMsbrvkqBYw',
    'port': '5432'
}

def get_live_db_engine():
    """Create and return SQLAlchemy engine for live database"""
    connection_string = (
        f"postgresql://{LIVE_DB_CONFIG['user']}:"
        f"{LIVE_DB_CONFIG['password']}@"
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