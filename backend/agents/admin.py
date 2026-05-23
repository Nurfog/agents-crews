from django.contrib import admin
from .models import (LLMConfig, ToolConfig, AgentConfig, TaskConfig,
                     CrewConfig, CrewExecution, UsageLog, ResponseCache,
                     SAMConfig, SAMAbuseReport, ChatSession, ChatMessage)


@admin.register(LLMConfig)
class LLMConfigAdmin(admin.ModelAdmin):
    list_display = ['name', 'provider', 'model', 'base_url']
    list_filter = ['provider']


@admin.register(ToolConfig)
class ToolConfigAdmin(admin.ModelAdmin):
    list_display = ['name', 'tool_type']
    list_filter = ['tool_type']


@admin.register(AgentConfig)
class AgentConfigAdmin(admin.ModelAdmin):
    list_display = ['name', 'role', 'llm_config', 'max_iter']
    list_filter = ['verbose', 'allow_delegation']
    filter_horizontal = ['tools']


@admin.register(TaskConfig)
class TaskConfigAdmin(admin.ModelAdmin):
    list_display = ['name', 'agent']
    filter_horizontal = ['tools']


class TaskInline(admin.TabularInline):
    model = CrewConfig.tasks.through
    extra = 1


class AgentInline(admin.TabularInline):
    model = CrewConfig.agents.through
    extra = 1


@admin.register(CrewConfig)
class CrewConfigAdmin(admin.ModelAdmin):
    list_display = ['name', 'process', 'verbose', 'created_at']
    list_filter = ['process']
    filter_horizontal = ['agents', 'tasks']


@admin.register(CrewExecution)
class CrewExecutionAdmin(admin.ModelAdmin):
    list_display = ['crew_config', 'status', 'created_at', 'duration_ms']
    list_filter = ['status']
    readonly_fields = ['started_at', 'finished_at', 'duration_ms', 'result']


@admin.register(UsageLog)
class UsageLogAdmin(admin.ModelAdmin):
    list_display = ['user', 'sam_user_id', 'endpoint', 'total_tokens', 'cached', 'created_at']
    list_filter = ['endpoint', 'cached', 'created_at']
    search_fields = ['user__username', 'sam_user_id']
    date_hierarchy = 'created_at'


@admin.register(ResponseCache)
class ResponseCacheAdmin(admin.ModelAdmin):
    list_display = ['crew_config', 'hits', 'total_tokens', 'created_at']
    list_filter = ['crew_config']


@admin.register(SAMConfig)
class SAMConfigAdmin(admin.ModelAdmin):
    list_display = ['enabled', 'api_url', 'sync_frequency']
    fieldsets = [
        ('Estado', {'fields': ['enabled']}),
        ('Conexión', {'fields': ['api_url', 'api_key']}),
        ('Endpoints', {'fields': ['validate_endpoint']}),
        ('Sincronización', {'fields': ['sync_frequency']}),
    ]


@admin.register(SAMAbuseReport)
class SAMAbuseReportAdmin(admin.ModelAdmin):
    list_display = ['sam_user_id', 'motivo', 'enviado', 'created_at']
    list_filter = ['enviado', 'created_at']


@admin.register(ChatSession)
class ChatSessionAdmin(admin.ModelAdmin):
    list_display = ['title', 'crew_config', 'user', 'created_at']
    list_filter = ['crew_config']


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ['role', 'status', 'created_at', 'content_preview']
    list_filter = ['role', 'status']

    def content_preview(self, obj):
        return obj.content[:80] if obj.content else '-'
    content_preview.short_description = 'Contenido'
