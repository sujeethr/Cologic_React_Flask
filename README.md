# Cologic ERP - React + .NET Web API Migration

🚀 **Modern React frontend with enterprise .NET Web API backend**

⚠️ **STRATEGIC UPDATE**: Originally prototyped with Flask, now migrating to existing .NET Web API infrastructure for optimal performance and team efficiency.

## Architecture Overview

### Current State (Development)
```
Cologic_React_Flask/
├── backend/           # Flask REST API (PROTOTYPE - TO BE DEPRECATED)
│   ├── app.py        # Flask application (proof of concept)
│   ├── auth.py       # JWT authentication (prototype)
│   ├── models.py     # SQLAlchemy models (validation)
│   └── requirements.txt
├── frontend/         # React TypeScript app (PRODUCTION READY)
│   ├── src/
│   │   ├── components/
│   │   │   ├── auth/LoginForm.tsx
│   │   │   ├── orders/SecondaryOrders/
│   │   │   └── layout/Dashboard.tsx
│   │   ├── services/
│   │   │   └── api.ts        # API service (to be updated for .NET)
│   │   ├── types/
│   │   │   └── auth.ts       # TypeScript interfaces
│   │   └── App.tsx           # Main React component
│   └── package.json
└── README.md
```

### Target Architecture (.NET Web API Integration)
```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────┐
│     React       │───▶│  .NET Web API    │───▶│ PostgreSQL  │
│   TypeScript    │    │ (Cologic.PublicApi)│    │  Database   │
│   (Frontend)    │    │   (Backend)      │    │             │
└─────────────────┘    └──────────────────┘    └─────────────┘
```

## Technology Stack

### 🎯 Target Production Stack

#### Backend (.NET Web API)
- **.NET 9.0** - Enterprise web framework
- **Entity Framework Core** - Advanced ORM with existing models
- **Hangfire** - Background job processing
- **Swagger/OpenAPI** - API documentation
- **Built-in Authentication** - Enterprise security

#### Frontend (React)
- **React 19** with TypeScript
- **Material-UI** - Component library
- **React Hook Form** - Form handling
- **React Query** - Server state management
- **Axios** - HTTP client

#### Database
- **PostgreSQL** - Production database (existing)
- **Entity Framework Models** - Complete schema with relationships
- **Business Logic** - TransactionBL, WarehouseBL (existing)

### 📦 Legacy/Prototype Components

#### Flask Backend (Proof of Concept)
- **Flask 3.0** - Validated React integration ✅
- **SQLAlchemy** - Confirmed database connectivity ✅
- **JWT Authentication** - Proved auth flow works ✅
- **Status**: Successful prototype, ready for .NET migration

## 🚀 Development Setup

### Current Development (Flask Prototype)

### Prerequisites
- Python 3.12+
- Node.js 18+
- Access to PostgreSQL database

#### Flask Prototype Setup (Current)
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

#### Current Access Points
- **React Frontend**: http://localhost:3000
- **Flask API**: http://localhost:8000 (prototype)
- **API Health**: http://localhost:8000/api/v1/health

### Future .NET Web API Setup
```bash
# Navigate to existing .NET solution
cd "c:\Cologic Skien\Cologic.Erp"
dotnet run --project ..\Cologic.PublicApi\Cologic.PublicApi.csproj
```

#### Target Access Points
- **React Frontend**: http://localhost:3000 (same)
- **.NET Web API**: https://localhost:5001/api (enterprise)
- **Swagger Documentation**: https://localhost:5001/swagger

## Migration Progress

### ✅ Phase 1: Core Infrastructure (COMPLETE)
- JWT-based authentication system
- React login form with Material-UI
- Flask API with PostgreSQL integration
- Token refresh mechanism
- Session management
- Modular dashboard architecture

### 🚧 Phase 2: Business Logic Foundation (IN PROGRESS - 60% Complete)
- **Secondary Order Management** - Form structure and API endpoints
- **Database Models** - SecondaryOrder, Inventory, Brand, Store entities
- **Navigation System** - Modular dashboard with proper routing
- **Component Architecture** - Self-contained, testable modules

### 📋 Phase 2 Upcoming Features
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

### Authentication
- `POST /api/v1/auth/login` - User login
- `POST /api/v1/auth/refresh` - Refresh token
- `GET /api/v1/auth/profile` - Get user profile
- `POST /api/v1/auth/logout` - User logout

### System
- `GET /` - API information
- `GET /api/v1/health` - Health check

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

- **Preserves existing data** in `admin.Logins` table
- **No migration required** - works with current PostgreSQL schema
- **Backward compatible** with existing .NET application
- **Shared database** approach during transition period

## Security Features

- JWT access tokens (1 hour expiry)
- JWT refresh tokens (30 days expiry)
- CORS protection
- SQL injection prevention via SQLAlchemy
- Session tracking and management

## Deployment

### Development
- Flask development server
- React development server
- Local PostgreSQL or remote connection

### Production (Future)
- Gunicorn WSGI server
- Nginx reverse proxy
- Docker containers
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

## Migration Strategy

**Strangler Fig Pattern**: Gradually replace .NET functionality while maintaining business continuity

### ✅ Phase 1: Core Infrastructure (COMPLETE)
- Authentication system with JWT
- Database integration with existing PostgreSQL
- Modular React frontend with Material-UI
- Flask REST API with proper CORS

### 🚧 Phase 2: Business Logic Foundation (60% COMPLETE)
- **Secondary Order System** with AI-powered PDF processing
- **Access Control** with brand/location permissions
- **Inventory Management** with real-time validation
- **Rate Calculation** with multi-factor pricing

### 🚧 Phase 3-6: Advanced Features (PLANNED)
- Comprehensive business rule validation
- Advanced reporting and analytics
- User management and administration
- Performance optimization and legacy retirement

---

**Current Status**: Phase 2 in progress - Secondary Order Processing system under development  
**Next Milestone**: Complete secondary order CRUD with AI integration  
**Target**: Full secondary order system operational by end of Phase 2