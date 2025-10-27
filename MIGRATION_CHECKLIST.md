# .NET Web API Migration Checklist

🎯 **Objective**: Migrate React frontend from Flask prototype to existing .NET Web API infrastructure

## 📋 Pre-Migration Validation

### ✅ Completed Validations
- [x] **React Frontend Working**: Material-UI components, TypeScript setup
- [x] **Database Connectivity**: PostgreSQL connection validated via Flask
- [x] **Authentication Flow**: JWT-based login system functional
- [x] **Existing .NET Infrastructure**: Cologic.PublicApi operational with Hangfire, Swagger, CORS
- [x] **Business Logic Available**: TransactionBL, WarehouseBL with secondary order methods

### 🔍 Current Status Check
- [ ] **Secondary Order Flow**: Complete validation of React secondary order management
- [ ] **Flask Endpoints Documented**: Map all Flask routes to .NET equivalents
- [ ] **.NET API Analysis**: Identify missing endpoints in Cologic.PublicApi

---

## 🚀 Migration Implementation Plan

### Phase 1: Backend API Endpoints (1-2 days)

#### 1.1 Extend OrderController.cs
```csharp
// Add to: c:\Cologic Skien\Cologic.PublicApi\Controllers\OrderController.cs

[HttpGet]
[Route("secondary-orders")]
public async Task<IActionResult> GetSecondaryOrders(
    int page = 1, int per_page = 25, string search = "", 
    string status = "", string city = "", string start_date = "",
    string end_date = "", string sort_by = "booking_date", 
    string sort_order = "desc")

[HttpPost]
[Route("secondary-orders")] 
public async Task<IActionResult> CreateSecondaryOrder([FromBody] SecondaryOrderDTO orderData)

[HttpGet]
[Route("secondary-orders/{id}")]
public async Task<IActionResult> GetSecondaryOrder(int id)

[HttpPut]
[Route("secondary-orders/{id}")]
public async Task<IActionResult> UpdateSecondaryOrder(int id, [FromBody] SecondaryOrderDTO orderData)

[HttpDelete]
[Route("secondary-orders/{id}")]
public async Task<IActionResult> DeleteSecondaryOrder(int id)

[HttpGet]
[Route("inventory")]
public async Task<IActionResult> GetInventory(/* parameters */)

[HttpGet]
[Route("brands")]
public async Task<IActionResult> GetBrands()

[HttpGet]
[Route("cities")]
public async Task<IActionResult> GetCities()

[HttpGet]
[Route("stores")]
public async Task<IActionResult> GetStores()

[HttpGet]
[Route("warehouses")]
public async Task<IActionResult> GetWarehouses()
```

**Tasks:**
- [ ] Add secondary order CRUD endpoints
- [ ] Add inventory management endpoints  
- [ ] Add master data endpoints (brands, cities, stores)
- [ ] Add dropdown data endpoints
- [ ] Test all endpoints with Swagger

#### 1.2 Authentication Integration
- [ ] Analyze existing SecurityController.cs
- [ ] Adapt authentication for React JWT patterns
- [ ] Update CORS settings for React frontend
- [ ] Test authentication flow

### Phase 2: React Frontend Updates (1-2 days)

#### 2.1 API Service Updates
```typescript
// Update: frontend/src/services/api.ts

const API_BASE_URL = process.env.NODE_ENV === 'production' 
  ? 'https://your-domain.com/api'
  : 'https://localhost:5001/api';  // Change from Flask to .NET

// Update all endpoint mappings:
// OLD: /api/v1/secondary-orders  →  NEW: /api/order/secondary-orders
// OLD: /api/v1/inventory         →  NEW: /api/order/inventory  
// OLD: /api/v1/brands            →  NEW: /api/order/brands
```

**Tasks:**
- [ ] Update API base URL configuration
- [ ] Map all Flask endpoints to .NET endpoints
- [ ] Update authentication headers/tokens
- [ ] Test API integration with .NET backend

#### 2.2 Authentication Flow Updates
- [ ] Update login API call to .NET SecurityController
- [ ] Adapt JWT token handling to .NET format
- [ ] Update user session management
- [ ] Test complete auth flow

#### 2.3 Component Integration Testing
- [ ] Test SecondaryOrders component with .NET API
- [ ] Validate form submissions and data retrieval
- [ ] Test error handling and validation
- [ ] Verify all dropdown populations

### Phase 3: Integration Testing (1-2 days)

#### 3.1 End-to-End Testing
- [ ] Complete secondary order creation flow
- [ ] Test order editing and updates
- [ ] Validate inventory checking
- [ ] Test search and filtering
- [ ] Verify master data operations

#### 3.2 Performance Validation  
- [ ] API response time testing (.NET vs Flask comparison)
- [ ] Frontend loading performance
- [ ] Database query performance
- [ ] Concurrent user testing

#### 3.3 Error Handling
- [ ] Network error scenarios
- [ ] Authentication failures
- [ ] Validation errors
- [ ] Server error responses

---

## 🔄 Endpoint Mapping Reference

### Authentication
| Flask Prototype | .NET Web API | Status |
|-----------------|--------------|---------|
| `POST /api/v1/login` | `POST /api/security/login` | 🔄 To implement |
| `POST /api/v1/refresh` | `POST /api/security/refresh` | 🔄 To implement |
| `GET /api/v1/me` | `GET /api/security/profile` | 🔄 To implement |

### Secondary Orders
| Flask Prototype | .NET Web API | Status |
|-----------------|--------------|---------|
| `GET /api/v1/secondary-orders` | `GET /api/order/secondary-orders` | 🔄 To implement |
| `POST /api/v1/secondary-orders` | `POST /api/order/secondary-orders` | 🔄 To implement |
| `GET /api/v1/secondary-orders/{id}` | `GET /api/order/secondary-orders/{id}` | 🔄 To implement |
| `PUT /api/v1/secondary-orders/{id}` | `PUT /api/order/secondary-orders/{id}` | 🔄 To implement |
| `DELETE /api/v1/secondary-orders/{id}` | `DELETE /api/order/secondary-orders/{id}` | 🔄 To implement |

### Master Data  
| Flask Prototype | .NET Web API | Status |
|-----------------|--------------|---------|
| `GET /api/v1/inventory` | `GET /api/order/inventory` | 🔄 To implement |
| `GET /api/v1/brands` | `GET /api/order/brands` | 🔄 To implement |
| `GET /api/v1/cities` | `GET /api/order/cities` | 🔄 To implement |
| `GET /api/v1/stores` | `GET /api/order/stores` | 🔄 To implement |
| `GET /api/v1/warehouses` | `GET /api/order/warehouses` | 🔄 To implement |

---

## 🧪 Testing Strategy

### 1. Backend API Testing
```bash
# Test .NET Web API endpoints
curl -X GET "https://localhost:5001/api/order/secondary-orders" \
  -H "Authorization: Bearer {token}"

# Test with Swagger UI
# Navigate to: https://localhost:5001/swagger
```

### 2. Frontend Integration Testing  
```bash
# Start .NET Web API
cd "c:\Cologic Skien\Cologic.Erp"
dotnet run --project ..\Cologic.PublicApi\Cologic.PublicApi.csproj

# Start React frontend (separate terminal)
cd "c:\Cologic Skien\Cologic_React_Flask\frontend"
npm start

# Test integration
# Navigate to: http://localhost:3000
```

### 3. Database Validation
- [ ] Verify Entity Framework models match Flask SQLAlchemy models
- [ ] Test data consistency between systems
- [ ] Validate relationship mappings
- [ ] Check constraint enforcement

---

## ⚠️ Risk Mitigation

### Technical Risks
1. **Authentication Integration Issues**
   - *Mitigation*: Test auth flow early, use standard JWT patterns
   
2. **Data Format Differences**
   - *Mitigation*: Document and test all DTOs, use TypeScript interfaces
   
3. **Performance Degradation**
   - *Mitigation*: Benchmark before/after, optimize queries if needed

### Business Risks
1. **Functionality Gaps**
   - *Mitigation*: Complete functional testing against Flask prototype
   
2. **User Training Required**
   - *Mitigation*: UI remains the same, only backend changes

---

## 📊 Success Criteria

### Technical Metrics
- [ ] **API Response Time**: < 100ms (vs ~200ms Flask)
- [ ] **Frontend Load Time**: < 2 seconds
- [ ] **Zero Data Loss**: All operations preserve data integrity
- [ ] **Error Rate**: < 0.5% in production scenarios

### Functional Criteria
- [ ] **Feature Parity**: All Flask functionality replicated
- [ ] **UI Consistency**: React frontend operates identically
- [ ] **Authentication**: Seamless login/logout experience
- [ ] **Data Operations**: CRUD operations function correctly

---

## 🎯 Post-Migration Tasks

### 1. Flask Prototype Cleanup
- [ ] Archive Flask backend code for reference
- [ ] Update documentation to reflect .NET as primary backend
- [ ] Remove Flask dependencies from deployment scripts

### 2. Production Preparation
- [ ] Update CI/CD pipelines for .NET Web API
- [ ] Configure production environment variables
- [ ] Set up monitoring and logging
- [ ] Plan deployment strategy

### 3. Team Transition
- [ ] Update development documentation
- [ ] Train team on .NET Web API debugging
- [ ] Update local development setup guides
- [ ] Create troubleshooting documentation

---

## 📝 Sign-off Checklist

### Technical Sign-off
- [ ] **Backend Lead**: All .NET Web API endpoints implemented and tested
- [ ] **Frontend Lead**: React integration working with .NET backend
- [ ] **Database Lead**: Entity Framework integration validated
- [ ] **DevOps Lead**: Deployment pipeline updated

### Business Sign-off  
- [ ] **Product Owner**: Feature parity confirmed
- [ ] **End Users**: Acceptance testing completed
- [ ] **Project Manager**: Timeline and budget approved
- [ ] **Technical Lead**: Code review and security audit completed

---

*Last Updated: {{ DATE }}*  
*Status: Ready for secondary order flow validation*