import uuid
from django.db import models


class LLMConfig(models.Model):
    PROVIDER_CHOICES = [
        ('ollama', 'Ollama (local)'),
        ('openai', 'OpenAI'),
        ('opencode', 'OpenCode'),
        ('openai_compatible', 'OpenAI Compatible'),
        ('litellm', 'LiteLLM'),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100)
    provider = models.CharField(max_length=50, choices=PROVIDER_CHOICES, default='ollama')
    model = models.CharField(max_length=200, help_text="ej: llama3, gpt-4, deepseek-chat")
    base_url = models.CharField(max_length=500, blank=True, default='')
    api_key = models.CharField(max_length=500, blank=True, default='')
    temperature = models.FloatField(default=0.7)
    max_tokens = models.IntegerField(default=4096, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Configuración LLM'
        verbose_name_plural = 'Configuraciones LLM'

    def __str__(self):
        return f"{self.name} ({self.provider}/{self.model})"


class ToolConfig(models.Model):
    TOOL_TYPES = [
        ('opencode', 'OpenCode API'),
        ('web_search', 'Búsqueda Web'),
        ('orquestador', 'Ejecutar Crew (Orquestador)'),
        ('custom', 'Personalizado'),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100)
    tool_type = models.CharField(max_length=50, choices=TOOL_TYPES, default='custom')
    description = models.TextField(blank=True, default='')
    config = models.JSONField(default=dict, blank=True,
                              help_text="Configuración adicional en JSON")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Herramienta'
        verbose_name_plural = 'Herramientas'

    def __str__(self):
        return self.name


class AgentConfig(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, help_text="Nombre interno del agente")
    role = models.CharField(max_length=300)
    goal = models.TextField()
    backstory = models.TextField(blank=True, default='')
    llm_config = models.ForeignKey(
        LLMConfig, on_delete=models.SET_NULL, null=True, blank=True,
        help_text="LLM que usará este agente (dejar vacío para usar el default de Ollama)"
    )
    tools = models.ManyToManyField(ToolConfig, blank=True)
    max_iter = models.IntegerField(default=25)
    verbose = models.BooleanField(default=True)
    allow_delegation = models.BooleanField(default=False)
    memory = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Agente'
        verbose_name_plural = 'Agentes'

    def __str__(self):
        return self.name


class TaskConfig(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100)
    description = models.TextField()
    expected_output = models.TextField(blank=True, default='')
    agent = models.ForeignKey(
        AgentConfig, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='tasks'
    )
    tools = models.ManyToManyField(ToolConfig, blank=True)
    context = models.TextField(blank=True, default='',
                               help_text="Contexto adicional para la tarea")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Tarea'
        verbose_name_plural = 'Tareas'

    def __str__(self):
        return self.name


class CrewConfig(models.Model):
    PROCESS_CHOICES = [
        ('sequential', 'Secuencial'),
        ('hierarchical', 'Jerárquico'),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200)
    agents = models.ManyToManyField(AgentConfig, blank=True)
    tasks = models.ManyToManyField(TaskConfig, blank=True)
    process = models.CharField(max_length=20, choices=PROCESS_CHOICES, default='sequential')
    manager_llm = models.ForeignKey(
        LLMConfig, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='managed_crews',
        help_text="LLM del manager (solo para proceso jerárquico)"
    )
    verbose = models.BooleanField(default=True)
    planning = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Configuración de Crew'
        verbose_name_plural = 'Configuraciones de Crew'

    def __str__(self):
        return self.name


class CrewExecution(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pendiente'),
        ('running', 'Ejecutando'),
        ('completed', 'Completado'),
        ('failed', 'Falló'),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    crew_config = models.ForeignKey(CrewConfig, on_delete=models.CASCADE, related_name='executions')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    inputs = models.JSONField(default=dict, blank=True)
    result = models.TextField(blank=True, default='')
    error = models.TextField(blank=True, default='')
    prompt_tokens = models.IntegerField(default=0, help_text='Tokens reales de entrada')
    completion_tokens = models.IntegerField(default=0, help_text='Tokens reales de salida')
    total_tokens = models.IntegerField(default=0, help_text='Tokens totales')
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Ejecución de Crew'
        verbose_name_plural = 'Ejecuciones de Crew'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.crew_config.name} - {self.status} ({self.created_at})"


class ChatSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    crew_config = models.ForeignKey(CrewConfig, on_delete=models.CASCADE, related_name='chats')
    user = models.ForeignKey('auth.User', on_delete=models.CASCADE, null=True, blank=True)
    title = models.CharField(max_length=200, default='Chat')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Sesión de Chat'
        verbose_name_plural = 'Sesiones de Chat'
        ordering = ['-updated_at']

    def __str__(self):
        return f"{self.title} ({self.crew_config.name})"


class ChatMessage(models.Model):
    ROLE_CHOICES = [
        ('user', 'Usuario'),
        ('assistant', 'Asistente'),
    ]
    STATUS_CHOICES = [
        ('pending', 'Pendiente'),
        ('processing', 'Procesando'),
        ('completed', 'Completado'),
        ('error', 'Error'),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(ChatSession, on_delete=models.CASCADE, related_name='messages')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES)
    content = models.TextField(blank=True, default='')
    thinking = models.TextField(blank=True, default='',
                                help_text='Output verbose del agente mientras piensa')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    prompt_tokens = models.IntegerField(default=0, help_text='Tokens reales de entrada')
    completion_tokens = models.IntegerField(default=0, help_text='Tokens reales de salida')
    total_tokens = models.IntegerField(default=0, help_text='Tokens totales')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Mensaje de Chat'
        verbose_name_plural = 'Mensajes de Chat'
        ordering = ['created_at']

    def __str__(self):
        return f"[{self.role}] {self.content[:60] or self.status}"


class UsageLog(models.Model):
    """Registro de uso del sistema: tokens, usuario, endpoint, cache."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey('auth.User', on_delete=models.SET_NULL, null=True, blank=True)
    sam_user_id = models.CharField(max_length=100, blank=True, default='',
                                   help_text="ID del usuario en SAM")
    endpoint = models.CharField(max_length=200)
    crew_name = models.CharField(max_length=200, blank=True, default='')
    execution = models.ForeignKey(CrewExecution, on_delete=models.SET_NULL, null=True, blank=True)
    prompt_tokens = models.IntegerField(default=0)
    completion_tokens = models.IntegerField(default=0)
    total_tokens = models.IntegerField(default=0)
    duration_ms = models.IntegerField(default=0)
    cached = models.BooleanField(default=False, help_text="Si se usó respuesta en caché")
    ip_address = models.GenericIPAddressField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Registro de Uso'
        verbose_name_plural = 'Registros de Uso'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'created_at']),
            models.Index(fields=['sam_user_id', 'created_at']),
        ]

    def __str__(self):
        return f"{self.user or self.sam_user_id} - {self.endpoint} - {self.total_tokens}tokens"


class ResponseCache(models.Model):
    """Caché de respuestas para evitar reprocesar inputs idénticos."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    input_hash = models.CharField(max_length=64, unique=True, db_index=True,
                                  help_text="SHA-256 del input JSON")
    crew_config = models.ForeignKey(CrewConfig, on_delete=models.CASCADE)
    endpoint = models.CharField(max_length=50, help_text="execute o chat")
    response = models.TextField()
    prompt_tokens = models.IntegerField(default=0)
    completion_tokens = models.IntegerField(default=0)
    total_tokens = models.IntegerField(default=0)
    hits = models.IntegerField(default=1, help_text="Veces que se ha usado esta caché")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Caché de Respuesta'
        verbose_name_plural = 'Cachés de Respuestas'
        indexes = [
            models.Index(fields=['input_hash', 'crew_config', 'endpoint']),
        ]

    def __str__(self):
        return f"{self.crew_config.name} - {self.input_hash[:12]}... ({self.hits} hits)"


class SAMConfig(models.Model):
    """Configuración de integración con SAM (sistema de cursos)."""
    enabled = models.BooleanField(default=False, verbose_name='Activar integración SAM')
    api_url = models.URLField(max_length=500, blank=True, default='',
                              help_text="URL base de la API de SAM")
    api_key = models.CharField(max_length=500, blank=True, default='',
                                help_text="API Key compartida con SAM")
    validate_endpoint = models.CharField(max_length=200, blank=True, default='/api/validar-usuario/',
                                         help_text="Endpoint para validar usuario en SAM")
    sync_frequency = models.IntegerField(default=3600,
                                         help_text="Frecuencia de sync en segundos")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Configuración SAM'
        verbose_name_plural = 'Configuración SAM'

    def __str__(self):
        return f"SAM: {'Activo' if self.enabled else 'Inactivo'}"


class SAMAbuseReport(models.Model):
    """Reporte de mal uso enviado a SAM."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    usuario = models.ForeignKey('auth.User', on_delete=models.SET_NULL, null=True, blank=True)
    sam_user_id = models.CharField(max_length=100)
    motivo = models.TextField(help_text="Razón del reporte")
    uso = models.ForeignKey(UsageLog, on_delete=models.SET_NULL, null=True, blank=True)
    enviado = models.BooleanField(default=False, help_text="Si ya se envió a SAM")
    enviado_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Reporte de Abuso'
        verbose_name_plural = 'Reportes de Abuso'

    def __str__(self):
        return f"Abuso: {self.sam_user_id} - {self.motivo[:50]}"
