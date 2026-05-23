import os
import json
import hashlib
import logging
from .models import CrewConfig, ChatMessage, CrewExecution, ResponseCache
from .executor import execute_crew as _execute_crew, chat_with_crew as _chat_with_crew
from .token_utils import contar_tokens

logger = logging.getLogger(__name__)


def _guardar_cache(crew_id, endpoint, input_data, response, prompt_text=""):
    """Guarda respuesta en caché con tokens reales."""
    try:
        input_h = hashlib.sha256(
            json.dumps(input_data, sort_keys=True).encode()
        ).hexdigest()
        prompt_tokens = contar_tokens(prompt_text)
        completion_tokens = contar_tokens(response)
        ResponseCache.objects.update_or_create(
            input_hash=input_h, crew_config_id=crew_id, endpoint=endpoint,
            defaults={
                'response': response,
                'prompt_tokens': prompt_tokens,
                'completion_tokens': completion_tokens,
                'total_tokens': prompt_tokens + completion_tokens,
            }
        )
    except Exception as e:
        logger.warning("No se pudo guardar caché: %s", e)


def execute_crew_task(execution_id):
    """Ejecuta un crew en background y registra tokens reales."""
    os.environ.setdefault("OPENAI_API_KEY", "sk-no-key-required")
    _execute_crew(execution_id)

    try:
        exec = CrewExecution.objects.get(id=execution_id)
        if exec.result:
            prompt_tokens = contar_tokens(str(exec.inputs))
            completion_tokens = contar_tokens(exec.result)
            exec.prompt_tokens = prompt_tokens
            exec.completion_tokens = completion_tokens
            exec.total_tokens = prompt_tokens + completion_tokens
            exec.save(update_fields=['prompt_tokens', 'completion_tokens', 'total_tokens'])

        # Actualiza UsageLog con tokens reales
        from .models import UsageLog
        logs = UsageLog.objects.filter(execution=exec)
        for log in logs:
            log.prompt_tokens = prompt_tokens if exec.result else 0
            log.completion_tokens = completion_tokens if exec.result else 0
            log.total_tokens = (prompt_tokens if exec.result else 0) + (completion_tokens if exec.result else 0)
            log.duration_ms = exec.duration_ms or 0
            log.save(update_fields=['prompt_tokens', 'completion_tokens', 'total_tokens', 'duration_ms'])
    except Exception as e:
        logger.warning("No se pudo registrar tokens: %s", e)


def chat_crew_task(message_id, crew_id, user_message, history_messages=None):
    """Ejecuta un crew en modo chat en background con tokens reales."""
    os.environ.setdefault("OPENAI_API_KEY", "sk-no-key-required")

    try:
        crew_config = CrewConfig.objects.get(id=crew_id)

        class FakeMsg:
            def __init__(self, role, content):
                self.role = role
                self.content = content

        history = [FakeMsg(m["role"], m["content"]) for m in (history_messages or [])]
        result = _chat_with_crew(crew_config, user_message, history)
        msg = ChatMessage.objects.get(id=message_id)
        msg.content = result
        msg.status = "completed"
        msg.save(update_fields=["content", "status"])

        # Tokens reales vía Ollama
        prompt_text = user_message + " " + " ".join(h.content for h in history)
        prompt_tokens = contar_tokens(prompt_text)
        completion_tokens = contar_tokens(result)
        total_tokens = prompt_tokens + completion_tokens

        msg.prompt_tokens = prompt_tokens
        msg.completion_tokens = completion_tokens
        msg.total_tokens = total_tokens
        msg.save(update_fields=['prompt_tokens', 'completion_tokens', 'total_tokens'])

        # Caché con tokens reales
        input_data = {"message": user_message, "crew": str(crew_id)}
        _guardar_cache(crew_id, "chat", input_data, result, prompt_text=prompt_text)

        # Actualiza UsageLog
        from .models import UsageLog
        UsageLog.objects.filter(
            crew_name=crew_config.name, endpoint='chat',
            created_at__gte=msg.created_at,
        ).update(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )

        session = msg.session
        if session.messages.filter(role="user").count() <= 1:
            session.title = user_message[:80]
            session.save()
    except Exception as e:
        logger.exception("Error en chat_crew_task")
        try:
            msg = ChatMessage.objects.get(id=message_id)
            msg.content = f"Error: {e}"
            msg.status = "error"
            msg.save(update_fields=["content", "status"])
        except Exception:
            pass
