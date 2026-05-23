from rest_framework import serializers, viewsets, status
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

import hashlib
import json
from datetime import datetime
from django.db import models as db_models

from .models import (
    LLMConfig, ToolConfig, AgentConfig, TaskConfig,
    CrewConfig, CrewExecution, ChatSession, ChatMessage,
    UsageLog, ResponseCache, SAMConfig, SAMAbuseReport,
)
from .executor import chat_with_crew
from .queue import enqueue
from .tasks import execute_crew_task, chat_crew_task


# ============================================================
# SERIALIZERS
# ============================================================

class CrewSerializer(serializers.ModelSerializer):
    agent_count = serializers.SerializerMethodField()
    task_count = serializers.SerializerMethodField()

    class Meta:
        model = CrewConfig
        fields = ['id', 'name', 'process', 'agent_count', 'task_count', 'created_at']

    def get_agent_count(self, obj): return obj.agents.count()
    def get_task_count(self, obj): return obj.tasks.count()


class ExecutionSerializer(serializers.ModelSerializer):
    class Meta:
        model = CrewExecution
        fields = ['id', 'status', 'inputs', 'result', 'error', 'started_at', 'finished_at', 'duration_ms', 'created_at']
        read_only_fields = ['id', 'status', 'result', 'error', 'started_at', 'finished_at', 'duration_ms']


class ChatMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatMessage
        fields = ['id', 'role', 'content', 'status', 'created_at']


class ChatSessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatSession
        fields = ['id', 'title', 'created_at', 'updated_at']


class ExecuteInputSerializer(serializers.Serializer):
    inputs = serializers.JSONField(default=dict, help_text="Variables para el crew (ej: {\"tema\": \"IA\"})")


class ChatInputSerializer(serializers.Serializer):
    message = serializers.CharField(help_text="Mensaje del usuario")
    session_id = serializers.CharField(required=False, help_text="ID de sesión existente (opcional)")


# ============================================================
# VIEWSETS
# ============================================================

def _input_hash(data: dict) -> str:
    """SHA-256 del input para caché."""
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def _log_usage(request, endpoint, crew_name, execution=None,
               prompt_tokens=0, completion_tokens=0, duration_ms=0, cached=False):
    """Registra uso del sistema."""
    try:
        sam_user = request.META.get('HTTP_X_SAM_USER_ID', '')
        UsageLog.objects.create(
            user=request.user if request.user.is_authenticated else None,
            sam_user_id=sam_user,
            endpoint=endpoint,
            crew_name=crew_name,
            execution=execution,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            duration_ms=duration_ms,
            cached=cached,
            ip_address=request.META.get('REMOTE_ADDR'),
        )
    except Exception:
        pass


def _check_abuse(user, sam_user_id) -> str | None:
    """Verifica si un usuario está haciendo mal uso. Devuelve motivo o None."""
    from datetime import timedelta
    from django.utils import timezone

    # Más de 50 requests en 1 hora
    limite = timezone.now() - timedelta(hours=1)
    count = UsageLog.objects.filter(
        user=user,
        created_at__gte=limite,
    ).count()
    if count > 50:
        return f"Más de 50 requests en 1 hora ({count})"

    # Más de 1000 tokens totales en 1 hora
    total_tokens = UsageLog.objects.filter(
        user=user,
        created_at__gte=limite,
    ).aggregate(t=db_models.Sum('total_tokens')).get('t') or 0
    if total_tokens > 10000:
        return f"Más de 10k tokens en 1 hora ({total_tokens})"

    return None


class CrewViewSet(viewsets.ReadOnlyModelViewSet):
    """Lista y consulta crews disponibles."""
    queryset = CrewConfig.objects.all()
    serializer_class = CrewSerializer
    permission_classes = [IsAuthenticated]

    @action(detail=True, methods=['post'], serializer_class=ExecuteInputSerializer)
    def execute(self, request, pk=None):
        """Ejecuta un crew de forma asíncrona. Devuelve ID de ejecución."""
        crew = self.get_object()
        ser = ExecuteInputSerializer(data=request.data)
        ser.is_valid(raise_exception=True)

        inputs = ser.validated_data['inputs']
        input_h = _input_hash(inputs)

        # Verifica caché
        cached = ResponseCache.objects.filter(
            input_hash=input_h, crew_config=crew, endpoint='execute'
        ).first()
        if cached:
            _log_usage(request, 'execute', crew.name,
                       prompt_tokens=cached.prompt_tokens,
                       completion_tokens=cached.completion_tokens,
                       cached=True)
            cached.hits += 1
            cached.save(update_fields=['hits'])
            return Response({
                'cached': True,
                'result': cached.response,
                'tokens': cached.total_tokens,
            })

        # Verifica abuso
        sam_user = request.META.get('HTTP_X_SAM_USER_ID', '')
        abuso = _check_abuse(request.user, sam_user)
        if abuso:
            SAMAbuseReport.objects.create(
                usuario=request.user if request.user.is_authenticated else None,
                sam_user_id=sam_user, motivo=abuso,
            )
            return Response({'error': f'Uso bloqueado: {abuso}'},
                            status=status.HTTP_429_TOO_MANY_REQUESTS)

        execution = CrewExecution.objects.create(crew_config=crew, inputs=inputs)
        enqueue(execute_crew_task, str(execution.id))
        _log_usage(request, 'execute', crew.name, execution=execution)
        return Response(ExecutionSerializer(execution).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def chat(self, request, pk=None):
        """Envía un mensaje a un crew en modo chat."""
        crew = self.get_object()
        ser = ChatInputSerializer(data=request.data)
        ser.is_valid(raise_exception=True)

        # Verifica abuso
        sam_user = request.META.get('HTTP_X_SAM_USER_ID', '')
        abuso = _check_abuse(request.user, sam_user)
        if abuso:
            SAMAbuseReport.objects.create(
                usuario=request.user if request.user.is_authenticated else None,
                sam_user_id=sam_user, motivo=abuso,
            )
            return Response({'error': f'Uso bloqueado: {abuso}'},
                            status=status.HTTP_429_TOO_MANY_REQUESTS)

        session_id = ser.validated_data.get('session_id')
        if session_id:
            session = ChatSession.objects.get(id=session_id, crew_config=crew)
        else:
            session = ChatSession.objects.create(
                crew_config=crew, user=request.user,
                title=f"API: {ser.validated_data['message'][:50]}"
            )

        msg_text = ser.validated_data['message']
        input_h = _input_hash({'message': msg_text, 'crew': str(crew.id)})
        cached = ResponseCache.objects.filter(
            input_hash=input_h, crew_config=crew, endpoint='chat'
        ).first()
        if cached:
            ChatMessage.objects.create(session=session, role='user', content=msg_text)
            ChatMessage.objects.create(session=session, role='assistant',
                                       content=cached.response, status='completed')
            _log_usage(request, 'chat', crew.name,
                       prompt_tokens=cached.prompt_tokens,
                       completion_tokens=cached.completion_tokens,
                       cached=True)
            cached.hits += 1
            cached.save(update_fields=['hits'])
            return Response({
                'cached': True,
                'result': cached.response,
                'tokens': cached.total_tokens,
                'session_id': str(session.id),
            })

        ChatMessage.objects.create(session=session, role='user', content=msg_text)
        msg = ChatMessage.objects.create(
            session=session, role='assistant', content='', status='processing'
        )

        history = [
            {"role": m.role, "content": m.content}
            for m in session.messages.filter(role="user").all()
        ]
        enqueue(chat_crew_task, str(msg.id), str(crew.id), msg_text, history)

        _log_usage(request, 'chat', crew.name)
        return Response({
            'session_id': str(session.id),
            'message_id': str(msg.id),
            'status': 'processing',
        }, status=status.HTTP_202_ACCEPTED)


class ExecutionViewSet(viewsets.ReadOnlyModelViewSet):
    """Consulta ejecuciones de crews."""
    queryset = CrewExecution.objects.all()
    serializer_class = ExecutionSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ['status', 'crew_config']

    def get_queryset(self):
        qs = super().get_queryset()
        crew_id = self.request.query_params.get('crew')
        if crew_id:
            qs = qs.filter(crew_config_id=crew_id)
        return qs


# ============================================================
# ENDPOINTS ADICIONALES
# ============================================================

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def chat_session_list(request, crew_pk):
    """Lista sesiones de chat de un crew."""
    sessions = ChatSession.objects.filter(crew_config_id=crew_pk, user=request.user)
    return Response(ChatSessionSerializer(sessions, many=True).data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def chat_message_list(request, crew_pk, session_pk):
    """Lista mensajes de una sesión de chat."""
    messages = ChatMessage.objects.filter(session_id=session_pk, session__crew_config_id=crew_pk)
    return Response(ChatMessageSerializer(messages, many=True).data)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def chat_message_detail(request, crew_pk, session_pk, msg_pk):
    """Obtiene un mensaje específico (útil para polling)."""
    msg = ChatMessage.objects.get(id=msg_pk, session_id=session_pk, session__crew_config_id=crew_pk)
    return Response(ChatMessageSerializer(msg).data)


# ============================================================
# ENDPOINTS DE ESTADÍSTICAS Y SAM
# ============================================================

class UsageLogSerializer(serializers.ModelSerializer):
    username = serializers.SerializerMethodField()

    class Meta:
        model = UsageLog
        fields = '__all__'

    def get_username(self, obj):
        return obj.user.username if obj.user else obj.sam_user_id


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def stats_dashboard(request):
    """Estadísticas de uso del sistema."""
    from django.db.models import Count, Sum

    total_requests = UsageLog.objects.count()
    total_tokens = UsageLog.objects.aggregate(s=Sum('total_tokens'))['s'] or 0
    cached_hits = UsageLog.objects.filter(cached=True).count()
    users = UsageLog.objects.values('user__username', 'sam_user_id').distinct().count()

    # Top usuarios
    top_users = (
        UsageLog.objects.values('user__username', 'sam_user_id')
        .annotate(total=Sum('total_tokens'))
        .order_by('-total')[:10]
    )

    # Requests por día (últimos 7)
    from django.utils import timezone
    from datetime import timedelta
    week_ago = timezone.now() - timedelta(days=7)
    daily = (
        UsageLog.objects.filter(created_at__gte=week_ago)
        .extra({'day': "date(created_at)"})
        .values('day')
        .annotate(count=Count('id'), tokens=Sum('total_tokens'))
        .order_by('day')
    )

    return Response({
        'total_requests': total_requests,
        'total_tokens': total_tokens,
        'cached_hits': cached_hits,
        'cache_savings_pct': round(cached_hits / total_requests * 100, 1) if total_requests > 0 else 0,
        'active_users': users,
        'top_users': list(top_users),
        'daily_usage': list(daily),
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def usage_list(request):
    """Lista registros de uso (filtrable por usuario/sam_user)."""
    qs = UsageLog.objects.all()
    user = request.query_params.get('user')
    if user:
        qs = qs.filter(user__username__icontains=user)
    sam = request.query_params.get('sam_user')
    if sam:
        qs = qs.filter(sam_user_id=sam)
    endpoint = request.query_params.get('endpoint')
    if endpoint:
        qs = qs.filter(endpoint=endpoint)

    page = int(request.query_params.get('page', 1))
    size = int(request.query_params.get('size', 50))
    start = (page - 1) * size
    total = qs.count()
    results = qs[start:start + size]

    return Response({
        'total': total,
        'page': page,
        'results': UsageLogSerializer(results, many=True).data,
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def sam_sync_user(request):
    """SAM notifica información de un usuario o sincroniza datos."""
    sam_user_id = request.data.get('user_id') or request.META.get('HTTP_X_SAM_USER_ID')
    if not sam_user_id:
        return Response({'error': 'user_id requerido'}, status=400)

    # SAM envía info que guardamos localmente como referencia
    from django.contrib.auth import get_user_model
    User = get_user_model()
    username = f"sam_{sam_user_id}"
    user, created = User.objects.get_or_create(
        username=username,
        defaults={'email': request.data.get('email', f'{sam_user_id}@sam.local')}
    )
    return Response({
        'status': 'synced',
        'user_id': str(user.id),
        'username': user.username,
        'created': created,
    })


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def sam_report_misuse(request):
    """SAM reporta mal uso de un usuario para que lo bloqueemos."""
    sam_user_id = request.data.get('user_id') or request.META.get('HTTP_X_SAM_USER_ID')
    motivo = request.data.get('motivo', 'Reportado por SAM')

    report = SAMAbuseReport.objects.create(
        sam_user_id=sam_user_id, motivo=motivo, enviado=False,
    )

    # Busca usuario local
    from django.contrib.auth import get_user_model
    User = get_user_model()
    user = User.objects.filter(username=f"sam_{sam_user_id}").first()
    if user:
        report.usuario = user
        report.save(update_fields=['usuario'])

    return Response({
        'status': 'reported',
        'report_id': str(report.id),
        'action': 'monitoring',  # Podría ser 'blocked' si queremos bloquear
    })


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def sam_health(request):
    """Endpoint de healthcheck para SAM."""
    config = SAMConfig.objects.first()
    return Response({
        'status': 'ok',
        'version': '1.0',
        'sam_enabled': config.enabled if config else False,
        'total_requests_today': UsageLog.objects.filter(
            created_at__date=datetime.now().date()
        ).count(),
    })
