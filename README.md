# Cologic ERP - React + Flask Migration

🚀 **Modern web application stack migrating from .NET Core to React + Flask**

## Architecture Overview

```
Cologic_React_Flask/
├── backend/           # Flask REST API
│   ├── app.py        # Main Flask application
│   ├── auth.py       # JWT authentication routes
│   ├── models.py     # SQLAlchemy models
│   ├── requirements.txt
│   ├── .env          # Environment variables
│   └── venv/         # Python virtual environment
├── frontend/         # React TypeScript app
│   ├── src/
│   │   ├── components/
│   │   │   └── auth/
│   │   │       └── LoginForm.tsx
│   │   ├── services/
│   │   │   └── api.ts        # API service with JWT handling
│   │   ├── types/
│   │   │   └── auth.ts       # TypeScript interfaces
│   │   └── App.tsx           # Main React component
│   ├── package.json
│   └── node_modules/
└── README.md         # This file
```

## Technology Stack

### Backend (Flask)
- **Flask 3.0** - Web framework
- **Flask-JWT-Extended** - JWT authentication
- **SQLAlchemy** - Database ORM
- **psycopg2-binary** - PostgreSQL adapter
- **Flask-CORS** - Cross-origin requests

### Frontend (React)
- **React 19** with TypeScript
- **Material-UI** - Component library
- **React Hook Form** - Form handling
- **Axios** - HTTP client
- **Yup** - Form validation

### Database
- **PostgreSQL** - Production database (existing)
- **Schema**: `admin.Logins` table for user authentication

## Quick Start

### Prerequisites
- Python 3.12+
- Node.js 18+
- Access to PostgreSQL database

### Backend Setup
```bash
cd backend
python -m venv venv
.\venv\Scripts\activate  # Windows
pip install -r requirements.txt
python app.py
```

### Frontend Setup
```bash
cd frontend
npm install
npm start
```

### Access Points
- **Frontend**: http://localhost:3000
- **Backend API**: http://localhost:8000
- **API Health**: http://localhost:8000/api/v1/health

## Migration Progress

### ✅ Phase 1: Authentication (COMPLETE)
- JWT-based login system
- React login form with Material-UI
- Flask API with PostgreSQL integration
- Token refresh mechanism
- Session management

### 🚧 Phase 2-6: Coming Soon
- Warehouse Management
- Order Processing
- Inventory Control
- Reports & Analytics
- User Management
- System Administration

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

## Contributing

1. Focus on one use case at a time
2. Maintain backward compatibility
3. Follow TypeScript best practices
4. Use Material-UI components consistently
5. Test authentication flow after changes

## Migration Strategy

**Strangler Fig Pattern**: Gradually replace .NET functionality
- ✅ Phase 1: Authentication system
- 🚧 Phase 2: Core business modules
- 🚧 Phase 3: Advanced features
- 🚧 Phase 4: Admin and reporting
- 🚧 Phase 5: Integration and optimization
- 🚧 Phase 6: Legacy system retirement

---

**Status**: Phase 1 Complete - Authentication system working with Flask + React + PostgreSQL