#!/usr/bin/env python3
"""
Database migration script to create brand_contracts table
"""
import psycopg2
import os
from pathlib import Path

def run_migration():
    # Database connection parameters from Flask app config
    conn_params = {
        'host': os.getenv('DB_HOST', '136.116.93.165'),
        'database': os.getenv('DB_NAME', 'cologictest'),
        'user': os.getenv('DB_USER', 'testuser'),
        'password': os.getenv('DB_PASSWORD', 'gE5RtMsbrvkqBYw'),
        'port': int(os.getenv('DB_PORT', '5432'))
    }
    
    try:
        # Connect to PostgreSQL
        conn = psycopg2.connect(**conn_params)
        conn.autocommit = True
        cursor = conn.cursor()
        
        print("Connected to PostgreSQL database...")
        
        # Read migration file
        migration_file = Path(__file__).parent.parent / "migrations" / "001_create_brand_contracts.sql"
        
        if not migration_file.exists():
            print(f"Migration file not found: {migration_file}")
            return False
            
        with open(migration_file, 'r') as f:
            migration_sql = f.read()
        
        print("Running brand_contracts table migration...")
        
        # Execute migration
        cursor.execute(migration_sql)
        
        print("✅ Migration completed successfully!")
        print("✅ brand_contracts table created with indexes and constraints")
        
        # Verify the table was created
        cursor.execute("""
            SELECT table_name, column_name, data_type 
            FROM information_schema.columns 
            WHERE table_schema = 'inventory' AND table_name = 'brand_contracts'
            ORDER BY ordinal_position
        """)
        
        columns = cursor.fetchall()
        if columns:
            print(f"✅ Verified: brand_contracts table has {len(columns)} columns")
            for table_name, column_name, data_type in columns[:5]:  # Show first 5 columns
                print(f"   - {column_name}: {data_type}")
        else:
            print("❌ Warning: Could not verify table creation")
        
        cursor.close()
        conn.close()
        return True
        
    except psycopg2.Error as e:
        print(f"❌ Database error: {e}")
        return False
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

if __name__ == "__main__":
    success = run_migration()
    exit(0 if success else 1)