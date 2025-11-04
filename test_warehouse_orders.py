"""
Warehouse Orders Test Script

This script tests the warehouse order functionality with sample data.
Run this after setting up the warehouse orders module to verify everything works.

Usage:
    python test_warehouse_orders.py
"""

import requests
import json
from datetime import datetime, timedelta

# Configuration
BASE_URL = "http://localhost:8000"  # Adjust if running on different port
API_BASE = f"{BASE_URL}/api/v1"

# Test credentials (use actual credentials)
TEST_CREDENTIALS = {
    "username": "admin",  # Replace with actual username
    "password": "admin123"  # Replace with actual password
}

def get_auth_token():
    """Get JWT token for API authentication"""
    try:
        response = requests.post(
            f"{API_BASE}/auth/login",
            json=TEST_CREDENTIALS,
            headers={'Content-Type': 'application/json'}
        )
        
        if response.status_code == 200:
            data = response.json()
            return data.get('data', {}).get('access_token')
        else:
            print(f"❌ Login failed: {response.status_code} - {response.text}")
            return None
            
    except Exception as e:
        print(f"❌ Error getting auth token: {e}")
        return None

def test_warehouse_order_creation():
    """Test direct warehouse order creation"""
    print("\n🧪 Testing direct warehouse order creation...")
    
    token = get_auth_token()
    if not token:
        return False
    
    headers = {
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json'
    }
    
    # Sample warehouse order data
    test_data = {
        "origin_wh_id": 1,          # Physical warehouse
        "destination_wh_id": 101,   # Vehicle (as warehouse)
        "product_quantities": [
            {"product_id": 1, "planned_qty": 50},
            {"product_id": 2, "planned_qty": 30},
            {"product_id": 3, "planned_qty": 20}
        ],
        "movement_type": "outbound",
        "movement_reference": "TEST-WH-001"
    }
    
    try:
        response = requests.post(
            f"{API_BASE}/warehouse-orders/create",
            json=test_data,
            headers=headers
        )
        
        if response.status_code == 201:
            result = response.json()
            print(f"✅ Warehouse order created successfully!")
            print(f"   Order ID: {result['warehouse_order_id']}")
            print(f"   Total products: {result['total_products']}")
            print(f"   Total quantity: {result['total_quantity']}")
            return result['warehouse_order_id']
        else:
            print(f"❌ Failed to create warehouse order: {response.status_code}")
            print(f"   Response: {response.text}")
            return None
            
    except Exception as e:
        print(f"❌ Error testing warehouse order creation: {e}")
        return None

def test_warehouse_order_retrieval(warehouse_order_id):
    """Test warehouse order retrieval"""
    print(f"\n🧪 Testing warehouse order retrieval for ID {warehouse_order_id}...")
    
    token = get_auth_token()
    if not token:
        return False
    
    headers = {'Authorization': f'Bearer {token}'}
    
    try:
        response = requests.get(
            f"{API_BASE}/warehouse-orders/{warehouse_order_id}",
            headers=headers
        )
        
        if response.status_code == 200:
            result = response.json()
            warehouse_order = result['warehouse_order']
            print(f"✅ Warehouse order retrieved successfully!")
            print(f"   Status: {warehouse_order['wh_order_status']}")
            print(f"   Total quantity: {warehouse_order['wh_order_total_qty']}")
            print(f"   Details count: {len(warehouse_order['details'])}")
            
            for detail in warehouse_order['details']:
                print(f"   - {detail['product_name']}: {detail['planned_qty']} units")
            
            return True
        else:
            print(f"❌ Failed to retrieve warehouse order: {response.status_code}")
            print(f"   Response: {response.text}")
            return False
            
    except Exception as e:
        print(f"❌ Error testing warehouse order retrieval: {e}")
        return False

def test_warehouse_order_status_update(warehouse_order_id):
    """Test warehouse order status update"""
    print(f"\n🧪 Testing warehouse order status update for ID {warehouse_order_id}...")
    
    token = get_auth_token()
    if not token:
        return False
    
    headers = {
        'Authorization': f'Bearer {token}',
        'Content-Type': 'application/json'
    }
    
    try:
        response = requests.patch(
            f"{API_BASE}/warehouse-orders/{warehouse_order_id}/status",
            json={"status": "issued"},
            headers=headers
        )
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Warehouse order status updated successfully!")
            print(f"   New status: {result['new_status']}")
            return True
        else:
            print(f"❌ Failed to update warehouse order status: {response.status_code}")
            print(f"   Response: {response.text}")
            return False
            
    except Exception as e:
        print(f"❌ Error testing warehouse order status update: {e}")
        return False

def test_trip_warehouse_order_preview():
    """Test trip warehouse order preview (if trip exists)"""
    print("\n🧪 Testing trip warehouse order preview...")
    
    token = get_auth_token()
    if not token:
        return False
    
    headers = {'Authorization': f'Bearer {token}'}
    
    # Try with trip ID 1 (adjust based on your data)
    test_trip_id = 1
    
    try:
        response = requests.get(
            f"{API_BASE}/warehouse-orders/trip/{test_trip_id}/preview",
            headers=headers
        )
        
        if response.status_code == 200:
            result = response.json()
            print(f"✅ Trip warehouse order preview successful!")
            print(f"   Trip city: {result['trip_info'].get('trip_city', 'N/A')}")
            print(f"   Total products: {result['total_products']}")
            print(f"   Total quantity: {result['total_quantity']}")
            
            for product in result['product_quantities'][:3]:  # Show first 3
                print(f"   - {product['product_name']}: {product['planned_qty']} units")
            
            return True
        else:
            print(f"ℹ️  Trip {test_trip_id} not found or has no orders (this is normal for testing)")
            return False
            
    except Exception as e:
        print(f"❌ Error testing trip warehouse order preview: {e}")
        return False

def main():
    """Run all warehouse order tests"""
    print("🚀 Starting Warehouse Orders Module Tests")
    print("=" * 50)
    
    # Test 1: Create warehouse order
    warehouse_order_id = test_warehouse_order_creation()
    
    if warehouse_order_id:
        # Test 2: Retrieve warehouse order
        test_warehouse_order_retrieval(warehouse_order_id)
        
        # Test 3: Update warehouse order status  
        test_warehouse_order_status_update(warehouse_order_id)
        
        # Test 4: Retrieve updated warehouse order
        test_warehouse_order_retrieval(warehouse_order_id)
    
    # Test 5: Trip preview (optional, may fail if no trips exist)
    test_trip_warehouse_order_preview()
    
    print("\n" + "=" * 50)
    print("🏁 Warehouse Orders Module Tests Completed")
    print("\n💡 Note: Some tests may fail if:")
    print("   - Database doesn't have sample data")
    print("   - Authentication credentials are incorrect")
    print("   - Server is not running on localhost:8000")

if __name__ == "__main__":
    main()