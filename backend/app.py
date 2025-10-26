from flask import Flask, request, jsonify, make_response
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timedelta, UTC
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Initialize Flask app
app = Flask(__name__)

# Configuration
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'your-secret-key-change-in-production')
app.config['JWT_SECRET_KEY'] = os.getenv('JWT_SECRET_KEY', 'jwt-secret-change-in-production')
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(hours=1)
app.config['JWT_REFRESH_TOKEN_EXPIRES'] = timedelta(days=30)

# PostgreSQL Database Configuration
app.config['SQLALCHEMY_DATABASE_URI'] = (
    f"postgresql://{os.getenv('DB_USER', 'testuser')}:"
    f"{os.getenv('DB_PASSWORD', 'gE5RtMsbrvkqBYw')}@"
    f"{os.getenv('DB_HOST', '34.121.161.198')}:"
    f"{os.getenv('DB_PORT', '5432')}/"
    f"{os.getenv('DB_NAME', 'cologictest')}"
)
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Initialize extensions
cors = CORS(app, 
    origins=['http://localhost:3000', 'http://127.0.0.1:3000'],
    methods=['GET', 'POST', 'PUT', 'DELETE', 'OPTIONS'],
    allow_headers=['Content-Type', 'Authorization', 'Accept'],
    supports_credentials=True,
    expose_headers=['Content-Type', 'Authorization']
)
jwt = JWTManager(app)

# Handle preflight OPTIONS requests
@app.before_request
def handle_preflight():
    if request.method == "OPTIONS":
        response = make_response()
        response.headers.add("Access-Control-Allow-Origin", "http://localhost:3000")
        response.headers.add('Access-Control-Allow-Headers', "Content-Type,Authorization")
        response.headers.add('Access-Control-Allow-Methods', "GET,PUT,POST,DELETE,OPTIONS")
        return response

# Import models and initialize db
from models import db, CologicUser, UserSession, SecondaryOrder, Inventory, Brand, Store
db.init_app(app)

# Import and register blueprints
from auth import auth_bp
from orders import orders_bp
app.register_blueprint(auth_bp, url_prefix='/api/v1/auth')
app.register_blueprint(orders_bp, url_prefix='/api/v1/orders')

# JWT error handlers
@jwt.expired_token_loader
def expired_token_callback(jwt_header, jwt_payload):
    return jsonify({
        'isSuccess': False,
        'message': 'Token has expired',
        'errors': {'token': ['Token has expired']}
    }), 401

@jwt.invalid_token_loader
def invalid_token_callback(error):
    return jsonify({
        'isSuccess': False,
        'message': 'Invalid token',
        'errors': {'token': ['Invalid token format']}
    }), 401

@jwt.unauthorized_loader
def missing_token_callback(error):
    return jsonify({
        'isSuccess': False,
        'message': 'Authorization token is required',
        'errors': {'token': ['Authorization token is required']}
    }), 401

# Health check endpoint
@app.route('/api/v1/health', methods=['GET'])
def health_check():
    return jsonify({
        'status': 'healthy',
        'message': 'Cologic ERP Flask API is running',
        'timestamp': datetime.now(UTC).isoformat()
    })

# Root endpoint
@app.route('/', methods=['GET'])
def root():
    return jsonify({
        'message': 'Cologic ERP API - Flask Version',
        'version': '1.0.0',
        'endpoints': {
            'health': '/api/v1/health',
            'login': '/api/v1/auth/login',
            'refresh': '/api/v1/auth/refresh',
            'profile': '/api/v1/auth/profile',
            'secondary_orders': '/api/v1/orders/secondary-orders',
            'inventory': '/api/v1/orders/inventory',
            'cities': '/api/v1/orders/cities',
            'brands': '/api/v1/orders/brands'
        }
    })

if __name__ == '__main__':
    with app.app_context():
        # Create tables if they don't exist (for development)
        try:
            # Only create new tables, don't modify existing ones
            db.create_all()
            print("✅ Database connection established")
        except Exception as e:
            print(f"⚠️  Database setup warning: {e}")
    
    print("🚀 Starting Cologic ERP Flask Server...")
    print("📡 API Base URL: http://localhost:8000")
    print("🔐 Auth Endpoints: http://localhost:8000/api/v1/auth/")
    print("🔗 React Frontend: http://localhost:3000")
    app.run(host='0.0.0.0', port=8000, debug=True)