from flask_restx import Resource
from flask import request

def add_swagger_endpoints(api, namespaces, models):
    """Add documented endpoints to Swagger API"""
    
    ns_auth = namespaces['ns_auth']
    ns_orders = namespaces['ns_orders'] 
    ns_dropdown = namespaces['ns_dropdown']
    ns_inventory = namespaces['ns_inventory']
    ns_contracts = namespaces['ns_contracts']
    ns_loadout = namespaces['ns_loadout']
    ns_system = namespaces['ns_system']
    
    # Get models
    login_request = models['login_request']
    login_response = models['login_response']
    secondary_order_create = models['secondary_order_create']
    secondary_order_response = models['secondary_order_response']
    dropdown_option = models['dropdown_option']
    product_option = models['product_option']
    success_response = models['success_response']
    error_response = models['error_response']
    activate_contract_request = models['activate_contract_request']
    activate_contract_response = models['activate_contract_response']
    
    # Loadout models
    city_option = models['city_option']
    warehouse_option = models['warehouse_option']
    warehouse_order = models['warehouse_order']
    loadout_cities_response = models['loadout_cities_response']
    loadout_warehouses_response = models['loadout_warehouses_response']
    loadout_orders_response = models['loadout_orders_response']
    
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
            - 🗂️ **Filter**: Status, city, date range
            - 📊 **Sort**: Multiple fields with asc/desc order
            - 📄 **Pagination**: Configurable page size
            
            **Default Behavior:**
            - Returns last 2 days of orders if no date range specified
            - Sorts by booking_date descending
            - 25 items per page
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
        @ns_dropdown.marshal_list_with(dropdown_option, code=200)
        def get(self):
            """🏪 **Get Stores Dropdown**
            
            Returns stores filtered by brand and/or city.
            
            **Cascading Logic:**
            1. Select Brand → Filters available stores
            2. Select City → Further filters stores  
            3. Returns stores available in both brand and city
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
        @ns_loadout.param('warehouse_id', 'Filter by warehouse ID', type=int)
        @ns_loadout.param('city', 'Filter by city name', type=str)
        @ns_loadout.param('status', 'Order status filter (default: planned)', type=str)
        @ns_loadout.marshal_with(loadout_orders_response, code=200)
        @ns_loadout.response(500, 'Internal server error', error_response)
        def get(self):
            """📦 **Get Warehouse Orders for Loadout**
            
            Retrieve warehouse orders ready for loadout execution with trip and vehicle details.
            
            **Query Parameters:**
            - `warehouse_id` (optional): Filter by warehouse ID
            - `city` (optional): Filter by city name
            - `status` (optional): Order status filter (default: 'planned')
            
            **Returns:**
            List of warehouse orders with complete trip, vehicle, and warehouse information.
            
            **Order Statuses:**
            - `planned`: Orders ready for loadout
            - `in_progress`: Currently being loaded
            - `completed`: Loadout finished
            - `partially_loaded`: Partial completion
            
            **Usage:**
            ```javascript
            const response = await fetch('/api/v1/loadout/warehouse-orders?warehouse_id=1&status=planned');
            const data = await response.json();
            console.log('Orders ready for loadout:', data.warehouse_orders);
            ```
            
            **Troubleshooting:**
            - If no orders appear, check that orders have status='planned'
            - Verify warehouse_id matches the selected warehouse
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
    
    return api