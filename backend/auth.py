from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import create_access_token, create_refresh_token, jwt_required, get_jwt_identity, get_jwt
from datetime import datetime, UTC
import uuid
import bcrypt

auth_bp = Blueprint('auth', __name__)

# Import models at module level to avoid circular imports
from models import CologicUser, UserSession, db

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