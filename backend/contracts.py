from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required
from models import db
from sqlalchemy import text
from datetime import datetime, date, timedelta

def _create_brand_discount(brand_id, service_item_id, city_id, discount_perc, from_date, to_date=None, contract_reference='', session=None, edit_existing=True):
    """
    Internal function to create city-specific brand discount record with temporal data management
    
    Logic:
    1. Close existing active record (set to_date = new from_date)  
    2. Create new active record (from_date = input, to_date = 2030-03-31)
    
    Args:
        brand_id: Brand ID
        service_item_id: Service item ID
        city_id: City ID (for city-specific discounts)
        discount_perc: Discount percentage (0-100)
        from_date: Start date for new discount
        to_date: End date (defaults to 2030-03-31 if None)
        contract_reference: Optional contract reference
        session: Database session (for transaction control)
    
    Returns:
        int: new brand_price_list_id
        
    Raises:
        ValueError: Invalid input parameters
        Exception: Database operation errors
    """
    
    # Use provided session or default
    db_session = session or db.session
    
    # Validation
    if not all([brand_id, service_item_id, city_id]) or discount_perc < 0 or discount_perc > 100:
        raise ValueError("Invalid parameters")
    
    # Parse dates
    if isinstance(from_date, str):
        from_date = datetime.strptime(from_date, '%Y-%m-%d').date()
    
    # Default to_date if not provided
    if to_date is None:
        to_date = '2030-03-31'
    elif isinstance(to_date, str):
        to_date = datetime.strptime(to_date, '%Y-%m-%d').date()
    
    try:
        # STEP 0: Check for existing scheduled discount (future record with to_date = 2030-03-31)
        if edit_existing:
            print(f"🔍 _create_brand_discount: Looking for existing scheduled discount")
            print(f"🔍 Parameters: brand_id={brand_id}, service_item_id={service_item_id}, city_id={city_id}, from_date={from_date}")
            
            # Debug: Show ALL brandpricelist records for this combination
            debug_query = text("""
                SELECT brand_price_list_id, from_date, to_date, discount_perc
                FROM inventory.brandpricelist 
                WHERE brand_id = :brand_id AND service_item_id = :service_item_id AND city_id = :city_id
                ORDER BY from_date ASC
            """)
            debug_result = db_session.execute(debug_query, {
                'brand_id': brand_id,
                'service_item_id': service_item_id,
                'city_id': city_id
            })
            print(f"🔍 ALL brandpricelist records for brand={brand_id}, service={service_item_id}, city={city_id}:")
            for record in debug_result:
                print(f"    ID: {record.brand_price_list_id}, from: {record.from_date}, to: {record.to_date}, discount: {record.discount_perc}%")
            
            # Find the most relevant scheduled discount to update
            # Priority: Current active discount > Nearest future discount
            scheduled_query = text("""
                SELECT brand_price_list_id, from_date, to_date 
                FROM inventory.brandpricelist 
                WHERE brand_id = :brand_id 
                  AND service_item_id = :service_item_id 
                  AND city_id = :city_id
                  AND to_date = '2030-03-31'
                ORDER BY 
                    CASE 
                        WHEN from_date <= CURRENT_DATE THEN 0  -- Current active discount (highest priority)
                        WHEN from_date > CURRENT_DATE THEN 1   -- Future discount (lower priority)
                    END,
                    from_date ASC  -- Earliest date within each priority group
                LIMIT 1
            """)
            
            scheduled_record = db_session.execute(scheduled_query, {
                'brand_id': brand_id,
                'service_item_id': service_item_id,
                'city_id': city_id
            }).fetchone()
            
            print(f"🔍 Found scheduled record: {scheduled_record}")
            if scheduled_record:
                print(f"🔍 Existing record ID: {scheduled_record.brand_price_list_id}, from_date: {scheduled_record.from_date}")
            
            if scheduled_record:
                # Update existing scheduled record instead of creating new
                update_scheduled_query = text("""
                    UPDATE inventory.brandpricelist 
                    SET discount_perc = :discount_perc,
                        from_date = :from_date,
                        contract_reference = :contract_reference,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE brand_price_list_id = :brand_price_list_id
                """)
                
                db_session.execute(update_scheduled_query, {
                    'brand_price_list_id': scheduled_record.brand_price_list_id,
                    'discount_perc': discount_perc,
                    'from_date': from_date,
                    'contract_reference': contract_reference
                })
                
                # Update to_date of previous record to new from_date - 1
                from_date_obj = datetime.strptime(str(from_date), '%Y-%m-%d').date() if isinstance(from_date, str) else from_date
                previous_to_date = from_date_obj - timedelta(days=1)
                
                close_previous_query = text("""
                    UPDATE inventory.brandpricelist 
                    SET to_date = :new_to_date
                    WHERE brand_id = :brand_id 
                      AND service_item_id = :service_item_id 
                      AND city_id = :city_id
                      AND from_date < :from_date
                      AND (to_date IS NULL OR to_date >= :from_date)
                      AND brand_price_list_id != :excluded_id
                """)
                
                db_session.execute(close_previous_query, {
                    'brand_id': brand_id,
                    'service_item_id': service_item_id,
                    'city_id': city_id,
                    'from_date': from_date,
                    'new_to_date': previous_to_date,
                    'excluded_id': scheduled_record.brand_price_list_id
                })
                
                return scheduled_record.brand_price_list_id
        
        # STEP 1: Close existing active record (update to_date) - only if not updated above
        from_date_obj = datetime.strptime(str(from_date), '%Y-%m-%d').date() if isinstance(from_date, str) else from_date
        previous_to_date = from_date_obj - timedelta(days=1)
        
        close_existing_query = text("""
            UPDATE inventory.brandpricelist 
            SET to_date = :new_to_date
            WHERE brand_id = :brand_id 
              AND service_item_id = :service_item_id 
              AND city_id = :city_id
              AND (to_date IS NULL OR to_date >= CURRENT_DATE)
              AND from_date < :from_date
        """)
        
        db_session.execute(close_existing_query, {
            'brand_id': brand_id,
            'service_item_id': service_item_id,
            'city_id': city_id,
            'from_date': from_date,
            'new_to_date': previous_to_date
        })
        
        # STEP 2: Get next ID
        max_id_query = text("SELECT COALESCE(MAX(brand_price_list_id), 0) + 1 FROM inventory.brandpricelist")
        next_id = db_session.execute(max_id_query).fetchone()[0]
        
        # STEP 3: Create new active record
        insert_query = text("""
            INSERT INTO inventory.brandpricelist 
            (brand_price_list_id, brand_id, service_item_id, city_id, discount_perc, 
             from_date, to_date, contract_reference)
            VALUES (:brand_price_list_id, :brand_id, :service_item_id, :city_id, :discount_perc,
                    :from_date, :to_date, :contract_reference)
        """)
        
        db_session.execute(insert_query, {
            'brand_price_list_id': next_id,
            'brand_id': brand_id,
            'service_item_id': service_item_id,
            'city_id': city_id,
            'discount_perc': float(discount_perc),
            'from_date': from_date,
            'to_date': to_date,
            'contract_reference': contract_reference
        })
        
        return next_id
        
    except Exception as e:
        raise Exception(f"Failed to create brand discount: {str(e)}")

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
            'isSuccess': True,
            'data': city_prices,
            'count': len(city_prices)
        })
    except Exception as e:
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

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
            'Standard Rate' as discount_status,
            bp.contract_reference as discount_reference,
            cp.rate as city_rate,
            
            -- Future Discount Information
            COALESCE(bp_future.discount_perc, 0) as future_discount_perc,
            bp_future.from_date as future_discount_from,
            bp_future.to_date as future_discount_to,
            bp_future.contract_reference as future_discount_reference,
            
            -- Contract Information (for qty_agmt_reqd items)
            bc.committed_qty,
            bc.committed_rate,
            bc.from_date as contract_from,
            bc.to_date as contract_to,
            bc.contract_reference,
            bc.approval_status as contract_approval_status,
            bc.city_id as contract_city_id,
            
            -- Access Status (contract exists and hasn't expired)
            CASE 
                WHEN si.qty_agmt_reqd = false THEN true
                WHEN si.qty_agmt_reqd = true AND bc.contract_id IS NOT NULL 
                     AND (bc.to_date IS NULL OR bc.to_date >= CURRENT_DATE) THEN true
                ELSE false 
            END as has_access,
            
            -- Contract active status (same logic as has_access for consistency)
            CASE 
                WHEN bc.contract_id IS NOT NULL 
                     AND (bc.to_date IS NULL OR bc.to_date >= CURRENT_DATE) THEN true
                ELSE false 
            END as contract_active,
            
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
            AND bp.city_id = cp.city_id
            AND bp.from_date <= CURRENT_DATE
            AND (bp.to_date IS NULL OR bp.to_date >= CURRENT_DATE)
        )
        LEFT JOIN LATERAL (
            SELECT bp_fut.*
            FROM inventory.brandpricelist bp_fut
            WHERE bp_fut.service_item_id = cp.service_item_id
              AND bp_fut.brand_id = b.brand_id
              AND bp_fut.city_id = cp.city_id
              AND bp_fut.from_date > CURRENT_DATE
            ORDER BY bp_fut.from_date ASC
            LIMIT 1
        ) bp_future ON true
        LEFT JOIN LATERAL (
            SELECT bc.*
            FROM inventory.brand_contracts bc
            WHERE bc.service_item_id = cp.service_item_id
              AND bc.brand_id = b.brand_id
              AND bc.city_id = cp.city_id
              AND (bc.to_date IS NULL OR bc.to_date >= CURRENT_DATE)
            ORDER BY 
              -- Order by most recent contract first (all valid contracts treated equally)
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
                'contract_city_id': row.contract_city_id,
                
                # Discount fields
                'from_date': row.discount_from.isoformat() if row.discount_from else None,
                'to_date': row.discount_to.isoformat() if row.discount_to else None,
                'approval_status': row.discount_status,
                'discount_reference': row.discount_reference,
                
                # Future Discount fields
                'future_discount_perc': float(row.future_discount_perc) if row.future_discount_perc else 0.0,
                'future_from_date': row.future_discount_from.isoformat() if row.future_discount_from else None,
                'future_to_date': row.future_discount_to.isoformat() if row.future_discount_to else None,
                'future_discount_reference': row.future_discount_reference,
                
                # Location fields
                'city_name': row.city_name,
                'city_id': row.city_id
            })
        
        return jsonify({
            'isSuccess': True,
            'data': brand_prices,
            'count': len(brand_prices)
        })
    except Exception as e:
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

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
            bp.contract_reference
        FROM inventory.brandpricelist bp
        JOIN inventory.brands b ON bp.brand_id = b.brand_id
        JOIN inventory.serviceitems si ON bp.service_item_id = si.service_item_id
        LEFT JOIN inventory.servicecategories sc ON si.service_cat_id = sc.service_cat_id
        WHERE bp.from_date <= CURRENT_DATE 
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
                'contract_reference': row.contract_reference
            })
        
        return jsonify({
            'isSuccess': True,
            'data': contracts,
            'count': len(contracts)
        })
    except Exception as e:
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

@contracts_bp.route('/service-categories', methods=['GET'])
@jwt_required()
def get_service_categories():
    """Get service categories - supports both dropdown and full data formats"""
    try:
        # Check if this is a dropdown request
        format_type = request.args.get('format', 'full')
        
        if format_type == 'dropdown':
            # Dropdown format for filters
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
        else:
            # Full format for management UI
            query = text("""
                SELECT 
                    service_cat_id as id,
                    service_cat_name as name,
                    description,
                    is_active,
                    created_at
                FROM inventory.servicecategories 
                WHERE is_active = true
                ORDER BY service_cat_name
            """)
            
            result = db.session.execute(query)
            categories = []
            for row in result:
                categories.append({
                    'id': row.id,
                    'name': row.name,
                    'description': row.description,
                    'is_active': row.is_active,
                    'created_at': row.created_at.isoformat() if row.created_at else None
                })
        
        return jsonify({
            'isSuccess': True,
            'data': categories,
            'count': len(categories)
        })
    except Exception as e:
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

# Maintain backward compatibility for dropdown endpoint
@contracts_bp.route('/dropdown/service-categories', methods=['GET'])
@jwt_required()
def get_service_categories_dropdown_compat():
    """Backward compatibility endpoint for dropdown selection"""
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

@contracts_bp.route('/check-brand-service-cities/<int:brand_id>/<int:service_id>', methods=['GET'])
@jwt_required()
def check_brand_service_cities(brand_id, service_id):
    """Check if this is the first city activation for a brand+service combination"""
    try:
        query = text("""
            SELECT 
                c.city_name,
                bc.contract_id,
                bc.is_active
            FROM inventory.brand_contracts bc
            JOIN inventory.cities c ON bc.city_id = c.city_id
            WHERE bc.brand_id = :brand_id 
            AND bc.service_item_id = :service_id
            ORDER BY bc.created_at
        """)
        
        result = db.session.execute(query, {
            'brand_id': brand_id,
            'service_id': service_id
        })
        
        existing_cities = []
        active_contracts = 0
        
        for row in result:
            existing_cities.append({
                'city_name': row.city_name,
                'contract_id': row.contract_id,
                'is_active': row.is_active
            })
            if row.is_active:
                active_contracts += 1
        
        is_first_city = len(existing_cities) == 0
        has_active_contracts = active_contracts > 0
        
        return jsonify({
            'isSuccess': True,
            'data': {
                'isFirstCity': is_first_city,
                'hasActiveContracts': has_active_contracts,
                'existingCities': existing_cities,
                'totalCities': len(existing_cities),
                'activeCities': active_contracts
            }
        })
        
    except Exception as e:
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

@contracts_bp.route('/brand-discount-context/<int:brand_id>/<int:service_id>', methods=['GET'])
@jwt_required()
def get_brand_discount_context(brand_id, service_id):
    """Get scheduled discount context for temporal-aware editing"""
    try:
        query = text("""
            SELECT 
                brand_price_list_id,
                discount_perc,
                from_date,
                to_date,
                contract_reference,
                created_at
            FROM inventory.brandpricelist 
            WHERE brand_id = :brand_id 
            AND service_item_id = :service_id 
            AND to_date = '2030-03-31'
            AND from_date >= CURRENT_DATE
            ORDER BY from_date ASC
            LIMIT 1
        """)
        
        result = db.session.execute(query, {
            'brand_id': brand_id,
            'service_id': service_id
        })
        
        scheduled_discount = result.fetchone()
        
        if scheduled_discount:
            return jsonify({
                'isSuccess': True,
                'data': {
                    'hasScheduledDiscount': True,
                    'brand_price_list_id': scheduled_discount.brand_price_list_id,
                    'discount_perc': float(scheduled_discount.discount_perc),
                    'from_date': scheduled_discount.from_date.strftime('%Y-%m-%d'),
                    'to_date': scheduled_discount.to_date.strftime('%Y-%m-%d'),
                    'contract_reference': scheduled_discount.contract_reference,
                    'created_at': scheduled_discount.created_at.isoformat()
                }
            })
        else:
            return jsonify({
                'isSuccess': True,
                'data': {
                    'hasScheduledDiscount': False
                }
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
        required_fields = ['brand_id', 'service_item_id', 'city_id', 'discount_perc', 'from_date']
        for field in required_fields:
            if field not in data or data[field] is None:
                return jsonify({
                    'isSuccess': False, 
                    'message': f'Missing required field: {field}'
                }), 400
        
        # Use shared function to create discount with temporal management
        discount_id = _create_brand_discount(
            brand_id=data['brand_id'],
            service_item_id=data['service_item_id'],
            city_id=data['city_id'],
            discount_perc=data['discount_perc'], 
            from_date=data['from_date'],
            to_date=data.get('to_date'),  # Defaults to 2030-03-31 if None
            contract_reference=data.get('contract_reference', '')
        )
        
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Brand discount created successfully',
            'data': {'id': discount_id}
        }), 201
        
    except ValueError as e:
        return jsonify({'isSuccess': False, 'message': str(e)}), 400
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

@contracts_bp.route('/brand-prices/<int:price_id>', methods=['PUT'])
@jwt_required()
def update_brand_price(price_id):
    """Update existing brand discount using temporal data management"""
    try:
        data = request.get_json()
        
        # Get existing record with city information for editing
        existing_query = text("""
            SELECT bpl.brand_id, bpl.service_item_id, bpl.city_id, bpl.discount_perc, 
                   bpl.from_date, bpl.to_date, bpl.contract_reference,
                   c.city_name, b.brand_name, si.service_item_name
            FROM inventory.brandpricelist bpl
            JOIN inventory.cities c ON bpl.city_id = c.city_id
            JOIN inventory.brands b ON bpl.brand_id = b.brand_id  
            JOIN inventory.serviceitems si ON bpl.service_item_id = si.service_item_id
            WHERE bpl.brand_price_list_id = :price_id
        """)
        
        existing_record = db.session.execute(existing_query, {'price_id': price_id}).fetchone()
        
        if not existing_record:
            return jsonify({'isSuccess': False, 'message': 'Brand discount not found'}), 404
        
        # Validate required fields for new record
        required_fields = ['discount_perc', 'from_date']
        for field in required_fields:
            if field not in data or data[field] is None:
                return jsonify({
                    'isSuccess': False, 
                    'message': f'Missing required field: {field}'
                }), 400
        
        # Check if this is editing an existing scheduled discount
        if data.get('isEditingScheduled') and data.get('scheduledDiscountId'):
            # Direct update of existing scheduled record
            update_scheduled_query = text("""
                UPDATE inventory.brandpricelist 
                SET 
                    discount_perc = :discount_perc,
                    from_date = :from_date,
                    to_date = :to_date,
                    contract_reference = :contract_reference,
                    updated_at = CURRENT_TIMESTAMP
                WHERE brand_price_list_id = :scheduled_id
            """)
            
            db.session.execute(update_scheduled_query, {
                'scheduled_id': data['scheduledDiscountId'],
                'discount_perc': data['discount_perc'],
                'from_date': data['from_date'],
                'to_date': data.get('to_date', '2030-03-31'),
                'contract_reference': data.get('contract_reference', existing_record.contract_reference or '')
            })
            
            # Update to_date of previous records
            from_date_obj = datetime.strptime(data['from_date'], '%Y-%m-%d').date()
            previous_to_date = from_date_obj - timedelta(days=1)
            
            close_previous_query = text("""
                UPDATE inventory.brandpricelist 
                SET to_date = :new_to_date
                WHERE brand_id = :brand_id 
                  AND service_item_id = :service_item_id 
                  AND city_id = :city_id
                  AND from_date < :from_date
                  AND (to_date IS NULL OR to_date >= :from_date)
                  AND brand_price_list_id != :excluded_id
            """)
            
            db.session.execute(close_previous_query, {
                'brand_id': existing_record.brand_id,
                'service_item_id': existing_record.service_item_id,
                'city_id': existing_record.city_id,
                'from_date': data['from_date'],
                'new_to_date': previous_to_date,
                'excluded_id': data['scheduledDiscountId']
            })
            
            new_discount_id = data['scheduledDiscountId']
        else:
            # Use shared function to create new discount record with temporal management
            new_discount_id = _create_brand_discount(
                brand_id=existing_record.brand_id,
                service_item_id=existing_record.service_item_id,
                city_id=existing_record.city_id,
                discount_perc=data['discount_perc'], 
                from_date=data['from_date'],
                to_date=data.get('to_date'),  # Defaults to 2030-03-31 if None
                contract_reference=data.get('contract_reference', existing_record.contract_reference or ''),
                edit_existing=True  # Enable scheduled discount detection
            )
        
        db.session.commit()
        
        return jsonify({
            'isSuccess': True, 
            'message': 'Brand discount updated successfully',
            'data': {'id': new_discount_id}
        })
        
    except ValueError as e:
        return jsonify({'isSuccess': False, 'message': str(e)}), 400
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
            return jsonify({'isSuccess': False, 'message': f'Missing required field: {field}'}), 400
    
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
                'isSuccess': False, 
                'message': 'This service does not require a contract agreement'
            }), 400
        
        # Check for existing contract
        existing_check = text("""
            SELECT contract_id FROM inventory.brand_contracts 
            WHERE brand_id = :brand_id 
            AND service_item_id = :service_item_id
        """)
        existing_result = db.session.execute(existing_check, {
            'brand_id': data['brand_id'],
            'service_item_id': data['service_item_id']
        })
        
        if existing_result.fetchone():
            return jsonify({
                'isSuccess': False,
                'message': 'A contract already exists for this brand and service'
            }), 400
        
        # Validate required date fields for contract activation
        if not data.get('from_date') or not data.get('to_date'):
            return jsonify({
                'isSuccess': False,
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
                'created_by': data.get('created_by', 1)
            }
            
            contract_result = db.session.execute(contract_query, contract_params)
            contract_id = contract_result.fetchone()[0]
            
            # 2. Create brandpricelist entry if discount is provided
            # Create discount record if discount percentage is provided
            discount_id = None
            if data.get('discount_perc') and float(data['discount_perc']) > 0:
                discount_id = _create_brand_discount(
                    brand_id=data['brand_id'],
                    service_item_id=data['service_item_id'],
                    city_id=data['city_id'],
                    discount_perc=data['discount_perc'],
                    from_date=data['from_date'],
                    to_date=data['to_date'],
                    contract_reference=data.get('contract_reference', ''),
                    session=db.session
                )
            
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
    
    # Debug logging for contract activation
    print(f"🔍 Contract activation request data: {data}")
    
    # Validate required fields
    required_fields = ['brand_id', 'service_item_id', 'from_date', 'to_date', 
                      'committed_rate', 'committed_qty']
    
    for field in required_fields:
        if field not in data or data[field] is None:
            return jsonify({'isSuccess': False, 'message': f'Missing required field: {field}'}), 400
    
    # Validate city_id specifically (contracts are city-specific)
    if 'city_id' not in data or data['city_id'] is None or data['city_id'] <= 0:
        return jsonify({'isSuccess': False, 'message': 'city_id is required for contracts and must be a positive integer'}), 400
    
    # Validate dates
    try:
        from_date = datetime.strptime(data['from_date'], '%Y-%m-%d').date()
        to_date = datetime.strptime(data['to_date'], '%Y-%m-%d').date()
        
        if from_date >= to_date:
            return jsonify({'isSuccess': False, 'message': 'Contract end date must be after start date'}), 400
            
    except ValueError as e:
        return jsonify({'isSuccess': False, 'message': f'Invalid date format: {str(e)}'}), 400
    
    try:
        # Check for existing valid contract (only check end date)  
        existing_check = text("""
            SELECT contract_id FROM inventory.brand_contracts 
            WHERE brand_id = :brand_id AND service_item_id = :service_item_id
              AND (to_date IS NULL OR to_date >= CURRENT_DATE)
        """)
        
        check_params = {
            'brand_id': data['brand_id'],
            'service_item_id': data['service_item_id']
        }
        if 'city_id' in data and data['city_id'] is not None:
            existing_check = text("""
                SELECT contract_id FROM inventory.brand_contracts 
                WHERE brand_id = :brand_id AND service_item_id = :service_item_id AND city_id = :city_id
                  AND (to_date IS NULL OR to_date >= CURRENT_DATE)
            """)
            check_params['city_id'] = data['city_id']
        
        result = db.session.execute(existing_check, check_params)
        
        if result.fetchone():
            return jsonify({
                'isSuccess': False, 
                'message': 'A contract already exists for this brand and service in this city'
            }), 400
            
        # City-specific approach: No cross-city coordination or inheritance
        print(f"✅ Contract activation: City-specific logic for city_id={data['city_id']}")
        
        # Insert new contract record
        contract_query = text("""
            INSERT INTO inventory.brand_contracts 
            (brand_id, service_item_id, city_id, from_date, to_date, committed_rate, 
             committed_qty, contract_reference, created_at)
            VALUES (:brand_id, :service_item_id, :city_id, :from_date, :to_date, :committed_rate, 
                    :committed_qty, :contract_reference, NOW())
            RETURNING contract_id
        """)
        
        contract_result = db.session.execute(contract_query, {
            'brand_id': data['brand_id'],
            'service_item_id': data['service_item_id'],
            'city_id': data.get('city_id'),
            'from_date': from_date,
            'to_date': to_date,
            'committed_rate': data['committed_rate'],
            'committed_qty': data['committed_qty'],
            'contract_reference': data.get('contract_reference', '')
        })
        
        contract_id = contract_result.fetchone()[0]
        
        # Simple city-specific logic: Create brandpricelist entry ONLY if discount provided
        if data.get('discount_perc') and float(data['discount_perc']) > 0:
            print(f"🆕 Creating city-specific brandpricelist entry: {data['discount_perc']}% for city_id={data['city_id']}")
            _create_brand_discount(
                brand_id=data['brand_id'],
                service_item_id=data['service_item_id'],
                city_id=data['city_id'],
                discount_perc=data['discount_perc'],
                from_date=from_date,
                to_date=None,  # Will default to 2030-03-31 in _create_brand_discount
                contract_reference=data.get('contract_reference', ''),
                session=db.session,
                edit_existing=True  # Use temporal management for city-specific records
            )
        else:
            print(f"✅ Contract created without discount - no brandpricelist entry needed")
        
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Contract activated successfully',
            'data': {'contract_id': contract_id}
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

@contracts_bp.route('/brand-contracts/<int:contract_id>', methods=['DELETE'])
@jwt_required()
def delete_brand_contract(contract_id):
    """Delete a specific brand contract while preserving audit trail in brandpricelist"""
    try:
        # First verify the contract exists
        contract_query = text("""
            SELECT bc.*, c.city_name, b.brand_name, si.service_item_name
            FROM inventory.brand_contracts bc
            JOIN inventory.cities c ON bc.city_id = c.city_id
            JOIN inventory.brands b ON bc.brand_id = b.brand_id
            JOIN inventory.serviceitems si ON bc.service_item_id = si.service_item_id
            WHERE bc.contract_id = :contract_id
        """)
        
        result = db.session.execute(contract_query, {'contract_id': contract_id})
        contract = result.fetchone()
        
        if not contract:
            return jsonify({'isSuccess': False, 'message': 'Contract not found'}), 404
        
        # Delete the contract (brandpricelist entries remain for audit trail)
        delete_query = text("""
            DELETE FROM inventory.brand_contracts 
            WHERE contract_id = :contract_id
        """)
        
        db.session.execute(delete_query, {'contract_id': contract_id})
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': f'Contract for {contract.brand_name} - {contract.service_item_name} in {contract.city_name} deleted successfully'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

@contracts_bp.route('/brand-contracts/<int:contract_id>', methods=['PUT'])
@jwt_required()
def update_brand_contract(contract_id):
    """Update an existing brand contract with new rates, dates, and optionally discount percentage"""
    try:
        data = request.get_json()
        print(f"🔍 Received data for contract {contract_id}: {data}")
        print(f"🔍 Data keys: {list(data.keys()) if data else 'None'}")
        
        # Get current contract details
        contract_query = text("""
            SELECT bc.*, bpl.discount_perc, bpl.brand_price_list_id
            FROM inventory.brand_contracts bc
            LEFT JOIN inventory.brandpricelist bpl ON bc.brand_id = bpl.brand_id 
                AND bc.service_item_id = bpl.service_item_id 
                AND bc.city_id = bpl.city_id
                AND bpl.to_date = '2030-03-31'
            WHERE bc.contract_id = :contract_id
        """)
        
        result = db.session.execute(contract_query, {'contract_id': contract_id})
        contract = result.fetchone()
        
        if not contract:
            return jsonify({'isSuccess': False, 'message': 'Contract not found'}), 404
        
        # Update contract table
        update_contract_query = text("""
            UPDATE inventory.brand_contracts 
            SET 
                committed_rate = :committed_rate,
                committed_qty = :committed_qty,
                from_date = :from_date,
                to_date = :to_date,
                updated_at = CURRENT_TIMESTAMP
            WHERE contract_id = :contract_id
        """)
        
        db.session.execute(update_contract_query, {
            'contract_id': contract_id,
            'committed_rate': data['committed_rate'],
            'committed_qty': data['committed_qty'],
            'from_date': data['from_date'],
            'to_date': data['to_date']
        })
        
        # Clean city-specific brandpricelist update logic
        print(f"� Contract update: Checking brandpricelist requirements")
        print(f"� Contract: brand_id={contract.brand_id}, service_item_id={contract.service_item_id}, city_id={contract.city_id}")
        print(f"🔧 New dates: {data['from_date']} to {data['to_date']}")
        print(f"� Discount: {data.get('discount_perc', 0)}%")
        
        # Simple rule: If discount > 0, create/update city-specific brandpricelist entry
        if data.get('discount_perc') and float(data['discount_perc']) > 0:
            print(f"✅ Creating/updating city-specific brandpricelist entry: {data['discount_perc']}%")
            
            try:
                result = _create_brand_discount(
                    brand_id=contract.brand_id,
                    service_item_id=contract.service_item_id,
                    city_id=contract.city_id,
                    discount_perc=data['discount_perc'],
                    from_date=data['from_date'],
                    contract_reference=f"Contract Update - Contract ID: {contract_id}",
                    session=db.session,
                    edit_existing=True  # Use temporal management for city-specific records
                )
                print(f"✅ Brandpricelist updated successfully, ID: {result}")
            except Exception as discount_error:
                print(f"❌ Brandpricelist update failed: {str(discount_error)}")
                raise discount_error
        elif 'discount_perc' in data and (not data['discount_perc'] or float(data['discount_perc']) == 0):
            print(f"�️ Discount removed - closing existing brandpricelist entries for this city")
            
            # Close existing active brandpricelist entries by setting to_date to contract start date - 1
            try:
                from datetime import datetime, timedelta
                from_date_obj = datetime.strptime(data['from_date'], '%Y-%m-%d').date()
                close_date = from_date_obj - timedelta(days=1)
                
                close_query = text("""
                    UPDATE inventory.brandpricelist 
                    SET to_date = :close_date, updated_at = CURRENT_TIMESTAMP
                    WHERE brand_id = :brand_id 
                      AND service_item_id = :service_item_id 
                      AND city_id = :city_id
                      AND to_date = '2030-03-31'
                """)
                
                result = db.session.execute(close_query, {
                    'brand_id': contract.brand_id,
                    'service_item_id': contract.service_item_id,
                    'city_id': contract.city_id,
                    'close_date': close_date
                })
                
                print(f"✅ Closed {result.rowcount} existing brandpricelist entries")
            except Exception as close_error:
                print(f"❌ Failed to close existing brandpricelist entries: {str(close_error)}")
                # Don't raise - this is not critical for contract update
        else:
            print(f"🔍 No discount changes - contract updated without brandpricelist modifications")
        
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Contract updated successfully',
            'data': {'contract_id': contract_id}
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

# Service Categories Management Endpoints

@contracts_bp.route('/service-categories', methods=['POST'])
@jwt_required()
def create_service_category():
    """Create new service category"""
    try:
        data = request.get_json()
        
        # Validate required fields
        if not data.get('name'):
            return jsonify({
                'isSuccess': False, 
                'message': 'Category name is required'
            }), 400
        
        # Insert new service category
        insert_query = text("""
            INSERT INTO inventory.servicecategories 
            (service_cat_name, description, is_active, created_at)
            VALUES (:name, :description, :is_active, CURRENT_TIMESTAMP)
            RETURNING service_cat_id
        """)
        
        params = {
            'name': data['name'],
            'description': data.get('description', ''),
            'is_active': data.get('is_active', True)
        }
        
        result = db.session.execute(insert_query, params)
        new_id = result.fetchone()[0]
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Service category created successfully',
            'data': {'id': new_id}
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

@contracts_bp.route('/service-categories/<int:category_id>', methods=['PUT'])
@jwt_required()
def update_service_category(category_id):
    """Update existing service category"""
    try:
        data = request.get_json()
        
        # Validate required fields
        if not data.get('name'):
            return jsonify({
                'isSuccess': False, 
                'message': 'Category name is required'
            }), 400
        
        # Update service category
        update_query = text("""
            UPDATE inventory.servicecategories 
            SET service_cat_name = :name,
                description = :description,
                is_active = :is_active
            WHERE service_cat_id = :category_id
        """)
        
        params = {
            'name': data['name'],
            'description': data.get('description', ''),
            'is_active': data.get('is_active', True),
            'category_id': category_id
        }
        
        db.session.execute(update_query, params)
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Service category updated successfully'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

@contracts_bp.route('/service-categories/<int:category_id>', methods=['DELETE'])
@jwt_required()
def delete_service_category(category_id):
    """Soft delete service category (set is_active = false)"""
    try:
        # Check if category has associated service items
        check_query = text("""
            SELECT COUNT(*) as count
            FROM inventory.serviceitems 
            WHERE service_cat_id = :category_id AND is_active = true
        """)
        
        result = db.session.execute(check_query, {'category_id': category_id})
        count = result.fetchone().count
        
        if count > 0:
            return jsonify({
                'isSuccess': False,
                'message': f'Cannot delete category. {count} active service items are associated with this category.'
            }), 400
        
        # Soft delete the category
        delete_query = text("""
            UPDATE inventory.servicecategories 
            SET is_active = false
            WHERE service_cat_id = :category_id
        """)
        
        db.session.execute(delete_query, {'category_id': category_id})
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Service category deleted successfully'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

# Service Items Management Endpoints
@contracts_bp.route('/service-items', methods=['GET'])
@jwt_required()
def get_service_items():
    """Get all service items with category information"""
    category_id = request.args.get('category_id')
    
    base_query = """
        SELECT 
            si.service_item_id as id,
            si.service_item_name as name,
            si.service_cat_id as category_id,
            sc.service_cat_name as category_name,
            si.rate_agmt_reqd,
            si.qty_agmt_reqd,
            si.is_active,
            si.created_at
        FROM inventory.serviceitems si
        LEFT JOIN inventory.servicecategories sc ON si.service_cat_id = sc.service_cat_id
        WHERE si.is_active = true
    """
    
    params = {}
    if category_id:
        base_query += " AND si.service_cat_id = :category_id"
        params['category_id'] = category_id
    
    base_query += " ORDER BY sc.service_cat_name, si.service_item_name"
    
    query = text(base_query)
    
    try:
        result = db.session.execute(query, params)
        items = []
        for row in result:
            items.append({
                'id': row.id,
                'name': row.name,
                'category_id': row.category_id,
                'category_name': row.category_name,
                'rate_agmt_reqd': row.rate_agmt_reqd,
                'qty_agmt_reqd': row.qty_agmt_reqd,
                'is_active': row.is_active,
                'created_at': row.created_at.isoformat() if row.created_at else None
            })
        
        return jsonify({
            'isSuccess': True,
            'data': items,
            'count': len(items)
        })
    except Exception as e:
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

@contracts_bp.route('/service-items', methods=['POST'])
@jwt_required()
def create_service_item():
    """Create new service item"""
    try:
        data = request.get_json()
        
        # Validate required fields
        required_fields = ['name', 'category_id']
        for field in required_fields:
            if not data.get(field):
                return jsonify({
                    'isSuccess': False, 
                    'message': f'Missing required field: {field}'
                }), 400
        
        # Insert new service item
        insert_query = text("""
            INSERT INTO inventory.serviceitems 
            (service_item_name, service_cat_id, rate_agmt_reqd, qty_agmt_reqd, is_active, created_at)
            VALUES (:name, :category_id, :rate_agmt_reqd, :qty_agmt_reqd, :is_active, CURRENT_TIMESTAMP)
            RETURNING service_item_id
        """)
        
        params = {
            'name': data['name'],
            'category_id': data['category_id'],
            'rate_agmt_reqd': data.get('rate_agmt_reqd', False),
            'qty_agmt_reqd': data.get('qty_agmt_reqd', False),
            'is_active': data.get('is_active', True)
        }
        
        result = db.session.execute(insert_query, params)
        new_id = result.fetchone()[0]
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Service item created successfully',
            'data': {'id': new_id}
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

@contracts_bp.route('/service-items/<int:item_id>', methods=['PUT'])
@jwt_required()
def update_service_item(item_id):
    """Update existing service item"""
    try:
        data = request.get_json()
        
        # Validate required fields
        required_fields = ['name', 'category_id']
        for field in required_fields:
            if not data.get(field):
                return jsonify({
                    'isSuccess': False, 
                    'message': f'Missing required field: {field}'
                }), 400
        
        # Update service item
        update_query = text("""
            UPDATE inventory.serviceitems 
            SET service_item_name = :name,
                service_cat_id = :category_id,
                rate_agmt_reqd = :rate_agmt_reqd,
                qty_agmt_reqd = :qty_agmt_reqd,
                is_active = :is_active
            WHERE service_item_id = :item_id
        """)
        
        params = {
            'name': data['name'],
            'category_id': data['category_id'],
            'rate_agmt_reqd': data.get('rate_agmt_reqd', False),
            'qty_agmt_reqd': data.get('qty_agmt_reqd', False),
            'is_active': data.get('is_active', True),
            'item_id': item_id
        }
        
        db.session.execute(update_query, params)
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Service item updated successfully'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': str(e)}), 500

@contracts_bp.route('/service-items/<int:item_id>', methods=['DELETE'])
@jwt_required()
def delete_service_item(item_id):
    """Soft delete service item (set is_active = false)"""
    try:
        # Check if item is used in any price lists or contracts
        check_queries = [
            ("city pricelists", "SELECT COUNT(*) as count FROM inventory.citypricelist WHERE service_item_id = :item_id AND is_active = true"),
            ("brand pricelists", "SELECT COUNT(*) as count FROM inventory.brandpricelist WHERE service_item_id = :item_id"),
            ("contracts", "SELECT COUNT(*) as count FROM inventory.brandcontracts WHERE service_item_id = :item_id AND is_active = true")
        ]
        
        for check_name, check_sql in check_queries:
            result = db.session.execute(text(check_sql), {'item_id': item_id})
            count = result.fetchone().count
            
            if count > 0:
                return jsonify({
                    'isSuccess': False,
                    'message': f'Cannot delete service item. It is referenced in {count} {check_name}.'
                }), 400
        
        # Soft delete the service item
        delete_query = text("""
            UPDATE inventory.serviceitems 
            SET is_active = false
            WHERE service_item_id = :item_id
        """)
        
        db.session.execute(delete_query, {'item_id': item_id})
        db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Service item deleted successfully'
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'isSuccess': False, 'message': str(e)}), 500