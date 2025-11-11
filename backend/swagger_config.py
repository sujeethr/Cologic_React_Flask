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
    
    ns_primary_orders = api.namespace('primary-orders', 
                                     description='📋 **Primary Orders Management**\n\nComplete CRUD operations for primary orders')
    
    ns_dropdown = api.namespace('dropdown', 
                               description='🔍 **Dynamic Dropdown APIs**\n\nCascading dropdown system for form controls')
    
    ns_inventory = api.namespace('inventory', 
                                description='📋 **Inventory & Master Data**\n\nProduct catalog and inventory management')
    
    ns_contracts = api.namespace('contracts', 
                                description='📋 **Brand Contracts & Pricing**\n\nContract management and brand pricing')
    
    ns_loadout = api.namespace('loadout', 
                              description='🚛 **Warehouse Loadout Operations**\n\nManage warehouse loadouts and trip execution')
    
    ns_warehouse_orders = api.namespace('warehouse-orders', 
                                       description='📦 **Warehouse Order Management**\n\nCreate and manage warehouse orders from trips')
    
    ns_trip_planning = api.namespace('trip-planning', 
                                    description='🚛 **Trip Planning & Management**\n\nPlan trips, assign orders to vehicles, and manage trip execution')
    
    ns_beat_management = api.namespace('beat-management', 
                                      description='👥 **Beat & Driver Management**\n\nUser management, driver assignments, and trip lifecycle')
    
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

    # Loadout Models
    city_option = api.model('CityOption', {
        'city_name': fields.String(description='City name', example='Mumbai')
    })

    warehouse_option = api.model('WarehouseOption', {
        'warehouse_id': fields.Integer(description='Warehouse ID', example=1),
        'warehouse_name': fields.String(description='Warehouse name', example='WH_Mum 01'),
        'warehouse_parent_city': fields.String(description='Parent city', example='Mumbai')
    })

    warehouse_order = api.model('WarehouseOrder', {
        'wh_order_id': fields.Integer(description='Warehouse order ID', example=2156),
        'origin_wh_id': fields.Integer(description='Origin warehouse ID', example=1),
        'destination_wh_id': fields.Integer(description='Destination warehouse ID', example=11),
        'planned_date': fields.String(description='Planned date (ISO format)', example='2025-11-05T08:00:00'),
        'total_qty': fields.Integer(description='Total quantity', example=111),
        'status': fields.String(description='Order status', example='planned'),
        'movement_reference': fields.String(description='Movement reference', example='TRIP-171-20251105'),
        'trip_id': fields.Integer(description='Trip ID', example=171),
        'order_type': fields.String(description='Order type', example='secondary'),
        'wh_order_type': fields.String(description='Warehouse order type', example='Load-out'),
        'trip_date': fields.String(description='Trip date (ISO format)', example='2025-11-05T00:00:00'),
        'trip_city': fields.String(description='Trip city', example='Mumbai'),
        'trip_vehicle_id': fields.Integer(description='Vehicle ID', example=1),
        'vehicle_code': fields.String(description='Vehicle code', example='VEH001'),
        'vehicle_name': fields.String(description='Vehicle name', example='Truck-01'),
        'vehicle_type': fields.String(description='Vehicle type', example='Truck'),
        'vehicle_capacity': fields.Float(description='Vehicle capacity', example=1000.0),
        'origin_warehouse_name': fields.String(description='Origin warehouse name', example='WH_Mum 01'),
        'origin_city': fields.String(description='Origin city', example='Mumbai'),
        'destination_warehouse_name': fields.String(description='Destination warehouse name', example='Vehicle-11')
    })

    loadout_cities_response = api.model('LoadoutCitiesResponse', {
        'success': fields.Boolean(description='Request success status', example=True),
        'cities': fields.List(fields.Nested(city_option), description='List of cities'),
        'count': fields.Integer(description='Number of cities', example=5)
    })

    loadout_warehouses_response = api.model('LoadoutWarehousesResponse', {
        'success': fields.Boolean(description='Request success status', example=True),
        'warehouses': fields.List(fields.Nested(warehouse_option), description='List of warehouses'),
        'count': fields.Integer(description='Number of warehouses', example=3),
        'filters': fields.Raw(description='Applied filters')
    })

    loadout_orders_response = api.model('LoadoutOrdersResponse', {
        'success': fields.Boolean(description='Request success status', example=True),
        'warehouse_orders': fields.List(fields.Nested(warehouse_order), description='List of warehouse orders'),
        'count': fields.Integer(description='Number of orders', example=1),
        'filters': fields.Raw(description='Applied filters')
    })

    # Warehouse Order Management Models
    generate_warehouse_order_request = api.model('GenerateWarehouseOrderRequest', {
        'trip_id': fields.Integer(required=True, description='Trip ID to generate warehouse order for', example=171),
        'origin_wh_id': fields.Integer(required=True, description='Origin warehouse ID (physical warehouse)', example=1),
        'destination_wh_id': fields.Integer(required=True, description='Destination warehouse ID (typically vehicle ID)', example=11),
        'movement_reference': fields.String(required=False, description='Optional movement reference', example='TRIP-171-20251105')
    })

    warehouse_order_response = api.model('WarehouseOrderResponse', {
        'success': fields.Boolean(description='Request success status', example=True),
        'message': fields.String(description='Response message', example='Warehouse order created successfully'),
        'warehouse_order_id': fields.Integer(description='Created warehouse order ID', example=2156),
        'trip_id': fields.Integer(description='Associated trip ID', example=171),
        'movement_reference': fields.String(description='Movement reference', example='TRIP-171-20251105'),
        'total_products': fields.Integer(description='Number of product lines', example=5),
        'total_quantity': fields.Integer(description='Total quantity across all products', example=111)
    })

    warehouse_order_status_update = api.model('WarehouseOrderStatusUpdate', {
        'status': fields.String(required=True, description='New status for warehouse order', 
                               example='completed', 
                               enum=['planned', 'in_progress', 'completed', 'cancelled'])
    })

    warehouse_order_create_request = api.model('WarehouseOrderCreateRequest', {
        'origin_wh_id': fields.Integer(required=True, description='Origin warehouse ID', example=1),
        'destination_wh_id': fields.Integer(required=True, description='Destination warehouse ID', example=11),
        'movement_type': fields.String(required=True, description='Movement type', example='outbound', enum=['outbound', 'inbound']),
        'planned_date': fields.String(required=False, description='Planned date (ISO format)', example='2025-11-05T08:00:00'),
        'movement_reference': fields.String(required=False, description='Movement reference', example='MANUAL-20251105'),
        'trip_id': fields.Integer(required=False, description='Optional trip ID', example=171),
        'product_quantities': fields.List(
            fields.Raw(description='Product quantity object with product_id and qty'), 
            required=True,
            description='List of products and quantities',
            example=[{'product_id': 123, 'qty': 10}, {'product_id': 124, 'qty': 5}]
        )
    })

    warehouse_order_details_response = api.model('WarehouseOrderDetailsResponse', {
        'success': fields.Boolean(description='Request success status', example=True),
        'warehouse_order': fields.Nested(warehouse_order, description='Warehouse order header information'),
        'order_details': fields.List(
            fields.Raw(description='Order line item details'),
            description='List of order line items with product details'
        ),
        'total_lines': fields.Integer(description='Number of order lines', example=5)
    })

    warehouse_orders_by_trip_response = api.model('WarehouseOrdersByTripResponse', {
        'success': fields.Boolean(description='Request success status', example=True),
        'trip_id': fields.Integer(description='Trip ID', example=171),
        'warehouse_orders': fields.List(fields.Nested(warehouse_order), description='List of warehouse orders for this trip'),
        'count': fields.Integer(description='Number of warehouse orders', example=1)
    })

    # Trip Planning Models
    trip_planning_brand_group = api.model('TripPlanningBrandGroup', {
        'group_key': fields.String(description='Brand group key (brand_id_city)', example='10_Mumbai'),
        'brand_id': fields.Integer(description='Brand ID', example=10),
        'brand_name': fields.String(description='Brand name', example='Vadilal'),
        'city': fields.String(description='City name', example='Mumbai'),
        'order_count': fields.Integer(description='Number of orders in group', example=5),
        'total_quantity': fields.Integer(description='Total quantity across all orders', example=25),
        'order_numbers': fields.List(fields.String, description='List of order numbers', example=['ORD-001', 'ORD-002']),
        'store_count': fields.Integer(description='Number of unique stores', example=3),
        'stores': fields.List(fields.String, description='List of store names', example=['Store A', 'Store B'])
    })

    trip_planning_individual_order = api.model('TripPlanningIndividualOrder', {
        'order_no': fields.Integer(description='Order number (internal ID)', example=12345),
        'order_number': fields.String(description='Order display number', example='ORD-001'),
        'brand_id': fields.Integer(description='Brand ID', example=10),
        'brand_name': fields.String(description='Brand name', example='Vadilal'),
        'store_id': fields.Integer(description='Store ID', example=101),
        'store_name': fields.String(description='Store name', example='Mumbai Store 1'),
        'city': fields.String(description='City name', example='Mumbai'),
        'locality': fields.String(description='Locality/area', example='Andheri'),
        'quantity': fields.Integer(description='Order quantity', example=5),
        'delivery_date': fields.String(description='Required delivery date (YYYY-MM-DD)', example='2025-11-06'),
        'invoice_id': fields.String(description='Invoice ID', example='INV-001'),
        'invoice_amount': fields.Float(description='Invoice amount', example=1250.0)
    })

    trip_planning_pending_orders_response = api.model('TripPlanningPendingOrdersResponse', {
        'isSuccess': fields.Boolean(description='Request success status', example=True),
        'data': fields.List(fields.Raw, description='List of pending orders (structure varies by planning mode)'),
        'count': fields.Integer(description='Number of items returned', example=8),
        'planning_mode': fields.String(description='Planning mode used', example='brand', enum=['brand', 'invoice'])
    })

    trip_planning_vehicle = api.model('TripPlanningVehicle', {
        'vehicleiid': fields.Integer(description='Vehicle internal ID', example=1),
        'vehicleid': fields.String(description='Vehicle ID/code', example='MH01AB1234'),
        'vehiclename': fields.String(description='Vehicle name', example='Truck-01'),
        'vehicletype': fields.String(description='Vehicle type', example='Truck'),
        'vehiclecapacity': fields.Integer(description='Vehicle capacity', example=1000),
        'vehicleownership': fields.String(description='Ownership type', example='Own'),
        'city': fields.String(description='Vehicle base city', example='Mumbai'),
        'city_id': fields.Integer(description='City ID', example=1),
        'warehouse_id': fields.Integer(description='Associated warehouse ID', example=1),
        'current_trip_id': fields.Integer(description='Current trip ID (if assigned)', example=171),
        'orders_assigned': fields.Integer(description='Number of orders currently assigned', example=5),
        'is_available': fields.Boolean(description='Whether vehicle is available for new assignments', example=True)
    })

    trip_planning_vehicles_response = api.model('TripPlanningVehiclesResponse', {
        'isSuccess': fields.Boolean(description='Request success status', example=True),
        'data': fields.List(fields.Nested(trip_planning_vehicle), description='List of available vehicles'),
        'count': fields.Integer(description='Number of vehicles', example=3),
        'city': fields.String(description='City filter applied', example='Mumbai')
    })

    trip_assignment_request = api.model('TripAssignmentRequest', {
        'vehicle_id': fields.String(required=True, description='Vehicle ID to assign orders to', example='MH01AB1234'),
        'orders': fields.List(fields.Raw, required=True, description='List of orders to assign (order numbers for invoice mode, brand group keys for brand mode)', 
                             example=['10_Mumbai', '15_Mumbai']),
        'city': fields.String(required=False, description='City for the trip', example='Mumbai'),
        'planning_mode': fields.String(required=False, description='Planning mode', example='brand', enum=['brand', 'invoice']),
        'planning_date': fields.String(required=False, description='Planning date (YYYY-MM-DD)', example='2025-11-06')
    })

    trip_assignment_response = api.model('TripAssignmentResponse', {
        'isSuccess': fields.Boolean(description='Request success status', example=True),
        'message': fields.String(description='Assignment result message', example='Successfully assigned 12 orders to trip 171'),
        'trip_id': fields.Integer(description='Created/updated trip ID', example=171),
        'orders_assigned': fields.Integer(description='Number of orders assigned', example=12),
        'warehouse_order_id': fields.Integer(description='Auto-generated warehouse order ID', example=2156),
        'warehouse_warnings': fields.List(fields.String, description='Warnings from warehouse order creation')
    })

    trip_unassignment_request = api.model('TripUnassignmentRequest', {
        'trip_id': fields.Integer(required=True, description='Trip ID to unassign orders from', example=171),
        'orders': fields.List(fields.Integer, required=False, description='Specific order numbers to unassign (optional - if empty, unassigns all orders)', 
                             example=[12345, 12346])
    })

    # ============================================================================
    # PRIMARY ORDERS MODELS
    # ============================================================================
    
    primary_order_detail = api.model('PrimaryOrderDetail', {
        'primary_order_detail_id': fields.Integer(description='Detail line ID', example=1001),
        'line_number': fields.Integer(description='Line number in order', example=1),
        'product_id': fields.Integer(description='Product ID', example=501),
        'product_name': fields.String(description='Product name', example='Vadilal Ice Cream 1L'),
        'planned_qty': fields.Integer(description='Planned quantity', example=10),
        'actual_qty': fields.Integer(description='Actual quantity (for inwarding)', example=10),
        'batch_code': fields.String(description='Product batch code', example='BATCH001'),
        'manufacturing_date': fields.String(description='Manufacturing date (YYYY-MM-DD)', example='2025-10-15'),
        'expiry_date': fields.String(description='Expiry date (YYYY-MM-DD)', example='2026-10-15')
    })

    primary_order_response = api.model('PrimaryOrder', {
        'primary_order_id': fields.Integer(description='Primary order ID', example=1001),
        'order_number': fields.String(description='Order display number', example='P-012'),
        'primary_order_brand_id': fields.Integer(description='Brand ID', example=10),
        'brand_name': fields.String(description='Brand name', example='Vadilal'),
        'city': fields.String(description='Destination city', example='Mumbai'),
        'primary_order_status': fields.String(description='Order status', example='Pending', enum=['Pending', 'In Progress', 'Completed', 'Cancelled']),
        'primary_order_planned_date': fields.String(description='Planned delivery date (YYYY-MM-DD)', example='2025-11-10'),
        'primary_order_booking_date': fields.String(description='Order booking date (YYYY-MM-DD)', example='2025-11-08'),
        'primary_order_total_qty': fields.Integer(description='Total quantity across all line items', example=25),
        'primary_transport_required': fields.Boolean(description='Whether transport is required', example=True),
        'details': fields.List(fields.Nested(primary_order_detail), description='Order line items')
    })

    primary_order_create = api.model('PrimaryOrderCreate', {
        'primary_order_brand_id': fields.Integer(required=True, description='Brand ID', example=10),
        'destination_wh_id': fields.Integer(required=False, description='Destination warehouse ID', example=201),
        'primary_order_planned_date': fields.String(required=True, description='Planned delivery date (YYYY-MM-DD)', example='2025-11-10'),
        'primary_transport_required': fields.Boolean(required=False, description='Whether transport is required', example=True),
        'details': fields.List(fields.Nested(primary_order_detail), required=True, description='Order line items')
    })

    primary_orders_list_response = api.model('PrimaryOrdersListResponse', {
        'isSuccess': fields.Boolean(description='Request success status', example=True),
        'data': fields.List(fields.Nested(primary_order_response), description='List of primary orders'),
        'pagination': fields.Nested(pagination_info, description='Pagination information'),
        'message': fields.String(description='Response message', example='Retrieved 5 primary orders')
    })
    
    # INVENTORY MOVEMENT MODELS
    
    inventory_movement_item = api.model('InventoryMovementItem', {
        'product_id': fields.Integer(required=True, description='Product ID', example=101),
        'quantity': fields.Integer(required=True, description='Movement quantity', example=10),
        'batch_code': fields.String(required=False, description='Batch code', example='B2025001'),
        'source_warehouse_id': fields.Integer(required=False, description='Source warehouse ID (for outward movements)', example=1),
        'destination_warehouse_id': fields.Integer(required=False, description='Destination warehouse ID (for inward movements)', example=2),
        'mfg_date': fields.String(required=False, description='Manufacturing date (YYYY-MM-DD)', example='2025-01-15'),
        'exp_date': fields.String(required=False, description='Expiry date (YYYY-MM-DD)', example='2025-12-15')
    })
    
    inventory_movement_request = api.model('InventoryMovementRequest', {
        'order_no': fields.String(required=True, description='Order number', example='P-012'),
        'order_type': fields.String(required=True, description='Order type', example='Primary Order', 
                                   enum=['Primary Order', 'Secondary Order', 'Transfer Order', 'Adjustment']),
        'movement_type': fields.String(required=True, description='Movement type', example='Primary Inwarding',
                                      enum=['Primary Inwarding', 'Loadout', 'Delivery', 'Internal Transfer', 'Stock Adjustment']),
        'description': fields.String(required=False, description='Movement description', 
                                    example='Primary inwarding for order P-012'),
        'items': fields.List(fields.Nested(inventory_movement_item), required=True, 
                           description='List of items to process')
    })
    
    inventory_movement_result_item = api.model('InventoryMovementResultItem', {
        'product_id': fields.Integer(description='Product ID', example=101),
        'quantity': fields.Integer(description='Movement quantity', example=10),
        'batch_code': fields.String(description='Batch code', example='B2025001'),
        'source_warehouse_id': fields.Integer(description='Source warehouse ID', example=1),
        'source_updated_stock': fields.Integer(description='Updated stock level at source', example=90),
        'destination_warehouse_id': fields.Integer(description='Destination warehouse ID', example=2),
        'dest_updated_stock': fields.Integer(description='Updated stock level at destination', example=110)
    })
    
    inventory_movement_response = api.model('InventoryMovementResponse', {
        'isSuccess': fields.Boolean(description='Request success status', example=True),
        'data': fields.Raw(description='Movement result data', example={
            'order_no': 'P-012',
            'order_type': 'Primary Order',
            'movement_type': 'Primary Inwarding',
            'processed_items': [
                {
                    'product_id': 101,
                    'quantity': 10,
                    'batch_code': 'B2025001',
                    'destination_warehouse_id': 1,
                    'dest_updated_stock': 110
                }
            ],
            'journal_entries_created': 1
        }),
        'message': fields.String(description='Response message', 
                                example='Inventory movement processed successfully for P-012')
    })
    
    inventory_movement_error_response = api.model('InventoryMovementErrorResponse', {
        'isSuccess': fields.Boolean(description='Request success status', example=False),
        'data': fields.Raw(description='Error data', example=None),
        'message': fields.String(description='Error message', 
                                example='Insufficient stock: available=5, requested=10'),
        'error_code': fields.String(description='Error code for programmatic handling', 
                                   example='INSUFFICIENT_STOCK',
                                   enum=['INVENTORY_NOT_FOUND', 'INSUFFICIENT_STOCK', 'DATABASE_ERROR', 'JOURNAL_ERROR'])
    })
    
    # Beat Management Models
    app_user = api.model('AppUser', {
        'user_id': fields.Integer(description='User ID', example=1),
        'name': fields.String(description='User name', example='John Doe'),
        'email': fields.String(description='Email address', example='john@example.com'),
        'role': fields.String(description='User role', example='driver', 
                             enum=['admin', 'driver', 'salesman', 'warehouse_manager']),
        'city': fields.String(description='City name', example='Mumbai'),
        'city_id': fields.Integer(description='City ID', example=1),
        'phone': fields.String(description='Phone number', example='+91-9876543210'),
        'is_active': fields.Boolean(description='Active status', example=True),
        'warehouse_id': fields.Integer(description='Warehouse ID', example=1)
    })
    
    beat_assignment = api.model('BeatAssignment', {
        'trip_id': fields.Integer(description='Trip ID', example=197),
        'trip_date': fields.String(description='Trip date', example='2025-11-11T08:00:00'),
        'trip_city': fields.String(description='Trip city', example='Mumbai'),
        'trip_type': fields.String(description='Trip type', example='Secondary Order Delivery'),
        'trip_vehicle_id': fields.String(description='Vehicle ID', example='MUM-AGZ-01'),
        'trip_status': fields.String(description='Trip status', example='assigned',
                                    enum=['planned', 'assigned', 'on-route', 'ready_for_settlement', 'settled', 'cancelled']),
        'assigned_driver': fields.Integer(description='Driver user ID', example=1),
        'driver_name': fields.String(description='Driver name', example='Sujeeth Ravindran'),
        'driver_phone': fields.String(description='Driver phone', example='+91-9876543210'),
        'orders_count': fields.Integer(description='Number of orders', example=4)
    })
    
    trip_status_update_request = api.model('TripStatusUpdateRequest', {
        'status': fields.String(required=True, description='New trip status', example='on-route',
                               enum=['planned', 'assigned', 'on-route', 'ready_for_settlement', 'settled', 'cancelled'])
    })
    
    assign_driver_request = api.model('AssignDriverRequest', {
        'driver_id': fields.Integer(required=True, description='User ID of the driver', example=1)
    })
    
    user_create_request = api.model('UserCreateRequest', {
        'name': fields.String(required=True, description='User name', example='Jane Doe'),
        'email': fields.String(required=True, description='Email address', example='jane@example.com'),
        'role': fields.String(required=True, description='User role', example='driver',
                             enum=['admin', 'driver', 'salesman', 'warehouse_manager']),
        'city': fields.String(description='City name', example='Mumbai'),
        'city_id': fields.Integer(description='City ID', example=1),
        'phone': fields.String(description='Phone number', example='+91-9876543210'),
        'warehouse_id': fields.Integer(description='Warehouse ID', example=1)
    })
    
    user_update_request = api.model('UserUpdateRequest', {
        'name': fields.String(description='User name', example='Jane Doe'),
        'role': fields.String(description='User role', example='driver',
                             enum=['admin', 'driver', 'salesman', 'warehouse_manager']),
        'city': fields.String(description='City name', example='Mumbai'),
        'city_id': fields.Integer(description='City ID', example=1),
        'phone': fields.String(description='Phone number', example='+91-9876543210'),
        'warehouse_id': fields.Integer(description='Warehouse ID', example=1),
        'is_active': fields.Boolean(description='Active status', example=True)
    })
    
    # Add the endpoint documentation
    try:
        from swagger_endpoints import add_swagger_endpoints
        add_swagger_endpoints(api, {
            'ns_auth': ns_auth,
            'ns_orders': ns_orders,
            'ns_primary_orders': ns_primary_orders,
            'ns_dropdown': ns_dropdown,
            'ns_inventory': ns_inventory,
            'ns_contracts': ns_contracts,
            'ns_loadout': ns_loadout,
            'ns_warehouse_orders': ns_warehouse_orders,
            'ns_trip_planning': ns_trip_planning,
            'ns_system': ns_system,
        }, {
            'login_request': login_request,
            'login_response': login_response,
            'secondary_order_create': secondary_order_create,
            'secondary_order_response': secondary_order_response,
            'primary_order_detail': primary_order_detail,
            'primary_order_response': primary_order_response,
            'primary_order_create': primary_order_create,
            'primary_orders_list_response': primary_orders_list_response,
            'dropdown_option': dropdown_option,
            'product_option': product_option,
            'success_response': success_response,
            'error_response': error_response,
            'pagination_info': pagination_info,
            'activate_contract_request': activate_contract_request,
            'activate_contract_response': activate_contract_response,
            'city_option': city_option,
            'warehouse_option': warehouse_option,
            'warehouse_order': warehouse_order,
            'loadout_cities_response': loadout_cities_response,
            'loadout_warehouses_response': loadout_warehouses_response,
            'inventory_movement_item': inventory_movement_item,
            'inventory_movement_request': inventory_movement_request,
            'inventory_movement_result_item': inventory_movement_result_item,
            'inventory_movement_response': inventory_movement_response,
            'inventory_movement_error_response': inventory_movement_error_response,
            'loadout_orders_response': loadout_orders_response,
            'generate_warehouse_order_request': generate_warehouse_order_request,
            'warehouse_order_response': warehouse_order_response,
            'warehouse_order_status_update': warehouse_order_status_update,
            'warehouse_order_create_request': warehouse_order_create_request,
            'warehouse_order_details_response': warehouse_order_details_response,
            'warehouse_orders_by_trip_response': warehouse_orders_by_trip_response,
            'trip_planning_brand_group': trip_planning_brand_group,
            'trip_planning_individual_order': trip_planning_individual_order,
            'trip_planning_pending_orders_response': trip_planning_pending_orders_response,
            'trip_planning_vehicle': trip_planning_vehicle,
            'trip_planning_vehicles_response': trip_planning_vehicles_response,
            'trip_assignment_request': trip_assignment_request,
            'trip_assignment_response': trip_assignment_response,
            'trip_unassignment_request': trip_unassignment_request
        })
    except ImportError as e:
        print(f"⚠️  Could not load Swagger endpoints documentation: {e}")
    
    return swagger_bp, api, {
        'ns_auth': ns_auth,
        'ns_orders': ns_orders,
        'ns_primary_orders': ns_primary_orders,
        'ns_dropdown': ns_dropdown,
        'ns_inventory': ns_inventory,
        'ns_contracts': ns_contracts,
        'ns_loadout': ns_loadout,
        'ns_warehouse_orders': ns_warehouse_orders,
        'ns_trip_planning': ns_trip_planning,
        'ns_beat_management': ns_beat_management,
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
            'pagination_info': pagination_info,
            'inventory_movement_item': inventory_movement_item,
            'inventory_movement_request': inventory_movement_request,
            'inventory_movement_result_item': inventory_movement_result_item,
            'inventory_movement_response': inventory_movement_response,
            'inventory_movement_error_response': inventory_movement_error_response,
            'app_user': app_user,
            'beat_assignment': beat_assignment,
            'trip_status_update_request': trip_status_update_request,
            'assign_driver_request': assign_driver_request,
            'user_create_request': user_create_request,
            'user_update_request': user_update_request
        }
    }