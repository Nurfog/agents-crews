from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from rest_framework.routers import DefaultRouter
from agents.api import (CrewViewSet, ExecutionViewSet,
    chat_session_list, chat_message_list, chat_message_detail,
    stats_dashboard, usage_list, sam_sync_user, sam_report_misuse, sam_health)

router = DefaultRouter()
router.register(r'crews', CrewViewSet)
router.register(r'executions', ExecutionViewSet)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/v1/', include(router.urls)),
    path('api/v1/crews/<uuid:crew_pk>/sessions/', chat_session_list, name='api_chat_sessions'),
    path('api/v1/crews/<uuid:crew_pk>/sessions/<uuid:session_pk>/messages/', chat_message_list, name='api_chat_messages'),
    path('api/v1/crews/<uuid:crew_pk>/sessions/<uuid:session_pk>/messages/<uuid:msg_pk>/', chat_message_detail, name='api_chat_message_detail'),
    path('api/v1/auth/', include('rest_framework.urls')),
    path('api/v1/stats/', stats_dashboard, name='api_stats'),
    path('api/v1/usage/', usage_list, name='api_usage'),
    path('api/v1/sam/health/', sam_health, name='sam_health'),
    path('api/v1/sam/sync-user/', sam_sync_user, name='sam_sync_user'),
    path('api/v1/sam/report-misuse/', sam_report_misuse, name='sam_report_misuse'),
    path('', include('agents.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
