from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from models import db
from sqlalchemy import text
from datetime import datetime

contracts_bp = Blueprint('contracts', __name__)

@contracts_bp.route('/city-prices', methods=['GET'])
@jwt_required()
def get_city_prices():
    """Get all active city price lists"""
    query = text("""
        SELECT 
            cp.city_price_list_id as id,
            cp.city_id,
            c.city_name,
            cp.service_item_id,
            si.service_item_name as service_name,
            sc.service_cat_name as category,
            cp.rate,
            cp.from_date,
            cp.to_date
        FROM inventory.citypricelist cp
        JOIN inventory.cities c ON cp.city_id = c.city_id
        JOIN inventory.serviceitems si ON cp.service_item_id = si.service_item_id
        LEFT JOIN inventory.servicecategories sc ON si.service_cat_id = sc.service_cat_id
        WHERE cp.is_active = true
        ORDER BY c.city_name, si.service_item_name
    """)
    
    try:
        result = db.session.execute(query)
        city_prices = []
        for row in result:
            city_prices.append({
                'id': row.id,
                'city_id': row.city_id,
                'city_name': row.city_name,
                'service_item_id': row.service_item_id,
                'service_name': row.service_name,
                'category': row.category,
                'rate': float(row.rate) if row.rate else 0.0,
                'from_date': row.from_date.isoformat() if row.from_date else None,
                'to_date': row.to_date.isoformat() if row.to_date else None
            })
        
        return jsonify({
            'success': True,
            'data': city_prices,
            'count': len(city_prices)
        })
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@contracts_bp.route('/brand-prices', methods=['GET'])
@jwt_required()
def get_brand_prices():
    """Get comprehensive brand price catalog with city-specific effective rates
    
    APPROACH: Shows ALL service items available in city pricelists for selected brands.
    - Starts with city pricelist (complete service catalog)
    - Cross joins with selected brands  
    - Left joins with brand-specific discounts where they exist
    - Returns complete catalog: standard rates + negotiated discounts
    """
    # Get query parameters for filtering
    brand_filters = request.args.getlist('brand_id')  # Support multiple brand IDs
    city_filter = request.args.get('city_id') 
    category_filter = request.args.get('category')
    
    # Build dynamic WHERE conditions
    where_conditions = []
    query_params = {}
    
    if brand_filters:
        # Handle multiple brand IDs
        brand_placeholders = ','.join([f':brand_filter_{i}' for i in range(len(brand_filters))])
        where_conditions.append(f'b.brand_id IN ({brand_placeholders})')
        for i, brand_id in enumerate(brand_filters):
            query_params[f'brand_filter_{i}'] = brand_id
        
    if category_filter:
        where_conditions.append('sc.service_cat_name = :category_filter')
        query_params['category_filter'] = category_filter
    
    # Build final WHERE clauses
    brand_where_clause = ' AND '.join(where_conditions) if where_conditions else '1=1'
    
    city_where_clause = ''
    if city_filter:
        city_where_clause = ' AND cp.city_id = :city_filter'
        query_params['city_filter'] = city_filter
    
    query = text(f"""
        SELECT 
            COALESCE(bp.brand_price_list_id, 0) as id,
            b.brand_id,
            b.brand_name,
            cp.service_item_id,
            si.service_item_name as service_name,
            sc.service_cat_name as category,
            COALESCE(bp.discount_perc, 0) as discount_perc,
            bp.from_date,
            bp.to_date,
            COALESCE(bp.approval_status, 'Standard Rate') as approval_status,
            bp.contract_reference,
            cp.rate as city_rate,
            c.city_name,
            cp.city_id
        FROM inventory.citypricelist cp
        JOIN inventory.cities c ON cp.city_id = c.city_id
        JOIN inventory.serviceitems si ON cp.service_item_id = si.service_item_id
        LEFT JOIN inventory.servicecategories sc ON si.service_cat_id = sc.service_cat_id
        CROSS JOIN inventory.brands b
        LEFT JOIN inventory.brandpricelist bp ON (
            bp.service_item_id = cp.service_item_id 
            AND bp.brand_id = b.brand_id
            AND bp.is_active = true
        )
        WHERE cp.is_active = true
        AND (cp.to_date IS NULL OR cp.to_date >= CURRENT_DATE)
        {city_where_clause}
        AND {brand_where_clause}
        ORDER BY b.brand_name, c.city_name, si.service_item_name
    """)
    
    try:
        result = db.session.execute(query, query_params)
        brand_prices = []
        for row in result:
            # Calculate effective price
            city_rate = float(row.city_rate) if row.city_rate else 0.0
            discount_perc = float(row.discount_perc) if row.discount_perc else 0.0
            effective_price = city_rate * (1 - discount_perc / 100) if city_rate > 0 else 0.0
            
            brand_prices.append({
                'id': row.id,
                'brand_id': row.brand_id,
                'brand_name': row.brand_name,
                'service_item_id': row.service_item_id,
                'service_name': row.service_name,
                'category': row.category,
                'discount_perc': discount_perc,
                'city_rate': city_rate,
                'effective_price': round(effective_price, 2),
                'city_name': row.city_name,
                'city_id': row.city_id,
                'from_date': row.from_date.isoformat() if row.from_date else None,
                'to_date': row.to_date.isoformat() if row.to_date else None,
                'approval_status': row.approval_status,
                'contract_reference': row.contract_reference
            })
        
        return jsonify({
            'success': True,
            'data': brand_prices,
            'count': len(brand_prices)
        })
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@contracts_bp.route('/contracts', methods=['GET'])
@jwt_required()
def get_contracts():
    """Get active contracts (brand price lists with current validity)"""
    query = text("""
        SELECT 
            bp.brand_price_list_id as id,
            b.brand_name,
            si.service_item_name as service_name,
            sc.service_cat_name as category,
            bp.discount_perc,
            bp.from_date,
            bp.to_date,
            bp.approval_status,
            bp.contract_reference
        FROM inventory.brandpricelist bp
        JOIN inventory.brands b ON bp.brand_id = b.brand_id
        JOIN inventory.serviceitems si ON bp.service_item_id = si.service_item_id
        LEFT JOIN inventory.servicecategories sc ON si.service_cat_id = sc.service_cat_id
        WHERE bp.is_active = true 
        AND bp.approval_status = 'active'
        AND bp.from_date <= CURRENT_DATE 
        AND (bp.to_date IS NULL OR bp.to_date >= CURRENT_DATE)
        ORDER BY b.brand_name, bp.to_date, si.service_item_name
    """)
    
    try:
        result = db.session.execute(query)
        contracts = []
        for row in result:
            contracts.append({
                'id': row.id,
                'brand_name': row.brand_name,
                'service_name': row.service_name,
                'category': row.category,
                'discount_perc': float(row.discount_perc) if row.discount_perc else 0.0,
                'from_date': row.from_date.isoformat() if row.from_date else None,
                'to_date': row.to_date.isoformat() if row.to_date else None,
                'approval_status': row.approval_status,
                'contract_reference': row.contract_reference
            })
        
        return jsonify({
            'success': True,
            'data': contracts,
            'count': len(contracts)
        })
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)}), 500

@contracts_bp.route('/dropdown/service-categories', methods=['GET'])
@jwt_required()
def get_service_categories():
    """Get service categories for dropdown selection"""
    try:
        query = text("""
            SELECT 
                service_cat_id as "Key",
                service_cat_name as "Value"
            FROM inventory.servicecategories
            WHERE is_active = true
            ORDER BY service_cat_name
        """)
        
        result = db.session.execute(query)
        categories = []
        for row in result:
            categories.append({
                'Key': str(row.Key),
                'Value': row.Value
            })
        
        return jsonify({
            'isSuccess': True,
            'data': categories,
            'count': len(categories)
        })
    except Exception as e:
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

@contracts_bp.route('/city-prices', methods=['POST'])
@jwt_required()
def create_city_price():
    """Create new city price (for duplicate functionality)"""
    try:
        data = request.get_json()
        
        # Validate required fields
        required_fields = ['city_id', 'service_item_id', 'rate', 'from_date']
        for field in required_fields:
            if field not in data or not data[field]:
                return jsonify({
                    'isSuccess': False, 
                    'message': f'Missing required field: {field}'
                }), 400
        
        # Insert new city price record (ID will be auto-generated)
        insert_query = text("""
            INSERT INTO inventory.citypricelist 
            (city_id, city_name, service_item_id, service_item_name, rate, from_date, to_date, is_active)
            VALUES (:city_id, :city_name, :service_item_id, :service_item_name, :rate, :from_date, :to_date, true)
            RETURNING city_price_list_id
        """)
        
        params = {
            'city_id': data['city_id'],
            'city_name': data.get('city_name', ''),
            'service_item_id': data['service_item_id'],
            'service_item_name': data.get('service_item_name', ''),
            'rate': data['rate'],
            'from_date': data['from_date'],
            'to_date': data.get('to_date') if data.get('to_date') else None
        }
        
        result = db.session.execute(insert_query, params)
        
        new_id = result.fetchone()[0]
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'City price created successfully',
            'data': {'id': new_id}
        })
        
    except Exception as e:
        db.session.rollback()
        print(f"Error creating city price: {str(e)}")
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

@contracts_bp.route('/city-prices/<int:price_id>', methods=['PUT'])
@jwt_required()
def update_city_price(price_id):
    """Update existing city price"""
    try:
        data = request.get_json()
        
        # Update city price record
        update_query = text("""
            UPDATE inventory.citypricelist 
            SET rate = :rate,
                from_date = :from_date,
                to_date = :to_date,
                updated_at = CURRENT_TIMESTAMP
            WHERE city_price_list_id = :price_id
        """)
        
        result = db.session.execute(update_query, {
            'price_id': price_id,
            'rate': data['rate'],
            'from_date': data.get('from_date'),
            'to_date': data.get('to_date')
        })
        
        if result.rowcount == 0:
            return jsonify({'isSuccess': False, 'message': 'City price not found'}), 404
            
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'City price updated successfully'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

@contracts_bp.route('/brand-prices', methods=['POST'])
@jwt_required()
def create_brand_price():
    """Create new brand-specific discount"""
    try:
        data = request.get_json()
        
        # Validate required fields
        required_fields = ['brand_id', 'service_item_id', 'discount_perc', 'from_date']
        for field in required_fields:
            if field not in data or data[field] is None:
                return jsonify({
                    'isSuccess': False, 
                    'message': f'Missing required field: {field}'
                }), 400
        
        # Validate discount percentage (0-100%)
        discount_perc = float(data['discount_perc'])
        if discount_perc < 0 or discount_perc > 100:
            return jsonify({
                'isSuccess': False,
                'message': 'Discount percentage must be between 0 and 100'
            }), 400
        
        # Insert new brand discount record
        insert_query = text("""
            INSERT INTO inventory.brandpricelist 
            (brand_id, service_item_id, discount_perc, from_date, to_date, 
             is_active, approval_status, contract_reference)
            VALUES (:brand_id, :service_item_id, :discount_perc, :from_date, 
                    :to_date, true, 'active', :contract_reference)
            RETURNING brand_price_list_id
        """)
        
        result = db.session.execute(insert_query, {
            'brand_id': data['brand_id'],
            'service_item_id': data['service_item_id'],
            'discount_perc': discount_perc,
            'from_date': data['from_date'],
            'to_date': data.get('to_date'),
            'contract_reference': data.get('contract_reference', '')
        })
        
        new_id = result.fetchone()[0]
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Brand discount created successfully',
            'data': {'id': new_id}
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

@contracts_bp.route('/brand-prices/<int:price_id>', methods=['PUT'])
@jwt_required()
def update_brand_price(price_id):
    """Update existing brand discount"""
    try:
        data = request.get_json()
        
        # Validate discount percentage if provided
        if 'discount_perc' in data:
            discount_perc = float(data['discount_perc'])
            if discount_perc < 0 or discount_perc > 100:
                return jsonify({
                    'isSuccess': False,
                    'message': 'Discount percentage must be between 0 and 100'
                }), 400
        
        # Update brand discount record
        update_query = text("""
            UPDATE inventory.brandpricelist 
            SET discount_perc = COALESCE(:discount_perc, discount_perc),
                to_date = :to_date,
                contract_reference = COALESCE(:contract_reference, contract_reference)
            WHERE brand_price_list_id = :price_id
        """)
        
        result = db.session.execute(update_query, {
            'price_id': price_id,
            'discount_perc': data.get('discount_perc'),
            'to_date': data.get('to_date'),
            'contract_reference': data.get('contract_reference')
        })
        
        if result.rowcount == 0:
            return jsonify({'isSuccess': False, 'message': 'Brand discount not found'}), 404
            
        db.session.commit()
        return jsonify({'isSuccess': True, 'message': 'Brand discount updated successfully'})
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': str(e)}), 500