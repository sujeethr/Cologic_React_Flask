# Secondary Order Processing - Technical Specification

## Overview

This document defines the technical implementation approach for the Secondary Order Processing system in the React/Flask migration, based on comprehensive analysis of the existing .NET system.

---

## 🎯 System Objectives

1. **Replicate .NET Functionality**: Maintain all existing secondary order features
2. **Enhance User Experience**: Modern UI with better workflow efficiency
3. **Add AI Capabilities**: Google Vertex AI for invoice processing
4. **Improve Performance**: Real-time validation and better response times
5. **Ensure Data Integrity**: Comprehensive business rule validation

---

## 🏗️ Architecture Design

### Backend Architecture (Flask)

```python
# Module Structure
backend/
├── orders/
│   ├── secondary_orders/
│   │   ├── routes.py          # REST API endpoints
│   │   ├── services.py        # Business logic layer
│   │   ├── validators.py      # Business rule validation
│   │   └── models.py          # Database models
│   ├── inventory/
│   │   ├── batch_manager.py   # Batch tracking & validation
│   │   └── stock_validator.py # Real-time inventory checking
│   └── ai_processing/
│       ├── vertex_client.py   # Google Vertex AI integration
│       ├── pdf_processor.py   # Document processing pipeline
│       └── data_parser.py     # AI response parsing
```

### Frontend Architecture (React)

```typescript
// Component Structure
src/components/orders/SecondaryOrders/
├── SecondaryOrderForm.tsx     // Main order entry form
├── ProductSelector.tsx        // Product search & selection
├── BatchSelector.tsx          // Batch code management
├── PDFUploader.tsx           // AI document processing
├── AIProcessingStatus.tsx    // Processing feedback
├── RateCalculator.tsx        // Pricing calculations
├── ValidationPanel.tsx       // Business rule alerts
└── MasterDataDialogs.tsx     // Quick-add modals
```

---

## 🔐 Access Control System

### User Permission Model

```python
# JWT Claims Structure
{
  "user_id": 123,
  "email": "user@example.com",
  "brands": [1, 2, 3],           # Allowed brand IDs
  "cities": [1, 5, 8],           # Allowed city IDs
  "warehouses": [2, 4, 7],       # Allowed warehouse IDs
  "permissions": [
    "secondary_orders.create",
    "secondary_orders.edit",
    "inventory.view"
  ]
}
```

### Backend Access Control

```python
from functools import wraps
from flask_jwt_extended import get_jwt

def require_brand_access(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        claims = get_jwt()
        brand_id = request.json.get('brand_id')
        
        if brand_id not in claims.get('brands', []):
            return jsonify({'error': 'Access denied for this brand'}), 403
            
        return f(*args, **kwargs)
    return decorated_function

@app.route('/api/v1/orders/secondary-orders', methods=['POST'])
@jwt_required()
@require_brand_access
def create_secondary_order():
    # Implementation
    pass
```

### Frontend Permission Filtering

```typescript
// Custom hook for permission-based filtering
export const usePermissionFilter = () => {
  const { user } = useAuth();
  
  const filterProductsByBrand = (products: Product[]) => {
    return products.filter(product => 
      user.brands.includes(product.brand_id)
    );
  };
  
  const filterStoresByCity = (stores: Store[]) => {
    return stores.filter(store => 
      user.cities.includes(store.city_id)
    );
  };
  
  return { filterProductsByBrand, filterStoresByCity };
};
```

---

## 🛒 Order Entry System

### Dual Entry Methods

#### 1. Manual Form Entry

```typescript
interface SecondaryOrderForm {
  // Header Information
  brand: { id: number; name: string };
  store: { id: number; name: string };
  city: { id: number; name: string };
  invoice_number: string;
  invoice_date: Date;
  delivery_required_date: Date;
  
  // Line Items
  items: SecondaryOrderItem[];
  
  // Totals
  subtotal: number;
  delivery_charge: number;
  tax_amount: number;
  total_amount: number;
}

interface SecondaryOrderItem {
  product_id: number;
  product_name: string;
  sku: string;
  batch_code: string;
  quantity: number;
  unit_price: number;
  discount?: number;
  line_total: number;
  
  // Batch Information
  manufacturing_date?: Date;
  expiry_date?: Date;
  available_quantity: number;
}
```

#### 2. AI-Powered PDF Processing

```python
# Google Vertex AI Integration
class VertexAIProcessor:
    def __init__(self, project_id: str, location: str, credentials_path: str):
        self.client = VertexAIClient(project_id, location, "google", "gemini-2.0-flash", credentials_path)
    
    async def process_invoice_pdf(self, file_uri: str) -> Dict:
        """Process uploaded PDF and extract order information"""
        prompt = self._get_extraction_prompt()
        response = await self.client.process_document_async(file_uri, prompt)
        return self._parse_ai_response(response)
    
    def _get_extraction_prompt(self) -> str:
        return """
        Extract the following fields from the uploaded document and tabulate it: 
        header, table and table summary as separate tables. Give me the final response as json.
        
        Header:
        "Biller" field represented variably as Biller / Shipper / Bill From
        "Invoice Number" as an Alpha numeric Value
        "Invoice Date" as a Date Value
        
        Table Body:
        "Item" represented as Item / Product / SKU / Description
        "Qty" represented as Qty / Units / Nos as Integers
        "Rate" represented as Rate / Unit Rate / Price as a Rupee Value
        
        Table Summary:
        "Total Amount"
        "CGST"
        "SGST"
        """
```

### Form Pre-filling from AI Results

```typescript
const AIProcessingPanel: React.FC = () => {
  const [processing, setProcessing] = useState(false);
  const [aiResults, setAiResults] = useState<AIExtractionResult | null>(null);
  
  const handlePDFUpload = async (file: File) => {
    setProcessing(true);
    try {
      // Upload to cloud storage
      const fileUri = await uploadToCloudStorage(file);
      
      // Process with AI
      const results = await aiService.processInvoicePDF(fileUri);
      setAiResults(results);
      
      // Pre-fill form
      prefillFormFromAI(results);
    } catch (error) {
      setError('Failed to process PDF');
    } finally {
      setProcessing(false);
    }
  };
  
  const prefillFormFromAI = (results: AIExtractionResult) => {
    // Map AI results to form fields
    setValue('invoice_number', results.header.invoice_number);
    setValue('invoice_date', new Date(results.header.invoice_date));
    
    // Map line items
    const mappedItems = results.table_body.map(item => ({
      product_name: item.item,
      quantity: item.qty,
      unit_price: item.rate,
      // Additional mapping logic
    }));
    
    setValue('items', mappedItems);
  };
};
```

---

## 📦 Product & Inventory Management

### Smart Product Search

```typescript
const ProductSelector: React.FC = () => {
  const { user } = useAuth();
  const [searchTerm, setSearchTerm] = useState('');
  const [products, setProducts] = useState<Product[]>([]);
  
  // Debounced search with brand filtering
  const debouncedSearch = useDebounce(searchTerm, 300);
  
  useEffect(() => {
    if (debouncedSearch) {
      searchProducts();
    }
  }, [debouncedSearch]);
  
  const searchProducts = async () => {
    const results = await productService.searchProducts({
      term: debouncedSearch,
      brand_ids: user.brands,
      city_ids: user.cities,
      inventory_check: true
    });
    setProducts(results);
  };
};
```

### Batch Management & Validation

```python
class BatchValidator:
    def __init__(self, db_session):
        self.db = db_session
    
    async def validate_batch_quantities(self, order_details: List[OrderDetail], city_id: int) -> Tuple[bool, List[str]]:
        """Validate batch quantities against available inventory"""
        errors = []
        
        for detail in order_details:
            # Get inventory for this product/batch in city's warehouses
            inventory = await self._get_inventory_for_city(
                detail.product_id, 
                detail.batch_code, 
                city_id
            )
            
            if not inventory:
                errors.append(f"No inventory found for Product: {detail.product_name}, Batch: {detail.batch_code}")
                continue
            
            available_qty = inventory.quantity_available + inventory.quantity_booked_inward - inventory.quantity_booked_outward
            
            if detail.quantity > available_qty:
                errors.append(f"Insufficient stock for {detail.product_name}. Available: {available_qty}, Requested: {detail.quantity}")
        
        return len(errors) == 0, errors
    
    async def _get_inventory_for_city(self, product_id: int, batch_code: str, city_id: int):
        return await self.db.query(Inventory)\
            .join(Warehouse)\
            .filter(
                Inventory.product_id == product_id,
                Inventory.batch_code == batch_code,
                Warehouse.warehouse_parent_city_id == city_id,
                Warehouse.wh_type == 'own'
            ).first()
```

---

## 💰 Rate Calculation Engine

### Multi-Factor Pricing System

```python
class RateCalculator:
    def __init__(self, db_session):
        self.db = db_session
    
    async def calculate_delivery_charge(self, brand_id: int, invoice_amount: Decimal) -> Decimal:
        """Calculate delivery charge based on brand billing method"""
        brand = await self.db.query(Brand).filter(Brand.brand_id == brand_id).first()
        
        if not brand or not brand.billing_rate:
            return Decimal('0')
        
        if brand.billing_method == 'Percentage':
            return brand.billing_rate * invoice_amount / 100
        elif brand.billing_method == 'Fixed':
            return brand.billing_rate
        elif brand.billing_method == 'Monthly':
            return Decimal('0')  # Monthly billing, no per-order charge
        
        return Decimal('0')
    
    async def calculate_service_rate(self, service_item_id: int, brand_id: int, city_id: int) -> Tuple[Decimal, str]:
        """Calculate service rate with brand discount"""
        # Get base rate from city price list
        city_rate = await self.db.query(CityPriceList)\
            .filter(
                CityPriceList.city_id == city_id,
                CityPriceList.service_item_id == service_item_id
            ).first()
        
        if not city_rate:
            return Decimal('0'), 'No rate found'
        
        # Check for brand discount
        brand_discount = await self.db.query(BrandPriceList)\
            .filter(
                BrandPriceList.brand_id == brand_id,
                BrandPriceList.service_item_id == service_item_id
            ).first()
        
        if brand_discount:
            discounted_rate = city_rate.rate - (city_rate.rate * brand_discount.discount_perc / 100)
            return discounted_rate, 'Brand Discounted'
        
        return city_rate.rate, 'City Rate'
```

### Real-time Rate Updates

```typescript
const RateCalculator: React.FC<{order: SecondaryOrderForm}> = ({ order }) => {
  const [rates, setRates] = useState<RateCalculation>();
  
  useEffect(() => {
    calculateRates();
  }, [order.brand, order.items, order.subtotal]);
  
  const calculateRates = async () => {
    const calculation = await rateService.calculateOrderRates({
      brand_id: order.brand.id,
      invoice_amount: order.subtotal,
      items: order.items
    });
    
    setRates(calculation);
  };
  
  return (
    <Card>
      <CardContent>
        <Typography variant="h6">Rate Calculation</Typography>
        <Grid container spacing={2}>
          <Grid item xs={6}>
            <TextField
              label="Subtotal"
              value={formatCurrency(rates?.subtotal || 0)}
              InputProps={{ readOnly: true }}
            />
          </Grid>
          <Grid item xs={6}>
            <TextField
              label="Delivery Charge"
              value={formatCurrency(rates?.delivery_charge || 0)}
              InputProps={{ readOnly: true }}
            />
          </Grid>
          <Grid item xs={6}>
            <TextField
              label="Tax Amount"
              value={formatCurrency(rates?.tax_amount || 0)}
              InputProps={{ readOnly: true }}
            />
          </Grid>
          <Grid item xs={6}>
            <TextField
              label="Total Amount"
              value={formatCurrency(rates?.total_amount || 0)}
              InputProps={{ readOnly: true }}
              sx={{ fontWeight: 'bold' }}
            />
          </Grid>
        </Grid>
      </CardContent>
    </Card>
  );
};
```

---

## 🔍 Master Data Management

### Quick-Add Workflows

```typescript
const MasterDataDialogs: React.FC = () => {
  const [openDialog, setOpenDialog] = useState<'product' | 'store' | null>(null);
  
  const handleQuickAddProduct = async (productData: Partial<Product>) => {
    try {
      const newProduct = await masterDataService.createProduct({
        ...productData,
        status: 'pending_approval',
        created_by: user.id
      });
      
      // Add to current form
      addProductToOrder(newProduct);
      
      // Show success message
      toast.success('Product added successfully. It will be reviewed for approval.');
    } catch (error) {
      toast.error('Failed to add product');
    }
  };
  
  return (
    <>
      <Dialog open={openDialog === 'product'} onClose={() => setOpenDialog(null)}>
        <DialogTitle>Add New Product</DialogTitle>
        <DialogContent>
          <ProductQuickAddForm onSubmit={handleQuickAddProduct} />
        </DialogContent>
      </Dialog>
      
      <Dialog open={openDialog === 'store'} onClose={() => setOpenDialog(null)}>
        <DialogTitle>Add New Store</DialogTitle>
        <DialogContent>
          <StoreQuickAddForm onSubmit={handleQuickAddStore} />
        </DialogContent>
      </Dialog>
    </>
  );
};
```

---

## 📅 Business Rules & Validation

### Date Restrictions

```python
class BusinessRuleValidator:
    def __init__(self, db_session):
        self.db = db_session
    
    async def validate_order_dates(self, order_data: Dict) -> Tuple[bool, List[str]]:
        """Validate order dates based on operation status"""
        errors = []
        
        # Check if invoice date is not in future
        if order_data['invoice_date'] > date.today():
            errors.append('Invoice date cannot be in the future')
        
        # Check delivery required date
        if order_data['delivery_required_date'] <= order_data['invoice_date']:
            errors.append('Delivery required date must be after invoice date')
        
        # Check if order can be modified based on status
        if order_data.get('id'):
            existing_order = await self.db.query(SecondaryOrder).filter(
                SecondaryOrder.order_no == order_data['id']
            ).first()
            
            if existing_order and existing_order.order_status not in ['Draft', 'Accepted']:
                errors.append(f'Order cannot be modified. Current status: {existing_order.order_status}')
        
        return len(errors) == 0, errors
```

### Order Status Workflow

```python
class OrderStatusManager:
    STATUS_TRANSITIONS = {
        'Draft': ['Accepted', 'Cancelled'],
        'Accepted': ['In_Transit', 'Cancelled'],
        'In_Transit': ['Delivered', 'Returned'],
        'Delivered': ['Completed'],
        'Returned': ['Draft', 'Cancelled'],
        'Cancelled': [],
        'Completed': []
    }
    
    def can_transition_to(self, current_status: str, new_status: str) -> bool:
        """Check if status transition is allowed"""
        return new_status in self.STATUS_TRANSITIONS.get(current_status, [])
    
    async def update_order_status(self, order_id: int, new_status: str, user_id: int) -> bool:
        """Update order status with validation"""
        order = await self.db.query(SecondaryOrder).filter(
            SecondaryOrder.order_no == order_id
        ).first()
        
        if not order:
            raise ValueError('Order not found')
        
        if not self.can_transition_to(order.order_status, new_status):
            raise ValueError(f'Cannot transition from {order.order_status} to {new_status}')
        
        # Update order status
        order.order_status = new_status
        order.updated_by = user_id
        order.updated_date = datetime.utcnow()
        
        # Create audit trail
        await self._create_status_audit(order_id, order.order_status, new_status, user_id)
        
        await self.db.commit()
        return True
```

---

## 📊 Performance Optimization

### Caching Strategy

```python
from flask_caching import Cache
import redis

# Configure Redis cache
cache = Cache(app, config={
    'CACHE_TYPE': 'redis',
    'CACHE_REDIS_URL': 'redis://localhost:6379/0'
})

class CachedMasterDataService:
    @cache.memoize(timeout=3600)  # Cache for 1 hour
    def get_brands_for_user(self, user_id: int) -> List[Dict]:
        """Cache brand list for user"""
        return self.db.query(Brand).filter(
            Brand.brand_id.in_(self._get_user_brands(user_id))
        ).all()
    
    @cache.memoize(timeout=1800)  # Cache for 30 minutes
    def get_products_by_brand(self, brand_id: int) -> List[Dict]:
        """Cache product list by brand"""
        return self.db.query(Product).filter(Product.brand_id == brand_id).all()
```

### Frontend Optimization

```typescript
// React Query for server state caching
export const useProducts = (brandIds: number[], cityIds: number[]) => {
  return useQuery({
    queryKey: ['products', brandIds, cityIds],
    queryFn: () => productService.getProducts({ brandIds, cityIds }),
    staleTime: 5 * 60 * 1000, // 5 minutes
    cacheTime: 10 * 60 * 1000, // 10 minutes
  });
};

// Lazy loading for large forms
const SecondaryOrderForm = lazy(() => import('./SecondaryOrderForm'));
const PDFUploader = lazy(() => import('./PDFUploader'));

// Memoized components to prevent unnecessary re-renders
const ProductSelector = memo(({ onProductSelect, selectedBrands }) => {
  // Component implementation
});
```

---

## 🧪 Testing Strategy

### Backend Testing

```python
import pytest
from unittest.mock import patch, Mock

class TestSecondaryOrderService:
    def test_create_secondary_order_success(self):
        """Test successful order creation"""
        # Arrange
        order_data = {
            'brand_id': 1,
            'store_id': 1,
            'invoice_number': 'INV-001',
            'items': [{'product_id': 1, 'quantity': 10}]
        }
        
        # Act
        result = self.service.create_order(order_data)
        
        # Assert
        assert result.is_success
        assert result.order_id is not None
    
    @patch('services.inventory_service.validate_batch_quantities')
    def test_insufficient_inventory_validation(self, mock_validate):
        """Test inventory validation failure"""
        # Arrange
        mock_validate.return_value = (False, ['Insufficient stock'])
        
        # Act & Assert
        with pytest.raises(ValidationError):
            self.service.create_order(order_data)
```

### Frontend Testing

```typescript
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import SecondaryOrderForm from './SecondaryOrderForm';

describe('SecondaryOrderForm', () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } }
  });
  
  const renderWithProviders = (component) => {
    return render(
      <QueryClientProvider client={queryClient}>
        {component}
      </QueryClientProvider>
    );
  };
  
  test('should validate required fields', async () => {
    renderWithProviders(<SecondaryOrderForm />);
    
    const submitButton = screen.getByText('Save Order');
    fireEvent.click(submitButton);
    
    await waitFor(() => {
      expect(screen.getByText('Brand is required')).toBeInTheDocument();
      expect(screen.getByText('Store is required')).toBeInTheDocument();
    });
  });
  
  test('should submit form with valid data', async () => {
    const mockSubmit = jest.fn();
    renderWithProviders(<SecondaryOrderForm onSubmit={mockSubmit} />);
    
    // Fill form fields
    fireEvent.change(screen.getByLabelText('Invoice Number'), {
      target: { value: 'INV-001' }
    });
    
    // Submit form
    fireEvent.click(screen.getByText('Save Order'));
    
    await waitFor(() => {
      expect(mockSubmit).toHaveBeenCalledWith(expect.objectContaining({
        invoice_number: 'INV-001'
      }));
    });
  });
});
```

---

## 🚀 Deployment Strategy

### Development Environment

```yaml
# docker-compose.yml
version: '3.8'
services:
  backend:
    build: ./backend
    ports:
      - "8000:8000"
    environment:
      - DB_HOST=db
      - REDIS_URL=redis://redis:6379
    depends_on:
      - db
      - redis
  
  frontend:
    build: ./frontend
    ports:
      - "3000:3000"
    depends_on:
      - backend
  
  db:
    image: postgres:15
    environment:
      POSTGRES_DB: cologictest
      POSTGRES_USER: testuser
      POSTGRES_PASSWORD: password
    volumes:
      - postgres_data:/var/lib/postgresql/data
  
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"

volumes:
  postgres_data:
```

### Production Deployment

```bash
# Production deployment script
#!/bin/bash

# Backend deployment with Gunicorn
cd backend
pip install gunicorn
gunicorn --bind 0.0.0.0:8000 --workers 4 app:app

# Frontend build and serve
cd ../frontend
npm run build
serve -s build -l 3000

# Nginx configuration for reverse proxy
# Location: /etc/nginx/sites-available/cologic-erp
server {
    listen 80;
    server_name your-domain.com;
    
    location /api/ {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
    
    location / {
        proxy_pass http://localhost:3000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

---

## 📈 Monitoring & Analytics

### Application Monitoring

```python
from flask import g
import time
import logging

@app.before_request
def before_request():
    g.start_time = time.time()

@app.after_request
def after_request(response):
    response_time = time.time() - g.start_time
    
    # Log API performance
    logging.info(f"API: {request.endpoint} - {response.status_code} - {response_time:.3f}s")
    
    # Track business metrics
    if request.endpoint == 'orders.create_secondary_order' and response.status_code == 200:
        # Track successful order creation
        pass
    
    return response
```

### Error Tracking

```typescript
// Frontend error boundary with error reporting
class ErrorBoundary extends Component {
  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    // Log to monitoring service
    console.error('Application Error:', error, errorInfo);
    
    // Track user actions leading to error
    this.logErrorContext(error, errorInfo);
  }
  
  private logErrorContext(error: Error, errorInfo: ErrorInfo) {
    const context = {
      error_message: error.message,
      component_stack: errorInfo.componentStack,
      user_id: getCurrentUser()?.id,
      timestamp: new Date().toISOString(),
      page_url: window.location.href
    };
    
    // Send to logging service
    errorService.logError(context);
  }
}
```

---

## 📝 Documentation Requirements

### API Documentation
- **OpenAPI/Swagger**: Auto-generated API docs
- **Endpoint Examples**: Request/response samples
- **Authentication Guide**: JWT implementation details
- **Error Codes**: Comprehensive error reference

### User Documentation
- **User Manual**: Step-by-step order creation guide
- **Feature Comparison**: .NET vs React/Flask differences
- **Training Materials**: Video tutorials and guides
- **FAQ**: Common questions and troubleshooting

### Developer Documentation
- **Setup Guide**: Development environment setup
- **Architecture Overview**: System design decisions
- **Code Standards**: Coding conventions and best practices
- **Deployment Guide**: Production deployment procedures

---

This technical specification provides a comprehensive roadmap for implementing the Secondary Order Processing system while maintaining the sophisticated business logic of the existing .NET system and enhancing it with modern technologies and AI capabilities.