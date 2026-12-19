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
        Get warehouses filtered by city, returning operational warehouse data
        
        Args:
            city: City name filter (optional)
            
        Returns:
            List of warehouse dictionaries with operational warehouse info
        """
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            base_query = """
                SELECT DISTINCT 
                    w.warehouse_id as logical_warehouse_id,
                    w.warehouse_name as logical_warehouse_name,
                    c.city_name as warehouse_parent_city,
                    w.wh_type,
                    w.mapped_warehouse_id,
                    -- Get operational warehouse details
                    COALESCE(ow.warehouse_id, w.warehouse_id) as operational_warehouse_id,
                    COALESCE(ow.warehouse_name, w.warehouse_name) as operational_warehouse_name,
                    COALESCE(oc.city_name, c.city_name) as operational_warehouse_city
                FROM inventory.warehouses w
                LEFT JOIN inventory.cities c ON c.city_id = w.warehouse_parent_city_id
                LEFT JOIN inventory.warehouses ow ON w.mapped_warehouse_id = ow.warehouse_id
                LEFT JOIN inventory.cities oc ON oc.city_id = ow.warehouse_parent_city_id
                WHERE w.wh_type = 'own'  -- Loadouts only happen from own warehouses
            """

            params = []
            if city and city.upper() != 'ALL':
                base_query += " AND UPPER(c.city_name) = UPPER(%s)"
                params.append(city)

            base_query += " ORDER BY c.city_name, w.warehouse_name"
            
            cursor.execute(base_query, params)
            rows = cursor.fetchall()
            
            warehouses = []
            for row in rows:
                warehouses.append({
                    'warehouse_id': row[5],  # Return operational_warehouse_id
                    'warehouse_name': row[6],  # Return operational_warehouse_name  
                    'warehouse_parent_city': row[2],  # Keep logical city for business context
                    'operational_warehouse_city': row[7],  # Actual warehouse city
                    'wh_type': row[3],
                    'logical_warehouse_id': row[0],  # Keep reference to logical warehouse
                    'logical_warehouse_name': row[1],
                    'is_mapped': row[4] != row[0],  # True if mapped to different warehouse
                    'mapped_warehouse_id': row[4]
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
                SELECT DISTINCT c.city_name
                FROM inventory.warehouses w
                JOIN inventory.cities c ON c.city_id = w.warehouse_parent_city_id
                WHERE w.wh_type = 'own'
                ORDER BY c.city_name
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
                    COALESCE((SELECT c.city_name FROM inventory.warehouses tw JOIN inventory.cities c ON c.city_id = tw.warehouse_parent_city_id WHERE tw.warehouse_id = t.warehouse_id), t.trip_city) AS trip_city,  -- city from the trip's warehouse (026)
                    t.trip_vehicle_id,
                    
                    -- Vehicle details  
                    v.vehicleid as vehicle_code,
                    v.vehiclename,
                    v.vehicletype,
                    v.vehiclecapacity,
                    
                    -- Origin warehouse details
                    wh_origin.warehouse_name as origin_warehouse_name,
                    (SELECT city_name FROM inventory.cities WHERE city_id = wh_origin.warehouse_parent_city_id) as origin_city,
                    
                    -- Destination warehouse details (usually vehicle)
                    wh_dest.warehouse_name as destination_warehouse_name
                    
                FROM inventory.warehouseorders wo
                LEFT JOIN inventory.colo_trips t ON wo.trip_id = t.trip_id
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
                    (SELECT city_name FROM inventory.cities WHERE city_id = wh.warehouse_parent_city_id) as warehouse_parent_city,

                    -- Trip details (vehicle details not needed for order details)
                    t.trip_date,
                    COALESCE((SELECT c.city_name FROM inventory.warehouses tw JOIN inventory.cities c ON c.city_id = tw.warehouse_parent_city_id WHERE tw.warehouse_id = t.warehouse_id), t.trip_city) AS trip_city
                    
                FROM inventory.warehouseorders wo
                LEFT JOIN inventory.warehouses wh ON wo.origin_wh_id = wh.warehouse_id
                LEFT JOIN inventory.colo_trips t ON wo.trip_id = t.trip_id  
                WHERE wo.wh_order_id = %s
            """
            
            cursor.execute(header_query, (wh_order_id,))
            header_row = cursor.fetchone()
            
            if not header_row:
                raise ValueError(f"Warehouse order {wh_order_id} not found")
            
            # Get order details with product and brand info, plus available batches
            # Use mapped warehouse for inventory lookup to handle cases like Pune->Mumbai mapping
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
                    
                    -- Available inventory batches for this product in MAPPED warehouse
                    inv.inventory_id,
                    inv.quantity_available,
                    inv.batch_code,
                    inv.mfg_date,
                    inv.exp_date
                    
                FROM inventory.warehouseorderdetails wod
                JOIN inventory.products p ON wod.product_id = p.product_id
                JOIN inventory.brands b ON p.brand_id = b.brand_id
                -- Get the operational (mapped) warehouse for inventory lookup
                JOIN inventory.warehouses origin_wh ON origin_wh.warehouse_id = %s
                LEFT JOIN inventory.inventories inv ON (
                    wod.product_id = inv.product_id 
                    AND inv.warehouse_id = COALESCE(origin_wh.mapped_warehouse_id, origin_wh.warehouse_id)  -- Use mapped warehouse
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
        Execute the complete loadout transaction using unified inventory movement infrastructure
        
        Args:
            wh_order_id: Warehouse order ID
            loadout_details: List of loadout details with batch selections
            user_id: User executing the loadout  
            notes: Additional notes
            
        Returns:
            Dictionary with transaction results
        """
        try:
            # Import inventory movement functions
            from inventory_movement import process_loadout, InventoryMovementError
            
            # Get secondary invoice references if available (not implemented here but would come from order details)
            secondary_order_refs = []  # TODO: Extract from warehouse order or detail records
            
            # Process the loadout using unified inventory infrastructure 
            result = process_loadout(
                wh_order_id=wh_order_id,
                loadout_details=loadout_details,
                secondary_order_refs=secondary_order_refs
            )
            
            # Update warehouse order details with actual quantities
            for detail in loadout_details:
                # Get primary batch info (first batch or batch with most quantity)
                primary_batch = None
                if detail.get('batch_allocations'):
                    batches_with_qty = [b for b in detail['batch_allocations'] if b.get('selected_qty', 0) > 0]
                    if batches_with_qty:
                        primary_batch = max(batches_with_qty, key=lambda x: x.get('selected_qty', 0))
                
                # Update warehouse order detail record
                update_detail_sql = text("""
                    UPDATE inventory.warehouseorderdetails
                    SET actual_qty = :actual_qty,
                        batch_code = :batch_code,
                        mfg_date = :mfg_date,
                        exp_date = :exp_date
                    WHERE wh_order_detail_id = :wh_order_detail_id
                """)
                
                db.session.execute(update_detail_sql, {
                    'actual_qty': detail['actual_qty'],
                    'batch_code': primary_batch['batch_code'] if primary_batch else None,
                    'mfg_date': primary_batch.get('mfg_date') if primary_batch else None,
                    'exp_date': primary_batch.get('exp_date') if primary_batch else None,
                    'wh_order_detail_id': detail['wh_order_detail_id']
                })
            
            # Update warehouse order status to 'completed' or 'partially_loaded'
            total_planned = sum(d.get('planned_qty', 0) for d in loadout_details)
            total_actual = sum(d.get('actual_qty', 0) for d in loadout_details)
            
            new_status = 'completed' if total_actual >= total_planned else 'partially_loaded'
            
            update_header_sql = text("""
                UPDATE inventory.warehouseorders
                SET wh_order_status = :status,
                    wh_order_actual_date = CURRENT_TIMESTAMP,
                    wh_current_date = CURRENT_TIMESTAMP
                WHERE wh_order_id = :wh_order_id
            """)
            
            db.session.execute(update_header_sql, {
                'status': new_status,
                'wh_order_id': wh_order_id
            })

            # Order journal: "has been dispatched through vehicle <code>" for each secondary order
            # this load-out carries (once per order, even if its trip has several warehouse orders)
            from services import order_journal
            dispatch_rows = db.session.execute(text("""
                WITH wo AS (SELECT wh_order_id, trip_id, linked_secondary_order_id
                            FROM inventory.warehouseorders WHERE wh_order_id = :wh_order_id),
                     linked AS (
                        SELECT linked_secondary_order_id AS order_no FROM wo WHERE linked_secondary_order_id IS NOT NULL
                        UNION SELECT d.linked_secondary_order_id FROM inventory.warehouseorderdetails d
                              WHERE d.wh_order_id = :wh_order_id AND d.linked_secondary_order_id IS NOT NULL),
                     orders AS (
                        SELECT order_no FROM linked
                        UNION SELECT s.order_no FROM inventory.secondaryorders s, wo
                              WHERE NOT EXISTS (SELECT 1 FROM linked) AND s.trip_assigned = wo.trip_id)
                SELECT o.order_no, COALESCE(t.trip_vehicle_id, s.vehicle_id, '') AS vehicle
                FROM orders o
                JOIN inventory.secondaryorders s ON s.order_no = o.order_no
                LEFT JOIN inventory.colo_trips t ON t.trip_id = s.trip_assigned
                WHERE NOT EXISTS (SELECT 1 FROM inventory.orderjournal j
                                  WHERE j.ordertype = 'Secondary' AND j.order_no = o.order_no
                                    AND j.description_text LIKE '%has been dispatched through vehicle%')
                ORDER BY o.order_no"""), {'wh_order_id': wh_order_id}).fetchall()
            for order_no, vehicle in dispatch_rows:
                order_journal.dispatched(order_no, vehicle)

            # Statuses: the trip's Planned orders are now Loaded out (live text stays 'Planned'),
            # and the trip moves to Loaded out
            from services import statuses
            trip_id = db.session.execute(text("SELECT trip_id FROM inventory.warehouseorders WHERE wh_order_id = :w"),
                                         {'w': wh_order_id}).scalar()
            if trip_id:
                db.session.execute(text("""
                    UPDATE inventory.secondaryorders SET status_id = :lo, order_status = :txt
                    WHERE trip_assigned = :t AND status_id = :planned"""),
                    {'lo': statuses.LOADED_OUT, 'txt': statuses.live_text('secondary', statuses.LOADED_OUT),
                     't': trip_id, 'planned': statuses.PLANNED})
                statuses.sync_trip(db.session, trip_id)

            # Commit all changes in a single transaction
            db.session.commit()
            
            logger.info(f"Loadout completed for warehouse order {wh_order_id} by user {user_id}")
            
            return {
                'success': True,
                'wh_order_id': wh_order_id,
                'status': new_status,
                'processed_items': result['processed_items'],
                'journal_entries_created': result['journal_entries_created'],
                'origin_wh_id': result['origin_wh_id'],
                'destination_wh_id': result['destination_wh_id'],
                'total_planned': total_planned,
                'total_actual': total_actual,
                'message': f'Loadout completed successfully using unified inventory system. Status: {new_status}',
                'secondary_order_refs': result.get('secondary_order_refs', [])
            }
            
        except InventoryMovementError as ime:
            db.session.rollback()
            logger.error(f"Inventory movement error during loadout: {ime}")
            return {
                'success': False,
                'error': f'Inventory error: {str(ime)}',
                'error_code': getattr(ime, 'error_code', 'INVENTORY_ERROR')
            }
        except Exception as e:
            db.session.rollback()
            logger.error(f"Error executing loadout transaction: {e}")
            return {
                'success': False,
                'error': str(e)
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
        
        # A warehouse picked on the screen wins; a city alone picks its first warehouse (older callers)
        if not warehouse_id and city and city != "All":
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