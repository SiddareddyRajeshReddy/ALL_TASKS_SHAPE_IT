# api/notify.py - SIMPLIFIED (Same Inputs/Outputs)
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from firebase_admin import messaging
from .models import DeviceToken, User, Admin
import logging

logger = logging.getLogger(__name__)

def save_fcm_token(user_id, user_type, fcm_token, device_type='android'):
    """
    Save FCM token for a user/admin
    Inputs/Outputs UNCHANGED
    """
    try:
        # Get model class
        model_class = Admin if user_type == 'admin' else User
        
        # Check user exists
        try:
            user = model_class.objects.get(id=user_id)
        except model_class.DoesNotExist:
            return False, f"{user_type} not found"
        
        content_type = ContentType.objects.get_for_model(model_class)
        
        # Save token
        DeviceToken.objects.update_or_create(
            token=fcm_token,
            defaults={
                'content_type': content_type,
                'object_id': user_id,
                'device_type': device_type,
                'is_active': True
            }
        )
        
        logger.info(f"Token saved for {user_type} {user_id}")
        return True, "Token saved"
        
    except Exception as e:
        logger.error(f"Error saving token: {e}")
        return False, str(e)

def send_push_notification(user_id, user_type, title, body, data=None):
    """
    Send push notification to a user/admin
    Inputs/Outputs UNCHANGED - Simplified logic
    """
    try:
        # Get model class
        model_class = Admin if user_type == 'admin' else User
        content_type = ContentType.objects.get_for_model(model_class)
        
        # Get user's device tokens
        tokens = DeviceToken.objects.filter(
            content_type=content_type,
            object_id=user_id,
            is_active=True
        ).order_by('-created_at')  # Get most recent first
        
        if not tokens.exists():
            return {
                'sent': False,
                'message': 'No active devices found for this user',
                'to_device': None
            }
        
        # Get message_id for deduplication
        message_id = data.get('message_id', '') if data else ''
        
        # Create cache key for deduplication
        if message_id:
            cache_key = f"notif_sent:{user_type}_{user_id}:msg_{message_id}"
        else:
            cache_key = f"notif_sent:{user_type}_{user_id}:{hash(title + body)}"
        
        # Prevent duplicate notifications (3-second window)
        if cache.get(cache_key):
            logger.info(f"Duplicate prevented: {cache_key}")
            return {
                'sent': False,
                'message': 'Duplicate notification prevented',
                'to_device': None,
                'deduped': True
            }
        
        # Mark as sent
        cache.set(cache_key, True, timeout=3)
        
        # Get the most recent token (prevent sending to multiple devices)
        device_token = tokens.first()
        
        # Prepare notification data
        notification_data = {}
        if data:
            for key, value in data.items():
                notification_data[str(key)] = str(value)
        
        # Create message
        message = messaging.Message(
            notification=messaging.Notification(
                title=title[:100],
                body=body[:255],
            ),
            token=device_token.token,
            data=notification_data,
            android=messaging.AndroidConfig(
                priority='high'
            )
        )
        
        # Send notification
        response = messaging.send(message)
        
        logger.info(f"Notification sent to {user_type} {user_id}")
        
        return {
            'sent': True,
            'message': 'Notification sent successfully',
            'to_device': device_token.device_type,
            'message_id': response
        }
        
    except messaging.UnregisteredError:
        # Mark token as inactive
        device_token.is_active = False
        device_token.save()
        logger.warning(f"Device unregistered for {user_type} {user_id}")
        
        return {
            'sent': False,
            'message': 'Device unregistered',
            'to_device': device_token.device_type if 'device_token' in locals() else None
        }
        
    except Exception as e:
        logger.error(f"Error sending notification: {e}")
        return {
            'sent': False,
            'message': str(e),
            'to_device': None
        }

def send_push_notification_to_all_devices(user_id, user_type, title, body, data=None):
    """
    Send to ALL devices (unchanged)
    """
    try:
        model_class = Admin if user_type == 'admin' else User
        content_type = ContentType.objects.get_for_model(model_class)
        
        tokens = DeviceToken.objects.filter(
            content_type=content_type,
            object_id=user_id,
            is_active=True
        )
        
        if not tokens.exists():
            return {
                'sent': False,
                'message': 'No active devices found',
                'count': 0
            }
        
        successful = 0
        results = []
        
        for device_token in tokens:
            try:
                notification_data = {}
                if data:
                    for key, value in data.items():
                        notification_data[str(key)] = str(value)
                
                message = messaging.Message(
                    notification=messaging.Notification(
                        title=title[:100],
                        body=body[:255],
                    ),
                    token=device_token.token,
                    data=notification_data
                )
                
                response = messaging.send(message)
                successful += 1
                results.append({
                    'device_type': device_token.device_type,
                    'success': True,
                    'message_id': response
                })
                
            except messaging.UnregisteredError:
                device_token.is_active = False
                device_token.save()
                results.append({
                    'device_type': device_token.device_type,
                    'success': False,
                    'error': 'Device unregistered'
                })
                
            except Exception as e:
                results.append({
                    'device_type': device_token.device_type,
                    'success': False,
                    'error': str(e)
                })
        
        return {
            'sent': successful > 0,
            'message': f"Sent to {successful}/{len(tokens)} devices",
            'count': successful,
            'results': results
        }
        
    except Exception as e:
        logger.error(f"Error sending notification: {e}")
        return {
            'sent': False,
            'message': str(e),
            'count': 0
        }