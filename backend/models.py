from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, UTC
import bcrypt

db = SQLAlchemy()



def _status_label(entity, status_id, fallback_text):
    from services import statuses  # local import: services import models
    if status_id is None:
        return fallback_text or ('Accepted' if entity != 'trip' else None)
    return statuses.label(entity, status_id, fallback_text)

class CologicUser(db.Model):
    """Maps to existing admin.Logins table in PostgreSQL"""
    __tablename__ = 'Logins'
    __table_args__ = {'schema': 'admin'}
    
    # Primary key
    LoginIID = db.Column('LoginIID', db.BigInteger, primary_key=True)
    
    # Core user fields - these definitely exist
    LoginUserID = db.Column('LoginUserID', db.String(255))
    LoginEmailID = db.Column('LoginEmailID', db.String(255), unique=True, nullable=False)
    UserName = db.Column('UserName', db.String(255))
    ProfileFile = db.Column('ProfileFile', db.String(255))
    
    # Password fields - confirmed to exist
    Password = db.Column('Password', db.String(255))
    PasswordHint = db.Column('PasswordHint', db.String(255))
    PasswordSalt = db.Column('PasswordSalt', db.String(255))
    
    # Foreign key relationships - confirmed to exist
    CustomerID = db.Column('CustomerID', db.BigInteger)
    SupplierID = db.Column('SupplierID', db.BigInteger)
    EmployeeID = db.Column('EmployeeID', db.BigInteger)
    
    # Status - confirmed to exist
    StatusID = db.Column('StatusID', db.SmallInteger)
    
    # Basic timestamp - confirmed to exist
    LastLoginDate = db.Column('LastLoginDate', db.DateTime)
    
    # Basic site info - confirmed to exist
    SiteID = db.Column('SiteID', db.Integer)
    
    def __repr__(self):
        return f'<CologicUser {self.LoginEmailID}>'
    
    def verify_password(self, password):
        """Verify password against existing .NET hash format"""
        if not self.Password:
            return False
        
        try:
            # TODO: Implement actual .NET password verification
            return bcrypt.checkpw(password.encode('utf-8'), self.Password.encode('utf-8'))
        except:
            return False
    
    def to_dict(self):
        """Convert user object to dictionary for JSON response"""
        return {
            'login_iid': self.LoginIID,
            'login_user_id': self.LoginUserID,
            'login_email_id': self.LoginEmailID,
            'user_name': self.UserName,
            'full_name': self.UserName or self.LoginUserID,
            'profile_file': self.ProfileFile,
            'customer_id': self.CustomerID,
            'supplier_id': self.SupplierID,
            'employee_id': self.EmployeeID,
            'status_id': self.StatusID,
            'last_login_date': self.LastLoginDate.isoformat() if self.LastLoginDate else None,
            'site_id': self.SiteID,
            'is_active': self.StatusID == 1 if self.StatusID else True,
            
            # Additional fields for compatibility with React frontend
            'loginID': str(self.LoginIID),
            'userID': self.LoginIID,
            'sessionId': f'flask_session_{self.LoginIID}'
        }

class UserSession(db.Model):
    """Track user sessions for JWT token management"""
    __tablename__ = 'user_sessions'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.BigInteger, db.ForeignKey('admin.Logins.LoginIID'), nullable=False)
    session_id = db.Column(db.String(255), unique=True, nullable=False)
    ip_address = db.Column(db.String(45))
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(UTC))
    last_activity = db.Column(db.DateTime, default=lambda: datetime.now(UTC))
    
    user = db.relationship('CologicUser', backref='sessions')

class Brand(db.Model):
    """Maps to existing inventory.brands table in PostgreSQL"""
    __tablename__ = 'brands'
    __table_args__ = {'schema': 'inventory'}
    
    brand_id = db.Column('brand_id', db.Integer, primary_key=True)
    brand_name = db.Column('brand_name', db.Text)
    address = db.Column('address', db.Text)
    gstno = db.Column('gstno', db.Text)
    contactno = db.Column('contactno', db.Integer)
    # billing_method / billing_rate exist in the table (mirrored from live) but are not used:
    # what a brand is billed comes from Contract Management (contracts, rate contracts, city rates).
    legal_entity = db.Column('legal_entity', db.Text)
    fssai_no = db.Column('fssai_no', db.Text)
    active = db.Column('active', db.Boolean, default=True)
    
    def to_dict(self):
        return {
            'Key': str(self.brand_id),
            'Value': self.brand_name or '',
            'brand_id': self.brand_id,
            'brand_name': self.brand_name,
            'legal_entity': self.legal_entity,
            'address': self.address,
            'gstno': self.gstno,
            'active': self.active
        }

class Store(db.Model):
    """Maps to existing inventory.stores table in PostgreSQL"""
    __tablename__ = 'stores'
    __table_args__ = {'schema': 'inventory'}
    
    store_id = db.Column('store_id', db.Integer, primary_key=True)
    store_name = db.Column('store_name', db.Text)
    store_locality = db.Column('store_locality', db.Text)
    address = db.Column('address', db.Text)
    city_id = db.Column('city_id', db.Integer)  # FK to cities table
    brand_master = db.Column('brand_master', db.Text)  # Text field, not brand_id!
    locality_1 = db.Column('locality_1', db.Text)
    salesman_name = db.Column('salesman_name', db.Text)
    status = db.Column('status', db.Text)
    warehouse_master = db.Column('warehouse_master', db.Text)
    latitude = db.Column('latitude', db.Numeric(12, 8))
    longitude = db.Column('longitude', db.Numeric(12, 8))
    google_place_id = db.Column('google_place_id', db.String(255))
    # The table is also "locations" (027): 1 Cologic warehouse, 2 customer warehouse, 3 store, 4 other address.
    # Store screens / matching use STORE_TYPE only.
    location_type_id = db.Column('location_type_id', db.SmallInteger, default=3)
    STORE_TYPE = 3
    
    def to_dict(self):
        return {
            'Key': str(self.store_id),
            'Value': self.store_name or '',
            'store_id': self.store_id,
            'store_name': self.store_name,
            'store_locality': self.store_locality,
            'city_id': self.city_id,
            'brand_master': self.brand_master,
            'address': self.address,
            'status': self.status,
            'warehouse_master': self.warehouse_master,
            'latitude': float(self.latitude) if self.latitude else None,
            'longitude': float(self.longitude) if self.longitude else None,
            'google_place_id': self.google_place_id
        }

class Product(db.Model):
    """Maps to existing inventory.products table in PostgreSQL"""
    __tablename__ = 'products'
    __table_args__ = {'schema': 'inventory'}
    
    product_id = db.Column('product_id', db.Integer, primary_key=True)
    brand_id = db.Column('brand_id', db.Integer)  # FK to brands table
    product_name = db.Column('product_name', db.Text)
    gst_percentage = db.Column('gst_percentage', db.Text)
    brand_master_link = db.Column('brand_master_link', db.Text)
    product_category = db.Column('product_category', db.Text)
    mrp = db.Column('mrp', db.Text)
    sku_id = db.Column('sku_id', db.Text)
    sku_name = db.Column('sku_name', db.Text)
    hsn_code = db.Column('hsn_code', db.Text)

class City(db.Model):
    """Maps to existing inventory.cities table in PostgreSQL"""
    __tablename__ = 'cities'
    __table_args__ = {'schema': 'inventory', 'extend_existing': True}

    city_id = db.Column('city_id', db.Integer, primary_key=True)
    city_name = db.Column('city_name', db.Text)


class Warehouse(db.Model):
    """Maps to existing inventory.warehouses table in PostgreSQL"""
    __tablename__ = 'warehouses'
    __table_args__ = {'schema': 'inventory'}
    
    warehouse_id = db.Column('warehouse_id', db.Integer, primary_key=True)
    warehouse_name = db.Column('warehouse_name', db.Text)
    wh_type = db.Column('wh_type', db.Text)
    brand_id = db.Column('brand_id', db.Integer)
    warehouse_parent_city_id = db.Column('warehouse_parent_city_id', db.Integer)
    latitude = db.Column('latitude', db.Numeric(12, 8))
    longitude = db.Column('longitude', db.Numeric(12, 8))

    # The city comes from inventory.cities via warehouse_parent_city_id
    # (the old warehouse_parent_city text column has been dropped).
    city = db.relationship(
        'City',
        primaryjoin='foreign(Warehouse.warehouse_parent_city_id) == City.city_id',
        viewonly=True, lazy='joined', uselist=False)

    @property
    def warehouse_parent_city(self):
        return self.city.city_name if self.city else None

    def to_dict(self):
        return {
            'warehouse_id': self.warehouse_id,
            'warehouse_name': self.warehouse_name,
            'warehouse_parent_city': self.warehouse_parent_city,
            'wh_type': self.wh_type,
            'brand_id': self.brand_id,
            'warehouse_parent_city_id': self.warehouse_parent_city_id,
            'latitude': float(self.latitude) if self.latitude else None,
            'longitude': float(self.longitude) if self.longitude else None
        }

class Inventory(db.Model):
    """Maps to existing inventory.inventories table in PostgreSQL"""
    __tablename__ = 'inventories'
    __table_args__ = {'schema': 'inventory'}
    
    # Primary key
    inventory_id = db.Column('inventory_id', db.BigInteger, primary_key=True, autoincrement=True)
    
    # Actual database columns
    warehouse_id = db.Column('warehouse_id', db.Integer)
    brand_id = db.Column('brand_id', db.Integer)  # FK to brands table
    product_id = db.Column('product_id', db.Integer)  # FK to products table
    quantity_available = db.Column('quantity_available', db.Integer)
    quantity_booked_inward = db.Column('quantity_booked_inward', db.Integer)
    quantity_booked_outward = db.Column('quantity_booked_outward', db.Integer)
    batch_code = db.Column('batch_code', db.String(45))
    mfg_date = db.Column('mfg_date', db.Date)
    exp_date = db.Column('exp_date', db.Date)
    
    def to_dict(self):
        return {
            'inventory_id': self.inventory_id,
            'warehouse_id': self.warehouse_id,
            'brand_id': self.brand_id,
            'product_id': self.product_id,
            'quantity_available': self.quantity_available or 0,
            'quantity_booked_inward': self.quantity_booked_inward or 0,
            'quantity_booked_outward': self.quantity_booked_outward or 0,
            'batch_code': self.batch_code,
            'mfg_date': self.mfg_date.strftime('%Y-%m-%d') if self.mfg_date else None,
            'exp_date': self.exp_date.strftime('%Y-%m-%d') if self.exp_date else None
        }

class InventoryJournal(db.Model):
    """Maps to existing inventory.inventoryjournal table in PostgreSQL"""
    __tablename__ = 'inventoryjournal'
    __table_args__ = {'schema': 'inventory'}
    
    # Primary key - manually managed bigint
    journal_no = db.Column('journal_no', db.BigInteger, primary_key=True)
    
    # Order information - order_no is bigint in database, not string
    order_no = db.Column('order_no', db.BigInteger)
    order_type = db.Column('order_type', db.Text)  # Added missing field
    
    # Movement details
    movement_type = db.Column('movement_type', db.Text)  # Added missing field
    description = db.Column('description', db.Text)  # Added missing field
    date_time = db.Column('date_time', db.DateTime, default=datetime.utcnow)
    
    # Warehouse information
    origin_wh_id = db.Column('origin_wh_id', db.Integer)
    destination_wh_id = db.Column('destination_wh_id', db.Integer)
    
    # Product information (from FK constraint)
    product_id = db.Column('product_id', db.Integer)
    
    # Quantity tracking
    qty = db.Column('qty', db.Numeric)  # Added missing field
    inward_quantity = db.Column('inward_quantity', db.Numeric)  # Added missing field
    outward_quantity = db.Column('outward_quantity', db.Numeric)  # Added missing field
    
    # Batch tracking
    batch_code = db.Column('batch_code', db.Text)
    
    # Stock level after transaction
    updated_stock = db.Column('updated_stock', db.Numeric)
    
    def to_dict(self):
        return {
            'journal_no': self.journal_no,
            'order_no': self.order_no,
            'order_type': self.order_type,
            'movement_type': self.movement_type,
            'description': self.description,
            'date_time': self.date_time.strftime('%Y-%m-%d %H:%M:%S') if self.date_time else None,
            'origin_wh_id': self.origin_wh_id,
            'destination_wh_id': self.destination_wh_id,
            'product_id': self.product_id,
            'qty': float(self.qty) if self.qty else 0.0,
            'inward_quantity': float(self.inward_quantity) if self.inward_quantity else 0.0,
            'outward_quantity': float(self.outward_quantity) if self.outward_quantity else 0.0,
            'batch_code': self.batch_code,
            'updated_stock': float(self.updated_stock) if self.updated_stock else 0.0
        }

class SecondaryOrder(db.Model):
    """Maps to existing inventory.secondaryorders table in PostgreSQL"""
    __tablename__ = 'secondaryorders'
    __table_args__ = {'schema': 'inventory'}
    
    # Primary key
    order_no = db.Column('order_no', db.Integer, primary_key=True)
    
    # Core order fields matching exact database schema
    order_brand = db.Column('order_brand', db.Integer)  # Foreign key to inventory.brands table
    booking_date = db.Column('booking_date', db.DateTime)  # timestamp without time zone
    store_id = db.Column('store_id', db.Integer)  # Foreign key to inventory.stores table
    delivery_reqd_date = db.Column('delivery_reqd_date', db.Date)
    order_qty = db.Column('order_qty', db.Integer)
    order_city = db.Column('order_city', db.Text)
    order_locality = db.Column('order_locality', db.Text)
    trip_number = db.Column('trip_number', db.Text)
    trip_assigned = db.Column('trip_assigned', db.Integer)
    invoice_date = db.Column('invoice_date', db.Date)
    invoice_id = db.Column('invoice_id', db.String(45))
    invoice_amount = db.Column('invoice_amount', db.Numeric(10, 0))
    cologic_charges = db.Column('cologic_charges', db.Numeric(10, 0))
    order_status = db.Column('order_status', db.String(45))   # live text, for reports; the app uses status_id
    status_id = db.Column('status_id', db.SmallInteger)        # services/statuses.py (local-only)
    order_city_id = db.Column('order_city_id', db.Integer)
    order_number = db.Column('order_number', db.Text)
    vehicle_id = db.Column('vehicle_id', db.Text)
    origin_warehouse_id = db.Column('origin_warehouse_id', db.Integer)
    delivered_time = db.Column('delivered_time', db.DateTime)  # Timestamp when order was delivered (for mobile app)

    
    def to_dict(self, brand_name=None, store_name=None, brand_active=None):
        return {
            'id': self.order_no,
            'order_no': self.order_no,
            'order_number': self.order_number or f'ORD-{self.order_no}',
            'brand_name': brand_name or 'Unknown Brand',
            'brand_active': brand_active,
            'store_name': store_name or 'Unknown Store',
            'city': self.order_city or '',
            'locality': self.order_locality or '',
            'trip': self.trip_number or '',
            'invoice_number': self.invoice_id or '',
            'order_quantity': self.order_qty or 0,
            'invoice_amount': float(self.invoice_amount) if self.invoice_amount else 0.0,
            'cologic_charges': float(self.cologic_charges) if self.cologic_charges else 0.0,
            'driver': str(self.trip_assigned) if self.trip_assigned else '',
            'order_date': self.booking_date.strftime('%Y-%m-%d') if self.booking_date else '',
            'booking_date': self.booking_date.isoformat() if self.booking_date else None,
            'status': _status_label('secondary', self.status_id, self.order_status),
            'status_id': self.status_id,
            'order_status': self.order_status,
            'delivery_reqd_date': self.delivery_reqd_date.strftime('%Y-%m-%d') if self.delivery_reqd_date else '',
            'invoice_date': self.invoice_date.strftime('%Y-%m-%d') if self.invoice_date else '',
            'vehicle_id': self.vehicle_id or '',
            'origin_warehouse_id': self.origin_warehouse_id,
            'order_brand_id': self.order_brand,
            'store_id': self.store_id,
            'order_city_id': self.order_city_id,
            'trip_assigned': self.trip_assigned,
            'delivered_time': self.delivered_time.isoformat() if self.delivered_time else None
        }


class SecondaryOrderDetail(db.Model):
    """Maps to existing inventory.secondaryorderdetails table in PostgreSQL"""
    __tablename__ = 'secondaryorderdetails'
    __table_args__ = {'schema': 'inventory'}
    
    # Primary key - auto-incrementing
    order_detail_no = db.Column('order_detail_no', db.Integer, primary_key=True, autoincrement=True)
    
    # Foreign key to secondaryorders
    order_no = db.Column('order_no', db.Integer, db.ForeignKey('inventory.secondaryorders.order_no'), nullable=False)
    
    # Product and quantity details
    product_id = db.Column('product_id', db.Integer, db.ForeignKey('inventory.products.product_id'))
    qty = db.Column('qty', db.Integer)
    unit_price = db.Column('unit_price', db.Numeric(10, 0))
    actual_qty = db.Column('actual_qty', db.Integer)
    
    # Batch and date information
    batch_code = db.Column('batch_code', db.String(45), default='0')
    mfg_date = db.Column('mfg_date', db.Date)
    exp_date = db.Column('exp_date', db.Date)
    
    # Relationships
    order = db.relationship('SecondaryOrder', backref=db.backref('details', lazy=True))
    
    def to_dict(self, product_name=None):
        return {
            'id': self.order_detail_no,
            'order_detail_no': self.order_detail_no,
            'order_no': self.order_no,
            'line_number': self.order_detail_no,  # Frontend expects line_number
            'product_id': self.product_id,
            'product_name': product_name or f'Product {self.product_id}',
            'batch_code': self.batch_code or '',
            'quantity': self.qty or 0,
            'unit_price': float(self.unit_price) if self.unit_price else 0.0,
            'total_amount': float(self.unit_price * self.qty) if self.unit_price and self.qty else 0.0,
            'actual_qty': self.actual_qty or 0,
            'manufacturing_date': self.mfg_date.strftime('%Y-%m-%d') if self.mfg_date else '',
            'expiry_date': self.exp_date.strftime('%Y-%m-%d') if self.exp_date else ''
        }


class Trip(db.Model):
    """The one trips table (inventory.colo_trips, migration 040): every trip, live's and CoLo's (services/colo_trips.py)"""
    __tablename__ = 'colo_trips'
    __table_args__ = {'schema': 'inventory'}
    
    trip_id = db.Column('trip_id', db.Integer, primary_key=True)
    trip_date = db.Column('trip_date', db.DateTime)
    trip_city = db.Column('trip_city', db.Text)
    trip_type = db.Column('trip_type', db.Text)
    trip_vehicle_id = db.Column('trip_vehicle_id', db.String(255))
    assigned_driver = db.Column('assigned_driver', db.Integer, db.ForeignKey('inventory.appusers.user_id'))
    trip_status = db.Column('trip_status', db.Text, default='planned')   # live text, never updated
    status_id = db.Column('status_id', db.SmallInteger)                    # services/statuses.py (local-only)
    warehouse_id = db.Column('warehouse_id', db.Integer)                   # Cologic warehouse it leaves from (local, 026)
    kind = db.Column('kind', db.Text, default='distribution')              # distribution | intra | inter (040)
    source = db.Column('source', db.Text, default='colo')                  # live | colo | excel (040)

    # Relationships
    driver = db.relationship('AppUser', foreign_keys=[assigned_driver], backref='assigned_trips')
    warehouse = db.relationship('Warehouse', primaryjoin='foreign(Trip.warehouse_id) == Warehouse.warehouse_id', viewonly=True)

    @property
    def city_name(self):
        """The trip's city: its warehouse's city (026), else the old trip_city text."""
        return (self.warehouse.warehouse_parent_city if self.warehouse else None) or self.trip_city
    orders = db.relationship('SecondaryOrder', 
                           foreign_keys=[SecondaryOrder.trip_assigned],
                           primaryjoin='Trip.trip_id == SecondaryOrder.trip_assigned',
                           backref='assigned_trip')
    
    def to_dict(self):
        return {
            'trip_id': self.trip_id,
            'trip_date': self.trip_date.isoformat() if self.trip_date else None,
            'trip_city': self.city_name,
            'warehouse_name': self.warehouse.warehouse_name if self.warehouse else None,
            'trip_type': self.trip_type,
            'trip_vehicle_id': self.trip_vehicle_id,
            'assigned_driver': self.assigned_driver,
            'trip_status': self.trip_status,
            'status_id': self.status_id,
            'warehouse_id': self.warehouse_id,
            'status': _status_label('trip', self.status_id, None),
            'driver_name': self.driver.name if self.driver else None,
            'driver_phone': self.driver.phone if self.driver else None,
            'orders_count': len(self.orders) if self.orders else 0
        }


class Vehicle(db.Model):
    """Maps to existing inventory.vehicles table in PostgreSQL"""
    __tablename__ = 'vehicles'
    __table_args__ = {'schema': 'inventory'}
    
    vehicleiid = db.Column('vehicleiid', db.Integer, primary_key=True)
    vehicleid = db.Column('vehicleid', db.String(255), nullable=False)
    vehiclename = db.Column('vehiclename', db.Text)
    vehicletype = db.Column('vehicletype', db.Text)
    vehiclecapacity = db.Column('vehiclecapacity', db.Integer)
    vehicleownership = db.Column('vehicleownership', db.Text)
    city = db.Column('city', db.Text)
    city_id = db.Column('city_id', db.Integer)
    warehouse_id = db.Column('warehouse_id', db.Integer)            # live's vehicle stock location
    home_warehouse_id = db.Column('home_warehouse_id', db.Integer)  # Cologic warehouse it works from (local, 026)

    def to_dict(self, trip_info=None):
        return {
            'vehicleiid': self.vehicleiid,
            'vehicleid': self.vehicleid,
            'vehiclename': self.vehiclename,
            'vehicletype': self.vehicletype,
            'vehiclecapacity': self.vehiclecapacity or 0,
            'vehicleownership': self.vehicleownership,
            'city': self.city,
            'city_id': self.city_id,
            'warehouse_id': self.warehouse_id,
            'home_warehouse_id': self.home_warehouse_id,
            'trip_info': trip_info,
            'is_assigned': trip_info is not None,
            'display_name': f"{self.vehiclename} ({self.vehicleid})" if self.vehiclename else self.vehicleid
        }


# ============================================================================
# PRIMARY ORDER MODELS
# ============================================================================

class PrimaryOrder(db.Model):
    """Maps to existing inventory.primaryorders table in PostgreSQL"""
    __tablename__ = 'primaryorders'
    __table_args__ = {'schema': 'inventory'}
    
    # Primary key
    primary_order_id = db.Column('primary_order_id', db.BigInteger, primary_key=True)
    
    # Core order fields matching exact database schema
    origin_wh_id = db.Column('origin_wh_id', db.Integer)  # Brand's warehouse
    destination_wh_id = db.Column('destination_wh_id', db.Integer)  # Our warehouse in city
    primary_movement_type = db.Column('primary_movement_type', db.Text)  # "Primary Transport Required" flag
    primary_order_brand_id = db.Column('primary_order_brand_id', db.Integer)  # Foreign key to inventory.brands table
    primary_order_planned_date = db.Column('primary_order_planned_date', db.DateTime)  # timestamp without time zone
    primary_order_total_qty = db.Column('primary_order_total_qty', db.BigInteger)
    primary_order_status = db.Column('primary_order_status', db.Text)   # live text, for reports
    status_id = db.Column('status_id', db.SmallInteger)                  # services/statuses.py (local-only)
    primary_order_booking_date = db.Column('primary_order_booking_date', db.DateTime)  # timestamp without time zone
    primary_order_actual_date = db.Column('primary_order_actual_date', db.DateTime)  # timestamp without time zone
    trip_assigned = db.Column('trip_assigned', db.Integer)
    order_type_id = db.Column('order_type_id', db.Integer)
    order_type_name = db.Column('order_type_name', db.Text)
    order_number = db.Column('order_number', db.Text)
    vehicle_id = db.Column('vehicle_id', db.Text)
    
    def to_dict(self, brand_name='', warehouse_name=''):
        """Convert to dictionary with additional computed fields"""
        return {
            'id': self.primary_order_id,
            'primary_order_id': self.primary_order_id,
            'origin_wh_id': self.origin_wh_id,
            'destination_wh_id': self.destination_wh_id,
            'primary_movement_type': self.primary_movement_type,
            'primary_order_brand_id': self.primary_order_brand_id,
            'brand_name': brand_name,  # From join
            'warehouse_name': warehouse_name,  # From join
            'primary_order_planned_date': self.primary_order_planned_date.strftime('%Y-%m-%d') if self.primary_order_planned_date else None,
            'primary_order_total_qty': self.primary_order_total_qty or 0,
            'primary_order_status': self.primary_order_status,
            'status_id': self.status_id,
            'status': _status_label('primary', self.status_id, self.primary_order_status),
            'primary_order_booking_date': self.primary_order_booking_date.strftime('%Y-%m-%d') if self.primary_order_booking_date else None,
            'primary_order_actual_date': self.primary_order_actual_date.strftime('%Y-%m-%d') if self.primary_order_actual_date else None,
            'trip_assigned': self.trip_assigned,
            'order_type_id': self.order_type_id,
            'order_type_name': self.order_type_name,
            'order_number': self.order_number,
            'vehicle_id': self.vehicle_id,
            # Display fields
            'display_date': self.primary_order_booking_date.strftime('%d/%m/%Y') if self.primary_order_booking_date else '',
            'primary_transport_required': self.order_type_name == 'Primary Transport Required' if self.order_type_name else False,
        }


class PrimaryOrderDetail(db.Model):
    """Maps to existing inventory.primaryorderdetails table in PostgreSQL"""
    __tablename__ = 'primaryorderdetails'
    __table_args__ = {'schema': 'inventory'}
    
    # Primary key
    primary_order_detail_id = db.Column('primary_order_detail_id', db.BigInteger, primary_key=True)
    
    # Foreign key to parent order
    primary_order_id = db.Column('primary_order_id', db.BigInteger)
    
    # Product details
    product_id = db.Column('product_id', db.Integer)
    planned_qty = db.Column('planned_qty', db.BigInteger)
    actual_qty = db.Column('actual_qty', db.BigInteger)
    batch_code = db.Column('batch_code', db.String(45), default='0')
    mfg_date = db.Column('mfg_date', db.Date)
    exp_date = db.Column('exp_date', db.Date)
    
    def to_dict(self, product_name=''):
        """Convert to dictionary with product name"""
        return {
            'primary_order_detail_id': self.primary_order_detail_id,
            'primary_order_id': self.primary_order_id,
            'line_number': 1,  # Default line number, will be updated in API if needed
            'product_id': self.product_id,
            'product_name': product_name,  # From join
            'planned_qty': self.planned_qty or 0,
            'actual_qty': self.actual_qty or 0,
            'batch_code': self.batch_code or '0',
            'mfg_date': self.mfg_date.isoformat() if self.mfg_date else None,
            'exp_date': self.exp_date.isoformat() if self.exp_date else None,
            'manufacturing_date': self.mfg_date.strftime('%d/%m/%Y') if self.mfg_date else '',
            'expiry_date': self.exp_date.strftime('%d/%m/%Y') if self.exp_date else '',
        }

class TripAssignment(db.Model):
    """Trip Assignment table for managing trip-store-order relationships"""
    __tablename__ = 'trip_assignments'
    __table_args__ = {'schema': 'inventory'}
    
    # Primary key
    assignment_id = db.Column('assignment_id', db.Integer, primary_key=True)
    
    # Foreign keys
    trip_id = db.Column('trip_id', db.Integer, db.ForeignKey('inventory.colo_trips.trip_id'), nullable=False)
    store_id = db.Column('store_id', db.Integer, db.ForeignKey('inventory.stores.store_id'), nullable=False)
    invoice_id = db.Column('invoice_id', db.String(50), nullable=False)
    
    # Core assignment data
    delivery_sequence = db.Column('delivery_sequence', db.Integer, nullable=False)
    assignment_status = db.Column('assignment_status', db.String(20), default='assigned')
    
    # Operational tracking
    estimated_arrival_time = db.Column('estimated_arrival_time', db.DateTime)
    actual_arrival_time = db.Column('actual_arrival_time', db.DateTime)
    delivery_notes = db.Column('delivery_notes', db.Text)
    
    # Audit trail
    assigned_date = db.Column('assigned_date', db.DateTime, default=datetime.utcnow)
    assigned_by = db.Column('assigned_by', db.Integer)
    last_updated = db.Column('last_updated', db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    updated_by = db.Column('updated_by', db.Integer)
    
    # Relationships
    trip = db.relationship('Trip', backref=db.backref('assignments', lazy=True))
    store = db.relationship('Store', backref=db.backref('trip_assignments', lazy=True))
    
    def to_dict(self, include_store_details=False):
        """Convert to dictionary"""
        result = {
            'assignment_id': self.assignment_id,
            'trip_id': self.trip_id,
            'store_id': self.store_id,
            'invoice_id': self.invoice_id,
            'delivery_sequence': self.delivery_sequence,
            'assignment_status': self.assignment_status,
            'estimated_arrival_time': self.estimated_arrival_time.isoformat() if self.estimated_arrival_time else None,
            'actual_arrival_time': self.actual_arrival_time.isoformat() if self.actual_arrival_time else None,
            'delivery_notes': self.delivery_notes,
            'assigned_date': self.assigned_date.isoformat() if self.assigned_date else None,
            'assigned_by': self.assigned_by,
            'last_updated': self.last_updated.isoformat() if self.last_updated else None,
            'updated_by': self.updated_by
        }
        
        # Include store details if requested
        if include_store_details and self.store:
            result.update({
                'store_name': self.store.store_name,
                'store_address': self.store.address,
                'store_latitude': float(self.store.latitude) if self.store.latitude else None,
                'store_longitude': float(self.store.longitude) if self.store.longitude else None
            })
        
        return result


# ============================================================================
# APP USER MANAGEMENT MODELS (Beat Management System)
# ============================================================================

class AppUser(db.Model):
    """Application users including drivers, salesmen, and admins"""
    __tablename__ = 'appusers'
    __table_args__ = {'schema': 'inventory'}
    
    user_id = db.Column('user_id', db.Integer, primary_key=True)
    email = db.Column('email', db.String(255), unique=True, nullable=False)
    name = db.Column('name', db.String(255), nullable=False)
    role = db.Column('role', db.String(50), nullable=False)  # admin, warehouse_manager, driver, salesman
    city = db.Column('city', db.String(100))
    city_id = db.Column('city_id', db.Integer)
    warehouse_id = db.Column('warehouse_id', db.Integer, db.ForeignKey('inventory.warehouses.warehouse_id'))
    phone = db.Column('phone', db.String(20))
    photo_url = db.Column('photo_url', db.Text)
    is_active = db.Column('is_active', db.Boolean, default=True)
    last_login = db.Column('last_login', db.DateTime)
    created_at = db.Column('created_at', db.DateTime, default=datetime.utcnow)
    updated_at = db.Column('updated_at', db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    created_by = db.Column('created_by', db.Integer)
    updated_by = db.Column('updated_by', db.Integer)
    
    # Firebase integration columns
    firebase_uid = db.Column('firebase_uid', db.String(255), unique=True)
    auth_provider = db.Column('auth_provider', db.String(50), default='firebase')
    
    # Relationships
    warehouse = db.relationship('Warehouse', backref=db.backref('users', lazy=True))
    
    def to_dict(self, include_sensitive=False):
        result = {
            'user_id': self.user_id,
            'email': self.email,
            'name': self.name,
            'role': self.role,
            'city': self.city,
            'city_id': self.city_id,
            'warehouse_id': self.warehouse_id,
            'warehouse_name': self.warehouse.warehouse_name if self.warehouse else None,
            'phone': self.phone,
            'photo_url': self.photo_url,
            'is_active': self.is_active,
            'last_login': self.last_login.isoformat() if self.last_login else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'auth_provider': self.auth_provider
        }
        
        if include_sensitive:
            result['firebase_uid'] = self.firebase_uid
            result['created_by'] = self.created_by
            result['updated_by'] = self.updated_by
        
        return result

def user_label(identity):
    """Human-readable user for logs: the JWT identity is the numeric login id in the web app
    (and sometimes the email); return the login email when it can be found."""
    if identity is None:
        return None
    try:
        user = CologicUser.query.get(int(identity))
    except (TypeError, ValueError):
        return str(identity)
    except Exception:
        return str(identity)
    return user.LoginEmailID if user and user.LoginEmailID else str(identity)
