import os
import time
import logging
from datetime import datetime

from django.conf import settings
from django.utils import timezone

from .models import CrewConfig, CrewExecution

logger = logging.getLogger(__name__)


def build_llm(llm_config=None):
    from crewai import LLM

    if llm_config is None:
        return LLM(
            model=f"ollama/{settings.OLLAMA_DEFAULT_MODEL}",
            base_url=settings.OLLAMA_BASE_URL.rstrip("/") + "/v1",
            api_key="ollama",
        )

    provider = llm_config.provider or "ollama"
    model = llm_config.model or settings.OLLAMA_DEFAULT_MODEL
    base_url = (llm_config.base_url or settings.OLLAMA_BASE_URL).rstrip("/") + "/v1"

    return LLM(
        model=f"ollama/{model}",
        base_url=base_url,
        api_key=llm_config.api_key or "ollama",
        temperature=llm_config.temperature,
        max_tokens=llm_config.max_tokens or None,
    )


def build_tool(tool_config):
    from crewai.tools import BaseTool
    from pydantic import BaseModel, Field

    if tool_config.tool_type == "opencode":
        import httpx

        class OpenCodeSchema(BaseModel):
            prompt: str = Field(..., description="Instrucción para ejecutar con OpenCode")

        class OpenCodeTool(BaseTool):
            name: str = tool_config.name
            description: str = tool_config.description or "Ejecuta tareas usando OpenCode"
            args_schema: type[BaseModel] = OpenCodeSchema

            def _run(self, **kwargs) -> str:
                prompt = kwargs["prompt"]
                api_url = tool_config.config.get("api_url") or settings.OPENCODE_API_URL
                api_key = tool_config.config.get("api_key") or settings.OPENCODE_API_KEY
                headers = {"Content-Type": "application/json"}
                if api_key:
                    headers["Authorization"] = f"Bearer {api_key}"
                resp = httpx.post(api_url, json={"prompt": prompt}, headers=headers, timeout=300)
                resp.raise_for_status()
                return resp.text

        return OpenCodeTool()

    if tool_config.tool_type == "orquestador":
        from agents.tools.ejecutar_crew_tool import EjecutarCrewTool
        return EjecutarCrewTool()

    class GenericTool(BaseTool):
        name: str = tool_config.name
        description: str = tool_config.description or f"Herramienta {tool_config.name}"

        def _run(self, **kwargs) -> str:
            return f"Tool {self.name} ejecutada con: {kwargs}"

    return GenericTool()


def build_agent(agent_config):
    from crewai import Agent

    llm = build_llm(agent_config.llm_config) if agent_config.llm_config else None
    tools = [build_tool(t) for t in agent_config.tools.all()]

    return Agent(
        role=agent_config.role,
        goal=agent_config.goal,
        backstory=agent_config.backstory,
        llm=llm,
        tools=tools,
        max_iter=agent_config.max_iter,
        verbose=agent_config.verbose,
        allow_delegation=agent_config.allow_delegation,
        memory=agent_config.memory,
    )


def build_task(task_config, agent_map):
    from crewai import Task

    agent_id_str = str(task_config.agent_id) if task_config.agent_id else None
    agent = agent_map.get(agent_id_str)
    tools = [build_tool(t) for t in task_config.tools.all()] if task_config.tools.exists() else []

    return Task(
        description=task_config.description,
        expected_output=task_config.expected_output or "Resultado de la tarea",
        agent=agent,
        tools=tools,
    )


def execute_crew(execution_id):
    os.environ.setdefault("OPENAI_API_KEY", "sk-no-key-required")
    execution = CrewExecution.objects.get(id=execution_id)
    execution.status = "running"
    execution.started_at = timezone.now()
    execution.save(update_fields=["status", "started_at"])

    start = time.time()
    try:
        crew_config = execution.crew_config
        from crewai import Crew, Process

        agent_map = {}
        agents = []
        for a in crew_config.agents.all():
            agent = build_agent(a)
            agent_map[str(a.id)] = agent
            agents.append(agent)

        tasks = []
        for t in crew_config.tasks.all():
            task = build_task(t, agent_map)
            tasks.append(task)

        process = Process.sequential if crew_config.process == "sequential" else Process.hierarchical

        kwargs = {
            "agents": agents,
            "tasks": tasks,
            "process": process,
            "verbose": crew_config.verbose,
            "planning": False,
        }

        if crew_config.process == "hierarchical" and crew_config.manager_llm:
            kwargs["manager_llm"] = build_llm(crew_config.manager_llm)

        crew = Crew(**kwargs)
        result = crew.kickoff(inputs=execution.inputs)
        execution.result = result.raw if hasattr(result, "raw") else str(result)
        execution.status = "completed"
    except Exception as e:
        logger.exception("Error executing crew %s", crew_config.name)
        execution.error = str(e)
        execution.status = "failed"

    execution.finished_at = timezone.now()
    execution.duration_ms = int((time.time() - start) * 1000)
    execution.save(update_fields=["status", "result", "error", "finished_at", "duration_ms"])
    return execution


def chat_with_crew(crew_config, user_message, history_messages=None):
    """Ejecuta el crew de forma síncrona y devuelve el resultado."""
    from crewai import Crew, Process

    history_messages = history_messages or []
    historial_texto = ""
    for msg in history_messages[-6:]:
        role = "Usuario" if msg.role == "user" else "Asistente"
        historial_texto += f"{role}: {msg.content}\n\n"

    agent_map = {}
    agents = []
    for a in crew_config.agents.all():
        agent = build_agent(a)
        agent_map[str(a.id)] = agent
        agents.append(agent)

    tasks = []
    for t in crew_config.tasks.all():
        task = build_task(t, agent_map)
        tasks.append(task)

    process = Process.sequential if crew_config.process == "sequential" else Process.hierarchical

    kwargs = {
        "agents": agents,
        "tasks": tasks,
        "process": process,
        "verbose": False,
        "planning": False,
    }

    if crew_config.process == "hierarchical" and crew_config.manager_llm:
        kwargs["manager_llm"] = build_llm(crew_config.manager_llm)

    crew = Crew(**kwargs)

    inputs = {
        "tema": user_message,
        "mensaje": user_message,
        "historial": historial_texto.strip(),
        "pregunta": user_message,
    }

    result = crew.kickoff(inputs=inputs)
    return result.raw if hasattr(result, "raw") else str(result)
