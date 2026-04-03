# api/models.py - COMPLETE WITH CUSTOM JSONFIELD FIX
from django.db import models
from django.contrib.auth.hashers import make_password, check_password
from django.utils import timezone
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
import hashlib
import json

# ============ CUSTOM JSON FIELD ============

class SafeJSONField(models.JSONField):
    """
    Custom JSONField that handles data already deserialized in the database.
    This prevents the TypeError when JSON data is stored as Python objects instead of strings.
    """
    
    def from_db_value(self, value, expression, connection):
        """Override to handle already-deserialized JSON data"""
        if value is None:
            return value
        
        # If it's already a list or dict, return it as-is (this is our fix!)
        if isinstance(value, (list, dict)):
            return value
        
        # If it's a string, parse it normally
        if isinstance(value, str):
            try:
                return json.loads(value, cls=self.decoder)
            except (json.JSONDecodeError, TypeError):
                return value
        
        # For any other type, return as-is
        return value
    
    def get_prep_value(self, value):
        """Ensure proper serialization when saving"""
        if value is None:
            return value
        # Let Django's default JSONField handle the serialization
        return super().get_prep_value(value)


# ============ USER MODELS ============

class Admin(models.Model):
    name = models.CharField(max_length=50, unique=True)
    email = models.CharField(max_length=100, unique=True)
    password = models.CharField(max_length=255)
    organisation_name = models.CharField(max_length=100, null=True, blank=True)
    last_seen = models.DateTimeField(default=timezone.now)
    
    class Meta:
        db_table = 'admin'
    
    def save(self, *args, **kwargs):
        if not self.password.startswith('pbkdf2_'):
            self.password = make_password(self.password)
        super().save(*args, **kwargs)
    
    def check_password(self, raw_password):
        return check_password(raw_password, self.password)
    
    def __str__(self):
        return self.name


class User(models.Model):
    SUBSCRIPTION_CHOICES = [
        ('none', 'None'),
        ('pro', 'Pro'),
        ('ultra_pro', 'Ultra Pro'),
    ]
    
    email = models.EmailField(max_length=100, unique=True)
    password = models.CharField(max_length=255)
    name = models.CharField(max_length=100, null=True, blank=True)
    last_seen = models.DateTimeField(default=timezone.now)
    
    # Subscription fields
    subscription_type = models.CharField(
        max_length=20, 
        choices=SUBSCRIPTION_CHOICES, 
        default='none'
    )
    subscription_expiry = models.DateTimeField(null=True, blank=True)
    
    # Profile fields
    professional_tagline = models.CharField(max_length=255, null=True, blank=True)
    bio = models.TextField(max_length=500, null=True, blank=True)
    website_url = models.CharField(max_length=200, null=True, blank=True)
    profile_photo_url = models.CharField(max_length=200, null=True, blank=True)
    speaking_reel_url = models.CharField(max_length=200, null=True, blank=True)
    location = models.CharField(max_length=255, null=True, blank=True)
    
    # Use our custom SafeJSONField instead of models.JSONField
    expertise_areas = SafeJSONField(default=list, blank=True)
    past_engagements = SafeJSONField(default=list, blank=True)
    social_links = SafeJSONField(default=dict, blank=True)
    
    class Meta:
        db_table = 'users'
        indexes = [
            models.Index(fields=['subscription_type']),
        ]
    
    def save(self, *args, **kwargs):
        if not self.password.startswith('pbkdf2_'):
            self.password = make_password(self.password)
        
        # Ensure JSON fields have proper defaults before saving
        if self.expertise_areas is None:
            self.expertise_areas = []
        if self.past_engagements is None:
            self.past_engagements = []
        if self.social_links is None:
            self.social_links = {}
            
        super().save(*args, **kwargs)
    
    def check_password(self, raw_password):
        return check_password(raw_password, self.password)
    
    def check_subscription_expiry(self):
        """Check if subscription has expired and update if needed"""
        if self.subscription_type != 'none' and self.subscription_expiry:
            expiry = self.subscription_expiry
            if timezone.is_naive(expiry):
                expiry = timezone.make_aware(expiry)
            
            if timezone.now() > expiry:
                self.subscription_type = 'none'
                self.subscription_expiry = None
                self.save()
                return True
        return False
    
    def __str__(self):
        return self.name if self.name else self.email


# ============ EVENT MODELS ============

class Event(models.Model):
    EVENT_TYPE_CHOICES = [
        ('keynote', 'Keynote'),
        ('panel', 'Panel'),
        ('workshop', 'Workshop'),
        ('remote', 'Remote'),
        ('other', 'Other'),
    ]
    
    STATUS_CHOICES = [
        ('draft', 'Draft'),
        ('published', 'Published'),
        ('closed', 'Closed'),
        ('cancelled', 'Cancelled'),
    ]
    
    organizer = models.ForeignKey(
        Admin, 
        on_delete=models.CASCADE, 
        related_name='events',
        db_column='organizer_id'
    )
    event_title = models.CharField(max_length=255)
    organization_name = models.CharField(max_length=255, null=True, blank=True)
    event_type = models.CharField(max_length=50, choices=EVENT_TYPE_CHOICES)
    description = models.TextField()
    speaker_requirements = models.TextField(null=True, blank=True)
    event_date = models.DateField(null=True, blank=True)
    location = models.CharField(max_length=255, null=True, blank=True)
    is_remote = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    
    # Use our custom SafeJSONField
    topics = SafeJSONField(default=list, blank=True)
    
    application_deadline = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'events'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['organizer', '-created_at']),
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['event_type']),
            models.Index(fields=['event_date']),
            models.Index(fields=['is_remote']),
        ]
    
    def save(self, *args, **kwargs):
        # Ensure topics has proper default before saving
        if self.topics is None:
            self.topics = []
        super().save(*args, **kwargs)
    
    def __str__(self):
        return self.event_title


class Application(models.Model):
    STATUS_CHOICES = [
        ('applied', 'Applied'),
        ('reviewed', 'Reviewed'),
        ('accepted', 'Accepted'),
        ('rejected', 'Rejected'),
        ('withdrawn', 'Withdrawn'),
    ]
    
    event = models.ForeignKey(
        Event, 
        on_delete=models.CASCADE, 
        related_name='applications',
        db_column='event_id'
    )
    speaker = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='applications',
        db_column='speaker_id'
    )
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='applied')
    applied_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        db_table = 'applications'
        unique_together = [['event', 'speaker']]
        ordering = ['-applied_at']
        indexes = [
            models.Index(fields=['event', 'status']),
            models.Index(fields=['speaker', 'status']),
            models.Index(fields=['status', '-applied_at']),
        ]
    
    def __str__(self):
        return f"{self.speaker.name} - {self.event.event_title}"


class SavedEvent(models.Model):
    event = models.ForeignKey(
        Event, 
        on_delete=models.CASCADE, 
        related_name='saved_by',
        db_column='event_id'
    )
    user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='saved_events',
        db_column='user_id'
    )
    saved_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'saved_events'
        unique_together = [['event', 'user']]
        ordering = ['-saved_at']
        indexes = [
            models.Index(fields=['user', '-saved_at']),
            models.Index(fields=['event', '-saved_at']),
        ]
    
    def __str__(self):
        return f"{self.user.name} saved {self.event.event_title}"


# ============ CHAT MODELS ============

class Conversation(models.Model):
    CONVERSATION_TYPES = [
        ('user_user', 'User to User'),
        ('admin_user', 'Admin to User'),
        ('admin_admin', 'Admin to Admin'),
    ]
    
    conversation_id = models.CharField(max_length=255, unique=True, db_index=True, primary_key=True)
    conversation_type = models.CharField(max_length=20, choices=CONVERSATION_TYPES)
    
    # Participant 1
    participant1_type = models.ForeignKey(
        ContentType, 
        on_delete=models.CASCADE,
        related_name='conversations_as_p1'
    )
    participant1_id = models.PositiveIntegerField()
    participant1 = GenericForeignKey('participant1_type', 'participant1_id')
    
    # Participant 2
    participant2_type = models.ForeignKey(
        ContentType,
        on_delete=models.CASCADE,
        related_name='conversations_as_p2'
    )
    participant2_id = models.PositiveIntegerField()
    participant2 = GenericForeignKey('participant2_type', 'participant2_id')
    
    created_at = models.DateTimeField(auto_now_add=True)
    last_message_at = models.DateTimeField(default=timezone.now)

    @staticmethod
    def generate_conversation_id(type1, id1, type2, id2):
        """Generate unique conversation ID"""
        participants = sorted([
            (type1, str(id1)),
            (type2, str(id2))
        ])
        combined = f"{participants[0][0]}_{participants[0][1]}_{participants[1][0]}_{participants[1][1]}"
        return hashlib.sha256(combined.encode()).hexdigest()[:16]

    @staticmethod
    def determine_conversation_type(type1, type2):
        """Determine conversation type"""
        types = sorted([type1, type2])
        if types == ['admin', 'admin']:
            return 'admin_admin'
        elif types == ['admin', 'user']:
            return 'admin_user'
        return 'user_user'

    class Meta:
        db_table = 'chat_conversation'
        indexes = [
            models.Index(fields=['-last_message_at']),
            models.Index(fields=['participant1_type', 'participant1_id']),
            models.Index(fields=['participant2_type', 'participant2_id']),
        ]


class Message(models.Model):
    STATUS_CHOICES = [
        ('sent', 'Sent'),
        ('delivered', 'Delivered'),
        ('read', 'Read'),
    ]

    conversation = models.ForeignKey(
        Conversation, 
        on_delete=models.CASCADE, 
        related_name='messages',
        to_field='conversation_id',
        db_column='conversation_id'
    )
    
    # Sender
    sender_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    sender_id = models.PositiveIntegerField()
    sender = GenericForeignKey('sender_type', 'sender_id')
    
    content = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='sent')
    
    timestamp = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'chat_message'
        ordering = ['timestamp']
        indexes = [
            models.Index(fields=['conversation', '-timestamp']),
            models.Index(fields=['conversation', 'status']),
        ]


# ============ NOTIFICATION MODELS ============

class DeviceToken(models.Model):
    """Store FCM tokens for push notifications"""
    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveIntegerField()
    user = GenericForeignKey('content_type', 'object_id')
    
    token = models.TextField(unique=True)
    device_type = models.CharField(max_length=50, default='android')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'device_tokens'
        indexes = [
            models.Index(fields=['content_type', 'object_id', 'is_active']),
        ]
    
    def __str__(self):
        user_type = self.content_type.model.capitalize()
        return f"{user_type} {self.object_id} - {self.device_type}"