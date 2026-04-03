# backend/asgi.py
import os
import django
from django.core.asgi import get_asgi_application

# ============================================
# CRITICAL: Set Django settings FIRST
# ============================================
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backend.settings')
django.setup()  # Initialize Django BEFORE importing anything else

# ============================================
# Now import Django-dependent modules
# ============================================
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.auth import AuthMiddlewareStack
from api.routing import websocket_urlpatterns

application = ProtocolTypeRouter({
    "http": get_asgi_application(),
    "websocket": AuthMiddlewareStack(
        URLRouter(
            websocket_urlpatterns
        )
    ),
})