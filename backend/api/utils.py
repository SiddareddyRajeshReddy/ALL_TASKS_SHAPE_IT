# api/utils.py - Authentication Utilities with isinstance() Approach

from rest_framework.response import Response
from rest_framework import status
from rest_framework_simplejwt.tokens import AccessToken
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from .models import Admin, User
import re


def get_token_from_header(auth_header):
    """Extract token from Authorization header"""
    if not auth_header or not auth_header.startswith('Bearer '):
        return None
    return auth_header.split(' ')[1]


def validate_and_get_user(token):
    """
    Validate JWT token and return user object
    Returns: (user_object, error_response)
    """
    if not token:
        return None, Response({
            'error': 'No token provided'
        }, status=status.HTTP_401_UNAUTHORIZED)
    
    try:
        access_token = AccessToken(token)
        jti = access_token['jti']
        
        # Check if token is blacklisted
        if BlacklistedToken.objects.filter(token__jti=jti).exists():
            return None, Response({
                'error': 'Token has been logged out'
            }, status=status.HTTP_401_UNAUTHORIZED)
        
        user_id = access_token['user_id']
        user_type = access_token['user_type']
        
        # Get the actual user object
        if user_type == 'admin':
            try:
                user = Admin.objects.get(id=user_id)
            except Admin.DoesNotExist:
                return None, Response({
                    'error': 'Admin not found'
                }, status=status.HTTP_404_NOT_FOUND)
        else:
            try:
                user = User.objects.get(id=user_id)
            except User.DoesNotExist:
                return None, Response({
                    'error': 'User not found'
                }, status=status.HTTP_404_NOT_FOUND)
        
        return user, None
        
    except Exception as e:
        return None, Response({
            'error': 'Invalid or expired token'
        }, status=status.HTTP_401_UNAUTHORIZED)


def check_existing_valid_token(auth_header):
    """
    Check if a valid bearer token already exists
    Returns: True if valid token exists, False otherwise
    """
    token = get_token_from_header(auth_header)
    if not token:
        return False
    
    try:
        access_token = AccessToken(token)
        jti = access_token['jti']
        
        # Check if token is blacklisted
        if BlacklistedToken.objects.filter(token__jti=jti).exists():
            return False
        
        return True  # Valid token exists
    except:
        return False


def require_authentication(request):
    """
    Check if request has valid authentication and return user object
    Returns: (user_object, error_response)
    Usage:
        user, error = require_authentication(request)
        if error:
            return error
    """
    auth_header = request.headers.get('Authorization')
    token = get_token_from_header(auth_header)
    return validate_and_get_user(token)


def require_user_only(request):
    """
    Check if authenticated user is a User (not Admin) using isinstance()
    Returns: (user_object, error_response)
    Usage:
        user, error = require_user_only(request)
        if error:
            return error
    """
    user, error = require_authentication(request)
    if error:
        return None, error
    
    # isinstance() check - Type-safe approach
    if not isinstance(user, User):
        return None, Response({
            'error': 'This endpoint is only available for users, not admins'
        }, status=status.HTTP_403_FORBIDDEN)
    
    return user, None


def require_admin_only(request):
    """
    Check if authenticated user is an Admin (not User) using isinstance()
    Returns: (admin_object, error_response)
    Usage:
        admin, error = require_admin_only(request)
        if error:
            return error
    """
    user, error = require_authentication(request)
    if error:
        return None, error
    
    # isinstance() check - Type-safe approach
    if not isinstance(user, Admin):
        return None, Response({
            'error': 'This endpoint is only available for admins'
        }, status=status.HTTP_403_FORBIDDEN)
    
    return user, None

# Email validation function
def is_valid_email(email):
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None

def is_valid_name(name):
    pattern = r'^[a-zA-Z\s]+$'
    return re.match(pattern, name) is not None

def is_valid_password(password):
    # Password must be at least 8 characters, contain at least one uppercase letter,
    # one lowercase letter, one digit, and one special character
    pattern = r'^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[@$!%*?&])[A-Za-z\d@$!%*?&]{8,}$'
    return re.match(pattern, password) is not None