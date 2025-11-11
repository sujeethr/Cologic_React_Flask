from flask_restx import Resource
from flask import request

def add_swagger_endpoints(api, namespaces, models):
    """Add documented endpoints to Swagger API"""
    
    ns_auth = namespaces['ns_auth']
    ns_orders = namespaces['ns_orders'] 
    ns_primary_orders = namespaces['ns_primary_orders']
    ns_dropdown = namespaces['ns_dropdown']
    ns_inventory = namespaces['ns_inventory']
    ns_contracts = namespaces['ns_contracts']
    ns_loadout = namespaces['ns_loadout']
    ns_warehouse_orders = namespaces['ns_warehouse_orders']
    ns_trip_planning = namespaces['ns_trip_planning']
    ns_beat_management = namespaces['ns_beat_management']
    ns_system = namespaces['ns_system']
    
    # Get models
    login_request = models['login_request']
    login_response = models['login_response']
    secondary_order_create = models['secondary_order_create']
    secondary_order_response = models['secondary_order_response']
    primary_order_detail = models['primary_order_detail']
    primary_order_response = models['primary_order_response']
    primary_order_create = models['primary_order_create']
    primary_orders_list_response = models['primary_orders_list_response']
    dropdown_option = models['dropdown_option']
    product_option = models['product_option']
    success_response = models['success_response']
    error_response = models['error_response']
    activate_contract_request = models['activate_contract_request']
    activate_contract_response = models['activate_contract_response']
    
    # Inventory movement models
    inventory_movement_item = models['inventory_movement_item']
    inventory_movement_request = models['inventory_movement_request']
    inventory_movement_result_item = models['inventory_movement_result_item']
    inventory_movement_response = models['inventory_movement_response']
    inventory_movement_error_response = models['inventory_movement_error_response']
    
    # Loadout models
    city_option = models['city_option']
    warehouse_option = models['warehouse_option']
    warehouse_order = models['warehouse_order']
    loadout_cities_response = models['loadout_cities_response']
    loadout_warehouses_response = models['loadout_warehouses_response']
    loadout_orders_response = models['loadout_orders_response']
    
    # Warehouse order management models
    generate_warehouse_order_request = models['generate_warehouse_order_request']
    warehouse_order_response = models['warehouse_order_response']
    warehouse_order_status_update = models['warehouse_order_status_update']
    warehouse_order_create_request = models['warehouse_order_create_request']
    warehouse_order_details_response = models['warehouse_order_details_response']
    warehouse_orders_by_trip_response = models['warehouse_orders_by_trip_response']
    
    # Trip planning models
    trip_planning_brand_group = models['trip_planning_brand_group']
    trip_planning_individual_order = models['trip_planning_individual_order']
    trip_planning_pending_orders_response = models['trip_planning_pending_orders_response']
    trip_planning_vehicle = models['trip_planning_vehicle']
    trip_planning_vehicles_response = models['trip_planning_vehicles_response']
    trip_assignment_request = models['trip_assignment_request']
    trip_assignment_response = models['trip_assignment_response']
    trip_unassignment_request = models['trip_unassignment_request']
    
    # ============================================================================
    # AUTHENTICATION ENDPOINTS
    # ============================================================================
    
    @ns_auth.route('/login')
    class AuthLogin(Resource):
        @ns_auth.doc('user_login')
        @ns_auth.expect(login_request)
        @ns_auth.marshal_with(login_response, code=200)
        @ns_auth.response(400, 'Invalid credentials', error_response)
        @ns_auth.response(500, 'Internal server error', error_response)
        def post(self):
            """🔐 **User Login**
            
            Authenticate user credentials and return JWT tokens.
            
            **Process:**
            1. Validate email and password
            2. Check user credentials against database
            3. Generate access and refresh JWT tokens
            4. Return tokens and user profile
            
            **Usage:**
            ```javascript
            const response = await fetch('/api/v1/auth/login', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                email: 'user@example.com',
                password: 'your_password'
              })
            });
            ```
            """
            pass  # Implementation in auth.py
    
    @ns_auth.route('/refresh')
    class AuthRefresh(Resource):
        @ns_auth.doc('refresh_token')
        @ns_auth.doc(security='Bearer')
        @ns_auth.marshal_with(login_response, code=200)
        @ns_auth.response(401, 'Invalid or expired refresh token', error_response)
        def post(self):
            """🔄 **Refresh Access Token**
            
            Generate a new access token using refresh token.
            
            **Headers Required:**
            - `Authorization: Bearer <refresh_token>`
            """
            pass
    
    @ns_auth.route('/profile')
    class AuthProfile(Resource):
        @ns_auth.doc('get_profile')
        @ns_auth.doc(security='Bearer')
        @ns_auth.marshal_with(success_response, code=200)
        @ns_auth.response(401, 'Unauthorized', error_response)
        def get(self):
            """👤 **Get User Profile**
            
            Retrieve current user's profile information.
            
            **Headers Required:**
            - `Authorization: Bearer <access_token>`
            """
            pass
    
    @ns_auth.route('/logout')
    class AuthLogout(Resource):
        @ns_auth.doc('user_logout')
        @ns_auth.doc(security='Bearer')
        @ns_auth.marshal_with(success_response, code=200)
        def post(self):
            """🚪 **User Logout**
            
            Invalidate current user session and tokens.
            """
            pass
    
    # ============================================================================
    # SECONDARY ORDERS ENDPOINTS
    # ============================================================================
    
    @ns_orders.route('/secondary-orders')
    class SecondaryOrdersList(Resource):
        @ns_orders.doc('list_secondary_orders')
        @ns_orders.doc(security='Bearer')
        @ns_orders.param('page', 'Page number (default: 1)', type=int)
        @ns_orders.param('per_page', 'Items per page (default: 25)', type=int)
        @ns_orders.param('search', 'Search in order number, brand, store, city', type=str)
        @ns_orders.param('status', 'Filter by order status', type=str, enum=['Pending', 'Accepted', 'In Progress', 'Completed', 'Cancelled'])
        @ns_orders.param('city', 'Filter by city', type=str)
        @ns_orders.param('trip_id', 'Filter by trip ID (for mobile app - get orders assigned to specific trip)', type=int)
        @ns_orders.param('start_date', 'Start date filter (YYYY-MM-DD)', type=str)
        @ns_orders.param('end_date', 'End date filter (YYYY-MM-DD)', type=str)
        @ns_orders.param('sort_by', 'Sort by field', type=str, enum=['order_date', 'order_number', 'brand_name', 'store_name', 'city', 'status'])
        @ns_orders.param('sort_order', 'Sort order', type=str, enum=['asc', 'desc'])
        @ns_orders.marshal_with(success_response, code=200)
        @ns_orders.response(401, 'Unauthorized', error_response)
        def get(self):
            """📋 **List Secondary Orders**
            
            Get paginated list of secondary orders with advanced filtering.
            
            **Features:**
            - 🔍 **Search**: Order number, brand, store, city
            - 🗂️ **Filter**: Status, city, trip ID, date range
            - 📊 **Sort**: Multiple fields with asc/desc order
            - 📄 **Pagination**: Configurable page size
            
            **Default Behavior:**
            - Returns last 2 days of orders if no date range specified
            - Sorts by booking_date descending
            - 25 items per page
            
            **Mobile App Usage:**
            Filter by `trip_id` to get all orders assigned to a specific trip:
            ```javascript
            const response = await fetch('/api/v1/secondary-orders?trip_id=197', {
              headers: { 'Authorization': 'Bearer ' + token }
            });
            ```
            """
            pass
        
        @ns_orders.doc('create_secondary_order')
        @ns_orders.doc(security='Bearer')
        @ns_orders.expect(secondary_order_create)
        @ns_orders.marshal_with(success_response, code=201)
        @ns_orders.response(400, 'Validation error', error_response)
        @ns_orders.response(401, 'Unauthorized', error_response)
        def post(self):
            """➕ **Create New Secondary Order**
            
            Create a new secondary order with product details.
            
            **Required Fields:**
            - Brand ID and Name
            - Store ID and Name  
            - City information
            - Product ID (auto-incremented)
            - Order quantity
            
            **Auto-Generated:**
            - Order number (format: S-MM-YYYY-XXXX)
            - Booking date (current timestamp)
            - Order status (defaults to 'Pending')
            
            **Process:**
            1. Validate required fields
            2. Generate unique order number
            3. Create order record
            4. Create order details record
            5. Return created order data
            """
            pass
    
    @ns_orders.route('/secondary-orders/<int:order_id>')
    @ns_orders.param('order_id', 'Order ID')
    class SecondaryOrderDetail(Resource):
        @ns_orders.doc('get_secondary_order')
        @ns_orders.doc(security='Bearer')
        @ns_orders.marshal_with(secondary_order_response, code=200)
        @ns_orders.response(404, 'Order not found', error_response)
        def get(self, order_id):
            """🔍 **Get Secondary Order Details**
            
            Retrieve detailed information for a specific order.
            """
            pass
        
        @ns_orders.doc('update_secondary_order')
        @ns_orders.doc(security='Bearer')
        @ns_orders.expect(secondary_order_create)
        @ns_orders.marshal_with(secondary_order_response, code=200)
        @ns_orders.response(404, 'Order not found', error_response)
        def put(self, order_id):
            """✏️ **Update Secondary Order**
            
            Update an existing secondary order.
            """
            pass
        
        @ns_orders.doc('delete_secondary_order')
        @ns_orders.doc(security='Bearer')
        @ns_orders.marshal_with(success_response, code=200)
        @ns_orders.response(404, 'Order not found', error_response)
        def delete(self, order_id):
            """🗑️ **Delete Secondary Order**
            
            Permanently delete a secondary order.
            """
            pass
    
    @ns_orders.route('/secondary-orders/<int:order_id>/details')
    @ns_orders.param('order_id', 'Order ID')
    class SecondaryOrderDetailView(Resource):
        @ns_orders.doc('get_secondary_order_details_with_skus')
        @ns_orders.doc(security='Bearer')
        @ns_orders.marshal_with(success_response, code=200)
        @ns_orders.response(404, 'Order not found', error_response)
        def get(self, order_id):
            """📦 **Get Order Details with SKU List**
            
            Retrieve complete order details including all SKUs/line items for mobile app delivery confirmation.
            
            **Use Case:**
            Mobile driver clicks on a store → Opens order details modal → Shows list of products with quantities
            
            **Returns:**
            - Order header information (order number, store, status, dates)
            - Store details (name, address, coordinates for navigation)
            - Complete SKU list with:
              - Product names
              - Planned quantities (qty)
              - Actual delivered quantities (actual_qty) - editable by driver
              - Batch codes, manufacturing/expiry dates
              - Unit prices
            
            **Headers Required:**
            - `Authorization: Bearer <access_token>`
            
            **Mobile App Usage:**
            ```javascript
            const response = await fetch('/api/v1/secondary-orders/12345/details', {
              headers: { 'Authorization': 'Bearer ' + token }
            });
            const orderDetails = await response.json();
            // Display in modal with editable quantities
            ```
            """
            pass
    
    @ns_orders.route('/secondary-orders/<int:order_id>/deliver')
    @ns_orders.param('order_id', 'Order ID')
    class SecondaryOrderDelivery(Resource):
        @ns_orders.doc('deliver_secondary_order')
        @ns_orders.doc(security='Bearer')
        @ns_orders.expect(success_response)
        @ns_orders.marshal_with(success_response, code=200)
        @ns_orders.response(400, 'Invalid delivery data', error_response)
        @ns_orders.response(404, 'Order not found', error_response)
        def patch(self, order_id):
            """✅ **Confirm Delivery with Actual Quantities**
            
            Mobile app delivery confirmation - updates actual quantities delivered for each SKU.
            
            **Process:**
            1. Driver edits quantities in modal (if needed)
            2. Clicks "Confirm Delivery" 
            3. Updates `actual_qty` in secondaryorderdetails for each item
            4. Sets order_status to 'Delivered' in secondaryorders
            5. Records delivery timestamp in delivered_time
            
            **Request Body:**
            ```json
            {
              "items": [
                {
                  "order_detail_no": 1,
                  "actual_qty": 10
                },
                {
                  "order_detail_no": 2,
                  "actual_qty": 8
                }
              ],
              "notes": "Partial delivery - customer only accepted 8 of item 2"
            }
            ```
            
            **Returns:**
            Confirmation with updated order status, delivery time, and item quantities.
            
            **Headers Required:**
            - `Authorization: Bearer <access_token>`
            
            **Mobile App Usage:**
            ```javascript
            const response = await fetch('/api/v1/secondary-orders/12345/deliver', {
              method: 'PATCH',
              headers: {
                'Content-Type': 'application/json',
                'Authorization': 'Bearer ' + token
              },
              body: JSON.stringify({
                items: editedQuantities,
                notes: deliveryNotes
              })
            });
            ```
            """
            pass
    
    # ============================================================================
    # PRIMARY ORDERS ENDPOINTS
    # ============================================================================
    
    @ns_primary_orders.route('/primary-orders')
    class PrimaryOrderList(Resource):
        @ns_primary_orders.doc('get_primary_orders')
        @ns_primary_orders.doc(security='Bearer')
        @ns_primary_orders.param('page', 'Page number (default: 1)', type='integer', required=False)
        @ns_primary_orders.param('per_page', 'Items per page (default: 25)', type='integer', required=False)
        @ns_primary_orders.param('status', 'Filter by order status', type='string', required=False)
        @ns_primary_orders.param('brand_id', 'Filter by brand ID', type='integer', required=False)
        @ns_primary_orders.marshal_with(primary_orders_list_response, code=200)
        @ns_primary_orders.response(401, 'Unauthorized', error_response)
        def get(self):
            """📋 **Get Primary Orders List**
            
            Retrieve a paginated list of primary orders with filtering options.
            
            **Features:**
            - Pagination support
            - Filter by status (Pending, In Progress, Completed, Cancelled)
            - Filter by brand
            - Default sorting by booking date (newest first)
            
            **Returns:**
            - List of primary orders with basic information
            - Pagination metadata
            - Success/error status
            """
            pass
        
        @ns_primary_orders.doc('create_primary_order')
        @ns_primary_orders.doc(security='Bearer')
        @ns_primary_orders.expect(primary_order_create)
        @ns_primary_orders.marshal_with(primary_order_response, code=201)
        @ns_primary_orders.response(400, 'Validation Error', error_response)
        @ns_primary_orders.response(401, 'Unauthorized', error_response)
        def post(self):
            """➕ **Create Primary Order**
            
            Create a new primary order with details.
            
            **Process:**
            1. Validate required fields
            2. Generate unique order number (P-XXX format)
            3. Create primary order record
            4. Create order detail lines
            5. Return created order data
            
            **Validation:**
            - Brand must exist and be active
            - All products must exist
            - Planned quantities must be positive
            """
            pass
    
    @ns_primary_orders.route('/primary-orders/<int:order_id>')
    @ns_primary_orders.param('order_id', 'Primary Order ID')
    class PrimaryOrderDetail(Resource):
        @ns_primary_orders.doc('get_primary_order')
        @ns_primary_orders.doc(security='Bearer')
        @ns_primary_orders.marshal_with(primary_order_response, code=200)
        @ns_primary_orders.response(404, 'Primary order not found', error_response)
        @ns_primary_orders.response(401, 'Unauthorized', error_response)
        def get(self, order_id):
            """🔍 **Get Primary Order Details**
            
            Retrieve detailed information for a specific primary order including all detail lines.
            
            **Returns:**
            - Complete primary order information
            - All order detail lines with product information
            - Current status and dates
            """
            pass
        
        @ns_primary_orders.doc('update_primary_order')
        @ns_primary_orders.doc(security='Bearer')
        @ns_primary_orders.expect(primary_order_create)
        @ns_primary_orders.marshal_with(primary_order_response, code=200)
        @ns_primary_orders.response(404, 'Primary order not found', error_response)
        @ns_primary_orders.response(400, 'Validation Error', error_response)
        @ns_primary_orders.response(401, 'Unauthorized', error_response)
        def put(self, order_id):
            """✏️ **Update Primary Order**
            
            Update an existing primary order and its details.
            
            **Note:** Only orders in 'Pending' status can be fully updated.
            Orders in other statuses have limited update options.
            """
            pass
        
        @ns_primary_orders.doc('delete_primary_order')
        @ns_primary_orders.doc(security='Bearer')
        @ns_primary_orders.marshal_with(success_response, code=200)
        @ns_primary_orders.response(404, 'Primary order not found', error_response)
        @ns_primary_orders.response(400, 'Cannot delete order', error_response)
        @ns_primary_orders.response(401, 'Unauthorized', error_response)
        def delete(self, order_id):
            """🗑️ **Delete Primary Order**
            
            Permanently delete a primary order and all its details.
            
            **Restrictions:**
            - Only orders in 'Pending' status can be deleted
            - Orders with associated warehouse movements cannot be deleted
            """
            pass
    
    @ns_primary_orders.route('/primary-orders/pending')
    class PendingPrimaryOrders(Resource):
        @ns_primary_orders.doc('get_pending_primary_orders')
        @ns_primary_orders.doc(security='Bearer')
        @ns_primary_orders.param('brand_id', 'Filter by brand ID', type='integer', required=False)
        @ns_primary_orders.marshal_with(primary_orders_list_response, code=200)
        @ns_primary_orders.response(401, 'Unauthorized', error_response)
        def get(self):
            """⏳ **Get Pending Primary Orders**
            
            Retrieve only primary orders in 'Pending' status - ready for inwarding.
            
            **Use Cases:**
            - Inward Stock screen to show orders ready for processing
            - Stock management workflows
            - Inventory planning
            
            **Returns:**
            - List of pending primary orders
            - Order details for inwarding process
            """
            pass

    # ============================================================================
    # DROPDOWN ENDPOINTS (.NET Compatible)
    # ============================================================================
    
    @ns_dropdown.route('/brands')
    class DropdownBrands(Resource):
        @ns_dropdown.doc('get_dropdown_brands')
        @ns_dropdown.doc(security='Bearer')
        @ns_dropdown.param('brandId', 'Filter by specific brand ID (optional)', type=int)
        @ns_dropdown.param('cityId', 'Filter by city ID (optional)', type=int)
        @ns_dropdown.marshal_list_with(dropdown_option, code=200)
        def get(self):
            """🏢 **Get Brands Dropdown**
            
            Returns available brands for dropdown selection.
            
            **Response Format:**
            ```json
            [
              {"Key": "1", "Value": "Vadilal Ice Creams"},
              {"Key": "2", "Value": "Amul Dairy"}
            ]
            ```
            """
            pass
    
    @ns_dropdown.route('/stores')
    class DropdownStores(Resource):
        @ns_dropdown.doc('get_dropdown_stores')
        @ns_dropdown.doc(security='Bearer')
        @ns_dropdown.param('brandId', 'Filter stores by brand ID', type=int)
        @ns_dropdown.param('cityId', 'Filter stores by city ID', type=int)
        @ns_dropdown.param('detailed', 'Return full store details (default: false)', type=bool, default=False)
        @ns_dropdown.marshal_list_with(dropdown_option, code=200)
        def get(self):
            """🏪 **Get Stores Dropdown**
            
            Returns stores filtered by brand and/or city.
            
            **Parameters:**
            - `detailed=false` (default): Returns minimal dropdown format {Key, Value}
            - `detailed=true`: Returns complete store information including address, coordinates, etc.
            
            **Cascading Logic:**
            1. Select Brand → Filters available stores
            2. Select City → Further filters stores  
            3. Returns stores available in both brand and city
            
            **Detailed Format includes:**
            - All basic store info (name, locality, address)
            - Geographic data (city_id, latitude, longitude)
            - Business data (brand_master, salesman_name, status)
            """
            pass
    
    @ns_dropdown.route('/warehouses')
    class DropdownWarehouses(Resource):
        @ns_dropdown.doc('get_dropdown_warehouses')
        @ns_dropdown.doc(security='Bearer')
        @ns_dropdown.param('brandId', 'Filter warehouses by brand ID', type=int)
        @ns_dropdown.param('cityId', 'Filter warehouses by city ID', type=int)
        @ns_dropdown.marshal_list_with(dropdown_option, code=200)
        def get(self):
            """🏭 **Get Warehouses Dropdown**
            
            Returns warehouses filtered by brand and/or city.
            
            **Note:** Currently returns cities as warehouse options. 
            Update when actual warehouse schema is implemented.
            """
            pass
    
    @ns_dropdown.route('/cities')
    class DropdownCities(Resource):
        @ns_dropdown.doc('get_dropdown_cities')
        @ns_dropdown.doc(security='Bearer')
        @ns_dropdown.param('brandId', 'Filter cities by brand ID (optional)', type=int)
        @ns_dropdown.marshal_list_with(dropdown_option, code=200)
        def get(self):
            """🌆 **Get Cities Dropdown**
            
            Returns cities, optionally filtered by brand.
            
            **Logic:**
            - No brand filter: Returns all cities with orders
            - With brand filter: Returns only cities where brand has orders
            """
            pass
    
    @ns_dropdown.route('/products/search')
    class DropdownProductsSearch(Resource):
        @ns_dropdown.doc('search_products')
        @ns_dropdown.doc(security='Bearer')
        @ns_dropdown.param('lookupName', 'Lookup identifier (default: ProductSKU)', type=str, default='ProductSKU')
        @ns_dropdown.param('searchText', 'Product search text', type=str)
        @ns_dropdown.param('brandId', 'Filter by brand ID', type=int)
        @ns_dropdown.param('cityId', 'Filter by city ID', type=int)
        @ns_dropdown.param('inventoryCheck', 'Only show products with available inventory', type=bool, default=False)
        @ns_dropdown.param('dataSize', 'Maximum number of results (default: 20)', type=int, default=20)
        @ns_dropdown.marshal_list_with(product_option, code=200)
        def get(self):
            """🔍 **Product Search**
            
            Advanced product search with inventory filtering.
            
            **Search Features:**
            - 🔤 **Text Search**: Product name, SKU ID, SKU name
            - 🏢 **Brand Filter**: Filter by selected brand
            - 📦 **Inventory Check**: Only show available products
            - 🎯 **Warehouse Filter**: Show products available in selected warehouse
            
            **Response includes:**
            - Product ID (Key)
            - Product Name (Value)
            - SKU Code and Name
            - Brand association
            """
            pass
    
    @ns_dropdown.route('/products/<int:sku_id>/batches')
    @ns_dropdown.param('sku_id', 'Product SKU ID')
    class DropdownProductBatches(Resource):
        @ns_dropdown.doc('get_product_batches')
        @ns_dropdown.doc(security='Bearer')
        @ns_dropdown.marshal_list_with(dropdown_option, code=200)
        def get(self, sku_id):
            """📦 **Get Product Batches**
            
            Returns available batches for a specific product.
            
            **⚠️ Current Status:** Returns sample data. 
            **🎯 TODO:** Implement actual batch query from inventory schema.
            
            **Batch Information Should Include:**
            - Batch Code
            - Manufacturing Date
            - Expiry Date
            - Available Quantity
            - Warehouse Location
            """
            pass
    
    # ============================================================================
    # INVENTORY & MASTER DATA ENDPOINTS
    # ============================================================================
    
    @ns_inventory.route('/inventory')
    class InventoryList(Resource):
        @ns_inventory.doc('list_inventory')
        @ns_inventory.doc(security='Bearer')
        @ns_inventory.param('page', 'Page number', type=int, default=1)
        @ns_inventory.param('per_page', 'Items per page', type=int, default=25)
        @ns_inventory.param('search', 'Search in product name, brand, store', type=str)
        @ns_inventory.param('city', 'Filter by city', type=str)
        @ns_inventory.marshal_with(success_response, code=200)
        def get(self):
            """📋 **List Inventory Items**
            
            Get paginated inventory with search and filtering.
            """
            pass
    
    @ns_inventory.route('/cities')
    class MasterCities(Resource):
        @ns_inventory.doc('list_cities')
        @ns_inventory.doc(security='Bearer')
        @ns_inventory.marshal_list_with(dropdown_option, code=200)
        def get(self):
            """🌆 **Get All Cities**
            
            Returns unique cities from orders and inventory.
            """
            pass
    
    @ns_inventory.route('/brands')
    class MasterBrands(Resource):
        @ns_inventory.doc('list_brands')
        @ns_inventory.doc(security='Bearer')
        @ns_inventory.marshal_list_with(dropdown_option, code=200)
        def get(self):
            """🏢 **Get All Brands**
            
            Returns unique brands from database.
            """
            pass
    
    @ns_inventory.route('/movement')
    class InventoryMovement(Resource):
        @ns_inventory.doc('inventory_movement')
        @ns_inventory.doc(security='Bearer')
        @ns_inventory.expect(inventory_movement_request)
        @ns_inventory.marshal_with(inventory_movement_response, code=200)
        @ns_inventory.response(400, 'Validation error or business rule violation', inventory_movement_error_response)
        @ns_inventory.response(500, 'Internal server error', inventory_movement_error_response)
        def post(self):
            """📦 **Process Inventory Movement**
            
            Process inventory movements with dual-entry bookkeeping and transaction safety.
            
            **Supported Movement Types:**
            - **Primary Inwarding**: Receiving goods from suppliers into warehouse
            - **Loadout**: Moving goods from warehouse to vehicles for delivery
            - **Delivery**: Final delivery to customers (outward from system)
            - **Internal Transfer**: Moving goods between warehouses
            - **Stock Adjustment**: Manual inventory corrections
            
            **Business Logic:**
            - Validates source inventory availability before processing
            - Uses row-level locking (SELECT FOR UPDATE) to prevent concurrent access issues
            - Creates dual-entry journal records for internal transfers
            - Single-entry journal records for external movements (in/out of system)
            - Automatically creates/updates destination inventory records
            - Maintains audit trail with movement descriptions and timestamps
            
            **Transaction Safety:**
            - Entire operation wrapped in database transaction
            - Automatic rollback on any error (insufficient stock, validation failures, etc.)
            - Comprehensive error codes for programmatic handling
            
            **Example Scenarios:**
            
            **1. Primary Inwarding (P-012)**
            ```json
            {
                "order_no": "P-012",
                "order_type": "Primary Order",
                "movement_type": "Primary Inwarding",
                "description": "Receiving goods from supplier",
                "items": [
                    {
                        "product_id": 101,
                        "quantity": 10,
                        "batch_code": "B2025001",
                        "destination_warehouse_id": 1,
                        "mfg_date": "2025-01-15",
                        "exp_date": "2025-12-15"
                    }
                ]
            }
            ```
            
            **2. Internal Transfer (WH-001 to WH-002)**
            ```json
            {
                "order_no": "T-001",
                "order_type": "Transfer Order",
                "movement_type": "Internal Transfer",
                "description": "Stock rebalancing between warehouses",
                "items": [
                    {
                        "product_id": 101,
                        "quantity": 5,
                        "batch_code": "B2025001",
                        "source_warehouse_id": 1,
                        "destination_warehouse_id": 2
                    }
                ]
            }
            ```
            
            **3. Loadout for Delivery (S-045)**
            ```json
            {
                "order_no": "S-045",
                "order_type": "Secondary Order",
                "movement_type": "Loadout",
                "description": "Loading goods for delivery route 12",
                "items": [
                    {
                        "product_id": 101,
                        "quantity": 3,
                        "batch_code": "B2025001",
                        "source_warehouse_id": 1
                    }
                ]
            }
            ```
            
            **Error Handling:**
            - `INVENTORY_NOT_FOUND`: Source inventory record doesn't exist
            - `INSUFFICIENT_STOCK`: Not enough available quantity (considers booked stock)
            - `DATABASE_ERROR`: SQL/connection issues during processing
            - `JOURNAL_ERROR`: Failed to create audit trail entries
            
            **Response includes:**
            - Updated stock levels for all affected inventory records
            - Count of journal entries created for audit trail
            - Detailed breakdown of processed items with before/after quantities
            """
            pass
    
    # ============================================================================
    # CONTRACTS ENDPOINTS
    # ============================================================================
    
    @ns_contracts.route('/activate-contract')
    class ActivateContract(Resource):
        @ns_contracts.doc('activate_contract')
        @ns_contracts.doc(security='Bearer')
        @ns_contracts.expect(activate_contract_request)
        @ns_contracts.marshal_with(activate_contract_response, code=200)
        @ns_contracts.response(400, 'Validation error or business rule violation', error_response)
        @ns_contracts.response(500, 'Internal server error', error_response)
        def post(self):
            """📋 **Activate Brand Contract**
            
            Create a new contract for agreement-required services with optional discount.
            
            **Process:**
            1. Validates that the service requires an agreement (`qty_agmt_reqd = true`)
            2. Checks for existing active contracts (prevents duplicates)
            3. Validates date range (from_date < to_date)
            4. Creates contract record in `brand_contracts` table
            5. Optionally creates discount record in `brandpricelist` table
            
            **Business Rules:**
            - Only one active contract per brand-service combination
            - Contract end date must be after start date
            - Service must be marked as agreement-required
            - Discount percentage must be between 0-100% (if provided)
            
            **Usage Example:**
            ```javascript
            const response = await fetch('/api/v1/contracts/activate-contract', {
              method: 'POST',
              headers: {
                'Authorization': 'Bearer <token>',
                'Content-Type': 'application/json'
              },
              body: JSON.stringify({
                brand_id: 10,
                service_item_id: 14,
                from_date: '2025-11-01',
                to_date: '2025-11-30',
                committed_rate: 100.0,
                committed_qty: 100,
                discount_perc: 5.0,
                contract_reference: 'REF123'
              })
            });
            ```
            
            **Returns:**
            - `contract_id`: ID of the created contract
            - `discount_id`: ID of created discount (if discount applied)
            """
            pass  # Implementation in contracts.py

    # ============================================================================
    # SYSTEM ENDPOINTS  
    # ============================================================================
    
    @ns_system.route('/health')
    class SystemHealth(Resource):
        @ns_system.doc('health_check')
        @ns_system.marshal_with(success_response, code=200)
        def get(self):
            """❤️ **Health Check**
            
            Verify API server is running and responsive.
            
            **Returns:**
            - Server status
            - Current timestamp
            - Basic system information
            """
            pass
    
    @ns_system.route('/endpoints')
    class SystemEndpoints(Resource):
        @ns_system.doc('list_endpoints')
        @ns_system.marshal_with(success_response, code=200)
        def get(self):
            """📋 **API Endpoints Documentation**
            
            Returns comprehensive list of all available API endpoints.
            
            **Includes:**
            - Endpoint URLs
            - HTTP methods
            - Brief descriptions
            - Authentication requirements
            """
            pass
    
    @ns_system.route('/info')
    class SystemInfo(Resource):
        @ns_system.doc('api_info')
        @ns_system.marshal_with(success_response, code=200)
        def get(self):
            """ℹ️ **API Information**
            
            Returns basic API information and available endpoints.
            
            **Equivalent to:** `GET /` (root endpoint)
            
            **Returns:**
            - API version and title
            - Available endpoint categories
            - Links to documentation
            - Server status
            """
            pass
    
    @ns_orders.route('/debug/schema')
    class DebugSchema(Resource):
        @ns_orders.doc('debug_schema_info')
        @ns_orders.doc(security='Bearer')
        @ns_orders.marshal_with(success_response, code=200)
        def get(self):
            """🔧 **Debug Schema Information**
            
            Development endpoint for debugging database schema alignment.
            
            **⚠️ Development Only** - Remove in production.
            """
            pass

    # ============================================================================
    # WAREHOUSE LOADOUT ENDPOINTS
    # ============================================================================

    @ns_loadout.route('/cities')
    class LoadoutCities(Resource):
        @ns_loadout.doc('get_loadout_cities')
        @ns_loadout.marshal_with(loadout_cities_response, code=200)
        @ns_loadout.response(500, 'Internal server error', error_response)
        def get(self):
            """🏙️ **Get Cities for Loadout**
            
            Retrieve all cities that have warehouses with loadout operations.
            
            **Returns:**
            List of cities where warehouse loadouts can be performed.
            
            **Usage:**
            ```javascript
            const response = await fetch('/api/v1/loadout/cities');
            const data = await response.json();
            console.log('Available cities:', data.cities);
            ```
            """
            pass

    @ns_loadout.route('/warehouses')
    class LoadoutWarehouses(Resource):
        @ns_loadout.doc('get_loadout_warehouses')
        @ns_loadout.param('city', 'Filter warehouses by city name', type=str)
        @ns_loadout.marshal_with(loadout_warehouses_response, code=200)
        @ns_loadout.response(500, 'Internal server error', error_response)
        def get(self):
            """🏭 **Get Warehouses for Loadout**
            
            Retrieve warehouses filtered by city for loadout operations.
            
            **Query Parameters:**
            - `city` (optional): Filter warehouses by city name
            
            **Returns:**
            List of warehouses available for loadout operations.
            
            **Usage:**
            ```javascript
            const response = await fetch('/api/v1/loadout/warehouses?city=Mumbai');
            const data = await response.json();
            console.log('Mumbai warehouses:', data.warehouses);
            ```
            """
            pass

    @ns_loadout.route('/warehouse-orders')
    class LoadoutWarehouseOrders(Resource):
        @ns_loadout.doc('get_warehouse_orders')
        @ns_loadout.param('city', 'Filter by city name (auto-determines warehouse)', type=str, example='Mumbai')
        @ns_loadout.param('warehouse_id', 'Filter by specific warehouse ID (optional)', type=int)
        @ns_loadout.param('status', 'Order status filter (default: planned)', type=str)
        @ns_loadout.marshal_with(loadout_orders_response, code=200)
        @ns_loadout.response(500, 'Internal server error', error_response)
        def get(self):
            """📦 **Get Warehouse Orders for Loadout**
            
            Retrieve warehouse orders ready for loadout execution with trip and vehicle details.
            **Primary usage: Filter by city** - system automatically determines the appropriate warehouse.
            
            **Query Parameters:**
            - `city` (recommended): Filter by city name - automatically determines warehouse from city
            - `warehouse_id` (optional): Direct warehouse ID filter (use only for advanced cases)
            - `status` (optional): Order status filter (default: 'planned')
            
            **Returns:**
            List of warehouse orders with complete trip, vehicle, and warehouse information.
            
            **Order Statuses:**
            - `planned`: Orders ready for loadout
            - `in_progress`: Currently being loaded
            - `completed`: Loadout finished
            - `partially_loaded`: Partial completion
            
            **Usage (Recommended - City-based):**
            ```javascript
            const response = await fetch('/api/v1/loadout/warehouse-orders?city=Mumbai&status=planned');
            const data = await response.json();
            console.log('Orders ready for loadout:', data.warehouse_orders);
            ```
            
            **Usage (Advanced - Direct warehouse):**
            ```javascript
            const response = await fetch('/api/v1/loadout/warehouse-orders?warehouse_id=1&status=planned');
            ```
            
            **Troubleshooting:**
            - If no orders appear, check that orders have status='planned'
            - Verify city has an associated warehouse (check `/loadout/warehouses?city=CityName`)
            - Check that wh_movement_type is 'Loadout' in database
            """
            pass

    @ns_loadout.route('/warehouse-order-details/<int:wh_order_id>')
    class LoadoutWarehouseOrderDetails(Resource):
        @ns_loadout.doc('get_warehouse_order_details')
        @ns_loadout.marshal_with(success_response, code=200)
        @ns_loadout.response(404, 'Warehouse order not found', error_response)
        @ns_loadout.response(500, 'Internal server error', error_response)
        def get(self, wh_order_id):
            """📋 **Get Warehouse Order Details with Batches**
            
            Retrieve detailed warehouse order information including available inventory batches for loadout execution.
            
            **Path Parameters:**
            - `wh_order_id`: Warehouse order ID
            
            **Returns:**
            Complete order details including:
            - Order header information
            - Product list with planned quantities
            - Available inventory batches (FEFO sorted)
            - Batch-level details (mfg date, exp date, quantities)
            
            **Usage:**
            ```javascript
            const response = await fetch('/api/v1/loadout/warehouse-order-details/2156');
            const data = await response.json();
            console.log('Order details:', data.warehouse_order_details);
            ```
            """
            pass

    @ns_loadout.route('/execute-loadout')
    class ExecuteLoadout(Resource):
        @ns_loadout.doc('execute_loadout')
        @ns_loadout.doc(security='Bearer')
        @ns_loadout.expect(success_response)  # TODO: Create proper loadout execution model
        @ns_loadout.marshal_with(success_response, code=200)
        @ns_loadout.response(400, 'Invalid loadout data', error_response)
        @ns_loadout.response(404, 'Warehouse order not found', error_response)
        @ns_loadout.response(500, 'Internal server error', error_response)
        def post(self):
            """🚛 **Execute Warehouse Loadout**
            
            Execute warehouse loadout with batch tracking and inventory updates.
            
            **Process:**
            1. Validate loadout details and batch selections
            2. Update inventory quantities (reduce available stock)
            3. Create loadout transaction records
            4. Update warehouse order status
            5. Generate trip execution records
            
            **Request Body:**
            ```json
            {
              "wh_order_id": 2156,
              "loadout_details": [
                {
                  "product_id": 123,
                  "planned_qty": 10,
                  "batches": [
                    {
                      "inventory_id": 456,
                      "selected_qty": 5,
                      "batch_code": "BATCH001"
                    }
                  ]
                }
              ],
              "user_id": "user123",
              "notes": "Loadout completed successfully"
            }
            ```
            
            **Returns:**
            Execution result with updated inventory and transaction IDs.
            
            **Headers Required:**
            - `Authorization: Bearer <access_token>`
            """
            pass

    # ============================================================================
    # TRIP PLANNING ENDPOINTS
    # ============================================================================

    @ns_trip_planning.route('/pending-orders')
    class TripPlanningPendingOrders(Resource):
        @ns_trip_planning.doc('get_pending_orders_for_trip_planning')
        @ns_trip_planning.doc(security='Bearer')
        @ns_trip_planning.param('city', 'Filter by city name (optional)', type=str, example='Mumbai')
        @ns_trip_planning.param('planning_date', 'Planning date (YYYY-MM-DD) - currently not used', type=str, example='2025-11-06')
        @ns_trip_planning.param('mode', 'Planning mode: brand (grouped) or invoice (individual)', type=str, default='brand', enum=['brand', 'invoice'])
        @ns_trip_planning.marshal_with(trip_planning_pending_orders_response, code=200)
        @ns_trip_planning.response(500, 'Internal server error', error_response)
        def get(self):
            """📋 **Get Pending Orders for Trip Planning**
            
            Retrieve secondary orders that are ready for trip assignment. Returns different data structures based on planning mode.
            
            **Planning Modes:**
            - **`brand`**: Groups orders by brand and city for bulk assignment
            - **`invoice`**: Returns individual orders for detailed planning
            
            **Query Parameters:**
            - `city` (optional): Filter orders by delivery city
            - `mode` (optional): Planning mode - 'brand' or 'invoice' (default: 'brand')
            - `planning_date` (optional): Target planning date (currently not filtering by date)
            
            **Brand Mode Response:**
            Returns grouped data with order counts, quantities, and store information per brand/city combination.
            
            **Invoice Mode Response:**
            Returns individual order details including store information, quantities, and delivery requirements.
            
            **Headers Required:**
            - `Authorization: Bearer <access_token>`
            
            **Usage Examples:**
            ```javascript
            // Get brand-grouped orders for Mumbai
            const brandOrders = await fetch('/api/v1/trip-planning/pending-orders?city=Mumbai&mode=brand', {
              headers: { 'Authorization': 'Bearer ' + token }
            });
            
            // Get individual orders for detailed planning
            const individualOrders = await fetch('/api/v1/trip-planning/pending-orders?mode=invoice', {
              headers: { 'Authorization': 'Bearer ' + token }
            });
            ```
            """
            pass

    @ns_trip_planning.route('/available-vehicles')
    class TripPlanningAvailableVehicles(Resource):
        @ns_trip_planning.doc('get_available_vehicles_for_trip_planning')
        @ns_trip_planning.doc(security='Bearer')
        @ns_trip_planning.param('city', 'Filter vehicles by city (optional)', type=str, example='Mumbai')
        @ns_trip_planning.param('planning_date', 'Planning date (YYYY-MM-DD) - currently not used', type=str, example='2025-11-06')
        @ns_trip_planning.marshal_with(trip_planning_vehicles_response, code=200)
        @ns_trip_planning.response(500, 'Internal server error', error_response)
        def get(self):
            """🚛 **Get Available Vehicles for Trip Planning**
            
            Retrieve vehicles available for trip assignment, including their current status and capacity information.
            
            **Query Parameters:**
            - `city` (optional): Filter vehicles by base city
            - `planning_date` (optional): Target planning date (currently not used for filtering)
            
            **Returns:**
            List of vehicles with current assignment status, capacity, and availability information.
            
            **Vehicle Status:**
            - Shows current trip assignments and order counts
            - Indicates availability for new assignments
            - Includes capacity and ownership information
            
            **Headers Required:**
            - `Authorization: Bearer <access_token>`
            
            **Usage:**
            ```javascript
            const vehicles = await fetch('/api/v1/trip-planning/available-vehicles?city=Mumbai', {
              headers: { 'Authorization': 'Bearer ' + token }
            });
            const availableVehicles = await vehicles.json();
            console.log('Available vehicles:', availableVehicles.data);
            ```
            """
            pass

    @ns_trip_planning.route('/assign-trip')
    class TripPlanningAssignTrip(Resource):
        @ns_trip_planning.doc('assign_orders_to_trip')
        @ns_trip_planning.doc(security='Bearer')
        @ns_trip_planning.expect(trip_assignment_request)
        @ns_trip_planning.marshal_with(trip_assignment_response, code=200)
        @ns_trip_planning.response(400, 'Invalid request data', error_response)
        @ns_trip_planning.response(404, 'Vehicle not found', error_response)
        @ns_trip_planning.response(500, 'Internal server error', error_response)
        def post(self):
            """🎯 **Assign Orders to Trip**
            
            **THIS IS THE CORE TRIP CREATION ENDPOINT** - Creates trips in the trips table and assigns orders.
            
            Assign pending orders to a vehicle, creating or updating a trip. This endpoint handles both brand-level 
            and invoice-level assignments and automatically generates warehouse orders for the trip.
            
            **Process:**
            1. **Validate vehicle and orders**
            2. **Create or find existing trip** for the vehicle
            3. **Assign orders to trip** and update order status to 'Trip Assigned'
            4. **Auto-generate warehouse order** with proper warehouse IDs:
               - **Origin Warehouse**: Physical warehouse for the city (from `/loadout/warehouses`)
               - **Destination Warehouse**: Vehicle's associated warehouse ID
            5. **Return trip and warehouse order information**
            
            **Request Body for Brand Mode:**
            ```json
            {
              "vehicle_id": "MH01AB1234",
              "orders": ["10_Mumbai", "15_Mumbai"],
              "city": "Mumbai",
              "planning_mode": "brand"
            }
            ```
            
            **Request Body for Invoice Mode:**
            ```json
            {
              "vehicle_id": "MH01AB1234", 
              "orders": [12345, 12346, 12347],
              "city": "Mumbai",
              "planning_mode": "invoice"
            }
            ```
            
            **Returns:**
            Trip creation result with warehouse order information and any warnings.
            
            **Automatic Warehouse Order Creation:**
            This endpoint automatically calls the warehouse order generation API to create loadout instructions
            for the newly assigned trip.
            
            **Headers Required:**
            - `Authorization: Bearer <access_token>`
            """
            pass

    @ns_trip_planning.route('/unassign-trip')
    class TripPlanningUnassignTrip(Resource):
        @ns_trip_planning.doc('unassign_orders_from_trip')
        @ns_trip_planning.doc(security='Bearer')
        @ns_trip_planning.expect(trip_unassignment_request)
        @ns_trip_planning.marshal_with(success_response, code=200)
        @ns_trip_planning.response(400, 'Invalid request data', error_response)
        @ns_trip_planning.response(404, 'Trip not found', error_response)
        @ns_trip_planning.response(500, 'Internal server error', error_response)
        def post(self):
            """🔄 **Unassign Orders from Trip**
            
            Remove orders from trip assignment and clean up associated warehouse orders.
            
            **Process:**
            1. Find orders assigned to the specified trip
            2. Reset order status to 'Pending' and remove trip assignment
            3. Update or delete associated warehouse orders
            4. Delete trip if no orders remain assigned
            
            **Request Body:**
            ```json
            {
              "trip_id": 171,
              "orders": [12345, 12346]  // Optional: specific orders to unassign
            }
            ```
            
            **Behavior:**
            - If `orders` array is provided: Unassigns only specified orders
            - If `orders` array is empty/missing: Unassigns ALL orders from trip
            - Automatically deletes trip if no orders remain
            - Updates warehouse orders to reflect changes
            
            **Returns:**
            Success confirmation with unassignment details.
            
            **Headers Required:**
            - `Authorization: Bearer <access_token>`
            
            **Usage:**
            ```javascript
            // Unassign specific orders
            const response = await fetch('/api/v1/trip-planning/unassign-trip', {
              method: 'POST',
              headers: {
                'Content-Type': 'application/json',
                'Authorization': 'Bearer ' + token
              },
              body: JSON.stringify({
                trip_id: 171,
                orders: [12345, 12346]
              })
            });
            
            // Unassign all orders from trip
            const response = await fetch('/api/v1/trip-planning/unassign-trip', {
              method: 'POST', 
              headers: {
                'Content-Type': 'application/json',
                'Authorization': 'Bearer ' + token
              },
              body: JSON.stringify({ trip_id: 171 })
            });
            ```
            """
            pass

    # ============================================================================
    # WAREHOUSE ORDER MANAGEMENT ENDPOINTS
    # ============================================================================

    @ns_warehouse_orders.route('/generate-from-trip')
    class GenerateWarehouseOrderFromTrip(Resource):
        @ns_warehouse_orders.doc('generate_warehouse_order_from_trip')
        @ns_warehouse_orders.doc(security='Bearer')
        @ns_warehouse_orders.expect(generate_warehouse_order_request)
        @ns_warehouse_orders.marshal_with(warehouse_order_response, code=201)
        @ns_warehouse_orders.response(400, 'Invalid request data', error_response)
        @ns_warehouse_orders.response(404, 'Trip not found', error_response)
        @ns_warehouse_orders.response(500, 'Internal server error', error_response)
        def post(self):
            """🚛 **Generate Warehouse Order from Trip**
            
            Create a warehouse order automatically from trip data by aggregating all secondary orders assigned to the trip.
            
            **Process:**
            1. Validate trip ID and retrieve trip information
            2. Aggregate all secondary orders assigned to the trip
            3. Create warehouse order header with trip details
            4. Generate warehouse order details for each product
            5. Set initial status as 'planned' for loadout execution
            
            **Warehouse ID Determination:**
            - **`origin_wh_id`**: Physical warehouse ID for the city (get from `/loadout/warehouses?city={city}`)
            - **`destination_wh_id`**: Vehicle's associated warehouse ID (typically vehicle's warehouse_id)
            
            **Request Body:**
            ```json
            {
              "trip_id": 171,
              "origin_wh_id": 1,
              "destination_wh_id": 16,
              "movement_reference": "TRIP-171-20251105"
            }
            ```
            
            **Returns:**
            Created warehouse order information with ID and summary.
            
            **Headers Required:**
            - `Authorization: Bearer <access_token>`
            
            **Usage:**
            ```javascript
            const response = await fetch('/api/v1/warehouse-orders/generate-from-trip', {
              method: 'POST',
              headers: {
                'Content-Type': 'application/json',
                'Authorization': 'Bearer ' + accessToken
              },
              body: JSON.stringify({
                trip_id: 171,
                origin_wh_id: 1,
                destination_wh_id: 11
              })
            });
            ```
            """
            pass

    @ns_warehouse_orders.route('/<int:warehouse_order_id>')
    class WarehouseOrderById(Resource):
        @ns_warehouse_orders.doc('get_warehouse_order_by_id')
        @ns_warehouse_orders.doc(security='Bearer')
        @ns_warehouse_orders.marshal_with(warehouse_order_details_response, code=200)
        @ns_warehouse_orders.response(404, 'Warehouse order not found', error_response)
        @ns_warehouse_orders.response(500, 'Internal server error', error_response)
        def get(self, warehouse_order_id):
            """📋 **Get Warehouse Order Details by ID**
            
            Retrieve complete warehouse order information including header and all line items.
            
            **Path Parameters:**
            - `warehouse_order_id`: Warehouse order ID
            
            **Returns:**
            Complete warehouse order details with product line items.
            
            **Headers Required:**
            - `Authorization: Bearer <access_token>`
            
            **Usage:**
            ```javascript
            const response = await fetch('/api/v1/warehouse-orders/2156', {
              headers: {
                'Authorization': 'Bearer ' + accessToken
              }
            });
            const orderDetails = await response.json();
            ```
            """
            pass

    @ns_warehouse_orders.route('/<int:warehouse_order_id>/status')
    class WarehouseOrderStatusUpdate(Resource):
        @ns_warehouse_orders.doc('update_warehouse_order_status')
        @ns_warehouse_orders.doc(security='Bearer')
        @ns_warehouse_orders.expect(warehouse_order_status_update)
        @ns_warehouse_orders.marshal_with(success_response, code=200)
        @ns_warehouse_orders.response(400, 'Invalid status', error_response)
        @ns_warehouse_orders.response(404, 'Warehouse order not found', error_response)
        @ns_warehouse_orders.response(500, 'Internal server error', error_response)
        def patch(self, warehouse_order_id):
            """📝 **Update Warehouse Order Status**
            
            Update the status of a warehouse order (e.g., planned → in_progress → completed).
            
            **Path Parameters:**
            - `warehouse_order_id`: Warehouse order ID
            
            **Request Body:**
            ```json
            {
              "status": "completed"
            }
            ```
            
            **Valid Status Values:**
            - `planned`: Initial status, ready for loadout
            - `in_progress`: Currently being processed
            - `completed`: Loadout finished successfully
            - `cancelled`: Order cancelled
            
            **Returns:**
            Success confirmation with updated status.
            
            **Headers Required:**
            - `Authorization: Bearer <access_token>`
            """
            pass

    @ns_warehouse_orders.route('/create')
    class CreateWarehouseOrder(Resource):
        @ns_warehouse_orders.doc('create_warehouse_order_directly')
        @ns_warehouse_orders.doc(security='Bearer')
        @ns_warehouse_orders.expect(warehouse_order_create_request)
        @ns_warehouse_orders.marshal_with(warehouse_order_response, code=201)
        @ns_warehouse_orders.response(400, 'Invalid request data', error_response)
        @ns_warehouse_orders.response(500, 'Internal server error', error_response)
        def post(self):
            """📦 **Create Warehouse Order Directly**
            
            Create a warehouse order manually without linking to a trip (for advanced use cases).
            
            **Request Body:**
            ```json
            {
              "origin_wh_id": 1,
              "destination_wh_id": 11,
              "movement_type": "outbound",
              "planned_date": "2025-11-05T08:00:00",
              "movement_reference": "MANUAL-20251105",
              "product_quantities": [
                {"product_id": 123, "qty": 10},
                {"product_id": 124, "qty": 5}
              ]
            }
            ```
            
            **Returns:**
            Created warehouse order information.
            
            **Headers Required:**
            - `Authorization: Bearer <access_token>`
            """
            pass

    @ns_warehouse_orders.route('/by-trip/<int:trip_id>')
    class WarehouseOrdersByTrip(Resource):
        @ns_warehouse_orders.doc('get_warehouse_orders_by_trip')
        @ns_warehouse_orders.doc(security='Bearer')
        @ns_warehouse_orders.marshal_with(warehouse_orders_by_trip_response, code=200)
        @ns_warehouse_orders.response(404, 'Trip not found', error_response)
        @ns_warehouse_orders.response(500, 'Internal server error', error_response)
        def get(self, trip_id):
            """🚛 **Get Warehouse Orders by Trip ID**
            
            Retrieve all warehouse orders associated with a specific trip.
            
            **Path Parameters:**
            - `trip_id`: Trip ID
            
            **Returns:**
            List of warehouse orders for the specified trip.
            
            **Headers Required:**
            - `Authorization: Bearer <access_token>`
            
            **Usage:**
            ```javascript
            const response = await fetch('/api/v1/warehouse-orders/by-trip/171', {
              headers: {
                'Authorization': 'Bearer ' + accessToken
              }
            });
            const tripOrders = await response.json();
            ```
            """
            pass

    @ns_warehouse_orders.route('/trip/<int:trip_id>/preview')
    class PreviewTripWarehouseOrder(Resource):
        @ns_warehouse_orders.doc('preview_trip_warehouse_order')
        @ns_warehouse_orders.doc(security='Bearer')
        @ns_warehouse_orders.marshal_with(warehouse_order_details_response, code=200)
        @ns_warehouse_orders.response(404, 'Trip not found', error_response)
        @ns_warehouse_orders.response(500, 'Internal server error', error_response)
        def get(self, trip_id):
            """👁️ **Preview Warehouse Order for Trip**
            
            Preview what a warehouse order would look like if generated from a trip (without creating it).
            
            **Path Parameters:**
            - `trip_id`: Trip ID to preview
            
            **Returns:**
            Preview of warehouse order structure and contents.
            
            **Headers Required:**
            - `Authorization: Bearer <access_token>`
            
            **Usage:**
            ```javascript
            const response = await fetch('/api/v1/warehouse-orders/trip/171/preview', {
              headers: {
                'Authorization': 'Bearer ' + accessToken
              }
            });
            const preview = await response.json();
            ```
            """
            pass

    @ns_warehouse_orders.route('/trip/<int:trip_id>/update')
    class UpdateWarehouseOrdersForTrip(Resource):
        @ns_warehouse_orders.doc('update_warehouse_orders_for_trip')
        @ns_warehouse_orders.doc(security='Bearer')
        @ns_warehouse_orders.marshal_with(success_response, code=200)
        @ns_warehouse_orders.response(404, 'Trip not found', error_response)
        @ns_warehouse_orders.response(500, 'Internal server error', error_response)
        def post(self, trip_id):
            """🔄 **Update Warehouse Orders for Trip Changes**
            
            Update existing warehouse orders when trip details change (e.g., orders added/removed from trip).
            
            **Path Parameters:**
            - `trip_id`: Trip ID to update warehouse orders for
            
            **Process:**
            1. Find existing warehouse orders for the trip
            2. Compare current trip orders with warehouse order contents
            3. Update warehouse order details to reflect changes
            4. Add new products or adjust quantities as needed
            
            **Returns:**
            Success confirmation with update summary.
            
            **Headers Required:**
            - `Authorization: Bearer <access_token>`
            
            **Usage:**
            ```javascript
            const response = await fetch('/api/v1/warehouse-orders/trip/171/update', {
              method: 'POST',
              headers: {
                'Authorization': 'Bearer ' + accessToken
              }
            });
            ```
            """
            pass

    @ns_warehouse_orders.route('/trip/<int:trip_id>/delete')
    class DeleteWarehouseOrdersForTrip(Resource):
        @ns_warehouse_orders.doc('delete_warehouse_orders_for_trip')
        @ns_warehouse_orders.doc(security='Bearer')
        @ns_warehouse_orders.marshal_with(success_response, code=200)
        @ns_warehouse_orders.response(404, 'Trip not found', error_response)
        @ns_warehouse_orders.response(500, 'Internal server error', error_response)
        def delete(self, trip_id):
            """🗑️ **Delete All Warehouse Orders for Trip**
            
            Delete all warehouse orders associated with a trip (used when trip is cancelled).
            
            **Path Parameters:**
            - `trip_id`: Trip ID to delete warehouse orders for
            
            **Process:**
            1. Find all warehouse orders linked to the trip
            2. Verify no loadout operations are in progress
            3. Delete warehouse order details first (referential integrity)
            4. Delete warehouse order headers
            
            **Returns:**
            Success confirmation with deletion summary.
            
            **Headers Required:**
            - `Authorization: Bearer <access_token>`
            
            **Usage:**
            ```javascript
            const response = await fetch('/api/v1/warehouse-orders/trip/171/delete', {
              method: 'DELETE',
              headers: {
                'Authorization': 'Bearer ' + accessToken
              }
            });
            ```
            
            **⚠️ Warning:**
            This action is irreversible and will delete all warehouse order data for the trip.
            """
            pass
    
    # ============================================================================
    # BEAT MANAGEMENT ENDPOINTS
    # ============================================================================
    
    @ns_beat_management.route('/users')
    class BeatManagementUsers(Resource):
        @ns_beat_management.doc('get_users',
            description="""
            ### Get paginated list of users
            
            Supports filtering by:
            - City
            - Search term (name, email, phone)
            - Pagination (page, per_page)
            
            **Query Parameters:**
            - `city`: Filter by city name (default: All)
            - `search`: Search in name/email/phone
            - `page`: Page number (default: 1)
            - `per_page`: Items per page (default: 10)
            """,
            params={
                'city': 'City name to filter',
                'search': 'Search term',
                'page': 'Page number',
                'per_page': 'Items per page'
            })
        def get(self):
            """Get users with pagination and filters"""
            pass
        
        @ns_beat_management.doc('create_user',
            description="""
            ### Create a new user
            
            Creates a new user in the system with specified role and location.
            
            **Required Fields:**
            - name
            - email
            - role
            """,
            body=models.get('user_create_request'))
        def post(self):
            """Create a new user"""
            pass
    
    @ns_beat_management.route('/users/<int:user_id>')
    class BeatManagementUserDetail(Resource):
        @ns_beat_management.doc('update_user',
            description="""
            ### Update user details
            
            Update user information including role, city assignment, and active status.
            """,
            body=models.get('user_update_request'))
        def put(self, user_id):
            """Update user"""
            pass
        
        @ns_beat_management.doc('delete_user',
            description="""
            ### Soft delete a user
            
            Sets user's is_active to False. Cannot delete users with active trip assignments.
            """)
        def delete(self, user_id):
            """Delete user (soft delete)"""
            pass
    
    @ns_beat_management.route('/beats')
    class BeatAssignments(Resource):
        @ns_beat_management.doc('get_beat_assignments',
            description="""
            ### Get trip assignments (beat assignments)
            
            Returns trips with assigned drivers, supporting filtering by:
            - City
            - Trip status
            - Search term
            
            **Query Parameters:**
            - `city`: Filter by city (default: All)
            - `status`: Filter by trip status (default: All)
            - `search`: Search in driver name, city, type
            - `page`: Page number (default: 1)
            - `per_page`: Items per page (default: 10)
            
            **Trip Statuses:**
            - planned
            - assigned
            - on-route
            - ready_for_settlement
            - settled
            - cancelled
            """,
            params={
                'city': 'City name',
                'status': 'Trip status',
                'search': 'Search term',
                'page': 'Page number',
                'per_page': 'Items per page'
            })
        def get(self):
            """Get beat assignments (trips with assigned drivers)"""
            pass
    
    @ns_beat_management.route('/trips')
    class Trips(Resource):
        @ns_beat_management.doc('get_trips_by_city',
            description="""
            ### Get trips filtered by city
            
            Returns trips for assignment, optionally filtered by city.
            Used for driver assignment dropdowns.
            
            **Query Parameters:**
            - `city`: Filter by city name
            """,
            params={'city': 'City name to filter'})
        def get(self):
            """Get trips for assignment"""
            pass
    
    @ns_beat_management.route('/trips/<int:trip_id>')
    class TripDetail(Resource):
        @ns_beat_management.doc('get_trip_details',
            description="""
            ### Get detailed trip information
            
            Returns complete trip details including assigned driver, vehicle, and order count.
            """)
        def get(self, trip_id):
            """Get trip details"""
            pass
        
        @ns_beat_management.doc('update_trip',
            description="""
            ### Update trip details
            
            Update trip information including city, type, vehicle, status, and assigned driver.
            
            **Allowed Fields:**
            - trip_city
            - trip_type
            - trip_vehicle_id
            - trip_status
            - assigned_driver
            """)
        def put(self, trip_id):
            """Update trip"""
            pass
        
        @ns_beat_management.doc('delete_trip',
            description="""
            ### Delete a trip
            
            Deletes a trip only if it has no assigned orders.
            """)
        def delete(self, trip_id):
            """Delete trip (only if no orders)"""
            pass
    
    @ns_beat_management.route('/trips/<int:trip_id>/assign-driver')
    class TripDriverAssignment(Resource):
        @ns_beat_management.doc('assign_driver_to_trip',
            description="""
            ### Assign a driver to a trip
            
            Assigns a driver (user) to a trip by updating the trip's assigned_driver field.
            
            **Request Body:**
            ```json
            {
              "driver_id": 1
            }
            ```
            
            **Validation:**
            - Driver must exist
            - Driver must be active
            """,
            body=models.get('assign_driver_request'))
        def put(self, trip_id):
            """Assign driver to trip"""
            pass
    
    @ns_beat_management.route('/trips/<int:trip_id>/status')
    class TripStatus(Resource):
        @ns_beat_management.doc('update_trip_status',
            description="""
            ### Update trip status
            
            Update the lifecycle status of a trip.
            
            **Valid Statuses:**
            - planned
            - assigned
            - on-route
            - ready_for_settlement
            - settled
            - cancelled
            
            **Request Body:**
            ```json
            {
              "status": "on-route"
            }
            ```
            """,
            body=models.get('trip_status_update_request'))
        def put(self, trip_id):
            """Update trip status"""
            pass
    
    return api