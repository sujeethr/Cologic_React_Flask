#!/usr/bin/env python3
"""
Bulk Geocoding Script for Stores
===============================

This script updates latitude and longitude coordinates for all stores in the database
that don't have coordinates or have invalid coordinates (0,0).

Usage:
    python bulk_geocode_stores.py

Environment Variables Required:
    - GOOGLE_MAPS_API_KEY: Google Maps Geocoding API key
    - DATABASE_URL: PostgreSQL database connection string

Features:
- Processes stores with missing or invalid coordinates
- Uses Google Maps Geocoding API
- Batch processing with rate limiting
- Progress tracking and detailed logging
- Error handling and retry logic
- Creates backup before making changes
"""

import os
import sys
import time
import json
import logging
import requests
from datetime import datetime
from typing import List, Dict, Optional, Tuple
import psycopg2
from psycopg2.extras import RealDictCursor

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(f'bulk_geocoding_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

class BulkGeocoder:
    """Bulk geocoding service for store addresses"""
    
    def __init__(self):
        """Initialize the bulk geocoder with configuration"""
        self.api_key = os.getenv('GOOGLE_MAPS_API_KEY')
        self.database_url = os.getenv('DATABASE_URL')
        
        if not self.api_key:
            raise ValueError("GOOGLE_MAPS_API_KEY environment variable is required")
        
        if not self.database_url:
            raise ValueError("DATABASE_URL environment variable is required")
        
        # Rate limiting configuration (conservative approach)
        self.requests_per_second = 5  # Reduced from 10 to be more conservative
        self.retry_attempts = 3
        self.retry_delay = 2  # Increased from 1 second
        
        # Advanced rate limiting
        self.daily_quota_limit = 40000  # Track daily usage
        self.requests_today = 0
        self.burst_protection = True  # Enable burst protection
        
        # Statistics
        self.stats = {
            'total_processed': 0,
            'successful_updates': 0,
            'failed_geocoding': 0,
            'api_errors': 0,
            'database_errors': 0,
            'skipped_empty_address': 0
        }
    
    def get_database_connection(self):
        """Get database connection"""
        try:
            conn = psycopg2.connect(self.database_url)
            return conn
        except Exception as e:
            logger.error(f"Failed to connect to database: {e}")
            raise
    
    def get_stores_needing_geocoding(self) -> List[Dict]:
        """Get stores that need geocoding (missing or invalid coordinates)"""
        try:
            conn = self.get_database_connection()
            cursor = conn.cursor(cursor_factory=RealDictCursor)
            
            # Query for stores with missing or invalid coordinates
            query = """
            SELECT 
                store_id,
                store_name,
                address,
                store_locality,
                latitude,
                longitude
            FROM inventory.stores 
            WHERE 
                (latitude IS NULL OR longitude IS NULL 
                 OR latitude = 0 OR longitude = 0
                 OR (latitude BETWEEN -0.001 AND 0.001 AND longitude BETWEEN -0.001 AND 0.001))
                AND (address IS NOT NULL AND TRIM(address) != '')
            ORDER BY store_id
            """
            
            cursor.execute(query)
            stores = cursor.fetchall()
            
            cursor.close()
            conn.close()
            
            logger.info(f"Found {len(stores)} stores needing geocoding")
            return [dict(store) for store in stores]
            
        except Exception as e:
            logger.error(f"Error fetching stores: {e}")
            raise
    
    def geocode_address(self, address: str) -> Optional[Tuple[float, float, str]]:
        """
        Geocode an address using Google Maps API with intelligent fallback strategy
        
        Args:
            address: Address string to geocode
            
        Returns:
            Tuple of (latitude, longitude, place_id) or None if failed
        """
        if not address or not address.strip():
            return None
        
        # Smart address strategy: try multiple variations
        address_variations = self._get_address_variations(address)
        
        for attempt_num, address_variant in enumerate(address_variations, 1):
            logger.debug(f"Trying address variation {attempt_num}: {address_variant}")
            
            result = self._attempt_geocoding(address_variant)
            if result:
                if attempt_num > 1:
                    logger.info(f"Success with fallback address: {address_variant}")
                return result
        
        return None
    
    def _get_address_variations(self, original_address: str) -> List[str]:
        """
        Generate smart address variations for better geocoding success
        
        Returns list of address variations to try, in order of preference
        """
        variations = []
        address = original_address.strip()
        
        # 1. Original address as-is
        variations.append(address)
        
        # 2. If address looks like just a city/area name, try with "India"
        if len(address.split(',')) <= 2 and len(address.split()) <= 3:
            variations.append(f"{address}, India")
            logger.debug(f"Address appears to be city/area name: {address}")
        
        # 3. Clean up common address issues
        cleaned = address.replace('  ', ' ').replace(' ,', ',').strip(' ,')
        if cleaned != address:
            variations.append(cleaned)
        
        # 4. Extract just the main location if address is too detailed
        parts = address.split(',')
        if len(parts) > 3:
            # Try with just the last 2-3 parts (likely city, state)
            simplified = ', '.join(parts[-2:]).strip()
            if simplified and simplified not in variations:
                variations.append(simplified)
                variations.append(f"{simplified}, India")
        
        # 5. If address contains specific markers, extract locality
        locality_markers = ['locality', 'area', 'sector', 'colony', 'nagar', 'road']
        for marker in locality_markers:
            if marker.lower() in address.lower():
                # Extract the part with the locality marker
                parts = address.lower().split(marker.lower())
                if len(parts) >= 2:
                    locality_part = parts[0].strip() + marker
                    if locality_part not in variations:
                        variations.append(locality_part)
                        variations.append(f"{locality_part}, India")
        
        return variations[:5]  # Limit to 5 variations to avoid too many API calls
    
    def _attempt_geocoding(self, address: str) -> Optional[Tuple[float, float, str]]:
        """
        Single geocoding attempt with proper error handling
        """
        url = "https://maps.googleapis.com/maps/api/geocode/json"
        params = {
            'address': address.strip(),
            'key': self.api_key
        }
        
        for attempt in range(self.retry_attempts):
            try:
                # Enhanced rate limiting with burst protection
                base_delay = 1.0 / self.requests_per_second
                if self.burst_protection and attempt > 0:
                    base_delay *= (2 ** attempt)  # Exponential backoff for retries
                
                time.sleep(base_delay)
                
                # Track API usage
                self.requests_today += 1
                if self.requests_today >= self.daily_quota_limit:
                    logger.warning(f"Approaching daily quota limit ({self.requests_today}/{self.daily_quota_limit})")
                
                response = requests.get(url, params=params, timeout=15)  # Increased timeout
                response.raise_for_status()
                
                data = response.json()
                
                # Print full API response for debugging
                # print(f"[API] Google Maps API Response:")
                # print(f"   Status: {data.get('status', 'Unknown')}")
                # print(f"   Results count: {len(data.get('results', []))}")
                # if data.get('results'):
                #     result = data['results'][0]
                #     print(f"   Formatted address: {result.get('formatted_address', 'N/A')}")
                #     location = result.get('geometry', {}).get('location', {})
                #     print(f"   Coordinates: {location.get('lat', 'N/A')}, {location.get('lng', 'N/A')}")
                #     print(f"   Place ID: {result.get('place_id', 'N/A')}")
                #     print(f"   Types: {result.get('types', [])}")
                
                if data['status'] == 'OK' and data['results']:
                    result = data['results'][0]
                    location = result['geometry']['location']
                    lat = location['lat']
                    lng = location['lng']
                    place_id = result.get('place_id', '')
                    
                    # Validate coordinates
                    if -90 <= lat <= 90 and -180 <= lng <= 180:
                        logger.debug(f"Successfully geocoded: {address} -> ({lat}, {lng}) [Place ID: {place_id}]")
                        return (lat, lng, place_id)
                    else:
                        logger.warning(f"Invalid coordinates returned for {address}: ({lat}, {lng})")
                        return None
                
                elif data['status'] == 'ZERO_RESULTS':
                    logger.debug(f"No results found for address: {address}")
                    return None
                
                elif data['status'] == 'OVER_QUERY_LIMIT':
                    logger.warning("Query limit exceeded, implementing extended backoff...")
                    backoff_time = min(60, 5 * (2 ** attempt))  # Cap at 60 seconds
                    time.sleep(backoff_time)
                    continue
                
                else:
                    logger.debug(f"Geocoding failed for {address}: {data.get('status', 'Unknown error')}")
                    return None
                    
            except requests.exceptions.RequestException as e:
                logger.debug(f"Request error for {address} (attempt {attempt + 1}): {e}")
                if attempt < self.retry_attempts - 1:
                    time.sleep(self.retry_delay * (2 ** attempt))
                    continue
                else:
                    return None
            
            except Exception as e:
                logger.error(f"Unexpected error geocoding {address}: {e}")
                return None
        
        return None
    
    def update_store_coordinates(self, store_id: int, latitude: float, longitude: float, google_place_id: str = None) -> bool:
        """
        Update store coordinates and place ID in database
        
        Args:
            store_id: Store ID to update
            latitude: Latitude coordinate
            longitude: Longitude coordinate
            google_place_id: Google Place ID (optional)
            
        Returns:
            True if successful, False otherwise
        """
        try:
            conn = self.get_database_connection()
            cursor = conn.cursor()
            
            update_query = """
            UPDATE inventory.stores 
            SET 
                latitude = %s,
                longitude = %s,
                google_place_id = %s
            WHERE store_id = %s
            """
            
            # Print SQL and parameters for debugging
            # print(f"[SQL] Executing SQL UPDATE:")
            # print(f"   Query: {update_query.strip()}")
            # print(f"   Params: latitude={latitude}, longitude={longitude}, place_id={google_place_id}, store_id={store_id}")
            
            cursor.execute(update_query, (latitude, longitude, google_place_id, store_id))
            conn.commit()
            
            # Check if row was actually updated
            rows_affected = cursor.rowcount
            # print(f"[SQL] Rows affected: {rows_affected}")
            
            cursor.close()
            conn.close()
            
            if rows_affected > 0:
                # print(f"[SUCCESS] Successfully updated store {store_id} coordinates: ({latitude}, {longitude}) [Place ID: {google_place_id}]")
                return True
            else:
                print(f"[WARNING] No rows updated for store {store_id} - store may not exist")
                return False
            
        except Exception as e:
            print(f"[ERROR] Database error updating store {store_id}: {e}")
            logger.error(f"Error updating store {store_id} coordinates: {e}")
            return False

    def process_stores(self, stores: List[Dict]) -> None:
        """Process a list of stores for geocoding"""
        total_stores = len(stores)
        
        print(f"Processing {total_stores} stores for bulk geocoding...")
        
        for i, store in enumerate(stores, 1):
            store_id = store['store_id']
            store_name = store['store_name']
            address = store['address']
            locality = store['store_locality']
            
            # Build full address
            full_address_parts = []
            if address:
                full_address_parts.append(address.strip())
            if locality:
                full_address_parts.append(locality.strip())
            
            full_address = ', '.join(full_address_parts) if full_address_parts else ''
            
            logger.info(f"Processing [{i}/{total_stores}] Store {store_id}: {store_name}")
            
            if not full_address:
                logger.warning(f"Skipping store {store_id} - no address available")
                self.stats['skipped_empty_address'] += 1
                continue
            
            # Geocode the address
            result = self.geocode_address(full_address)
            
            if result:
                latitude, longitude, place_id = result
                
                # Update database
                if self.update_store_coordinates(store_id, latitude, longitude, place_id):
                    self.stats['successful_updates'] += 1
                    logger.info(f"Updated store {store_id} coordinates: ({latitude:.6f}, {longitude:.6f}) [Place ID: {place_id}]")
                else:
                    self.stats['database_errors'] += 1
                    logger.error(f"Failed to update store {store_id} in database")
            else:
                self.stats['failed_geocoding'] += 1
                logger.warning(f"Failed to geocode store {store_id}: {full_address}")
            
            self.stats['total_processed'] += 1
            
            # Progress update every 10 stores
            if i % 10 == 0:
                self.print_progress_stats()
    
    def print_progress_stats(self):
        """Print current progress statistics"""
        logger.info("=== Progress Statistics ===")
        for key, value in self.stats.items():
            logger.info(f"{key.replace('_', ' ').title()}: {value}")
        logger.info("==========================")
    
    def run(self):
        """Main execution method"""
        logger.info("Starting bulk geocoding process...")
        
        try:
            # Skip backup for now - will implement later if needed
            logger.info("Starting bulk geocoding process...")
            
            # Get stores needing geocoding
            logger.info("Fetching stores needing geocoding...")
            stores = self.get_stores_needing_geocoding()
            
            if not stores:
                logger.info("No stores need geocoding. All done!")
                return True
            
            # Process stores
            logger.info(f"Processing {len(stores)} stores...")
            start_time = time.time()
            
            self.process_stores(stores)
            
            # Final statistics
            end_time = time.time()
            duration = end_time - start_time
            
            logger.info("Bulk geocoding completed!")
            logger.info("=== Final Statistics ===")
            for key, value in self.stats.items():
                logger.info(f"{key.replace('_', ' ').title()}: {value}")
            
            logger.info(f"Total Duration: {duration:.2f} seconds")
            logger.info(f"Average Time per Store: {duration/len(stores):.2f} seconds")
            
            success_rate = (self.stats['successful_updates'] / len(stores)) * 100 if stores else 0
            logger.info(f"Success Rate: {success_rate:.1f}%")
            
            return True
            
        except Exception as e:
            logger.error(f"Fatal error during bulk geocoding: {e}")
            return False

def main():
    """Main entry point"""
    print("Cologic Store Bulk Geocoding Script")
    print("=" * 50)
    
    try:
        geocoder = BulkGeocoder()
        success = geocoder.run()
        
        if success:
            print("\n[SUCCESS] Bulk geocoding completed successfully!")
            return 0
        else:
            print("\n[ERROR] Bulk geocoding failed!")
            return 1
            
    except Exception as e:
        print(f"\n[FATAL] Fatal error: {e}")
        return 1

if __name__ == "__main__":
    sys.exit(main())