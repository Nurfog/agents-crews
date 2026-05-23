from crewai.tools import BaseTool
from pydantic import BaseModel, Field
from agents.models import CrewConfig, LLMConfig
from agents.executor import build_agent, build_llm, build_task
from crewai import Crew, Process
import json
import os


class EjecutarCrewSchema(BaseModel):
    crew_nombre: str = Field(..., description="Nombre del crew a ejecutar (coincidencia parcial)")
    inputs: str = Field(default="{}", description="Inputs en formato JSON para el crew")
    modelo: str = Field(default="", description=(
        "Modelo a usar (opcional). Nombres disponibles se obtienen de la DB. "
        "Ej: 'llama3.2:3b', 'qwen3:8b', 'qwen3.5:9b', 'granite4.1:8b', 'gemma4:e2b'. "
        "Vacío = usa el modelo default del agente."
    ))


class EjecutarCrewTool(BaseTool):
    name: str = "Ejecutar Crew"
    description: str = (
        "Ejecuta un crew existente por su nombre y devuelve el resultado. "
        "Puedes elegir el modelo según la tarea. "
        "Usa 'llama3.2:3b' para tareas simples/rápidas, "
        "'qwen3:8b' o 'llama3.1:8b' para uso general, "
        "'qwen3.5:9b' para razonamiento profundo, "
        "'granite4.1:8b' para código, "
        "'gemma4:e2b' como alternativa versátil."
    )
    args_schema: type[BaseModel] = EjecutarCrewSchema

    def _run(self, crew_nombre: str, inputs: str = "{}", modelo: str = "") -> str:
        os.environ.setdefault("OPENAI_API_KEY", "sk-no-key-required")

        crews = CrewConfig.objects.filter(name__icontains=crew_nombre)
        if not crews.exists():
            disponibles = list(CrewConfig.objects.values_list("name", flat=True))
            return f"No encontré un crew con nombre '{crew_nombre}'. Disponibles: {', '.join(disponibles)}"

        crew_config = crews.first()

        try:
            inputs_dict = json.loads(inputs) if inputs else {}
        except json.JSONDecodeError:
            inputs_dict = {"tema": inputs}

        # Si se especificó modelo, busca la config en DB
        llm_override = None
        if modelo:
            config = LLMConfig.objects.filter(model__icontains=modelo.strip()).first()
            if config:
                llm_override = build_llm(config)

        agent_map = {}
        agents = []
        for a in crew_config.agents.all():
            agent = build_agent(a)
            if llm_override:
                agent.llm = llm_override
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
            kwargs["manager_llm"] = build_agent(crew_config.manager_llm)

        crew = Crew(**kwargs)
        result = crew.kickoff(inputs=inputs_dict)
        return result.raw if hasattr(result, "raw") else str(result)
