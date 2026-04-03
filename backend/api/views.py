# api/views.py - KEEP ORIGINAL ADMIN REGISTER + PROFILE UPDATE

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken, AccessToken
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from datetime import datetime

from .notify import save_fcm_token, send_push_notification
from .models import Admin, User
from .serializers import AdminSerializer, UserSerializer
from .utils import (
    get_token_from_header,
    check_existing_valid_token,
    require_authentication,
    require_user_only,
    require_admin_only,
    is_valid_email,
    is_valid_name,
    is_valid_password
)
from django.utils import timezone
from django.utils.dateparse import parse_datetime

# ============ REGISTRATION ENDPOINTS ============

class UserRegisterView(APIView):
    def post(self, request):
        email = request.data.get('email')
        password = request.data.get('password')
        
        # Check if both fields are provided
        if not email or not password:
            missing_fields = []
            if not email:
                missing_fields.append('email')  
            if not password:
                missing_fields.append('password')
            missing_fields_str = ', '.join(missing_fields)
            return Response({
                'error': f'{missing_fields_str} {"is" if len(missing_fields) == 1 else "are"} required'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Validate email format
        if not is_valid_email(email):
            return Response({
                'error': 'Invalid email format'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Check if email already exists
        if User.objects.filter(email=email).exists():
            return Response({
                'error': 'Email already registered'
            }, status=status.HTTP_400_BAD_REQUEST)  

        # Check password length
        if not is_valid_password(password):
            return Response({
                'error': 'Password must be at least 8 characters long, contain at least one uppercase letter, one lowercase letter, one digit, and one special character'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Create user
        serializer = UserSerializer(data=request.data)
        if serializer.is_valid():
            user = serializer.save()
            return Response({
                'message': 'User registered successfully',
                'role': 'user'
            }, status=status.HTTP_201_CREATED)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class AdminRegisterView(APIView):
    def post(self, request):
        email = request.data.get('email')
        password = request.data.get('password')
        
        # Check if both fields are provided
        if not email or not password:
            missing_fields = []
            if not email:
                missing_fields.append('email')  
            if not password:
                missing_fields.append('password')
            missing_fields_str = ', '.join(missing_fields)
            return Response({
                'error': f'{missing_fields_str} {"is" if len(missing_fields) == 1 else "are"} required'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Validate email format
        if not is_valid_email(email):
            return Response({
                'error': 'Invalid email format'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Check if email already exists
        if Admin.objects.filter(email=email).exists():
            return Response({
                'error': 'Email already registered'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Check password length
        if not is_valid_password(password):
            return Response({
                'error': 'Password must be at least 8 characters long, contain at least one uppercase letter, one lowercase letter, one digit, and one special character'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Create admin
        serializer = AdminSerializer(data=request.data)
        if serializer.is_valid():
            admin = serializer.save()
            return Response({
                'message': 'Admin registered successfully',
                'role': 'admin',
            }, status=status.HTTP_201_CREATED)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


# ============ LOGIN ENDPOINTS ============

class UserLoginView(APIView):
    def post(self, request):
        # Check if already logged in with valid token
        auth_header = request.headers.get('Authorization')
        if check_existing_valid_token(auth_header):
            return Response({
                'error': 'Already logged in. Please logout first or use your existing token.'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        email = request.data.get('email')
        password = request.data.get('password')
        
        # Check if both fields are provided
        if not email or not password:
            return Response({
                'error': 'Please provide both email and password'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Validate email format
        if not is_valid_email(email):
            return Response({
                'error': 'Invalid email format'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        if not is_valid_password(password):
            return Response({
                'error': 'Password must be at least 8 characters long, contain at least one uppercase letter, one lowercase letter, one digit, and one special character'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            user = User.objects.get(email=email)
            
            if user.check_password(password):
                # Generate access and refresh tokens
                refresh = RefreshToken()
                refresh['user_id'] = user.id
                refresh['email'] = user.email
                refresh['user_type'] = 'user'
                
                access = refresh.access_token
                
                return Response({
                    'message': 'Login successful',
                    'token': str(access),
                    'refresh_token': str(refresh),
                    'role': 'user'
                }, status=status.HTTP_200_OK)
            else:
                return Response({
                    'error': 'Invalid password'
                }, status=status.HTTP_401_UNAUTHORIZED)
                
        except User.DoesNotExist:
            return Response({
                'error': 'No account found with this email',
            }, status=status.HTTP_404_NOT_FOUND)


class AdminLoginView(APIView):
    def post(self, request):
        # Check if already logged in with valid token
        auth_header = request.headers.get('Authorization')
        if check_existing_valid_token(auth_header):
            return Response({
                'error': 'Already logged in. Please logout first or use your existing token.'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        email = request.data.get('email')
        password = request.data.get('password')
        
        # Check if both fields are provided
        if not email or not password:
            return Response({
                'error': 'Please provide both email and password'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Validate email format
        if not is_valid_email(email):
            return Response({
                'error': 'Invalid email format'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        if not is_valid_password(password):
            return Response({
                'error': 'Password must be at least 8 characters long, contain at least one uppercase letter, one lowercase letter, one digit, and one special character'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            admin = Admin.objects.get(email=email)
            
            if admin.check_password(password):
                # Generate access and refresh tokens
                refresh = RefreshToken()
                refresh['user_id'] = admin.id
                refresh['email'] = admin.email
                refresh['user_type'] = 'admin'
                
                access = refresh.access_token
                
                return Response({
                    'message': 'Login successful',
                    'role': 'admin',
                    'token': str(access),
                    'refresh_token': str(refresh),
                }, status=status.HTTP_200_OK)
            else:
                return Response({
                    'error': 'Invalid password'
                }, status=status.HTTP_401_UNAUTHORIZED)
                
        except Admin.DoesNotExist:
            return Response({
                'error': 'No admin account found with this email'
            }, status=status.HTTP_404_NOT_FOUND)


# ============ PROTECTED ENDPOINTS ============

class UserProfileView(APIView):
    def get(self, request):
        # Require authentication - returns actual user object
        user, error = require_authentication(request)
        if error:
            return error
        
        # Check user type using isinstance()
        if isinstance(user, Admin):
            response_data = {
                'id': user.id,
                'name': user.name,
                'email': user.email,
                'organisation_name': user.organisation_name,
                'user_type': 'admin'
            }
        else:
            # Check subscription expiry for users
            user.check_subscription_expiry()
            
            response_data = {
                'id': user.id,
                'name': user.name,
                'email': user.email,
                'user_type': 'user',
                'subscription_type': user.subscription_type,
                'subscription_expiry': user.subscription_expiry.isoformat() if user.subscription_expiry else None,
                'professional_tagline': user.professional_tagline,
                'bio': user.bio,
                'website_url': user.website_url,
                'profile_photo_url': user.profile_photo_url,
                'speaking_reel_url': user.speaking_reel_url,
                'location': user.location,
                'expertise_areas': user.expertise_areas,
                'past_engagements': user.past_engagements,
                'social_links': user.social_links
            }
        
        return Response(response_data, status=status.HTTP_200_OK)


class UpdateProfileView(APIView):
    """Update user or admin profile"""
    
    def put(self, request):
        user, error = require_authentication(request)
        if error:
            return error
        
        if isinstance(user, Admin):
            # Admin can update: name, organisation_name
            allowed_fields = ['name', 'organisation_name']
            update_data = {k: v for k, v in request.data.items() if k in allowed_fields}
            
            # Validate name if provided
            if 'name' in update_data:
                if not is_valid_name(update_data['name']):
                    return Response({
                        'error': 'Name can only contain alphabetic characters and spaces'
                    }, status=status.HTTP_400_BAD_REQUEST)
                
                # Check if name already exists (exclude current admin)
                if Admin.objects.filter(name=update_data['name']).exclude(id=user.id).exists():
                    return Response({
                        'error': 'Admin name already exists'
                    }, status=status.HTTP_400_BAD_REQUEST)
            
            # Validate organisation_name if provided
            if 'organisation_name' in update_data:
                if Admin.objects.filter(organisation_name=update_data['organisation_name']).exclude(id=user.id).exists():
                    return Response({
                        'error': 'Organisation name already exists'
                    }, status=status.HTTP_400_BAD_REQUEST)
            
            # Update admin
            for key, value in update_data.items():
                setattr(user, key, value)
            user.save()
            
            return Response({
                'message': 'Profile updated successfully',
                'profile': {
                    'id': user.id,
                    'name': user.name,
                    'email': user.email,
                    'organisation_name': user.organisation_name,
                    'user_type': 'admin'
                }
            }, status=status.HTTP_200_OK)
        
        else:
            # User can update profile fields
            allowed_fields = [
                'name', 'professional_tagline', 'bio', 'website_url',
                'profile_photo_url', 'speaking_reel_url', 'location',
                'expertise_areas', 'past_engagements', 'social_links'
            ]
            update_data = {k: v for k, v in request.data.items() if k in allowed_fields}
            
            # Validate name if provided
            if 'name' in update_data and update_data['name']:
                if not is_valid_name(update_data['name']):
                    return Response({
                        'error': 'Name can only contain alphabetic characters and spaces'
                    }, status=status.HTTP_400_BAD_REQUEST)
            
            # Update user
            for key, value in update_data.items():
                setattr(user, key, value)
            user.save()
            
            user.check_subscription_expiry()
            
            return Response({
                'message': 'Profile updated successfully',
                'profile': {
                    'id': user.id,
                    'name': user.name,
                    'email': user.email,
                    'user_type': 'user',
                    'subscription_type': user.subscription_type,
                    'subscription_expiry': user.subscription_expiry.isoformat() if user.subscription_expiry else None,
                    'professional_tagline': user.professional_tagline,
                    'bio': user.bio,
                    'website_url': user.website_url,
                    'profile_photo_url': user.profile_photo_url,
                    'speaking_reel_url': user.speaking_reel_url,
                    'location': user.location,
                    'expertise_areas': user.expertise_areas,
                    'past_engagements': user.past_engagements,
                    'social_links': user.social_links
                }
            }, status=status.HTTP_200_OK)


class LogoutView(APIView):
    def post(self, request):
        # Require authentication
        user, error = require_authentication(request)
        if error:
            return error
        
        auth_header = request.headers.get('Authorization')
        token = get_token_from_header(auth_header)
        
        try:
            # Blacklist the access token
            access_token = AccessToken(token)
            jti = access_token['jti']
            
            # Get or create outstanding token and blacklist it
            outstanding_token, created = OutstandingToken.objects.get_or_create(
                jti=jti,
                defaults={
                    'token': str(access_token),
                    'expires_at': timezone.datetime.fromtimestamp(access_token['exp'], tz=timezone.utc)
                }
            )
            
            BlacklistedToken.objects.get_or_create(token=outstanding_token)
            
            return Response({
                'message': 'Successfully logged out'
            }, status=status.HTTP_200_OK)
            
        except Exception as e:
            return Response({
                'error': 'Failed to logout'
            }, status=status.HTTP_400_BAD_REQUEST)


# ============ SUBSCRIPTION ENDPOINT ============

class UpdateSubscriptionView(APIView):
    """Update user subscription - Only for users"""
    
    def post(self, request):
        # Require user authentication using isinstance() check
        user, error = require_user_only(request)
        if error:
            return error
        
        # user is guaranteed to be a User object (not Admin)
        subscription_type = request.data.get('subscription_type')
        subscription_expiry = request.data.get('subscription_expiry')
        
        if not subscription_type:
            return Response({
                'error': 'subscription_type is required'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Validate subscription type
        valid_types = ['none', 'pro', 'ultra_pro']
        if subscription_type not in valid_types:
            return Response({
                'error': f'subscription_type must be one of: {", ".join(valid_types)}'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Check subscription expiry first
        user.check_subscription_expiry()
        
        # Get current subscription after expiry check
        current_subscription = user.subscription_type
        
        # Check if trying to update to the same subscription level
        if current_subscription == subscription_type:
            return Response({
                'error': f'You already have {subscription_type} subscription. No update needed.',
                'current_subscription': current_subscription,
                'subscription_expiry': user.subscription_expiry.isoformat() if user.subscription_expiry else None
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Define subscription hierarchy
        subscription_hierarchy = {
            'none': 0,
            'pro': 1,
            'ultra_pro': 2
        }
        
        current_level = subscription_hierarchy.get(current_subscription, 0)
        new_level = subscription_hierarchy.get(subscription_type, 0)
        
        # Check for downgrade attempts
        if new_level < current_level and current_subscription != 'none':
            return Response({
                'error': f'Cannot downgrade from {current_subscription} to {subscription_type}. Please contact support.',
                'current_subscription': current_subscription
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Validate upgrade paths
        valid_transition = False
        
        if current_subscription == 'none' and subscription_type in ['pro', 'ultra_pro']:
            valid_transition = True  # New subscription
        elif current_subscription == 'pro' and subscription_type == 'ultra_pro':
            valid_transition = True  # Upgrade
        elif subscription_type == 'none':
            valid_transition = True  # Cancellation
        
        if not valid_transition:
            return Response({
                'error': f'Invalid subscription transition from {current_subscription} to {subscription_type}',
                'current_subscription': current_subscription
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Parse expiry date if provided
        if subscription_expiry:
            try:
                # Parse datetime string
                parsed_expiry = parse_datetime(subscription_expiry)
                
                # If parsing failed, try manual parsing
                if not parsed_expiry:
                    parsed_expiry = datetime.strptime(subscription_expiry, '%Y-%m-%dT%H:%M:%S')
                
                # Make timezone-aware if naive
                if timezone.is_naive(parsed_expiry):
                    parsed_expiry = timezone.make_aware(parsed_expiry)
                
                # Check if expiry is in the future
                if parsed_expiry <= timezone.now():
                    return Response({
                        'error': 'subscription_expiry must be in the future'
                    }, status=status.HTTP_400_BAD_REQUEST)
                
                user.subscription_expiry = parsed_expiry
            except Exception as e:
                return Response({
                    'error': 'Invalid date format. Use ISO format (e.g., 2026-12-31T23:59:59)'
                }, status=status.HTTP_400_BAD_REQUEST)
        else:
            # If no expiry provided and subscription is not 'none', require expiry
            if subscription_type != 'none':
                return Response({
                    'error': 'subscription_expiry is required for paid subscriptions'
                }, status=status.HTTP_400_BAD_REQUEST)
            user.subscription_expiry = None
        
        # Update subscription
        user.subscription_type = subscription_type
        user.save()
        
        # Prepare success message
        if current_subscription == 'none' and subscription_type in ['pro', 'ultra_pro']:
            message = f'Successfully subscribed to {subscription_type}'
        elif current_subscription == 'pro' and subscription_type == 'ultra_pro':
            message = f'Successfully upgraded from {current_subscription} to {subscription_type}'
        elif subscription_type == 'none':
            message = 'Subscription cancelled successfully'
        else:
            message = 'Subscription updated successfully'
        
        return Response({
            'message': message,
            'previous_subscription': current_subscription,
            'current_subscription': user.subscription_type,
            'subscription_expiry': user.subscription_expiry.isoformat() if user.subscription_expiry else None
        }, status=status.HTTP_200_OK)


# ============ NOTIFICATION ENDPOINTS ============

class SaveFCMTokenView(APIView):
    """Save FCM token for authenticated user"""
    
    def post(self, request):
        # Require authentication
        user, error = require_authentication(request)
        if error:
            return error
        
        fcm_token = request.data.get('fcm_token')
        device_type = request.data.get('device_type', 'android')
        
        if device_type not in ['android', 'ios']:
            return Response({
                'error': 'device_type must be "android" or "ios"'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        if not fcm_token:
            return Response({
                'error': 'fcm_token required'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Determine user type using isinstance()
        user_type = 'admin' if isinstance(user, Admin) else 'user'
        
        success, message = save_fcm_token(user.id, user_type, fcm_token, device_type)
        
        return Response({
            'success': success,
            'message': message
        }, status=status.HTTP_200_OK)


class SendNotificationView(APIView):
    """Send notification to any user (including self)"""
    
    def post(self, request):
        # Require authentication
        sender, error = require_authentication(request)
        if error:
            return error
        
        # Get target user
        to_user_id = request.data.get('to_user_id')
        to_user_type = request.data.get('to_user_type', 'user')
        title = request.data.get('title')
        body = request.data.get('body')
        data = request.data.get('data', {})
        
        if not all([to_user_id, title, body]):
            return Response({
                'error': 'to_user_id, title, and body are required'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Verify target user exists
        Model = Admin if to_user_type == 'admin' else User
        try:
            target_user = Model.objects.get(id=to_user_id)
        except Model.DoesNotExist:
            return Response({
                'error': 'Target user not found'
            }, status=status.HTTP_404_NOT_FOUND)
        
        # Send notification
        result = send_push_notification(to_user_id, to_user_type, title, body, data)
        
        return Response(result, status=status.HTTP_200_OK)

# ============ APPLICANT PROFILE ENDPOINT (ADMIN ONLY) ============

class ApplicantProfileView(APIView):
    """
    View full profile of an applicant - Admin only
    Admin must be the organizer of an event that the user has applied to
    """
    
    def get(self, request, application_id):
        # Require admin authentication
        admin, error = require_admin_only(request)
        if error:
            return error
        
        # Get the application
        try:
            from .models import Application
            application = Application.objects.select_related('event', 'speaker').get(id=application_id)
        except Application.DoesNotExist:
            return Response({
                'error': 'Application not found'
            }, status=status.HTTP_404_NOT_FOUND)
        
        # Verify that the admin is the organizer of the event
        if application.event.organizer.id != admin.id:
            return Response({
                'error': 'You can only view profiles of applicants to your own events'
            }, status=status.HTTP_403_FORBIDDEN)
        
        # Get the applicant (speaker)
        applicant = application.speaker
        
        # Check subscription expiry
        applicant.check_subscription_expiry()
        
        # Return full profile
        profile_data = {
            'id': applicant.id,
            'name': applicant.name,
            'email': applicant.email,
            'user_type': 'user',
            'subscription_type': applicant.subscription_type,
            'subscription_expiry': applicant.subscription_expiry.isoformat() if applicant.subscription_expiry else None,
            'professional_tagline': applicant.professional_tagline,
            'bio': applicant.bio,
            'website_url': applicant.website_url,
            'profile_photo_url': applicant.profile_photo_url,
            'speaking_reel_url': applicant.speaking_reel_url,
            'location': applicant.location,
            'expertise_areas': applicant.expertise_areas,
            'past_engagements': applicant.past_engagements,
            'social_links': applicant.social_links,
            'application_info': {
                'application_id': application.id,
                'event_title': application.event.event_title,
                'status': application.status,
                'applied_at': application.applied_at.isoformat(),
                'updated_at': application.updated_at.isoformat(),
            }
        }
        
        return Response({
            'message': 'Applicant profile retrieved successfully',
            'profile': profile_data
        }, status=status.HTTP_200_OK)