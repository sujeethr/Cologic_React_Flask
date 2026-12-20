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
# Sign-in lifetime in hours (JWT_ACCESS_TOKEN_HOURS in .env). 0 = never expire (no auto logout);
# keep a limit on any shared or deployed server.
_token_hours = float(os.getenv('JWT_ACCESS_TOKEN_HOURS', '1'))
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(hours=_token_hours) if _token_hours > 0 else False
app.config['JWT_REFRESH_TOKEN_EXPIRES'] = timedelta(days=30) if _token_hours > 0 else False

# PostgreSQL Database Configuration
app.config['SQLALCHEMY_DATABASE_URI'] = (
    f"postgresql://{os.getenv('DB_USER', 'testuser')}:"
    f"{os.getenv('DB_PASSWORD', 'gE5RtMsbrvkqBYw')}@"
    f"{os.getenv('DB_HOST', '136.116.93.165')}:"
    f"{os.getenv('DB_PORT', '5432')}/"
    f"{os.getenv('DB_NAME', 'cologictest')}"
)

print(app.config['SQLALCHEMY_DATABASE_URI'])
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Database connection settings for better error handling
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
    'pool_timeout': 10,  # Timeout for getting connection from pool
    'pool_recycle': 300,  # Recycle connections every 5 minutes
    'connect_args': {
        'connect_timeout': 10,  # Connection timeout in seconds
        'application_name': 'Cologic_Flask_API'
    }
}

# Initialize extensions
ALLOWED_ORIGINS = ['http://localhost:3000', 'http://127.0.0.1:3000',
                   'http://localhost:3001']  # 3001: a second dev server (preview tab)
cors = CORS(app,
    origins=ALLOWED_ORIGINS,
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
        origin = request.headers.get('Origin')
        response.headers.add("Access-Control-Allow-Origin",
                             origin if origin in ALLOWED_ORIGINS else "http://localhost:3000")
        response.headers.add('Access-Control-Allow-Headers', "Content-Type,Authorization")
        response.headers.add('Access-Control-Allow-Methods', "GET,PUT,POST,DELETE,OPTIONS")
        return response

# Import models and initialize db
from models import db, CologicUser, UserSession, SecondaryOrder, SecondaryOrderDetail, PrimaryOrder, PrimaryOrderDetail, Inventory, InventoryJournal, Brand, Store, Product, Warehouse, Trip, Vehicle
db.init_app(app)

# Import and register blueprints
from auth import auth_bp
from orders import orders_bp
from contracts import contracts_bp
from warehouse_orders_api import warehouse_orders_bp
from loadout_api import loadout_bp
from sync_api import sync_bp
from assistant_api import assistant_bp
from planning_api import planning_bp
from trips_api import trips_bp
from admin_api import admin_bp
from vehicles_api import fleet_bp
from catalogue_api import catalogue_bp
from agreements_api import agmt_bp
from usage_api import usage_bp
from invoicing_api import invoicing_bp
from payables_api import payables_bp
from transport_api import transport_bp
from billing_api import billing_bp
from primary_orders import primary_orders_bp
from inventory_movement import inventory_bp
from beat_management import beat_management_bp
from routes.invoice_upload import invoice_upload_bp
app.register_blueprint(auth_bp, url_prefix='/api/v1/auth')
app.register_blueprint(orders_bp, url_prefix='/api/v1/orders')
app.register_blueprint(primary_orders_bp, url_prefix='/api/v1/primary-orders')
app.register_blueprint(contracts_bp, url_prefix='/api/v1/contracts')
app.register_blueprint(warehouse_orders_bp, url_prefix='/api/v1')
app.register_blueprint(loadout_bp, url_prefix='/api/v1/loadout')
app.register_blueprint(sync_bp, url_prefix='/api/v1/sync')
app.register_blueprint(assistant_bp, url_prefix='/api/v1/assistant')
app.register_blueprint(planning_bp, url_prefix='/api/v1/planning')
app.register_blueprint(trips_bp, url_prefix='/api/v1/trips')
app.register_blueprint(admin_bp, url_prefix='/api/v1/admin')
app.register_blueprint(fleet_bp, url_prefix='/api/v1/admin/fleet')
app.register_blueprint(catalogue_bp, url_prefix='/api/v1/admin/catalogue')
app.register_blueprint(agmt_bp, url_prefix='/api/v1/admin/agmt')
app.register_blueprint(usage_bp, url_prefix='/api/v1/admin/usage')
app.register_blueprint(invoicing_bp, url_prefix='/api/v1/admin/invoicing')
app.register_blueprint(payables_bp, url_prefix='/api/v1/admin/payables')
app.register_blueprint(transport_bp, url_prefix='/api/v1/transport')
app.register_blueprint(billing_bp, url_prefix='/api/v1/billing')
app.register_blueprint(inventory_bp, url_prefix='/api/v1/inventory')
app.register_blueprint(beat_management_bp, url_prefix='/api/v1/beat-management')
app.register_blueprint(invoice_upload_bp, url_prefix='/api/v1/invoice')

# Swagger documentation setup
swagger_enabled = False
try:
    from flask_restx import Api, Resource
    swagger_enabled = True
    print("[OK] Flask-RESTX available - Swagger will be initialized after routes")
except ImportError:
    print("[INFO] Swagger not available - install flask-restx for API docs")

# JWT error handlers
@jwt.expired_token_loader
def expired_token_callback(jwt_header, jwt_payload):
    return jsonify({
        'isSuccess': False,
        'message': 'You have been logged out. Please login again',
        'errors': {'token': ['You have been logged out. Please login again']}
    }), 401

@jwt.invalid_token_loader
def invalid_token_callback(error):
    return jsonify({
        'isSuccess': False,
        'message': 'You have been logged out. Please login again',
        'errors': {'token': ['You have been logged out. Please login again']}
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
        'swagger_docs': '/api/v1/docs/',
        'endpoints': {
            'health': '/api/v1/health',
            'login': '/api/v1/auth/login',
            'refresh': '/api/v1/auth/refresh',
            'profile': '/api/v1/auth/profile',
            'secondary_orders': '/api/v1/orders/secondary-orders',
            'inventory': '/api/v1/orders/inventory',
            'cities': '/api/v1/orders/cities',
            'brands': '/api/v1/orders/brands',
            'dropdown_brands': '/api/v1/orders/dropdown/brands',
            'dropdown_stores': '/api/v1/orders/dropdown/stores',
            'dropdown_warehouses': '/api/v1/orders/dropdown/warehouses',
            'dropdown_cities': '/api/v1/orders/dropdown/cities',
            'product_search': '/api/v1/orders/dropdown/products/search',
            'product_batches': '/api/v1/orders/dropdown/products/{sku_id}/batches',
            'warehouse_orders': '/api/v1/warehouse-orders',
            'generate_warehouse_order': '/api/v1/warehouse-orders/generate-from-trip'
        }
    })

# API Documentation endpoint
@app.route('/api/v1/endpoints', methods=['GET'])
def api_documentation():
    """Simple API documentation endpoint"""
    return jsonify({
        'api_version': '1.0.0',
        'title': 'Cologic ERP API',
        'description': 'Secondary Orders Management API',
        'base_url': 'http://localhost:8000',
        'swagger_ui': '/api/v1/docs/',
        'authentication': 'Bearer JWT Token required for protected endpoints',
        'endpoints': {
            'Authentication': {
                'POST /api/v1/auth/login': 'User login - returns JWT tokens',
                'POST /api/v1/auth/refresh': 'Refresh JWT token',
                'GET /api/v1/auth/profile': 'Get user profile (protected)'
            },
            'Secondary Orders': {
                'GET /api/v1/orders/secondary-orders': 'List secondary orders with filtering',
                'POST /api/v1/orders/secondary-orders': 'Create new secondary order',
                'GET /api/v1/orders/secondary-orders/{id}': 'Get specific order',
                'PUT /api/v1/orders/secondary-orders/{id}': 'Update order',
                'DELETE /api/v1/orders/secondary-orders/{id}': 'Delete order'
            },
            'Dropdown APIs (.NET Compatible)': {
                'GET /api/v1/orders/dropdown/brands': 'Get brands for dropdown',
                'GET /api/v1/orders/dropdown/stores': 'Get stores filtered by brand/city',
                'GET /api/v1/orders/dropdown/warehouses': 'Get warehouses filtered by brand/city',
                'GET /api/v1/orders/dropdown/cities': 'Get cities filtered by brand',
                'GET /api/v1/orders/dropdown/products/search': 'Search products with filters',
                'GET /api/v1/orders/dropdown/products/{sku_id}/batches': 'Get product batches'
            },
            'Trip Planning': {
                'GET /api/v1/orders/trip-planning/pending-orders': 'Get pending orders for trip planning',
                'GET /api/v1/orders/trip-planning/available-vehicles': 'Get available vehicles for trip assignment',
                'POST /api/v1/orders/trip-planning/assign-trip': 'Assign orders to vehicle (creates trips)',
                'POST /api/v1/orders/trip-planning/unassign-trip': 'Remove orders from trip assignment'
            },
            'Inventory & Lookups': {
                'GET /api/v1/orders/inventory': 'Get inventory items',
                'GET /api/v1/orders/cities': 'Get unique cities',
                'GET /api/v1/orders/brands': 'Get unique brands'
            },
            'Warehouse Orders': {
                'POST /api/v1/warehouse-orders/generate-from-trip': 'Generate warehouse order from trip',
                'GET /api/v1/warehouse-orders/{id}': 'Get warehouse order details',
                'PATCH /api/v1/warehouse-orders/{id}/status': 'Update warehouse order status',
                'POST /api/v1/warehouse-orders/create': 'Create warehouse order directly',
                'GET /api/v1/warehouse-orders/trip/{trip_id}/preview': 'Preview trip warehouse order',
                'GET /api/v1/warehouse-orders/by-trip/{trip_id}': 'Get warehouse orders by trip',
                'POST /api/v1/warehouse-orders/trip/{trip_id}/update': 'Update warehouse orders for trip changes',
                'DELETE /api/v1/warehouse-orders/trip/{trip_id}/delete': 'Delete all warehouse orders for trip'
            }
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
    
    # Initialize Swagger after all routes are defined
    if swagger_enabled:
        try:
            from swagger_config import create_swagger_docs
            swagger_bp, api, swagger_components = create_swagger_docs()
            app.register_blueprint(swagger_bp)
            print("✅ Comprehensive Swagger documentation enabled at: http://localhost:8000/api/v1/docs/")
            print("📋 Available namespaces: auth, orders, dropdown, inventory, system")
        except Exception as e:
            print(f"⚠️  Swagger setup failed: {e}")
    
    print("🚀 Starting Cologic ERP Flask Server...")
    print("📡 API Base URL: http://localhost:8000")
    print("🔐 Auth Endpoints: http://localhost:8000/api/v1/auth/")
    print("🔗 React Frontend: http://localhost:3000")
    app.run(host='0.0.0.0', port=8000, debug=True)