#!/usr/bin/env python3
"""
Simple Manual Bulk Geocoding Script
==================================

This is a simplified version of the bulk geocoding script that can be run manually
for testing purposes. It's designed to work with your current Flask app setup.

Usage:
    cd backend
    python manual_bulk_geocode.py

Make sure you have:
1. GOOGLE_MAPS_API_KEY in your .env file
2. The Flask app database connection configured
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import requests
import time
from models import db, Store
from app import create_app
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def geocode_address(address, api_key):
    """Geocode an address using Google Maps API"""
    if not address or not address.strip():
        return None
    
    url = "https://maps.googleapis.com/maps/api/geocode/json"
    params = {
        'address': address.strip(),
        'key': api_key
    }
    
    try:
        time.sleep(0.1)  # Rate limiting
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        
        data = response.json()
        
        if data['status'] == 'OK' and data['results']:
            location = data['results'][0]['geometry']['location']
            lat = location['lat']
            lng = location['lng']
            
            if -90 <= lat <= 90 and -180 <= lng <= 180:
                return (lat, lng)
        
        logger.warning(f"Geocoding failed for {address}: {data.get('status', 'Unknown')}")
        return None
        
    except Exception as e:
        logger.error(f"Error geocoding {address}: {e}")
        return None

def main():
    """Main execution"""
    # Create Flask app context
    app = create_app()
    
    with app.app_context():
        # Get API key
        api_key = os.getenv('GOOGLE_MAPS_API_KEY')
        if not api_key:
            logger.error("GOOGLE_MAPS_API_KEY not found in environment")
            return 1
        
        # Get stores needing geocoding
        stores = Store.query.filter(
            (Store.latitude.is_(None)) | 
            (Store.longitude.is_(None)) |
            (Store.latitude == 0) | 
            (Store.longitude == 0)
        ).filter(
            Store.address.isnot(None),
            Store.address != ''
        ).limit(5).all()  # Limit to 5 for testing
        
        if not stores:
            logger.info("No stores need geocoding!")
            return 0
        
        logger.info(f"Found {len(stores)} stores needing geocoding")
        
        success_count = 0
        
        for i, store in enumerate(stores, 1):
            full_address = f"{store.address or ''}, {store.store_locality or ''}".strip(', ')
            
            logger.info(f"[{i}/{len(stores)}] Processing store {store.store_id}: {store.store_name}")
            logger.info(f"Address: {full_address}")
            
            coordinates = geocode_address(full_address, api_key)
            
            if coordinates:
                lat, lng = coordinates
                store.latitude = lat
                store.longitude = lng
                
                try:
                    db.session.commit()
                    logger.info(f"✅ Updated coordinates: ({lat:.6f}, {lng:.6f})")
                    success_count += 1
                except Exception as e:
                    logger.error(f"❌ Database error: {e}")
                    db.session.rollback()
            else:
                logger.warning(f"⚠️ Failed to geocode address")
        
        logger.info(f"\nCompleted! Successfully updated {success_count}/{len(stores)} stores")
        return 0

if __name__ == "__main__":
    sys.exit(main())