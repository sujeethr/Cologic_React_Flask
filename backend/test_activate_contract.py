#!/usr/bin/env python3
"""
Test script to debug activate-contract endpoint issues
"""

import sys
import os
import json
from datetime import datetime

# Add the backend directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def test_payload_validation():
    """Test the payload that's failing"""
    
    # This is the exact payload from the frontend debug
    test_payload = {
        'brand_id': 10,
        'service_item_id': 14,
        'from_date': '2025-11-01',
        'to_date': '2025-11-30',
        'committed_rate': 100,
        'committed_qty': 100,
        'discount_perc': 5,
        'contract_reference': '123'
    }
    
    print("=== TESTING ACTIVATE CONTRACT PAYLOAD ===")
    print(f"Payload: {json.dumps(test_payload, indent=2)}")
    
    # Test required field validation
    required_fields = ['brand_id', 'service_item_id', 'from_date', 'to_date', 
                      'committed_rate', 'committed_qty']
    
    print("\n--- Required Field Validation ---")
    missing_fields = []
    for field in required_fields:
        if field not in test_payload or test_payload[field] is None:
            missing_fields.append(field)
        else:
            print(f"✓ {field}: {test_payload[field]} (type: {type(test_payload[field]).__name__})")
    
    if missing_fields:
        print(f"❌ Missing required fields: {missing_fields}")
        return False
    else:
        print("✅ All required fields present")
    
    # Test date parsing
    print("\n--- Date Validation ---")
    try:
        from_date = datetime.strptime(test_payload['from_date'], '%Y-%m-%d').date()
        to_date = datetime.strptime(test_payload['to_date'], '%Y-%m-%d').date()
        print(f"✓ from_date parsed: {from_date}")
        print(f"✓ to_date parsed: {to_date}")
        
        if from_date >= to_date:
            print("❌ Date validation failed: from_date >= to_date")
            return False
        else:
            print("✅ Date range valid")
            
    except ValueError as e:
        print(f"❌ Date parsing failed: {e}")
        return False
    
    # Test numeric validations
    print("\n--- Numeric Validation ---")
    try:
        committed_rate = float(test_payload['committed_rate'])
        committed_qty = int(test_payload['committed_qty'])
        discount_perc = float(test_payload.get('discount_perc', 0))
        
        print(f"✓ committed_rate: {committed_rate}")
        print(f"✓ committed_qty: {committed_qty}")
        print(f"✓ discount_perc: {discount_perc}")
        
        if discount_perc < 0 or discount_perc > 100:
            print("❌ Discount percentage out of range")
            return False
        else:
            print("✅ All numeric values valid")
            
    except (ValueError, TypeError) as e:
        print(f"❌ Numeric validation failed: {e}")
        return False
    
    print("\n✅ PAYLOAD VALIDATION PASSED - The 500 error is likely database-related")
    return True

def test_database_connection():
    """Test basic database connectivity"""
    print("\n=== TESTING DATABASE CONNECTION ===")
    
    try:
        # Import Flask app components (direct app instance, not factory)
        from app import app
        from models import db
        
        with app.app_context():
            # Test basic DB connection
            from sqlalchemy import text
            result = db.session.execute(text("SELECT 1 as test"))
            row = result.fetchone()
            if row and row.test == 1:
                print("✅ Database connection successful")
                
                # Test if brand_contracts table exists
                try:
                    result = db.session.execute(text("SELECT COUNT(*) FROM inventory.brand_contracts"))
                    count = result.fetchone()[0]
                    print(f"✅ brand_contracts table exists with {count} records")
                except Exception as e:
                    print(f"❌ brand_contracts table issue: {e}")
                    return False
                
                # Test if the specific brand/service exists
                try:
                    brand_check = db.session.execute(text("SELECT brand_name FROM inventory.brands WHERE brand_id = 10"))
                    brand_row = brand_check.fetchone()
                    if brand_row:
                        print(f"✅ Brand ID 10 exists: {brand_row.brand_name}")
                    else:
                        print("❌ Brand ID 10 not found")
                        
                    service_check = db.session.execute(text("SELECT service_item_name, qty_agmt_reqd FROM inventory.serviceitems WHERE service_item_id = 14"))
                    service_row = service_check.fetchone()
                    if service_row:
                        print(f"✅ Service ID 14 exists: {service_row.service_item_name} (qty_agmt_reqd: {service_row.qty_agmt_reqd})")
                    else:
                        print("❌ Service ID 14 not found")
                        
                except Exception as e:
                    print(f"❌ Entity lookup failed: {e}")
                    
                return True
            else:
                print("❌ Database connection test failed")
                return False
                
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        return False

if __name__ == "__main__":
    print("🧪 ACTIVATE CONTRACT DEBUG TOOL")
    print("=" * 50)
    
    # Test payload validation
    payload_ok = test_payload_validation()
    
    # Test database connection 
    db_ok = test_database_connection()
    
    print("\n" + "=" * 50)
    print("📋 SUMMARY:")
    print(f"  Payload Validation: {'✅ PASS' if payload_ok else '❌ FAIL'}")
    print(f"  Database Connection: {'✅ PASS' if db_ok else '❌ FAIL'}")
    
    if payload_ok and db_ok:
        print("\n🎯 CONCLUSION: The issue is likely in the SQL execution or constraint validation.")
        print("   Try running the backend with more detailed error logging.")
    elif not db_ok:
        print("\n🎯 CONCLUSION: Database connection or schema issue.")
        print("   Check database connection and run migrations.")
    else:
        print("\n🎯 CONCLUSION: Payload validation issue.")
        print("   Check required fields and data types.")