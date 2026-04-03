# api/serializers.py - WITH EVENT AND APPLICATION SERIALIZERS
from rest_framework import serializers
from .models import Admin, User, Event, Application, SavedEvent


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id", "name", "email", "password", 
            "subscription_type", "subscription_expiry",
            "professional_tagline", "bio", "website_url",
            "profile_photo_url", "speaking_reel_url", "location",
            "expertise_areas", "past_engagements", "social_links"
        ]
        extra_kwargs = {
            'password': {'write_only': True}  
        }
    
    def create(self, validated_data):
        user = User.objects.create(**validated_data)
        return user


class AdminSerializer(serializers.ModelSerializer):
    class Meta:
        model = Admin
        fields = ["id", "name", "email", "password", "organisation_name"]
        extra_kwargs = {
            'password': {'write_only': True}  
        }
    
    def create(self, validated_data):
        admin = Admin.objects.create(**validated_data)
        return admin


class EventSerializer(serializers.ModelSerializer):
    organizer_name = serializers.CharField(source='organizer.name', read_only=True)
    organizer_email = serializers.CharField(source='organizer.email', read_only=True)
    applications_count = serializers.SerializerMethodField()
    is_saved = serializers.SerializerMethodField()
    user_application_status = serializers.SerializerMethodField()
    
    class Meta:
        model = Event
        fields = [
            'id', 'organizer', 'organizer_name', 'organizer_email',
            'event_title', 'organization_name', 'event_type',
            'description', 'speaker_requirements', 'event_date',
            'location', 'is_remote', 'status', 'topics',
            'application_deadline', 'created_at', 'updated_at',
            'applications_count', 'is_saved', 'user_application_status'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at', 'organizer']
    
    def get_applications_count(self, obj):
        return obj.applications.count()
    
    def get_is_saved(self, obj):
        request = self.context.get('request')
        if request and hasattr(request, 'user_obj'):
            user = request.user_obj
            if isinstance(user, User):
                return SavedEvent.objects.filter(event=obj, user=user).exists()
        return False
    
    def get_user_application_status(self, obj):
        request = self.context.get('request')
        if request and hasattr(request, 'user_obj'):
            user = request.user_obj
            if isinstance(user, User):
                app = Application.objects.filter(event=obj, speaker=user).first()
                return app.status if app else None
        return None


class ApplicationSerializer(serializers.ModelSerializer):
    event_title = serializers.CharField(source='event.event_title', read_only=True)
    event_date = serializers.DateField(source='event.event_date', read_only=True)
    event_location = serializers.CharField(source='event.location', read_only=True)
    event_type = serializers.CharField(source='event.event_type', read_only=True)
    organizer_name = serializers.CharField(source='event.organizer.name', read_only=True)
    
    speaker_name = serializers.CharField(source='speaker.name', read_only=True)
    speaker_email = serializers.CharField(source='speaker.email', read_only=True)
    speaker_tagline = serializers.CharField(source='speaker.professional_tagline', read_only=True)
    speaker_location = serializers.CharField(source='speaker.location', read_only=True)
    
    class Meta:
        model = Application
        fields = [
            'id', 'event', 'speaker', 'status',
            'applied_at', 'updated_at', 'reviewed_at', 'accepted_at',
            'event_title', 'event_date', 'event_location', 'event_type', 'organizer_name',
            'speaker_name', 'speaker_email', 'speaker_tagline', 'speaker_location'
        ]
        read_only_fields = [
            'id', 'applied_at', 'updated_at', 'reviewed_at', 'accepted_at',
            'event_title', 'event_date', 'event_location', 'event_type', 'organizer_name',
            'speaker_name', 'speaker_email', 'speaker_tagline', 'speaker_location'
        ]


class SavedEventSerializer(serializers.ModelSerializer):
    event_details = EventSerializer(source='event', read_only=True)
    
    class Meta:
        model = SavedEvent
        fields = ['id', 'event', 'user', 'saved_at', 'event_details']
        read_only_fields = ['id', 'saved_at', 'user']