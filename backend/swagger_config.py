from flask_restx import Api, Resource, fields, Namespace
from flask import Blueprint

def create_swagger_docs():
    """Create comprehensive Swagger documentation for Cologic ERP API"""
    
    # Create blueprint for Swagger
    swagger_bp = Blueprint('swagger', __name__, url_prefix='/api/v1')
    
    # Initialize Flask-RESTX API with comprehensive documentation
    api = Api(
        swagger_bp,
        version='1.0.0',
        title='🏢 Cologic ERP API',
        description='''
        **Cologic ERP Flask API - Complete Secondary Orders Management System**
        
        **This API provides comprehensive functionality for:**
        - 🔐 **Authentication & Authorization** (JWT-based)
        - 📦 **Secondary Orders Management** (CRUD operations)
        - 📋 **Inventory Management** (Product catalog & stock)
        - 🏪 **Master Data** (Brands, Stores, Warehouses, Cities)
        - 🔍 **Dynamic Dropdowns** (Cascading filters for forms)
        
        **Base URL**: `http://localhost:8000`
        
        **Frontend**: React TypeScript Application
        **Backend**: Flask + SQLAlchemy + PostgreSQL
        **Authentication**: JWT Bearer Tokens
        ''',
        doc='/docs/',
        authorizations={
            'Bearer': {
                'type': 'apiKey',
                'in': 'header',
                'name': 'Authorization',
                'description': '''
                **JWT Authentication Required**
                
                Format: `Bearer <your_jwt_token>`
                
                Get token from `/api/v1/auth/login` endpoint
                '''
            }
        },
        security='Bearer',
        contact_email='support@cologic.com',
        contact_url='https://cologic.com/support'
    )
    
    # ============================================================================
    # NAMESPACES - Organize endpoints by functionality
    # ============================================================================
    
    ns_auth = api.namespace('auth', 
                           description='🔐 **Authentication & User Management**\n\nJWT-based authentication system')
    
    ns_orders = api.namespace('orders', 
                             description='📦 **Secondary Orders Management**\n\nComplete CRUD operations for secondary orders')
    
    ns_dropdown = api.namespace('dropdown', 
                               description='🔍 **Dynamic Dropdown APIs**\n\nCascading dropdown system for form controls')
    
    ns_inventory = api.namespace('inventory', 
                                description='📋 **Inventory & Master Data**\n\nProduct catalog and inventory management')
    
    ns_contracts = api.namespace('contracts', 
                                description='📋 **Brand Contracts & Pricing**\n\nContract management and brand pricing')
    
    ns_system = api.namespace('system', 
                             description='⚙️ **System & Health**\n\nHealth checks and system information')
    
    # ============================================================================
    # MODELS - Request/Response schemas
    # ============================================================================
    
    # Authentication Models
    login_request = api.model('LoginRequest', {
        'email': fields.String(required=True, description='User email address', example='admin@cologic.com'),
        'password': fields.String(required=True, description='User password', example='password123')
    })
    
    login_response = api.model('LoginResponse', {
        'isSuccess': fields.Boolean(description='Request success status', example=True),
        'message': fields.String(description='Response message', example='Login successful'),
        'access_token': fields.String(description='JWT Access Token', example='eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...'),
        'refresh_token': fields.String(description='JWT Refresh Token', example='eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...'),
        'user': fields.Raw(description='User profile information')
    })
    
    # Secondary Order Models
    secondary_order_create = api.model('SecondaryOrderCreate', {
        'order_brand': fields.Integer(required=True, description='Brand ID', example=1),
        'brand_name': fields.String(required=True, description='Brand Name', example='Vadilal'),
        'order_city': fields.String(required=True, description='City', example='Mumbai'),
        'order_locality': fields.String(description='Locality/Area', example='Andheri West'),
        'store_id': fields.Integer(required=True, description='Store ID', example=105),
        'store_name': fields.String(required=True, description='Store Name', example='Store Mumbai Central'),
        'product_id': fields.Integer(required=True, description='Product ID', example=250),
        'product_name': fields.String(description='Product Name (for display)', example='Malai Kulfi Stick 70ml'),
        'batch_code': fields.String(description='Batch Code', example='BATCH001'),
        'order_qty': fields.Integer(required=True, description='Order Quantity', example=100),
        'unit_price': fields.Float(description='Unit Price', example=25.50),
        'invoice_amount': fields.Float(description='Total Invoice Amount', example=2550.00),
        'comments': fields.String(description='Order Comments', example='Urgent delivery required'),
        'order_number': fields.String(description='Order Number (auto-generated if not provided)', example='S-10-2025-1001'),
        'order_date': fields.String(description='Order Date (YYYY-MM-DD)', example='2025-10-28'),
        'delivery_reqd_date': fields.String(description='Required Delivery Date (YYYY-MM-DD)', example='2025-10-30'),
        'order_status': fields.String(description='Order Status', example='Pending', enum=['Pending', 'Accepted', 'In Progress', 'Completed', 'Cancelled'])
    })
    
    secondary_order_response = api.model('SecondaryOrder', {
        'id': fields.Integer(description='Internal Order ID'),
        'order_no': fields.Integer(description='Order Number (Database)'),
        'order_number': fields.String(description='Order Number (Display)', example='S-10-2025-1001'),
        'order_brand': fields.Integer(description='Brand ID'),
        'brand_name': fields.String(description='Brand Name'),
        'order_city': fields.String(description='City'),
        'order_locality': fields.String(description='Locality'),
        'store_id': fields.Integer(description='Store ID'),
        'store_name': fields.String(description='Store Name'),
        'order_qty': fields.Integer(description='Order Quantity'),
        'invoice_amount': fields.Float(description='Invoice Amount'),
        'cologic_charges': fields.Float(description='Cologic Processing Charges'),
        'order_status': fields.String(description='Current Order Status'),
        'booking_date': fields.String(description='Order Booking Date (ISO format)'),
        'delivery_reqd_date': fields.String(description='Required Delivery Date'),
        'invoice_date': fields.String(description='Invoice Date'),
        'invoice_id': fields.String(description='Invoice Number'),
        'trip_number': fields.String(description='Assigned Trip Number'),
        'vehicle_id': fields.String(description='Assigned Vehicle ID'),
        'origin_warehouse_id': fields.Integer(description='Origin Warehouse ID'),
        'comments': fields.String(description='Order Comments')
    })
    
    # Dropdown Models
    dropdown_option = api.model('DropdownOption', {
        'Key': fields.String(description='Unique identifier for the option', example='1'),
        'Value': fields.String(description='Display text for the option', example='Vadilal Ice Creams')
    })
    
    product_option = api.model('ProductOption', {
        'Key': fields.String(description='Product ID', example='250'),
        'Value': fields.String(description='Product Name', example='Malai Kulfi Stick 70ml'),
        'ProductSKUMapIID': fields.Integer(description='Product SKU Map ID', example=250),
        'ProductSKU': fields.String(description='Product Name', example='Malai Kulfi Stick 70ml'),
        'SKUCode': fields.String(description='SKU Code', example='VDL-MKS-70'),
        'SKUName': fields.String(description='SKU Display Name', example='Malai Kulfi Stick 70ml'),
        'BrandId': fields.Integer(description='Associated Brand ID', example=1)
    })
    
    # Response Models
    success_response = api.model('SuccessResponse', {
        'isSuccess': fields.Boolean(description='Request success status', example=True),
        'message': fields.String(description='Success message', example='Operation completed successfully'),
        'data': fields.Raw(description='Response data')
    })
    
    error_response = api.model('ErrorResponse', {
        'isSuccess': fields.Boolean(description='Request success status', example=False),
        'message': fields.String(description='Error message', example='Validation failed'),
        'errors': fields.Raw(description='Detailed error information')
    })
    
    pagination_info = api.model('PaginationInfo', {
        'page': fields.Integer(description='Current page number', example=1),
        'pages': fields.Integer(description='Total number of pages', example=5),
        'per_page': fields.Integer(description='Items per page', example=25),
        'total': fields.Integer(description='Total number of items', example=125),
        'has_next': fields.Boolean(description='Has next page', example=True),
        'has_prev': fields.Boolean(description='Has previous page', example=False)
    })

    # Contract Management Models
    activate_contract_request = api.model('ActivateContractRequest', {
        'brand_id': fields.Integer(required=True, description='Brand ID', example=10),
        'service_item_id': fields.Integer(required=True, description='Service Item ID', example=14),
        'from_date': fields.String(required=True, description='Contract start date (YYYY-MM-DD)', example='2025-11-01'),
        'to_date': fields.String(required=True, description='Contract end date (YYYY-MM-DD)', example='2025-11-30'),
        'committed_rate': fields.Float(required=True, description='Committed rate for this service', example=100.0),
        'committed_qty': fields.Integer(required=True, description='Minimum quantity commitment', example=100),
        'discount_perc': fields.Float(required=False, description='Optional discount percentage (0-100)', example=5.0),
        'contract_reference': fields.String(required=False, description='Optional contract reference', example='REF123')
    })

    activate_contract_response = api.model('ActivateContractResponse', {
        'success': fields.Boolean(description='Request success status', example=True),
        'message': fields.String(description='Response message', example='Contract activated successfully'),
        'contract_id': fields.Integer(description='Created contract ID', example=123),
        'discount_id': fields.Integer(description='Created discount ID (if discount applied)', example=456)
    })
    
    # Add the endpoint documentation
    try:
        from swagger_endpoints import add_swagger_endpoints
        add_swagger_endpoints(api, {
            'ns_auth': ns_auth,
            'ns_orders': ns_orders,
            'ns_dropdown': ns_dropdown,
            'ns_inventory': ns_inventory,
            'ns_contracts': ns_contracts,
            'ns_system': ns_system,
        }, {
            'login_request': login_request,
            'login_response': login_response,
            'secondary_order_create': secondary_order_create,
            'secondary_order_response': secondary_order_response,
            'dropdown_option': dropdown_option,
            'product_option': product_option,
            'success_response': success_response,
            'error_response': error_response,
            'pagination_info': pagination_info,
            'activate_contract_request': activate_contract_request,
            'activate_contract_response': activate_contract_response
        })
    except ImportError as e:
        print(f"⚠️  Could not load Swagger endpoints documentation: {e}")
    
    return swagger_bp, api, {
        'ns_auth': ns_auth,
        'ns_orders': ns_orders,
        'ns_dropdown': ns_dropdown,
        'ns_inventory': ns_inventory,
        'ns_contracts': ns_contracts,
        'ns_system': ns_system,
        'models': {
            'login_request': login_request,
            'login_response': login_response,
            'secondary_order_create': secondary_order_create,
            'secondary_order_response': secondary_order_response,
            'dropdown_option': dropdown_option,
            'product_option': product_option,
            'success_response': success_response,
            'error_response': error_response,
            'pagination_info': pagination_info
        }
    }