# Google Vertex AI Invoice Extraction - Migration Plan

## Executive Summary

This document outlines the migration plan for the Google Vertex AI-based invoice data extraction feature from the C# .NET application (CologicErp.sln) to the React/Flask application.

**Current Implementation:** ASP.NET Core MVC with AngularJS frontend
**Target Implementation:** React frontend with Flask backend

---

## 🔍 Current System Analysis

### 1. Core Components Identified

#### **Backend Components (C#)**

| Component | Location | Purpose |
|-----------|----------|---------|
| `VertexAIClient.cs` | `Cologic.Utilities.VertexClient` | Google Vertex AI integration client |
| `DataParser.cs` | `Cologic.Framework.GoogleVertex` | Parses AI response JSON |
| `InvoiceDatacs.cs` | `Cologic.Framework.GoogleVertex.Models` | Invoice data model |
| `TableBodyRow.cs` | `Cologic.Framework.GoogleVertex.Models` | Table row data model |
| `DataConverter.cs` | `Cologic.Framework.GoogleVertex.Serializer` | JSON serialization |
| `ImportController.cs` | `Cologic.Portal.Controllers` | Main orchestration controller |
| `SecondaryOrdersController.cs` | `Cologic.Portal.Controllers` | Order submission handler |

#### **Business Logic Components**

| Component | Location | Purpose |
|-----------|----------|---------|
| `ProductDetailBL.cs` | `Cologic.Domain.Warehouse` | Product matching logic |
| `WarehouseBL.cs` | `Cologic.Domain.Warehouse` | Brand/Store/Warehouse matching |
| `TransactionBL.cs` | `Cologic.Domain.Warehouse` | Order processing & validation |
| `ProductCatalogRepository.cs` | `Cologic.Domain.Repository.Warehouse` | Fuzzy product matching |

#### **Frontend Components (AngularJS)**

| Component | Location | Purpose |
|-----------|----------|---------|
| `Upload.cshtml` | `Cologic.Portal/Views/Import` | Upload UI view |
| `UploadFileController.js` | `wwwroot/apps/controller/frameworks` | File upload logic |
| `CRUDController.js` | `wwwroot/apps/controller/frameworks` | Document processing trigger |

---

## 📋 Feature Flow Overview

### **Step 1: Upload Invoice**
```
User Action → File Upload → Server Storage → AI Processing Request
```

**C# Implementation:**
- **Endpoint:** `POST /Import/UploadDocument`
- **Storage:** Physical file system (`wwwroot/uploads/`)
- **Response:** File metadata with public URL

### **Step 2: AI Processing**
```
File URL → Vertex AI API → JSON Response → Parse & Store
```

**C# Implementation:**
- **Endpoint:** `POST /Import/ProcessDocumentAsync`
- **AI Client:** `VertexAIClient.ProcessDocumentAsync()`
- **Model:** `gemini-2.0-flash`
- **Credentials:** `tactile-vial-431915-k3-d44bfe208db7.json`
- **Storage:** Saves JSON to database via `SaveImportFile()`

**AI Prompt Structure:**
```
Extract the following fields from the uploaded document and tabulate it: 
header, table and table summary as separate tables. Give me the final response as json.

Header:
- "Biller" (Biller / Shipper / Bill From)
- "Invoice Number" (Alpha numeric)
- "Invoice Date" (Date)
- "Billed to" (Consignee)
- "City" (Delivery location)

Table Body:
- "Item" (Product / SKU / Description)
- "Qty" (Units / Nos as Integers)
- "Rate" (Unit Rate / Price as Rupee Value)
- "barcode" (Product barcode)
- "ManufacturingDate" (Date)
- "ExpiryDate" (Date)

Table Summary:
- "Total Amount" (Invoice total)
- "Remarks" (Additional notes)
```

### **Step 3: Data Mapping & Pre-filling**
```
Stored JSON → Parse → Match Master Data → Prefill Form → Visual Cues
```

**C# Implementation:**
- **Endpoint:** `GET /Import/GetProcessedData?view=SecondaryOrders&fileId={id}`
- **Parser:** `DataParser` extracts header, table body, and summary
- **Matching Logic:**
  - **Brand Match:** `GetBrandsByLegalName()` - matches "Biller" to brand
  - **City Match:** `GetCityByName()` - matches "City" field
  - **Warehouse Match:** `GetWarehouseByCity()` - finds 'own' warehouse in city
  - **Store Match:** `GetStoreByNameAndCity()` - matches "Billed to" + City
  - **Product Match:** `GetClosestProductMatchAsync()` - Fuzzy matching (70% threshold)
  - **Batch Codes:** `GetProductBatches()` - Available batches for product

**Visual Cues (Implicit):**
- Matched items populate dropdown with pre-selected value
- Batch codes show available quantity: `"BATCH001 (150)"`
- Empty fields indicate no match found

### **Step 4: User Editing**
```
Pre-filled Form → User Review → Manual Corrections → Validation
```

**Editable Fields:**
- All header fields (Brand, Store, City, Invoice details)
- All line items (Products, Quantities, Batch codes)
- Add/Remove line items

### **Step 5: Submission & Processing**
```
Submit → Validate → Create Products/Stores → Save Order → Update Inventory
```

**C# Implementation:**
- **Endpoint:** `POST /SecondaryOrders/Save`
- **Validations:**
  1. Duplicate invoice check
  2. At least one line item
  3. Batch code & quantity required
  4. Duplicate product check
  5. **Batch quantity validation:** `ValidateBatchQuantities()`
     - Checks available stock in warehouse
     - Formula: `(available + booked_inward) - booked_outward`
     - Rejects if requested > available

**Order Creation:**
- Generates order number
- Creates `secondaryorder` record
- Creates `secondaryorderdetail` records
- Links uploaded PDF as attachment
- Updates inventory (outward quantity)
- Creates order journal entry

---

## 🏗️ Migration Architecture

### **Backend (Flask)**

```
backend/
├── services/
│   └── vertex_ai/
│       ├── __init__.py
│       ├── vertex_client.py          # Google Vertex AI client
│       ├── invoice_parser.py         # JSON parsing logic
│       └── models.py                 # Invoice data models
├── routes/
│   └── invoice_upload.py             # NEW: Upload & AI processing endpoints
├── orders/
│   └── secondary_orders/
│       ├── routes.py                 # EXISTING: Reuse order CRUD endpoints
│       ├── services.py               # EXISTING: Reuse business logic
│       ├── validators.py             # EXISTING: Reuse validation rules
│       └── matching.py               # NEW: Fuzzy matching for AI data
└── config/
    └── vertex_ai_config.py           # NEW: AI configuration

Note: Reuse ALL existing backend endpoints:
- GET /api/v1/brands (existing)
- GET /api/v1/stores (existing)  
- GET /api/v1/cities (existing)
- GET /api/v1/products (existing)
- GET /api/v1/inventory/batches (existing)
- POST /api/v1/orders/secondary-orders (existing - reuse for submission)

Only ADD:
- POST /api/v1/invoice/upload (new)
- POST /api/v1/invoice/process (new)
- GET /api/v1/invoice/processed-data/<file_id> (new)
```

### **Frontend (React)**

```
frontend/src/
├── components/
│   └── orders/
│       ├── SecondaryOrders/
│       │   ├── SecondaryOrderList.tsx          # EXISTING - Add "Upload Invoice" button
│       │   └── SecondaryOrderForm.tsx          # EXISTING - Enhance with match badges
│       └── InvoiceUpload/
│           ├── InvoiceUploader.tsx             # NEW: File upload UI
│           ├── InvoiceProcessing.tsx           # NEW: Processing status
│           ├── SplitPaneView.tsx               # NEW: PDF viewer + Form layout
│           ├── PDFViewer.tsx                   # NEW: Left pane PDF display
│           └── MatchBadge.tsx                  # NEW: Visual match indicators
├── services/
│   ├── invoiceUploadService.ts                 # NEW: Upload & AI processing
│   ├── secondaryOrderService.ts                # EXISTING: Reuse for submission
│   ├── brandService.ts                         # EXISTING: Reuse
│   ├── storeService.ts                         # EXISTING: Reuse
│   ├── cityService.ts                          # EXISTING: Reuse
│   ├── productService.ts                       # EXISTING: Reuse
│   └── inventoryService.ts                     # EXISTING: Reuse for batches
└── hooks/
    └── useInvoiceProcessing.ts                 # NEW: State management

UI Change: Add "Upload Invoice" button next to "New Order" in SecondaryOrderList
```

---

## 📝 Detailed Migration Tasks

### **Phase 1: Backend - Google Vertex AI Integration**

#### Task 1.1: Set up Google Cloud Credentials
```python
# backend/config/vertex_ai_config.py

import os
from google.oauth2 import service_account

VERTEX_AI_CONFIG = {
    'project_id': 'tactile-vial-431915-k3',
    'location': 'us-central1',
    'publisher': 'google',
    'model': 'gemini-2.0-flash',
    'credentials_path': os.path.join(
        os.path.dirname(__file__), 
        'credentials',
        'tactile-vial-431915-k3-d44bfe208db7.json'
    )
}

def get_credentials():
    return service_account.Credentials.from_service_account_file(
        VERTEX_AI_CONFIG['credentials_path'],
        scopes=['https://www.googleapis.com/auth/cloud-platform']
    )
```

#### Task 1.2: Create Vertex AI Client
```python
# backend/services/vertex_ai/vertex_client.py

from google.cloud import aiplatform_v1
from google.oauth2 import service_account
from typing import Dict, Any
import json

class VertexAIClient:
    def __init__(self, project_id: str, location: str, credentials_path: str):
        self.project_id = project_id
        self.location = location
        self.credentials = service_account.Credentials.from_service_account_file(
            credentials_path,
            scopes=['https://www.googleapis.com/auth/cloud-platform']
        )
        
        # Initialize the client
        self.client = aiplatform_v1.PredictionServiceClient(
            credentials=self.credentials,
            client_options={
                'api_endpoint': f'{location}-aiplatform.googleapis.com'
            }
        )
    
    async def process_document(
        self, 
        file_uri: str, 
        prompt: str,
        model: str = 'gemini-2.0-flash'
    ) -> str:
        """
        Process a document using Vertex AI Gemini model
        
        Args:
            file_uri: GCS URI or public URL of the PDF
            prompt: Extraction prompt
            model: Model name
            
        Returns:
            JSON string with extracted data
        """
        try:
            model_path = (
                f"projects/{self.project_id}/locations/{self.location}"
                f"/publishers/google/models/{model}"
            )
            
            request = aiplatform_v1.GenerateContentRequest(
                model=model_path,
                contents=[
                    aiplatform_v1.Content(
                        role="USER",
                        parts=[
                            aiplatform_v1.Part(text=prompt),
                            aiplatform_v1.Part(
                                file_data=aiplatform_v1.FileData(
                                    mime_type="application/pdf",
                                    file_uri=file_uri
                                )
                            )
                        ]
                    )
                ]
            )
            
            response = await self.client.generate_content(request)
            
            # Extract text from response
            response_text = response.candidates[0].content.parts[0].text
            
            return response_text
            
        except Exception as e:
            raise Exception(f"Vertex AI processing error: {str(e)}")
```

#### Task 1.3: Create Invoice Parser
```python
# backend/services/vertex_ai/invoice_parser.py

import json
import re
from typing import Dict, List, Any, Optional
from datetime import datetime

class InvoiceParser:
    """Parses AI response JSON into structured invoice data"""
    
    def __init__(self, json_string: str):
        # Clean the JSON string
        cleaned = json_string.replace("```json", "").replace("```", "")
        cleaned = cleaned.replace("Table Body", "TableBody")
        cleaned = cleaned.replace("Table Summary", "TableSummary")
        
        try:
            self.data = json.loads(cleaned)
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON from AI: {str(e)}")
    
    def get_header(self, key: str) -> Optional[str]:
        """Extract header field value"""
        try:
            if 'Header' in self.data and self.data['Header']:
                header = self.data['Header'][0] if isinstance(
                    self.data['Header'], list
                ) else self.data['Header']
                return header.get(key)
        except (KeyError, IndexError, AttributeError):
            return None
    
    def get_summary(self, key: str) -> Optional[str]:
        """Extract summary field value"""
        try:
            if 'TableSummary' in self.data and self.data['TableSummary']:
                summary = self.data['TableSummary'][0] if isinstance(
                    self.data['TableSummary'], list
                ) else self.data['TableSummary']
                return summary.get(key)
        except (KeyError, IndexError, AttributeError):
            return None
    
    def get_table_body_rows(self) -> List[Dict[str, str]]:
        """Extract all table body rows"""
        try:
            if 'TableBody' in self.data and self.data['TableBody']:
                return self.data['TableBody']
            return []
        except (KeyError, AttributeError):
            return []
    
    def get_table_values(self, key: str) -> List[str]:
        """Extract specific column values from table"""
        values = []
        for row in self.get_table_body_rows():
            if key in row:
                values.append(row[key])
        return values

class InvoiceDataModel:
    """Structured invoice data model"""
    
    def __init__(self, parser: InvoiceParser):
        self.parser = parser
        
        # Header fields
        self.biller = parser.get_header("Biller")
        self.invoice_number = parser.get_header("Invoice Number")
        self.invoice_date = self._parse_date(parser.get_header("Invoice Date"))
        self.billed_to = parser.get_header("Billed to")
        self.city = parser.get_header("City")
        
        # Summary fields
        self.total_amount = self._parse_amount(parser.get_summary("Total Amount"))
        self.remarks = parser.get_summary("Remarks")
        
        # Line items
        self.line_items = self._parse_line_items()
    
    def _parse_date(self, date_str: Optional[str]) -> Optional[str]:
        """Parse date string to dd/MM/yyyy format"""
        if not date_str:
            return None
        
        try:
            # Try parsing various date formats
            for fmt in ['%Y-%m-%d', '%d/%m/%Y', '%m/%d/%Y', '%d-%m-%Y']:
                try:
                    dt = datetime.strptime(date_str.strip(), fmt)
                    return dt.strftime('%d/%m/%Y')
                except ValueError:
                    continue
            
            # If no format matches, return as-is
            return date_str
        except Exception:
            return date_str
    
    def _parse_amount(self, amount_str: Optional[str]) -> Optional[int]:
        """Parse amount string to integer"""
        if not amount_str:
            return None
        
        try:
            # Remove currency symbols, commas, etc.
            cleaned = re.sub(r'[^\d.]', '', amount_str)
            return int(float(cleaned))
        except (ValueError, TypeError):
            return None
    
    def _parse_line_items(self) -> List[Dict[str, Any]]:
        """Parse table body rows into line items"""
        items = []
        rows = self.parser.get_table_body_rows()
        
        for row in rows:
            item = {
                'product_name': row.get('Item', ''),
                'barcode': row.get('barcode', ''),
                'quantity': self._parse_quantity(row.get('Qty')),
                'rate': self._parse_amount(row.get('Rate')),
                'manufacturing_date': self._parse_date(row.get('ManufacturingDate')),
                'expiry_date': self._parse_date(row.get('ExpiryDate'))
            }
            items.append(item)
        
        return items
    
    def _parse_quantity(self, qty_str: Optional[str]) -> Optional[float]:
        """Parse quantity string to float"""
        if not qty_str:
            return None
        
        try:
            cleaned = re.sub(r'[^\d.]', '', str(qty_str))
            return float(cleaned)
        except (ValueError, TypeError):
            return None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'header': {
                'biller': self.biller,
                'invoice_number': self.invoice_number,
                'invoice_date': self.invoice_date,
                'billed_to': self.billed_to,
                'city': self.city
            },
            'summary': {
                'total_amount': self.total_amount,
                'remarks': self.remarks
            },
            'line_items': self.line_items
        }
```

#### Task 1.4: Create Upload & Processing Routes
```python
# backend/routes/invoice_upload.py

from flask import Blueprint, request, jsonify
from werkzeug.utils import secure_filename
import os
import uuid
from datetime import datetime
from services.vertex_ai.vertex_client import VertexAIClient
from services.vertex_ai.invoice_parser import InvoiceParser, InvoiceDataModel
from config.vertex_ai_config import VERTEX_AI_CONFIG, get_credentials
from models import db, ImportedFile
from auth.decorators import token_required

invoice_bp = Blueprint('invoice', __name__, url_prefix='/api/v1/invoice')

UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'pdf', 'jpg', 'jpeg', 'png'}

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@invoice_bp.route('/upload', methods=['POST'])
@token_required
def upload_document(current_user):
    """Upload invoice document"""
    
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    file = request.files['file']
    
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    if not allowed_file(file.filename):
        return jsonify({'error': 'Invalid file type'}), 400
    
    try:
        # Generate unique filename
        ext = file.filename.rsplit('.', 1)[1].lower()
        unique_filename = f"{uuid.uuid4()}.{ext}"
        
        # Save file
        filepath = os.path.join(UPLOAD_FOLDER, unique_filename)
        os.makedirs(UPLOAD_FOLDER, exist_ok=True)
        file.save(filepath)
        
        # Generate public URL
        public_url = f"{request.host_url}uploads/{unique_filename}"
        
        # Determine icon
        icon_map = {
            'pdf': '/images/filetypes/pdf.png',
            'jpg': 'Image', 'jpeg': 'Image', 'png': 'Image'
        }
        icon = icon_map.get(ext, '/images/filetypes/file.png')
        
        return jsonify({
            'success': True,
            'file_info': {
                'filename': file.filename,
                'filepath': filepath,
                'public_url': public_url,
                'icon': icon
            }
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@invoice_bp.route('/process', methods=['POST'])
@token_required
def process_document(current_user):
    """Process document with Vertex AI"""
    
    data = request.get_json()
    
    if not data or 'file_url' not in data:
        return jsonify({'error': 'File URL required'}), 400
    
    file_url = data['file_url']
    filename = data.get('filename', 'document.pdf')
    
    try:
        # Get AI prompt from settings
        prompt = get_vertex_prompt()
        
        # Initialize Vertex AI client
        client = VertexAIClient(
            project_id=VERTEX_AI_CONFIG['project_id'],
            location=VERTEX_AI_CONFIG['location'],
            credentials_path=VERTEX_AI_CONFIG['credentials_path']
        )
        
        # Process document
        response_json = await client.process_document(
            file_uri=file_url,
            prompt=prompt,
            model=VERTEX_AI_CONFIG['model']
        )
        
        # Save to database
        imported_file = ImportedFile(
            filename=filename,
            file_content=response_json,
            uploaded_by=current_user.id,
            uploaded_at=datetime.utcnow()
        )
        db.session.add(imported_file)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'file_id': imported_file.id
        }), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

def get_vertex_prompt() -> str:
    """Get extraction prompt from settings or use default"""
    # TODO: Fetch from inventory.settings table
    return """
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

@invoice_bp.route('/processed-data/<int:file_id>', methods=['GET'])
@token_required
def get_processed_data(current_user, file_id):
    """Get processed invoice data with master data matching"""
    
    view_type = request.args.get('view', 'SecondaryOrders')
    
    if view_type != 'SecondaryOrders':
        return jsonify({'error': 'Invalid view type'}), 400
    
    try:
        # Fetch imported file
        imported_file = ImportedFile.query.get(file_id)
        
        if not imported_file:
            return jsonify({'error': 'File not found'}), 404
        
        # Parse JSON
        parser = InvoiceParser(imported_file.file_content)
        invoice_data = InvoiceDataModel(parser)
        
        # Match master data
        from orders.secondary_orders.matching import SecondaryOrderMatcher
        matcher = SecondaryOrderMatcher(invoice_data, current_user)
        
        matched_order = await matcher.match_and_build_order()
        
        return jsonify(matched_order), 200
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500
```

### **Phase 2: Backend - Master Data Matching**

#### Task 2.1: Implement Fuzzy Matching Logic

> **Important:** This matcher component calls your EXISTING backend endpoints/services.
> It does NOT create new API endpoints - it uses existing ones for brands, stores, cities, products.

```python
# backend/orders/secondary_orders/matching.py

from fuzzywuzzy import fuzz
from typing import Optional, Dict, List, Any
from models import Brand, City, Store, Warehouse, Product, Inventory
from services.vertex_ai.invoice_parser import InvoiceDataModel

# Import your EXISTING services/repositories
from services.brand_service import BrandService
from services.store_service import StoreService
from services.city_service import CityService
from services.product_service import ProductService
from services.inventory_service import InventoryService

class SecondaryOrderMatcher:
    """Matches AI-extracted data with master data"""
    
    def __init__(self, invoice_data: InvoiceDataModel, user):
        self.invoice_data = invoice_data
        self.user = user
        
    async def match_and_build_order(self) -> Dict[str, Any]:
        """Match all data and build secondary order structure"""
        
        # Match header data
        brand = await self._match_brand()
        city = await self._match_city()
        warehouse = await self._match_warehouse(city)
        store = await self._match_store(city)
        
        # Match line items
        line_items = await self._match_line_items(brand, warehouse)
        
        return {
            'master_view_model': {
                'invoice_number': self.invoice_data.invoice_number,
                'invoice_date': self.invoice_data.invoice_date,
                'brand': brand,
                'city': city,
                'warehouse': warehouse,
                'branch': store,
                'invoice_amount': self.invoice_data.total_amount,
                'imported_content_file_id': None  # Set externally
            },
            'detail_view_model': line_items
        }
    
    async def _match_brand(self) -> Optional[Dict[str, Any]]:
        """Match biller to brand using EXISTING brand service"""
        biller = self.invoice_data.biller
        
        if not biller:
            return None
        
        # Use EXISTING brand service/endpoint
        brand_service = BrandService()
        brand = await brand_service.get_brand_by_legal_name(biller)
        
        if brand:
            return {
                'key': str(brand['id']),
                'value': brand['name'],
                'match_confidence': 'high'
            }
        
        return None
    
    async def _match_city(self) -> Optional[Dict[str, Any]]:
        """Match city name using EXISTING city service"""
        city_name = self.invoice_data.city
        
        if not city_name:
            return None
        
        # Use EXISTING city service/endpoint
        city_service = CityService()
        city = await city_service.get_city_by_name(city_name)
        
        if city:
            return {
                'key': str(city['id']),
                'value': city['name'],
                'match_confidence': 'high'
            }
        
        return None
    
    async def _match_warehouse(
        self, 
        city: Optional[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        """Find 'own' warehouse in city using EXISTING warehouse service"""
        if not city:
            return None
        
        # Use EXISTING warehouse service/endpoint
        from services.warehouse_service import WarehouseService
        warehouse_service = WarehouseService()
        warehouse = await warehouse_service.get_warehouse_by_city(
            city_id=int(city['key']),
            warehouse_type='own'
        )
        
        if warehouse:
            return {
                'key': str(warehouse['id']),
                'value': warehouse['name'],
                'match_confidence': 'high'
            }
        
        return None
    
    async def _match_store(
        self, 
        city: Optional[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        """Match consignee to store using EXISTING store service"""
        consignee = self.invoice_data.billed_to
        remarks = self.invoice_data.remarks
        
        # Try multiple candidates
        candidates = [c for c in [consignee, remarks] if c]
        
        if not candidates:
            return None
        
        # Use EXISTING store service/endpoint
        store_service = StoreService()
        
        for candidate in candidates:
            # First try with city filter
            if city:
                store = await store_service.get_store_by_name_and_city(
                    store_name=candidate,
                    city_id=int(city['key'])
                )
                
                if store:
                    return {
                        'key': str(store['id']),
                        'value': store['name'],
                        'match_confidence': 'high'
                    }
            
            # Try without city filter
            store = await store_service.get_store_by_name(candidate)
            
            if store:
                return {
                    'key': str(store['id']),
                    'value': store['name'],
                    'match_confidence': 'medium'
                }
        
        return None
    
    async def _match_line_items(
        self, 
        brand: Optional[Dict[str, Any]],
        warehouse: Optional[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Match and enrich line items"""
        
        matched_items = []
        
        for item in self.invoice_data.line_items:
            matched_product = await self._match_product(
                item['product_name'], 
                brand
            )
            
            batch_codes = []
            if matched_product and warehouse:
                batch_codes = await self._get_batch_codes(
                    int(matched_product['key']),
                    int(brand['key']) if brand else None,
                    int(warehouse['key'])
                )
            
            matched_items.append({
                'sku_id': matched_product or {
                    'key': item['product_name'],
                    'value': item['product_name']
                },
                'bar_code': item['barcode'],
                'quantity': item['quantity'],
                'manufacturing_date': item['manufacturing_date'],
                'expiry_date': item['expiry_date'],
                'batch_codes': batch_codes,
                'batch': batch_codes[0] if batch_codes else None
            })
        
        return matched_items
    
    async def _match_product(
        self, 
        product_name: str, 
        brand: Optional[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        """Fuzzy match product by name using EXISTING product service"""
        
        if not product_name:
            return None
        
        # Use EXISTING product service/endpoint to get products
        product_service = ProductService()
        
        if brand:
            products = await product_service.get_products_by_brand(
                brand_id=int(brand['key'])
            )
        else:
            products = await product_service.get_all_products()
        
        if not products:
            return None
        
        # Normalize input
        normalized_input = product_name.strip().lower()
        
        # Calculate fuzzy match scores
        matches = []
        for product in products:
            normalized_name = product['name'].strip().lower()
            
            # Use token set ratio for better matching
            score = fuzz.token_set_ratio(normalized_input, normalized_name)
            
            # Bonus for volume match
            input_volume = self._extract_volume(normalized_input)
            product_volume = self._extract_volume(normalized_name)
            
            if input_volume and product_volume and input_volume == product_volume:
                score += 20
            
            matches.append((product, score))
        
        # Get best match
        best_match = max(matches, key=lambda x: x[1])
        
        # Threshold of 70
        if best_match[1] > 70:
            product = best_match[0]
            return {
                'key': str(product['id']),
                'value': product['name'],
                'match_confidence': 'high' if best_match[1] > 85 else 'medium'
            }
        
        return None
    
    def _extract_volume(self, text: str) -> Optional[str]:
        """Extract volume from product name (e.g., '500ml')"""
        import re
        match = re.search(r'(\d+\s*(?:ml|l))', text.lower())
        return match.group(1) if match else None
    
    async def _get_batch_codes(
        self, 
        product_id: int, 
        brand_id: Optional[int],
        warehouse_id: int
    ) -> List[Dict[str, Any]]:
        """Get available batch codes using EXISTING inventory service"""
        
        # Use EXISTING inventory/batch endpoint
        inventory_service = InventoryService()
        inventories = await inventory_service.get_product_batches(
            product_id=product_id,
            brand_id=brand_id,
            warehouse_id=warehouse_id,
            show_only_available=True
        )
        
        # Format for dropdown with available quantity
        batch_list = []
        for inv in inventories:
            batch_list.append({
                'key': inv['batch_code'],
                'value': f"{inv['batch_code']} ({inv['available_quantity']})",
                'batch_code': inv['batch_code'],
                'available_quantity': inv['available_quantity'],
                'expiry_date': inv.get('expiry_date'),
                'manufacturing_date': inv.get('manufacturing_date')
            })
        
        return batch_list
```

### **Phase 3: Backend - Order Validation & Submission**

#### Task 3.1: Implement Validation Logic
```python
# backend/orders/secondary_orders/validators.py

from typing import List, Tuple, Dict, Any
from models import SecondaryOrder, Inventory, Warehouse

class SecondaryOrderValidator:
    """Validates secondary order data"""
    
    @staticmethod
    async def validate_order(order_data: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """Validate complete order"""
        
        errors = []
        
        # Check duplicate invoice
        duplicate = await SecondaryOrderValidator._check_duplicate_invoice(
            order_data['master_view_model']['invoice_number'],
            order_data['master_view_model']['brand']['key']
        )
        
        if duplicate:
            errors.append(
                f"Invoice with invoice number: {duplicate.invoice_number} "
                f"for Brand: {duplicate.brand.name} already exists in the system."
            )
        
        # Check line items exist
        if not order_data.get('detail_view_model') or \
           len(order_data['detail_view_model']) == 0:
            errors.append(
                "No items found. Please add at least one item before saving."
            )
        
        # Check batch codes and quantities
        for item in order_data.get('detail_view_model', []):
            if not item.get('batch') or not item.get('quantity') or \
               item['quantity'] <= 0:
                errors.append(
                    "Batch code and valid quantity are required for all items."
                )
                break
        
        # Check for duplicate products
        product_ids = [
            int(item['sku_id']['key']) 
            for item in order_data.get('detail_view_model', [])
            if item.get('sku_id') and item['sku_id'].get('key')
        ]
        
        duplicates = [
            pid for pid in set(product_ids) 
            if product_ids.count(pid) > 1
        ]
        
        if duplicates:
            dup_str = ', '.join(map(str, duplicates))
            errors.append(
                f"Duplicate products detected ({dup_str}). "
                "PDF upload matching might have failed. "
                "Please re-verify the products & quantities."
            )
        
        # Validate batch quantities
        if not errors:  # Only if no errors so far
            batch_valid, batch_errors = await SecondaryOrderValidator._validate_batch_quantities(
                order_data['detail_view_model'],
                int(order_data['master_view_model']['city']['key'])
            )
            
            if not batch_valid:
                errors.extend(batch_errors)
        
        return (len(errors) == 0, errors)
    
    @staticmethod
    async def _check_duplicate_invoice(
        invoice_number: str, 
        brand_id: str
    ) -> Optional[SecondaryOrder]:
        """Check if invoice already exists"""
        
        return SecondaryOrder.query.filter_by(
            invoice_number=invoice_number,
            brand_id=int(brand_id)
        ).first()
    
    @staticmethod
    async def _validate_batch_quantities(
        line_items: List[Dict[str, Any]], 
        city_id: int
    ) -> Tuple[bool, List[str]]:
        """Validate batch quantities against available stock"""
        
        errors = []
        
        # Get 'own' warehouse for city
        warehouse = Warehouse.query.filter_by(
            city_id=city_id,
            warehouse_type='own'
        ).first()
        
        if not warehouse:
            errors.append(f"No 'own' warehouse found for city ID {city_id}")
            return (False, errors)
        
        for item in line_items:
            if not item.get('quantity') or item['quantity'] < 0:
                errors.append(
                    f"Invalid quantity ({item.get('quantity')}) for "
                    f"Product: {item['sku_id']['value']}, "
                    f"Batch: {item.get('batch')}"
                )
                continue
            
            # Get inventory for product/batch/warehouse
            inventory = Inventory.query.filter_by(
                product_id=int(item['sku_id']['key']),
                batch_code=item['batch'],
                warehouse_id=warehouse.id
            ).first()
            
            if not inventory:
                errors.append(
                    f"No inventory found in 'own' warehouse for city ID {city_id} "
                    f"for Product: {item['sku_id']['value']}, "
                    f"Batch: {item['batch']}"
                )
                continue
            
            # Calculate available quantity
            available = (
                (inventory.quantity_available or 0) + 
                (inventory.quantity_booked_inward or 0) - 
                (inventory.quantity_booked_outward or 0)
            )
            
            if item['quantity'] > available:
                errors.append(
                    f"Requested quantity ({item['quantity']}) for "
                    f"Product: {item['sku_id']['value']}, "
                    f"Batch: {item['batch']} exceeds available stock ({available}) "
                    f"in 'own' warehouse of city ID {city_id}"
                )
        
        return (len(errors) == 0, errors)
```

#### Task 3.2: Order Submission - REUSE EXISTING ENDPOINT

> **Important:** For order submission, **REUSE your existing secondary order creation endpoint**.
> The AI matching just pre-fills the data - submission uses the same flow as manual entry.

```python
# NO NEW CODE NEEDED FOR ORDER SUBMISSION!
# Your existing POST /api/v1/orders/secondary-orders endpoint handles this.

# The frontend will call your EXISTING endpoint:
# POST /api/v1/orders/secondary-orders
# With the pre-filled data from AI matching

# Example - this is your EXISTING code (no changes needed):
# backend/orders/secondary_orders/services.py

from models import db, SecondaryOrder, SecondaryOrderDetail, Inventory
from datetime import datetime
from typing import Dict, Any

class SecondaryOrderService:
    """Your EXISTING service - no changes needed"""
    
    @staticmethod
    async def create_order(order_data: Dict[str, Any], user_id: int) -> Dict[str, Any]:
        """Your EXISTING create order method"""
        
        try:
            master = order_data['master_view_model']
            details = order_data['detail_view_model']
            
            # Create order
            order = SecondaryOrder(
                order_number=await SecondaryOrderService._get_next_order_number(),
                brand_id=int(master['brand']['key']),
                store_id=int(master['branch']['key']),
                city_id=int(master['city']['key']),
                warehouse_id=int(master['warehouse']['key']),
                invoice_number=master['invoice_number'],
                invoice_date=datetime.strptime(master['invoice_date'], '%d/%m/%Y'),
                invoice_amount=master['invoice_amount'],
                booking_date=datetime.utcnow(),
                order_status='Accepted',
                created_by=user_id,
                order_quantity=sum(item['quantity'] for item in details)
            )
            
            db.session.add(order)
            db.session.flush()  # Get order ID
            
            # Create order details
            for item in details:
                detail = SecondaryOrderDetail(
                    order_id=order.id,
                    product_id=int(item['sku_id']['key']),
                    batch_code=item['batch'],
                    quantity=item['quantity'],
                    manufacturing_date=datetime.strptime(
                        item['manufacturing_date'], '%d/%m/%Y'
                    ) if item.get('manufacturing_date') else None,
                    expiry_date=datetime.strptime(
                        item['expiry_date'], '%d/%m/%Y'
                    ) if item.get('expiry_date') else None
                )
                db.session.add(detail)
            
            # Update inventory (outward booking)
            warehouse_id = int(master['warehouse']['key'])
            brand_id = int(master['brand']['key'])
            
            for item in details:
                inventory = Inventory.query.filter_by(
                    product_id=int(item['sku_id']['key']),
                    batch_code=item['batch'],
                    warehouse_id=warehouse_id,
                    brand_id=brand_id
                ).first()
                
                if inventory:
                    inventory.quantity_booked_outward = \
                        (inventory.quantity_booked_outward or 0) + item['quantity']
            
            # Create order journal
            await SecondaryOrderService._create_order_journal(
                order.id,
                f"Secondary Order no {order.id} booked from "
                f"{master['brand']['value']} to {master['branch']['value']}"
            )
            
            db.session.commit()
            
            return {
                'success': True,
                'order_id': order.id,
                'order_number': order.order_number
            }
            
        except Exception as e:
            db.session.rollback()
            raise e
    
    @staticmethod
    async def _get_next_order_number() -> str:
        """Generate next order number"""
        # TODO: Implement order number generation logic
        last_order = SecondaryOrder.query.order_by(
            SecondaryOrder.id.desc()
        ).first()
        
        if last_order:
            # Extract number and increment
            # Format: SO-YYYY-NNNN
            return f"SO-{datetime.now().year}-{last_order.id + 1:04d}"
        else:
            return f"SO-{datetime.now().year}-0001"
    
    @staticmethod
    async def _create_order_journal(order_id: int, description: str):
        """Create order journal entry"""
        from models import OrderJournal
        
        journal = OrderJournal(
            order_type='Secondary',
            order_number=order_id,
            date_time=datetime.utcnow(),
            description=description
        )
        db.session.add(journal)
```

### **Phase 4: Frontend - React Components**

> **UI Design Note:** The frontend will use a **split-pane layout**:
> - **Left Pane (40%):** PDF/Image viewer showing the uploaded invoice
> - **Right Pane (60%):** Existing secondary order create/edit form (reused)
> - **Enhancement:** Add visual match indicators (colored badges) to form fields
> - **No new forms:** Leverage existing form component with pre-filled data

#### Task 4.1: Add "Upload Invoice" Button to Secondary Order List

```typescript
// Modify your EXISTING SecondaryOrderList component

export const SecondaryOrderList: React.FC = () => {
  const [showUploadModal, setShowUploadModal] = useState(false);

  // Your existing code...

  return (
    <div className="secondary-order-list">
      <div className="header">
        <h2>Secondary Orders</h2>
        <div className="actions">
          {/* Your existing "New Order" button */}
          <button 
            onClick={() => handleNewOrder()}
            className="btn-primary"
          >
            <PlusIcon /> New Order
          </button>

          {/* NEW: Add "Upload Invoice" button next to it */}
          <button 
            onClick={() => setShowUploadModal(true)}
            className="btn-secondary"
          >
            <UploadIcon /> Upload Invoice
          </button>
        </div>
      </div>

      {/* Your existing order list/table */}
      {/* ... */}

      {/* NEW: Upload modal */}
      {showUploadModal && (
        <Modal onClose={() => setShowUploadModal(false)}>
          <InvoiceUploader 
            onProcessingComplete={(fileId, fileUrl) => {
              setShowUploadModal(false);
              // Open split pane view with PDF + Form
              openSplitPaneView(fileId, fileUrl);
            }}
          />
        </Modal>
      )}
    </div>
  );
};
```

#### Task 4.2: Create Invoice Upload Component
```typescript
// frontend/src/components/orders/InvoiceUpload/InvoiceUploader.tsx

import React, { useState, useCallback } from 'react';
import { useDropzone } from 'react-dropzone';
import { uploadDocument, processDocument } from '../../../services/invoiceUploadService';

interface UploadedFile {
  filename: string;
  filepath: string;
  publicUrl: string;
  icon: string;
}

interface InvoiceUploaderProps {
  onProcessingComplete: (fileId: number) => void;
}

export const InvoiceUploader: React.FC<InvoiceUploaderProps> = ({ 
  onProcessingComplete 
}) => {
  const [uploadedFiles, setUploadedFiles] = useState<UploadedFile[]>([]);
  const [isUploading, setIsUploading] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);

  const onDrop = useCallback(async (acceptedFiles: File[]) => {
    setIsUploading(true);
    
    try {
      const uploadPromises = acceptedFiles.map(file => uploadDocument(file));
      const results = await Promise.all(uploadPromises);
      
      setUploadedFiles(prev => [...prev, ...results.map(r => r.file_info)]);
    } catch (error) {
      console.error('Upload error:', error);
      alert('File upload failed');
    } finally {
      setIsUploading(false);
    }
  }, []);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      'application/pdf': ['.pdf'],
      'image/*': ['.jpg', '.jpeg', '.png']
    },
    multiple: true
  });

  const handleProcess = async () => {
    if (uploadedFiles.length === 0) return;

    setIsProcessing(true);

    try {
      const file = uploadedFiles[0]; // Process first file
      const result = await processDocument({
        file_url: file.publicUrl,
        filename: file.filename
      });

      onProcessingComplete(result.file_id);
    } catch (error) {
      console.error('Processing error:', error);
      alert('Document processing failed');
    } finally {
      setIsProcessing(false);
    }
  };

  const handleRemove = (index: number) => {
    setUploadedFiles(prev => prev.filter((_, i) => i !== index));
  };

  return (
    <div className="invoice-uploader">
      <h2>Upload Invoice</h2>

      <div
        {...getRootProps()}
        className={`dropzone ${isDragActive ? 'active' : ''}`}
      >
        <input {...getInputProps()} />
        {isDragActive ? (
          <p>Drop the files here...</p>
        ) : (
          <p>Drag and drop or browse your files into the grid</p>
        )}
      </div>

      {uploadedFiles.length > 0 && (
        <div className="preview-section">
          <h3>Preview</h3>
          <div className="file-list">
            {uploadedFiles.map((file, index) => (
              <div key={index} className="file-item">
                {file.icon === 'Image' ? (
                  <img src={file.publicUrl} alt={file.filename} />
                ) : (
                  <img src={file.icon} alt="file icon" />
                )}
                <span>{file.filename}</span>
                <button onClick={() => handleRemove(index)}>Remove</button>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="actions">
        <button
          onClick={handleProcess}
          disabled={uploadedFiles.length === 0 || isProcessing}
          className="btn-primary"
        >
          {isProcessing ? 'Processing...' : 'Upload & Process'}
        </button>
      </div>

      {isProcessing && (
        <div className="processing-spinner">
          <div className="spinner"></div>
          <p>Processing invoice with AI...</p>
        </div>
      )}
    </div>
  );
};
```

#### Task 4.3: Create Split-Pane View with PDF Viewer
```typescript
// frontend/src/components/orders/InvoiceUpload/SplitPaneView.tsx

import React, { useState, useEffect } from 'react';
import { PDFViewer } from './PDFViewer';
import { getProcessedData } from '../../../services/invoiceUploadService';
import { SecondaryOrderForm } from '../SecondaryOrderForm'; // REUSE EXISTING FORM!

interface SplitPaneViewProps {
  fileId: number;
  fileUrl: string;
}

export const SplitPaneView: React.FC<SplitPaneViewProps> = ({ 
  fileId, 
  fileUrl 
}) => {
  const [orderData, setOrderData] = useState<any>(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    loadProcessedData();
  }, [fileId]);

  const loadProcessedData = async () => {
    try {
      const data = await getProcessedData(fileId, 'SecondaryOrders');
      
      // Transform to match existing form's data structure
      const transformedData = transformToFormData(data);
      setOrderData(transformedData);
    } catch (error) {
      console.error('Error loading processed data:', error);
      alert('Failed to load invoice data');
    } finally {
      setIsLoading(false);
    }
  };

  const transformToFormData = (aiData: any) => {
    // Transform AI response to match your existing SecondaryOrderForm data structure
    return {
      masterViewModel: {
        brandId: aiData.master_view_model.brand?.key,
        brandName: aiData.master_view_model.brand?.value,
        cityId: aiData.master_view_model.city?.key,
        cityName: aiData.master_view_model.city?.value,
        storeId: aiData.master_view_model.branch?.key,
        storeName: aiData.master_view_model.branch?.value,
        warehouseId: aiData.master_view_model.warehouse?.key,
        warehouseName: aiData.master_view_model.warehouse?.value,
        invoiceNumber: aiData.master_view_model.invoice_number,
        invoiceDate: aiData.master_view_model.invoice_date,
        invoiceAmount: aiData.master_view_model.invoice_amount,
        importedContentFileId: fileId,
        // Add match confidence for visual cues
        _matchConfidence: {
          brand: aiData.master_view_model.brand?.match_confidence,
          city: aiData.master_view_model.city?.match_confidence,
          store: aiData.master_view_model.branch?.match_confidence
        }
      },
      detailViewModel: aiData.detail_view_model.map((item: any) => ({
        productId: item.sku_id?.key,
        productName: item.sku_id?.value,
        barcode: item.bar_code,
        quantity: item.quantity,
        batchCode: item.batch?.key || item.batch,
        batchCodes: item.batch_codes || [],
        manufacturingDate: item.manufacturing_date,
        expiryDate: item.expiry_date,
        // Add match confidence for visual cues
        _matchConfidence: item.sku_id?.match_confidence
      }))
    };
  };

  if (isLoading) {
    return (
      <div className="loading-container">
        <div className="spinner"></div>
        <p>Processing invoice with AI...</p>
      </div>
    );
  }

  return (
    <div className="split-pane-container">
      {/* Left Pane: PDF Viewer */}
      <div className="left-pane" style={{ width: '40%', borderRight: '1px solid #ddd' }}>
        <PDFViewer fileUrl={fileUrl} />
      </div>

      {/* Right Pane: Existing Secondary Order Form */}
      <div className="right-pane" style={{ width: '60%', overflowY: 'auto' }}>
        {orderData && (
          <SecondaryOrderForm
            initialData={orderData}
            isFromInvoiceUpload={true}
            showMatchIndicators={true}
          />
        )}
      </div>
    </div>
  );
};

// Inline styles for split pane
const styles = `
.split-pane-container {
  display: flex;
  height: 100vh;
  width: 100%;
}

.left-pane {
  background: #f5f5f5;
  padding: 20px;
  overflow: auto;
}

.right-pane {
  background: white;
  padding: 20px;
}

@media (max-width: 1024px) {
  .split-pane-container {
    flex-direction: column;
  }
  
  .left-pane, .right-pane {
    width: 100% !important;
    height: 50vh;
  }
}
`;
```

```typescript
// frontend/src/components/orders/InvoiceUpload/PDFViewer.tsx

import React, { useEffect, useRef, useState } from 'react';
import * as pdfjsLib from 'pdfjs-dist';

interface PDFViewerProps {
  fileUrl: string;
}

export const PDFViewer: React.FC<PDFViewerProps> = ({ fileUrl }) => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [pdfDoc, setPdfDoc] = useState<any>(null);
  const [currentPage, setCurrentPage] = useState(1);
  const [totalPages, setTotalPages] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    loadPDF();
  }, [fileUrl]);

  const loadPDF = async () => {
    try {
      setIsLoading(true);
      
      // Configure PDF.js worker
      pdfjsLib.GlobalWorkerOptions.workerSrc = 
        'https://cdn.jsdelivr.net/npm/pdfjs-dist@2.10.377/build/pdf.worker.min.js';

      const loadingTask = pdfjsLib.getDocument({
        url: fileUrl,
        disableAutoFetch: true,
        disableStream: true
      });

      const pdf = await loadingTask.promise;
      setPdfDoc(pdf);
      setTotalPages(pdf.numPages);
      
      // Render first page
      await renderPage(pdf, 1);
      
      setIsLoading(false);
    } catch (err: any) {
      console.error('Error loading PDF:', err);
      setError(err.message || 'Failed to load PDF');
      setIsLoading(false);
    }
  };

  const renderPage = async (pdf: any, pageNum: number) => {
    const page = await pdf.getPage(pageNum);
    const canvas = canvasRef.current;
    
    if (!canvas) return;

    const context = canvas.getContext('2d');
    const viewport = page.getViewport({ scale: 1.5 });

    canvas.height = viewport.height;
    canvas.width = viewport.width;

    const renderContext = {
      canvasContext: context!,
      viewport: viewport
    };

    await page.render(renderContext).promise;
    setCurrentPage(pageNum);
  };

  const goToNextPage = () => {
    if (pdfDoc && currentPage < totalPages) {
      renderPage(pdfDoc, currentPage + 1);
    }
  };

  const goToPreviousPage = () => {
    if (pdfDoc && currentPage > 1) {
      renderPage(pdfDoc, currentPage - 1);
    }
  };

  if (isLoading) {
    return (
      <div className="pdf-loading">
        <div className="spinner"></div>
        <p>Loading invoice...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="pdf-error">
        <p>Error loading PDF: {error}</p>
        <button onClick={loadPDF}>Retry</button>
      </div>
    );
  }

  return (
    <div className="pdf-viewer-container">
      <div className="pdf-controls">
        <button 
          onClick={goToPreviousPage} 
          disabled={currentPage === 1}
        >
          Previous
        </button>
        <span>Page {currentPage} of {totalPages}</span>
        <button 
          onClick={goToNextPage} 
          disabled={currentPage === totalPages}
        >
          Next
        </button>
      </div>
      
      <div className="pdf-canvas-wrapper">
        <canvas ref={canvasRef} />
      </div>
    </div>
  );
};
```

#### Task 4.4: Enhance Existing Form with Visual Match Indicators

**Important:** You'll need to enhance your existing `SecondaryOrderForm` component to:
1. Accept `initialData` prop with pre-filled values
2. Accept `showMatchIndicators` prop to enable match badges
3. Display colored badges next to matched fields

```typescript
// Modify your existing SecondaryOrderForm component

interface SecondaryOrderFormProps {
  initialData?: any;
  isFromInvoiceUpload?: boolean;
  showMatchIndicators?: boolean;
  onSubmit?: (data: any) => void;
}

export const SecondaryOrderForm: React.FC<SecondaryOrderFormProps> = ({
  initialData,
  isFromInvoiceUpload = false,
  showMatchIndicators = false,
  onSubmit
}) => {
  // Initialize form with pre-filled data if provided
  const [formData, setFormData] = useState(initialData || getEmptyFormData());

  // Add match confidence indicators to your dropdowns/selects
  const renderFieldWithMatchIndicator = (
    fieldName: string,
    fieldValue: any,
    matchConfidence?: 'high' | 'medium' | 'low'
  ) => {
    return (
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
        {/* Your existing field component */}
        {yourExistingFieldComponent}
        
        {/* Add match indicator badge */}
        {showMatchIndicators && matchConfidence && (
          <MatchBadge confidence={matchConfidence} />
        )}
      </div>
    );
  };

  // Rest of your existing form logic...
};
```

#### Task 4.5: Create Visual Match Badge Component
```typescript
// frontend/src/components/orders/InvoiceUpload/MatchedFieldIndicator.tsx
// Simple badge component to show match confidence

import React from 'react';

interface MatchBadgeProps {
  confidence: 'high' | 'medium' | 'low';
  showLabel?: boolean;
}

export const MatchBadge: React.FC<MatchBadgeProps> = ({ 
  confidence,
  showLabel = true 
}) => {
  const getConfidenceStyle = () => {
    switch (confidence) {
      case 'high':
        return {
          backgroundColor: '#4caf50', // Green
          icon: '✓',
          label: 'AI Matched'
        };
      case 'medium':
        return {
          backgroundColor: '#ff9800', // Orange
          icon: '~',
          label: 'Partial Match'
        };
      case 'low':
        return {
          backgroundColor: '#f44336', // Red
          icon: '?',
          label: 'Uncertain'
        };
    }
  };

  const style = getConfidenceStyle();

  return (
    <span
      className="match-confidence-badge"
      style={{
        backgroundColor: style.backgroundColor,
        color: 'white',
        padding: '4px 10px',
        borderRadius: '12px',
        fontSize: '0.75rem',
        fontWeight: 600,
        display: 'inline-flex',
        alignItems: 'center',
        gap: '4px',
        whiteSpace: 'nowrap'
      }}
      title={`Match confidence: ${confidence}`}
    >
      <span>{style.icon}</span>
      {showLabel && <span>{style.label}</span>}
    </span>
  );
};

// Helper to add border color to input fields based on match confidence
export const getMatchBorderStyle = (confidence?: 'high' | 'medium' | 'low') => {
  if (!confidence) return {};
  
  const colors = {
    high: '#4caf50',
    medium: '#ff9800',
    low: '#f44336'
  };

  return {
    borderColor: colors[confidence],
    borderWidth: '2px',
    borderStyle: 'solid'
  };
};
```

---

## 🚀 Deployment & Testing

### **Testing Strategy**

1. **Unit Tests**
   - Vertex AI client
   - Invoice parser
   - Fuzzy matching logic
   - Validation rules

2. **Integration Tests**
   - End-to-end upload flow
   - Order submission flow
   - Inventory updates

3. **User Acceptance Testing**
   - Upload various invoice formats
   - Verify matching accuracy
   - Test error scenarios

### **Deployment Steps**

1. Deploy backend changes
2. Update Google Cloud credentials
3. Deploy frontend changes
4. Update environment variables
5. Database migrations (if any)
6. Monitor initial usage

---

## 📊 Success Metrics

- **Matching Accuracy:** >85% for products, brands, stores
- **Processing Time:** <30 seconds per invoice
- **User Corrections:** <20% of fields need manual correction
- **Error Rate:** <5% failed uploads

---

## 🔒 Security Considerations

1. **Credentials Management**
   - Store Google Cloud credentials securely
   - Use environment variables
   - Implement key rotation

2. **File Upload Security**
   - Validate file types
   - Scan for malware
   - Limit file sizes
   - Implement rate limiting

3. **Data Privacy**
   - Encrypt uploaded files
   - Audit access logs
   - Comply with data retention policies

---

## 📚 Dependencies

### **Python Packages**
```
google-cloud-aiplatform>=1.38.0
fuzzywuzzy>=0.18.0
python-Levenshtein>=0.21.0
Flask>=2.3.0
SQLAlchemy>=2.0.0
```

### **React Packages**
```
react-dropzone
react-select
axios
```

---

## 🎯 Next Steps

1. ✅ Review and approve plan
2. Set up development environment
3. Implement Phase 1 (Vertex AI integration)
4. Implement Phase 2 (Matching logic)
5. Implement Phase 3 (Validation & submission)
6. Implement Phase 4 (React UI)
7. Testing and refinement
8. Production deployment

---

**Document Version:** 1.0  
**Date:** November 16, 2025  
**Author:** AI Migration Assistant
