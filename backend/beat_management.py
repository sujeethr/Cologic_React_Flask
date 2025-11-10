from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from models import db, AppUser, TripDriverAssignment, Trip, Vehicle, Warehouse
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
        role = request.args.get('role', '', type=str)
        city = request.args.get('city', '', type=str)
        warehouse_id = request.args.get('warehouse_id', type=int)
        is_active = request.args.get('is_active', type=str)
        
        logger.info(f"🔍 Get users - page={page}, per_page={per_page}, search='{search}', role='{role}', city='{city}', warehouse_id={warehouse_id}, is_active={is_active}")
        
        # Build query with joins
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
        
        if role and role != 'All':
            query = query.filter(AppUser.role == role)
            
        if city and city != 'All':
            query = query.filter(AppUser.city == city)
            
        if warehouse_id:
            query = query.filter(AppUser.warehouse_id == warehouse_id)
            
        if is_active in ['true', 'false']:
            query = query.filter(AppUser.is_active == (is_active == 'true'))
        
        # Order by creation date (newest first)
        query = query.order_by(AppUser.created_at.desc())
        
        # Paginate
        users = query.paginate(
            page=page,
            per_page=per_page,
            error_out=False
        )
        
        # Get unique cities and roles for filter dropdowns
        cities = db.session.query(AppUser.city).distinct().filter(AppUser.city.isnot(None)).all()
        roles = db.session.query(AppUser.role).distinct().all()
        warehouses = db.session.query(Warehouse).filter(Warehouse.is_active == True).all()
        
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
                'cities': [city[0] for city in cities if city[0]],
                'roles': [role[0] for role in roles if role[0]],
                'warehouses': [{'warehouse_id': w.warehouse_id, 'warehouse_name': w.warehouse_name} for w in warehouses]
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
        
        # Check if user has active assignments
        active_assignments = TripDriverAssignment.query.filter(
            and_(
                TripDriverAssignment.user_id == user_id,
                TripDriverAssignment.status.in_(['assigned', 'accepted', 'in_progress'])
            )
        ).first()
        
        if active_assignments:
            return jsonify({
                'success': False, 
                'error': 'Cannot delete user with active trip assignments'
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
# BEAT MANAGEMENT (TRIP-DRIVER ASSIGNMENTS)
# ============================================================================

@beat_management_bp.route('/beats', methods=['GET'])
@jwt_required()
def get_beats():
    """Get beat assignments with optional filtering"""
    try:
        # Get query parameters
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 25, type=int)
        search = request.args.get('search', '', type=str)
        status = request.args.get('status', '', type=str)
        city = request.args.get('city', '', type=str)
        assignment_date = request.args.get('assignment_date', '', type=str)
        user_id = request.args.get('user_id', type=int)
        
        logger.info(f"🔍 Get beats - page={page}, per_page={per_page}, search='{search}', status='{status}', city='{city}', assignment_date={assignment_date}, user_id={user_id}")
        
        # Build query with joins
        query = db.session.query(
            TripDriverAssignment,
            AppUser.name.label('user_name'),
            Trip.trip_city,
            Trip.trip_type,
            Vehicle.vehiclename.label('vehicle_name'),
            Vehicle.vehicleid.label('vehicle_id')
        ).join(
            AppUser, TripDriverAssignment.user_id == AppUser.user_id
        ).join(
            Trip, TripDriverAssignment.trip_id == Trip.trip_id
        ).outerjoin(
            Vehicle, TripDriverAssignment.vehicle_id == Vehicle.vehicleiid
        )
        
        # Apply filters
        if search:
            query = query.filter(
                or_(
                    AppUser.name.ilike(f'%{search}%'),
                    Trip.trip_city.ilike(f'%{search}%'),
                    Trip.trip_type.ilike(f'%{search}%'),
                    Vehicle.vehiclename.ilike(f'%{search}%'),
                    Vehicle.vehicleid.ilike(f'%{search}%')
                )
            )
        
        if status and status != 'All':
            query = query.filter(TripDriverAssignment.status == status)
            
        if city and city != 'All':
            query = query.filter(Trip.trip_city == city)
            
        if assignment_date:
            try:
                date_obj = datetime.strptime(assignment_date, '%Y-%m-%d').date()
                query = query.filter(TripDriverAssignment.assignment_date == date_obj)
            except ValueError:
                pass  # Ignore invalid date format
                
        if user_id:
            query = query.filter(TripDriverAssignment.user_id == user_id)
        
        # Order by assignment date (newest first)
        query = query.order_by(TripDriverAssignment.assignment_date.desc(), TripDriverAssignment.created_at.desc())
        
        # Paginate
        beats = query.paginate(
            page=page,
            per_page=per_page,
            error_out=False
        )
        
        # Format results
        result_beats = []
        for beat, user_name, trip_city, trip_type, vehicle_name, vehicle_id in beats.items:
            beat_dict = beat.to_dict()
            beat_dict.update({
                'user_name': user_name,
                'trip_city': trip_city,
                'trip_type': trip_type,
                'vehicle_name': vehicle_name or 'No Vehicle',
                'vehicle_id': vehicle_id,
                'display_name': f"{user_name} - {trip_city} ({assignment_date})"
            })
            result_beats.append(beat_dict)
        
        # Get filter options
        cities = db.session.query(Trip.trip_city).distinct().filter(Trip.trip_city.isnot(None)).all()
        statuses = db.session.query(TripDriverAssignment.status).distinct().all()
        
        return jsonify({
            'success': True,
            'beats': result_beats,
            'pagination': {
                'page': beats.page,
                'pages': beats.pages,
                'per_page': beats.per_page,
                'total': beats.total,
                'has_next': beats.has_next,
                'has_prev': beats.has_prev
            },
            'filters': {
                'cities': [city[0] for city in cities if city[0]],
                'statuses': [status[0] for status in statuses if status[0]]
            }
        }), 200
        
    except Exception as e:
        logger.error(f"❌ Error fetching beats: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


@beat_management_bp.route('/beats', methods=['POST'])
@jwt_required()
def create_beat_assignment():
    """Create a new beat assignment"""
    try:
        data = request.get_json()
        current_user_id = get_jwt_identity()
        
        logger.info(f"📝 Creating new beat assignment: {data}")
        
        # Validate required fields
        required_fields = ['trip_id', 'user_id', 'assignment_date']
        for field in required_fields:
            if field not in data or not data[field]:
                return jsonify({'success': False, 'error': f'Missing required field: {field}'}), 400
        
        # Parse assignment date
        try:
            assignment_date = datetime.strptime(data['assignment_date'], '%Y-%m-%d').date()
        except ValueError:
            return jsonify({'success': False, 'error': 'Invalid date format. Use YYYY-MM-DD'}), 400
        
        # Check if trip exists
        trip = Trip.query.get(data['trip_id'])
        if not trip:
            return jsonify({'success': False, 'error': 'Trip not found'}), 404
        
        # Check if user exists and is active
        user = AppUser.query.filter_by(user_id=data['user_id'], is_active=True).first()
        if not user:
            return jsonify({'success': False, 'error': 'User not found or inactive'}), 404
        
        # Check if vehicle exists (if provided)
        vehicle_id = data.get('vehicle_id')
        if vehicle_id:
            vehicle = Vehicle.query.get(vehicle_id)
            if not vehicle:
                return jsonify({'success': False, 'error': 'Vehicle not found'}), 404
        
        # Check for existing assignment for same trip and date
        existing_assignment = TripDriverAssignment.query.filter_by(
            trip_id=data['trip_id'],
            assignment_date=assignment_date
        ).first()
        
        if existing_assignment:
            return jsonify({
                'success': False, 
                'error': 'Trip already assigned for this date'
            }), 400
        
        # Check if user is already assigned on this date
        user_assignment = TripDriverAssignment.query.filter(
            and_(
                TripDriverAssignment.user_id == data['user_id'],
                TripDriverAssignment.assignment_date == assignment_date,
                TripDriverAssignment.status.in_(['assigned', 'accepted', 'in_progress'])
            )
        ).first()
        
        if user_assignment:
            return jsonify({
                'success': False, 
                'error': 'User already has an active assignment for this date'
            }), 400
        
        # Create new assignment
        new_assignment = TripDriverAssignment(
            trip_id=data['trip_id'],
            user_id=data['user_id'],
            vehicle_id=vehicle_id,
            assignment_date=assignment_date,
            status=data.get('status', 'assigned'),
            notes=data.get('notes'),
            created_by=current_user_id
        )
        
        db.session.add(new_assignment)
        db.session.commit()
        
        logger.info(f"✅ Created beat assignment with ID: {new_assignment.assignment_id}")
        
        return jsonify({
            'success': True,
            'message': 'Beat assignment created successfully',
            'assignment': new_assignment.to_dict(include_details=True)
        }), 201
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error creating beat assignment: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


@beat_management_bp.route('/beats/<int:assignment_id>', methods=['PUT'])
@jwt_required()
def update_beat_assignment(assignment_id):
    """Update a beat assignment"""
    try:
        data = request.get_json()
        current_user_id = get_jwt_identity()
        
        logger.info(f"📝 Updating beat assignment {assignment_id}: {data}")
        
        # Find assignment
        assignment = TripDriverAssignment.query.get(assignment_id)
        if not assignment:
            return jsonify({'success': False, 'error': 'Assignment not found'}), 404
        
        # Update fields
        updateable_fields = ['vehicle_id', 'status', 'notes']
        for field in updateable_fields:
            if field in data:
                setattr(assignment, field, data[field])
        
        # Handle status-specific timestamp updates
        if 'status' in data:
            if data['status'] == 'accepted':
                assignment.accepted_at = datetime.utcnow()
            elif data['status'] == 'in_progress':
                assignment.started_at = datetime.utcnow()
            elif data['status'] == 'completed':
                assignment.completed_at = datetime.utcnow()
        
        assignment.updated_by = current_user_id
        assignment.updated_at = datetime.utcnow()
        
        db.session.commit()
        
        logger.info(f"✅ Updated beat assignment {assignment_id}")
        
        return jsonify({
            'success': True,
            'message': 'Beat assignment updated successfully',
            'assignment': assignment.to_dict(include_details=True)
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error updating beat assignment: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


@beat_management_bp.route('/beats/<int:assignment_id>', methods=['DELETE'])
@jwt_required()
def delete_beat_assignment(assignment_id):
    """Delete a beat assignment"""
    try:
        current_user_id = get_jwt_identity()
        
        logger.info(f"🗑️ Deleting beat assignment {assignment_id}")
        
        # Find assignment
        assignment = TripDriverAssignment.query.get(assignment_id)
        if not assignment:
            return jsonify({'success': False, 'error': 'Assignment not found'}), 404
        
        # Check if assignment can be deleted (only if not in progress or completed)
        if assignment.status in ['in_progress', 'completed']:
            return jsonify({
                'success': False, 
                'error': 'Cannot delete assignment that is in progress or completed'
            }), 400
        
        db.session.delete(assignment)
        db.session.commit()
        
        logger.info(f"✅ Deleted beat assignment {assignment_id}")
        
        return jsonify({
            'success': True,
            'message': 'Beat assignment deleted successfully'
        }), 200
        
    except Exception as e:
        db.session.rollback()
        logger.error(f"❌ Error deleting beat assignment: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500


# ============================================================================
# HELPER ENDPOINTS
# ============================================================================

@beat_management_bp.route('/available-resources', methods=['GET'])
@jwt_required()
def get_available_resources():
    """Get available users, trips, and vehicles for beat assignment"""
    try:
        assignment_date = request.args.get('assignment_date')
        city = request.args.get('city')
        
        if not assignment_date:
            return jsonify({'success': False, 'error': 'assignment_date is required'}), 400
        
        try:
            date_obj = datetime.strptime(assignment_date, '%Y-%m-%d').date()
        except ValueError:
            return jsonify({'success': False, 'error': 'Invalid date format. Use YYYY-MM-DD'}), 400
        
        # Get assigned resources for the date
        assigned_users = db.session.query(TripDriverAssignment.user_id).filter_by(assignment_date=date_obj).all()
        assigned_trips = db.session.query(TripDriverAssignment.trip_id).filter_by(assignment_date=date_obj).all()
        assigned_vehicles = db.session.query(TripDriverAssignment.vehicle_id).filter_by(assignment_date=date_obj).filter(TripDriverAssignment.vehicle_id.isnot(None)).all()
        
        assigned_user_ids = [user[0] for user in assigned_users]
        assigned_trip_ids = [trip[0] for trip in assigned_trips]
        assigned_vehicle_ids = [vehicle[0] for vehicle in assigned_vehicles]
        
        # Get available users (drivers and salesmen)
        available_users_query = AppUser.query.filter(
            and_(
                AppUser.is_active == True,
                AppUser.role.in_(['driver', 'salesman']),
                ~AppUser.user_id.in_(assigned_user_ids)
            )
        )
        if city:
            available_users_query = available_users_query.filter(AppUser.city == city)
        
        available_users = available_users_query.all()
        
        # Get available trips
        available_trips_query = Trip.query.filter(~Trip.trip_id.in_(assigned_trip_ids))
        if city:
            available_trips_query = available_trips_query.filter(Trip.trip_city == city)
        
        available_trips = available_trips_query.all()
        
        # Get available vehicles
        available_vehicles_query = Vehicle.query.filter(~Vehicle.vehicleiid.in_(assigned_vehicle_ids))
        if city:
            available_vehicles_query = available_vehicles_query.filter(Vehicle.city == city)
        
        available_vehicles = available_vehicles_query.all()
        
        return jsonify({
            'success': True,
            'available_users': [user.to_dict() for user in available_users],
            'available_trips': [trip.to_dict() for trip in available_trips],
            'available_vehicles': [vehicle.to_dict() for vehicle in available_vehicles]
        }), 200
        
    except Exception as e:
        logger.error(f"❌ Error fetching available resources: {str(e)}")
        return jsonify({'success': False, 'error': str(e)}), 500