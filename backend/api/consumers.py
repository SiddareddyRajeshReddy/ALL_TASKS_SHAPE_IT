# api/consumers.py - FIXED: SMART NOTIFICATIONS + FLEXIBLE DESIGN

import json
from urllib.parse import parse_qs
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.utils import timezone
from django.contrib.contenttypes.models import ContentType
from rest_framework_simplejwt.tokens import AccessToken
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from django.db.models import Q
from django.core.cache import cache
import logging

from .models import User, Admin, Conversation, Message
from .notify import send_push_notification

logger = logging.getLogger(__name__)


class ChatConsumer(AsyncWebsocketConsumer):
    """
    Flexible chat consumer for direct conversations
    Supports: User-User, Admin-User, Admin-Admin
    
    Key Features:
    - Smart notifications (only sent when recipient is offline)
    - Active connection tracking using cache
    - Flexible for any user type combination
    """
    
    async def connect(self):
        """Handle WebSocket connection"""
        self.conversation_id = self.scope['url_route']['kwargs']['conversation_id']
        self.room_group_name = f'chat_{self.conversation_id}'
        
        # Get token from query string
        query_string = self.scope['query_string'].decode()
        params = parse_qs(query_string)
        token = params.get('token', [None])[0]
        
        if not token:
            await self.close(code=4001)
            return
        
        # Validate token
        auth_result = await self.validate_token(token)
        if not auth_result:
            await self.close(code=4001)
            return
        
        self.user_id = auth_result['user_id']
        self.user_type = auth_result['user_type']
        self.user_key = f"{self.user_type}_{self.user_id}"
        
        # Verify access
        if not await self.verify_access():
            await self.close(code=4003)
            return
        
        # Update last_seen
        await self.update_last_seen()
        
        # Join room
        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.accept()
        
        # Mark this user as actively connected to this conversation
        await self.mark_user_in_conversation(connected=True)
        
        # Mark messages as delivered
        await self.mark_messages_delivered()
        
        # Notify other user that this user is online
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'user_online',
                'user_id': self.user_id,
                'user_type': self.user_type
            }
        )
        
        logger.info(f"✅ {self.user_type} {self.user_id} connected to {self.conversation_id}")

    async def disconnect(self, close_code):
        """Handle disconnection"""
        # Only update last_seen if connection was successful
        if hasattr(self, 'user_id') and hasattr(self, 'user_type'):
            await self.update_last_seen()
            
            # Mark user as no longer in conversation
            await self.mark_user_in_conversation(connected=False)
            
            if hasattr(self, 'room_group_name'):
                # Notify offline
                await self.channel_layer.group_send(
                    self.room_group_name,
                    {
                        'type': 'user_offline',
                        'user_id': self.user_id,
                        'user_type': self.user_type
                    }
                )
                await self.channel_layer.group_discard(self.room_group_name, self.channel_name)
            
            logger.info(f"👋 {self.user_type} {self.user_id} disconnected from {self.conversation_id}")
        else:
            logger.info(f"👋 Disconnected before full connection established")


    async def receive(self, text_data):
        """Handle incoming messages"""
        try:
            await self.update_last_seen()
            
            data = json.loads(text_data)
            msg_type = data.get('type')
            
            if msg_type == 'message':
                await self.handle_message(data)
            elif msg_type == 'typing':
                await self.handle_typing(data)
            elif msg_type == 'mark_read':
                await self.handle_mark_read(data)
                
        except Exception as e:
            logger.error(f"Error in receive: {e}")

    async def handle_message(self, data):
        """Handle chat message"""
        content = data.get('message', '').strip()
        if not content:
            return
        
        # Save message
        message_data = await self.save_message(content)
        if not message_data:
            return
        
        # Broadcast to room (WebSocket) with sender info
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'chat_message',
                'message': message_data,
                'sender_user_id': self.user_id,
                'sender_user_type': self.user_type
            }
        )
        
        # CRITICAL: Only the SENDER should check and send notifications
        # This prevents duplicate notifications from multiple connections
        is_other_user_active = await self.is_other_user_active_in_chat()
        
        if not is_other_user_active:
            # Use cache lock to prevent race conditions
            lock_key = f"notif_lock:{self.conversation_id}:{message_data['id']}"
            
            # Try to acquire lock (returns True if we got it, False if someone else has it)
            if cache.add(lock_key, self.user_key, timeout=5):
                try:
                    await self.send_message_notification(message_data)
                    logger.info(f"📩 Push notification sent for message {message_data['id']} by {self.user_key}")
                except Exception as e:
                    logger.error(f"Failed to send notification: {e}")
                finally:
                    # Release lock
                    cache.delete(lock_key)
            else:
                logger.debug(f"⏭️ Notification lock held by another process for message {message_data['id']}")
        else:
            logger.info(f"⏭️ Notification skipped - other user is active in chat")

    async def handle_typing(self, data):
        """Handle typing indicator"""
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'typing_indicator',
                'user_id': self.user_id,
                'user_type': self.user_type,
                'is_typing': data.get('is_typing', False)
            }
        )

    async def handle_mark_read(self, data):
        """Handle mark messages as read"""
        message_ids = data.get('message_ids', [])
        if message_ids:
            await self.mark_specific_messages_read(message_ids)
            
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'messages_read',
                    'message_ids': message_ids,
                    'reader_id': self.user_id,
                    'reader_type': self.user_type
                }
            )

    # ============ WEBSOCKET MESSAGE HANDLERS ============

    async def chat_message(self, event):
        """Send message to WebSocket"""
        message = event['message']
        
        # Only the recipient should process this, not the sender
        sender_id = event.get('sender_user_id')
        sender_type = event.get('sender_user_type')
        
        message['is_mine'] = (
            message['sender_id'] == self.user_id and 
            message['sender_type'] == self.user_type
        )
        
        # Only mark as delivered if this is NOT the sender
        if not message['is_mine']:
            await self.mark_message_delivered(message['id'])
        
        await self.send(json.dumps({
            'type': 'new_message',
            'data': message
        }))

    async def typing_indicator(self, event):
        """Send typing indicator"""
        if event['user_id'] != self.user_id or event['user_type'] != self.user_type:
            await self.send(json.dumps({
                'type': 'typing',
                'is_typing': event['is_typing']
            }))

    async def messages_read(self, event):
        """Send read receipt"""
        if event['reader_id'] != self.user_id or event['reader_type'] != self.user_type:
            await self.send(json.dumps({
                'type': 'messages_read',
                'message_ids': event['message_ids']
            }))

    async def user_online(self, event):
        """Notify when other user comes online"""
        if event['user_id'] != self.user_id or event['user_type'] != self.user_type:
            await self.send(json.dumps({
                'type': 'user_online',
                'user_id': event['user_id']
            }))

    async def user_offline(self, event):
        """Notify when other user goes offline"""
        if event['user_id'] != self.user_id or event['user_type'] != self.user_type:
            await self.send(json.dumps({
                'type': 'user_offline',
                'user_id': event['user_id']
            }))

    # ============ DATABASE HELPERS ============

    @database_sync_to_async
    def validate_token(self, token):
        """Validate JWT token"""
        try:
            access_token = AccessToken(token)
            jti = access_token['jti']
            
            if BlacklistedToken.objects.filter(token__jti=jti).exists():
                return None
                
            return {
                'user_id': access_token['user_id'],
                'user_type': access_token['user_type']
            }
        except Exception as e:
            logger.error(f"Token validation error: {e}")
            return None

    @database_sync_to_async
    def verify_access(self):
        """
        Verify user has access to conversation
        Works for any user type (User/Admin)
        """
        try:
            Model = User if self.user_type == 'user' else Admin
            content_type = ContentType.objects.get_for_model(Model)
            
            return Conversation.objects.filter(
                conversation_id=self.conversation_id
            ).filter(
                Q(participant1_type=content_type, participant1_id=self.user_id) |
                Q(participant2_type=content_type, participant2_id=self.user_id)
            ).exists()
        except Exception as e:
            logger.error(f"Access verification error: {e}")
            return False

    @database_sync_to_async
    def update_last_seen(self):
        """Update user's last_seen timestamp - works for both User and Admin"""
        try:
            Model = User if self.user_type == 'user' else Admin
            Model.objects.filter(id=self.user_id).update(last_seen=timezone.now())
        except Exception as e:
            logger.error(f"Error updating last_seen: {e}")

    async def mark_user_in_conversation(self, connected: bool):
        """
        Track if user is actively in this conversation using Cache
        Key format: active_chat:{conversation_id}:{user_type}_{user_id}
        
        This allows us to check if someone is actively viewing this chat
        """
        # Only proceed if we have the necessary attributes
        if not hasattr(self, 'user_key') or not hasattr(self, 'conversation_id'):
            logger.warning("Cannot mark user in conversation - missing attributes")
            return
        
        cache_key = f"active_chat:{self.conversation_id}:{self.user_key}"
        
        if connected:
            # Set with 5-minute expiry (auto-cleanup for stale connections)
            cache.set(cache_key, True, timeout=300)
            logger.debug(f"🟢 Marked {self.user_key} as active in {self.conversation_id}")
        else:
            cache.delete(cache_key)
            logger.debug(f"🔴 Marked {self.user_key} as inactive in {self.conversation_id}")

    async def is_other_user_active_in_chat(self):
        """
        Check if the OTHER participant is currently active in THIS conversation
        Returns True if they have an active WebSocket connection to this chat
        
        This is the KEY method that prevents duplicate notifications!
        """
        try:
            other_user_info = await self.get_other_user_info()
            if not other_user_info:
                return False
            
            other_user_key = f"{other_user_info['type']}_{other_user_info['id']}"
            cache_key = f"active_chat:{self.conversation_id}:{other_user_key}"
            
            is_active = cache.get(cache_key)
            
            if is_active:
                logger.debug(f"✅ Other user {other_user_key} is ACTIVE in chat")
            else:
                logger.debug(f"❌ Other user {other_user_key} is NOT active in chat")
            
            return is_active is not None
            
        except Exception as e:
            logger.error(f"Error checking other user active status: {e}")
            return False

    @database_sync_to_async
    def get_other_user_info(self):
        """
        Get the other participant's info
        Works for any conversation type (User-User, Admin-User, Admin-Admin)
        """
        try:
            conversation = Conversation.objects.get(conversation_id=self.conversation_id)
            Model = User if self.user_type == 'user' else Admin
            content_type = ContentType.objects.get_for_model(Model)
            
            if conversation.participant1_type == content_type and conversation.participant1_id == self.user_id:
                return {
                    'type': conversation.participant2_type.model,
                    'id': conversation.participant2_id
                }
            else:
                return {
                    'type': conversation.participant1_type.model,
                    'id': conversation.participant1_id
                }
        except Exception as e:
            logger.error(f"Error getting other user info: {e}")
            return None

    @database_sync_to_async
    def save_message(self, content):
        """
        Save message to database
        Flexible - works for any sender type
        """
        try:
            conversation = Conversation.objects.get(conversation_id=self.conversation_id)
            
            Model = User if self.user_type == 'user' else Admin
            content_type = ContentType.objects.get_for_model(Model)
            
            message = Message.objects.create(
                conversation=conversation,
                sender_type=content_type,
                sender_id=self.user_id,
                content=content,
                status='sent'
            )
            
            conversation.last_message_at = timezone.now()
            conversation.save()
            
            sender = Model.objects.get(id=self.user_id)
            
            return {
                'id': message.id,
                'content': content,
                'timestamp': message.timestamp.isoformat(),
                'sender_id': self.user_id,
                'sender_type': self.user_type,
                'sender_name': sender.name if hasattr(sender, 'name') and sender.name else sender.email,
                'status': 'sent',
                'is_mine': False
            }
        except Exception as e:
            logger.error(f"Error saving message: {e}")
            return None

    @database_sync_to_async
    def mark_messages_delivered(self):
        """
        Mark unread messages as delivered when user connects
        Works for any user type combination
        """
        try:
            conversation = Conversation.objects.get(conversation_id=self.conversation_id)
            Model = User if self.user_type == 'user' else Admin
            content_type = ContentType.objects.get_for_model(Model)
            
            if conversation.participant1_type == content_type and conversation.participant1_id == self.user_id:
                other_type = conversation.participant2_type
                other_id = conversation.participant2_id
            else:
                other_type = conversation.participant1_type
                other_id = conversation.participant1_id
            
            Message.objects.filter(
                conversation=conversation,
                sender_type=other_type,
                sender_id=other_id,
                status='sent'
            ).update(status='delivered')
            
        except Exception as e:
            logger.error(f"Error marking messages delivered: {e}")

    @database_sync_to_async
    def mark_message_delivered(self, message_id):
        """Mark specific message as delivered"""
        try:
            Message.objects.filter(
                id=message_id,
                status='sent'
            ).update(status='delivered')
        except Exception as e:
            logger.error(f"Error marking message delivered: {e}")

    @database_sync_to_async
    def mark_specific_messages_read(self, message_ids):
        """Mark specific messages as read"""
        try:
            Message.objects.filter(
                id__in=message_ids,
                status__in=['sent', 'delivered']
            ).update(status='read', read_at=timezone.now())
        except Exception as e:
            logger.error(f"Error marking messages read: {e}")

    @database_sync_to_async
    def send_message_notification(self, message_data):
        """
        Send push notification for new message
        Flexible - works for any receiver type (User or Admin)
        """
        try:
            conversation = Conversation.objects.get(conversation_id=self.conversation_id)
            
            Model = User if self.user_type == 'user' else Admin
            content_type = ContentType.objects.get_for_model(Model)
            
            # Get other user info
            if conversation.participant1_type == content_type and conversation.participant1_id == self.user_id:
                other_type = conversation.participant2_type.model
                other_id = conversation.participant2_id
            else:
                other_type = conversation.participant1_type.model
                other_id = conversation.participant1_id
            
            # Prepare notification data - INCLUDE MESSAGE_ID FOR DEDUP
            notification_data = {
                'type': 'new_message',
                'conversation_id': self.conversation_id,
                'sender_id': str(self.user_id),
                'sender_type': self.user_type,
                'sender_name': message_data['sender_name'],
                'content': message_data['content'][:50],
                'message_id': str(message_data['id'])  # CRITICAL for deduplication
            }
            
            # Get sender name for notification title
            sender_model = Admin if self.user_type == 'admin' else User
            sender = sender_model.objects.get(id=self.user_id)
            sender_name = sender.name if hasattr(sender, 'name') and sender.name else sender.email
            
            # Send notification
            result = send_push_notification(
                user_id=other_id,
                user_type=other_type,
                title=f"New message from {sender_name}",
                body=message_data['content'][:100],
                data=notification_data
            )
            
        except Exception as e:
            logger.error(f"Error sending notification: {e}")