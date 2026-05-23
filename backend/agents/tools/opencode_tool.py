from crewai.tools import BaseTool
from pydantic import BaseModel, Field
import httpx
from django.conf import settings


class OpenCodeSchema(BaseModel):
    prompt: str = Field(..., description="Instrucción para ejecutar con OpenCode")


class OpenCodeTool(BaseTool):
    name: str = "OpenCode Assistant"
    description: str = (
        "Ejecuta comandos y tareas de desarrollo usando OpenCode. "
        "Útil para programar, depurar, refactorizar código, y ejecutar comandos del sistema."
    )
    args_schema: type[BaseModel] = OpenCodeSchema

    def _run(self, **kwargs) -> str:
        prompt = kwargs["prompt"]
        api_url = settings.OPENCODE_API_URL
        api_key = settings.OPENCODE_API_KEY
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        resp = httpx.post(api_url, json={"prompt": prompt}, headers=headers, timeout=300)
        resp.raise_for_status()
        return resp.text
