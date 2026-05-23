import httpx
from django.conf import settings


def contar_tokens(texto: str, modelo: str = "") -> int:
    """Cuenta tokens reales usando la API de tokenize de Ollama."""
    model = modelo or settings.OLLAMA_DEFAULT_MODEL
    url = settings.OLLAMA_BASE_URL.rstrip("/") + "/api/tokenize"

    try:
        resp = httpx.post(url, json={"model": model, "content": texto}, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        return data.get("count", len(texto) // 4)
    except Exception:
        return len(texto) // 4  # fallback


def contar_tokens_chat(mensajes: list[dict], modelo: str = "") -> dict:
    """Cuenta tokens de un historial de chat (uso: prompt_tokens).
    Cada mensaje: {"role": "user"/"assistant", "content": "..."}
    """
    texto = "".join(m.get("content", "") for m in mensajes)
    total = contar_tokens(texto, modelo)
    return {"prompt_tokens": total, "completion_tokens": 0, "total_tokens": total}
