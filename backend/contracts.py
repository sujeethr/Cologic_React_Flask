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
            COALESCE(bp.brand_price_list_id, 0) as discount_id,
            COALESCE(bc.contract_id, 0) as contract_id,
            b.brand_id,
            b.brand_name,
            cp.service_item_id,
            si.service_item_name as service_name,
            si.qty_agmt_reqd,
            sc.service_cat_name as category,
            
            -- Pricing Information
            COALESCE(bp.discount_perc, 0) as discount_perc,
            bp.from_date as discount_from,
            bp.to_date as discount_to,
            COALESCE(bp.approval_status, 'Standard Rate') as discount_status,
            bp.contract_reference as discount_reference,
            cp.rate as city_rate,
            
            -- Contract Information (for qty_agmt_reqd items)
            bc.committed_qty,
            bc.committed_rate,
            bc.from_date as contract_from,
            bc.to_date as contract_to,
            bc.is_active as contract_active,
            bc.contract_reference,
            bc.approval_status as contract_approval_status,
            
            -- Access Status (simplified - only check end date)
            CASE 
                WHEN si.qty_agmt_reqd = false THEN true
                WHEN si.qty_agmt_reqd = true AND bc.contract_id IS NOT NULL 
                     AND (bc.to_date IS NULL OR bc.to_date >= CURRENT_DATE) THEN true
                ELSE false 
            END as has_access,
            
            -- Contract active status (currently active vs future/past)
            CASE 
                WHEN bc.contract_id IS NOT NULL 
                     AND bc.from_date <= CURRENT_DATE 
                     AND (bc.to_date IS NULL OR bc.to_date >= CURRENT_DATE) THEN true
                ELSE false 
            END as contract_currently_active,
            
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
            AND bp.from_date <= CURRENT_DATE
            AND (bp.to_date IS NULL OR bp.to_date >= CURRENT_DATE)
        )
        LEFT JOIN LATERAL (
            SELECT bc.*
            FROM inventory.brand_contracts bc
            WHERE bc.service_item_id = cp.service_item_id
              AND bc.brand_id = b.brand_id
              AND (bc.to_date IS NULL OR bc.to_date >= CURRENT_DATE)
            ORDER BY 
              -- Prioritize current contracts, then future ones
              CASE 
                WHEN bc.from_date <= CURRENT_DATE AND (bc.to_date IS NULL OR bc.to_date >= CURRENT_DATE) THEN 1
                ELSE 2
              END,
              bc.from_date DESC
            LIMIT 1
        ) bc ON true
        WHERE cp.is_active = true
        AND (cp.to_date IS NULL OR cp.to_date >= CURRENT_DATE)
        {city_where_clause}
        AND {brand_where_clause}
        ORDER BY b.brand_name, c.city_name, si.qty_agmt_reqd DESC, si.service_item_name
    """)
    
    try:
        result = db.session.execute(query, query_params)
        brand_prices = []
        for row in result:
            # Calculate effective price based on access and contract rates
            city_rate = float(row.city_rate) if row.city_rate else 0.0
            discount_perc = float(row.discount_perc) if row.discount_perc else 0.0
            
            # Use contract rate if available, otherwise city rate with discount
            if row.qty_agmt_reqd and row.committed_rate and row.has_access:
                base_rate = float(row.committed_rate)
                effective_price = base_rate * (1 - discount_perc / 100) if base_rate > 0 else 0.0
            else:
                effective_price = city_rate * (1 - discount_perc / 100) if city_rate > 0 else 0.0
            
            brand_prices.append({
                'id': row.discount_id if row.discount_id > 0 else row.contract_id,
                'discount_id': row.discount_id,
                'contract_id': row.contract_id,
                'brand_id': row.brand_id,
                'brand_name': row.brand_name,
                'service_item_id': row.service_item_id,
                'service_name': row.service_name,
                'category': row.category,
                'qty_agmt_reqd': bool(row.qty_agmt_reqd),
                'has_access': bool(row.has_access),
                
                # Pricing fields
                'discount_perc': discount_perc,
                'city_rate': city_rate,
                'effective_price': round(effective_price, 2) if row.has_access else None,
                
                # Contract fields (for agreement-required items)
                'committed_qty': row.committed_qty,
                'committed_rate': float(row.committed_rate) if row.committed_rate else None,
                'contract_from': row.contract_from.isoformat() if row.contract_from else None,
                'contract_to': row.contract_to.isoformat() if row.contract_to else None,
                'contract_reference': row.contract_reference,
                'contract_active': bool(row.contract_active) if row.contract_active is not None else False,
                
                # Discount fields
                'from_date': row.discount_from.isoformat() if row.discount_from else None,
                'to_date': row.discount_to.isoformat() if row.discount_to else None,
                'approval_status': row.discount_status,
                'discount_reference': row.discount_reference,
                
                # Location fields
                'city_name': row.city_name,
                'city_id': row.city_id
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
        
        # Set default dates for new discount record
        from datetime import datetime, timedelta
        
        # Default from_date to tomorrow if not provided
        default_from_date = (datetime.now() + timedelta(days=1)).date()
        from_date = data.get('from_date', default_from_date)
        
        # Default to_date to 2030-03-31 if not provided
        default_to_date = '2030-03-31'
        to_date = data.get('to_date', default_to_date)
        
        # Get next brand_price_list_id since table doesn't have auto-increment
        max_id_query = text("SELECT COALESCE(MAX(brand_price_list_id), 0) + 1 FROM inventory.brandpricelist")
        next_id_result = db.session.execute(max_id_query)
        next_id = next_id_result.fetchone()[0]
        
        # Insert new brand discount record (always creates new, never updates)
        insert_query = text("""
            INSERT INTO inventory.brandpricelist 
            (brand_price_list_id, brand_id, service_item_id, discount_perc, from_date, to_date, 
             is_active, approval_status, contract_reference)
            VALUES (:brand_price_list_id, :brand_id, :service_item_id, :discount_perc, :from_date, 
                    :to_date, true, 'active', :contract_reference)
        """)
        
        db.session.execute(insert_query, {
            'brand_price_list_id': next_id,
            'brand_id': data['brand_id'],
            'service_item_id': data['service_item_id'],
            'discount_perc': discount_perc,
            'from_date': from_date,
            'to_date': to_date,
            'contract_reference': data.get('contract_reference', '')
        })
        
        new_id = next_id
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Brand discount created successfully',
            'data': {'id': new_id}
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 500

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

@contracts_bp.route('/brand-contracts', methods=['POST'])
@jwt_required()
def create_brand_contract():
    """Create/Activate a new brand contract for agreement-required services"""
    data = request.get_json()
    
    required_fields = ['brand_id', 'service_item_id', 'committed_qty']
    for field in required_fields:
        if not data.get(field):
            return jsonify({'success': False, 'message': f'Missing required field: {field}'}), 400
    
    try:
        # Validate that service item requires agreement
        service_check = text("""
            SELECT qty_agmt_reqd FROM inventory.serviceitems 
            WHERE service_item_id = :service_item_id
        """)
        service_result = db.session.execute(service_check, {'service_item_id': data['service_item_id']})
        service_row = service_result.fetchone()
        
        if not service_row or not service_row.qty_agmt_reqd:
            return jsonify({
                'success': False, 
                'message': 'This service does not require a contract agreement'
            }), 400
        
        # Check for existing active contract
        existing_check = text("""
            SELECT contract_id FROM inventory.brand_contracts 
            WHERE brand_id = :brand_id 
            AND service_item_id = :service_item_id 
            AND is_active = true
        """)
        existing_result = db.session.execute(existing_check, {
            'brand_id': data['brand_id'],
            'service_item_id': data['service_item_id']
        })
        
        if existing_result.fetchone():
            return jsonify({
                'success': False,
                'message': 'An active contract already exists for this brand and service'
            }), 400
        
        # Validate required date fields for contract activation
        if not data.get('from_date') or not data.get('to_date'):
            return jsonify({
                'success': False,
                'message': 'Contract activation requires both from_date and to_date'
            }), 400
        
        # Begin transaction for dual insert
        try:
            # 1. Create new contract record
            contract_query = text("""
                INSERT INTO inventory.brand_contracts 
                (brand_id, service_item_id, committed_qty, committed_rate, 
                 from_date, to_date, contract_reference, created_by)
                VALUES 
                (:brand_id, :service_item_id, :committed_qty, :committed_rate,
                 :from_date, :to_date, :contract_reference, :created_by)
                RETURNING contract_id
            """)
            
            contract_params = {
                'brand_id': data['brand_id'],
                'service_item_id': data['service_item_id'],
                'committed_qty': data['committed_qty'],
                'committed_rate': data.get('committed_rate'),
                'from_date': data['from_date'],
                'to_date': data['to_date'],
                'contract_reference': data.get('contract_reference'),
                'created_by': data.get('created_by', 1)  # TODO: Get from JWT
            }
            
            contract_result = db.session.execute(contract_query, contract_params)
            contract_id = contract_result.fetchone()[0]
            
            # 2. Create brandpricelist entry if discount is provided
            discount_id = None
            if data.get('discount_perc') and float(data['discount_perc']) > 0:
                discount_query = text("""
                    INSERT INTO inventory.brandpricelist 
                    (brand_id, service_item_id, discount_perc, from_date, to_date, 
                     is_active, approval_status, contract_reference)
                    VALUES (:brand_id, :service_item_id, :discount_perc, :from_date, 
                            :to_date, true, 'active', :contract_reference)
                    RETURNING brand_price_list_id
                """)
                
                discount_params = {
                    'brand_id': data['brand_id'],
                    'service_item_id': data['service_item_id'],
                    'discount_perc': float(data['discount_perc']),
                    'from_date': data['from_date'],
                    'to_date': data['to_date'],
                    'contract_reference': data.get('contract_reference', '')
                }
                
                discount_result = db.session.execute(discount_query, discount_params)
                discount_id = discount_result.fetchone()[0]
            
            db.session.commit()
            
            response_data = {
                'isSuccess': True,
                'message': 'Contract activated successfully',
                'data': {'contract_id': contract_id}
            }
            
            if discount_id:
                response_data['data']['discount_id'] = discount_id
                response_data['message'] += ' with discount applied'
            
            return jsonify(response_data)
            
        except Exception as inner_e:
            db.session.rollback()
            raise inner_e  # Re-raise to be caught by outer exception handler
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

@contracts_bp.route('/brand-contracts/<int:contract_id>/deactivate', methods=['PUT'])
@jwt_required()
def deactivate_brand_contract(contract_id):
    """Deactivate an existing brand contract"""
    try:
        # Update contract to end today (deactivate by setting to_date)
        update_query = text("""
            UPDATE inventory.brand_contracts 
            SET to_date = CURRENT_DATE - INTERVAL '1 day', updated_at = CURRENT_TIMESTAMP
            WHERE contract_id = :contract_id 
              AND (to_date IS NULL OR to_date >= CURRENT_DATE)
            RETURNING brand_id, service_item_id
        """)
        
        result = db.session.execute(update_query, {'contract_id': contract_id})
        updated_row = result.fetchone()
        
        if not updated_row:
            return jsonify({'isSuccess': False, 'message': 'Active contract not found'}), 404
        
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Contract deactivated successfully'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

@contracts_bp.route('/activate-contract', methods=['POST'])
@jwt_required()
def activate_contract():
    """Activate a new contract with dual table inserts"""
    data = request.get_json()
    
    # DEBUG: Log incoming payload
    print("=== ACTIVATE CONTRACT DEBUG ===")
    print(f"Received payload: {data}")
    print(f"Payload type: {type(data)}")
    if data:
        print(f"Payload keys: {list(data.keys())}")
        for key, value in data.items():
            print(f"  {key}: {value} (type: {type(value)})")
    print("==============================")
    
    # Validate required fields
    required_fields = ['brand_id', 'service_item_id', 'from_date', 'to_date', 
                      'committed_rate', 'committed_qty']
    
    for field in required_fields:
        if field not in data or data[field] is None:
            return jsonify({'success': False, 'message': f'Missing required field: {field}'}), 400
    
    # Validate dates
    try:
        from_date = datetime.strptime(data['from_date'], '%Y-%m-%d').date()
        to_date = datetime.strptime(data['to_date'], '%Y-%m-%d').date()
        
        if from_date >= to_date:
            return jsonify({'success': False, 'message': 'Contract end date must be after start date'}), 400
            
    except ValueError as e:
        return jsonify({'success': False, 'message': f'Invalid date format: {str(e)}'}), 400
    
    try:
        # Check for existing valid contract (only check end date)
        existing_check = text("""
            SELECT contract_id FROM inventory.brand_contracts 
            WHERE brand_id = :brand_id AND service_item_id = :service_item_id 
              AND (to_date IS NULL OR to_date >= CURRENT_DATE)
        """)
        
        result = db.session.execute(existing_check, {
            'brand_id': data['brand_id'],
            'service_item_id': data['service_item_id']
        })
        
        if result.fetchone():
            return jsonify({
                'success': False, 
                'message': 'An active contract already exists for this brand and service'
            }), 400
        
        # Insert new contract record
        contract_query = text("""
            INSERT INTO inventory.brand_contracts 
            (brand_id, service_item_id, from_date, to_date, committed_rate, 
             committed_qty, contract_reference, is_active, created_at)
            VALUES (:brand_id, :service_item_id, :from_date, :to_date, :committed_rate, 
                    :committed_qty, :contract_reference, true, NOW())
            RETURNING contract_id
        """)
        
        contract_result = db.session.execute(contract_query, {
            'brand_id': data['brand_id'],
            'service_item_id': data['service_item_id'],
            'from_date': from_date,
            'to_date': to_date,
            'committed_rate': data['committed_rate'],
            'committed_qty': data['committed_qty'],
            'contract_reference': data.get('contract_reference', '')
        })
        
        contract_id = contract_result.fetchone()[0]
        
        # Insert discount record if discount percentage is provided
        if data.get('discount_perc') and float(data['discount_perc']) > 0:
            effective_price = float(data['committed_rate']) * (1 - float(data['discount_perc']) / 100)
            
            # Check if discount record already exists
            existing_discount_check = text("""
                SELECT brand_price_list_id FROM inventory.brandpricelist 
                WHERE brand_id = :brand_id AND service_item_id = :service_item_id 
                AND from_date = :from_date AND to_date = :to_date
            """)
            
            discount_exists = db.session.execute(existing_discount_check, {
                'brand_id': data['brand_id'],
                'service_item_id': data['service_item_id'],
                'from_date': from_date,
                'to_date': to_date
            }).fetchone()
            
            if not discount_exists:
                # Get next brand_price_list_id since table doesn't have auto-increment
                max_id_query = text("SELECT COALESCE(MAX(brand_price_list_id), 0) + 1 FROM inventory.brandpricelist")
                next_id_result = db.session.execute(max_id_query)
                next_id = next_id_result.fetchone()[0]
                
                # Insert discount using existing brandpricelist columns
                discount_query = text("""
                    INSERT INTO inventory.brandpricelist 
                    (brand_price_list_id, brand_id, service_item_id, discount_perc, from_date, to_date, is_active, approval_status, contract_reference)
                    VALUES (:brand_price_list_id, :brand_id, :service_item_id, :discount_perc, :from_date, :to_date, true, 'active', :contract_reference)
                """)

                db.session.execute(discount_query, {
                    'brand_price_list_id': next_id,
                    'brand_id': data['brand_id'],
                    'service_item_id': data['service_item_id'],
                    'discount_perc': float(data['discount_perc']),
                    'from_date': from_date,
                    'to_date': to_date,
                    'contract_reference': data.get('contract_reference', '')
                })

                discount_id = next_id
        
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Contract activated successfully',
            'data': {'contract_id': contract_id}
        })
        
    except Exception as e:
        db.session.rollback()
        print(f"❌ ACTIVATE CONTRACT ERROR: {str(e)}")
        print(f"❌ Exception type: {type(e).__name__}")
        import traceback
        traceback.print_exc()
        return jsonify({'isSuccess': False, 'message': str(e)}), 500