from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from models import db, AppUser, Trip, Vehicle, Warehouse
from sqlalchemy import text, func, and_, or_
from datetime import datetime, UTC, timedelta, date
import uuid
import os
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

beat_management_bp = Blueprint('beat_management', __name__)

# ============================================================================
# APP USER MANAGEMENT
# ============================================================================

@beat_management_bp.route('/users', methods=['GET'])
@jwt_required()
def get_app_users():
    """Get all app users with optional filtering"""
    try:
        # Get query parameters
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 25, type=int)
        search = request.args.get('search', '', type=str)
        city = request.args.get('city', '', type=str)
        
        logger.info(f"🔍 Get users - page={page}, per_page={per_page}, search='{search}', city='{city}'")
        
        # Build query
        query = db.session.query(AppUser)
        
        # Apply filters
        if search:
            query = query.filter(
                or_(
                    AppUser.name.ilike(f'%{search}%'),
                    AppUser.email.ilike(f'%{search}%'),
                    AppUser.phone.ilike(f'%{search}%')
                )
            )
            
        if city and city != 'All':
            query = query.filter(AppUser.city == city)
        
        # Order by creation date (newest first)
        query = query.order_by(AppUser.created_at.desc())
        
        # Paginate
        users = query.paginate(
            page=page,
            per_page=per_page,
            error_out=False
        )
        
        # Get unique cities from appusers for filter dropdown
        cities = db.session.query(AppUser.city).distinct().filter(AppUser.city.isnot(None)).order_by(AppUser.city.asc()).all()
        
        return jsonify({
            'success': True,
            'users': [user.to_dict() for user in users.items],
            'pagination': {
                'page': users.page,
                'pages': users.pages,
                'per_page': users.per_page,
                'total': users.total,
                'has_next': users.has_next,
                'has_prev': users.has_prev
            },
            'filters': {
                'cities': [city[0] for city in cities if city[0]]
            }
        }), 200
        
    except Exception as e:
        logger.error(f"❌ Error fetching users: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


@beat_management_bp.route('/users', methods=['POST'])
@jwt_required()
def create_app_user():
    """Create a new app user"""
    try:
        data = request.get_json()
        current_user_id = get_jwt_identity()
        
        logger.info(f"📝 Creating new user: {data}")
        
        # Validate required fields
        required_fields = ['email', 'name', 'role']
        for field in required_fields:
            if field not in data or not data[field]:
                return jsonify({'success': False, 'error': f'Missing required field: {field}'}), 400
        
        # Validate role
        valid_roles = ['admin', 'warehouse_manager', 'driver', 'salesman']
        if data['role'] not in valid_roles:
            return jsonify({'success': False, 'error': f'Invalid role. Must be one of: {valid_roles}'}), 400
        
        # Check if email already exists
        existing_user = AppUser.query.filter_by(email=data['email']).first()
        if existing_user:
            return jsonify({'success': False, 'error': 'User with this email already exists'}), 400
        
        # Create new user
        new_user = AppUser(
            email=data['email'],
            name=data['name'],
            role=data['role'],
            city=data.get('city'),
            city_id=data.get('city_id'),
            warehouse_id=data.get('warehouse_id'),
            phone=data.get('phone'),
            photo_url=data.get('photo_url'),
            is_active=data.get('is_active', True),
            created_by=current_user_id
        )
        
        db.session.add(new_user)
        db.session.commit()
        
        logger.info(f"✅ Created user with ID: {new_user.user_id}")
        
        return jsonify({
            'success': True,
            'message': 'User created successfully',
            'user': new_user.to_dict()
        }), 201
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error creating user: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


@beat_management_bp.route('/users/<int:user_id>', methods=['PUT'])
@jwt_required()
def update_app_user(user_id):
    """Update an app user"""
    try:
        data = request.get_json()
        current_user_id = get_jwt_identity()
        
        logger.info(f"📝 Updating user {user_id}: {data}")
        
        # Find user
        user = AppUser.query.get(user_id)
        if not user:
            return jsonify({'success': False, 'error': 'User not found'}), 404
        
        # Update fields
        updateable_fields = ['name', 'role', 'city', 'city_id', 'warehouse_id', 'phone', 'photo_url', 'is_active']
        for field in updateable_fields:
            if field in data:
                setattr(user, field, data[field])
        
        user.updated_by = current_user_id
        user.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        logger.info(f"✅ Updated user {user_id}")
        
        return jsonify({
            'success': True,
            'message': 'User updated successfully',
            'user': user.to_dict()
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error updating user: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


@beat_management_bp.route('/users/<int:user_id>', methods=['DELETE'])
@jwt_required()
def delete_app_user(user_id):
    """Delete an app user"""
    try:
        current_user_id = get_jwt_identity()
        
        logger.info(f"🗑️ Deleting user {user_id}")
        
        # Find user
        user = AppUser.query.get(user_id)
        if not user:
            return jsonify({'success': False, 'error': 'User not found'}), 404
        
        # Check if user has assigned trips
        assigned_trips = Trip.query.filter_by(assigned_driver=user_id).first()
        
        if assigned_trips:
            return jsonify({
                'success': False, 
                'error': 'Cannot delete user with assigned trips. Please reassign trips first.'
            }), 400
        
        # Soft delete by marking as inactive
        user.is_active = False
        user.updated_by = current_user_id
        user.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        logger.info(f"✅ Deleted user {user_id}")
        
        return jsonify({
            'success': True,
            'message': 'User deactivated successfully'
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error deleting user: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


# ============================================================================
# TRIP MANAGEMENT
# ============================================================================

@beat_management_bp.route('/beats', methods=['GET'])
@jwt_required()
def get_beat_assignments():
    """Get trip assignments (beats) - all trips with optional date range filtering"""
    try:
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)
        search = request.args.get('search', '', type=str)
        status = request.args.get('status', 'All', type=str)
        city = request.args.get('city', 'All', type=str)
        warehouse_id = request.args.get('warehouse_id', type=int)
        date_from = request.args.get('dateFrom', '', type=str)
        date_to = request.args.get('dateTo', '', type=str)
        
        logger.info(f"🔍 Get beat assignments - page={page}, search='{search}', status='{status}', city='{city}', dateFrom='{date_from}', dateTo='{date_to}'")
        
        # Build query for ALL distribution trips (removed assigned_driver filter)
        query = db.session.query(Trip).filter(Trip.kind == 'distribution')
        
        # Filter by date range
        if date_from:
            query = query.filter(func.date(Trip.trip_date) >= date_from)
        if date_to:
            query = query.filter(func.date(Trip.trip_date) <= date_to)
        
        # Filter by warehouse (or by city, derived from the trip's warehouse)
        if warehouse_id:
            query = query.filter(Trip.warehouse_id == warehouse_id)
        elif city and city != 'All':
            query = query.filter(_in_city(city))

        # Filter by status
        if status and status != 'All':
            query = query.filter(Trip.trip_status == status)
        
        # Search by driver name or trip details
        if search:
            # Left join to include trips without assigned drivers
            query = query.outerjoin(AppUser, Trip.assigned_driver == AppUser.user_id).filter(
                or_(
                    AppUser.name.ilike(f'%{search}%'),
                    Trip.trip_city.ilike(f'%{search}%'),
                    Trip.warehouse_id.in_(db.session.query(Warehouse.warehouse_id).filter(Warehouse.warehouse_name.ilike(f'%{search}%'))),
                    Trip.trip_type.ilike(f'%{search}%'),
                    Trip.trip_vehicle_id.ilike(f'%{search}%')
                )
            )
        
        # Order by trip_id descending (most recent trips first)
        query = query.order_by(Trip.trip_id.desc())
        
        # Count total
        total = query.count()
        
        # Paginate
        trips = query.offset((page - 1) * per_page).limit(per_page).all()
        
        return jsonify({
            'success': True,
            'beats': [trip.to_dict() for trip in trips],
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': total,
                'pages': (total + per_page - 1) // per_page
            }
        }), 200
        
    except Exception as e:
        logger.error(f"❌ Error fetching beat assignments: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


def _in_city(city):
    """Trips in a city: their warehouse is in it (026), or (no warehouse) the old trip_city text says so."""
    wh_ids = db.session.execute(text('''SELECT w.warehouse_id FROM inventory.warehouses w
                                          JOIN inventory.cities c ON c.city_id = w.warehouse_parent_city_id
                                         WHERE c.city_name = :c'''), {'c': city}).scalars().all()
    return or_(Trip.warehouse_id.in_(wh_ids), and_(Trip.warehouse_id.is_(None), Trip.trip_city == city))


@beat_management_bp.route('/trips', methods=['GET'])
@jwt_required()
def get_trips():
    """Get trips filtered by city (for dropdown selection)"""
    try:
        city = request.args.get('city', '', type=str)
        warehouse_id = request.args.get('warehouse_id', type=int)

        logger.info(f"🔍 Get trips - warehouse={warehouse_id} city='{city}'")

        # Build query (distribution trips only: black-box trips have no beat)
        query = db.session.query(Trip).filter(Trip.kind == 'distribution')

        if warehouse_id:
            query = query.filter(Trip.warehouse_id == warehouse_id)
        elif city and city != 'All':
            query = query.filter(_in_city(city))
        
        # Order by most recent
        query = query.order_by(Trip.trip_date.desc()).limit(100)
        
        trips = query.all()
        
        return jsonify({
            'success': True,
            'trips': [trip.to_dict() for trip in trips]
        }), 200
        
    except Exception as e:
        logger.error(f"❌ Error fetching trips: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


@beat_management_bp.route('/trips/<int:trip_id>/assign-driver', methods=['PUT'])
@jwt_required()
def assign_driver_to_trip(trip_id):
    """Assign a driver to a trip"""
    try:
        data = request.get_json()
        driver_id = data.get('driver_id')
        
        logger.info(f"📝 Assigning driver {driver_id} to trip {trip_id}")
        
        if not driver_id:
            return jsonify({'success': False, 'error': 'driver_id is required'}), 400
        
        # Find trip
        trip = Trip.query.get(trip_id)
        if not trip:
            return jsonify({'success': False, 'error': 'Trip not found'}), 404
        
        # Find driver/user
        user = AppUser.query.get(driver_id)
        if not user:
            return jsonify({'success': False, 'error': 'User not found'}), 404
        
        if not user.is_active:
            return jsonify({'success': False, 'error': 'User is not active'}), 400
        
        # Assign driver to trip
        trip.assigned_driver = driver_id
        
        db.session.commit()
        
        logger.info(f"✅ Assigned driver {driver_id} to trip {trip_id}")
        
        return jsonify({
            'success': True,
            'message': 'Driver assigned to trip successfully',
            'trip': trip.to_dict()
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error assigning driver to trip: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


@beat_management_bp.route('/trips/<int:trip_id>/status', methods=['PUT'])
@jwt_required()
def update_trip_status(trip_id):
    """Update trip status"""
    try:
        data = request.get_json()
        new_status = data.get('status')
        
        # Valid statuses
        valid_statuses = ['planned', 'assigned', 'on-route', 'ready_for_settlement', 'settled', 'cancelled']
        
        logger.info(f"📝 Updating trip {trip_id} status to {new_status}")
        
        if not new_status:
            return jsonify({'success': False, 'error': 'status is required'}), 400
        
        if new_status not in valid_statuses:
            return jsonify({
                'success': False, 
                'error': f'Invalid status. Must be one of: {", ".join(valid_statuses)}'
            }), 400
        
        # Find trip
        trip = Trip.query.get(trip_id)
        if not trip:
            return jsonify({'success': False, 'error': 'Trip not found'}), 404
        
        # Update status
        old_status = trip.trip_status
        trip.trip_status = new_status
        
        db.session.commit()
        
        logger.info(f"✅ Updated trip {trip_id} status from {old_status} to {new_status}")
        
        return jsonify({
            'success': True,
            'message': f'Trip status updated from {old_status} to {new_status}',
            'trip': trip.to_dict()
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error updating trip status: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


@beat_management_bp.route('/trips/<int:trip_id>', methods=['GET'])
@jwt_required()
def get_trip_details(trip_id):
    """Get detailed information about a specific trip"""
    try:
        logger.info(f"🔍 Getting details for trip {trip_id}")
        
        trip = Trip.query.get(trip_id)
        if not trip:
            return jsonify({'success': False, 'error': 'Trip not found'}), 404
        
        return jsonify({
            'success': True,
            'trip': trip.to_dict()
        }), 200
        
    except Exception as e:
        logger.error(f"❌ Error fetching trip details: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


@beat_management_bp.route('/trips/<int:trip_id>', methods=['PUT'])
@jwt_required()
def update_trip(trip_id):
    """Update trip details"""
    try:
        data = request.get_json()
        
        logger.info(f"📝 Updating trip {trip_id} with data: {data}")
        
        trip = Trip.query.get(trip_id)
        if not trip:
            return jsonify({'success': False, 'error': 'Trip not found'}), 404
        
        # Update allowed fields
        if 'trip_city' in data:
            trip.trip_city = data['trip_city']
        if 'trip_type' in data:
            trip.trip_type = data['trip_type']
        if 'trip_vehicle_id' in data:
            trip.trip_vehicle_id = data['trip_vehicle_id']
        if 'trip_status' in data:
            valid_statuses = ['planned', 'assigned', 'on-route', 'ready_for_settlement', 'settled', 'cancelled']
            if data['trip_status'] in valid_statuses:
                trip.trip_status = data['trip_status']
        if 'assigned_driver' in data:
            trip.assigned_driver = data['assigned_driver']
        
        db.session.commit()
        
        logger.info(f"✅ Updated trip {trip_id}")
        
        return jsonify({
            'success': True,
            'message': 'Trip updated successfully',
            'trip': trip.to_dict()
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error updating trip: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


@beat_management_bp.route('/trips/<int:trip_id>', methods=['DELETE'])
@jwt_required()
def delete_trip(trip_id):
    """Delete a trip (only if no orders assigned)"""
    try:
        logger.info(f"🗑️ Deleting trip {trip_id}")
        
        trip = Trip.query.get(trip_id)
        if not trip:
            return jsonify({'success': False, 'error': 'Trip not found'}), 404
        
        # Check if trip has orders
        if trip.orders and len(trip.orders) > 0:
            return jsonify({
                'success': False, 
                'error': f'Cannot delete trip with {len(trip.orders)} assigned orders'
            }), 400
        
        db.session.delete(trip)
        db.session.commit()
        
        logger.info(f"✅ Deleted trip {trip_id}")
        
        return jsonify({
            'success': True,
            'message': 'Trip deleted successfully'
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error deleting trip: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500
