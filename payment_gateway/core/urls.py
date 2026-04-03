from django.urls import path
from . import views 

urlpatterns = [
    # Main page
    path('', views.index, name='index'),
    
    # Payment endpoints
    path('create_order/', views.create_payment, name='create_payment'),
    path('payment_handler/', views.verify_payment, name='verify_payment'),
    
    # Payment status endpoints
    path('payment_status/<str:order_id>/', views.get_payment_status, name='get_payment_status'),
    path('list_payments/', views.list_payments, name='list_payments'),
    
    # Refund endpoints
    path('initiate_refund/', views.initiate_refund, name='initiate_refund'),
    path('refund_details/<str:refund_id>/', views.fetch_refund_details, name='fetch_refund_details'),
]