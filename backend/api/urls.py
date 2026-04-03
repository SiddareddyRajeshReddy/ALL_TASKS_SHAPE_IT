# api/urls.py - UPDATED WITH APPLICANT PROFILE ENDPOINT
from django.urls import path
from .views import (
    UserRegisterView, 
    AdminRegisterView,
    UserLoginView,
    AdminLoginView,
    UserProfileView,
    UpdateProfileView,
    LogoutView,
    UpdateSubscriptionView,
    SaveFCMTokenView,
    SendNotificationView,
    ApplicantProfileView  # NEW IMPORT
)
from .eventViews import (
    # Admin Event Management
    CreateEventView,
    PublishEventView,
    UnpublishEventView,
    UpdateEventView,
    DeleteEventView,
    AdminEventsListView,
    
    # User Event Discovery
    BrowseEventsView,
    EventDetailView,
    
    # Saved Events
    SaveEventView,
    UnsaveEventView,
    SavedEventsListView,
    
    # Applications (User)
    ApplyToEventView,
    WithdrawApplicationView,
    UserApplicationsListView,
    
    # Applications (Admin)
    IncomingApplicationsView,
    MarkApplicationReviewedView,
    AcceptApplicationView,
    RejectApplicationView,
    EventApplicationsListView,
)
from . import chatViews

urlpatterns = [
    # ============ AUTH ENDPOINTS ============
    path('user/register/', UserRegisterView.as_view(), name='user-register'),
    path('user/login/', UserLoginView.as_view(), name='user-login'),
    path('admin/register/', AdminRegisterView.as_view(), name='admin-register'),
    path('admin/login/', AdminLoginView.as_view(), name='admin-login'),
    path('profile/', UserProfileView.as_view(), name='user-profile'),
    path('profile/update/', UpdateProfileView.as_view(), name='update-profile'),
    path('logout/', LogoutView.as_view(), name='logout'),
    
    # ============ SUBSCRIPTION ENDPOINT ============
    path('subscription/update/', UpdateSubscriptionView.as_view(), name='update-subscription'),
    
    # ============ NOTIFICATION ENDPOINTS ============
    path('notifications/save-token/', SaveFCMTokenView.as_view(), name='save-fcm-token'),
    path('notifications/send/', SendNotificationView.as_view(), name='send-notification'),
    
    # ============ EVENT ENDPOINTS (ADMIN) ============
    path('events/create/', CreateEventView.as_view(), name='create-event'),
    path('events/<int:event_id>/publish/', PublishEventView.as_view(), name='publish-event'),
    path('events/<int:event_id>/unpublish/', UnpublishEventView.as_view(), name='unpublish-event'),
    path('events/<int:event_id>/update/', UpdateEventView.as_view(), name='update-event'),
    path('events/<int:event_id>/delete/', DeleteEventView.as_view(), name='delete-event'),
    path('events/admin/list/', AdminEventsListView.as_view(), name='admin-events-list'),
    
    # ============ EVENT ENDPOINTS (USER) ============
    path('events/browse/', BrowseEventsView.as_view(), name='browse-events'),
    path('events/<int:event_id>/', EventDetailView.as_view(), name='event-detail'),
    
    # ============ SAVED EVENTS ENDPOINTS ============
    path('events/<int:event_id>/save/', SaveEventView.as_view(), name='save-event'),
    path('events/<int:event_id>/unsave/', UnsaveEventView.as_view(), name='unsave-event'),
    path('events/saved/', SavedEventsListView.as_view(), name='saved-events'),
    
    # ============ APPLICATION ENDPOINTS (USER) ============
    path('events/<int:event_id>/apply/', ApplyToEventView.as_view(), name='apply-to-event'),
    path('applications/<int:application_id>/withdraw/', WithdrawApplicationView.as_view(), name='withdraw-application'),
    path('applications/my-applications/', UserApplicationsListView.as_view(), name='user-applications'),
    
    # ============ APPLICATION ENDPOINTS (ADMIN) ============
    path('applications/incoming/', IncomingApplicationsView.as_view(), name='incoming-applications'),
    path('applications/<int:application_id>/mark-reviewed/', MarkApplicationReviewedView.as_view(), name='mark-reviewed'),
    path('applications/<int:application_id>/accept/', AcceptApplicationView.as_view(), name='accept-application'),
    path('applications/<int:application_id>/reject/', RejectApplicationView.as_view(), name='reject-application'),
    path('events/<int:event_id>/applications/', EventApplicationsListView.as_view(), name='event-applications'),
    path('applications/<int:application_id>/applicant-profile/', ApplicantProfileView.as_view(), name='applicant-profile'),  # NEW ENDPOINT
    
    # ============ CHAT ENDPOINTS ============
    path('conversations/start/', chatViews.start_conversation, name='start-conversation'),
    path('conversations/', chatViews.get_conversations, name='conversations'),
    path('conversations/<str:conversation_id>/messages/', chatViews.get_conversation_messages, name='conversation-messages'),
    path('users/search/', chatViews.search_users, name='search-users'),
]