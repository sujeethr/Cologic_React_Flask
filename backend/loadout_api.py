"""
Warehouse Loadout API Module

This module handles warehouse loadout operations including:
1. City and warehouse selection
2. Warehouse order listing with trip/vehicle details  
3. Detailed loadout execution with batch tracking
4. Real-time inventory management

Based on the existing C# LoadOutController and database schema analysis.
"""

from flask import Blueprint, request, jsonify, current_app
from models import db
from sqlalchemy import text, func, and_, or_
from datetime import datetime, date
import logging
from typing import List, Dict, Any, Optional, Tuple
from warehouse_orders import get_db_connection

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create Blueprint
loadout_bp = Blueprint('loadout', __name__)

class LoadoutService:
    """Core service class for warehouse loadout operations"""
    
    @staticmethod
    def get_warehouses_by_city(city: str = None) -> List[Dict[str, Any]]:
        """
        Get warehouses filtered by city
        
        Args:
            city: City name filter (optional)
            
        Returns:
            List of warehouse dictionaries with id, name, city
        """
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            base_query = """
                SELECT DISTINCT 
                    w.warehouse_id,
                    w.warehouse_name,
                    w.warehouse_parent_city,
                    w.wh_type
                FROM inventory.warehouses w
                WHERE w.wh_type = 'own'  -- Loadouts only happen from own warehouses
            """
            
            params = []
            if city and city.upper() != 'ALL':
                base_query += " AND UPPER(w.warehouse_parent_city) = UPPER(%s)"
                params.append(city)
                
            base_query += " ORDER BY w.warehouse_parent_city, w.warehouse_name"
            
            cursor.execute(base_query, params)
            rows = cursor.fetchall()
            
            warehouses = []
            for row in rows:
                warehouses.append({
                    'warehouse_id': row[0],
                    'warehouse_name': row[1],
                    'warehouse_parent_city': row[2],
                    'wh_type': row[3]
                })
                
            return warehouses
            
        except Exception as e:
            logger.error(f"Error fetching warehouses: {e}")
            raise
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()
    
    @staticmethod
    def get_cities() -> List[Dict[str, Any]]:
        """Get all available cities with warehouses"""
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            query = """
                SELECT DISTINCT warehouse_parent_city
                FROM inventory.warehouses 
                WHERE warehouse_parent_city IS NOT NULL
                  AND wh_type = 'own'
                ORDER BY warehouse_parent_city
            """
            
            cursor.execute(query)
            rows = cursor.fetchall()
            
            cities = [{'city_name': row[0]} for row in rows]
            return cities
            
        except Exception as e:
            logger.error(f"Error fetching cities: {e}")
            raise
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()

    @staticmethod
    def get_warehouse_orders(warehouse_id: int = None, status: str = 'planned') -> List[Dict[str, Any]]:
        """
        Get warehouse orders ready for loadout with trip and vehicle details
        
        Args:
            warehouse_id: Filter by warehouse ID (required)
            status: Order status filter (default: 'planned')
            
        Returns:
            List of warehouse orders with trip and vehicle information
        """
        print(f"🔍 DEBUG: get_warehouse_orders called with warehouse_id={warehouse_id}, status={status}")
        logger.info(f"🔍 get_warehouse_orders called with warehouse_id={warehouse_id}, status={status}")
        
        try:
            
            base_query = """
                SELECT 
                    wo.wh_order_id,
                    wo.origin_wh_id,
                    wo.destination_wh_id,
                    wo.wh_order_planned_date,
                    wo.wh_order_total_qty,
                    wo.wh_order_status,
                    wo.wh_movement_reference,
                    wo.trip_id,
                    wo.order_type,
                    wo.wh_order_type,
                    
                    -- Trip details
                    t.trip_date,
                    t.trip_city,
                    t.trip_vehicle_id,
                    
                    -- Vehicle details  
                    v.vehicleid as vehicle_code,
                    v.vehiclename,
                    v.vehicletype,
                    v.vehiclecapacity,
                    
                    -- Origin warehouse details
                    wh_origin.warehouse_name as origin_warehouse_name,
                    wh_origin.warehouse_parent_city as origin_city,
                    
                    -- Destination warehouse details (usually vehicle)
                    wh_dest.warehouse_name as destination_warehouse_name
                    
                FROM inventory.warehouseorders wo
                LEFT JOIN inventory.trips t ON wo.trip_id = t.trip_id
                LEFT JOIN inventory.vehicles v ON (
                    t.trip_vehicle_id ~ '^[0-9]+$' AND t.trip_vehicle_id::integer = v.vehicleiid
                )
                LEFT JOIN inventory.warehouses wh_origin ON wo.origin_wh_id = wh_origin.warehouse_id
                LEFT JOIN inventory.warehouses wh_dest ON wo.destination_wh_id = wh_dest.warehouse_id
                
                WHERE wo.wh_movement_type ILIKE 'load%out'
                  AND wo.wh_order_status = :status
            """
            
            query_params = {'status': status}
            
            if warehouse_id:
                base_query += " AND wo.origin_wh_id = :warehouse_id"
                query_params['warehouse_id'] = warehouse_id
                
            base_query += " ORDER BY wo.wh_order_planned_date DESC, wo.wh_order_id DESC"
            
            # Debug: Log the query and parameters  
            print(f"🔍 DEBUG: Query params: {query_params}")
            logger.info(f"Executing warehouse orders query with params: {query_params}")
            
            # Execute using SQLAlchemy like the rest of the app
            print("🔍 DEBUG: Executing query using SQLAlchemy...")
            result = db.session.execute(text(base_query), query_params)
            rows = result.fetchall()
            print(f"🔍 DEBUG: Query executed successfully, got {len(rows)} rows")
            
            # Debug: Log query results
            logger.info(f"Query returned {len(rows)} rows")
            
            warehouse_orders = []
            for idx, row in enumerate(rows):
                # Debug: Log each row for analysis
                logger.info(f"Processing row {idx + 1}/{len(rows)}: length={len(row)}")
                logger.debug(f"Row {idx + 1} content: {row}")
                
                # Debug: Check row length to prevent index errors
                if len(row) < 20:
                    logger.warning(f"Row {idx + 1} has only {len(row)} columns, expected 20. Skipping.")
                    logger.warning(f"Incomplete row data: {row}")
                    continue  # Skip incomplete rows
                
                try:
                    warehouse_orders.append({
                        'wh_order_id': row[0],
                        'origin_wh_id': row[1],
                        'destination_wh_id': row[2],
                        'planned_date': row[3].isoformat() if row[3] else None,
                        'total_qty': row[4],
                        'status': row[5],
                        'movement_reference': row[6],
                        'trip_id': row[7],
                        'order_type': row[8],
                        'wh_order_type': row[9],
                        
                        # Trip info
                        'trip_date': row[10].isoformat() if row[10] else None,
                        'trip_city': row[11],
                        'trip_vehicle_id': row[12],
                        
                        # Vehicle info
                        'vehicle_code': row[13],
                        'vehicle_name': row[14],
                        'vehicle_type': row[15], 
                        'vehicle_capacity': row[16],
                        
                        # Warehouse info
                        'origin_warehouse_name': row[17],
                        'origin_city': row[18],
                        'destination_warehouse_name': row[19]
                    })
                except IndexError as ie:
                    logger.error(f"Index error in row {idx + 1}: {ie}")
                    logger.error(f"Row length: {len(row)}, trying to access index up to 19")
                    logger.error(f"Row content: {row}")
                    raise  # Re-raise to see the full stack trace
                
                # Debug: Log successful row processing
                logger.debug(f"Successfully processed row {idx + 1} - order_id: {row[0]}")
                
            # Debug: Final summary
            logger.info(f"Successfully processed {len(warehouse_orders)} out of {len(rows)} rows")
            return warehouse_orders
            
        except Exception as e:
            logger.error(f"Error fetching warehouse orders: {e}")
            raise
        finally:
            # SQLAlchemy handles connection management automatically
            pass

    @staticmethod  
    def get_warehouse_order_details_with_batches(wh_order_id: int) -> Dict[str, Any]:
        """
        Get detailed warehouse order information including available batches for loadout
        
        Args:
            wh_order_id: Warehouse order ID
            
        Returns:
            Dictionary with order details, products, and available batch information
        """
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            # Get warehouse order header info
            header_query = """
                SELECT 
                    wo.wh_order_id,
                    wo.origin_wh_id,
                    wo.destination_wh_id,
                    wo.wh_order_planned_date,
                    wo.wh_order_total_qty,
                    wo.wh_order_status,
                    wo.wh_movement_reference,
                    wo.trip_id,
                    
                    -- Origin warehouse details
                    wh.warehouse_name as origin_warehouse_name,
                    wh.warehouse_parent_city,
                    
                    -- Trip details (vehicle details not needed for order details)
                    t.trip_date,
                    t.trip_city
                    
                FROM inventory.warehouseorders wo
                LEFT JOIN inventory.warehouses wh ON wo.origin_wh_id = wh.warehouse_id
                LEFT JOIN inventory.trips t ON wo.trip_id = t.trip_id  
                WHERE wo.wh_order_id = %s
            """
            
            cursor.execute(header_query, (wh_order_id,))
            header_row = cursor.fetchone()
            
            if not header_row:
                raise ValueError(f"Warehouse order {wh_order_id} not found")
            
            # Get order details with product and brand info, plus available batches
            details_query = """
                SELECT 
                    wod.wh_order_detail_id,
                    wod.product_id,
                    wod.planned_qty,
                    wod.actual_qty,
                    
                    -- Product details
                    p.product_name,
                    p.sku_id,
                    p.sku_name,
                    p.product_category,
                    
                    -- Brand details
                    b.brand_id,
                    b.brand_name,
                    
                    -- Available inventory batches for this product in origin warehouse
                    inv.inventory_id,
                    inv.quantity_available,
                    inv.batch_code,
                    inv.mfg_date,
                    inv.exp_date
                    
                FROM inventory.warehouseorderdetails wod
                JOIN inventory.products p ON wod.product_id = p.product_id
                JOIN inventory.brands b ON p.brand_id = b.brand_id
                LEFT JOIN inventory.inventories inv ON (
                    wod.product_id = inv.product_id 
                    AND inv.warehouse_id = %s  -- Origin warehouse
                    AND inv.quantity_available > 0  -- Only available stock
                )
                WHERE wod.wh_order_id = %s
                ORDER BY wod.wh_order_detail_id, inv.exp_date ASC  -- FEFO: First Expire First Out
            """
            
            cursor.execute(details_query, (header_row[1], wh_order_id))  # origin_wh_id, wh_order_id
            detail_rows = cursor.fetchall()
            
            # Process the results to group batches by product
            products = {}
            for row in detail_rows:
                detail_id = row[0]
                product_id = row[1]
                
                if product_id not in products:
                    products[product_id] = {
                        'wh_order_detail_id': detail_id,
                        'product_id': product_id,
                        'planned_qty': row[2],
                        'actual_qty': row[3] or row[2],  # Default actual qty to planned qty
                        'product_name': row[4],
                        'sku_id': row[5],
                        'sku_name': row[6], 
                        'product_category': row[7],
                        'brand_id': row[8],
                        'brand_name': row[9],
                        'available_batches': []
                    }
                
                # Add batch information if available
                if row[10]:  # inventory_id exists
                    batch_info = {
                        'inventory_id': row[10],
                        'quantity_available': row[11],
                        'batch_code': row[12] or 'NO-BATCH',
                        'mfg_date': row[13].isoformat() if row[13] else None,
                        'exp_date': row[14].isoformat() if row[14] else None,
                        'selected_qty': 0  # To be filled by user
                    }
                    products[product_id]['available_batches'].append(batch_info)
            
            # Build response
            order_details = {
                'header': {
                    'wh_order_id': header_row[0],
                    'origin_wh_id': header_row[1],
                    'destination_wh_id': header_row[2],
                    'planned_date': header_row[3].isoformat() if header_row[3] else None,
                    'total_qty': header_row[4],
                    'status': header_row[5],
                    'movement_reference': header_row[6],
                    'trip_id': header_row[7],
                    'origin_warehouse_name': header_row[8],
                    'warehouse_city': header_row[9],
                    'trip_date': header_row[10].isoformat() if header_row[10] else None,
                    'trip_city': header_row[11]
                    # Vehicle info removed - not needed for order details
                },
                'products': list(products.values())
            }
            
            return order_details
            
        except Exception as e:
            logger.error(f"Error getting warehouse order details: {e}")
            raise
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()

    @staticmethod
    def execute_loadout_transaction(wh_order_id: int, loadout_details: List[Dict], user_id: str, notes: str = '') -> Dict[str, Any]:
        """
        Execute the complete loadout transaction with inventory updates
        
        Args:
            wh_order_id: Warehouse order ID
            loadout_details: List of loadout details with batch selections
            user_id: User executing the loadout  
            notes: Additional notes
            
        Returns:
            Dictionary with transaction results
        """
        conn = None
        cursor = None
        
        try:
            conn = get_db_connection() 
            cursor = conn.cursor()
            
            # Start transaction
            conn.autocommit = False
            
            # Validate loadout details and inventory availability
            validation_result = LoadoutService._validate_loadout_inventory(cursor, wh_order_id, loadout_details)
            if not validation_result['valid']:
                conn.rollback()
                return {
                    'success': False,
                    'error': 'Validation failed',
                    'validation_errors': validation_result['errors']
                }
            
            # Execute inventory updates for each batch
            inventory_updates = []
            for detail in loadout_details:
                for batch in detail.get('batch_allocations', []):
                    if batch['selected_qty'] > 0:
                        # Update inventory quantity
                        update_inventory_sql = """
                            UPDATE inventory.inventories 
                            SET quantity_available = quantity_available - %s,
                                quantity_booked_outward = quantity_booked_outward + %s
                            WHERE inventory_id = %s
                              AND quantity_available >= %s  -- Additional safety check
                        """
                        
                        cursor.execute(update_inventory_sql, (
                            batch['selected_qty'], 
                            batch['selected_qty'],
                            batch['inventory_id'],
                            batch['selected_qty']
                        ))
                        
                        if cursor.rowcount != 1:
                            raise Exception(f"Failed to update inventory for batch {batch['batch_code']}")
                        
                        inventory_updates.append({
                            'inventory_id': batch['inventory_id'],
                            'batch_code': batch['batch_code'],
                            'quantity_reduced': batch['selected_qty']
                        })
            
            # Update warehouse order details with actual quantities
            for detail in loadout_details:
                update_detail_sql = """
                    UPDATE inventory.warehouseorderdetails
                    SET actual_qty = %s,
                        batch_code = %s,  -- Store primary batch used
                        mfg_date = %s,
                        exp_date = %s
                    WHERE wh_order_detail_id = %s
                """
                
                # Get primary batch info (first batch or batch with most quantity)
                primary_batch = None
                if detail.get('batch_allocations'):
                    primary_batch = max(detail['batch_allocations'], 
                                      key=lambda x: x.get('selected_qty', 0))
                
                cursor.execute(update_detail_sql, (
                    detail['actual_qty'],
                    primary_batch['batch_code'] if primary_batch else None,
                    primary_batch.get('mfg_date') if primary_batch else None,
                    primary_batch.get('exp_date') if primary_batch else None,
                    detail['wh_order_detail_id']
                ))
            
            # Update warehouse order status to 'completed' or 'partially_loaded'
            total_planned = sum(d['planned_qty'] for d in loadout_details)
            total_actual = sum(d['actual_qty'] for d in loadout_details)
            
            new_status = 'completed' if total_actual >= total_planned else 'partially_loaded'
            
            update_header_sql = """
                UPDATE inventory.warehouseorders
                SET wh_order_status = %s,
                    wh_order_actual_date = CURRENT_TIMESTAMP,
                    wh_current_date = CURRENT_TIMESTAMP
                WHERE wh_order_id = %s
            """
            
            cursor.execute(update_header_sql, (new_status, wh_order_id))
            
            # Commit transaction
            conn.commit()
            
            logger.info(f"Loadout completed for warehouse order {wh_order_id} by user {user_id}")
            
            return {
                'success': True,
                'wh_order_id': wh_order_id,
                'status': new_status,
                'inventory_updates': inventory_updates,
                'total_planned': total_planned,
                'total_actual': total_actual,
                'message': f'Loadout completed successfully. Status: {new_status}'
            }
            
        except Exception as e:
            if conn:
                conn.rollback()
            logger.error(f"Error executing loadout transaction: {e}")
            return {
                'success': False,
                'error': str(e)
            }
        finally:
            if conn:
                conn.autocommit = True
            if cursor:
                cursor.close()
            if conn:
                conn.close()
    
    @staticmethod
    def _validate_loadout_inventory(cursor, wh_order_id: int, loadout_details: List[Dict]) -> Dict[str, Any]:
        """
        Validate that requested loadout quantities are available in inventory
        
        Args:
            cursor: Database cursor
            wh_order_id: Warehouse order ID
            loadout_details: Loadout details to validate
            
        Returns:
            Dictionary with validation results
        """
        errors = []
        
        try:
            for detail in loadout_details:
                for batch in detail.get('batch_allocations', []):
                    if batch['selected_qty'] <= 0:
                        continue
                        
                    # Check inventory availability
                    check_sql = """
                        SELECT quantity_available 
                        FROM inventory.inventories 
                        WHERE inventory_id = %s
                    """
                    
                    cursor.execute(check_sql, (batch['inventory_id'],))
                    result = cursor.fetchone()
                    
                    if not result:
                        errors.append(f"Inventory record not found for batch {batch['batch_code']}")
                        continue
                        
                    available_qty = result[0]
                    if available_qty < batch['selected_qty']:
                        errors.append(
                            f"Insufficient inventory for batch {batch['batch_code']}: "
                            f"requested {batch['selected_qty']}, available {available_qty}"
                        )
            
            return {
                'valid': len(errors) == 0,
                'errors': errors
            }
            
        except Exception as e:
            logger.error(f"Error validating loadout inventory: {e}")
            return {
                'valid': False,
                'errors': [str(e)]
            }

# API Endpoints

@loadout_bp.route('/cities', methods=['GET'])
def get_cities():
    """Get all available cities"""
    try:
        cities = LoadoutService.get_cities()
        return jsonify({
            'success': True,
            'cities': cities,
            'count': len(cities)
        })
    except Exception as e:
        logger.error(f"Error in get_cities endpoint: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@loadout_bp.route('/warehouses', methods=['GET'])  
def get_warehouses():
    """Get warehouses filtered by city"""
    try:
        city = request.args.get('city', None)
        warehouses = LoadoutService.get_warehouses_by_city(city)
        
        return jsonify({
            'success': True,
            'warehouses': warehouses,
            'count': len(warehouses),
            'filters': {
                'city': city
            }
        })
    except Exception as e:
        logger.error(f"Error in get_warehouses endpoint: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@loadout_bp.route('/test-debug', methods=['GET'])
def test_debug():
    """Test endpoint to verify debug output works"""
    print("🧪 TEST DEBUG: This should appear in console!")
    return jsonify({"message": "Debug test successful", "success": True})

@loadout_bp.route('/warehouse-orders', methods=['GET'])
def get_warehouse_orders():
    """Get warehouse orders ready for loadout"""
    print("🚀 DEBUG: warehouse-orders endpoint called")
    try:
        # Support both city-based (preferred) and direct warehouse_id selection
        city = request.args.get('city', type=str)
        warehouse_id = request.args.get('warehouse_id', type=int)
        status = request.args.get('status', 'planned')
        print(f"🚀 DEBUG: Parsed parameters - city={city}, warehouse_id={warehouse_id}, status={status}")
        
        # If city is provided, automatically determine warehouse_id
        if city and city != 'All':
            try:
                warehouses = LoadoutService.get_warehouses_by_city(city)
                if warehouses:
                    warehouse_id = warehouses[0]['warehouse_id']
                    print(f"🏭 Auto-determined warehouse_id={warehouse_id} ({warehouses[0]['warehouse_name']}) for city={city}")
                else:
                    print(f"⚠️  No warehouses found for city={city}")
            except Exception as wh_error:
                print(f"⚠️  Error getting warehouse for city {city}: {wh_error}")
        
        print("🚀 DEBUG: Calling LoadoutService.get_warehouse_orders...")
        orders = LoadoutService.get_warehouse_orders(
            warehouse_id=warehouse_id,
            status=status
        )
        print(f"🚀 DEBUG: LoadoutService returned {len(orders)} orders")
        
        return jsonify({
            'success': True,
            'warehouse_orders': orders,
            'count': len(orders),
            'filters': {
                'city': city,
                'warehouse_id': warehouse_id,
                'status': status
            }
        })
    except Exception as e:
        print(f"❌ ERROR in get_warehouse_orders endpoint: {e}")
        print(f"❌ ERROR type: {type(e).__name__}")
        import traceback
        print(f"❌ FULL TRACEBACK:\n{traceback.format_exc()}")
        logger.error(f"Error in get_warehouse_orders endpoint: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@loadout_bp.route('/warehouse-order-details/<int:wh_order_id>', methods=['GET'])
def get_warehouse_order_details(wh_order_id: int):
    """Get detailed warehouse order information with batch data for loadout"""
    try:
        details = LoadoutService.get_warehouse_order_details_with_batches(wh_order_id)
        
        return jsonify({
            'success': True,
            'warehouse_order_details': details,
            'wh_order_id': wh_order_id
        })
    except Exception as e:
        logger.error(f"Error in get_warehouse_order_details endpoint: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@loadout_bp.route('/execute-loadout', methods=['POST'])
def execute_loadout():
    """Execute warehouse loadout with batch tracking and inventory updates"""
    try:
        data = request.get_json()
        
        # Validate required fields
        required_fields = ['wh_order_id', 'loadout_details']
        for field in required_fields:
            if field not in data:
                return jsonify({
                    'success': False,
                    'error': f'Missing required field: {field}'
                }), 400
        
        result = LoadoutService.execute_loadout_transaction(
            wh_order_id=data['wh_order_id'],
            loadout_details=data['loadout_details'],
            user_id=data.get('user_id', 'system'),
            notes=data.get('notes', '')
        )
        
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Error in execute_loadout endpoint: {e}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500