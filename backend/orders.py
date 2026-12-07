from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from models import db, SecondaryOrder, SecondaryOrderDetail, Inventory, CologicUser, Brand, Store, Product, Trip, Vehicle, Warehouse, TripAssignment, user_label
from sqlalchemy import text, func
from datetime import datetime, UTC, timedelta, date
import uuid
import os
import logging
from services import order_journal
from services import order_charges
from services import statuses
from services import operating_warehouses
from services import live_content

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

orders_bp = Blueprint('orders', __name__)

def _attach_charges(dicts, key='order_no'):
    """Add each order's charge (Contract Management pricing) as d['charge']; never breaks the caller."""
    try:
        charges = order_charges.charges_for([d.get(key) for d in dicts])
    except Exception as e:
        db.session.rollback()
        print(f"⚠️ Could not price orders: {e}")
        charges = {}
    for d in dicts:
        d['charge'] = charges.get(d.get(key))
    return charges


@orders_bp.route('/secondary-orders', methods=['GET'])
@jwt_required()
def get_secondary_orders():
    """Get all secondary orders with optional filtering"""
    try:
        # Get query parameters
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 25, type=int)
        search = request.args.get('search', '', type=str)
        status = request.args.get('status', '', type=str)
        city = request.args.get('city', '', type=str)
        trip_id = request.args.get('trip_id', '', type=str)
        start_date = request.args.get('start_date', '', type=str)
        end_date = request.args.get('end_date', '', type=str)
        sort_by = request.args.get('sort_by', 'booking_date', type=str)
        sort_order = request.args.get('sort_order', 'desc', type=str)
        
        # Set default date range if not provided (last 2 days)
        if not start_date:
            yesterday = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
            start_date = yesterday
        if not end_date:
            today = datetime.now().strftime('%Y-%m-%d')
            end_date = today
            
        print(f"🔍 API Request params: page={page}, per_page={per_page}, search='{search}', status='{status}', city='{city}', dates={start_date} to {end_date}, sort={sort_by} {sort_order}")
        
        # Build query with joins to get brand and store names from inventory schema
        query = db.session.query(
            SecondaryOrder,
            Brand.brand_name,
            Store.store_name,
            Brand.active.label('brand_active')
        ).outerjoin(
            Brand, SecondaryOrder.order_brand == Brand.brand_id
        ).outerjoin(
            Store, SecondaryOrder.store_id == Store.store_id
        )
        
        # Apply filters
        if search:
            query = query.filter(
                db.or_(
                    SecondaryOrder.order_number.ilike(f'%{search}%'),
                    db.cast(SecondaryOrder.order_no, db.String).ilike(f'%{search}%'),
                    SecondaryOrder.invoice_id.ilike(f'%{search}%'),
                    Brand.brand_name.ilike(f'%{search}%'),
                    Store.store_name.ilike(f'%{search}%'),
                    SecondaryOrder.order_city.ilike(f'%{search}%')
                )
            )
        
        if status and status != 'All':
            status_id = statuses.id_for_label('secondary', status)
            if status_id is not None:
                query = query.filter(SecondaryOrder.status_id == status_id)
            
        if city and city != 'All':
            query = query.filter(SecondaryOrder.order_city == city)
            
        if trip_id:
            query = query.filter(SecondaryOrder.trip_assigned == int(trip_id))
            
        # Apply date range filter (always applied with defaults)
        try:
            start_date_obj = datetime.strptime(start_date, '%Y-%m-%d').date()
            query = query.filter(db.func.date(SecondaryOrder.booking_date) >= start_date_obj)
        except ValueError:
            # If date parsing fails, use yesterday as default
            yesterday = (datetime.now() - timedelta(days=1)).date()
            query = query.filter(db.func.date(SecondaryOrder.booking_date) >= yesterday)
                
        try:
            end_date_obj = datetime.strptime(end_date, '%Y-%m-%d').date()
            query = query.filter(db.func.date(SecondaryOrder.booking_date) <= end_date_obj)
        except ValueError:
            # If date parsing fails, use today as default
            today = datetime.now().date()
            query = query.filter(db.func.date(SecondaryOrder.booking_date) <= today)
        
        # Apply sorting with proper column mapping
        # For joined columns, we need to sort by the joined table columns
        if sort_by == 'brand_name':
            if sort_order == 'desc':
                query = query.order_by(Brand.brand_name.desc().nulls_last())
            else:
                query = query.order_by(Brand.brand_name.asc().nulls_last())
        elif sort_by == 'store_name':
            if sort_order == 'desc':
                query = query.order_by(Store.store_name.desc().nulls_last())
            else:
                query = query.order_by(Store.store_name.asc().nulls_last())
        else:
            # For other columns, map to SecondaryOrder columns
            column_mapping = {
                'order_number': 'order_number',
                'city': 'order_city',
                'locality': 'order_locality',
                'trip': 'trip_number',
                'invoice_number': 'invoice_id',
                'order_quantity': 'order_qty',
                'invoice_amount': 'invoice_amount',
                'cologic_charges': 'cologic_charges',
                'driver': 'trip_assigned',
                'order_date': 'booking_date',
                'status': 'status_id'
            }
            
            actual_column = column_mapping.get(sort_by, 'booking_date')
            sort_column = getattr(SecondaryOrder, actual_column, SecondaryOrder.booking_date)
            
            if sort_order == 'desc':
                query = query.order_by(sort_column.desc().nulls_last())
            else:
                query = query.order_by(sort_column.asc().nulls_last())
        
        # Paginate
        paginated_results = query.paginate(
            page=page, 
            per_page=per_page, 
            error_out=False
        )
        
        # Convert to dict with proper brand and store names
        orders_data = []
        for order, brand_name, store_name, brand_active in paginated_results.items:
            order_dict = order.to_dict(brand_name=brand_name, store_name=store_name, brand_active=brand_active)
            orders_data.append(order_dict)

        _attach_charges(orders_data)
        print(f"📦 Returning {len(orders_data)} orders out of {paginated_results.total} total")

        return jsonify({
            'isSuccess': True,
            'data': {
                'orders': orders_data,
                'pagination': {
                    'page': page,
                    'pages': paginated_results.pages,
                    'per_page': per_page,
                    'total': paginated_results.total,
                    'has_next': paginated_results.has_next,
                    'has_prev': paginated_results.has_prev
                }
            },
            'message': 'Secondary orders retrieved successfully'
        })
        
    except Exception as e:
        return jsonify({
            'isSuccess': False,
            'message': f'Error retrieving secondary orders: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/debug/schema', methods=['GET'])
@jwt_required()
def debug_schema():
    """Debug endpoint to check schema alignment"""
    try:
        # Test query
        sample_order = db.session.query(SecondaryOrder).first()
        if sample_order:
            return jsonify({
                'isSuccess': True,
                'data': {
                    'sample_order': sample_order.to_dict(),
                    'table_columns': [c.name for c in SecondaryOrder.__table__.columns],
                    'database_name': db.engine.url.database,
                    'schema': 'inventory'
                },
                'message': 'Schema debug info retrieved successfully'
            })
        else:
            return jsonify({
                'isSuccess': True,
                'data': {
                    'sample_order': None,
                    'table_columns': [c.name for c in SecondaryOrder.__table__.columns],
                    'database_name': db.engine.url.database,
                    'schema': 'inventory'
                },
                'message': 'No orders found, but schema info retrieved'
            })
    except Exception as e:
        return jsonify({
            'isSuccess': False,
            'message': f'Error getting schema debug info: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/secondary-orders', methods=['POST'])
@jwt_required()
def create_secondary_order():
    """Create a new secondary order with line items (Head & Sub-list structure)"""
    try:
        current_user_id = get_jwt_identity()
        data = request.get_json()
        
        print(f"Received order data: {data}")
        print(f"Current user ID: {current_user_id}")
        
        # Validate required fields
        if not data.get('order_brand') or not data.get('store_id'):
            return jsonify({
                'isSuccess': False,
                'message': 'Brand and Store are required',
                'errors': {'general': ['Brand and Store are required']}
            }), 400
        
        # Validate line items
        line_items = data.get('details', [])
        if not line_items:
            return jsonify({
                'isSuccess': False,
                'message': 'At least one line item is required',
                'errors': {'general': ['At least one line item is required']}
            }), 400
        
        # Generate order number if not provided
        if not data.get('order_number'):
            # Format: S-MM-YYYY-XXXX
            now = datetime.now()
            # Get the next sequence number (simplified)
            last_order = SecondaryOrder.query.filter(
                SecondaryOrder.order_number.like(f'S-{now.month:02d}-{now.year}-%')
            ).order_by(SecondaryOrder.order_number.desc()).first()
            
            if last_order:
                last_seq = int(last_order.order_number.split('-')[-1])
                next_seq = last_seq + 1
            else:
                next_seq = 1000
                
            order_number = f'S-{now.month:02d}-{now.year}-{next_seq}'
        else:
            order_number = data['order_number']
        
        # Generate next order_no
        last_order_no = SecondaryOrder.query.order_by(SecondaryOrder.order_no.desc()).first()
        next_order_no = (last_order_no.order_no + 1) if last_order_no else 1000
        
        # Create new order (Header)
        new_order = SecondaryOrder(
            order_no=next_order_no,
            order_number=order_number,
            order_brand=data.get('order_brand'),
            store_id=data.get('store_id'),
            order_city=data.get('order_city', ''),
            order_locality=data.get('order_locality', ''),
            delivery_reqd_date=datetime.strptime(data['delivery_reqd_date'], '%Y-%m-%d').date() if data.get('delivery_reqd_date') else None,
            order_qty=data.get('order_qty', 0),
            invoice_amount=data.get('invoice_amount', 0),
            cologic_charges=data.get('cologic_charges', 0),
            booking_date=datetime.strptime(data['order_date'], '%Y-%m-%d') if data.get('order_date') else datetime.now(),
            # Saved from an uploaded invoice → Uploaded (needs review + Accept); keyed in → Accepted
            status_id=statuses.UPLOADED if data.get('invoice_upload_id') else statuses.ACCEPTED,
            order_status=statuses.live_text('secondary', statuses.UPLOADED if data.get('invoice_upload_id') else statuses.ACCEPTED),
            trip_number=data.get('trip_number', ''),
            trip_assigned=data.get('trip_assigned'),
            invoice_id=data.get('invoice_id', ''),
            vehicle_id=data.get('vehicle_id', ''),
            origin_warehouse_id=data.get('origin_warehouse_id'),
            order_city_id=data.get('order_city_id')
        )
        
        db.session.add(new_order)
        
        # Create line items (Sub-list)
        created_details = []
        for line_number, item_data in enumerate(line_items, 1):
            # Validate line item data
            if not item_data.get('product_id') or not item_data.get('quantity'):
                raise ValueError(f"Product and quantity are required for line items")
            
            # Generate next order_detail_no
            last_detail = SecondaryOrderDetail.query.order_by(SecondaryOrderDetail.order_detail_no.desc()).first()
            next_detail_no = (last_detail.order_detail_no + 1) if last_detail else 1
            
            # Parse dates
            mfg_date = None
            exp_date = None
            if item_data.get('manufacturing_date'):
                try:
                    mfg_date = datetime.strptime(item_data['manufacturing_date'], '%Y-%m-%d').date()
                except ValueError:
                    pass  # Invalid date format, leave as None
            
            if item_data.get('expiry_date'):
                try:
                    exp_date = datetime.strptime(item_data['expiry_date'], '%Y-%m-%d').date()
                except ValueError:
                    pass  # Invalid date format, leave as None
            
            order_detail = SecondaryOrderDetail(
                order_detail_no=next_detail_no,
                order_no=next_order_no,
                product_id=item_data.get('product_id'),
                qty=item_data.get('quantity', 0),
                unit_price=item_data.get('unit_price', 0),
                batch_code=item_data.get('batch_code', ''),
                mfg_date=mfg_date,
                exp_date=exp_date,
                actual_qty=item_data.get('quantity', 0)  # Default actual_qty to ordered qty
            )
            
            db.session.add(order_detail)
            created_details.append(order_detail)

        # Keep the uploaded invoice (if the order was created from one) as the order's attachment
        if data.get('invoice_upload_id'):
            _attach_uploaded_invoice(next_order_no, data['invoice_upload_id'])

        # Order journal: "booked from <brand> to <store>" (as in the live system)
        journal_brand = Brand.query.get(new_order.order_brand) if new_order.order_brand else None
        journal_store = Store.query.get(new_order.store_id) if new_order.store_id else None
        order_journal.secondary_booked(
            next_order_no,
            journal_brand.brand_name if journal_brand else data.get('brand_name', ''),
            journal_store.store_name if journal_store else data.get('store_name', ''))

        # Commit all changes
        db.session.commit()

        # Prepare response with order and line items
        order_dict = new_order.to_dict(
            brand_name=data.get('brand_name', ''),
            store_name=data.get('store_name', '')
        )
        
        # Add line items to response
        order_dict['details'] = [detail.to_dict(
            product_name=item_data.get('product_name', f'Product {detail.product_id}')
        ) for detail, item_data in zip(created_details, line_items)]
        
        return jsonify({
            'isSuccess': True,
            'data': order_dict,
            'message': f'Secondary order created successfully with {len(created_details)} line items'
        }), 201
        
    except Exception as e:
        db.session.rollback()
        import traceback
        error_details = traceback.format_exc()
        print(f"Error creating secondary order: {str(e)}")
        print(f"Full traceback: {error_details}")
        print(f"Request data: {data}")
        
        return jsonify({
            'isSuccess': False,
            'message': f'Error creating secondary order: {str(e)}',
            'errors': {'general': [str(e)]},
            'debug': error_details
        }), 500

@orders_bp.route('/secondary-orders/<int:order_id>', methods=['GET'])
@jwt_required()
def get_secondary_order(order_id):
    """Get a specific secondary order with line items"""
    try:
        # Get order with relationships
        order = SecondaryOrder.query.get_or_404(order_id)
        
        # Get associated line items
        order_details = SecondaryOrderDetail.query.filter_by(order_no=order.order_no).all()
        
        # Get brand and store names for display
        brand_name = ''
        store_name = ''
        
        if order.order_brand:
            brand = Brand.query.get(order.order_brand)
            brand_name = brand.brand_name if brand else f'Brand {order.order_brand}'
            
        if order.store_id:
            store = Store.query.get(order.store_id)
            store_name = store.store_name if store else f'Store {order.store_id}'
        
        # Prepare response
        order_dict = order.to_dict(brand_name=brand_name, store_name=store_name)
        
        # Add line items with product names
        order_dict['details'] = []
        for detail in order_details:
            product_name = f'Product {detail.product_id}'
            if detail.product_id:
                product = Product.query.get(detail.product_id)
                product_name = product.product_name if product else product_name
            
            order_dict['details'].append(detail.to_dict(product_name=product_name))

        _attach_charges([order_dict])
        return jsonify({
            'isSuccess': True,
            'data': order_dict,
            'message': f'Secondary order retrieved successfully with {len(order_details)} line items'
        })
        
    except Exception as e:
        return jsonify({
            'isSuccess': False,
            'message': f'Error retrieving secondary order: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/secondary-orders/<int:order_id>', methods=['PUT'])
@jwt_required()
def update_secondary_order(order_id):
    """Update a secondary order"""
    try:
        order = SecondaryOrder.query.get_or_404(order_id)
        data = request.get_json()
        
        # Update fields
        for field in ['brand_name', 'store_name', 'city', 'locality', 'trip', 
                     'invoice_number', 'order_quantity', 'invoice_amount', 
                     'cologic_charges', 'driver', 'status', 'comments']:
            if field in data:
                setattr(order, field, data[field])
        
        if 'order_date' in data:
            order.order_date = datetime.strptime(data['order_date'], '%Y-%m-%d')
        
        order.updated_at = datetime.now(UTC)
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'data': order.to_dict(),
            'message': 'Secondary order updated successfully'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'isSuccess': False,
            'message': f'Error updating secondary order: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/secondary-orders/<int:order_id>', methods=['DELETE'])
@jwt_required()
def delete_secondary_order(order_id):
    """Delete a secondary order (with its line items and attachment links).
    Only orders that are not yet on a trip (status Accepted, no trip) can be deleted."""
    try:
        order = SecondaryOrder.query.get_or_404(order_id)

        if order.trip_assigned or statuses.current_secondary(order) > statuses.ACCEPTED:
            return jsonify({
                'isSuccess': False,
                'message': f'Only Uploaded or Accepted orders that are not on a trip can be deleted '
                           f'(this one is {statuses.label("secondary", statuses.current_secondary(order))}'
                           f'{", on trip " + str(order.trip_assigned) if order.trip_assigned else ""}).',
                'errors': {'general': ['Order already in progress']}
            }), 409

        file_ids = [r[0] for r in db.session.execute(
            text('SELECT attachmentid FROM inventory.secondaryattachmentmaps WHERE secondary_order_no = :o'),
            {'o': order.order_no}).fetchall()]
        db.session.execute(text('DELETE FROM inventory.secondaryattachmentmaps WHERE secondary_order_no = :o'),
                           {'o': order.order_no})
        # Remove the order's files unless another order still links to them
        if file_ids:
            db.session.execute(text('''
                DELETE FROM contents."ContentFiles" f
                WHERE f."ContentFileIID" = ANY(:ids)
                  AND NOT EXISTS (SELECT 1 FROM inventory.secondaryattachmentmaps m WHERE m.attachmentid = f."ContentFileIID")
                  AND NOT EXISTS (SELECT 1 FROM inventory.primaryattachmentmaps m WHERE m.attachmentid = f."ContentFileIID")
                  AND NOT EXISTS (SELECT 1 FROM inventory.warehouseattachmentmaps m WHERE m.attachmentid = f."ContentFileIID")'''),
                {'ids': file_ids})
        db.session.execute(text('DELETE FROM inventory.secondaryorderdetails WHERE order_no = :o'),
                           {'o': order.order_no})
        db.session.delete(order)
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Secondary order deleted successfully'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'isSuccess': False,
            'message': f'Error deleting secondary order: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/secondary-orders/<int:order_id>/details', methods=['GET'])
@jwt_required()
def get_secondary_order_details(order_id):
    """Get secondary order with complete SKU details for mobile app delivery confirmation"""
    try:
        # Get order with related data
        order_query = db.session.query(
            SecondaryOrder,
            Brand.brand_name,
            Store.store_name,
            Store.address,
            Store.store_locality,
            Store.latitude,
            Store.longitude
        ).outerjoin(
            Brand, SecondaryOrder.order_brand == Brand.brand_id
        ).outerjoin(
            Store, SecondaryOrder.store_id == Store.store_id
        ).filter(
            SecondaryOrder.order_no == order_id
        ).first()
        
        if not order_query:
            return jsonify({
                'isSuccess': False,
                'message': 'Order not found',
                'errors': {'general': ['Order not found']}
            }), 404
        
        order, brand_name, store_name, store_address, store_locality, store_lat, store_lng = order_query
        
        # Get order details (SKUs) with product names
        details_query = db.session.query(
            SecondaryOrderDetail,
            Product.product_name
        ).outerjoin(
            Product, SecondaryOrderDetail.product_id == Product.product_id
        ).filter(
            SecondaryOrderDetail.order_no == order_id
        ).all()
        
        # Build SKU list
        items = []
        for detail, product_name in details_query:
            items.append({
                'order_detail_no': detail.order_detail_no,
                'product_id': detail.product_id,
                'product_name': product_name or f'Product {detail.product_id}',
                'qty': detail.qty or 0,
                'actual_qty': detail.actual_qty if detail.actual_qty is not None else detail.qty,
                'unit_price': float(detail.unit_price) if detail.unit_price else 0.0,
                'batch_code': detail.batch_code or '',
                'mfg_date': detail.mfg_date.strftime('%Y-%m-%d') if detail.mfg_date else None,
                'exp_date': detail.exp_date.strftime('%Y-%m-%d') if detail.exp_date else None
            })
        
        # Build response
        response_data = {
            'order_no': order.order_no,
            'order_number': order.order_number,
            'order_status': order.order_status,
            'status_id': order.status_id,
            'booking_date': order.booking_date.isoformat() if order.booking_date else None,
            'delivery_reqd_date': order.delivery_reqd_date.strftime('%Y-%m-%d') if order.delivery_reqd_date else None,
            'brand_name': brand_name,
            'store_id': order.store_id,
            'store_name': store_name,
            'store_address': store_address,
            'store_locality': store_locality,
            'store_latitude': float(store_lat) if store_lat else None,
            'store_longitude': float(store_lng) if store_lng else None,
            'order_city': order.order_city,
            'order_locality': order.order_locality,
            'invoice_id': order.invoice_id,
            'invoice_amount': float(order.invoice_amount) if order.invoice_amount else 0.0,
            'trip_assigned': order.trip_assigned,
            'items': items,
            'total_items': len(items),
            'total_qty': sum(item['qty'] for item in items)
        }
        
        return jsonify({
            'isSuccess': True,
            'data': response_data,
            'message': 'Order details retrieved successfully'
        })
        
    except Exception as e:
        logger.error(f"Error getting order details: {e}")
        return jsonify({
            'isSuccess': False,
            'message': f'Error retrieving order details: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/secondary-orders/<int:order_id>/deliver', methods=['PATCH'])
@jwt_required()
def deliver_secondary_order(order_id):
    """Confirm delivery with actual quantities for each SKU (Mobile app delivery confirmation)"""
    try:
        current_user_id = get_jwt_identity()
        data = request.get_json()
        
        # Get the order
        order = SecondaryOrder.query.get_or_404(order_id)
        
        # Validate items array
        items = data.get('items', [])
        if not items:
            return jsonify({
                'isSuccess': False,
                'message': 'No items provided for delivery',
                'errors': {'general': ['Items array is required']}
            }), 400
        
        # Update actual quantities for each item
        updated_items = []
        for item_data in items:
            detail_no = item_data.get('order_detail_no')
            actual_qty = item_data.get('actual_qty')
            
            if detail_no is None or actual_qty is None:
                continue
            
            # Get the order detail
            detail = SecondaryOrderDetail.query.filter_by(
                order_detail_no=detail_no,
                order_no=order_id
            ).first()
            
            if detail:
                detail.actual_qty = actual_qty
                updated_items.append({
                    'order_detail_no': detail_no,
                    'product_id': detail.product_id,
                    'planned_qty': detail.qty,
                    'actual_qty': actual_qty
                })
        
        # Update order status and delivery time
        statuses.set_secondary(order, statuses.DELIVERED)
        statuses.sync_trip(db.session, order.trip_assigned)   # all delivered → trip Delivered
        order.delivered_time = datetime.now()

        # Order journal: "has been delivered to store <store>"
        journal_store = Store.query.get(order.store_id) if order.store_id else None
        order_journal.delivered(order.order_no, journal_store.store_name if journal_store else '')

        # Commit all changes
        db.session.commit()
        
        logger.info(f"Order {order_id} delivered by user {current_user_id}. Updated {len(updated_items)} items.")
        
        return jsonify({
            'isSuccess': True,
            'message': 'Order delivered successfully',
            'data': {
                'order_no': order.order_no,
                'order_number': order.order_number,
                'order_status': order.order_status,
                'status_id': order.status_id,
                'delivered_time': order.delivered_time.isoformat() if order.delivered_time else None,
                'updated_items': updated_items,
                'delivery_notes': data.get('notes', '')
            }
        })
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error delivering order {order_id}: {e}")
        return jsonify({
            'isSuccess': False,
            'message': f'Error confirming delivery: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/inventory', methods=['GET'])
@jwt_required()
def get_inventory():
    """Get inventory items"""
    try:
        # Get query parameters
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 25, type=int)
        search = request.args.get('search', '', type=str)
        city = request.args.get('city', '', type=str)
        
        # Build query
        query = Inventory.query
        
        # Apply filters
        if search:
            query = query.filter(
                db.or_(
                    Inventory.product_name.ilike(f'%{search}%'),
                    Inventory.brand_name.ilike(f'%{search}%'),
                    Inventory.store_name.ilike(f'%{search}%')
                )
            )
            
        if city and city != 'All':
            query = query.filter(Inventory.city == city)
        
        # Order by most recent first
        query = query.order_by(Inventory.updated_at.desc())
        
        # Paginate
        paginated_inventory = query.paginate(
            page=page, 
            per_page=per_page, 
            error_out=False
        )
        
        return jsonify({
            'isSuccess': True,
            'data': {
                'inventory': [item.to_dict() for item in paginated_inventory.items],
                'pagination': {
                    'page': page,
                    'pages': paginated_inventory.pages,
                    'per_page': per_page,
                    'total': paginated_inventory.total,
                    'has_next': paginated_inventory.has_next,
                    'has_prev': paginated_inventory.has_prev
                }
            },
            'message': 'Inventory retrieved successfully'
        })
        
    except Exception as e:
        return jsonify({
            'isSuccess': False,
            'message': f'Error retrieving inventory: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/cities', methods=['GET'])
@jwt_required()
def get_cities():
    """Get unique cities from orders and inventory"""
    try:
        # Get cities from secondary orders
        order_cities = db.session.query(SecondaryOrder.order_city).distinct().filter(
            SecondaryOrder.order_city.isnot(None), 
            SecondaryOrder.order_city != ''
        ).all()
        
        # Combine and deduplicate
        all_cities = set()
        for city_tuple in order_cities:
            if city_tuple[0] and city_tuple[0].strip():
                all_cities.add(city_tuple[0].strip())
        
        cities = sorted(list(all_cities))
        
        return jsonify({
            'isSuccess': True,
            'data': cities,
            'message': 'Cities retrieved successfully'
        })
        
    except Exception as e:
        return jsonify({
            'isSuccess': False,
            'message': f'Error retrieving cities: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/brands', methods=['GET'])
@jwt_required()
def get_brands():
    """Get unique active brands from orders and inventory"""
    try:
        # Get active brands from the brands table
        brand_records = db.session.query(Brand.brand_name).distinct().filter(
            Brand.brand_name.isnot(None),
            Brand.brand_name != '',
            Brand.active == True
        ).all()
        
        # Convert to list
        all_brands = []
        for brand_tuple in brand_records:
            if brand_tuple[0] and brand_tuple[0].strip():
                all_brands.append(brand_tuple[0].strip())
        
        brands = sorted(all_brands)
        
        return jsonify({
            'isSuccess': True,
            'data': brands,
            'message': 'Brands retrieved successfully'
        })
        
    except Exception as e:
        error_message = str(e)
        
        # Fail-fast for database connection issues
        if 'connection to server' in error_message.lower() or 'timeout' in error_message.lower():
            return jsonify({
                'isSuccess': False,
                'message': 'Database connection failed. Cannot retrieve brands.',
                'errors': {'database': ['Connection timeout to PostgreSQL server']},
                'errorType': 'DATABASE_CONNECTION',
                'userAction': 'Please check your internet connection and contact support if the issue persists.'
            }), 503
        
        # Generic database error
        return jsonify({
            'isSuccess': False,
            'message': f'Database error prevented brand retrieval: {error_message}',
            'errors': {'database': [error_message]},
            'errorType': 'DATABASE_ERROR'
        }), 500

# ============================================
# DROPDOWN ENDPOINTS
# ============================================

@orders_bp.route('/dropdown/brands', methods=['GET'])
@jwt_required()
def get_dropdown_brands():
    """Get all active brands from master brands table"""
    try:        
        # Query all active brands from the master brands table
        query = text("""
            SELECT brand_id, brand_name 
            FROM inventory.brands 
            WHERE active = true AND brand_name IS NOT NULL AND brand_name != ''
            ORDER BY brand_name ASC
        """)
        
        result = db.session.execute(query)
        brands = result.fetchall()
        
        # Convert to dropdown format
        dropdown_data = []
        for brand in brands:
            dropdown_data.append({
                'Key': str(brand.brand_id),
                'Value': brand.brand_name
            })
        
        return jsonify({
            'isSuccess': True,
            'data': dropdown_data,
            'message': 'Brands retrieved successfully'
        })
        
    except Exception as e:
        return jsonify({
            'isSuccess': False,
            'message': f'Error retrieving brands dropdown: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/dropdown/stores', methods=['GET'])
@jwt_required()
def get_dropdown_stores():
    """Get stores for dropdown selection, filtered by brand and/or city"""
    try:
        # Get filter parameters
        brand_id = request.args.get('brandId', type=int)
        city_id = request.args.get('cityId', type=int)
        detailed = request.args.get('detailed', 'false').lower() == 'true'
        
        # Build base query
        if detailed:
            # Return full store details for stores management
            query = db.session.query(Store).filter(
                Store.location_type_id == Store.STORE_TYPE,   # locations of other types are not stores
                Store.store_name.isnot(None),
                Store.store_name != ''
            )
        else:
            # Return minimal data for dropdown compatibility
            query = db.session.query(
                Store.store_id.label('Key'),
                Store.store_name.label('Value')
            ).filter(
                Store.location_type_id == Store.STORE_TYPE,
                Store.store_name.isnot(None),
                Store.store_name != ''
            )
        
        # Apply city filter if provided
        if city_id:
            query = query.filter(Store.city_id == city_id)
            
        # Apply brand filtering using brand_master text field
        if brand_id:
            # Get brand name first, then filter by brand_master text field
            brand = db.session.query(Brand.brand_name).filter(Brand.brand_id == brand_id).first()
            if brand and brand.brand_name:
                query = query.filter(Store.brand_master.ilike(f'%{brand.brand_name}%'))
            
        stores = query.order_by(Store.store_name).all()
        
        # Convert to appropriate format
        if detailed:
            # Return full store objects with all fields
            dropdown_data = []
            for store in stores:
                store_dict = {
                    'Key': str(store.store_id),
                    'Value': store.store_name or '',
                    'store_id': store.store_id,
                    'store_name': store.store_name,
                    'store_locality': store.store_locality,
                    'address': store.address,
                    'city_id': store.city_id,
                    'brand_master': store.brand_master,
                    'locality_1': store.locality_1,
                    'salesman_name': store.salesman_name,
                    'status': store.status,
                    'warehouse_master': store.warehouse_master,
                    'latitude': float(store.latitude) if store.latitude else None,
                    'longitude': float(store.longitude) if store.longitude else None
                }
                dropdown_data.append(store_dict)
        else:
            # Return simple dropdown format for backward compatibility
            dropdown_data = [{'Key': str(s.Key), 'Value': s.Value} for s in stores]
        
        return jsonify({
            'isSuccess': True,
            'data': dropdown_data,
            'message': 'Stores retrieved successfully'
        })
        
    except Exception as e:
        return jsonify({
            'isSuccess': False,
            'message': f'Error retrieving stores dropdown: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/dropdown/warehouses', methods=['GET'])
@jwt_required()
def get_dropdown_warehouses():
    """Get warehouses for dropdown selection, filtered by brand and/or city"""
    try:
        # Get filter parameters
        brand_id = request.args.get('brandId', type=int)
        city_id = request.args.get('cityId', type=int)
        
        # Return unique cities as warehouse options (adjust when actual warehouse schema is available)
        query = db.session.query(
            SecondaryOrder.order_city.label('Value')
        ).distinct().filter(
            SecondaryOrder.order_city.isnot(None),
            SecondaryOrder.order_city != ''
        )
        
        # Apply brand filter if provided
        if brand_id:
            query = query.filter(SecondaryOrder.order_brand == brand_id)
        
        cities = query.all()
        
        # Convert to dropdown format with generated keys
        dropdown_data = []
        for i, city in enumerate(cities, 1):
            if city.Value and city.Value.strip():
                dropdown_data.append({
                    'Key': str(i),
                    'Value': city.Value.strip()
                })
        
        # Sort by value
        dropdown_data.sort(key=lambda x: x['Value'])
        
        return jsonify({
            'isSuccess': True,
            'data': dropdown_data,
            'message': 'Warehouses retrieved successfully'
        })
        
    except Exception as e:
        return jsonify({
            'isSuccess': False,
            'message': f'Error retrieving warehouses dropdown: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/dropdown/cities', methods=['GET'])
@jwt_required()
def get_dropdown_cities():
    """Get all active cities from master cities table"""
    try:
        # Query all active cities from the master cities table
        query = text("""
            SELECT city_id, city_name 
            FROM inventory.cities 
            WHERE is_active = true 
            ORDER BY city_name ASC
        """)
        
        result = db.session.execute(query)
        cities = result.fetchall()
        
        # Convert to dropdown format
        dropdown_data = []
        for city in cities:
            dropdown_data.append({
                'Key': str(city.city_id),
                'Value': city.city_name
            })
        
        return jsonify({
            'isSuccess': True,
            'data': dropdown_data,
            'message': 'Cities retrieved successfully'
        })
        
    except Exception as e:
        return jsonify({
            'isSuccess': False,
            'message': f'Error retrieving cities dropdown: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/dropdown/products/search', methods=['GET'])
@jwt_required()
def product_sku_search():
    """Advanced product search with filtering and inventory checking"""
    try:
        # Get search and filter parameters
        lookup_name = request.args.get('lookupName', 'ProductSKU')
        search_text = request.args.get('searchText', '')
        brand_id = request.args.get('brandId', type=int)
        city_id = request.args.get('cityId', type=int)
        inventory_check = request.args.get('inventoryCheck', False, type=bool)
        data_size = request.args.get('dataSize', 20, type=int)
        
        # Build product search query using proper joins with active brands
        query = db.session.query(
            Product.product_id.label('ProductSKUMapIID'),
            Product.product_name.label('ProductSKU'),
            Product.sku_id.label('SKUCode'),
            Product.sku_name.label('SKUName')
        ).join(Brand, Product.brand_id == Brand.brand_id).filter(
            Brand.active == True
        ).distinct()
        
        # Join with inventory if inventory check is needed
        if inventory_check:
            query = query.join(Inventory, Product.product_id == Inventory.product_id)
            query = query.filter(Inventory.quantity_available > 0)
        
        # Apply search filter
        if search_text:
            query = query.filter(
                db.or_(
                    Product.product_name.ilike(f'%{search_text}%'),
                    Product.sku_id.ilike(f'%{search_text}%'),
                    Product.sku_name.ilike(f'%{search_text}%')
                )
            )
        
        # Apply brand filter
        if brand_id:
            query = query.filter(Product.brand_id == brand_id)
        
        # Apply city filter - would need warehouse/store mapping for proper city filtering
        # For now, skip city filtering on products directly
        
        # Limit results
        query = query.limit(data_size)
        
        products = query.all()
        
        # Convert to dropdown format
        product_data = []
        for product in products:
            product_data.append({
                'Key': str(product.ProductSKUMapIID),
                'Value': product.ProductSKU or product.SKUName,
                'ProductSKUMapIID': product.ProductSKUMapIID,
                'ProductSKU': product.ProductSKU,
                'SKUCode': product.SKUCode,
                'SKUName': product.SKUName
            })
        
        return jsonify({
            'isSuccess': True,
            'LookUpName': lookup_name,
            'Data': product_data,
            'message': 'Products retrieved successfully'
        })
        
    except Exception as e:
        error_message = str(e)
        
        # Check for database connection issues - FAIL FAST
        if 'connection to server' in error_message.lower() or 'timeout' in error_message.lower():
            return jsonify({
                'isSuccess': False,
                'message': 'Database connection failed. Cannot retrieve products without database access.',
                'errors': {'database': ['Connection timeout to PostgreSQL server', 'Check network connectivity and database server status']},
                'errorType': 'DATABASE_CONNECTION',
                'userAction': 'Please check your internet connection and contact support if the issue persists.'
            }), 503  # Service Unavailable
        
        # Check for authentication issues - FAIL FAST
        elif 'authentication' in error_message.lower():
            return jsonify({
                'isSuccess': False,
                'message': 'Database authentication failed. Cannot access product data.',
                'errors': {'database': ['Authentication credentials rejected by database server']},
                'errorType': 'DATABASE_AUTH',
                'userAction': 'Please contact support to verify database credentials.'
            }), 503
        
        # Generic database error - FAIL FAST
        else:
            return jsonify({
                'isSuccess': False,
                'message': f'Database error prevented product retrieval: {error_message}',
                'errors': {'database': [error_message]},
                'errorType': 'DATABASE_ERROR',
                'userAction': 'Please try again later or contact support if the issue persists.'
            }), 500

@orders_bp.route('/dropdown/products/<int:sku_id>/batches', methods=['GET'])
@jwt_required()
def get_product_batches(sku_id):
    """Get available batches for a specific product from inventory"""
    try:
        # Query actual inventory table for batches with available quantity
        batches_query = db.session.query(
            Inventory.batch_code,
            Inventory.mfg_date,
            Inventory.exp_date,
            Inventory.quantity_available,
            Inventory.warehouse_id
        ).filter(
            Inventory.product_id == sku_id,
            Inventory.quantity_available > 0,
            Inventory.batch_code.isnot(None),
            Inventory.batch_code != ''
        ).distinct(Inventory.batch_code).order_by(Inventory.batch_code).all()
        
        # Convert to dropdown format with rich batch information
        batch_data = []
        for i, batch in enumerate(batches_query, 1):
            if batch.batch_code and batch.batch_code.strip():
                batch_info = {
                    'Key': str(i),
                    'Value': batch.batch_code.strip(),
                    'BatchCode': batch.batch_code.strip(),
                    'MfgDate': batch.mfg_date.strftime('%Y-%m-%d') if batch.mfg_date else None,
                    'ExpDate': batch.exp_date.strftime('%Y-%m-%d') if batch.exp_date else None,
                    'QuantityAvailable': batch.quantity_available or 0,
                    'WarehouseId': batch.warehouse_id
                }
                batch_data.append(batch_info)
        
        # If no batches found, return empty array with informative message
        message = f'Found {len(batch_data)} available batches for product {sku_id}'
        if len(batch_data) == 0:
            message = f'No available batches found for product {sku_id}'
        
        return jsonify({
            'isSuccess': True,
            'data': batch_data,
            'message': message
        })
        
    except Exception as e:
        error_message = str(e)
        
        # Fail-fast for database connection issues
        if 'connection to server' in error_message.lower() or 'timeout' in error_message.lower():
            return jsonify({
                'isSuccess': False,
                'message': 'Database connection failed. Cannot retrieve batch information.',
                'errors': {'database': ['Connection timeout to PostgreSQL server']},
                'errorType': 'DATABASE_CONNECTION',
                'userAction': 'Please check your internet connection and contact support if the issue persists.'
            }), 503
        
        # Generic database error
        return jsonify({
            'isSuccess': False,
            'message': f'Database error prevented batch retrieval: {error_message}',
            'errors': {'database': [error_message]},
            'errorType': 'DATABASE_ERROR'
        }), 500


# ==================== TRIP PLANNING ENDPOINTS ====================

@orders_bp.route('/trip-planning/warehouses', methods=['GET'])
@jwt_required()
def get_planning_warehouses():
    """Cologic warehouses trips are planned from (the city is derived from the warehouse)."""
    return jsonify({'isSuccess': True, 'data': operating_warehouses.list_all()})


@orders_bp.route('/trip-planning/pending-orders', methods=['GET'])
@jwt_required()
def get_pending_orders_for_trip_planning():
    """Get pending secondary orders for trip planning (next day delivery)"""
    try:
        # Get query parameters
        city = request.args.get('city', '', type=str)
        warehouse_id = operating_warehouses.arg(request.args)   # plan per Cologic warehouse (city derived from it)
        planning_date = request.args.get('planning_date', '', type=str)
        planning_mode = request.args.get('mode', 'brand', type=str)  # 'brand' or 'invoice'

        print(f"🚚 Getting pending orders for trip planning: warehouse={warehouse_id} city='{city}', mode={planning_mode}")
        
        # Base query for ALL pending orders (no date filter)
        query = db.session.query(
            SecondaryOrder,
            Brand.brand_name,
            Store.store_name
        ).outerjoin(
            Brand, SecondaryOrder.order_brand == Brand.brand_id
        ).outerjoin(
            Store, SecondaryOrder.store_id == Store.store_id
        ).filter(
            # Include all orders except truly completed ones
            # Allow 'Accepted', 'Planned' (on a trip), and other statuses except completed/delivered
            SecondaryOrder.status_id.in_(statuses.PLANNABLE + statuses.ON_TRIP_OPEN)
        )
        
        if warehouse_id:
            query = query.filter(SecondaryOrder.origin_warehouse_id == warehouse_id)
        elif city and city != 'All':
            query = query.filter(SecondaryOrder.order_city == city)

        # Execute query
        results = query.all()

        if planning_mode == 'brand':
            # Group by brand and city, return aggregated data
            brand_groups = {}
            for order, brand_name, store_name in results:
                key = f"{order.order_brand}_{order.origin_warehouse_id}"   # brand + warehouse it ships from
                if key not in brand_groups:
                    brand_groups[key] = {
                        'group_key': key,
                        'brand_id': order.order_brand,
                        'brand_name': brand_name or 'Unknown Brand',
                        'city': order.order_city,
                        'warehouse_id': order.origin_warehouse_id,
                        'order_count': 0,
                        'total_quantity': 0,
                        'order_numbers': [],
                        'store_count': 0,
                        'stores': set()
                    }
                
                brand_groups[key]['order_count'] += 1
                brand_groups[key]['total_quantity'] += (order.order_qty or 0)
                brand_groups[key]['order_numbers'].append(order.order_number or f'ORD-{order.order_no}')
                brand_groups[key]['stores'].add(store_name or 'Unknown Store')
            
            # Charges (estimate until a vehicle is known), summed per brand group
            group_nos = {}
            for order, _b, _s in results:
                group_nos.setdefault(f"{order.order_brand}_{order.origin_warehouse_id}", []).append(order.order_no)
            try:
                charges = order_charges.charges_for([o.order_no for o, _b, _s in results])
            except Exception as e:
                db.session.rollback()
                print(f"⚠️ Could not price orders: {e}")
                charges = {}

            # Convert to list and calculate store counts
            pending_orders = []
            for group in brand_groups.values():
                cs = [charges[n] for n in group_nos.get(group['group_key'], []) if n in charges]
                group['charge'] = {
                    'amount': round(sum(c['amount'] or 0 for c in cs), 2),
                    'unpriced': sum(1 for c in cs if c['amount'] is None and not c['same_drop_as']),
                    'priced': bool(cs),
                } if cs else None
                group['store_count'] = len(group['stores'])
                group['stores'] = list(group['stores'])  # Convert set to list for JSON serialization
                pending_orders.append(group)
        else:
            # Invoice level - return individual orders
            pending_orders = []
            for order, brand_name, store_name in results:
                pending_orders.append({
                    'order_no': order.order_no,
                    'order_number': order.order_number or f'ORD-{order.order_no}',
                    'brand_id': order.order_brand,
                    'brand_name': brand_name or 'Unknown Brand',
                    'store_id': order.store_id,
                    'store_name': store_name or 'Unknown Store',
                    'city': order.order_city,
                    'warehouse_id': order.origin_warehouse_id,
                    'locality': order.order_locality,
                    'quantity': order.order_qty or 0,
                    'delivery_date': order.delivery_reqd_date.strftime('%Y-%m-%d') if order.delivery_reqd_date else '',
                    'invoice_id': order.invoice_id or '',
                    'invoice_amount': float(order.invoice_amount) if order.invoice_amount else 0.0,
                    'invoice_date': order.invoice_date.strftime('%Y-%m-%d') if order.invoice_date else ''
                })
            _attach_charges(pending_orders)
        
        return jsonify({
            'isSuccess': True,
            'data': pending_orders,
            'count': len(pending_orders),
            'planning_mode': planning_mode
        })
        
    except Exception as e:
        print(f"❌ Error getting pending orders for trip planning: {str(e)}")
        return jsonify({
            'isSuccess': False,
            'message': 'Failed to fetch pending orders for trip planning',
            'errors': {'general': [str(e)]}
        }), 500


@orders_bp.route('/trip-planning/available-vehicles', methods=['GET'])
@jwt_required()
def get_available_vehicles():
    """Get available vehicles for trip planning in a specific city"""
    try:
        city = request.args.get('city', '', type=str)
        warehouse_id = operating_warehouses.arg(request.args)
        planning_date = request.args.get('planning_date', '', type=str)

        print(f"🚛 Getting available vehicles for warehouse={warehouse_id} city='{city}'")

        # Vehicles working from the warehouse (vehicles.home_warehouse_id)
        vehicles_query = db.session.query(Vehicle)
        if warehouse_id:
            vehicles_query = vehicles_query.filter(Vehicle.home_warehouse_id == warehouse_id)
        elif city and city != 'All':
            vehicles_query = vehicles_query.filter(Vehicle.city == city)
        vehicles = vehicles_query.order_by(Vehicle.vehicleid).all()

        # A vehicle's trip on the planning date (default tomorrow), from this warehouse: the trip that
        # assign-trip adds orders to (same vehicle + same date)
        existing_trips = db.session.execute(text('''
            SELECT DISTINCT ON (t.trip_vehicle_id) t.trip_vehicle_id, t.trip_id, COUNT(s.order_no) AS orders_count
              FROM inventory.trips t
              LEFT JOIN inventory.secondaryorders s ON s.trip_assigned = t.trip_id
             WHERE (CAST(:wh AS INTEGER) IS NULL OR t.warehouse_id = :wh)
               AND t.trip_date::date = COALESCE(CAST(:d AS DATE), CURRENT_DATE + 1)
             GROUP BY t.trip_vehicle_id, t.trip_id
             ORDER BY t.trip_vehicle_id, t.trip_id DESC'''),
            {'wh': warehouse_id, 'd': planning_date or None}).fetchall()
        
        # Create lookup for trip info
        trip_lookup = {trip.trip_vehicle_id: {'trip_id': trip.trip_id, 'orders_count': trip.orders_count} 
                      for trip in existing_trips}
        
        try:
            totals = order_charges.trip_totals([t['trip_id'] for t in trip_lookup.values()])
        except Exception as e:
            db.session.rollback()
            print(f"⚠️ Could not price trips: {e}")
            totals = {}
        for t in trip_lookup.values():
            t['charge'] = totals.get(t['trip_id'])

        # Prepare vehicle data: name and truck (registration) from Admin › Vehicles; inactive vehicles left out
        from vehicles_api import vehicle_extras
        extras = vehicle_extras(planning_date or None)
        available_vehicles = []
        for vehicle in vehicles:
            x = extras.get(vehicle.vehicleid, {})
            if x.get('active') is False:
                continue
            trip_info = trip_lookup.get(vehicle.vehicleid)
            vehicle_data = vehicle.to_dict(trip_info)
            for k in ('vehicle_name', 'regn_no', 'size_name', 'temperature', 'vendor_name', 'brand_name', 'use_type'):
                vehicle_data[k] = x.get(k)
            vehicle_data['display_name'] = ' · '.join(v for v in (x.get('vehicle_name') or vehicle.vehicleid, x.get('regn_no')) if v)
            available_vehicles.append(vehicle_data)
        
        return jsonify({
            'isSuccess': True,
            'data': available_vehicles,
            'count': len(available_vehicles),
            'city': city,
            'warehouse_id': warehouse_id
        })
        
    except Exception as e:
        print(f"❌ Error getting available vehicles: {str(e)}")
        return jsonify({
            'isSuccess': False,
            'message': 'Failed to fetch available vehicles',
            'errors': {'general': [str(e)]}
        }), 500


@orders_bp.route('/trip-planning/assign-trip', methods=['POST'])
@jwt_required()
def assign_orders_to_trip():
    """Assign orders to a vehicle for trip planning"""
    try:
        data = request.get_json()
        print(f"📥 Raw request data: {data}")
        
        vehicle_id = data.get('vehicle_id')
        orders = data.get('orders', [])  # List of order numbers or brand groups
        planning_mode = data.get('mode', 'brand')
        planning_date = data.get('planning_date')
        city = data.get('city')
        warehouse = operating_warehouses.get(operating_warehouses.arg(data))

        print(f"📋 Parsed request: vehicle_id={vehicle_id}, orders={orders}, mode={planning_mode}, city={city}")
        
        if not vehicle_id or not orders:
            return jsonify({
                'isSuccess': False,
                'message': 'Vehicle ID and orders are required',
                'errors': {'validation': ['Missing required fields']}
            }), 400
        
        # Default to tomorrow if no date provided
        if not planning_date:
            tomorrow = (datetime.now() + timedelta(days=1))
        else:
            tomorrow = datetime.strptime(f"{planning_date} 08:00:00", '%Y-%m-%d %H:%M:%S')
        
        print(f"🎯 Assigning trip: vehicle={vehicle_id}, mode={planning_mode}, orders={len(orders)}, date={tomorrow}")
        
        # Check if vehicle exists
        vehicle = db.session.query(Vehicle).filter(Vehicle.vehicleid == vehicle_id).first()
        if not vehicle:
            return jsonify({
                'isSuccess': False,
                'message': 'Vehicle not found',
                'errors': {'vehicle': ['Invalid vehicle ID']}
            }), 404
        
        # One trip assignment at a time: trip ids are "highest + 1", so simultaneous requests
        # (e.g. committing several vehicles at once) must not pick the same id. Held until commit.
        db.session.execute(text("SELECT pg_advisory_xact_lock(74160502)"))
        
        # Check if vehicle already has a trip for this date
        existing_trip = db.session.query(Trip).filter(
            Trip.trip_vehicle_id == vehicle_id,
            func.date(Trip.trip_date) == tomorrow.date()
        ).first()
        
        if existing_trip:
            # Use existing trip
            trip = existing_trip
            print(f"📋 Using existing trip: {trip.trip_id}")
        else:
            # Generate next trip_id manually since table doesn't have auto-increment
            max_trip_id = db.session.query(db.func.max(Trip.trip_id)).scalar() or 0
            next_trip_id = max_trip_id + 1
            
            # Create new trip: from the planning warehouse (else the vehicle's home); city text = that warehouse's city
            if not warehouse and vehicle.home_warehouse_id:
                warehouse = operating_warehouses.get(vehicle.home_warehouse_id)
            trip = Trip(
                trip_id=next_trip_id,
                trip_date=tomorrow,
                warehouse_id=warehouse['warehouse_id'] if warehouse else None,
                trip_city=(warehouse or {}).get('city_name') or city or vehicle.city,
                trip_type='Secondary Order Delivery',
                trip_vehicle_id=vehicle_id,
                assigned_driver=None,  # Driver will be assigned later
                status_id=statuses.PLANNED
            )
            db.session.add(trip)
            db.session.flush()  # Flush to ensure trip is persisted
            print(f"✨ Created new trip: {trip.trip_id}")
        
        # Get orders to assign based on mode
        if planning_mode == 'brand':
            # orders contains brand group keys like "brand_id_city"
            order_updates = []
            print(f"🔍 Processing brand mode assignment. Orders received: {orders}")
            for group_key in orders:
                try:
                    print(f"📋 Processing group_key: '{group_key}'")
                    brand_id, group_place = group_key.split('_', 1)
                    brand_id = int(brand_id)
                    print(f"🎯 Parsed: brand_id={brand_id}, group='{group_place}'")

                    # All pending orders of this brand shipping from this warehouse (key "brand_warehouse";
                    # an older "brand_city" key still works)
                    place_filter = (SecondaryOrder.origin_warehouse_id == int(group_place)) if group_place.isdigit() \
                        else (SecondaryOrder.order_city == group_place)
                    brand_orders = db.session.query(SecondaryOrder).filter(
                        SecondaryOrder.order_brand == brand_id,
                        place_filter,
                        SecondaryOrder.trip_assigned.is_(None),  # Only check if not already assigned
                        SecondaryOrder.status_id.in_(statuses.PLANNABLE)  # Accepted only (Uploaded needs Accept first)
                    ).all()
                    
                    print(f"🔎 Found {len(brand_orders)} orders for brand {brand_id} in {group_city}")
                    for order in brand_orders:
                        print(f"📦 Assigning order {order.order_no} to trip {trip.trip_id}")
                        order.trip_assigned = trip.trip_id
                        statuses.set_secondary(order, statuses.PLANNED)
                        order_updates.append(order.order_no)
                        
                except ValueError as e:
                    print(f"⚠️  Invalid group key format: {group_key}, error: {e}")
                    continue
        else:
            # Invoice level - orders contains individual order numbers
            order_updates = []
            for order_no in orders:
                order = db.session.query(SecondaryOrder).filter(
                    SecondaryOrder.order_no == order_no,
                    # Accepted, or reassigned from another trip before delivery
                    SecondaryOrder.status_id.in_(statuses.PLANNABLE + statuses.ON_TRIP_OPEN)
                ).first()
                
                if order:
                    order.trip_assigned = trip.trip_id
                    statuses.set_secondary(order, statuses.PLANNED)
                    order_updates.append(order.order_no)
        
        # Order journal: "has been assigned a trip. Trip no X scheduled for dd/mm/yyyy."
        for journal_order_no in order_updates:
            order_journal.trip_assigned(journal_order_no, trip.trip_id, trip.trip_date)
        
        # Commit all changes
        db.session.commit()
        
        print(f"✅ Successfully assigned {len(order_updates)} orders to trip {trip.trip_id}")
        
        # Generate warehouse order automatically for the trip
        warehouse_result = None
        warehouse_warnings = []
        
        try:
            from warehouse_orders import generate_warehouse_order_from_trip
            from loadout_api import LoadoutService
            
            # Get origin warehouse ID from the loadout warehouses endpoint logic
            # This uses the actual physical warehouse for the city
            origin_wh_id = None
            try:
                warehouses = LoadoutService.get_warehouses_by_city(city or vehicle.city)
                if warehouses:
                    # Use the first available warehouse for this city
                    origin_wh_id = warehouses[0]['warehouse_id']
                    print(f"🏭 Found origin warehouse: {warehouses[0]['warehouse_name']} (ID: {origin_wh_id}) for city: {city or vehicle.city}")
                else:
                    print(f"⚠️  No warehouses found for city: {city or vehicle.city}")
            except Exception as wh_error:
                print(f"⚠️  Error fetching warehouses for city {city or vehicle.city}: {wh_error}")
            
            # Fallback to default warehouse if no city-specific warehouse found
            if not origin_wh_id:
                origin_wh_id = 1  # Default warehouse
                print(f"🏭 Using default warehouse (ID: 1) as fallback")
            
            # Destination warehouse ID = vehicle's associated warehouse ID (current logic)
            destination_wh_id = vehicle.warehouse_id if vehicle.warehouse_id else vehicle.vehicleiid
            
            # Validate warehouse IDs
            if not origin_wh_id or not destination_wh_id:
                error_msg = f"Missing warehouse IDs (origin={origin_wh_id}, destination={destination_wh_id})"
                print(f"⚠️  Skipping warehouse order generation: {error_msg}")
                warehouse_warnings.append(f"Warehouse order not created: {error_msg}")
                warehouse_result = {
                    'success': False,
                    'error': error_msg,
                    'skipped': True
                }
            else:
                print(f"🏭 Generating warehouse order:")
                print(f"   📍 Origin (Physical Warehouse): ID {origin_wh_id} in {city or vehicle.city}")
                print(f"   🚛 Destination (Vehicle Warehouse): ID {destination_wh_id} for vehicle '{vehicle_id}'")
                
                warehouse_result = generate_warehouse_order_from_trip(
                    trip_id=trip.trip_id,
                    origin_wh_id=origin_wh_id,
                    destination_wh_id=destination_wh_id,
                    movement_reference=f"TRIP-{trip.trip_id}-{tomorrow.strftime('%Y%m%d')}"
                )
                
                if warehouse_result['success']:
                    print(f"✅ Generated warehouse order {warehouse_result['warehouse_order_id']} for trip {trip.trip_id}")
                else:
                    error_msg = warehouse_result.get('error', 'Unknown error')
                    print(f"⚠️  Warning: Failed to generate warehouse order: {error_msg}")
                    warehouse_warnings.append(f"Warehouse order creation failed: {error_msg}")
                
        except Exception as wh_error:
            error_msg = str(wh_error)
            print(f"⚠️  Warning: Error generating warehouse order: {error_msg}")
            warehouse_warnings.append(f"Warehouse order creation error: {error_msg}")
            warehouse_result = {
                'success': False,
                'error': error_msg
            }

        # AUTOMATICALLY CONFIRM TRIP WITH ROUTE OPTIMIZATION
        print(f"🎯 Auto-confirming trip {trip.trip_id} with route optimization...")
        route_optimization_result = None
        route_warnings = []
        
        try:
            from flask_jwt_extended import get_jwt_identity
            current_user_id = get_jwt_identity()
            
            # Get all orders currently assigned to this trip
            orders_query = db.session.query(
                SecondaryOrder,
                Store.store_name,
                Store.latitude,
                Store.longitude,
                Store.address
            ).join(
                Store, SecondaryOrder.store_id == Store.store_id
            ).filter(
                SecondaryOrder.trip_assigned == trip.trip_id
            ).order_by(SecondaryOrder.order_no)
            
            orders_data = orders_query.all()
            
            if orders_data:
                # Get warehouse coordinates for starting point
                warehouse_lat = None
                warehouse_lng = None
                
                # Get unique origin warehouses from orders
                trip_orders = [order for order, _, _, _, _ in orders_data]
                origin_warehouses = list(set([
                    order.origin_warehouse_id for order in trip_orders 
                    if order.origin_warehouse_id is not None
                ]))
                
                if origin_warehouses:
                    # Use the most common warehouse
                    primary_warehouse_id = max(origin_warehouses, 
                        key=lambda wh_id: sum(1 for order in trip_orders if order.origin_warehouse_id == wh_id))
                    
                    warehouse = db.session.query(Warehouse).filter(
                        Warehouse.warehouse_id == primary_warehouse_id
                    ).first()
                    
                    if warehouse and warehouse.latitude and warehouse.longitude:
                        warehouse_lat = float(warehouse.latitude)
                        warehouse_lng = float(warehouse.longitude)
                        print(f"✅ Using warehouse coordinates: {warehouse.warehouse_name} ({warehouse_lat}, {warehouse_lng})")

                # Group orders by store for route optimization
                outlets_dict = {}
                for order, store_name, lat, lng, address in orders_data:
                    store_id = order.store_id
                    
                    if store_id not in outlets_dict:
                        outlets_dict[store_id] = {
                            'store_id': store_id,
                            'store_name': store_name or f'Store {store_id}',
                            'latitude': float(lat) if lat else None,
                            'longitude': float(lng) if lng else None,
                            'address': address or '',
                            'orders': []
                        }
                    
                    outlets_dict[store_id]['orders'].append({
                        'order_no': order.order_no,
                        'invoice_id': order.invoice_id or f'INV-{order.order_no}'
                    })

                # Convert to list for route optimization
                outlets = list(outlets_dict.values())
                
                # Separate outlets with and without coordinates
                valid_outlets = [outlet for outlet in outlets if outlet['latitude'] and outlet['longitude']]
                invalid_outlets = [outlet for outlet in outlets if not outlet['latitude'] or not outlet['longitude']]
                
                # Create trip assignments
                assignments_created = []
                
                # First, handle outlets WITH coordinates (route optimization)
                if valid_outlets:
                    # Run route optimization (reuse existing TSP logic)
                    if warehouse_lat and warehouse_lng:
                        optimized_outlets = solve_trip_tsp(valid_outlets, warehouse_lat, warehouse_lng)
                    else:
                        # Fallback: use outlet centroid as starting point
                        center_lat = sum(outlet['latitude'] for outlet in valid_outlets) / len(valid_outlets)
                        center_lng = sum(outlet['longitude'] for outlet in valid_outlets) / len(valid_outlets)
                        optimized_outlets = solve_trip_tsp(valid_outlets, center_lat, center_lng)
                    
                    print(f"🗺️ Optimized route for {len(optimized_outlets)} outlets with coordinates")
                    
                    # Create assignments for optimized outlets (sequence 1, 2, 3, ...)
                    for sequence, outlet in enumerate(optimized_outlets, start=1):
                        store_id = outlet['store_id']
                        
                        # Create assignment for each order/invoice at this store
                        for order_data in outlet['orders']:
                            assignment = TripAssignment(
                                trip_id=trip.trip_id,
                                store_id=store_id,
                                invoice_id=order_data['invoice_id'],
                                delivery_sequence=sequence,
                                assignment_status='assigned',
                                assigned_by=_user_numeric_id(current_user_id),
                                assigned_date=datetime.utcnow(),
                                last_updated=datetime.utcnow()
                            )
                            
                            db.session.add(assignment)
                            assignments_created.append({
                                'store_id': store_id,
                                'store_name': outlet['store_name'],
                                'invoice_id': order_data['invoice_id'],
                                'delivery_sequence': sequence
                            })

                # Second, handle outlets WITHOUT coordinates (sequence = 0)
                if invalid_outlets:
                    print(f"⚠️ Adding {len(invalid_outlets)} outlets without coordinates (sequence = 0)")
                    
                    for outlet in invalid_outlets:
                        store_id = outlet['store_id']
                        
                        # Create assignment for each order/invoice at this store with sequence = 0
                        for order_data in outlet['orders']:
                            assignment = TripAssignment(
                                trip_id=trip.trip_id,
                                store_id=store_id,
                                invoice_id=order_data['invoice_id'],
                                delivery_sequence=0,  # Sequence 0 indicates unknown/manual planning required
                                assignment_status='assigned',
                                assigned_by=_user_numeric_id(current_user_id),
                                assigned_date=datetime.utcnow(),
                                last_updated=datetime.utcnow()
                            )
                            
                            db.session.add(assignment)
                            assignments_created.append({
                                'store_id': store_id,
                                'store_name': outlet['store_name'],
                                'invoice_id': order_data['invoice_id'],
                                'delivery_sequence': 0
                            })
                    
                    route_warnings.append(f"{len(invalid_outlets)} stores without coordinates assigned with sequence = 0 (manual planning required)")
                    
                    # Commit all assignments
                    db.session.commit()
                    
                    print(f"✅ Auto-created {len(assignments_created)} trip assignments for trip {trip.trip_id}")
                    if invalid_outlets:
                        print(f"   📍 {len([a for a in assignments_created if a['delivery_sequence'] > 0])} with optimized sequence")
                        print(f"   ⚠️  {len([a for a in assignments_created if a['delivery_sequence'] == 0])} without coordinates (sequence = 0)")
                    
                    route_optimization_result = {
                        'success': True,
                        'assignments_created': len(assignments_created),
                        'optimized_sequence': assignments_created,
                        'outlets_with_coordinates': len(valid_outlets),
                        'outlets_without_coordinates': len(invalid_outlets),
                        'warehouse_coordinates': {
                            'latitude': warehouse_lat,
                            'longitude': warehouse_lng
                        } if warehouse_lat and warehouse_lng else None
                    }
                else:
                    # No outlets with coordinates, but may have outlets without coordinates
                    if invalid_outlets:
                        # Still create assignments for stores without coordinates
                        for outlet in invalid_outlets:
                            store_id = outlet['store_id']
                            
                            for order_data in outlet['orders']:
                                assignment = TripAssignment(
                                    trip_id=trip.trip_id,
                                    store_id=store_id,
                                    invoice_id=order_data['invoice_id'],
                                    delivery_sequence=0,
                                    assignment_status='assigned',
                                    assigned_by=_user_numeric_id(current_user_id),
                                    assigned_date=datetime.utcnow(),
                                    last_updated=datetime.utcnow()
                                )
                                
                                db.session.add(assignment)
                                assignments_created.append({
                                    'store_id': store_id,
                                    'store_name': outlet['store_name'],
                                    'invoice_id': order_data['invoice_id'],
                                    'delivery_sequence': 0
                                })
                        
                        db.session.commit()
                        print(f"✅ Created {len(assignments_created)} trip assignments (all without coordinates, sequence = 0)")
                        
                        route_optimization_result = {
                            'success': True,
                            'assignments_created': len(assignments_created),
                            'optimized_sequence': assignments_created,
                            'outlets_with_coordinates': 0,
                            'outlets_without_coordinates': len(invalid_outlets),
                            'warehouse_coordinates': None
                        }
                        
                        route_warnings.append("All outlets lack coordinates - route optimization not possible, assigned with sequence = 0")
                    else:
                        route_warnings.append("No outlets with valid coordinates for route optimization")
            else:
                route_warnings.append("No orders found for route optimization")
                
        except Exception as route_error:
            print(f"⚠️  Warning: Error during auto route optimization: {route_error}")
            route_warnings.append(f"Route optimization error: {str(route_error)}")
            route_optimization_result = {
                'success': False,
                'error': str(route_error)
            }
        
        # Prepare response message
        base_message = f'Successfully assigned {len(order_updates)} orders to trip {trip.trip_id}'
        
        messages = []
        if warehouse_warnings:
            messages.extend(warehouse_warnings)
        if route_warnings:
            messages.extend(route_warnings)
        elif route_optimization_result and route_optimization_result.get('success'):
            messages.append(f"Route optimized with {route_optimization_result['assignments_created']} assignments")
        
        if messages:
            response_message = f'{base_message}. {"; ".join(messages)}'
        else:
            response_message = f'{base_message} and confirmed with optimized route'
        
        return jsonify({
            'isSuccess': True,
            'message': response_message,
            'data': {
                'trip_id': trip.trip_id,
                'vehicle_id': vehicle_id,
                'orders_assigned': order_updates,
                'assignment_count': len(order_updates),
                'warehouse_order': warehouse_result if warehouse_result and warehouse_result.get('success') else None,
                'warehouse_warnings': warehouse_warnings if warehouse_warnings else None,
                'route_optimization': route_optimization_result,
                'auto_confirmed': route_optimization_result and route_optimization_result.get('success', False)
            }
        })
        
    except Exception as e:
        db.session.rollback()
        print(f"❌ Error assigning trip: {str(e)}")
        return jsonify({
            'isSuccess': False,
            'message': 'Failed to assign orders to trip',
            'errors': {'general': [str(e)]}
        }), 500


@orders_bp.route('/trip-planning/unassign-trip', methods=['POST'])
@jwt_required()
def unassign_orders_from_trip():
    """Remove orders from a trip assignment"""
    try:
        data = request.get_json()
        
        trip_id = data.get('trip_id')
        orders = data.get('orders', [])  # Optional: specific orders to unassign
        
        if not trip_id:
            return jsonify({
                'isSuccess': False,
                'message': 'Trip ID is required',
                'errors': {'validation': ['Missing trip_id']}
            }), 400
        
        print(f"🔄 Unassigning orders from trip {trip_id}")
        
        # Find orders to unassign
        query = db.session.query(SecondaryOrder).filter(
            SecondaryOrder.trip_assigned == trip_id
        )
        
        if orders:
            # Unassign specific orders
            query = query.filter(SecondaryOrder.order_no.in_(orders))
        
        orders_to_unassign = query.all()
        
        # Update orders
        for order in orders_to_unassign:
            # Drop the order's stop from the trip's route plan (rows are keyed by invoice number)
            db.session.execute(text('''
                DELETE FROM inventory.trip_assignments
                WHERE trip_id = :t AND invoice_id = ANY(:inv)'''),
                {'t': trip_id, 'inv': [x for x in (order.invoice_id, f'INV-{order.order_no}') if x]})
            order.trip_assigned = None
            statuses.set_secondary(order, statuses.ACCEPTED)  # back to Accepted (booked, no trip), as on live
            order_journal.trip_removed(order.order_no, trip_id)
        
        # If no more orders assigned to this trip, optionally delete the trip
        remaining_orders = db.session.query(SecondaryOrder).filter(
            SecondaryOrder.trip_assigned == trip_id
        ).count()
        
        # Commit the order changes first
        db.session.commit()
        
        # Handle warehouse orders BEFORE deleting trip to avoid foreign key constraint
        warehouse_result = None
        warehouse_warnings = []
        
        try:
            from warehouse_orders import update_warehouse_orders_for_trip_changes, delete_warehouse_orders_for_trip
            
            if remaining_orders == 0:
                # Delete all warehouse orders for this trip since no orders remain  
                print(f"🧹 Cleaning up warehouse orders for empty trip {trip_id}")
                warehouse_result = delete_warehouse_orders_for_trip(trip_id)
                if warehouse_result['success']:
                    print(f"✅ Deleted {warehouse_result['deleted_count']} warehouse orders for empty trip {trip_id}")
                else:
                    error_msg = warehouse_result.get('error', 'Unknown error')
                    print(f"⚠️  Warning: Failed to delete warehouse orders: {error_msg}")
                    warehouse_warnings.append(f"Failed to delete warehouse orders: {error_msg}")
                    
                # Now safe to delete the empty trip (its route plan rows go first: they reference it)
                trip = db.session.query(Trip).filter(Trip.trip_id == trip_id).first()
                if trip:
                    db.session.execute(text('DELETE FROM inventory.trip_assignments WHERE trip_id = :t'), {'t': trip_id})
                    db.session.delete(trip)
                    db.session.commit()
                    print(f"�️  Deleted empty trip {trip_id}")
            else:
                # Update warehouse orders to reflect remaining products
                warehouse_result = update_warehouse_orders_for_trip_changes(trip_id)
                if warehouse_result['success']:
                    print(f"✅ Updated {len(warehouse_result['updated_orders'])} warehouse orders for trip {trip_id}")
                else:
                    error_msg = warehouse_result.get('error', 'Unknown error')
                    print(f"⚠️  Warning: Failed to update warehouse orders: {error_msg}")
                    warehouse_warnings.append(f"Failed to update warehouse orders: {error_msg}")
                    
        except Exception as wh_error:
            error_msg = str(wh_error)
            print(f"⚠️  Warning: Error handling warehouse orders: {error_msg}")
            warehouse_warnings.append(f"Warehouse order handling error: {error_msg}")
        
        db.session.commit()
        
        # Handle warehouse order updates
        warehouse_result = None
        warehouse_warnings = []
        
        try:
            from warehouse_orders import update_warehouse_orders_for_trip_changes, delete_warehouse_orders_for_trip
            
            if remaining_orders == 0:
                # Delete all warehouse orders for this trip since no orders remain
                warehouse_result = delete_warehouse_orders_for_trip(trip_id)
                if warehouse_result['success']:
                    print(f"✅ Deleted {warehouse_result['deleted_count']} warehouse orders for empty trip {trip_id}")
                else:
                    error_msg = warehouse_result.get('error', 'Unknown error')
                    print(f"⚠️  Warning: Failed to delete warehouse orders: {error_msg}")
                    warehouse_warnings.append(f"Failed to delete warehouse orders: {error_msg}")
            else:
                # Update warehouse orders to reflect remaining products
                warehouse_result = update_warehouse_orders_for_trip_changes(trip_id)
                if warehouse_result['success']:
                    print(f"✅ Updated {len(warehouse_result['updated_orders'])} warehouse orders for trip {trip_id}")
                else:
                    error_msg = warehouse_result.get('error', 'Unknown error')
                    print(f"⚠️  Warning: Failed to update warehouse orders: {error_msg}")
                    warehouse_warnings.append(f"Failed to update warehouse orders: {error_msg}")
                    
        except Exception as wh_error:
            error_msg = str(wh_error)
            print(f"⚠️  Warning: Error handling warehouse orders: {error_msg}")
            warehouse_warnings.append(f"Warehouse order handling error: {error_msg}")
        
        # Prepare response message
        base_message = f'Successfully unassigned {len(orders_to_unassign)} orders from trip'
        if warehouse_warnings:
            response_message = f'{base_message}. Note: {"; ".join(warehouse_warnings)}'
        else:
            response_message = base_message
        
        return jsonify({
            'isSuccess': True,
            'message': response_message,
            'data': {
                'trip_id': trip_id,
                'orders_unassigned': [o.order_no for o in orders_to_unassign],
                'trip_deleted': remaining_orders == 0,
                'warehouse_order_result': warehouse_result if warehouse_result and warehouse_result.get('success') else None,
                'warehouse_warnings': warehouse_warnings if warehouse_warnings else None
            }
        })
        
    except Exception as e:
        db.session.rollback()
        print(f"❌ Error unassigning trip: {str(e)}")
        return jsonify({
            'isSuccess': False,
            'message': 'Failed to unassign orders from trip',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/stores', methods=['GET'])
@jwt_required()
def get_all_stores():
    """Get all stores with full details for management"""
    try:
        # Get query parameters for filtering
        status = request.args.get('status', '', type=str)
        brand_master = request.args.get('brand_master', '', type=str)
        warehouse_master = request.args.get('warehouse_master', '', type=str)
        salesman_name = request.args.get('salesman_name', '', type=str)
        search = request.args.get('search', '', type=str)
        
        # Build query (stores only; warehouses / addresses are other location types)
        query = db.session.query(Store).filter(Store.location_type_id == Store.STORE_TYPE)
        
        # Apply filters
        if status:
            query = query.filter(Store.status == status)
        if brand_master:
            query = query.filter(Store.brand_master.ilike(f'%{brand_master}%'))
        if warehouse_master:
            query = query.filter(Store.warehouse_master.ilike(f'%{warehouse_master}%'))
        if salesman_name:
            query = query.filter(Store.salesman_name.ilike(f'%{salesman_name}%'))
        if search:
            query = query.filter(
                db.or_(
                    Store.store_name.ilike(f'%{search}%'),
                    Store.address.ilike(f'%{search}%'),
                    Store.store_locality.ilike(f'%{search}%')
                )
            )
        
        stores = query.order_by(Store.store_name).all()
        
        # Convert to detailed format
        stores_data = []
        for store in stores:
            store_dict = {
                'store_id': store.store_id,
                'store_name': store.store_name or '',
                'store_locality': store.store_locality or '',
                'address': store.address or '',
                'city_id': store.city_id,
                'brand_master': store.brand_master or '',
                'locality_1': store.locality_1 or '',
                'salesman_name': store.salesman_name or '',
                'status': store.status or 'active',
                'warehouse_master': store.warehouse_master or '',
                'latitude': float(store.latitude) if store.latitude else None,
                'longitude': float(store.longitude) if store.longitude else None
            }
            stores_data.append(store_dict)
        
        return jsonify({
            'isSuccess': True,
            'data': stores_data,
            'message': 'Stores retrieved successfully'
        })
        
    except Exception as e:
        return jsonify({
            'isSuccess': False,
            'message': f'Error retrieving stores: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/stores', methods=['POST'])
@jwt_required()
def create_store():
    """Create a new store"""
    try:
        data = request.get_json()
        
        if not data or not data.get('store_name') or not data.get('address'):
            return jsonify({
                'isSuccess': False,
                'message': 'Store name and address are required',
                'errors': {'validation': ['Store name and address are required']}
            }), 400
        
        # Create new store
        new_store = Store(
            store_name=data.get('store_name'),
            store_locality=data.get('store_locality', ''),
            address=data.get('address'),
            city_id=data.get('city_id', 0),
            brand_master=data.get('brand_master', ''),
            locality_1=data.get('locality_1', ''),
            salesman_name=data.get('salesman_name', ''),
            status=data.get('status', 'active'),
            warehouse_master=data.get('warehouse_master', ''),
            latitude=data.get('latitude'),
            longitude=data.get('longitude'),
            google_place_id=data.get('google_place_id')
        )
        
        db.session.add(new_store)
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Store created successfully',
            'data': {'store_id': new_store.store_id}
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'isSuccess': False,
            'message': f'Error creating store: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/stores/<int:store_id>', methods=['PUT'])
@jwt_required()
def update_store(store_id):
    """Update an existing store"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'isSuccess': False,
                'message': 'No data provided',
                'errors': {'validation': ['No data provided']}
            }), 400
        
        # Find store
        store = Store.query.filter_by(store_id=store_id).first()
        if not store:
            return jsonify({
                'isSuccess': False,
                'message': 'Store not found',
                'errors': {'general': ['Store not found']}
            }), 404
        
        # Update store fields
        if 'store_name' in data:
            store.store_name = data['store_name']
        if 'store_locality' in data:
            store.store_locality = data['store_locality']
        if 'address' in data:
            store.address = data['address']
        if 'city_id' in data:
            store.city_id = data['city_id']
        if 'brand_master' in data:
            store.brand_master = data['brand_master']
        if 'locality_1' in data:
            store.locality_1 = data['locality_1']
        if 'salesman_name' in data:
            store.salesman_name = data['salesman_name']
        if 'status' in data:
            store.status = data['status']
        if 'warehouse_master' in data:
            store.warehouse_master = data['warehouse_master']
        if 'latitude' in data:
            store.latitude = data['latitude']
        if 'longitude' in data:
            store.longitude = data['longitude']
        if 'google_place_id' in data:
            store.google_place_id = data['google_place_id']
        
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Store updated successfully'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'isSuccess': False,
            'message': f'Error updating store: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/stores/<int:store_id>', methods=['DELETE'])
@jwt_required()
def delete_store(store_id):
    """Delete a store"""
    try:
        # Find store
        store = Store.query.filter_by(store_id=store_id).first()
        if not store:
            return jsonify({
                'isSuccess': False,
                'message': 'Store not found',
                'errors': {'general': ['Store not found']}
            }), 404
        
        db.session.delete(store)
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Store deleted successfully'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'isSuccess': False,
            'message': f'Error deleting store: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/geocode', methods=['POST'])
@jwt_required()
def geocode_address():
    """Geocode an address using Google Maps API"""
    try:
        import requests
        import os
        
        data = request.get_json()
        address = data.get('address') if data else None
        
        if not address:
            return jsonify({
                'isSuccess': False,
                'message': 'Address is required',
                'errors': {'validation': ['Address is required']}
            }), 400
        
        # Get Google Maps API key from environment
        api_key = os.getenv('GOOGLE_MAPS_API_KEY')
        if not api_key:
            return jsonify({
                'isSuccess': False,
                'message': 'Google Maps API key not configured',
                'errors': {'general': ['Google Maps API key not configured']}
            }), 500
        
        # Call Google Maps Geocoding API
        url = "https://maps.googleapis.com/maps/api/geocode/json"
        params = {
            'address': address,
            'key': api_key
        }
        
        response = requests.get(url, params=params)
        response.raise_for_status()
        
        data = response.json()
        
        if data['status'] == 'OK' and data['results']:
            result = data['results'][0]
            location = result['geometry']['location']
            
            geocode_result = {
                'lat': location['lat'],
                'lng': location['lng'],
                'formatted_address': result['formatted_address'],
                'place_id': result['place_id'],
                'types': result['types']
            }
            
            return jsonify({
                'isSuccess': True,
                'data': geocode_result,
                'message': 'Address geocoded successfully'
            })
        else:
            return jsonify({
                'isSuccess': False,
                'message': f'Geocoding failed: {data.get("status", "Unknown error")}',
                'errors': {'geocoding': [f'Geocoding failed: {data.get("status", "Unknown error")}']}
            }), 400
            
    except Exception as e:
        return jsonify({
            'isSuccess': False,
            'message': f'Error geocoding address: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/stores/bulk-geocode', methods=['POST'])
@jwt_required()
def bulk_geocode_stores():
    """Trigger bulk geocoding for all stores with missing coordinates"""
    try:
        print("🚀 Starting bulk geocoding endpoint...")
        import subprocess
        import threading
        from datetime import datetime
        
        # Check if a bulk geocoding is already running
        script_path = os.path.join(os.path.dirname(__file__), 'bulk_geocode_stores.py')
        print(f"📄 Script path: {script_path}")
        
        if not os.path.exists(script_path):
            print("❌ Bulk geocoding script not found")
            return jsonify({
                'isSuccess': False,
                'message': 'Bulk geocoding script not found',
                'errors': {'script': ['Geocoding script file not found']}
            }), 500
        
        # Capture database URL while in application context
        from flask import current_app
        database_url = current_app.config['SQLALCHEMY_DATABASE_URI']
        
        def run_bulk_geocoding():
            """Run bulk geocoding in background"""
            try:
                print("🔧 Setting up environment for bulk geocoding...")
                # Set environment variables (ensure all values are strings)
                env = os.environ.copy()
                
                # Get environment variables and ensure they're strings
                google_api_key = os.getenv('GOOGLE_MAPS_API_KEY')
                
                # Use the database URL passed from the main thread
                if google_api_key:
                    env['GOOGLE_MAPS_API_KEY'] = str(google_api_key)
                if database_url:
                    env['DATABASE_URL'] = str(database_url)
                
                print(f"🗺️  API Key available: {bool(google_api_key)}")
                print(f"🗄️  Database URL available: {bool(database_url)}")
                print(f"🔗 Database URL: {database_url}")  # Debug info
                
                # Run the script
                print("▶️  Executing bulk geocoding script...")
                result = subprocess.run([
                    'python', script_path
                ], env=env, capture_output=True, text=True, timeout=3600)  # 1 hour timeout
                
                # Log the result
                if result.returncode == 0:
                    print(f"✅ Bulk geocoding completed successfully (return code: {result.returncode})")
                    logger.info(f"Bulk geocoding completed successfully with return code: {result.returncode}")
                else:
                    print(f"❌ Bulk geocoding failed (return code: {result.returncode})")
                    logger.error(f"Bulk geocoding failed with return code: {result.returncode}")
                
                if result.stdout:
                    print(f"📤 Stdout: {result.stdout[:500]}...")  # First 500 chars
                    logger.info(f"Bulk geocoding stdout: {result.stdout}")
                if result.stderr:
                    print(f"📥 Stderr: {result.stderr[:500]}...")  # First 500 chars
                    logger.error(f"Bulk geocoding stderr: {result.stderr}")
                
            except subprocess.TimeoutExpired:
                print("⏰ Bulk geocoding timed out after 1 hour")
                logger.error("Bulk geocoding timed out after 1 hour")
            except Exception as e:
                print(f"❌ Error running bulk geocoding: {e}")
                logger.error(f"Error running bulk geocoding: {e}")
        
        # Start bulk geocoding in background thread
        print("🧵 Starting background thread for bulk geocoding...")
        thread = threading.Thread(target=run_bulk_geocoding)
        thread.daemon = True
        thread.start()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Bulk geocoding started successfully. Check logs for progress.',
            'data': {
                'started_at': datetime.now().isoformat(),
                'status': 'running'
            }
        })
        
    except Exception as e:
        logger.error(f"Error starting bulk geocoding: {e}")
        return jsonify({
            'isSuccess': False,
            'message': f'Error starting bulk geocoding: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

@orders_bp.route('/stores/geocoding-status', methods=['GET'])
@jwt_required()
def get_geocoding_status():
    """Get status of stores that need geocoding"""
    try:
        # Count stores needing geocoding
        query = """
        SELECT 
            COUNT(*) as total_stores_with_address,
            COUNT(CASE WHEN latitude IS NULL OR longitude IS NULL 
                       OR latitude = 0 OR longitude = 0
                       OR (latitude BETWEEN -0.001 AND 0.001 AND longitude BETWEEN -0.001 AND 0.001) 
                  THEN 1 END) as need_geocoding,
            COUNT(CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL 
                       AND NOT (latitude = 0 AND longitude = 0)
                       AND NOT (latitude BETWEEN -0.001 AND 0.001 AND longitude BETWEEN -0.001 AND 0.001)
                  THEN 1 END) as geocoded,
            (SELECT COUNT(*) FROM inventory.stores WHERE location_type_id = 3) as total_stores_in_db,
            (SELECT COUNT(*) FROM inventory.stores WHERE location_type_id = 3 AND (address IS NULL OR TRIM(address) = '')) as stores_without_address
        FROM inventory.stores
        WHERE location_type_id = 3 AND (address IS NOT NULL AND TRIM(address) != '')
        """
        
        result = db.session.execute(text(query)).fetchone()
        
        response_data = {
            'isSuccess': True,
            'data': {
                'total_stores': result.total_stores_with_address,  # Only stores eligible for geocoding
                'need_geocoding': result.need_geocoding,
                'geocoded': result.geocoded,
                'completion_percentage': round((result.geocoded / result.total_stores_with_address) * 100, 1) if result.total_stores_with_address > 0 else 0,
                # Additional info for transparency
                'total_stores_in_database': result.total_stores_in_db,
                'stores_without_address': result.stores_without_address,
                'eligible_for_geocoding': result.total_stores_with_address
            }
        }
        
        return jsonify(response_data)
        
    except Exception as e:
        logger.error(f"Error getting geocoding status: {e}")
        return jsonify({
            'isSuccess': False,
            'message': f'Error getting geocoding status: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500


# ==================== TRIP ROUTES ENDPOINTS ====================

@orders_bp.route('/trip-routes/<int:trip_id>', methods=['GET'])
@jwt_required()
def get_trip_routes(trip_id):
    """Get trip details with outlets, coordinates, orders, and their status for route optimization"""
    try:
        print(f"🗺️ Getting trip routes for trip_id: {trip_id}")
        
        # Get trip information
        trip = db.session.query(Trip).filter(Trip.trip_id == trip_id).first()
        if not trip:
            return jsonify({
                'isSuccess': False,
                'message': f'Trip {trip_id} not found',
                'errors': {'trip': ['Trip not found']}
            }), 404
        
        # Get vehicle information
        vehicle = None
        if trip.trip_vehicle_id:
            vehicle = db.session.query(Vehicle).filter(
                Vehicle.vehicleid == trip.trip_vehicle_id
            ).first()
        
        # Get warehouse information for the starting point
        warehouse = None
        warehouse_lat = None
        warehouse_lng = None
        
        # Get all orders for this trip to check warehouse consistency
        trip_orders = db.session.query(SecondaryOrder).filter(
            SecondaryOrder.trip_assigned == trip_id
        ).all()
        
        if not trip_orders:
            print(f"⚠️ No orders found for trip {trip_id}")
            return jsonify({
                'isSuccess': False,
                'message': f'No orders found for trip {trip_id}',
                'errors': {'trip': ['No orders assigned to this trip']}
            }), 404
        
        # Check warehouse consistency across all orders
        origin_warehouses = set()
        for order in trip_orders:
            if order.origin_warehouse_id:
                origin_warehouses.add(order.origin_warehouse_id)
        
        if len(origin_warehouses) > 1:
            print(f"⚠️ Trip {trip_id} has orders from multiple warehouses: {origin_warehouses}")
        elif len(origin_warehouses) == 0:
            print(f"⚠️ Trip {trip_id} has no orders with warehouse information")
        
        # Use the most common warehouse (or first one if tied)
        if origin_warehouses:
            primary_warehouse_id = max(origin_warehouses, 
                key=lambda wh_id: sum(1 for order in trip_orders if order.origin_warehouse_id == wh_id))
            
            warehouse = db.session.query(Warehouse).filter(
                Warehouse.warehouse_id == primary_warehouse_id
            ).first()
            
            if warehouse:
                # Use warehouse coordinates if available
                if warehouse.latitude and warehouse.longitude:
                    warehouse_lat = float(warehouse.latitude)
                    warehouse_lng = float(warehouse.longitude)
                    print(f"✅ Using warehouse coordinates: {warehouse.warehouse_name} ({warehouse_lat}, {warehouse_lng})")
                else:
                    print(f"⚠️ Warehouse {warehouse.warehouse_name} has no coordinates")
        
        # If no warehouse coordinates, log the fallback strategy
        if not warehouse_lat or not warehouse_lng:
            print(f"🔄 Will use outlet centroid as fallback for trip {trip_id}")
        
        # Get all orders for this trip with store and brand information
        orders_query = db.session.query(
            SecondaryOrder,
            Store.store_name,
            Store.latitude,
            Store.longitude,
            Store.address,
            Brand.brand_name
        ).join(
            Store, SecondaryOrder.store_id == Store.store_id
        ).outerjoin(
            Brand, SecondaryOrder.order_brand == Brand.brand_id
        ).filter(
            SecondaryOrder.trip_assigned == trip_id
        ).order_by(SecondaryOrder.order_no)
        
        orders_data = orders_query.all()
        
        if not orders_data:
            print(f"⚠️ No orders found for trip {trip_id}")
            return jsonify({
                'isSuccess': True,
                'data': {
                    'trip_info': trip.to_dict(),
                    'vehicle_info': vehicle.to_dict() if vehicle else None,
                    'outlets': []
                }
            })
        
        # Group orders by store (outlet)
        outlets_dict = {}
        for order, store_name, lat, lng, address, brand_name in orders_data:
            store_id = order.store_id
            
            if store_id not in outlets_dict:
                outlets_dict[store_id] = {
                    'store_id': store_id,
                    'store_name': store_name or f'Store {store_id}',
                    'address': address or '',
                    'latitude': float(lat) if lat else None,
                    'longitude': float(lng) if lng else None,
                    'orders': []
                }
            
            # Add order details
            order_detail = {
                'order_no': order.order_no,
                'order_number': order.order_number or f'ORD-{order.order_no}',
                'brand_name': brand_name or 'Unknown Brand',
                'status': statuses.label('secondary', statuses.current_secondary(order)),
                'status_id': statuses.current_secondary(order),
                'order_qty': order.order_qty or 0,
                'invoice_amount': float(order.invoice_amount) if order.invoice_amount else 0.0,
                'delivery_reqd_date': order.delivery_reqd_date.strftime('%Y-%m-%d') if order.delivery_reqd_date else None,
                'booking_date': order.booking_date.isoformat() if order.booking_date else None,
                'invoice_id': order.invoice_id or '',
                'order_city': order.order_city or '',
                'order_locality': order.order_locality or ''
            }
            outlets_dict[store_id]['orders'].append(order_detail)
        
        # Convert to list and add summary info for each outlet
        outlets = []
        for store_id, outlet_data in outlets_dict.items():
            # Calculate outlet summary
            total_orders = len(outlet_data['orders'])
            total_qty = sum(order['order_qty'] for order in outlet_data['orders'])
            total_amount = sum(order['invoice_amount'] for order in outlet_data['orders'])
            
            # Determine outlet status based on orders
            status_ids = [order['status_id'] for order in outlet_data['orders']]
            if all(sid >= statuses.DELIVERED and sid != statuses.CANCELLED for sid in status_ids):
                outlet_status = 'Completed'
            elif any(sid == statuses.LOADED_OUT for sid in status_ids):
                outlet_status = 'In Progress'
            else:
                outlet_status = 'Pending'
            
            outlet_data.update({
                'total_orders': total_orders,
                'total_qty': total_qty,
                'total_amount': total_amount,
                'status': outlet_status
            })
            
            outlets.append(outlet_data)
        
        # Sort outlets by store_id for consistent ordering
        outlets.sort(key=lambda x: x['store_id'])
        
        print(f"✅ Found {len(outlets)} outlets with {len(orders_data)} total orders for trip {trip_id}")
        
        response_data = {
            'trip_info': {
                'trip_id': trip.trip_id,
                'trip_date': trip.trip_date.isoformat() if trip.trip_date else None,
                'trip_city': trip.trip_city,
                'trip_type': trip.trip_type,
                'trip_vehicle_id': trip.trip_vehicle_id,
                'assigned_driver': trip.assigned_driver
            },
            'vehicle_info': {
                'vehicleid': vehicle.vehicleid,
                'vehiclename': vehicle.vehiclename,
                'vehicletype': vehicle.vehicletype,
                'vehiclecapacity': vehicle.vehiclecapacity,
                'city': vehicle.city
            } if vehicle else None,
            'warehouse_info': {
                'warehouse_id': warehouse.warehouse_id if warehouse else None,
                'warehouse_name': warehouse.warehouse_name if warehouse else None,
                'warehouse_city': warehouse.warehouse_parent_city if warehouse else trip.trip_city,
                'latitude': warehouse_lat,
                'longitude': warehouse_lng
            },
            'outlets': outlets
        }
        
        return jsonify({
            'isSuccess': True,
            'data': response_data
        })
        
    except Exception as e:
        logger.error(f"Error getting trip routes for trip {trip_id}: {e}")
        return jsonify({
            'isSuccess': False,
            'message': f'Error getting trip routes: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

# ==================== TRIP CONFIRMATION ENDPOINTS ====================

@orders_bp.route('/trips/<int:trip_id>/confirm', methods=['POST'])
@jwt_required()
def confirm_trip_with_route_optimization(trip_id):
    """
    Confirm trip and create optimized assignments in trip_assignments table
    1. Get all orders assigned to trip (from secondary_orders.trip_assigned)
    2. Run route optimization to get delivery sequence
    3. Populate trip_assignments table with optimized sequence
    4. Update trip status to 'confirmed'
    """
    try:
        current_user_id = get_jwt_identity()
        print(f"🎯 Confirming trip {trip_id} with route optimization...")
        
        # Check if trip exists
        trip = db.session.query(Trip).filter(Trip.trip_id == trip_id).first()
        if not trip:
            return jsonify({
                'isSuccess': False,
                'message': f'Trip {trip_id} not found',
                'errors': {'trip': ['Trip not found']}
            }), 404
        
        # Get all orders currently assigned to this trip
        orders_query = db.session.query(
            SecondaryOrder,
            Store.store_name,
            Store.latitude,
            Store.longitude,
            Store.address
        ).join(
            Store, SecondaryOrder.store_id == Store.store_id
        ).filter(
            SecondaryOrder.trip_assigned == trip_id
        ).order_by(SecondaryOrder.order_no)
        
        orders_data = orders_query.all()
        
        if not orders_data:
            return jsonify({
                'isSuccess': False,
                'message': f'No orders found for trip {trip_id}',
                'errors': {'orders': ['No orders assigned to this trip']}
            }), 400
        
        # Get warehouse coordinates for starting point
        warehouse_lat = None
        warehouse_lng = None
        
        # Get unique origin warehouses from orders
        trip_orders = [order for order, _, _, _, _ in orders_data]
        origin_warehouses = list(set([
            order.origin_warehouse_id for order in trip_orders 
            if order.origin_warehouse_id is not None
        ]))
        
        if origin_warehouses:
            # Use the most common warehouse
            primary_warehouse_id = max(origin_warehouses, 
                key=lambda wh_id: sum(1 for order in trip_orders if order.origin_warehouse_id == wh_id))
            
            warehouse = db.session.query(Warehouse).filter(
                Warehouse.warehouse_id == primary_warehouse_id
            ).first()
            
            if warehouse and warehouse.latitude and warehouse.longitude:
                warehouse_lat = float(warehouse.latitude)
                warehouse_lng = float(warehouse.longitude)
                print(f"✅ Using warehouse coordinates: {warehouse.warehouse_name} ({warehouse_lat}, {warehouse_lng})")
        
        # Group orders by store for route optimization
        outlets_dict = {}
        for order, store_name, lat, lng, address in orders_data:
            store_id = order.store_id
            
            if store_id not in outlets_dict:
                outlets_dict[store_id] = {
                    'store_id': store_id,
                    'store_name': store_name or f'Store {store_id}',
                    'latitude': float(lat) if lat else None,
                    'longitude': float(lng) if lng else None,
                    'address': address or '',
                    'orders': []
                }
            
            outlets_dict[store_id]['orders'].append({
                'order_no': order.order_no,
                'invoice_id': order.invoice_id or f'INV-{order.order_no}'
            })
        
        # Convert to list for route optimization
        outlets = list(outlets_dict.values())
        
        # Filter outlets with valid coordinates
        valid_outlets = [outlet for outlet in outlets if outlet['latitude'] and outlet['longitude']]
        
        if not valid_outlets:
            return jsonify({
                'isSuccess': False,
                'message': 'No outlets have valid coordinates for route optimization',
                'errors': {'coordinates': ['All stores must have latitude/longitude coordinates']}
            }), 400
        
        # Run route optimization (reuse existing TSP logic)
        if warehouse_lat and warehouse_lng:
            optimized_outlets = solve_trip_tsp(valid_outlets, warehouse_lat, warehouse_lng)
        else:
            # Fallback: use outlet centroid as starting point
            center_lat = sum(outlet['latitude'] for outlet in valid_outlets) / len(valid_outlets)
            center_lng = sum(outlet['longitude'] for outlet in valid_outlets) / len(valid_outlets)
            optimized_outlets = solve_trip_tsp(valid_outlets, center_lat, center_lng)
        
        print(f"🗺️ Optimized route for {len(optimized_outlets)} outlets")
        
        # Create trip assignments with optimized sequence
        assignments_created = []
        
        for sequence, outlet in enumerate(optimized_outlets, start=1):
            store_id = outlet['store_id']
            
            # Create assignment for each order/invoice at this store
            for order_data in outlet['orders']:
                assignment = TripAssignment(
                    trip_id=trip_id,
                    store_id=store_id,
                    invoice_id=order_data['invoice_id'],
                    delivery_sequence=sequence,
                    assignment_status='assigned',
                    assigned_by=_user_numeric_id(current_user_id),
                    assigned_date=datetime.utcnow(),
                    last_updated=datetime.utcnow()
                )
                
                db.session.add(assignment)
                assignments_created.append({
                    'store_id': store_id,
                    'store_name': outlet['store_name'],
                    'invoice_id': order_data['invoice_id'],
                    'delivery_sequence': sequence
                })
        
        # Commit all assignments
        db.session.commit()
        
        print(f"✅ Created {len(assignments_created)} trip assignments for trip {trip_id}")
        
        return jsonify({
            'isSuccess': True,
            'message': f'Trip {trip_id} confirmed with optimized route',
            'data': {
                'trip_id': trip_id,
                'assignments_created': len(assignments_created),
                'optimized_sequence': assignments_created,
                'warehouse_coordinates': {
                    'latitude': warehouse_lat,
                    'longitude': warehouse_lng
                } if warehouse_lat and warehouse_lng else None
            }
        })
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error confirming trip {trip_id}: {e}")
        return jsonify({
            'isSuccess': False,
            'message': f'Error confirming trip: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

def solve_trip_tsp(outlets, start_lat, start_lng):
    """
    Solve TSP for trip route optimization
    Reuses the existing TSP logic from the route optimization modal
    """
    import math
    
    def calculate_distance(lat1, lng1, lat2, lng2):
        """Calculate distance between two points using Haversine formula"""
        R = 6371  # Earth's radius in kilometers
        
        lat1_rad = math.radians(lat1)
        lng1_rad = math.radians(lng1)
        lat2_rad = math.radians(lat2)
        lng2_rad = math.radians(lng2)
        
        dlat = lat2_rad - lat1_rad
        dlng = lng2_rad - lng1_rad
        
        a = math.sin(dlat/2)**2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlng/2)**2
        c = 2 * math.asin(math.sqrt(a))
        
        return R * c
    
    if not outlets:
        return []
    
    if len(outlets) == 1:
        return outlets
    
    # Create points list including warehouse as starting point
    points = [{'lat': start_lat, 'lng': start_lng, 'outlet': None}]  # Warehouse
    points.extend([{'lat': outlet['latitude'], 'lng': outlet['longitude'], 'outlet': outlet} for outlet in outlets])
    
    # Create distance matrix
    n = len(points)
    distance_matrix = []
    
    for i in range(n):
        row = []
        for j in range(n):
            if i == j:
                row.append(0)
            else:
                distance = calculate_distance(
                    points[i]['lat'], points[i]['lng'],
                    points[j]['lat'], points[j]['lng']
                )
                row.append(distance)
        distance_matrix.append(row)
    
    # Solve TSP using nearest neighbor algorithm
    visited = {0}  # Start with warehouse
    route = []
    current_index = 0
    
    while len(visited) < n:
        nearest_distance = float('inf')
        nearest_index = -1
        
        for i in range(1, n):  # Skip warehouse (index 0) for destinations
            if i not in visited:
                distance = distance_matrix[current_index][i]
                if distance < nearest_distance:
                    nearest_distance = distance
                    nearest_index = i
        
        if nearest_index != -1:
            visited.add(nearest_index)
            route.append(nearest_index)
            current_index = nearest_index
    
    # Return outlets in optimal order (excluding warehouse)
    return [points[index]['outlet'] for index in route if points[index]['outlet'] is not None]

@orders_bp.route('/trips/<int:trip_id>/assignments', methods=['GET'])
@jwt_required()
def get_trip_assignments(trip_id):
    """
    Get pre-computed trip assignments with delivery sequence
    This replaces the real-time route optimization in the frontend
    """
    try:
        print(f"🗺️ Getting pre-computed assignments for trip {trip_id}")
        
        # Get trip information
        trip = db.session.query(Trip).filter(Trip.trip_id == trip_id).first()
        if not trip:
            return jsonify({
                'isSuccess': False,
                'message': f'Trip {trip_id} not found',
                'errors': {'trip': ['Trip not found']}
            }), 404
        
        # Get vehicle information
        vehicle = None
        if trip.trip_vehicle_id:
            vehicle = db.session.query(Vehicle).filter(
                Vehicle.vehicleid == trip.trip_vehicle_id
            ).first()
        
        # Get warehouse information
        warehouse_info = {}
        assignments = db.session.query(TripAssignment).filter(
            TripAssignment.trip_id == trip_id
        ).first()
        
        if assignments:
            # Get warehouse info from the first order's warehouse
            orders_with_warehouse = db.session.query(SecondaryOrder).filter(
                SecondaryOrder.trip_assigned == trip_id,
                SecondaryOrder.origin_warehouse_id.isnot(None)
            ).first()
            
            if orders_with_warehouse:
                warehouse = db.session.query(Warehouse).filter(
                    Warehouse.warehouse_id == orders_with_warehouse.origin_warehouse_id
                ).first()
                
                if warehouse:
                    warehouse_info = {
                        'warehouse_id': warehouse.warehouse_id,
                        'warehouse_name': warehouse.warehouse_name,
                        'warehouse_city': warehouse.warehouse_parent_city or trip.trip_city,
                        'latitude': float(warehouse.latitude) if warehouse.latitude else None,
                        'longitude': float(warehouse.longitude) if warehouse.longitude else None
                    }
        
        # Get all assignments with store and order details
        assignments_query = db.session.query(
            TripAssignment,
            Store.store_name,
            Store.latitude,
            Store.longitude,
            Store.address,
            SecondaryOrder.order_no,
            SecondaryOrder.order_qty,
            SecondaryOrder.invoice_amount,
            SecondaryOrder.status_id,
            Brand.brand_name
        ).join(
            Store, TripAssignment.store_id == Store.store_id
        ).join(
            SecondaryOrder, TripAssignment.invoice_id == SecondaryOrder.invoice_id
        ).outerjoin(
            Brand, SecondaryOrder.order_brand == Brand.brand_id
        ).filter(
            TripAssignment.trip_id == trip_id
        ).order_by(TripAssignment.delivery_sequence, SecondaryOrder.order_no)
        
        assignments_data = assignments_query.all()
        
        if not assignments_data:
            return jsonify({
                'isSuccess': True,
                'message': f'No assignments found for trip {trip_id}. Trip may not be confirmed yet.',
                'data': {
                    'trip_info': trip.to_dict(),
                    'vehicle_info': vehicle.to_dict() if vehicle else None,
                    'warehouse_info': warehouse_info,
                    'outlets': []
                }
            })
        
        # Group assignments by store and delivery sequence
        outlets_dict = {}
        for assignment, store_name, lat, lng, address, order_no, order_qty, invoice_amount, order_status_id, brand_name in assignments_data:
            store_id = assignment.store_id
            sequence = assignment.delivery_sequence
            
            # Create unique key for store-sequence combination
            store_key = f"{store_id}_{sequence}"
            
            if store_key not in outlets_dict:
                outlets_dict[store_key] = {
                    'store_id': store_id,
                    'store_name': store_name or f'Store {store_id}',
                    'address': address or '',
                    'latitude': float(lat) if lat else None,
                    'longitude': float(lng) if lng else None,
                    'delivery_sequence': sequence,
                    'assignment_status': assignment.assignment_status,
                    'orders': []
                }
            
            # Add order details
            order_detail = {
                'assignment_id': assignment.assignment_id,
                'order_no': order_no,
                'invoice_id': assignment.invoice_id,
                'brand_name': brand_name or 'Unknown Brand',
                'status': statuses.label('secondary', order_status_id, 'Accepted'),
                'order_qty': order_qty or 0,
                'invoice_amount': float(invoice_amount) if invoice_amount else 0.0
            }
            outlets_dict[store_key]['orders'].append(order_detail)
        
        # Convert to list and calculate summaries
        outlets = []
        for store_key, outlet_data in outlets_dict.items():
            # Calculate outlet summary
            total_orders = len(outlet_data['orders'])
            total_qty = sum(order['order_qty'] for order in outlet_data['orders'])
            total_amount = sum(order['invoice_amount'] for order in outlet_data['orders'])
            
            # Determine outlet status based on assignment status and orders
            if outlet_data['assignment_status'] == 'completed':
                outlet_status = 'Completed'
            elif outlet_data['assignment_status'] == 'loaded-out':
                outlet_status = 'In Progress'
            else:
                outlet_status = 'Pending'
            
            outlet_data.update({
                'total_orders': total_orders,
                'total_qty': total_qty,
                'total_amount': total_amount,
                'status': outlet_status
            })
            
            outlets.append(outlet_data)
        
        # Sort by delivery sequence
        outlets.sort(key=lambda x: x['delivery_sequence'])
        
        print(f"✅ Found {len(outlets)} outlets with pre-computed sequences for trip {trip_id}")
        
        response_data = {
            'trip_info': trip.to_dict(),
            'vehicle_info': vehicle.to_dict() if vehicle else None,
            'warehouse_info': warehouse_info,
            'outlets': outlets,
            'is_pre_computed': True  # Flag to indicate this is from trip_assignments table
        }
        
        return jsonify({
            'isSuccess': True,
            'data': response_data
        })
        
    except Exception as e:
        logger.error(f"Error getting trip assignments for trip {trip_id}: {e}")
        return jsonify({
            'isSuccess': False,
            'message': f'Error getting trip assignments: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500

# ---------------------------------------------------------------------------
# Order attachments (invoice PDFs / scans).
# Files live in contents."ContentFiles" (binary in ContentData); orders link to
# them through inventory.secondaryattachmentmaps.attachmentid.
# ---------------------------------------------------------------------------

_ATTACHMENT_MIME = {
    '.pdf': 'application/pdf', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
    '.png': 'image/png', '.gif': 'image/gif', '.webp': 'image/webp',
}


def _attachment_mime(file_name):
    return _ATTACHMENT_MIME.get(os.path.splitext(file_name or '')[1].lower(), 'application/octet-stream')


def _attach_uploaded_invoice(order_no, upload_id):
    """Store an uploaded invoice file in ContentFiles and link it to the order (same transaction)."""
    import glob
    import re
    if not re.fullmatch(r'[0-9a-fA-F-]{36}', str(upload_id)):
        raise ValueError('Invalid invoice upload id')
    upload_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads', 'invoices')
    matches = glob.glob(os.path.join(upload_dir, f'{upload_id}_*'))
    if not matches:
        logger.warning(f'Invoice upload {upload_id} not found; order {order_no} saved without attachment')
        return
    path = matches[0]
    file_name = os.path.basename(path)[len(str(upload_id)) + 1:]
    with open(path, 'rb') as fh:
        content = fh.read()
    # New file ids must stay above every id the attachment maps already point at
    # (maps synced from live reference files that only exist on live).
    file_id = db.session.execute(text('''
        SELECT GREATEST(
            (SELECT COALESCE(MAX("ContentFileIID"), 0) FROM contents."ContentFiles"),
            (SELECT COALESCE(MAX(attachmentid), 0) FROM inventory.secondaryattachmentmaps),
            (SELECT COALESCE(MAX(attachmentid), 0) FROM inventory.primaryattachmentmaps),
            (SELECT COALESCE(MAX(attachmentid), 0) FROM inventory.warehouseattachmentmaps)) + 1''')).scalar()
    db.session.execute(text('''
        INSERT INTO contents."ContentFiles" ("ContentFileIID", "ContentFileName", "ContentData", "CreatedDate")
        VALUES (:id, :name, :data, now())'''), {'id': file_id, 'name': file_name, 'data': content})
    db.session.execute(text('''SELECT setval('contents."ContentFiles_ContentFileIID_seq"', :id)'''), {'id': file_id})
    db.session.execute(text('''
        INSERT INTO inventory.secondaryattachmentmaps (secondary_attachment_iid, secondary_order_no, attachmentid)
        VALUES ((SELECT COALESCE(MAX(secondary_attachment_iid), 0) + 1 FROM inventory.secondaryattachmentmaps), :o, :a)'''),
        {'o': order_no, 'a': file_id})


@orders_bp.route('/secondary-orders/<int:order_id>/attachments', methods=['GET'])
@jwt_required()
def list_secondary_order_attachments(order_id):
    """Attachments linked to an order.

    source='local' when the file is in this database, 'live' when it will be fetched from
    live's file store (UATCologicContent) on demand. available=False only when it's in
    neither (live not configured). content_type is a guess; the file response has the real type.

    kind='order' for the document attached when the order was booked (the invoice / delivery
    challan PDF), kind='pod' for the proof of delivery the delivery team attached from the driver
    app (a photo, linked through a comment in mutual."Comments"). Order documents come first.
    """
    try:
        rows = db.session.execute(text('''
            SELECT m.attachmentid, f."ContentFileName", (f."ContentFileIID" IS NOT NULL) AS local_file,
                   EXISTS (SELECT 1 FROM mutual."Comments" c WHERE c."EntityTypeID" = 301
                           AND c."ReferenceID" = m.secondary_order_no AND c."ContentID" = m.attachmentid) AS pod,
                   substring(f."ContentData" from 1 for 4) AS head
            FROM inventory.secondaryattachmentmaps m
            LEFT JOIN contents."ContentFiles" f ON f."ContentFileIID" = m.attachmentid
            WHERE m.secondary_order_no = :o
            ORDER BY m.secondary_attachment_iid'''), {'o': order_id}).fetchall()
        live_ok = live_content.configured()

        # The local copy of the comments isn't kept up to date by the syncs, so ask live about the rest;
        # if live can't be asked, a photo is a delivery scan and a PDF is the booking document.
        unknown = [r[0] for r in rows if not r[3]]
        live_pods = live_content.live_pod_ids(order_id, unknown) if unknown else set()

        def kind(r):
            if r[3] or (live_pods is not None and r[0] in live_pods):
                return 'pod'
            if live_pods is not None:
                return 'order'
            head = bytes(r[4]) if r[4] is not None else (live_content.cached(r[0]) or b'')[:4]
            return 'order' if not head or head.startswith(b'%PDF') else 'pod'

        data = [{'attachment_id': r[0], 'file_name': r[1],
                 'content_type': _attachment_mime(r[1]) if r[1] else None,
                 'source': 'local' if r[2] else 'live', 'kind': kind(r),
                 'available': bool(r[2]) or live_ok} for r in rows]
        data.sort(key=lambda a: a['kind'] == 'pod')  # stable: order documents first
        return jsonify({'isSuccess': True, 'data': data})
    except Exception as e:
        return jsonify({'isSuccess': False, 'message': f'Error loading attachments: {str(e)}'}), 500


@orders_bp.route('/secondary-orders/<int:order_id>/attachments/<int:attachment_id>/file', methods=['GET'])
@jwt_required()
def get_secondary_order_attachment_file(order_id, attachment_id):
    """Stream one attachment file. ?download=1 sends it as a download.

    Uses the local copy when there is one, otherwise fetches it from live's file store.
    Base64 / data-URL files (mobile photos) are decoded, and the type comes from the bytes.
    """
    from flask import Response
    try:
        row = db.session.execute(text('''
            SELECT m.attachmentid, f."ContentFileName", f."ContentData"
            FROM inventory.secondaryattachmentmaps m
            LEFT JOIN contents."ContentFiles" f ON f."ContentFileIID" = m.attachmentid
            WHERE m.secondary_order_no = :o AND m.attachmentid = :a'''), {'o': order_id, 'a': attachment_id}).fetchone()
        if not row:
            return jsonify({'isSuccess': False, 'message': 'This file is not attached to this order'}), 404
        name, raw = row[1], row[2]
        if raw is None:
            try:
                raw = live_content.fetch(attachment_id)
            except live_content.LiveContentError as e:
                return jsonify({'isSuccess': False, 'message': str(e)}), 502
        data, mime = live_content.normalize(raw)
        mime = mime or _attachment_mime(name)
        ext = live_content.extension_for(mime)
        if not name:
            name = f'order-{order_id}-{attachment_id}{ext}'
        elif ext and _attachment_mime(name) != mime:
            name = f'{os.path.splitext(name)[0]}{ext}'  # e.g. a PDF named .jpg
        disposition = 'attachment' if request.args.get('download') else 'inline'
        safe_name = name.replace('"', '')
        return Response(data, mimetype=mime,
                        headers={'Content-Disposition': f'{disposition}; filename="{safe_name}"',
                                 'Access-Control-Expose-Headers': 'Content-Disposition'})
    except Exception as e:
        return jsonify({'isSuccess': False, 'message': f'Error loading file: {str(e)}'}), 500


# ---------------------------------------------------------------------------
# Order journal (traceability) - same data as the live system's Order Journal popup:
# inventory.orderjournal rows for one order, oldest first (ordered by journal_no).
# ---------------------------------------------------------------------------

@orders_bp.route('/order-journal', methods=['GET'])
@jwt_required()
def get_order_journal():
    """?order_type=Secondary|Primary&order_no=<internal order no / primary order id>"""
    order_type = request.args.get('order_type', '')
    order_no = request.args.get('order_no', type=int)
    if order_type not in ('Secondary', 'Primary') or order_no is None:
        return jsonify({'isSuccess': False, 'message': 'order_type (Secondary or Primary) and order_no are required'}), 400
    try:
        rows = db.session.execute(text('''
            SELECT journal_no, date_time, description_text
            FROM inventory.orderjournal
            WHERE ordertype = :t AND order_no = :o
            ORDER BY journal_no'''), {'t': order_type, 'o': order_no}).fetchall()
        return jsonify({'isSuccess': True, 'data': [
            {'journal_no': r[0], 'date_time': r[1].isoformat() if r[1] else None, 'description': r[2]}
            for r in rows]})
    except Exception as e:
        return jsonify({'isSuccess': False, 'message': f'Error loading order journal: {str(e)}'}), 500


def _user_numeric_id(identity):
    """JWT identity is the login email; columns like trip_assignments.assigned_by hold the numeric login id."""
    if identity is None:
        return None
    try:
        return int(identity)
    except (TypeError, ValueError):
        user = CologicUser.query.filter_by(LoginEmailID=str(identity)).first()
        return int(user.LoginIID) if user else None


@orders_bp.route('/secondary-orders/<int:order_id>/accept', methods=['POST'])
@jwt_required()
def accept_secondary_order(order_id):
    """Uploaded → Accepted: an order saved from an uploaded invoice has been reviewed and can be planned."""
    try:
        order = SecondaryOrder.query.get_or_404(order_id)
        current = statuses.current_secondary(order)
        if current != statuses.UPLOADED:
            return jsonify({'isSuccess': False,
                            'message': f'Only Uploaded orders can be accepted (this one is '
                                       f'{statuses.label("secondary", current)}).'}), 400
        statuses.set_secondary(order, statuses.ACCEPTED)
        db.session.commit()
        logger.info(f"Order {order.order_number} accepted by {user_label(get_jwt_identity())}")
        return jsonify({'isSuccess': True, 'message': f'{order.order_number} accepted',
                        'data': {'order_no': order.order_no, 'status_id': order.status_id,
                                 'status': statuses.label('secondary', order.status_id)}})
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': f'Error accepting order: {str(e)}'}), 500
