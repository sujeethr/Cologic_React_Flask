"""
Warehouse Orders API Routes

Flask blueprint for warehouse order endpoints including:
- Generate warehouse orders from trips
- Get warehouse order details  
- Update warehouse order status
- Handle trip editing impacts on warehouse orders
"""

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
import logging
from warehouse_orders import (
    create_warehouse_order,
    generate_warehouse_order_from_trip,
    get_warehouse_order_details,
    update_warehouse_order_status,
    get_trip_orders_aggregated
)

# Configure logging
logger = logging.getLogger(__name__)

# Create blueprint
warehouse_orders_bp = Blueprint('warehouse_orders', __name__, url_prefix='/api/warehouse-orders')

@warehouse_orders_bp.route('/generate-from-trip', methods=['POST'])
@jwt_required()
def generate_warehouse_order_from_trip_endpoint():
    """
    Generate warehouse order from trip ID.
    
    Expected JSON payload:
    {
        "trip_id": 123,
        "origin_wh_id": 456, 
        "destination_wh_id": 789,
        "movement_reference": "optional reference"
    }
    """
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'error': 'Request body is required'
            }), 400
            
        # Validate required fields
        required_fields = ['trip_id', 'origin_wh_id', 'destination_wh_id']
        missing_fields = [field for field in required_fields if field not in data]
        
        if missing_fields:
            return jsonify({
                'success': False,
                'error': f'Missing required fields: {", ".join(missing_fields)}'
            }), 400
        
        # Extract parameters
        trip_id = data['trip_id']
        origin_wh_id = data['origin_wh_id']
        destination_wh_id = data['destination_wh_id'] 
        movement_reference = data.get('movement_reference')
        
        # Validate types
        if not isinstance(trip_id, int) or not isinstance(origin_wh_id, int) or not isinstance(destination_wh_id, int):
            return jsonify({
                'success': False,
                'error': 'trip_id, origin_wh_id, and destination_wh_id must be integers'
            }), 400
        
        # Generate warehouse order
        result = generate_warehouse_order_from_trip(
            trip_id=trip_id,
            origin_wh_id=origin_wh_id,
            destination_wh_id=destination_wh_id,
            movement_reference=movement_reference
        )
        
        if result['success']:
            return jsonify(result), 201
        else:
            return jsonify(result), 400
            
    except Exception as e:
        logger.error(f"Error in generate warehouse order endpoint: {e}")
        return jsonify({
            'success': False,
            'error': f'Internal server error: {str(e)}'
        }), 500

@warehouse_orders_bp.route('/<int:warehouse_order_id>', methods=['GET'])
@jwt_required()
def get_warehouse_order_endpoint(warehouse_order_id):
    """
    Get warehouse order details by ID.
    """
    try:
        result = get_warehouse_order_details(warehouse_order_id)
        
        if result['success']:
            return jsonify(result), 200
        else:
            return jsonify(result), 404
            
    except Exception as e:
        logger.error(f"Error getting warehouse order {warehouse_order_id}: {e}")
        return jsonify({
            'success': False,
            'error': f'Internal server error: {str(e)}'
        }), 500

@warehouse_orders_bp.route('/<int:warehouse_order_id>/status', methods=['PATCH'])
@jwt_required()
def update_warehouse_order_status_endpoint(warehouse_order_id):
    """
    Update warehouse order status.
    
    Expected JSON payload:
    {
        "status": "issued"
    }
    """
    try:
        data = request.get_json()
        
        if not data or 'status' not in data:
            return jsonify({
                'success': False,
                'error': 'Status field is required in request body'
            }), 400
        
        new_status = data['status']
        
        # Validate status value
        valid_statuses = ['planned', 'issued']
        if new_status not in valid_statuses:
            return jsonify({
                'success': False,
                'error': f'Status must be one of: {", ".join(valid_statuses)}'
            }), 400
        
        result = update_warehouse_order_status(warehouse_order_id, new_status)
        
        if result['success']:
            return jsonify(result), 200
        else:
            return jsonify(result), 400
            
    except Exception as e:
        logger.error(f"Error updating warehouse order status: {e}")
        return jsonify({
            'success': False,
            'error': f'Internal server error: {str(e)}'
        }), 500

@warehouse_orders_bp.route('/create', methods=['POST'])
@jwt_required()
def create_warehouse_order_endpoint():
    """
    Create warehouse order directly (for advanced use cases).
    
    Expected JSON payload:
    {
        "origin_wh_id": 123,
        "destination_wh_id": 456,
        "product_quantities": [
            {"product_id": 1, "planned_qty": 10},
            {"product_id": 2, "planned_qty": 5}
        ],
        "trip_id": 789,  // optional
        "movement_type": "outbound",  // optional, defaults to outbound
        "movement_reference": "REF123"  // optional
    }
    """
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'error': 'Request body is required'
            }), 400
        
        # Validate required fields
        required_fields = ['origin_wh_id', 'destination_wh_id', 'product_quantities']
        missing_fields = [field for field in required_fields if field not in data]
        
        if missing_fields:
            return jsonify({
                'success': False,
                'error': f'Missing required fields: {", ".join(missing_fields)}'
            }), 400
        
        # Validate product quantities format
        product_quantities = data['product_quantities']
        if not isinstance(product_quantities, list) or len(product_quantities) == 0:
            return jsonify({
                'success': False,
                'error': 'product_quantities must be a non-empty list'
            }), 400
        
        for i, item in enumerate(product_quantities):
            if not isinstance(item, dict) or 'product_id' not in item or 'planned_qty' not in item:
                return jsonify({
                    'success': False,
                    'error': f'Product quantity item {i} must have product_id and planned_qty fields'
                }), 400
        
        # Create warehouse order
        result = create_warehouse_order(
            origin_wh_id=data['origin_wh_id'],
            destination_wh_id=data['destination_wh_id'],
            product_quantities=product_quantities,
            trip_id=data.get('trip_id'),
            movement_type=data.get('movement_type', 'outbound'),
            movement_reference=data.get('movement_reference')
        )
        
        if result['success']:
            return jsonify(result), 201
        else:
            return jsonify(result), 400
            
    except Exception as e:
        logger.error(f"Error creating warehouse order: {e}")
        return jsonify({
            'success': False,
            'error': f'Internal server error: {str(e)}'
        }), 500

@warehouse_orders_bp.route('/trip/<int:trip_id>/preview', methods=['GET'])
@jwt_required()
def preview_trip_warehouse_order(trip_id):
    """
    Preview what warehouse order would be generated from a trip without creating it.
    Useful for showing users what will be created before confirmation.
    """
    try:
        # Get aggregated product quantities from trip
        product_quantities, trip_info = get_trip_orders_aggregated(trip_id)
        
        if not product_quantities:
            return jsonify({
                'success': False,
                'error': f'No products found for trip {trip_id}'
            }), 404
        
        # Calculate totals
        total_qty = sum(item['planned_qty'] for item in product_quantities)
        
        preview_data = {
            'success': True,
            'trip_info': trip_info,
            'product_quantities': product_quantities,
            'total_products': len(product_quantities),
            'total_quantity': total_qty,
            'estimated_status': 'planned'
        }
        
        return jsonify(preview_data), 200
        
    except Exception as e:
        logger.error(f"Error previewing trip warehouse order: {e}")
        return jsonify({
            'success': False,
            'error': f'Internal server error: {str(e)}'
        }), 500

@warehouse_orders_bp.route('/by-trip/<int:trip_id>', methods=['GET'])
@jwt_required()
def get_warehouse_orders_by_trip(trip_id):
    """
    Get all warehouse orders associated with a specific trip.
    """
    try:
        from warehouse_orders import get_db_connection
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Get warehouse orders for this trip
        sql = """
            SELECT wh_order_id, wh_order_status, wh_order_total_qty,
                   wh_order_planned_date, wh_movement_reference
            FROM inventory.warehouseorders
            WHERE trip_id = %s
            ORDER BY wh_order_booking_date DESC
        """
        
        cursor.execute(sql, (trip_id,))
        rows = cursor.fetchall()
        
        warehouse_orders = []
        for row in rows:
            warehouse_orders.append({
                'wh_order_id': row[0],
                'wh_order_status': row[1],
                'wh_order_total_qty': row[2],
                'wh_order_planned_date': row[3].isoformat() if row[3] else None,
                'wh_movement_reference': row[4]
            })
        
        cursor.close()
        conn.close()
        
        return jsonify({
            'success': True,
            'trip_id': trip_id,
            'warehouse_orders': warehouse_orders,
            'count': len(warehouse_orders)
        }), 200
        
    except Exception as e:
        logger.error(f"Error getting warehouse orders by trip: {e}")
        return jsonify({
            'success': False,
            'error': f'Internal server error: {str(e)}'
        }), 500

@warehouse_orders_bp.route('/trip/<int:trip_id>/update', methods=['POST'])
@jwt_required()
def update_warehouse_orders_for_trip_endpoint(trip_id):
    """
    Update warehouse orders when a trip is modified.
    This endpoint can be called manually or by trip management systems
    when orders are added/removed from trips.
    """
    try:
        from warehouse_orders import update_warehouse_orders_for_trip_changes
        
        result = update_warehouse_orders_for_trip_changes(trip_id)
        
        if result['success']:
            return jsonify(result), 200
        else:
            return jsonify(result), 400
            
    except Exception as e:
        logger.error(f"Error updating warehouse orders for trip: {e}")
        return jsonify({
            'success': False,
            'error': f'Internal server error: {str(e)}'
        }), 500

@warehouse_orders_bp.route('/trip/<int:trip_id>/delete', methods=['DELETE'])
@jwt_required()
def delete_warehouse_orders_for_trip_endpoint(trip_id):
    """
    Delete all warehouse orders for a trip.
    Used when a trip is completely removed or cancelled.
    """
    try:
        from warehouse_orders import delete_warehouse_orders_for_trip
        
        result = delete_warehouse_orders_for_trip(trip_id)
        
        if result['success']:
            return jsonify(result), 200
        else:
            return jsonify(result), 400
            
    except Exception as e:
        logger.error(f"Error deleting warehouse orders for trip: {e}")
        return jsonify({
            'success': False,
            'error': f'Internal server error: {str(e)}'
        }), 500

# Error handlers
@warehouse_orders_bp.errorhandler(400)
def bad_request(error):
    return jsonify({
        'success': False,
        'error': 'Bad request'
    }), 400

@warehouse_orders_bp.errorhandler(404)
def not_found(error):
    return jsonify({
        'success': False,
        'error': 'Resource not found'
    }), 404

@warehouse_orders_bp.errorhandler(500)
def internal_error(error):
    return jsonify({
        'success': False,
        'error': 'Internal server error'
    }), 500