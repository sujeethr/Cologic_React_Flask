"""
Google Vertex AI Configuration
"""
import os
from google.oauth2 import service_account

# Vertex AI Configuration
VERTEX_AI_CONFIG = {
    'project_id': 'tactile-vial-431915-k3',
    'location': 'us-central1',
    'publisher': 'google',
    'model': 'gemini-2.5-flash-lite',  # gemini-2.0-flash was retired by Google
    'credentials_path': os.path.join(
        os.path.dirname(__file__), 
        'credentials',
        'tactile-vial-431915-k3-d44bfe208db7.json'
    ),
    # Google Cloud Storage for invoice PDFs (using same bucket as C# app)
    'gcs_bucket': 'cologic-vendor-invoices-samples',
    'gcs_folder': 'uploaded-invoices'
}

def get_credentials():
    """Get Google Cloud credentials"""
    return service_account.Credentials.from_service_account_file(
        VERTEX_AI_CONFIG['credentials_path'],
        scopes=['https://www.googleapis.com/auth/cloud-platform']
    )

# Default AI extraction prompt
DEFAULT_EXTRACTION_PROMPT = """
Extract the following fields from the uploaded document and tabulate it: 
header, table and table summary as separate tables. Give me the final response as json.

Header:
"Biller" field represented variably as Biller / Shipper / Bill From
"Invoice Number" as an Alpha numeric Value
"Invoice Date" as a Date Value
"Billed to" field represented variably as Consignee / Ship To / Bill To
"City" as the delivery location city name

Table Body:
"Item" represented as Item / Product / SKU / Description
"Qty" represented as Qty / Units / Nos as Integers
"Rate" represented as Rate / Unit Rate / Price as a Rupee Value
"barcode" as the product barcode if available
"ManufacturingDate" as a Date Value if available
"ExpiryDate" as a Date Value if available

Table Summary:
"Total Amount" represented as Total / Grand Total / Net Amount as a Rupee Value
"Remarks" any additional notes or comments
"""

def get_extraction_prompt():
    """
    Get AI extraction prompt from database (matching C# implementation)
    """
    try:
        import psycopg2
        # Same database settings as the app (backend/.env)
        conn = psycopg2.connect(
            host=os.getenv('DB_HOST', '127.0.0.1'),
            port=os.getenv('DB_PORT', '5432'),
            dbname=os.getenv('DB_NAME', 'cologictest'),
            user=os.getenv('DB_USER', 'postgres'),
            password=os.getenv('DB_PASSWORD', ''),
        )
        cur = conn.cursor()
        cur.execute("SELECT setting_value FROM inventory.settings WHERE setting_code = 'VERTEX_SECONDARY_PROMPT'")
        row = cur.fetchone()
        cur.close()
        conn.close()
        
        if row and row[0]:
            return row[0]
    except Exception as e:
        print(f"Warning: Could not fetch prompt from database: {e}")
    
    # Fallback to default
    return DEFAULT_EXTRACTION_PROMPT
