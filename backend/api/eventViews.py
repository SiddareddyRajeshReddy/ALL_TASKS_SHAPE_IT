# api/eventViews.py - SIMPLIFIED EVENT AND APPLICATION FLOW
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.utils import timezone
from django.db.models import Q, Count

from .models import Event, Application, SavedEvent, User, Admin
from .serializers import EventSerializer, ApplicationSerializer, SavedEventSerializer
from .utils import require_authentication, require_admin_only, require_user_only
from .notify import send_push_notification


# ============ EVENT MANAGEMENT (ADMIN) ============

class CreateEventView(APIView):
    """Create new event as draft - Admin only"""
    
    def post(self, request):
        admin, error = require_admin_only(request)
        if error:
            return error
        
        # Validate required fields
        required_fields = ['event_title', 'event_type', 'description']
        missing = [f for f in required_fields if not request.data.get(f)]
        if missing:
            return Response({
                'error': f'Missing required fields: {", ".join(missing)}'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Create event as draft by default
        serializer = EventSerializer(data=request.data)
        if serializer.is_valid():
            event = serializer.save(organizer=admin, status='draft')
            
            return Response({
                'message': 'Event created as draft successfully',
                'event': EventSerializer(event, context={'request': request}).data
            }, status=status.HTTP_201_CREATED)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class PublishEventView(APIView):
    """Publish a draft event - Admin only"""
    
    def post(self, request, event_id):
        admin, error = require_admin_only(request)
        if error:
            return error
        
        try:
            event = Event.objects.get(id=event_id, organizer=admin)
        except Event.DoesNotExist:
            return Response({
                'error': 'Event not found or you do not have permission'
            }, status=status.HTTP_404_NOT_FOUND)
        
        if event.status != 'draft':
            return Response({
                'error': f'Cannot publish event with status: {event.status}'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        event.status = 'published'
        event.save()
        
        return Response({
            'message': 'Event published successfully',
            'event': EventSerializer(event, context={'request': request}).data
        }, status=status.HTTP_200_OK)


class UnpublishEventView(APIView):
    """Unpublish event back to draft - Admin only"""
    
    def post(self, request, event_id):
        admin, error = require_admin_only(request)
        if error:
            return error
        
        try:
            event = Event.objects.get(id=event_id, organizer=admin)
        except Event.DoesNotExist:
            return Response({
                'error': 'Event not found or you do not have permission'
            }, status=status.HTTP_404_NOT_FOUND)
        
        if event.status != 'published':
            return Response({
                'error': f'Can only unpublish published events'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        event.status = 'draft'
        event.save()
        
        return Response({
            'message': 'Event unpublished successfully',
            'event': EventSerializer(event, context={'request': request}).data
        }, status=status.HTTP_200_OK)


class UpdateEventView(APIView):
    """Update event - Admin only"""
    
    def put(self, request, event_id):
        admin, error = require_admin_only(request)
        if error:
            return error
        
        try:
            event = Event.objects.get(id=event_id, organizer=admin)
        except Event.DoesNotExist:
            return Response({
                'error': 'Event not found or you do not have permission to update it'
            }, status=status.HTTP_404_NOT_FOUND)
        
        # Don't allow status change through update endpoint
        update_data = request.data.copy()
        if 'status' in update_data:
            del update_data['status']
        
        serializer = EventSerializer(event, data=update_data, partial=True)
        if serializer.is_valid():
            updated_event = serializer.save()
            
            return Response({
                'message': 'Event updated successfully',
                'event': EventSerializer(updated_event, context={'request': request}).data
            }, status=status.HTTP_200_OK)
        
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


class DeleteEventView(APIView):
    """Delete event - Admin only"""
    
    def delete(self, request, event_id):
        admin, error = require_admin_only(request)
        if error:
            return error
        
        try:
            event = Event.objects.get(id=event_id, organizer=admin)
        except Event.DoesNotExist:
            return Response({
                'error': 'Event not found or you do not have permission to delete it'
            }, status=status.HTTP_404_NOT_FOUND)
        
        event_title = event.event_title
        event.delete()
        
        return Response({
            'message': f'Event "{event_title}" deleted successfully'
        }, status=status.HTTP_200_OK)


class AdminEventsListView(APIView):
    """List all events created by admin"""
    
    def get(self, request):
        admin, error = require_admin_only(request)
        if error:
            return error
        
        # Filters
        status_filter = request.GET.get('status')
        event_type = request.GET.get('event_type')
        
        events = Event.objects.filter(organizer=admin)
        
        if status_filter:
            events = events.filter(status=status_filter)
        
        if event_type:
            events = events.filter(event_type=event_type)
        
        # Annotate with application count
        events = events.annotate(apps_count=Count('applications'))
        
        serializer = EventSerializer(events, many=True, context={'request': request})
        
        return Response({
            'success': True,
            'count': events.count(),
            'events': serializer.data
        }, status=status.HTTP_200_OK)


# ============ EVENT DISCOVERY (USER) ============

class BrowseEventsView(APIView):
    """Browse all published events - Users"""
    
    def get(self, request):
        user, error = require_user_only(request)
        if error:
            return error
        
        # Filters
        event_type = request.GET.get('event_type')
        is_remote = request.GET.get('is_remote')
        location = request.GET.get('location')
        topics = request.GET.getlist('topics')
        search = request.GET.get('search')
        
        # Base query - only published events
        events = Event.objects.filter(status='published')
        
        # Apply filters
        if event_type:
            events = events.filter(event_type=event_type)
        
        if is_remote is not None:
            events = events.filter(is_remote=(is_remote.lower() == 'true'))
        
        if location:
            events = events.filter(location__icontains=location)
        
        if topics:
            events = events.filter(topics__contains=topics)
        
        if search:
            events = events.filter(
                Q(event_title__icontains=search) |
                Q(description__icontains=search) |
                Q(organization_name__icontains=search)
            )
        
        # Add request to context for is_saved check
        request.user_obj = user
        serializer = EventSerializer(events, many=True, context={'request': request})
        
        return Response({
            'success': True,
            'count': events.count(),
            'events': serializer.data
        }, status=status.HTTP_200_OK)


class EventDetailView(APIView):
    """Get event details"""
    
    def get(self, request, event_id):
        user, error = require_authentication(request)
        if error:
            return error
        
        try:
            event = Event.objects.get(id=event_id)
            
            # Only show published events to users
            if isinstance(user, User) and event.status != 'published':
                return Response({
                    'error': 'Event not found'
                }, status=status.HTTP_404_NOT_FOUND)
            
            # Admins can only see their own draft events
            if isinstance(user, Admin) and event.status == 'draft' and event.organizer_id != user.id:
                return Response({
                    'error': 'Event not found'
                }, status=status.HTTP_404_NOT_FOUND)
                
        except Event.DoesNotExist:
            return Response({
                'error': 'Event not found'
            }, status=status.HTTP_404_NOT_FOUND)
        
        request.user_obj = user
        serializer = EventSerializer(event, context={'request': request})
        
        return Response({
            'success': True,
            'event': serializer.data
        }, status=status.HTTP_200_OK)


# ============ SAVED EVENTS ============

class SaveEventView(APIView):
    """Save/bookmark an event - User only"""
    
    def post(self, request, event_id):
        user, error = require_user_only(request)
        if error:
            return error
        
        try:
            event = Event.objects.get(id=event_id, status='published')
        except Event.DoesNotExist:
            return Response({
                'error': 'Event not found'
            }, status=status.HTTP_404_NOT_FOUND)
        
        # Check if already saved
        if SavedEvent.objects.filter(event=event, user=user).exists():
            return Response({
                'error': 'Event already saved'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        saved_event = SavedEvent.objects.create(event=event, user=user)
        
        return Response({
            'message': 'Event saved successfully',
            'saved_event': SavedEventSerializer(saved_event).data
        }, status=status.HTTP_201_CREATED)


class UnsaveEventView(APIView):
    """Remove saved event - User only"""
    
    def delete(self, request, event_id):
        user, error = require_user_only(request)
        if error:
            return error
        
        try:
            saved_event = SavedEvent.objects.get(event_id=event_id, user=user)
        except SavedEvent.DoesNotExist:
            return Response({
                'error': 'Saved event not found'
            }, status=status.HTTP_404_NOT_FOUND)
        
        saved_event.delete()
        
        return Response({
            'message': 'Event removed from saved list'
        }, status=status.HTTP_200_OK)


class SavedEventsListView(APIView):
    """List all saved events for user"""
    
    def get(self, request):
        user, error = require_user_only(request)
        if error:
            return error
        
        saved_events = SavedEvent.objects.filter(user=user).select_related('event')
        
        serializer = SavedEventSerializer(saved_events, many=True)
        
        return Response({
            'success': True,
            'count': saved_events.count(),
            'saved_events': serializer.data
        }, status=status.HTTP_200_OK)


# ============ APPLICATION FLOW (USER) ============

class ApplyToEventView(APIView):
    """Apply to an event - User only"""
    
    def post(self, request, event_id):
        user, error = require_user_only(request)
        if error:
            return error
        
        try:
            event = Event.objects.get(id=event_id)
        except Event.DoesNotExist:
            return Response({
                'error': 'Event not found'
            }, status=status.HTTP_404_NOT_FOUND)
        
        # Check if event is published
        if event.status != 'published':
            return Response({
                'error': 'This event is not accepting applications'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Check application deadline
        if event.application_deadline and timezone.now() > event.application_deadline:
            return Response({
                'error': 'Application deadline has passed'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Check if already applied
        if Application.objects.filter(event=event, speaker=user).exists():
            return Response({
                'error': 'You have already applied to this event'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Create application with status 'applied'
        application = Application.objects.create(
            event=event,
            speaker=user,
            status='applied'
        )
        
        # Notify admin
        send_push_notification(
            user_id=event.organizer.id,
            user_type='admin',
            title='New Application Received',
            body=f'{user.name or user.email} applied to {event.event_title}',
            data={
                'type': 'new_application',
                'event_id': str(event.id),
                'application_id': str(application.id),
                'speaker_id': str(user.id)
            }
        )
        
        return Response({
            'message': 'Application submitted successfully',
            'application': ApplicationSerializer(application).data
        }, status=status.HTTP_201_CREATED)


class WithdrawApplicationView(APIView):
    """Withdraw application - User only"""
    
    def post(self, request, application_id):
        user, error = require_user_only(request)
        if error:
            return error
        
        try:
            application = Application.objects.get(id=application_id, speaker=user)
        except Application.DoesNotExist:
            return Response({
                'error': 'Application not found'
            }, status=status.HTTP_404_NOT_FOUND)
        
        # Can only withdraw applied or reviewed applications
        if application.status not in ['applied', 'reviewed']:
            return Response({
                'error': f'Cannot withdraw {application.status} application'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        application.status = 'withdrawn'
        application.save()
        
        return Response({
            'message': 'Application withdrawn successfully',
            'application': ApplicationSerializer(application).data
        }, status=status.HTTP_200_OK)


class UserApplicationsListView(APIView):
    """List all applications by user"""
    
    def get(self, request):
        user, error = require_user_only(request)
        if error:
            return error
        
        status_filter = request.GET.get('status')
        
        applications = Application.objects.filter(speaker=user).select_related('event', 'event__organizer')
        
        if status_filter:
            applications = applications.filter(status=status_filter)
        
        serializer = ApplicationSerializer(applications, many=True)
        
        return Response({
            'success': True,
            'count': applications.count(),
            'applications': serializer.data
        }, status=status.HTTP_200_OK)


# ============ APPLICATION MANAGEMENT (ADMIN) ============

class IncomingApplicationsView(APIView):
    """Get all incoming applications for admin's events"""
    
    def get(self, request):
        admin, error = require_admin_only(request)
        if error:
            return error
        
        status_filter = request.GET.get('status')
        event_id = request.GET.get('event_id')
        
        # Get applications for admin's events
        applications = Application.objects.filter(
            event__organizer=admin
        ).select_related('event', 'speaker').order_by('-applied_at')
        
        if status_filter:
            applications = applications.filter(status=status_filter)
        
        if event_id:
            applications = applications.filter(event_id=event_id)
        
        serializer = ApplicationSerializer(applications, many=True)
        
        return Response({
            'success': True,
            'count': applications.count(),
            'applications': serializer.data
        }, status=status.HTTP_200_OK)


class MarkApplicationReviewedView(APIView):
    """Mark application as reviewed - Admin only"""
    
    def post(self, request, application_id):
        admin, error = require_admin_only(request)
        if error:
            return error
        
        try:
            application = Application.objects.select_related('event', 'speaker').get(
                id=application_id,
                event__organizer=admin
            )
        except Application.DoesNotExist:
            return Response({
                'error': 'Application not found or you do not have permission'
            }, status=status.HTTP_404_NOT_FOUND)
        
        # Can only review applied applications
        if application.status != 'applied':
            return Response({
                'error': f'Cannot review {application.status} application'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Mark as reviewed
        application.status = 'reviewed'
        application.reviewed_at = timezone.now()
        application.save()
        
        return Response({
            'message': 'Application marked as reviewed',
            'application': ApplicationSerializer(application).data
        }, status=status.HTTP_200_OK)


class AcceptApplicationView(APIView):
    """Accept application - Admin only"""
    
    def post(self, request, application_id):
        admin, error = require_admin_only(request)
        if error:
            return error
        
        try:
            application = Application.objects.select_related('event', 'speaker').get(
                id=application_id,
                event__organizer=admin
            )
        except Application.DoesNotExist:
            return Response({
                'error': 'Application not found or you do not have permission'
            }, status=status.HTTP_404_NOT_FOUND)
        
        # Can accept applied or reviewed applications
        if application.status not in ['applied', 'reviewed']:
            return Response({
                'error': f'Cannot accept {application.status} application'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Accept application
        application.status = 'accepted'
        application.accepted_at = timezone.now()
        if not application.reviewed_at:
            application.reviewed_at = timezone.now()
        application.save()
        
        # Notify speaker
        send_push_notification(
            user_id=application.speaker.id,
            user_type='user',
            title='Application Accepted! 🎉',
            body=f'Your application to {application.event.event_title} has been accepted!',
            data={
                'type': 'application_accepted',
                'application_id': str(application.id),
                'event_id': str(application.event.id),
                'status': 'accepted'
            }
        )
        
        return Response({
            'message': 'Application accepted successfully',
            'application': ApplicationSerializer(application).data
        }, status=status.HTTP_200_OK)


class RejectApplicationView(APIView):
    """Reject application - Admin only"""
    
    def post(self, request, application_id):
        admin, error = require_admin_only(request)
        if error:
            return error
        
        try:
            application = Application.objects.select_related('event', 'speaker').get(
                id=application_id,
                event__organizer=admin
            )
        except Application.DoesNotExist:
            return Response({
                'error': 'Application not found or you do not have permission'
            }, status=status.HTTP_404_NOT_FOUND)
        
        # Can reject applied or reviewed applications
        if application.status not in ['applied', 'reviewed']:
            return Response({
                'error': f'Cannot reject {application.status} application'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Reject application
        application.status = 'rejected'
        if not application.reviewed_at:
            application.reviewed_at = timezone.now()
        application.save()
        
        # Notify speaker
        send_push_notification(
            user_id=application.speaker.id,
            user_type='user',
            title='Application Update',
            body=f'Your application to {application.event.event_title} was not selected this time.',
            data={
                'type': 'application_rejected',
                'application_id': str(application.id),
                'event_id': str(application.event.id),
                'status': 'rejected'
            }
        )
        
        return Response({
            'message': 'Application rejected',
            'application': ApplicationSerializer(application).data
        }, status=status.HTTP_200_OK)


class EventApplicationsListView(APIView):
    """List all applications for a specific event - Admin only"""
    
    def get(self, request, event_id):
        admin, error = require_admin_only(request)
        if error:
            return error
        
        try:
            event = Event.objects.get(id=event_id, organizer=admin)
        except Event.DoesNotExist:
            return Response({
                'error': 'Event not found or you do not have permission'
            }, status=status.HTTP_404_NOT_FOUND)
        
        status_filter = request.GET.get('status')
        
        applications = Application.objects.filter(event=event).select_related('speaker')
        
        if status_filter:
            applications = applications.filter(status=status_filter)
        
        serializer = ApplicationSerializer(applications, many=True)
        
        return Response({
            'success': True,
            'event_id': event_id,
            'event_title': event.event_title,
            'count': applications.count(),
            'applications': serializer.data
        }, status=status.HTTP_200_OK)