# Cologic ERP API Documentation

## Base URL
```
Development: http://localhost:8000
Production: TBD
```

## Authentication

All protected endpoints require a valid JWT token in the Authorization header:
```
Authorization: Bearer <access_token>
```

## Endpoints

### System Endpoints

#### GET `/`
API information and available endpoints

**Response:**
```json
{
  "message": "Cologic ERP API - Flask Version",
  "version": "1.0.0",
  "endpoints": {
    "health": "/api/v1/health",
    "login": "/api/v1/auth/login",
    "refresh": "/api/v1/auth/refresh",
    "profile": "/api/v1/auth/profile"
  }
}
```

#### GET `/api/v1/health`
Health check endpoint

**Response:**
```json
{
  "status": "healthy",
  "message": "Cologic ERP Flask API is running",
  "timestamp": "2025-10-26T10:30:00.000Z"
}
```

### Authentication Endpoints

#### POST `/api/v1/auth/login`
Authenticate user and receive JWT tokens

**Request Body:**
```json
{
  "email": "user@example.com",
  "password": "password123",
  "tenantCode": "optional",
  "companyId": 1,
  "rememberMe": false
}
```

**Success Response (200):**
```json
{
  "isSuccess": true,
  "message": "Login successful",
  "user": {
    "login_iid": 123,
    "login_email_id": "user@example.com",
    "user_name": "John Doe",
    "full_name": "John Doe",
    "status_id": 1,
    "is_active": true,
    "loginID": "123",
    "userID": 123,
    "sessionId": "flask_session_123"
  },
  "tokens": {
    "access": "eyJ0eXAiOiJKV1Q...",
    "refresh": "eyJ0eXAiOiJKV1Q..."
  }
}
```

**Error Response (401):**
```json
{
  "isSuccess": false,
  "message": "Invalid email or password",
  "errors": {
    "credentials": ["Invalid email or password"]
  }
}
```

#### POST `/api/v1/auth/refresh`
Refresh access token using refresh token

**Headers:**
```
Authorization: Bearer <refresh_token>
```

**Success Response (200):**
```json
{
  "isSuccess": true,
  "message": "Token refreshed successfully",
  "tokens": {
    "access": "eyJ0eXAiOiJKV1Q..."
  }
}
```

#### GET `/api/v1/auth/profile`
Get current user profile

**Headers:**
```
Authorization: Bearer <access_token>
```

**Success Response (200):**
```json
{
  "isSuccess": true,
  "message": "Profile retrieved successfully",
  "user": {
    "login_iid": 123,
    "login_email_id": "user@example.com",
    "user_name": "John Doe",
    "full_name": "John Doe",
    "profile_file": null,
    "customer_id": null,
    "supplier_id": null,
    "employee_id": 456,
    "status_id": 1,
    "last_login_date": "2025-10-26T10:30:00.000Z",
    "site_id": 1,
    "is_active": true,
    "enableDeviceAccess": false,
    "enableForceLogout": false,
    "requirePasswordReset": false,
    "isShareHolder": false,
    "active_sessions": 1
  }
}
```

#### POST `/api/v1/auth/logout`
Logout user and invalidate session

**Headers:**
```
Authorization: Bearer <access_token>
```

**Success Response (200):**
```json
{
  "isSuccess": true,
  "message": "Logout successful"
}
```

## Error Responses

### Common Error Codes

#### 400 Bad Request
```json
{
  "isSuccess": false,
  "message": "Email and password are required",
  "errors": {
    "email": ["Email is required"],
    "password": ["Password is required"]
  }
}
```

#### 401 Unauthorized
```json
{
  "isSuccess": false,
  "message": "Authorization token is required",
  "errors": {
    "token": ["Authorization token is required"]
  }
}
```

#### 401 Token Expired
```json
{
  "isSuccess": false,
  "message": "Token has expired",
  "errors": {
    "token": ["Token has expired"]
  }
}
```

#### 404 Not Found
```json
{
  "isSuccess": false,
  "message": "User not found",
  "errors": {
    "user": ["User not found"]
  }
}
```

#### 500 Internal Server Error
```json
{
  "isSuccess": false,
  "message": "An error occurred during login",
  "errors": {
    "server": ["Internal server error"]
  }
}
```

## JWT Token Structure

### Access Token Claims
```json
{
  "sub": "123",           // User ID
  "user_id": 123,         // User ID (duplicate for convenience)
  "email": "user@example.com",
  "session_id": "uuid-string",
  "iat": 1635000000,      // Issued at
  "exp": 1635003600       // Expires at (1 hour)
}
```

### Refresh Token Claims
```json
{
  "sub": "123",           // User ID
  "user_id": 123,
  "email": "user@example.com",
  "session_id": "uuid-string",
  "iat": 1635000000,      // Issued at
  "exp": 1637592000       // Expires at (30 days)
}
```

## Rate Limiting

Currently no rate limiting implemented. Future versions will include:
- Login attempts: 5 per minute per IP
- API requests: 1000 per hour per user
- Token refresh: 10 per hour per user

## CORS Configuration

**Allowed Origins:**
- Development: `http://localhost:3000`
- Production: TBD

**Allowed Methods:**
- GET, POST, PUT, DELETE, OPTIONS

**Allowed Headers:**
- Content-Type, Authorization

## Database Schema

### admin.Logins Table
The API works with the existing PostgreSQL table structure:

```sql
TABLE admin.Logins (
    LoginIID BIGINT PRIMARY KEY,
    LoginUserID VARCHAR(255),
    LoginEmailID VARCHAR(255) UNIQUE NOT NULL,
    UserName VARCHAR(255),
    LoginPassword VARCHAR(255),
    PasswordSalt VARCHAR(255),
    StatusID SMALLINT,
    LastLoginDate TIMESTAMP,
    LastLoginIP VARCHAR(45),
    -- ... other existing columns
);
```

## Testing Examples

### cURL Examples

**Login:**
```bash
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "user@example.com",
    "password": "password123",
    "companyId": 1
  }'
```

**Get Profile:**
```bash
curl http://localhost:8000/api/v1/auth/profile \
  -H "Authorization: Bearer <access_token>"
```

**Refresh Token:**
```bash
curl -X POST http://localhost:8000/api/v1/auth/refresh \
  -H "Authorization: Bearer <refresh_token>"
```

### Postman Collection
Import these endpoints into Postman for easy testing:
- Base URL: `http://localhost:8000`
- Environment variables: `{{baseUrl}}`, `{{accessToken}}`, `{{refreshToken}}`

## Migration Notes

### From .NET Core API
- Response format maintained for compatibility
- User object structure preserved
- JWT implementation compatible
- Database schema unchanged

### Breaking Changes
- API base path changed from `/api/` to `/api/v1/`
- Some response field names standardized
- Error response format slightly modified

---

**Last Updated**: October 26, 2025  
**API Version**: 1.0.0  
**Status**: Phase 1 Complete