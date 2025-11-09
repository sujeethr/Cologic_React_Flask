from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from sqlalchemy import and_, or_, text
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

def get_operational_warehouse_id(logical_warehouse_id):
    """
    Get the operational warehouse ID for inventory operations
    Handles warehouse mapping (e.g., Pune -> Mumbai)
    
    Args:
        logical_warehouse_id: The logical warehouse ID from business logic
        
    Returns:
        The actual warehouse ID where inventory is stored
    """
    try:
        result = db.session.execute(text("""
            SELECT COALESCE(mapped_warehouse_id, warehouse_id) as operational_warehouse_id
            FROM inventory.warehouses 
            WHERE warehouse_id = :warehouse_id
        """), {"warehouse_id": logical_warehouse_id})
        
        row = result.fetchone()
        if row:
            return row[0]
        else:
            logger.warning(f"Warehouse {logical_warehouse_id} not found, using as-is")
            return logical_warehouse_id
            
    except Exception as e:
        logger.error(f"Error resolving warehouse mapping for {logical_warehouse_id}: {e}")
        return logical_warehouse_id  # Fallback to original ID

def normalize_batch_code(batch_code):
    """Normalize batch codes to handle None/'NO-BATCH'/empty equivalency"""
    if batch_code is None or batch_code == '' or batch_code == 'NO-BATCH':
        return None
    return batch_code

def validate_and_decrement_source(warehouse_id, product_id, batch_code, quantity, inventory_id=None):
    """
    Validate source inventory and decrement with row-level locking
    Returns updated inventory record or raises InventoryMovementError
    
    Args:
        warehouse_id: Source warehouse ID (logical)
        product_id: Product ID
        batch_code: Batch code (None, 'NO-BATCH', or actual batch)
        quantity: Quantity to decrement
        inventory_id: Optional specific inventory record ID for precise operations
    """
    try:
        # Resolve to operational warehouse (handles mapping like Pune->Mumbai)
        operational_warehouse_id = get_operational_warehouse_id(warehouse_id)
        
        logger.info(f"Validating source: logical_warehouse_id={warehouse_id}, operational_warehouse_id={operational_warehouse_id}, product_id={product_id}, batch_code={batch_code}, quantity={quantity}")
        
        # Normalize batch code for consistent comparison
        normalized_batch = normalize_batch_code(batch_code)
        
        # Use row-level locking to prevent concurrent access issues
        if inventory_id:
            # Precise inventory_id lookup (used by loadout for exact batch selection)
            source_inventory = db.session.query(Inventory).filter(
                Inventory.inventory_id == inventory_id
            ).with_for_update().first()
            
            if not source_inventory:
                raise InventoryMovementError(
                    f"Source inventory not found: inventory_id={inventory_id}",
                    error_code="INVENTORY_NOT_FOUND"
                )
            
            # Verify it matches expected warehouse/product/batch (safety check) with normalized comparison
            normalized_inv_batch = normalize_batch_code(source_inventory.batch_code)
            if (source_inventory.warehouse_id != operational_warehouse_id or 
                source_inventory.product_id != product_id or 
                normalized_inv_batch != normalized_batch):
                raise InventoryMovementError(
                    f"Inventory record mismatch: expected operational_warehouse_id={operational_warehouse_id}, product_id={product_id}, batch_code={normalized_batch}, "
                    f"but inventory_id={inventory_id} has warehouse_id={source_inventory.warehouse_id}, product_id={source_inventory.product_id}, batch_code={normalized_inv_batch}",
                    error_code="INVENTORY_MISMATCH"
                )
        else:
            # Standard lookup by warehouse/product/batch with normalized batch comparison
            if normalized_batch is None:
                # Handle null/NO-BATCH equivalency
                source_inventory = db.session.query(Inventory).filter(
                    and_(
                        Inventory.warehouse_id == operational_warehouse_id,
                        Inventory.product_id == product_id,
                        or_(
                            Inventory.batch_code.is_(None),
                            Inventory.batch_code == 'NO-BATCH',
                            Inventory.batch_code == ''
                        )
                    )
                ).with_for_update().first()
            else:
                # Standard batch matching
                source_inventory = db.session.query(Inventory).filter(
                    and_(
                        Inventory.warehouse_id == operational_warehouse_id,
                        Inventory.product_id == product_id,
                        Inventory.batch_code == normalized_batch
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
                   f"batch_code={batch_code}, inventory_id={source_inventory.inventory_id}, quantity={quantity}, remaining={source_inventory.quantity_available}")
        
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
        # Resolve to operational warehouse (handles mapping like Pune->Mumbai)
        operational_warehouse_id = get_operational_warehouse_id(warehouse_id)
        
        logger.info(f"Incrementing destination: logical_warehouse_id={warehouse_id}, operational_warehouse_id={operational_warehouse_id}, product_id={product_id}, batch_code={batch_code}, quantity={quantity}")
        
        # Normalize batch code for consistent handling
        normalized_batch = normalize_batch_code(batch_code)
        
        # Try to find existing inventory record with normalized batch comparison
        if normalized_batch is None:
            # Handle null/NO-BATCH equivalency
            dest_inventory = db.session.query(Inventory).filter(
                and_(
                    Inventory.warehouse_id == operational_warehouse_id,
                    Inventory.product_id == product_id,
                    or_(
                        Inventory.batch_code.is_(None),
                        Inventory.batch_code == 'NO-BATCH',
                        Inventory.batch_code == ''
                    )
                )
            ).with_for_update().first()
        else:
            # Standard batch matching
            dest_inventory = db.session.query(Inventory).filter(
                and_(
                    Inventory.warehouse_id == operational_warehouse_id,
                    Inventory.product_id == product_id,
                    Inventory.batch_code == normalized_batch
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
            # Create new inventory record with normalized batch code
            dest_inventory = Inventory(
                warehouse_id=operational_warehouse_id,  # Use operational warehouse
                product_id=product_id,
                batch_code=normalized_batch,  # Store normalized batch code
                quantity_available=quantity,
                quantity_booked_inward=0,
                quantity_booked_outward=0,
                mfg_date=mfg_date,
                exp_date=exp_date
            )
            db.session.add(dest_inventory)
            logger.info(f"Created new destination inventory: operational_warehouse_id={operational_warehouse_id}, "
                       f"product_id={product_id}, batch_code={normalized_batch}, quantity={quantity}")
        
        # Add before/after tracking to the inventory object
        dest_inventory.before_quantity = before_quantity
        dest_inventory.after_quantity = dest_inventory.quantity_available
        
        return dest_inventory
        
    except SQLAlchemyError as e:
        logger.error(f"Database error in increment_destination: {str(e)}")
        raise InventoryMovementError("Database error during destination update", error_code="DATABASE_ERROR")

def create_journal_entries(order_no, order_type, movement_type, description, items, primary_order_id=None):
    """
    Create journal entries for inventory movements
    Creates one journal entry per product movement
    """
    logger.info(f"DEBUG: create_journal_entries called with order_no={order_no}, order_type={order_type}, movement_type={movement_type}, items_count={len(items)}")
    journal_entries = []
    
    try:
        # Get origin warehouse from primary order if this is a Primary Order
        origin_wh_id = None
        if primary_order_id and order_type == 'Primary Order':
            primary_order = db.session.query(PrimaryOrder).filter(
                PrimaryOrder.primary_order_id == primary_order_id
            ).first()
            if primary_order:
                origin_wh_id = primary_order.origin_wh_id
        
        # Get the maximum journal_no and increment for new entries
        max_journal_no = db.session.query(db.func.max(InventoryJournal.journal_no)).scalar() or 0
        current_journal_no = max_journal_no + 1
        logger.info(f"DEBUG: Starting journal entries from journal_no={current_journal_no}")
        
        for item in items:
            logger.info(f"DEBUG: Processing item for journal: {item}")
            source_wh_id = item.get('source_warehouse_id') or origin_wh_id
            dest_wh_id = item.get('destination_warehouse_id')
            product_id = item['product_id']
            quantity = item['quantity']
            batch_code = item.get('batch_code', '')
            
            # Create product-level description
            product_description = f"{movement_type}: Product {product_id} ({quantity} units)"
            if batch_code:
                product_description += f" [Batch: {batch_code}]"
            
            # Determine correct order_no for journal entry
            journal_order_no = primary_order_id if order_type == 'Primary Order' and primary_order_id else order_no
            logger.info(f"DEBUG: Creating journal entry - journal_no={current_journal_no}, order_no={journal_order_no}, product_id={product_id}, qty={quantity}")
            
            # Create journal entry for each product movement
            journal_entry = InventoryJournal(
                journal_no=current_journal_no,
                order_no=journal_order_no,  # Use the correct order number
                order_type=order_type,  # Set the order type
                movement_type=movement_type,
                description=product_description,  # Product-level description
                date_time=datetime.utcnow(),
                origin_wh_id=source_wh_id,  # From primary order or item
                destination_wh_id=dest_wh_id,
                product_id=product_id,
                qty=quantity,  # Always positive
                inward_quantity=quantity if movement_type in ['Primary Inwarding', 'Delivery'] else 0,
                outward_quantity=quantity if movement_type in ['Loadout'] else 0,
                batch_code=batch_code,
                updated_stock=item.get('dest_updated_stock', 0)
            )
            
            logger.info(f"DEBUG: Journal entry created: {journal_entry.__dict__}")
            journal_entries.append(journal_entry)
            current_journal_no += 1  # Increment for next entry
        
        # Add all journal entries to session
        logger.info(f"DEBUG: Adding {len(journal_entries)} journal entries to database session")
        for entry in journal_entries:
            db.session.add(entry)
            logger.info(f"DEBUG: Added journal entry to session: journal_no={entry.journal_no}, order_no={entry.order_no}")
        
        # Try to commit or flush to see if there are any database issues
        try:
            db.session.flush()  # This will execute the INSERT but not commit yet
            logger.info(f"DEBUG: Successfully flushed {len(journal_entries)} journal entries to database")
        except Exception as flush_error:
            logger.error(f"DEBUG: Error flushing journal entries to database: {flush_error}")
            raise
        
        logger.info(f"Created {len(journal_entries)} journal entries for order {order_no}")
        return journal_entries
        
    except Exception as e:
        logger.error(f"Error creating journal entries: {str(e)}")
        raise InventoryMovementError("Error creating journal entries", error_code="JOURNAL_ERROR")

def process_loadout(wh_order_id, loadout_details, secondary_order_refs=None):
    """
    Process warehouse loadout using inventory movement infrastructure
    
    Args:
        wh_order_id: Warehouse order ID
        loadout_details: List of loadout details with batch allocations
        secondary_order_refs: List of secondary invoice numbers
        
    Returns:
        Dictionary with processed items and journal entries
    """
    try:
        processed_items = []
        
        # Build description with secondary invoices
        order_no = f"WH-{wh_order_id}"
        secondary_refs_str = ", ".join(secondary_order_refs) if secondary_order_refs else "N/A"
        base_description = f"Loadout for warehouse order {wh_order_id}; Secondary invoices: {secondary_refs_str}"
        
        # Get origin and destination warehouse info from the warehouse order
        wh_order = db.session.execute(
            text("SELECT origin_wh_id, destination_wh_id FROM inventory.warehouseorders WHERE wh_order_id = :wh_order_id"),
            {"wh_order_id": wh_order_id}
        ).first()
        
        if not wh_order:
            raise InventoryMovementError(f"Warehouse order {wh_order_id} not found", error_code="ORDER_NOT_FOUND")
        
        origin_wh_id = wh_order[0]
        destination_wh_id = wh_order[1]  # This should be the vehicle warehouse
        
        for detail in loadout_details:
            product_id = detail['product_id']
            
            # Process batch allocations (from upstream allocation)
            for batch in detail.get('batch_allocations', []):
                if batch['selected_qty'] <= 0:
                    continue
                    
                inventory_id = batch['inventory_id']
                quantity = batch['selected_qty']
                batch_code = batch['batch_code']
                mfg_date = batch.get('mfg_date')
                exp_date = batch.get('exp_date')
                
                # Validate and decrement source (warehouse)
                source_inventory = validate_and_decrement_source(
                    warehouse_id=origin_wh_id,
                    product_id=product_id, 
                    batch_code=batch_code,
                    quantity=quantity,
                    inventory_id=inventory_id  # Use precise inventory_id
                )
                
                # Increment destination (vehicle)
                dest_inventory = increment_destination(
                    warehouse_id=destination_wh_id,
                    product_id=product_id,
                    batch_code=batch_code, 
                    quantity=quantity,
                    mfg_date=mfg_date,
                    exp_date=exp_date
                )
                
                # Track processed item with before/after quantities
                item_result = {
                    'product_id': product_id,
                    'quantity': quantity,
                    'batch_code': batch_code,
                    'inventory_id': inventory_id,
                    'source_warehouse_id': origin_wh_id,
                    'destination_warehouse_id': destination_wh_id,
                    'source_updated_stock': source_inventory.quantity_available,
                    'dest_updated_stock': dest_inventory.quantity_available,
                    'before_quantity': source_inventory.before_quantity if hasattr(source_inventory, 'before_quantity') else None,
                    'after_quantity': dest_inventory.after_quantity if hasattr(dest_inventory, 'after_quantity') else None
                }
                
                processed_items.append(item_result)
        
        # Create journal entries for the loadout
        logger.info(f"DEBUG: About to create journal entries for loadout - order_no={order_no}, items_count={len(processed_items)}")
        logger.info(f"DEBUG: Processed items: {processed_items}")
        
        journal_entries = create_journal_entries(
            order_no=order_no,
            order_type='Secondary Order', 
            movement_type='Loadout',
            description=base_description,
            items=processed_items
        )
        
        logger.info(f"DEBUG: Journal entries created - count={len(journal_entries) if journal_entries else 0}")
        if journal_entries:
            for i, entry in enumerate(journal_entries):
                logger.info(f"DEBUG: Journal entry {i}: journal_no={entry.journal_no}, order_no={entry.order_no}, product_id={entry.product_id}, qty={entry.qty}")
        else:
            logger.error("DEBUG: No journal entries returned from create_journal_entries!")
        
        
        # Update warehouse order status to complete
        update_status_sql = text("""
            UPDATE inventory.warehouseorders
            SET wh_order_status = 'complete',
                wh_order_actual_date = CURRENT_TIMESTAMP,
                wh_current_date = CURRENT_TIMESTAMP
            WHERE wh_order_id = :wh_order_id
        """)
        
        db.session.execute(update_status_sql, {"wh_order_id": wh_order_id})
        
        logger.info(f"Successfully processed loadout for warehouse order {wh_order_id} with {len(processed_items)} items and updated status to complete")
        
        return {
            'processed_items': processed_items,
            'journal_entries_created': len(journal_entries),
            'wh_order_id': wh_order_id,
            'origin_wh_id': origin_wh_id,
            'destination_wh_id': destination_wh_id,
            'secondary_order_refs': secondary_order_refs,
            'wh_order_status': 'complete'
        }
        
    except Exception as e:
        logger.error(f"Error processing loadout: {str(e)}")
        raise InventoryMovementError(f"Error processing loadout: {str(e)}", error_code="LOADOUT_ERROR")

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
                order_no, order_type, movement_type, description, processed_items, primary_order_id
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