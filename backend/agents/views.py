import json
from django.shortcuts import render, get_object_or_404, redirect
from django.http import HttpResponse, JsonResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST

from .models import LLMConfig, ToolConfig, AgentConfig, TaskConfig, CrewConfig, CrewExecution, ChatSession, ChatMessage
from .executor import execute_crew, chat_with_crew
from .queue import enqueue
from .tasks import execute_crew_task, chat_crew_task


@login_required
def index(request):
    crews = CrewConfig.objects.all().prefetch_related("agents", "tasks")
    return render(request, "agents/index.html", {"crews": crews})


@login_required
def crew_detail(request, pk):
    crew = get_object_or_404(CrewConfig.objects.prefetch_related(
        "agents", "tasks", "executions"
    ), pk=pk)
    return render(request, "agents/crew_detail.html", {"crew": crew})


@login_required
def crew_create(request):
    agents = AgentConfig.objects.all()
    tasks = TaskConfig.objects.all()
    llms = LLMConfig.objects.all()
    if request.method == "POST":
        name = request.POST.get("name")
        process = request.POST.get("process", "sequential")
        agent_ids = request.POST.getlist("agents")
        task_ids = request.POST.getlist("tasks")
        manager_llm_id = request.POST.get("manager_llm") or None
        verbose = request.POST.get("verbose") == "on"
        planning = request.POST.get("planning") == "on"

        crew = CrewConfig.objects.create(
            name=name, process=process, verbose=verbose, planning=planning,
            manager_llm_id=manager_llm_id,
        )
        crew.agents.set(agent_ids)
        crew.tasks.set(task_ids)

        if request.headers.get("HX-Request"):
            return redirect("crew_detail", pk=crew.id)
        return redirect("index")

    return render(request, "agents/crew_form.html", {
        "agents": agents, "tasks": tasks, "llms": llms, "crew": None,
    })


@login_required
def crew_edit(request, pk):
    crew = get_object_or_404(CrewConfig, pk=pk)
    agents = AgentConfig.objects.all()
    tasks = TaskConfig.objects.all()
    llms = LLMConfig.objects.all()
    if request.method == "POST":
        crew.name = request.POST.get("name", crew.name)
        crew.process = request.POST.get("process", crew.process)
        manager_llm_id = request.POST.get("manager_llm") or None
        crew.manager_llm_id = manager_llm_id
        crew.verbose = request.POST.get("verbose") == "on"
        crew.planning = request.POST.get("planning") == "on"
        crew.save()
        crew.agents.set(request.POST.getlist("agents"))
        crew.tasks.set(request.POST.getlist("tasks"))

        if request.headers.get("HX-Request"):
            return redirect("crew_detail", pk=crew.id)
        return redirect("index")

    return render(request, "agents/crew_form.html", {
        "crew": crew, "agents": agents, "tasks": tasks, "llms": llms,
        "selected_agents": list(crew.agents.values_list("id", flat=True)),
        "selected_tasks": list(crew.tasks.values_list("id", flat=True)),
    })


@login_required
@require_POST
def crew_delete(request, pk):
    crew = get_object_or_404(CrewConfig, pk=pk)
    crew.delete()
    return redirect("index")


@login_required
@require_POST
def crew_run(request, pk):
    crew = get_object_or_404(CrewConfig, pk=pk)
    try:
        inputs = json.loads(request.POST.get("inputs", "{}"))
    except json.JSONDecodeError:
        inputs = {}
    execution = CrewExecution.objects.create(crew_config=crew, inputs=inputs)
    # Encola en cola FIFO (1 tarea a la vez → no satura VRAM)
    enqueue(execute_crew, execution.id)
    return render(request, "agents/_execution_result.html", {"execution": execution})


@login_required
def execution_poll(request, pk):
    execution = get_object_or_404(CrewExecution, pk=pk)
    return render(request, "agents/_execution_result.html", {"execution": execution})


@login_required
def execution_detail(request, pk):
    execution = get_object_or_404(CrewExecution, pk=pk)
    return render(request, "agents/_execution_result.html", {"execution": execution})


@login_required
def agent_list(request):
    agents = AgentConfig.objects.all()
    return render(request, "agents/agent_list.html", {"agents": agents})


@login_required
def agent_create(request):
    llms = LLMConfig.objects.all()
    tools = ToolConfig.objects.all()
    if request.method == "POST":
        agent = AgentConfig.objects.create(
            name=request.POST["name"],
            role=request.POST["role"],
            goal=request.POST["goal"],
            backstory=request.POST.get("backstory", ""),
            llm_config_id=request.POST.get("llm_config") or None,
            max_iter=int(request.POST.get("max_iter", 25)),
            verbose=request.POST.get("verbose") == "on",
            allow_delegation=request.POST.get("allow_delegation") == "on",
            memory=request.POST.get("memory") == "on",
        )
        agent.tools.set(request.POST.getlist("tools"))
        return redirect("agent_list")
    return render(request, "agents/agent_form.html", {"llms": llms, "tools": tools, "agent": None, "selected_tools": []})


@login_required
def task_list(request):
    tasks = TaskConfig.objects.select_related("agent").all()
    return render(request, "agents/task_list.html", {"tasks": tasks})


@login_required
def task_create(request):
    agents = AgentConfig.objects.all()
    tools = ToolConfig.objects.all()
    if request.method == "POST":
        task = TaskConfig.objects.create(
            name=request.POST["name"],
            description=request.POST["description"],
            expected_output=request.POST.get("expected_output", ""),
            agent_id=request.POST.get("agent") or None,
            context=request.POST.get("context", ""),
        )
        task.tools.set(request.POST.getlist("tools"))
        return redirect("task_list")
    return render(request, "agents/task_form.html", {"agents": agents, "tools": tools, "task": None, "selected_tools": []})


@login_required
def llm_list(request):
    llms = LLMConfig.objects.all()
    return render(request, "agents/llm_list.html", {"llms": llms})


@login_required
def llm_create(request):
    if request.method == "POST":
        LLMConfig.objects.create(
            name=request.POST["name"],
            provider=request.POST["provider"],
            model=request.POST["model"],
            base_url=request.POST.get("base_url", ""),
            api_key=request.POST.get("api_key", ""),
            temperature=float(request.POST.get("temperature", 0.7)),
            max_tokens=int(request.POST.get("max_tokens", 4096)) or None,
        )
        return redirect("llm_list")
    return render(request, "agents/llm_form.html", {"llm": None})


@login_required
def tool_list(request):
    tools = ToolConfig.objects.all()
    return render(request, "agents/tool_list.html", {"tools": tools})


@login_required
def tool_create(request):
    if request.method == "POST":
        config = {}
        config_raw = request.POST.get("config", "{}")
        try:
            config = json.loads(config_raw)
        except json.JSONDecodeError:
            pass
        ToolConfig.objects.create(
            name=request.POST["name"],
            tool_type=request.POST["tool_type"],
            description=request.POST.get("description", ""),
            config=config,
        )
        return redirect("tool_list")
    return render(request, "agents/tool_form.html", {"tool": None})


@login_required
def tool_edit(request, pk):
    tool = get_object_or_404(ToolConfig, pk=pk)
    if request.method == "POST":
        config = {}
        config_raw = request.POST.get("config", "{}")
        try:
            config = json.loads(config_raw)
        except json.JSONDecodeError:
            pass
        tool.name = request.POST.get("name", tool.name)
        tool.tool_type = request.POST.get("tool_type", tool.tool_type)
        tool.description = request.POST.get("description", "")
        tool.config = config
        tool.save()
        return redirect("tool_list")
    config_json = json.dumps(tool.config, indent=2) if tool.config else "{}"
    return render(request, "agents/tool_form.html", {"tool": tool, "config_json": config_json})


@login_required
@require_POST
def tool_delete(request, pk):
    tool = get_object_or_404(ToolConfig, pk=pk)
    tool.delete()
    return redirect("tool_list")


@login_required
def llm_edit(request, pk):
    llm = get_object_or_404(LLMConfig, pk=pk)
    if request.method == "POST":
        llm.name = request.POST.get("name", llm.name)
        llm.provider = request.POST.get("provider", llm.provider)
        llm.model = request.POST.get("model", llm.model)
        llm.base_url = request.POST.get("base_url", "")
        llm.api_key = request.POST.get("api_key", "")
        llm.temperature = float(request.POST.get("temperature", 0.7))
        llm.max_tokens = int(request.POST.get("max_tokens", 4096)) or None
        llm.save()
        return redirect("llm_list")
    return render(request, "agents/llm_form.html", {"llm": llm})


@login_required
@require_POST
def llm_delete(request, pk):
    llm = get_object_or_404(LLMConfig, pk=pk)
    llm.delete()
    return redirect("llm_list")


@login_required
def agent_edit(request, pk):
    agent = get_object_or_404(AgentConfig, pk=pk)
    llms = LLMConfig.objects.all()
    tools = ToolConfig.objects.all()
    if request.method == "POST":
        agent.name = request.POST.get("name", agent.name)
        agent.role = request.POST.get("role", agent.role)
        agent.goal = request.POST.get("goal", agent.goal)
        agent.backstory = request.POST.get("backstory", "")
        agent.llm_config_id = request.POST.get("llm_config") or None
        agent.max_iter = int(request.POST.get("max_iter", 25))
        agent.verbose = request.POST.get("verbose") == "on"
        agent.allow_delegation = request.POST.get("allow_delegation") == "on"
        agent.memory = request.POST.get("memory") == "on"
        agent.save()
        agent.tools.set(request.POST.getlist("tools"))
        return redirect("agent_list")
    return render(request, "agents/agent_form.html", {
        "agent": agent, "llms": llms, "tools": tools,
        "selected_tools": list(agent.tools.values_list("id", flat=True)),
    })


@login_required
@require_POST
def agent_delete(request, pk):
    agent = get_object_or_404(AgentConfig, pk=pk)
    agent.delete()
    return redirect("agent_list")


@login_required
def task_edit(request, pk):
    task = get_object_or_404(TaskConfig, pk=pk)
    agents = AgentConfig.objects.all()
    tools = ToolConfig.objects.all()
    if request.method == "POST":
        task.name = request.POST.get("name", task.name)
        task.description = request.POST.get("description", task.description)
        task.expected_output = request.POST.get("expected_output", "")
        task.agent_id = request.POST.get("agent") or None
        task.context = request.POST.get("context", "")
        task.save()
        task.tools.set(request.POST.getlist("tools"))
        return redirect("task_list")
    return render(request, "agents/task_form.html", {
        "task": task, "agents": agents, "tools": tools,
        "selected_tools": list(task.tools.values_list("id", flat=True)),
    })


@login_required
@require_POST
def task_delete(request, pk):
    task = get_object_or_404(TaskConfig, pk=pk)
    task.delete()
    return redirect("task_list")


@login_required
def crew_chat(request, pk, session_pk=None):
    crew = get_object_or_404(CrewConfig, pk=pk)
    if session_pk:
        session = get_object_or_404(ChatSession, id=session_pk, crew_config=crew)
    else:
        session = ChatSession.objects.filter(crew_config=crew, user=request.user).last()
        if not session:
            session = ChatSession.objects.create(crew_config=crew, user=request.user, title=f"Chat con {crew.name}")
    sessions = ChatSession.objects.filter(crew_config=crew, user=request.user)
    return render(request, "agents/crew_chat.html", {
        "crew": crew, "session": session, "sessions": sessions,
    })


@login_required
@require_POST
def chat_send(request, pk, session_pk):
    crew = get_object_or_404(CrewConfig, pk=pk)
    session = get_object_or_404(ChatSession, id=session_pk, crew_config=crew)
    message_text = request.POST.get("message", "").strip()
    if not message_text:
        return HttpResponse(status=204)

    # Guarda el mensaje del usuario
    ChatMessage.objects.create(session=session, role="user", content=message_text)

    # Crea mensaje del asistente como "processing" y encola en la cola FIFO
    msg = ChatMessage.objects.create(
        session=session, role="assistant", content="",
        status="processing", thinking="⏳ Encolado...\n"
    )
    history = [
        {"role": m.role, "content": m.content}
        for m in session.messages.filter(role="user").all()
    ]
    enqueue(chat_crew_task, str(msg.id), str(crew.id), message_text, history)

    return render(request, "agents/_chat_messages.html", {"session": session, "crew": crew})


@login_required
def chat_message_poll(request, pk, session_pk, msg_pk):
    session = get_object_or_404(ChatSession, id=session_pk, crew_config_id=pk)
    msg = get_object_or_404(ChatMessage, id=msg_pk, session=session)
    return render(request, "agents/_chat_message.html", {"msg": msg, "crew_pk": pk, "session_pk": session_pk})


@login_required
def chat_session_new(request, pk):
    crew = get_object_or_404(CrewConfig, pk=pk)
    session = ChatSession.objects.create(crew_config=crew, user=request.user, title="Nuevo chat")
    return redirect("crew_chat_session", pk=crew.id, session_pk=session.id)


@login_required
def orquestador(request):
    """Redirige al chat del orquestador."""
    from .models import CrewConfig
    crew = CrewConfig.objects.filter(name__icontains="orquestador").first()
    if not crew:
        return redirect("index")
    session = ChatSession.objects.filter(crew_config=crew, user=request.user).last()
    if not session:
        session = ChatSession.objects.create(crew_config=crew, user=request.user, title="Chat con Orquestador")
    return redirect("crew_chat_session", pk=crew.id, session_pk=session.id)
