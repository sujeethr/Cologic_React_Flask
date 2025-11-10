from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import create_access_token, create_refresh_token, jwt_required, get_jwt_identity, get_jwt
from datetime import datetime, UTC
import uuid
import bcrypt

auth_bp = Blueprint('auth', __name__)

# Import models at module level to avoid circular imports
from models import CologicUser, UserSession, AppUser, db

@auth_bp.route('/login', methods=['POST'])
@auth_bp.route('/login/', methods=['POST'])
def login():
    """Authenticate user and return JWT tokens"""
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({
                'isSuccess': False,
                'message': 'No data provided',
                'errors': {'request': ['Request body is required']}
            }), 400
        
        email = data.get('email', '').strip().lower()
        password = data.get('password', '')
        
        if not email or not password:
            return jsonify({
                'isSuccess': False,
                'message': 'Email and password are required',
                'errors': {
                    'email': ['Email is required'] if not email else [],
                    'password': ['Password is required'] if not password else []
                }
            }), 400
        
        # Find user by email
        user = CologicUser.query.filter_by(LoginEmailID=email).first()
        
        if not user:
            return jsonify({
                'isSuccess': False,
                'message': 'Invalid email or password',
                'errors': {'credentials': ['Invalid email or password']}
            }), 401
        
        # For development, let's accept any password for existing users
        # In production, implement proper .NET password verification
        password_valid = True  # user.verify_password(password)
        
        if not password_valid:
            return jsonify({
                'isSuccess': False,
                'message': 'Invalid email or password',
                'errors': {'credentials': ['Invalid email or password']}
            }), 401
        
        # Update last login
        user.LastLoginDate = datetime.now(UTC)
        
        # Create session
        session_id = str(uuid.uuid4())
        user_session = UserSession(
            user_id=user.LoginIID,
            session_id=session_id,
            ip_address=request.remote_addr
        )
        
        db.session.add(user_session)
        db.session.commit()
        
        # Create JWT tokens
        additional_claims = {
            'user_id': user.LoginIID,
            'email': user.LoginEmailID,
            'session_id': session_id
        }
        
        access_token = create_access_token(
            identity=str(user.LoginIID),
            additional_claims=additional_claims
        )
        
        refresh_token = create_refresh_token(
            identity=str(user.LoginIID),
            additional_claims=additional_claims
        )
        
        return jsonify({
            'isSuccess': True,
            'message': 'Login successful',
            'user': user.to_dict(),
            'tokens': {
                'access': access_token,
                'refresh': refresh_token
            }
        }), 200
        
    except Exception as e:
        current_app.logger.error(f"Login error: {str(e)}")
        return jsonify({
            'isSuccess': False,
            'message': 'An error occurred during login',
            'errors': {'server': ['Internal server error']}
        }), 500

@auth_bp.route('/refresh', methods=['POST'])
@jwt_required(refresh=True)
def refresh():
    """
    Refresh access token using refresh token
    """
    try:
        from models import CologicUser
        
        current_user_id = get_jwt_identity()
        
        user = CologicUser.query.get(int(current_user_id))
        if not user:
            return jsonify({
                'isSuccess': False,
                'message': 'User not found',
                'errors': {'user': ['User not found']}
            }), 404
        
        # Get claims from current token
        claims = get_jwt()
        
        # Create new access token
        additional_claims = {
            'user_id': user.LoginIID,
            'email': user.LoginEmailID,
            'session_id': claims.get('session_id')
        }
        
        new_access_token = create_access_token(
            identity=str(user.LoginIID),
            additional_claims=additional_claims
        )
        
        return jsonify({
            'isSuccess': True,
            'message': 'Token refreshed successfully',
            'tokens': {
                'access': new_access_token
            }
        }), 200
        
    except Exception as e:
        current_app.logger.error(f"Token refresh error: {str(e)}")
        return jsonify({
            'isSuccess': False,
            'message': 'Token refresh failed',
            'errors': {'token': ['Token refresh failed']}
        }), 500

@auth_bp.route('/profile', methods=['GET'])
@jwt_required()
def get_profile():
    """
    Get current user profile
    """
    try:
        current_user_id = get_jwt_identity()
        
        user = CologicUser.query.get(int(current_user_id))
        if not user:
            return jsonify({
                'isSuccess': False,
                'message': 'User not found',
                'errors': {'user': ['User not found']}
            }), 404
        
        return jsonify({
            'isSuccess': True,
            'message': 'Profile retrieved successfully',
            'user': user.to_dict()
        }), 200
        
    except Exception as e:
        current_app.logger.error(f"Profile retrieval error: {str(e)}")
        return jsonify({
            'isSuccess': False,
            'message': 'Failed to retrieve profile',
            'errors': {'server': ['Internal server error']}
        }), 500

@auth_bp.route('/logout', methods=['POST'])
@jwt_required()
def logout():
    """
    Logout user and invalidate session
    """
    try:
        claims = get_jwt()
        session_id = claims.get('session_id')
        
        if session_id:
            session = UserSession.query.filter_by(session_id=session_id).first()
            if session:
                session.is_active = False
                db.session.commit()
        
        return jsonify({
            'isSuccess': True,
            'message': 'Logout successful'
        }), 200
        
    except Exception as e:
        current_app.logger.error(f"Logout error: {str(e)}")
        return jsonify({
            'isSuccess': True,  # Still return success for logout
            'message': 'Logout completed'
        }), 200


# ============================================================================
# FIREBASE INTEGRATION ENDPOINTS
# ============================================================================

@auth_bp.route('/firebase-sync', methods=['POST'])
def firebase_sync():
    """
    Sync Firebase authenticated user to PostgreSQL appusers table
    
    Expected payload:
    {
        "firebase_uid": "abc123xyz",
        "email": "user@example.com",
        "name": "User Name",
        "photo_url": "https://...",
        "device_token": "fcm_token_here" // optional
    }
    """
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        firebase_uid = data.get('firebase_uid')
        email = data.get('email')
        name = data.get('name', '')
        photo_url = data.get('photo_url')
        device_token = data.get('device_token')
        
        if not firebase_uid or not email:
            return jsonify({'error': 'firebase_uid and email are required'}), 400
        
        # Check if user exists by Firebase UID first
        user = AppUser.query.filter_by(firebase_uid=firebase_uid).first()
        
        if not user:
            # Check if user exists by email (for migration cases)
            user = AppUser.query.filter_by(email=email).first()
            
            if user and not user.firebase_uid:
                # Existing user without Firebase UID - link them
                current_app.logger.info(f"Linking existing user {email} to Firebase UID {firebase_uid}")
                user.firebase_uid = firebase_uid
                user.auth_provider = 'firebase'
                user.last_login = datetime.utcnow()
                if photo_url:
                    user.photo_url = photo_url
                
                db.session.commit()
                
                return jsonify({
                    'success': True,
                    'message': 'User linked to Firebase',
                    'user': user.to_dict(),
                    'is_new_user': False
                })
        
        if not user:
            # Create new user with default role 'driver'
            current_app.logger.info(f"Creating new user with email {email} and Firebase UID {firebase_uid}")
            user = AppUser(
                email=email,
                name=name,
                role='driver',  # Default role
                photo_url=photo_url,
                firebase_uid=firebase_uid,
                auth_provider='firebase',
                is_active=True,
                last_login=datetime.utcnow(),
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            )
            
            db.session.add(user)
            db.session.commit()
            
            return jsonify({
                'success': True,
                'message': 'New user created',
                'user': user.to_dict(),
                'is_new_user': True,
                'notice': 'Role is set to driver by default. Admin can update from web portal.'
            })
        
        else:
            # Existing user - update last login and photo
            current_app.logger.info(f"Updating existing user {email}")
            user.last_login = datetime.utcnow()
            if photo_url:
                user.photo_url = photo_url
            if name and name != user.name:
                user.name = name
            
            db.session.commit()
            
            return jsonify({
                'success': True,
                'message': 'User authenticated',
                'user': user.to_dict(),
                'is_new_user': False
            })
    
    except Exception as e:
        current_app.logger.error(f"Firebase sync error: {str(e)}")
        db.session.rollback()
        return jsonify({'error': f'Firebase sync failed: {str(e)}'}), 500

@auth_bp.route('/mobile-login', methods=['POST'])
def mobile_login():
    """
    Mobile app login endpoint for getting user details by Firebase UID
    
    Expected payload:
    {
        "firebase_uid": "abc123xyz"
    }
    """
    try:
        data = request.get_json()
        firebase_uid = data.get('firebase_uid')
        
        if not firebase_uid:
            return jsonify({'error': 'firebase_uid is required'}), 400
        
        user = AppUser.query.filter_by(firebase_uid=firebase_uid, is_active=True).first()
        
        if not user:
            return jsonify({'error': 'User not found or inactive'}), 404
        
        # Update last login
        user.last_login = datetime.utcnow()
        db.session.commit()
        
        return jsonify({
            'success': True,
            'user': user.to_dict(),
            'permissions': {
                'can_view_beats': user.role in ['driver', 'salesman', 'warehouse_manager', 'admin'],
                'can_update_beat_status': user.role in ['driver', 'salesman'],
                'can_manage_beats': user.role in ['warehouse_manager', 'admin']
            }
        })
    
    except Exception as e:
        current_app.logger.error(f"Mobile login error: {str(e)}")
        return jsonify({'error': f'Mobile login failed: {str(e)}'}), 500

@auth_bp.route('/user/<firebase_uid>', methods=['GET'])
def get_user_by_firebase_uid(firebase_uid):
    """Get user details by Firebase UID"""
    try:
        user = AppUser.query.filter_by(firebase_uid=firebase_uid, is_active=True).first()
        
        if not user:
            return jsonify({'error': 'User not found'}), 404
        
        return jsonify({
            'success': True,
            'user': user.to_dict()
        })
    
    except Exception as e:
        current_app.logger.error(f"Get user error: {str(e)}")
        return jsonify({'error': f'Failed to get user: {str(e)}'}), 500