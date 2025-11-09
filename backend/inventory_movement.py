from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from sqlalchemy import and_, or_
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime
import logging
import re
from decimal import Decimal

from models import db, Inventory, InventoryJournal, PrimaryOrder

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create blueprint
inventory_bp = Blueprint('inventory', __name__, url_prefix='/api/v1/inventory')

class InventoryMovementError(Exception):
    """Custom exception for inventory movement errors"""
    def __init__(self, message, error_code=None):
        self.message = message
        self.error_code = error_code
        super().__init__(self.message)

def validate_and_decrement_source(warehouse_id, product_id, batch_code, quantity):
    """
    Validate source inventory and decrement with row-level locking
    Returns updated inventory record or raises InventoryMovementError
    """
    try:
        # Use row-level locking to prevent concurrent access issues
        source_inventory = db.session.query(Inventory).filter(
            and_(
                Inventory.warehouse_id == warehouse_id,
                Inventory.product_id == product_id,
                Inventory.batch_code == batch_code
            )
        ).with_for_update().first()
        
        if not source_inventory:
            raise InventoryMovementError(
                f"Source inventory not found: warehouse_id={warehouse_id}, product_id={product_id}, batch_code={batch_code}",
                error_code="INVENTORY_NOT_FOUND"
            )
        
        # Check available quantity (considering booked quantities)
        available_qty = (source_inventory.quantity_available or 0) - (source_inventory.quantity_booked_outward or 0)
        
        if available_qty < quantity:
            raise InventoryMovementError(
                f"Insufficient stock: available={available_qty}, requested={quantity}",
                error_code="INSUFFICIENT_STOCK"
            )
        
        # Decrement the available quantity
        source_inventory.quantity_available = (source_inventory.quantity_available or 0) - quantity
        
        logger.info(f"Decremented source inventory: warehouse_id={warehouse_id}, product_id={product_id}, "
                   f"batch_code={batch_code}, quantity={quantity}, remaining={source_inventory.quantity_available}")
        
        return source_inventory
        
    except SQLAlchemyError as e:
        logger.error(f"Database error in validate_and_decrement_source: {str(e)}")
        raise InventoryMovementError("Database error during source validation", error_code="DATABASE_ERROR")

def increment_destination(warehouse_id, product_id, batch_code, quantity, mfg_date=None, exp_date=None):
    """
    Increment destination inventory, creating new record if needed
    Returns updated/created inventory record with before/after quantities
    """
    try:
        # Try to find existing inventory record
        dest_inventory = db.session.query(Inventory).filter(
            and_(
                Inventory.warehouse_id == warehouse_id,
                Inventory.product_id == product_id,
                Inventory.batch_code == batch_code
            )
        ).with_for_update().first()
        
        before_quantity = 0
        
        if dest_inventory:
            # Update existing record
            before_quantity = dest_inventory.quantity_available or 0
            dest_inventory.quantity_available = before_quantity + quantity
            logger.info(f"Incremented existing destination inventory: warehouse_id={warehouse_id}, "
                       f"product_id={product_id}, batch_code={batch_code}, quantity={quantity}, "
                       f"before={before_quantity}, after={dest_inventory.quantity_available}")
        else:
            # Create new inventory record
            dest_inventory = Inventory(
                warehouse_id=warehouse_id,
                product_id=product_id,
                batch_code=batch_code,
                quantity_available=quantity,
                quantity_booked_inward=0,
                quantity_booked_outward=0,
                mfg_date=mfg_date,
                exp_date=exp_date
            )
            db.session.add(dest_inventory)
            logger.info(f"Created new destination inventory: warehouse_id={warehouse_id}, "
                       f"product_id={product_id}, batch_code={batch_code}, quantity={quantity}")
        
        # Add before/after tracking to the inventory object
        dest_inventory.before_quantity = before_quantity
        dest_inventory.after_quantity = dest_inventory.quantity_available
        
        return dest_inventory
        
    except SQLAlchemyError as e:
        logger.error(f"Database error in increment_destination: {str(e)}")
        raise InventoryMovementError("Database error during destination update", error_code="DATABASE_ERROR")

def create_journal_entries(order_no, order_type, movement_type, description, items):
    """
    Create journal entries for inventory movements
    Creates one journal entry per product movement
    """
    journal_entries = []
    
    try:
        # Extract numeric part from order number for database storage
        # Convert "P-012" to 12, "S-045" to 45, etc.
        order_no_numeric = None
        if order_no:
            match = re.search(r'(\d+)', order_no)
            if match:
                order_no_numeric = int(match.group(1))
        
        # Get the maximum journal_no and increment for new entries
        max_journal_no = db.session.query(db.func.max(InventoryJournal.journal_no)).scalar() or 0
        current_journal_no = max_journal_no + 1
        
        for item in items:
            source_wh_id = item.get('source_warehouse_id')
            dest_wh_id = item.get('destination_warehouse_id')
            product_id = item['product_id']
            quantity = item['quantity']
            batch_code = item.get('batch_code', '')
            
            # Create journal entry for each product movement
            # This creates a record for tracking the movement
            journal_entry = InventoryJournal(
                journal_no=current_journal_no,
                order_no=order_no_numeric,
                date_time=datetime.utcnow(),
                origin_wh_id=source_wh_id,
                destination_wh_id=dest_wh_id,
                product_id=product_id,
                batch_code=batch_code,
                updated_stock=Decimal(str(item.get('dest_updated_stock', item.get('source_updated_stock', 0))))
            )
            journal_entries.append(journal_entry)
            current_journal_no += 1  # Increment for next entry
        
        # Add all journal entries to session
        for entry in journal_entries:
            db.session.add(entry)
        
        logger.info(f"Created {len(journal_entries)} journal entries for order {order_no}")
        return journal_entries
        
    except Exception as e:
        logger.error(f"Error creating journal entries: {str(e)}")
        raise InventoryMovementError("Error creating journal entries", error_code="JOURNAL_ERROR")

@inventory_bp.route('/movement', methods=['POST'])
@jwt_required()
def process_inventory_movement():
    """
    Main endpoint for processing inventory movements
    Supports Primary Inwarding, Loadout, Delivery, and internal transfers
    """
    try:
        # Get request data
        data = request.get_json()
        
        if not data:
            return jsonify({
                'isSuccess': False,
                'data': None,
                'message': 'No data provided'
            }), 400
        
        # Validate required fields
        required_fields = ['order_no', 'order_type', 'movement_type', 'items']
        for field in required_fields:
            if field not in data:
                return jsonify({
                    'isSuccess': False,
                    'data': None,
                    'message': f'Missing required field: {field}'
                }), 400
        
        order_no = data['order_no']
        order_type = data['order_type']
        movement_type = data['movement_type']
        primary_order_id = data.get('primary_order_id')  # Optional field for Primary Orders
        description = data.get('description', f'{movement_type} for {order_no}')
        items = data['items']
        
        if not items or not isinstance(items, list):
            return jsonify({
                'isSuccess': False,
                'data': None,
                'message': 'Items must be a non-empty list'
            }), 400
        
        # Start database transaction
        try:
            processed_items = []
            
            for item in items:
                # Validate item structure
                if 'product_id' not in item or 'quantity' not in item:
                    raise InventoryMovementError("Each item must have product_id and quantity")
                
                source_wh_id = item.get('source_warehouse_id')
                dest_wh_id = item.get('destination_warehouse_id')
                product_id = item['product_id']
                quantity = item['quantity']
                batch_code = item.get('batch_code', '')
                mfg_date = item.get('mfg_date')
                exp_date = item.get('exp_date')
                
                # Convert date strings to date objects if provided
                if mfg_date and isinstance(mfg_date, str):
                    mfg_date = datetime.strptime(mfg_date, '%Y-%m-%d').date()
                if exp_date and isinstance(exp_date, str):
                    exp_date = datetime.strptime(exp_date, '%Y-%m-%d').date()
                
                item_result = {
                    'product_id': product_id,
                    'quantity': quantity,
                    'batch_code': batch_code,
                    'before_quantity': 0,
                    'after_quantity': 0
                }
                
                # Process source warehouse (if applicable)
                if source_wh_id:
                    source_inventory = validate_and_decrement_source(
                        source_wh_id, product_id, batch_code, quantity
                    )
                    item_result['source_warehouse_id'] = source_wh_id
                    item_result['source_updated_stock'] = source_inventory.quantity_available
                
                # Process destination warehouse (if applicable)
                if dest_wh_id:
                    dest_inventory = increment_destination(
                        dest_wh_id, product_id, batch_code, quantity, mfg_date, exp_date
                    )
                    item_result['destination_warehouse_id'] = dest_wh_id
                    item_result['dest_updated_stock'] = dest_inventory.quantity_available
                    item_result['before_quantity'] = dest_inventory.before_quantity
                    item_result['after_quantity'] = dest_inventory.after_quantity
                
                processed_items.append(item_result)
            
            # Create journal entries
            journal_entries = create_journal_entries(
                order_no, order_type, movement_type, description, processed_items
            )
            
            # Update primary order status if this is a Primary Inwarding
            if order_type == 'Primary Order' and movement_type == 'Primary Inwarding':
                try:
                    if primary_order_id:
                        # Use the provided primary_order_id directly
                        primary_order = db.session.query(PrimaryOrder).filter(
                            PrimaryOrder.primary_order_id == primary_order_id
                        ).first()
                        
                        if primary_order:
                            primary_order.primary_order_status = 'Completed'
                            primary_order.primary_order_actual_date = datetime.utcnow()
                            logger.info(f"Updated primary order {order_no} (ID: {primary_order_id}) status to Completed")
                        else:
                            logger.warning(f"Primary order {order_no} (ID: {primary_order_id}) not found for status update")
                    else:
                        logger.warning(f"No primary_order_id provided for Primary Inwarding {order_no}")
                
                except Exception as e:
                    logger.error(f"Error updating primary order status: {str(e)}")
                    # Don't fail the whole transaction for this
            
            # Commit transaction
            db.session.commit()
            
            logger.info(f"Successfully processed inventory movement for order {order_no}")
            
            # Create detailed success message with before/after quantities
            quantity_details = []
            for item in processed_items:
                if 'before_quantity' in item and 'after_quantity' in item:
                    quantity_details.append(f"Product {item['product_id']}: {item['before_quantity']} → {item['after_quantity']} (+{item['quantity']})")
            
            success_message = f"Inventory movement completed for {order_no}. "
            if quantity_details:
                success_message += f"Quantity changes: {', '.join(quantity_details)}"
            
            return jsonify({
                'isSuccess': True,
                'data': {
                    'order_no': order_no,
                    'order_type': order_type,
                    'movement_type': movement_type,
                    'processed_items': processed_items,
                    'journal_entries_created': len(journal_entries),
                    'quantity_details': quantity_details
                },
                'message': success_message
            }), 200
            
        except InventoryMovementError as e:
            # Rollback transaction
            db.session.rollback()
            logger.error(f"Inventory movement error: {e.message}")
            
            return jsonify({
                'isSuccess': False,
                'data': None,
                'message': e.message,
                'error_code': e.error_code
            }), 400
            
        except Exception as e:
            # Rollback transaction
            db.session.rollback()
            logger.error(f"Unexpected error in inventory movement: {str(e)}")
            
            return jsonify({
                'isSuccess': False,
                'data': None,
                'message': 'An unexpected error occurred during inventory movement'
            }), 500
            
    except Exception as e:
        logger.error(f"Request processing error: {str(e)}")
        return jsonify({
            'isSuccess': False,
            'data': None,
            'message': 'Error processing request'
        }), 500