"""
Warehouse Orders Module

This module handles the creation and management of warehouse orders that are generated
from trip planning activities. It provides functions to:
1. Create warehouse order headers and details
2. Generate warehouse orders from trips 
3. Update warehouse orders when trips are modified

For secondary order use cases, warehouse orders represent the movement of items
from physical warehouses to vehicles (outbound/loadout operations).
"""

from flask import current_app
from datetime import datetime, timezone
import psycopg2
from typing import List, Dict, Any, Optional, Tuple
import logging
from models import db
from sqlalchemy import text

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Warehouse order configuration constants
WAREHOUSE_ORDER_DEFAULTS = {
    'wh_movement_type': {
        'outbound': "Loadout",     # For loading/issuing to vehicle
        'inbound': 'Inward'        # For receiving from vehicle
    },
    'wh_order_status': {
        'initial': 'planned',      # Initial status when created
        'completed': 'issued'      # Status when warehouse work is done
    },
    'wh_order_type': 'Load-out',   # For trip preparation
    'order_type': 'secondary'      # Most trips use secondary orders
}

def get_db_connection():
    """Get database connection with optimized connection handling and fast timeout"""
    import os
    from dotenv import load_dotenv
    
    # Load environment variables
    load_dotenv()
    
    # Use direct psycopg2 connection with aggressive timeout settings for faster failure
    try:
        conn = psycopg2.connect(
            host=os.getenv('DB_HOST', '136.116.93.165'),
            database=os.getenv('DB_NAME', 'cologictest'),
            user=os.getenv('DB_USER', 'testuser'),
            password=os.getenv('DB_PASSWORD', 'gE5RtMsbrvkqBYw'),
            port=int(os.getenv('DB_PORT', '5432')),
            connect_timeout=8,  # Shorter timeout for faster failure
            application_name='Cologic_Warehouse_Orders'
        )
        logger.debug("Direct psycopg2 connection successful")
        return conn
    except Exception as e:
        # Try SQLAlchemy connection as fallback if available
        try:
            if hasattr(current_app, 'extensions') and 'sqlalchemy' in current_app.extensions:
                conn = db.engine.raw_connection()
                logger.debug("SQLAlchemy fallback connection successful")
                return conn
        except Exception as sqlalchemy_e:
            logger.warning(f"SQLAlchemy fallback also failed: {sqlalchemy_e}")
        
        # Log the connection failure with more details
        logger.error(f"Database connection failed: {e}")
        raise Exception(f"Database connection failed: {str(e)}")

def get_next_warehouse_order_id(cursor) -> int:
    """
    Get next available warehouse order ID since wh_order_id doesn't have auto-increment
    
    Args:
        cursor: Database cursor
        
    Returns:
        int: Next available warehouse order ID
    """
    try:
        # Serialise id allocation between simultaneous requests (lock held until this transaction ends)
        cursor.execute("SELECT pg_advisory_xact_lock(74160503)")
        cursor.execute("SELECT COALESCE(MAX(wh_order_id), 0) + 1 FROM inventory.warehouseorders")
        return cursor.fetchone()[0]
    except Exception as e:
        logger.error(f"Error getting next warehouse order ID: {e}")
        raise

def get_next_warehouse_order_detail_id(cursor) -> int:
    """
    Get next available warehouse order detail ID since wh_order_detail_id doesn't have auto-increment
    
    Args:
        cursor: Database cursor
        
    Returns:
        int: Next available warehouse order detail ID
    """
    try:
        cursor.execute("SELECT COALESCE(MAX(wh_order_detail_id), 0) + 1 FROM inventory.warehouseorderdetails")
        return cursor.fetchone()[0]
    except Exception as e:
        logger.error(f"Error getting next warehouse order detail ID: {e}")
        raise

def create_warehouse_order(
    origin_wh_id: int,
    destination_wh_id: int,
    product_quantities: List[Dict[str, Any]],
    trip_id: Optional[int] = None,
    movement_type: str = "outbound",
    planned_date: Optional[datetime] = None,
    wh_order_type: str = None,
    order_type: str = None,
    movement_reference: str = None
) -> Dict[str, Any]:
    """
    Core function to create warehouse order header and details.
    
    Args:
        origin_wh_id: Source warehouse ID
        destination_wh_id: Destination warehouse ID (vehicle ID for outbound)
        product_quantities: List of dicts with 'product_id' and 'planned_qty'
        trip_id: Associated trip ID (optional)
        movement_type: "outbound" or "inbound"
        planned_date: When warehouse work is planned (defaults to current time)
        wh_order_type: Warehouse operation type (defaults to Load-out)
        order_type: Order category (defaults to secondary)
        movement_reference: Reference number (optional)
        
    Returns:
        Dict with success status, warehouse order ID, and details
    """
    
    conn = None
    cursor = None
    
    try:
        # Validate inputs
        if not product_quantities:
            return {
                'success': False,
                'error': 'Product quantities list cannot be empty'
            }
            
        # Set defaults
        if planned_date is None:
            planned_date = datetime.now(timezone.utc)
        if wh_order_type is None:
            wh_order_type = WAREHOUSE_ORDER_DEFAULTS['wh_order_type']
        if order_type is None:
            order_type = WAREHOUSE_ORDER_DEFAULTS['order_type']
            
        # Get movement type string for database
        wh_movement_type = WAREHOUSE_ORDER_DEFAULTS['wh_movement_type'][movement_type]
        wh_order_status = WAREHOUSE_ORDER_DEFAULTS['wh_order_status']['initial']
        
        # Calculate total quantity
        total_qty = sum(item['planned_qty'] for item in product_quantities)
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get next warehouse order ID
        wh_order_id = get_next_warehouse_order_id(cursor)
        
        # Create warehouse order header
        insert_header_sql = """
            INSERT INTO inventory.warehouseorders (
                wh_order_id, origin_wh_id, destination_wh_id, wh_movement_type,
                wh_order_planned_date, wh_order_total_qty, wh_order_status,
                wh_order_booking_date, wh_movement_reference, trip_id,
                order_type, wh_order_type, wh_current_date
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
        """
        
        cursor.execute(insert_header_sql, (
            wh_order_id,
            origin_wh_id, 
            destination_wh_id,
            wh_movement_type,
            planned_date,
            total_qty,
            wh_order_status,
            datetime.now(timezone.utc),  # booking_date
            movement_reference,
            trip_id,
            order_type,
            wh_order_type,
            datetime.now(timezone.utc)   # current_date
        ))
        
        logger.info(f"Created warehouse order header {wh_order_id}")
        
        # Create warehouse order details with manual ID generation
        insert_detail_sql = """
            INSERT INTO inventory.warehouseorderdetails (
                wh_order_detail_id, wh_order_id, product_id, planned_qty
            ) VALUES (%s, %s, %s, %s)
        """
        
        detail_records = []
        starting_detail_id = get_next_warehouse_order_detail_id(cursor)
        
        for i, item in enumerate(product_quantities):
            detail_records.append((
                starting_detail_id + i,  # Manual ID generation
                wh_order_id,
                item['product_id'],
                item['planned_qty']
            ))
            
        cursor.executemany(insert_detail_sql, detail_records)
        
        logger.info(f"Created {len(detail_records)} warehouse order details")
        
        # Commit transaction
        conn.commit()
        
        return {
            'success': True,
            'warehouse_order_id': wh_order_id,
            'total_products': len(product_quantities),
            'total_quantity': total_qty,
            'status': wh_order_status,
            'planned_date': planned_date.isoformat()
        }
        
    except Exception as e:
        if conn:
            conn.rollback()
        logger.error(f"Error creating warehouse order: {e}")
        return {
            'success': False,
            'error': str(e)
        }
        
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

def get_trip_orders_aggregated(trip_id: int) -> Tuple[List[Dict], Dict]:
    """
    Get aggregated product quantities from all secondary orders in a trip.
    
    Args:
        trip_id: Trip ID to aggregate orders for
        
    Returns:
        Tuple of (product_quantities_list, trip_info_dict)
    """
    
    conn = None
    cursor = None
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get trip information
        trip_sql = """
            SELECT trip_id, trip_date, COALESCE((SELECT c.city_name FROM inventory.warehouses tw JOIN inventory.cities c ON c.city_id = tw.warehouse_parent_city_id WHERE tw.warehouse_id = t.warehouse_id), t.trip_city), trip_vehicle_id
            FROM inventory.colo_trips t
            WHERE trip_id = %s
        """
        cursor.execute(trip_sql, (trip_id,))
        trip_row = cursor.fetchone()
        
        if not trip_row:
            raise ValueError(f"Trip {trip_id} not found")
            
        trip_info = {
            'trip_id': trip_row[0],
            'trip_date': trip_row[1],
            'trip_city': trip_row[2], 
            'trip_vehicle_id': trip_row[3]
        }
        
        # Get aggregated products from secondary orders in this trip
        aggregation_sql = """
            SELECT 
                sod.product_id,
                p.product_name,
                SUM(sod.qty) as total_quantity
            FROM inventory.secondaryorders so
            JOIN inventory.secondaryorderdetails sod ON so.order_no = sod.order_no
            LEFT JOIN inventory.products p ON sod.product_id = p.product_id
            WHERE so.trip_assigned = %s
            GROUP BY sod.product_id, p.product_name
            ORDER BY sod.product_id
        """
        
        cursor.execute(aggregation_sql, (trip_id,))
        rows = cursor.fetchall()
        
        product_quantities = []
        for row in rows:
            product_quantities.append({
                'product_id': row[0],
                'product_name': row[1] or f"Product {row[0]}",
                'planned_qty': int(row[2]) if row[2] else 0
            })
            
        logger.info(f"Aggregated {len(product_quantities)} products for trip {trip_id}")
        
        return product_quantities, trip_info
        
    except Exception as e:
        logger.error(f"Error aggregating trip orders: {e}")
        raise
        
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

def generate_warehouse_order_from_trip(
    trip_id: int,
    origin_wh_id: int,
    destination_wh_id: int,
    movement_reference: str = None
) -> Dict[str, Any]:
    """
    Generate warehouse order from a trip by aggregating all secondary orders.
    
    Args:
        trip_id: Trip ID to generate warehouse order for
        origin_wh_id: Source warehouse ID (physical warehouse)
        destination_wh_id: Destination warehouse ID (typically vehicle ID)
        movement_reference: Reference number for the warehouse movement
        
    Returns:
        Dict with success status and warehouse order details
    """
    
    try:
        logger.info(f"🏭 Generating warehouse order: origin_wh={origin_wh_id}, destination_wh={destination_wh_id}, trip={trip_id}")
        
        # Check for network/database issues early with a quick connection test
        try:
            conn = get_db_connection()
            if conn:
                conn.close()
                logger.debug("Database connectivity check passed")
        except Exception as conn_test_e:
            logger.error(f"Early database connectivity test failed: {conn_test_e}")
            return {
                'success': False,
                'error': f'Database connection failed: {str(conn_test_e)}'
            }
        # Get aggregated product quantities from trip with better error handling
        try:
            product_quantities, trip_info = get_trip_orders_aggregated(trip_id)
        except Exception as agg_e:
            error_msg = str(agg_e)
            if 'connection' in error_msg.lower() or 'timeout' in error_msg.lower():
                logger.error(f"Database connection issue during trip aggregation: {agg_e}")
                return {
                    'success': False,
                    'error': f'Database connection failed during trip data retrieval: {error_msg}'
                }
            else:
                logger.error(f"Error during trip aggregation: {agg_e}")
                return {
                    'success': False,
                    'error': f'Failed to retrieve trip data: {error_msg}'
                }
        
        if not product_quantities:
            return {
                'success': False,
                'error': f'No products found for trip {trip_id}'
            }
        
        # Generate movement reference if not provided
        if not movement_reference:
            movement_reference = f"TRIP-{trip_id}-{datetime.now().strftime('%Y%m%d')}"
        
        # Create warehouse order
        result = create_warehouse_order(
            origin_wh_id=origin_wh_id,
            destination_wh_id=destination_wh_id,
            product_quantities=product_quantities,
            trip_id=trip_id,
            movement_type="outbound",  # Loading from warehouse to vehicle
            planned_date=trip_info['trip_date'],
            movement_reference=movement_reference
        )
        
        if result['success']:
            logger.info(f"Generated warehouse order {result['warehouse_order_id']} for trip {trip_id}")
            
        return result
        
    except Exception as e:
        logger.error(f"Error generating warehouse order from trip: {e}")
        return {
            'success': False,
            'error': str(e)
        }

def get_warehouse_order_details(warehouse_order_id: int) -> Dict[str, Any]:
    """
    Get complete warehouse order details including header and line items.
    
    Args:
        warehouse_order_id: Warehouse order ID
        
    Returns:
        Dict with warehouse order information
    """
    
    conn = None
    cursor = None
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get warehouse order header
        header_sql = """
            SELECT 
                wh_order_id, origin_wh_id, destination_wh_id, wh_movement_type,
                wh_order_planned_date, wh_order_total_qty, wh_order_status,
                wh_order_booking_date, wh_movement_reference, trip_id,
                order_type, wh_order_type
            FROM inventory.warehouseorders
            WHERE wh_order_id = %s
        """
        
        cursor.execute(header_sql, (warehouse_order_id,))
        header_row = cursor.fetchone()
        
        if not header_row:
            return {
                'success': False,
                'error': f'Warehouse order {warehouse_order_id} not found'
            }
        
        # Get warehouse order details
        details_sql = """
            SELECT 
                wod.wh_order_detail_id, wod.product_id, wod.planned_qty,
                wod.actual_qty, p.product_name
            FROM inventory.warehouseorderdetails wod
            LEFT JOIN inventory.products p ON wod.product_id = p.product_id
            WHERE wod.wh_order_id = %s
            ORDER BY wod.wh_order_detail_id
        """
        
        cursor.execute(details_sql, (warehouse_order_id,))
        detail_rows = cursor.fetchall()
        
        # Format response
        warehouse_order = {
            'wh_order_id': header_row[0],
            'origin_wh_id': header_row[1],
            'destination_wh_id': header_row[2],
            'wh_movement_type': header_row[3],
            'wh_order_planned_date': header_row[4].isoformat() if header_row[4] else None,
            'wh_order_total_qty': header_row[5],
            'wh_order_status': header_row[6],
            'wh_order_booking_date': header_row[7].isoformat() if header_row[7] else None,
            'wh_movement_reference': header_row[8],
            'trip_id': header_row[9],
            'order_type': header_row[10],
            'wh_order_type': header_row[11],
            'details': []
        }
        
        for detail_row in detail_rows:
            warehouse_order['details'].append({
                'wh_order_detail_id': detail_row[0],
                'product_id': detail_row[1],
                'product_name': detail_row[4] or f"Product {detail_row[1]}",
                'planned_qty': detail_row[2],
                'actual_qty': detail_row[3]
            })
        
        return {
            'success': True,
            'warehouse_order': warehouse_order
        }
        
    except Exception as e:
        logger.error(f"Error getting warehouse order details: {e}")
        return {
            'success': False,
            'error': str(e)
        }
        
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

def update_warehouse_order_status(warehouse_order_id: int, new_status: str) -> Dict[str, Any]:
    """
    Update warehouse order status (e.g., planned -> issued).
    
    Args:
        warehouse_order_id: Warehouse order ID
        new_status: New status value
        
    Returns:
        Dict with success status
    """
    
    conn = None
    cursor = None
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        update_sql = """
            UPDATE inventory.warehouseorders 
            SET wh_order_status = %s,
                wh_order_actual_date = CASE 
                    WHEN %s = 'issued' THEN CURRENT_TIMESTAMP 
                    ELSE wh_order_actual_date 
                END
            WHERE wh_order_id = %s
        """
        
        cursor.execute(update_sql, (new_status, new_status, warehouse_order_id))
        
        if cursor.rowcount == 0:
            return {
                'success': False,
                'error': f'Warehouse order {warehouse_order_id} not found'
            }
        
        conn.commit()
        
        logger.info(f"Updated warehouse order {warehouse_order_id} status to {new_status}")
        
        return {
            'success': True,
            'warehouse_order_id': warehouse_order_id,
            'new_status': new_status
        }
        
    except Exception as e:
        if conn:
            conn.rollback()
        logger.error(f"Error updating warehouse order status: {e}")
        return {
            'success': False,
            'error': str(e)
        }
        
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

def update_warehouse_orders_for_trip_changes(trip_id: int) -> Dict[str, Any]:
    """
    Update warehouse orders when a trip is modified (orders added/removed).
    This regenerates the warehouse order details based on current trip orders.
    
    Args:
        trip_id: Trip ID that was modified
        
    Returns:
        Dict with success status and update details
    """
    
    conn = None
    cursor = None
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check if warehouse orders exist for this trip
        check_sql = """
            SELECT wh_order_id, origin_wh_id, destination_wh_id, wh_movement_reference
            FROM inventory.warehouseorders 
            WHERE trip_id = %s AND wh_order_status = 'planned'
            ORDER BY wh_order_booking_date DESC
        """
        
        cursor.execute(check_sql, (trip_id,))
        existing_orders = cursor.fetchall()
        
        if not existing_orders:
            logger.info(f"No planned warehouse orders found for trip {trip_id}")
            return {
                'success': True,
                'message': 'No warehouse orders to update',
                'updated_orders': []
            }
        
        # Get current aggregated products from trip
        try:
            product_quantities, trip_info = get_trip_orders_aggregated(trip_id)
        except Exception as e:
            logger.error(f"Failed to get trip aggregation for trip {trip_id}: {e}")
            return {
                'success': False,
                'error': f'Failed to get updated trip data: {str(e)}'
            }
        
        updated_orders = []
        
        for wh_order_id, origin_wh_id, destination_wh_id, movement_reference in existing_orders:
            
            if not product_quantities:
                # No products left in trip - delete this warehouse order
                delete_details_sql = "DELETE FROM inventory.warehouseorderdetails WHERE wh_order_id = %s"
                cursor.execute(delete_details_sql, (wh_order_id,))
                
                delete_header_sql = "DELETE FROM inventory.warehouseorders WHERE wh_order_id = %s"
                cursor.execute(delete_header_sql, (wh_order_id,))
                
                logger.info(f"Deleted warehouse order {wh_order_id} (no products left in trip)")
                updated_orders.append({
                    'wh_order_id': wh_order_id,
                    'action': 'deleted',
                    'reason': 'no_products_in_trip'
                })
                continue
            
            # Delete existing warehouse order details
            delete_details_sql = "DELETE FROM inventory.warehouseorderdetails WHERE wh_order_id = %s"
            cursor.execute(delete_details_sql, (wh_order_id,))
            
            # Calculate new total quantity
            total_qty = sum(item['planned_qty'] for item in product_quantities)
            
            # Update warehouse order header with new totals
            update_header_sql = """
                UPDATE inventory.warehouseorders 
                SET wh_order_total_qty = %s,
                    wh_current_date = CURRENT_TIMESTAMP
                WHERE wh_order_id = %s
            """
            cursor.execute(update_header_sql, (total_qty, wh_order_id))
            
            # Insert new warehouse order details with manual ID generation
            insert_detail_sql = """
                INSERT INTO inventory.warehouseorderdetails (
                    wh_order_detail_id, wh_order_id, product_id, planned_qty
                ) VALUES (%s, %s, %s, %s)
            """
            
            detail_records = []
            starting_detail_id = get_next_warehouse_order_detail_id(cursor)
            
            for i, item in enumerate(product_quantities):
                detail_records.append((
                    starting_detail_id + i,  # Manual ID generation
                    wh_order_id,
                    item['product_id'],
                    item['planned_qty']
                ))
                
            cursor.executemany(insert_detail_sql, detail_records)
            
            logger.info(f"Updated warehouse order {wh_order_id} with {len(detail_records)} products")
            updated_orders.append({
                'wh_order_id': wh_order_id,
                'action': 'updated',
                'products_count': len(detail_records),
                'total_quantity': total_qty
            })
        
        # Commit all changes
        conn.commit()
        
        return {
            'success': True,
            'trip_id': trip_id,
            'updated_orders': updated_orders,
            'message': f'Updated {len(updated_orders)} warehouse orders for trip changes'
        }
        
    except Exception as e:
        if conn:
            conn.rollback()
        logger.error(f"Error updating warehouse orders for trip changes: {e}")
        return {
            'success': False,
            'error': str(e)
        }
        
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()

def delete_warehouse_orders_for_trip(trip_id: int) -> Dict[str, Any]:
    """
    Delete all warehouse orders associated with a trip.
    Used when a trip is completely unassigned or deleted.
    
    Args:
        trip_id: Trip ID to remove warehouse orders for
        
    Returns:
        Dict with success status
    """
    
    conn = None
    cursor = None
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get warehouse orders for this trip
        get_orders_sql = "SELECT wh_order_id FROM inventory.warehouseorders WHERE trip_id = %s"
        cursor.execute(get_orders_sql, (trip_id,))
        warehouse_order_ids = [row[0] for row in cursor.fetchall()]
        
        if not warehouse_order_ids:
            return {
                'success': True,
                'message': 'No warehouse orders found for trip',
                'deleted_count': 0
            }
        
        # Delete warehouse order details first (foreign key constraint)
        for wh_order_id in warehouse_order_ids:
            delete_details_sql = "DELETE FROM inventory.warehouseorderdetails WHERE wh_order_id = %s"
            cursor.execute(delete_details_sql, (wh_order_id,))
        
        # Delete warehouse order headers
        delete_headers_sql = "DELETE FROM inventory.warehouseorders WHERE trip_id = %s"
        cursor.execute(delete_headers_sql, (trip_id,))
        
        conn.commit()
        
        logger.info(f"Deleted {len(warehouse_order_ids)} warehouse orders for trip {trip_id}")
        
        return {
            'success': True,
            'trip_id': trip_id,
            'deleted_count': len(warehouse_order_ids),
            'message': f'Deleted {len(warehouse_order_ids)} warehouse orders'
        }
        
    except Exception as e:
        if conn:
            conn.rollback()
        logger.error(f"Error deleting warehouse orders for trip: {e}")
        return {
            'success': False,
            'error': str(e)
        }
        
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()