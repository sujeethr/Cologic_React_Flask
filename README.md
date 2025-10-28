# Cologic ERP - React + Flask API

🚀 **Modern React frontend with Flask REST API backend**

✅ **PRODUCTION FLASK BACKEND**: Full Flask API implementation with PostgreSQL database for production deployment.

## Architecture Overview

### Current State (Production)
```
Cologic_React_Flask/
├── backend/           # Flask REST API (PRODUCTION)
│   ├── app.py        # Flask application with comprehensive API endpoints
│   ├── auth.py       # JWT authentication system
│   ├── models.py     # SQLAlchemy models for database operations
│   ├── orders.py     # Secondary orders and inventory endpoints
│   ├── swagger_config.py    # Complete Swagger/OpenAPI documentation
│   ├── swagger_endpoints.py # Detailed endpoint documentation
│   └── requirements.txt
├── frontend/         # React TypeScript app (PRODUCTION)
│   ├── src/
│   │   ├── components/
│   │   │   ├── auth/LoginForm.tsx
│   │   │   ├── orders/SecondaryOrders/
│   │   │   └── layout/Dashboard.tsx
│   │   ├── services/
│   │   │   └── ordersApi.ts  # Complete API service layer
│   │   ├── types/
│   │   │   └── auth.ts       # TypeScript interfaces
│   │   └── App.tsx           # Main React component
│   └── package.json
└── README.md
```

### Production Architecture (Flask API)
```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────┐
│     React       │───▶│    Flask API     │───▶│ PostgreSQL  │
│   TypeScript    │    │   + SQLAlchemy   │    │  Database   │
│   (Frontend)    │    │   (Backend)      │    │             │
└─────────────────┘    └──────────────────┘    └─────────────┘
```

## Technology Stack

### 🎯 Production Stack

#### Backend (Flask API)
- **Python 3.12+** - Modern Python runtime
- **Flask 3.0** - Lightweight yet powerful web framework
- **SQLAlchemy 2.0** - Advanced Python ORM with declarative models
- **Flask-JWT-Extended** - JWT authentication and authorization
- **Flask-RESTX** - Swagger/OpenAPI documentation with Namespace organization
- **Flask-CORS** - Cross-Origin Resource Sharing support
- **Bcrypt** - Password hashing and security

#### Frontend (React)
- **React 19** with TypeScript
- **Material-UI** - Component library
- **React Hook Form** - Form handling
- **React Query** - Server state management
- **Axios** - HTTP client

#### Database
- **PostgreSQL 14+** - Production database with full schema
- **SQLAlchemy Models** - Complete inventory schema with relationships
- **Database Migrations** - Alembic for version control
- **Connection Pooling** - Production-ready database connections

## 🚀 Development Setup

### Prerequisites
- Python 3.12+
- Node.js 18+
- PostgreSQL 14+ database access

#### Flask Backend Setup
```bash
cd backend
python -m venv venv
.\venv\Scripts\activate  # Windows
pip install -r requirements.txt
python app.py
```

#### React Frontend Setup
```bash
cd frontend
npm install
npm start
```

#### Access Points
- **React Frontend**: http://localhost:3000
- **Flask API**: http://localhost:8000
- **Swagger Documentation**: http://localhost:8000/api/v1/docs/
- **API Health**: http://localhost:8000/api/v1/health

## Development Progress

### ✅ Phase 1: Core Infrastructure (COMPLETE)
- JWT-based authentication system with Flask-JWT-Extended
- React login form with Material-UI components
- Flask API with PostgreSQL integration using SQLAlchemy
- Token refresh mechanism and session management
- Modular dashboard architecture with React Router
- Complete Swagger/OpenAPI documentation with 22+ endpoints

### ✅ Phase 2: Business Logic Foundation (COMPLETE)
- **Secondary Order Management** - Complete CRUD operations and form handling
- **Database Models** - SQLAlchemy models for SecondaryOrder, Products, Brands, Stores
- **API Endpoints** - Full REST API with dropdown data and inventory operations
- **Component Architecture** - Production-ready React TypeScript components
- **Data Integration** - Frontend-backend alignment with proper data mapping

### � Phase 3: Production Enhancements (IN PROGRESS)
- **AI-Powered PDF Processing** - Google Vertex AI integration for invoice extraction
- **Access Control System** - Brand/location-based user permissions
- **Rate Calculation Engine** - Multi-factor pricing with delivery charges
- **Real-time Inventory** - Stock validation with batch tracking
- **Master Data Management** - Quick-add workflows for missing items

### 🚧 Phase 3-6: Advanced Features (PLANNED)
- Advanced Business Logic & Validation Rules
- Comprehensive Reporting & Analytics
- User Management & Administration
- Performance Optimization & Caching
- Legacy System Integration & Retirement

> 📖 **See [PROJECT_PLAN.md](PROJECT_PLAN.md) for comprehensive migration strategy and detailed progress tracking**

## API Endpoints

### 📋 Complete API Documentation
Visit **http://localhost:8000/api/v1/docs/** for interactive Swagger documentation with:
- 22+ documented endpoints across 5 namespaces
- Request/response examples and schemas
- Authentication token testing interface
- Business logic explanations for each endpoint

### Key Endpoint Categories
- **Authentication** - Login, logout, token refresh, user profile
- **Secondary Orders** - CRUD operations for order management
- **Dropdown Data** - Brands, stores, products, batch codes
- **Inventory** - Product search, warehouse filtering, stock validation
- **System** - Health checks, API information

## Environment Configuration

Create `.env` file in backend directory:
```env
# Flask Configuration
SECRET_KEY=your-secret-key-change-in-production
JWT_SECRET_KEY=jwt-secret-change-in-production

# PostgreSQL Database
DB_HOST=your-db-host
DB_PORT=5432
DB_NAME=your-db-name
DB_USER=your-db-user
DB_PASSWORD=your-db-password

# API Configuration
API_PORT=8000
CORS_ORIGINS=http://localhost:3000
```

## Development Workflow

1. **Start Backend**: `python app.py` (Flask on port 8000)
2. **Start Frontend**: `npm start` (React on port 3000)
3. **Test Authentication**: Login with existing user credentials
4. **API Testing**: Use browser or Postman for API endpoints

## Database Integration

- **Production PostgreSQL** with complete inventory schema
- **SQLAlchemy Models** - Full entity relationships and constraints
- **Existing Data Preservation** - Works with current database structure
- **Schema Validation** - Comprehensive data integrity checks

## Security Features

- JWT access tokens (1 hour expiry)
- JWT refresh tokens (30 days expiry)
- CORS protection
- SQL injection prevention via SQLAlchemy
- Session tracking and management

## Deployment

### Development
- Flask development server with auto-reload
- React development server with hot reload
- Direct PostgreSQL database connection

### Production
- Gunicorn WSGI server for Flask API
- Nginx reverse proxy and static file serving
- Docker containerization for scalability
- Environment-based configuration management
- Environment-specific configurations

## Troubleshooting

### Common Issues
1. **Database connection**: Check `.env` credentials
2. **CORS errors**: Verify `CORS_ORIGINS` setting
3. **Token issues**: Check JWT secret keys
4. **Port conflicts**: Ensure ports 3000 and 8000 are available

### Debug Mode
- Flask runs in debug mode by default
- React shows detailed error messages
- Check browser console for frontend issues
- Check terminal for backend logs

## 📚 Documentation

### Planning & Strategy
- 📋 **[PROJECT_PLAN.md](PROJECT_PLAN.md)** - Comprehensive migration plan with progress tracking
- 🛒 **[SECONDARY_ORDER_SPEC.md](SECONDARY_ORDER_SPEC.md)** - Technical specification for secondary order system
- 🏗️ **[ARCHITECTURE.md](frontend/ARCHITECTURE.md)** - Frontend architecture and component design

### Development Guides
- 🚀 **[SETUP_GUIDE.md](SETUP_GUIDE.md)** - Step-by-step development environment setup
- 📖 **[API_DOCUMENTATION.md](API_DOCUMENTATION.md)** - Complete API reference with examples

## Contributing

1. **Review Planning Documents**: Check PROJECT_PLAN.md for current priorities
2. **Follow Architecture Guidelines**: Maintain modular, testable component structure
3. **Implement TypeScript Best Practices**: Strict typing and proper interfaces
4. **Use Material-UI Consistently**: Follow established design patterns
5. **Test All Changes**: Unit tests for components, integration tests for APIs
6. **Update Documentation**: Keep specs and guides current with implementation

## Development Strategy

**Flask-First Approach**: Production-ready Flask backend with comprehensive React frontend

### ✅ Phase 1: Core Infrastructure (COMPLETE)
- JWT authentication system with Flask-JWT-Extended
- PostgreSQL database integration with SQLAlchemy 2.0
- React TypeScript frontend with Material-UI components
- Flask REST API with CORS and comprehensive error handling

### ✅ Phase 2: Business Logic Foundation (COMPLETE)
- **Secondary Order System** - Complete CRUD operations with form validation
- **Inventory Management** - Product search, warehouse filtering, batch tracking
- **Master Data** - Brands, stores, products with dropdown interfaces
- **API Documentation** - Complete Swagger/OpenAPI with 22+ endpoints

### 🚧 Phase 3: Production Enhancements (IN PROGRESS)
- **Product Selection Fixes** - React key optimization and product_id consistency
- **Advanced Filtering** - Warehouse-based product filtering and stock validation
- **Batch Management** - Dynamic batch code retrieval and inventory tracking
- **Performance Optimization** - Database query optimization and caching

---

**Current Status**: Phase 3 in progress - Production enhancement and optimization  
**Next Milestone**: Complete product selection fixes and warehouse filtering  
**Target**: Full secondary order system operational by end of Phase 2