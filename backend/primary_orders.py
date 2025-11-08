from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from models import db, PrimaryOrder, PrimaryOrderDetail, Brand, Store, Product, Warehouse, Inventory
from sqlalchemy import text, func
from datetime import datetime, UTC, timedelta, date
import uuid

primary_orders_bp = Blueprint('primary_orders', __name__)

@primary_orders_bp.route('/primary-orders', methods=['GET'])
@jwt_required()
def get_primary_orders():
    """Get all primary orders with optional filtering"""
    try:
        # Get query parameters
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 25, type=int)
        search = request.args.get('search', '', type=str)
        status = request.args.get('status', '', type=str)
        city = request.args.get('city', '', type=str)
        start_date = request.args.get('start_date', '', type=str)
        end_date = request.args.get('end_date', '', type=str)
        sort_by = request.args.get('sort_by', 'primary_order_booking_date', type=str)
        sort_order = request.args.get('sort_order', 'desc', type=str)
        
        # Set default date range if not provided (last 2 days)
        if not start_date:
            yesterday = (datetime.now() - timedelta(days=1)).strftime('%Y-%m-%d')
            start_date = yesterday
        if not end_date:
            today = datetime.now().strftime('%Y-%m-%d')
            end_date = today
            
        print(f"🔍 Primary Orders API Request params: page={page}, per_page={per_page}, search='{search}', status='{status}', city='{city}', dates={start_date} to {end_date}, sort={sort_by} {sort_order}")
        
        # Build query with joins to get brand names and city from warehouse
        query = db.session.query(
            PrimaryOrder,
            Brand.brand_name,
            Brand.active.label('brand_active'),
            Warehouse.warehouse_parent_city.label('destination_city')
        ).outerjoin(
            Brand, PrimaryOrder.primary_order_brand_id == Brand.brand_id
        ).outerjoin(
            Warehouse, PrimaryOrder.destination_wh_id == Warehouse.warehouse_id
        )
        
        # Apply filters
        if search:
            query = query.filter(
                db.or_(
                    PrimaryOrder.order_number.ilike(f'%{search}%'),
                    Brand.brand_name.ilike(f'%{search}%'),
                    PrimaryOrder.primary_order_status.ilike(f'%{search}%')
                )
            )
        
        if status and status != 'All':
            query = query.filter(PrimaryOrder.primary_order_status == status)
            
        if city and city != 'All':
            query = query.filter(Warehouse.warehouse_parent_city.ilike(f'%{city}%'))
            
        # Date range filter
        if start_date:
            start_datetime = datetime.strptime(start_date, '%Y-%m-%d')
            query = query.filter(PrimaryOrder.primary_order_booking_date >= start_datetime)
        if end_date:
            end_datetime = datetime.strptime(end_date, '%Y-%m-%d') + timedelta(days=1)
            query = query.filter(PrimaryOrder.primary_order_booking_date < end_datetime)
        
        # Sorting
        if sort_by == 'brand_name':
            if sort_order == 'desc':
                query = query.order_by(Brand.brand_name.desc().nulls_last())
            else:
                query = query.order_by(Brand.brand_name.asc().nulls_last())
        else:
            # For other columns, map to PrimaryOrder columns
            column_mapping = {
                'order_number': 'order_number',
                'status': 'primary_order_status',
                'order_date': 'primary_order_booking_date',
                'planned_date': 'primary_order_planned_date',
                'total_qty': 'primary_order_total_qty',
                'movement_type': 'primary_movement_type'
            }
            
            actual_column = column_mapping.get(sort_by, 'primary_order_booking_date')
            sort_column = getattr(PrimaryOrder, actual_column, PrimaryOrder.primary_order_booking_date)
            
            if sort_order == 'desc':
                query = query.order_by(sort_column.desc())
            else:
                query = query.order_by(sort_column.asc())
        
        # Count total records for pagination
        total_records = query.count()
        
        # Apply pagination
        orders_data = query.offset((page - 1) * per_page).limit(per_page).all()
        
        # Format response
        orders_list = []
        for order, brand_name, brand_active, destination_city in orders_data:
            order_dict = order.to_dict(
                brand_name=brand_name or f'Brand {order.primary_order_brand_id}',
                warehouse_name=f'Warehouse {order.destination_wh_id}'
            )
            order_dict['brand_active'] = brand_active
            order_dict['city'] = destination_city or 'Unknown City'
            orders_list.append(order_dict)
        
        # Pagination metadata
        pagination = {
            'current_page': page,
            'per_page': per_page,
            'total_records': total_records,
            'total_pages': (total_records + per_page - 1) // per_page
        }
        
        return jsonify({
            'isSuccess': True,
            'data': orders_list,
            'pagination': pagination,
            'message': f'Retrieved {len(orders_list)} primary orders (page {page} of {pagination["total_pages"]})'
        })
        
    except Exception as e:
        print(f"Error retrieving primary orders: {str(e)}")
        return jsonify({
            'isSuccess': False,
            'message': f'Error retrieving primary orders: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500


@primary_orders_bp.route('/primary-orders/<int:order_id>', methods=['GET'])
@jwt_required()
def get_primary_order(order_id):
    """Get a specific primary order with line items"""
    try:
        # Get order with relationships
        order = PrimaryOrder.query.get_or_404(order_id)
        
        # Get associated line items
        order_details = PrimaryOrderDetail.query.filter_by(primary_order_id=order.primary_order_id).all()
        
        # Get brand name and city for display
        brand_name = ''
        city_name = ''
        if order.primary_order_brand_id:
            brand = Brand.query.get(order.primary_order_brand_id)
            brand_name = brand.brand_name if brand else f'Brand {order.primary_order_brand_id}'
        
        # Get city from destination warehouse
        if order.destination_wh_id:
            warehouse = Warehouse.query.get(order.destination_wh_id)
            city_name = warehouse.warehouse_parent_city if warehouse else 'Unknown City'
        
        # Prepare response
        order_dict = order.to_dict(brand_name=brand_name)
        order_dict['city'] = city_name
        
        # Add line items with product names
        order_dict['details'] = []
        for index, detail in enumerate(order_details, 1):
            product_name = f'Product {detail.product_id}'
            if detail.product_id:
                product = Product.query.get(detail.product_id)
                product_name = product.product_name if product else product_name
            
            detail_dict = detail.to_dict(product_name=product_name)
            detail_dict['line_number'] = index  # Set proper line number
            order_dict['details'].append(detail_dict)
        
        return jsonify({
            'isSuccess': True,
            'data': order_dict,
            'message': f'Primary order retrieved successfully with {len(order_details)} line items'
        })
        
    except Exception as e:
        return jsonify({
            'isSuccess': False,
            'message': f'Error retrieving primary order: {str(e)}',
            'errors': {'general': [str(e)]}
        }), 500


@primary_orders_bp.route('/primary-orders', methods=['POST'])
@jwt_required()
def create_primary_order():
    """Create a new primary order with line items"""
    try:
        data = request.get_json()
        
        # Validate required fields
        required_fields = ['brand_id', 'city', 'planned_date', 'line_items']
        for field in required_fields:
            if field not in data or not data[field]:
                return jsonify({
                    'isSuccess': False,
                    'message': f'Missing required field: {field}',
                    'errors': {field: [f'{field} is required']}
                }), 400
        
        # Validate line items
        line_items = data.get('line_items', [])
        if not line_items:
            return jsonify({
                'isSuccess': False,
                'message': 'At least one line item is required',
                'errors': {'line_items': ['At least one product is required']}
            }), 400
        
        # Generate order number
        current_date = datetime.now()
        order_number = f"P-{current_date.strftime('%m%Y')}-{str(uuid.uuid4())[:8].upper()}"
        
        # Create primary order
        primary_order = PrimaryOrder(
            primary_order_brand_id=data['brand_id'],
            primary_order_planned_date=datetime.fromisoformat(data['planned_date'].replace('Z', '+00:00')),
            primary_order_booking_date=datetime.now(UTC),
            primary_order_status='Pending',
            order_number=order_number,
            order_type_id=1,
            order_type_name='Primary Order',
            primary_movement_type='Primary Transport Required' if data.get('primary_transport_required', False) else 'No Primary Transport',
            # TODO: Set origin_wh_id and destination_wh_id based on brand and city
            origin_wh_id=data.get('origin_wh_id'),
            destination_wh_id=data.get('destination_wh_id')
        )
        
        db.session.add(primary_order)
        db.session.flush()  # Get the ID
        
        # Calculate total quantity
        total_qty = 0
        created_details = []
        
        # Create line items
        for item_data in line_items:
            if not item_data.get('product_id') or not item_data.get('planned_qty'):
                continue
                
            detail = PrimaryOrderDetail(
                primary_order_id=primary_order.primary_order_id,
                product_id=item_data['product_id'],
                planned_qty=item_data['planned_qty'],
                batch_code=item_data.get('batch_code', '0'),
                mfg_date=datetime.strptime(item_data['mfg_date'], '%Y-%m-%d').date() if item_data.get('mfg_date') else None,
                exp_date=datetime.strptime(item_data['exp_date'], '%Y-%m-%d').date() if item_data.get('exp_date') else None
            )
            
            db.session.add(detail)
            created_details.append(detail)
            total_qty += item_data['planned_qty']
        
        # Update total quantity
        primary_order.primary_order_total_qty = total_qty
        
        db.session.commit()
        
        # Prepare response with created order data
        brand_name = ''
        if primary_order.primary_order_brand_id:
            brand = Brand.query.get(primary_order.primary_order_brand_id)
            brand_name = brand.brand_name if brand else f'Brand {primary_order.primary_order_brand_id}'
        
        order_dict = primary_order.to_dict(brand_name=brand_name)
        order_dict['details'] = [detail.to_dict(
            product_name=item_data.get('product_name', f'Product {detail.product_id}')
        ) for detail, item_data in zip(created_details, line_items)]
        
        return jsonify({
            'isSuccess': True,
            'data': order_dict,
            'message': f'Primary order created successfully with {len(created_details)} line items'
        }), 201
        
    except Exception as e:
        db.session.rollback()
        import traceback
        error_details = traceback.format_exc()
        print(f"Error creating primary order: {str(e)}")
        print(f"Full traceback: {error_details}")
        print(f"Request data: {data}")
        
        return jsonify({
            'isSuccess': False,
            'message': f'Error creating primary order: {str(e)}',
            'errors': {'general': [str(e)]},
            'debug': error_details
        }), 500