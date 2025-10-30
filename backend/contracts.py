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
    """Get all active brand price lists"""
    query = text("""
        SELECT 
            bp.brand_price_list_id as id,
            b.brand_name,
            si.service_item_name as service_name,
            sc.service_cat_name as category,
            bp.discount_perc,
            bp.from_date,
            bp.to_date,
            bp.approval_status
        FROM inventory.brandpricelist bp
        JOIN inventory.brands b ON bp.brand_id = b.brand_id
        JOIN inventory.serviceitems si ON bp.service_item_id = si.service_item_id
        LEFT JOIN inventory.servicecategories sc ON si.service_cat_id = sc.service_cat_id
        WHERE bp.is_active = true
        ORDER BY b.brand_name, si.service_item_name
    """)
    
    try:
        result = db.session.execute(query)
        brand_prices = []
        for row in result:
            brand_prices.append({
                'id': row.id,
                'brand_name': row.brand_name,
                'service_name': row.service_name,
                'category': row.category,
                'discount_perc': float(row.discount_perc) if row.discount_perc else 0.0,
                'from_date': row.from_date.isoformat() if row.from_date else None,
                'to_date': row.to_date.isoformat() if row.to_date else None,
                'approval_status': row.approval_status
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