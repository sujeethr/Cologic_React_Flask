# Development Setup Guide

## Prerequisites

### Required Software
- **Python 3.12+** - Backend runtime
- **Node.js 18+** - Frontend runtime  
- **Git** - Version control
- **VS Code** (recommended) - IDE with extensions:
  - Python
  - ES7+ React/Redux/React-Native snippets
  - TypeScript and JavaScript Language Features

### Database Access
- PostgreSQL connection details
- Access to `admin.Logins` table
- Network connectivity to database server

## Step-by-Step Setup

### 1. Clone/Download Project
```bash
cd "C:\Cologic Skien"
# Project should be in Cologic_React_Flask folder
```

### 2. Backend Setup (Flask)

```bash
# Navigate to backend
cd Cologic_React_Flask/backend

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows PowerShell:
.\venv\Scripts\Activate.ps1
# Windows Command Prompt:
venv\Scripts\activate.bat

# Install dependencies
pip install -r requirements.txt

# Create environment file
copy .env.example .env  # Then edit with your database credentials
```

#### Configure Database Connection
Edit `backend/.env`:
```env
# PostgreSQL Database Configuration  
DB_HOST=34.121.161.198          # Your database host
DB_PORT=5432                    # Database port
DB_NAME=cologictest            # Database name
DB_USER=testuser               # Database username
DB_PASSWORD=gE5RtMsbrvkqBYw    # Database password

# Flask Configuration
SECRET_KEY=your-secret-key-change-in-production
JWT_SECRET_KEY=jwt-secret-change-in-production

# API Configuration
API_PORT=8000
CORS_ORIGINS=http://localhost:3000
```

#### Test Backend
```bash
# Start Flask server
python app.py

# Should see:
# ✅ Database connection established
# 🚀 Starting Cologic ERP Flask Server...
# * Running on http://127.0.0.1:8000
```

#### Verify Backend
Open browser to http://localhost:8000 - should see API information.

### 3. Frontend Setup (React)

```bash
# Navigate to frontend (new terminal/command prompt)
cd Cologic_React_Flask/frontend

# Install dependencies
npm install

# Start development server
npm start

# Should automatically open http://localhost:3000
```

#### Verify Frontend
- React app loads at http://localhost:3000
- Shows Cologic ERP login form
- Material-UI components render correctly

### 4. Test Authentication Flow

1. **Open React App**: http://localhost:3000
2. **Try Login**: Use existing user credentials from database
3. **Check Network Tab**: Verify API calls to http://localhost:8000
4. **Successful Login**: Should show welcome dashboard with user details

## Development Workflow

### Daily Startup
1. **Terminal 1 - Backend**:
   ```bash
   cd Cologic_React_Flask/backend
   .\venv\Scripts\Activate.ps1
   python app.py
   ```

2. **Terminal 2 - Frontend**:
   ```bash
   cd Cologic_React_Flask/frontend
   npm start
   ```

### File Structure
```
Cologic_React_Flask/
├── backend/
│   ├── venv/                 # Python virtual environment
│   ├── app.py               # Main Flask application
│   ├── auth.py              # Authentication routes
│   ├── models.py            # Database models
│   ├── requirements.txt     # Python dependencies
│   └── .env                 # Environment variables (create this)
├── frontend/
│   ├── node_modules/        # Node.js dependencies
│   ├── src/
│   │   ├── components/
│   │   │   └── auth/
│   │   │       └── LoginForm.tsx
│   │   ├── services/
│   │   │   └── api.ts       # API service layer
│   │   ├── types/
│   │   │   └── auth.ts      # TypeScript interfaces
│   │   └── App.tsx          # Main React component
│   ├── package.json         # Node.js dependencies
│   └── package-lock.json
├── README.md
├── API_DOCUMENTATION.md
└── SETUP_GUIDE.md          # This file
```

## Troubleshooting

### Backend Issues

#### Database Connection Failed
```
psycopg2.OperationalError: could not connect to server
```
**Solution**: Check `.env` database credentials and network connectivity.

#### Module Not Found
```
ModuleNotFoundError: No module named 'flask'
```
**Solution**: Activate virtual environment and reinstall requirements:
```bash
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

#### Port Already in Use
```
OSError: [WinError 10048] Only one usage of each socket address
```
**Solution**: Stop other Flask/Django processes or change port in `app.py`.

### Frontend Issues

#### npm install Fails
```
npm ERR! code ENOENT
```
**Solution**: Ensure you're in the `frontend` directory and have Node.js installed.

#### CORS Errors
```
Access to fetch at 'http://localhost:8000' from origin 'http://localhost:3000' has been blocked
```
**Solution**: Check Flask CORS configuration in `app.py` and backend `.env` file.

#### TypeScript Errors
```
TS2307: Cannot find module './components/auth/LoginForm'
```
**Solution**: Ensure all TypeScript files exist and have correct imports.

### Authentication Issues

#### Login Returns 401
- Check database user exists with correct email
- Verify password (currently accepting any password for development)
- Check network tab for actual API request/response

#### Token Expired Quickly
- JWT access tokens expire in 1 hour (configurable)
- Use refresh token to get new access token
- Check browser localStorage for tokens

## Development Best Practices

### Code Organization
- **Backend**: Keep routes in separate files as project grows
- **Frontend**: Use component-based architecture
- **Types**: Maintain TypeScript interfaces for API responses

### Git Workflow
```bash
# Create feature branch
git checkout -b feature/user-management

# Make changes and commit
git add .
git commit -m "Add user profile editing"

# Push and create pull request
git push origin feature/user-management
```

### Environment Management
- Never commit `.env` files
- Use different `.env` files for different environments
- Document required environment variables

### Testing
- Test authentication flow after any changes
- Use browser dev tools to debug API calls
- Check both terminal outputs for errors

## IDE Configuration

### VS Code Settings
Create `.vscode/settings.json`:
```json
{
  "python.defaultInterpreterPath": "./backend/venv/Scripts/python.exe",
  "python.terminal.activateEnvironment": true,
  "typescript.preferences.importModuleSpecifier": "relative",
  "editor.formatOnSave": true
}
```

### Recommended Extensions
- **Python** - Python language support
- **Pylance** - Python language server
- **ES7+ React/Redux/React-Native snippets** - React snippets
- **TypeScript Importer** - Auto import for TypeScript
- **REST Client** - Test API endpoints in VS Code

## Next Steps

Once basic setup is working:
1. **Explore API**: Test all authentication endpoints
2. **Customize UI**: Modify React components as needed
3. **Add Features**: Implement Phase 2 modules
4. **Database**: Create additional tables for new features
5. **Deploy**: Set up production environment

---

**Need Help?** 
- Check terminal outputs for detailed error messages
- Review API documentation for endpoint details  
- Test individual components (backend API, frontend components)
- Use browser dev tools to debug client-side issues