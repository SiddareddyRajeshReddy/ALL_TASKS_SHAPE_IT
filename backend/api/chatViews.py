# api/chatViews.py - DIRECT CHAT BETWEEN ANY USERS

from django.http import JsonResponse
from .models import User, Admin, Conversation, Message
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.contrib.contenttypes.models import ContentType
from rest_framework_simplejwt.tokens import AccessToken
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from django.db.models import Q
from django.utils import timezone
from datetime import timedelta
import json

# ============ HELPERS ============

def get_token_from_request(request):
    auth_header = request.headers.get('Authorization')
    if not auth_header or not auth_header.startswith('Bearer '):
        return None
    return auth_header.split(' ')[1]


def validate_token(token):
    if not token:
        return None, None
    try:
        access_token = AccessToken(token)
        jti = access_token['jti']
        
        if BlacklistedToken.objects.filter(token__jti=jti).exists():
            return None, None
            
        return access_token['user_id'], access_token['user_type']
    except Exception:
        return None, None


def require_auth(view_func):
    def wrapper(request, *args, **kwargs):
        token = get_token_from_request(request)
        if not token:
            return JsonResponse({'error': 'Authentication required'}, status=401)
        
        user_id, user_type = validate_token(token)
        if not user_id:
            return JsonResponse({'error': 'Invalid or expired token'}, status=401)
        
        request.auth_user_id = user_id
        request.auth_user_type = user_type
        return view_func(request, *args, **kwargs)
    return wrapper


def is_user_online(last_seen):
    """Check if user was active in last 2 minutes"""
    if not last_seen:
        return False
    
    # Ensure last_seen is timezone-aware
    if timezone.is_naive(last_seen):
        last_seen = timezone.make_aware(last_seen)
    
    return timezone.now() - last_seen < timedelta(minutes=2)


# ============ CHAT ENDPOINTS ============

@csrf_exempt
@require_http_methods(["POST"])
@require_auth
def start_conversation(request):
    """Start a conversation with another user/admin"""
    try:
        data = json.loads(request.body)
        to_type = data.get('to_type')  # 'user' or 'admin'
        to_id = data.get('to_id')
        
        if not to_type or not to_id:
            return JsonResponse({'error': 'to_type and to_id required'}, status=400)
        
        from_id = request.auth_user_id
        from_type = request.auth_user_type
        
        # Can't chat with yourself
        if from_type == to_type and from_id == to_id:
            return JsonResponse({'error': 'Cannot chat with yourself'}, status=400)
        
        # Check if target user exists
        Model = User if to_type == 'user' else Admin
        try:
            to_user = Model.objects.get(id=to_id)
        except Model.DoesNotExist:
            return JsonResponse({'error': f'{to_type.capitalize()} not found'}, status=404)
        
        # Generate conversation ID
        conv_id = Conversation.generate_conversation_id(
            from_type, from_id, to_type, to_id
        )
        
        # Get or create conversation
        from_ct = ContentType.objects.get_for_model(
        Admin if from_type == 'admin' else User
        )
        to_ct = ContentType.objects.get_for_model(Model)
        
        conversation, created = Conversation.objects.get_or_create(
            conversation_id=conv_id,
            defaults={
                'conversation_type': Conversation.determine_conversation_type(from_type, to_type),
                'participant1_type': from_ct,
                'participant1_id': from_id,
                'participant2_type': to_ct,
                'participant2_id': to_id,
            }
        )
        
        return JsonResponse({
            'success': True,
            'conversation_id': conversation.conversation_id,
            'created': created,
            'other_user': {
                'id': to_id,
                'type': to_type,
                'name': to_user.name if hasattr(to_user, 'name') and to_user.name else to_user.email,
                'email': to_user.email
            }
        })
        
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        return JsonResponse({'error': str(e)}, status=500)



@csrf_exempt
@require_http_methods(["GET"])
@require_auth
def get_conversations(request):
    """Get all conversations"""
    try:
        user_id = request.auth_user_id
        user_type = request.auth_user_type
        
        # Update last_seen
        Model = User if user_type == 'user' else Admin
        Model.objects.filter(id=user_id).update(last_seen=timezone.now())
        
        content_type = ContentType.objects.get_for_model(Model)
        
        # Get conversations
        conversations = Conversation.objects.filter(
            Q(participant1_type=content_type, participant1_id=user_id) |
            Q(participant2_type=content_type, participant2_id=user_id)
        ).select_related(
            'participant1_type', 'participant2_type'
        ).order_by('-last_message_at')
        
        result = []
        for conv in conversations:
            # Determine other participant
            if conv.participant1_type == content_type and conv.participant1_id == user_id:
                other_type = conv.participant2_type.model
                other_id = conv.participant2_id
            else:
                other_type = conv.participant1_type.model
                other_id = conv.participant1_id
            
            # Get other user
            OtherModel = User if other_type == 'user' else Admin
            try:
                other_user = OtherModel.objects.get(id=other_id)
            except OtherModel.DoesNotExist:
                continue
            
            # Get last message
            last_msg = Message.objects.filter(conversation=conv).order_by('-timestamp').first()
            
            # Count unread messages
            unread_count = Message.objects.filter(
                conversation=conv,
                status__in=['sent', 'delivered']
            ).exclude(
                sender_type=content_type,
                sender_id=user_id
            ).count()
            
            result.append({
                'conversation_id': conv.conversation_id,
                'other_participant': {
                    'id': other_id,
                    'type': other_type,
                    'name': other_user.name if hasattr(other_user, 'name') and other_user.name else other_user.email,
                    'email': other_user.email,
                    'is_online': is_user_online(other_user.last_seen),
                    'last_seen': other_user.last_seen.isoformat() if other_user.last_seen else None
                },
                'last_message': {
                    'content': last_msg.content,
                    'timestamp': last_msg.timestamp.isoformat(),
                    'is_mine': last_msg.sender_id == user_id and last_msg.sender_type == content_type
                } if last_msg else None,
                'unread_count': unread_count,
                'last_message_at': conv.last_message_at.isoformat() if conv.last_message_at else None
            })
        
        return JsonResponse({
            'success': True,
            'conversations': result
        })
        
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        return JsonResponse({'error': str(e)}, status=500)



@csrf_exempt
@require_http_methods(["GET"])
@require_auth
def get_conversation_messages(request, conversation_id):
    """Get messages in a conversation"""
    try:
        user_id = request.auth_user_id
        user_type = request.auth_user_type
        
        # Update last_seen
        Model = User if user_type == 'user' else Admin
        Model.objects.filter(id=user_id).update(last_seen=timezone.now())
        
        content_type = ContentType.objects.get_for_model(Model)

        # Get conversation
        conversation = Conversation.objects.select_related(
            'participant1_type', 'participant2_type'
        ).get(conversation_id=conversation_id)
        
        # Verify access
        is_participant = (
            (conversation.participant1_type == content_type and conversation.participant1_id == user_id) or
            (conversation.participant2_type == content_type and conversation.participant2_id == user_id)
        )
        if not is_participant:
            return JsonResponse({'error': 'Unauthorized'}, status=403)
        
        # Get other participant
        if conversation.participant1_type == content_type and conversation.participant1_id == user_id:
            other_type = conversation.participant2_type
            other_id = conversation.participant2_id
        else:
            other_type = conversation.participant1_type
            other_id = conversation.participant1_id
        
        OtherModel = User if other_type.model == 'user' else Admin
        other_user = OtherModel.objects.get(id=other_id)
        
        # Get messages
        messages = Message.objects.filter(
            conversation=conversation
        ).select_related('sender_type').order_by('timestamp')
        
        message_list = []
        for msg in messages:
            is_mine = msg.sender_id == user_id and msg.sender_type == content_type
            message_list.append({
                'id': msg.id,
                'content': msg.content,
                'timestamp': msg.timestamp.isoformat(),
                'status': msg.status,
                'is_mine': is_mine,
                'sender_id': msg.sender_id,
                'sender_type': msg.sender_type.model
            })
        
        # Mark messages as read
        Message.objects.filter(
            conversation=conversation,
            sender_type=other_type,
            sender_id=other_id,
            status__in=['sent', 'delivered']
        ).update(status='read', read_at=timezone.now())
        
        return JsonResponse({
            'success': True,
            'conversation_id': conversation.conversation_id,
            'other_participant': {
                'id': other_id,
                'type': other_type.model,
                'name': other_user.name if hasattr(other_user, 'name') and other_user.name else other_user.email,
                'email': other_user.email,
                'is_online': is_user_online(other_user.last_seen),
                'last_seen': other_user.last_seen.isoformat() if other_user.last_seen else None
            },
            'messages': message_list
        })
        
    except Conversation.DoesNotExist:
        return JsonResponse({'error': 'Conversation not found'}, status=404)
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        return JsonResponse({'error': str(e)}, status=500)


@csrf_exempt
@require_http_methods(["GET"])
@require_auth
def search_users(request):
    """Search for users and admins to chat with"""
    try:
        query = request.GET.get('q', '').strip()
        search_type = request.GET.get('type', 'all')  # 'user', 'admin', or 'all'
        
        if len(query) < 2:
            return JsonResponse({'error': 'Query too short (min 2 characters)'}, status=400)
        
        user_id = request.auth_user_id
        user_type = request.auth_user_type
        
        results = []
        
        # Search users
        if search_type in ['user', 'all']:
            users = User.objects.filter(
                Q(name__icontains=query) | Q(email__icontains=query)
            ).exclude(id=user_id if user_type == 'user' else None)[:10]
            
            for u in users:
                results.append({
                    'id': u.id,
                    'type': 'user',
                    'name': u.name or u.email,
                    'email': u.email,
                    'is_online': is_user_online(u.last_seen)
                })
        
        # Search admins
        if search_type in ['admin', 'all']:
            admins = Admin.objects.filter(
                Q(name__icontains=query) | Q(email__icontains=query)
            ).exclude(id=user_id if user_type == 'admin' else None)[:10]
            
            for a in admins:
                results.append({
                    'id': a.id,
                    'type': 'admin',
                    'name': a.name,
                    'email': a.email,
                    'is_online': is_user_online(a.last_seen)
                })
        
        return JsonResponse({
            'success': True,
            'results': results
        })
        
    except Exception as e:
        print(f"Error: {e}")
        return JsonResponse({'error': str(e)}, status=500)