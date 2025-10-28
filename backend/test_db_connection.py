#!/usr/bin/env python3
"""
Database Connection Test Script
Tests connectivity to PostgreSQL database and provides diagnostic information.
"""

import os
import sys
from datetime import datetime
from dotenv import load_dotenv
import psycopg2
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError, OperationalError

# Load environment variables
load_dotenv()

def get_db_config():
    """Get database configuration from environment"""
    return {
        'host': os.getenv('DB_HOST', '34.121.161.198'),
        'port': int(os.getenv('DB_PORT', '5432')),
        'database': os.getenv('DB_NAME', 'cologictest'),
        'user': os.getenv('DB_USER', 'testuser'),
        'password': os.getenv('DB_PASSWORD', 'gE5RtMsbrvkqBYw')
    }

def test_raw_connection():
    """Test raw psycopg2 connection"""
    print("\n🔌 Testing Raw PostgreSQL Connection...")
    
    config = get_db_config()
    
    try:
        conn = psycopg2.connect(
            host=config['host'],
            port=config['port'],
            database=config['database'],
            user=config['user'],
            password=config['password'],
            connect_timeout=10
        )
        
        cursor = conn.cursor()
        cursor.execute("SELECT version(), current_database(), current_user, now();")
        result = cursor.fetchone()
        
        print("✅ Raw connection successful!")
        print(f"   PostgreSQL Version: {result[0]}")
        print(f"   Database: {result[1]}")
        print(f"   User: {result[2]}")
        print(f"   Server Time: {result[3]}")
        
        cursor.close()
        conn.close()
        return True
        
    except psycopg2.OperationalError as e:
        print("❌ Raw connection failed!")
        print(f"   Error: {e}")
        return False
    except Exception as e:
        print("❌ Unexpected error in raw connection!")
        print(f"   Error: {e}")
        return False

def test_sqlalchemy_connection():
    """Test SQLAlchemy connection"""
    print("\n⚙️ Testing SQLAlchemy Connection...")
    
    config = get_db_config()
    
    # Create connection string
    connection_string = (
        f"postgresql://{config['user']}:{config['password']}@"
        f"{config['host']}:{config['port']}/{config['database']}"
    )
    
    try:
        # Create engine with timeout settings
        engine = create_engine(
            connection_string,
            pool_timeout=10,
            pool_recycle=300,
            connect_args={
                'connect_timeout': 10,
                'application_name': 'Cologic_DB_Test'
            }
        )
        
        # Test connection
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 'SQLAlchemy connection successful' as message"))
            message = result.fetchone()[0]
            print(f"✅ {message}")
            
            # Test schema access
            result = conn.execute(text("SELECT schema_name FROM information_schema.schemata WHERE schema_name IN ('inventory', 'admin')"))
            schemas = [row[0] for row in result.fetchall()]
            print(f"   Available schemas: {schemas}")
            
            return True
            
    except OperationalError as e:
        print("❌ SQLAlchemy connection failed!")
        print(f"   Error: {e}")
        return False
    except SQLAlchemyError as e:
        print("❌ SQLAlchemy error!")
        print(f"   Error: {e}")
        return False
    except Exception as e:
        print("❌ Unexpected error in SQLAlchemy connection!")
        print(f"   Error: {e}")
        return False

def test_tables_access():
    """Test access to specific tables"""
    print("\n📋 Testing Table Access...")
    
    config = get_db_config()
    connection_string = (
        f"postgresql://{config['user']}:{config['password']}@"
        f"{config['host']}:{config['port']}/{config['database']}"
    )
    
    try:
        engine = create_engine(connection_string, connect_args={'connect_timeout': 10})
        
        with engine.connect() as conn:
            # Test critical tables
            tables_to_test = [
                ('admin.Logins', 'SELECT COUNT(*) FROM admin."Logins"'),
                ('inventory.brands', 'SELECT COUNT(*) FROM inventory.brands'),
                ('inventory.stores', 'SELECT COUNT(*) FROM inventory.stores'),
                ('inventory.products', 'SELECT COUNT(*) FROM inventory.products'),
                ('inventory.inventories', 'SELECT COUNT(*) FROM inventory.inventories'),
                ('inventory.secondaryorders', 'SELECT COUNT(*) FROM inventory.secondaryorders')
            ]
            
            for table_name, query in tables_to_test:
                try:
                    result = conn.execute(text(query))
                    count = result.fetchone()[0]
                    print(f"   ✅ {table_name}: {count} records")
                except Exception as e:
                    print(f"   ❌ {table_name}: {e}")
                    
        return True
        
    except Exception as e:
        print(f"❌ Table access test failed: {e}")
        return False

def main():
    """Main test function"""
    print("=" * 60)
    print("🧪 COLOGIC DATABASE CONNECTION TEST")
    print("=" * 60)
    print(f"⏰ Test Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    config = get_db_config()
    print(f"🎯 Target Database: {config['user']}@{config['host']}:{config['port']}/{config['database']}")
    
    # Run tests
    raw_success = test_raw_connection()
    sqlalchemy_success = test_sqlalchemy_connection() if raw_success else False
    table_success = test_tables_access() if sqlalchemy_success else False
    
    # Summary
    print("\n" + "=" * 60)
    print("📊 TEST SUMMARY")
    print("=" * 60)
    print(f"Raw Connection: {'✅ PASS' if raw_success else '❌ FAIL'}")
    print(f"SQLAlchemy: {'✅ PASS' if sqlalchemy_success else '❌ FAIL'}")
    print(f"Table Access: {'✅ PASS' if table_success else '❌ FAIL'}")
    
    if not raw_success:
        print("\n🚨 RECOMMENDATIONS:")
        print("1. Check if you're connected to the correct network/VPN")
        print("2. Verify the database server is running and accessible")
        print("3. Check firewall settings on both client and server")
        print("4. Confirm database credentials are correct")
        print("5. Try connecting from a different network/location")
        
    return raw_success and sqlalchemy_success and table_success

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)