from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from models import db, PrimaryOrder, PrimaryOrderDetail, Brand, Store, Product, Warehouse, Inventory, City
from sqlalchemy import text, func
from datetime import datetime, UTC, timedelta, date
import uuid

primary_orders_bp = Blueprint('primary_orders', __name__)

def get_next_primary_order_id():
    """Generate next sequential primary_order_id"""
    try:
        # Use SQLAlchemy query to get max ID safely
        max_id = db.session.query(func.max(PrimaryOrder.primary_order_id)).scalar() or 0
        return max_id + 1
    except Exception as e:
        print(f"Error generating primary_order_id: {e}")
        # Fallback to 1 if no records exist
        return 1

def get_next_primary_order_detail_id():
    """Generate next sequential primary_order_detail_id"""
    try:
        # Use SQLAlchemy query to get max ID safely
        max_id = db.session.query(func.max(PrimaryOrderDetail.primary_order_detail_id)).scalar() or 0
        return max_id + 1
    except Exception as e:
        print(f"Error generating primary_order_detail_id: {e}")
        # Fallback to 1 if no records exist
        return 1

def generate_sequential_order_number():
    """Generate sequential order number in format P-001, P-002, etc."""
    try:
        # Get all order numbers that match P-XXX pattern and sort them
        orders = db.session.query(PrimaryOrder.order_number).filter(
            PrimaryOrder.order_number.like('P-%')
        ).all()
        
        if orders:
            # Extract numeric parts and find the highest
            max_num = 0
            for order in orders:
                try:
                    # Extract number part after P-
                    num_part = order.order_number.split('-')[1]
                    current_num = int(num_part)
                    max_num = max(max_num, current_num)
                except (IndexError, ValueError):
                    continue
            next_num = max_num + 1
        else:
            # Start from 1 if no orders exist
            next_num = 1
            
        return f"P-{next_num:03d}"  # Format as P-001, P-002, etc.
    except Exception as e:
        print(f"Error generating order number: {e}")
        # Fallback to simple sequential numbering
        order_count = db.session.query(PrimaryOrder).count()
        return f"P-{order_count + 1:03d}"

def get_warehouse_mapping(brand_id, city_name):
    """Get origin and destination warehouse IDs based on brand and city"""
    try:
        # Brand's (partner) warehouse = origin: the brand's warehouse in the order's city (an active = already used one
        # first), else its active one elsewhere. A pickup makes it used, so it is marked active (sync rule ETL05 agrees).
        origin_row = db.session.execute(db.text("""
            SELECT w.warehouse_id, w.active FROM inventory.warehouses w
              LEFT JOIN inventory.cities c ON c.city_id = w.warehouse_parent_city_id
             WHERE w.brand_id = :b AND w.wh_type = 'partner'
             ORDER BY COALESCE(c.city_name = :city, false) DESC, w.active DESC, w.warehouse_id
             LIMIT 1"""), {'b': brand_id, 'city': city_name}).first()
        origin_warehouse = Warehouse.query.get(origin_row[0]) if origin_row else None
        if origin_row and not origin_row[1]:
            db.session.execute(db.text('UPDATE inventory.warehouses SET active = true WHERE warehouse_id = :w'),
                               {'w': origin_row[0]})
        
        # Get our own warehouse in the city (destination) - own warehouse in the city
        destination_warehouse = Warehouse.query.join(
            City, Warehouse.warehouse_parent_city_id == City.city_id
        ).filter(
            City.city_name == city_name,
            Warehouse.wh_type == 'own'
        ).first()
        
        origin_wh_id = origin_warehouse.warehouse_id if origin_warehouse else None
        destination_wh_id = destination_warehouse.warehouse_id if destination_warehouse else None
        
        print(f"Warehouse mapping for brand {brand_id} to {city_name}: origin={origin_wh_id}, destination={destination_wh_id}")
        
        return origin_wh_id, destination_wh_id
    except Exception as e:
        print(f"Error getting warehouse mapping: {e}")
        return None, None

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
        
        # Build query with joins to get brand names and city from warehouse.
        # City comes from the warehouse's city_id.
        destination_city = City.city_name
        query = db.session.query(
            PrimaryOrder,
            Brand.brand_name,
            Brand.active.label('brand_active'),
            destination_city.label('destination_city')
        ).outerjoin(
            Brand, PrimaryOrder.primary_order_brand_id == Brand.brand_id
        ).outerjoin(
            Warehouse, PrimaryOrder.destination_wh_id == Warehouse.warehouse_id
        ).outerjoin(
            City, Warehouse.warehouse_parent_city_id == City.city_id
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
            from services import statuses
            status_id = statuses.id_for_label('primary', status)
            if status_id is not None:
                query = query.filter(PrimaryOrder.status_id == status_id)
            
        if city and city != 'All':
            query = query.filter(destination_city.ilike(f'%{city}%'))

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
                'status': 'status_id',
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
            city_name = (warehouse.warehouse_parent_city if warehouse else None) or 'Unknown City'
        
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

        try:
            # Generate auto-incremented primary_order_id
            primary_order_id = get_next_primary_order_id()
            
            # Generate sequential order number (P-001, P-002, etc.)
            order_number = generate_sequential_order_number()
            
            # Get warehouse mapping based on brand and city
            origin_wh_id, destination_wh_id = get_warehouse_mapping(data['brand_id'], data['city'])
            
            # Validate warehouse mapping
            if not origin_wh_id:
                return jsonify({
                    'isSuccess': False,
                    'message': f'No origin warehouse found for brand {data["brand_id"]}',
                    'errors': {'brand_id': ['Brand warehouse not found']}
                }), 400
                
            if not destination_wh_id:
                return jsonify({
                    'isSuccess': False,
                    'message': f'No destination warehouse found for city {data["city"]}',
                    'errors': {'city': ['City warehouse not found']}
                }), 400
            
            # Create primary order with auto-generated ID
            primary_order = PrimaryOrder(
                primary_order_id=primary_order_id,
                primary_order_brand_id=data['brand_id'],
                primary_order_planned_date=datetime.fromisoformat(data['planned_date'].replace('Z', '')) if data.get('planned_date') else datetime.now(),
                primary_order_booking_date=datetime.fromisoformat(data['order_date'].replace('Z', '')) if data.get('order_date') else datetime.now(),
                primary_order_status='Accepted',
                status_id=20,  # services/statuses.py ACCEPTED (no upload flow for primary orders yet)
                order_number=order_number,
                order_type_id=1,
                order_type_name='Primary Transport Required' if data.get('primary_transport_required', False) else 'Direct to warehouse',
                primary_movement_type='Inward',
                origin_wh_id=origin_wh_id,
                destination_wh_id=destination_wh_id
            )
            
            db.session.add(primary_order)
            
            # Calculate total quantity and create line items
            total_qty = 0
            created_details = []
            
            # Create line items with auto-generated detail IDs
            for line_number, item_data in enumerate(line_items, 1):
                if not item_data.get('product_id') or not item_data.get('planned_qty'):
                    continue
                
                # Generate auto-incremented detail ID
                detail_id = get_next_primary_order_detail_id()
                    
                detail = PrimaryOrderDetail(
                    primary_order_detail_id=detail_id,
                    primary_order_id=primary_order_id,
                    product_id=item_data['product_id'],
                    planned_qty=item_data['planned_qty'],
                    batch_code=item_data.get('batch_code', '0'),
                    mfg_date=datetime.strptime(item_data['mfg_date'], '%Y-%m-%d').date() if item_data.get('mfg_date') else None,
                    exp_date=datetime.strptime(item_data['exp_date'], '%Y-%m-%d').date() if item_data.get('exp_date') else None
                )
                
                db.session.add(detail)
                created_details.append((detail, line_number))
                total_qty += item_data['planned_qty']
            
            # Update total quantity
            primary_order.primary_order_total_qty = total_qty

            # Order journal: "booked from <origin warehouse> to <destination warehouse>" (as in the live system)
            from services import order_journal
            origin_wh = Warehouse.query.get(origin_wh_id) if origin_wh_id else None
            dest_wh = Warehouse.query.get(destination_wh_id) if destination_wh_id else None
            order_journal.primary_booked(primary_order_id,
                                         origin_wh.warehouse_name if origin_wh else origin_wh_id,
                                         dest_wh.warehouse_name if dest_wh else destination_wh_id)

            # Commit transaction
            db.session.commit()
            
            print(f"✅ Created primary order {order_number} (ID: {primary_order_id}) with {len(created_details)} line items")
            
        except Exception as e:
            db.session.rollback()
            raise e
        
        # Prepare response with created order data
        brand_name = ''
        warehouse_name = ''
        if primary_order.primary_order_brand_id:
            brand = Brand.query.get(primary_order.primary_order_brand_id)
            brand_name = brand.brand_name if brand else f'Brand {primary_order.primary_order_brand_id}'
        
        if primary_order.destination_wh_id:
            warehouse = Warehouse.query.get(primary_order.destination_wh_id)
            warehouse_name = warehouse.warehouse_parent_city if warehouse else data.get('city', '')
        
        order_dict = primary_order.to_dict(brand_name=brand_name, warehouse_name=warehouse_name)
        order_dict['details'] = []
        
        # Add line items with proper line numbers and product names
        for (detail, line_number), item_data in zip(created_details, line_items):
            product_name = item_data.get('product_name', f'Product {detail.product_id}')
            if detail.product_id:
                product = Product.query.get(detail.product_id)
                product_name = product.product_name if product else product_name
            
            detail_dict = detail.to_dict(product_name=product_name)
            detail_dict['line_number'] = line_number
            order_dict['details'].append(detail_dict)
        
        return jsonify({
            'isSuccess': True,
            'data': order_dict,
            'message': f'Primary order {order_number} created successfully with {len(created_details)} line items'
        }), 201
        
    except Exception as e:
        db.session.rollback()
        import traceback
        error_details = traceback.format_exc()
        print(f"❌ Error creating primary order: {str(e)}")
        print(f"Full traceback: {error_details}")
        if 'data' in locals():
            print(f"Request data: {data}")
        
        return jsonify({
            'isSuccess': False,
            'message': f'Error creating primary order: {str(e)}',
            'errors': {'general': [str(e)]},
            'debug': error_details
        }), 500


@primary_orders_bp.route('/primary-orders/<int:order_id>', methods=['PUT'])
def update_primary_order(order_id):
    """Update an existing primary order"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'isSuccess': False,
                'message': 'No data provided',
                'errors': {'general': ['Request body is required']}
            }), 400
        
        # Find the existing order
        primary_order = PrimaryOrder.query.filter_by(primary_order_id=order_id).first()
        if not primary_order:
            return jsonify({
                'isSuccess': False,
                'message': f'Primary order with ID {order_id} not found',
                'errors': {'order_id': ['Order not found']}
            }), 404
        
        # Validate line items
        line_items = data.get('line_items', [])
        if not line_items:
            return jsonify({
                'isSuccess': False,
                'message': 'At least one line item is required',
                'errors': {'line_items': ['Line items are required']}
            }), 400
        
        # Update order fields
        if 'brand_id' in data:
            primary_order.primary_order_brand_id = data['brand_id']
        
        if 'planned_date' in data:
            primary_order.primary_order_planned_date = datetime.fromisoformat(data['planned_date'].replace('Z', ''))
        
        if 'order_date' in data:
            primary_order.primary_order_booking_date = datetime.fromisoformat(data['order_date'].replace('Z', ''))
        
        # Always update booking date to current time when editing
        primary_order.primary_order_booking_date = datetime.now()
        
        if 'primary_transport_required' in data:
            primary_order.order_type_name = 'Primary Transport Required' if data['primary_transport_required'] else 'Direct to warehouse'
        
        # Update warehouse mapping if brand or city changed
        if 'brand_id' in data and 'city' in data:
            origin_wh_id, destination_wh_id = get_warehouse_mapping(data['brand_id'], data['city'])
            if origin_wh_id:
                primary_order.origin_wh_id = origin_wh_id
            if destination_wh_id:
                primary_order.destination_wh_id = destination_wh_id
        
        # Delete existing line items
        PrimaryOrderDetail.query.filter_by(primary_order_id=order_id).delete()
        
        # Create updated line items
        total_qty = 0
        updated_details = []
        
        for line_number, item_data in enumerate(line_items, 1):
            if not item_data.get('product_id') or not item_data.get('planned_qty'):
                continue
            
            # Generate new detail ID for updated items
            detail_id = get_next_primary_order_detail_id()
                
            detail = PrimaryOrderDetail(
                primary_order_detail_id=detail_id,
                primary_order_id=order_id,
                product_id=item_data['product_id'],
                planned_qty=item_data['planned_qty'],
                batch_code=item_data.get('batch_code'),
                mfg_date=datetime.fromisoformat(item_data['mfg_date']) if item_data.get('mfg_date') else None,
                exp_date=datetime.fromisoformat(item_data['exp_date']) if item_data.get('exp_date') else None
            )
            
            db.session.add(detail)
            total_qty += item_data['planned_qty']
            updated_details.append((detail, line_number))
        
        # Update total quantity
        primary_order.primary_order_total_qty = total_qty
        
        # Save all changes
        db.session.commit()
        
        # Prepare response data
        order_dict = primary_order.to_dict()
        order_dict['details'] = []
        for detail, line_num in updated_details:
            detail_dict = detail.to_dict()
            detail_dict['line_number'] = line_num
            order_dict['details'].append(detail_dict)
        
        return jsonify({
            'isSuccess': True,
            'data': order_dict,
            'message': f'Primary order {primary_order.order_number} updated successfully with {len(updated_details)} line items'
        }), 200
        
    except Exception as e:
        db.session.rollback()
        import traceback
        error_details = traceback.format_exc()
        print(f"❌ Error updating primary order: {str(e)}")
        print(f"Full traceback: {error_details}")
        
        return jsonify({
            'isSuccess': False,
            'message': f'Error updating primary order: {str(e)}',
            'errors': {'general': [str(e)]},
            'debug': error_details
        }), 500