"""Agent loop: stream the LLM, execute its tool calls, stream again."""

import json
import time
import uuid
from typing import Any, AsyncGenerator

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)

from app.agents.think import ThinkSplitter
from app.llm.context import (
    compute_budget,
    estimate_tool_schemas_tokens,
    fit_messages_to_budget,
    messages_tokens,
)
from app.llm.factory import create_chat_model
from app.tools.approval import create_approval, wait_for_approval
from app.tools.preview import preview_call, verify_unchanged
from app.tools.registry import (
    execute_tool,
    get_available_tools,
    tool_requires_approval,
)
from app.tools.workspace import set_workspace

# Max iterations to prevent infinite tool loops
MAX_TOOL_ITERATIONS = 10
# Max characters of a tool result sent back to the LLM
MAX_RESULT_CHARS = 20_000

# Sub-agent delegation
DELEGATE_TOOL = "delegate"
MAX_DEPTH = 1  # sub-agents cannot delegate further
SUBAGENT_SYSTEM_PROMPT = (
    "You are a focused sub-agent. Complete the specific sub-task given to you "
    "using the available read-only tools, then report your findings concisely. "
    "You cannot delegate further."
)
# Read-only toolset for sub-agents (no bash / write / edit)
SUBAGENT_TOOL_NAMES = [
    "read_file",
    "list_files",
    "calculate",
    "get_current_time",
    "get_weather",
]


def _collect_tool_call(pending: dict[Any, dict], chunk: dict) -> None:
    """Accumulate one streamed tool call fragment."""
    # index can be None with some Ollama models - use id as fallback
    key = chunk.get("index")
    if key is None:
        key = chunk.get("id") or "default"
    call = pending.setdefault(key, {"name": "", "id": "", "args": ""})
    if chunk.get("name"):
        call["name"] = chunk["name"]
    if chunk.get("id"):
        call["id"] = chunk["id"]
    call["args"] += chunk.get("args") or ""


def _parse_args(raw: str) -> dict:
    try:
        args = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return {}
    return args if isinstance(args, dict) else {}


async def run_agent_stream(
    message: str,
    provider: str,
    model: str = "",
    system_prompt: str = "",
    history: list[BaseMessage] | None = None,
    tool_names: list[str] | None = None,
    temperature: float | None = None,
    reasoning: bool | None = None,
    workspace: str = "",
    context_window: int | None = None,
    depth: int = 0,
    available_agents: dict[str, dict[str, Any]] | None = None,
) -> AsyncGenerator[dict[str, Any], None]:
    """Run the agent, yielding events as they happen.

    Events: token, reasoning, tool_call, approval_request, tool_result,
    usage, subagent_start, subagent_event, subagent_end, error.
    tool_names: None = every tool, [] = no tool.
    context_window: when set, the conversation is truncated to fit the model's
    context window (whole turns, tool call/result pairs kept together).
    depth: delegation depth; at MAX_DEPTH the delegate tool is unavailable.
    """
    try:
        set_workspace(workspace)
        llm = create_chat_model(
            provider=provider,
            model=model or None,
            temperature=temperature,
            streaming=True,
            reasoning=reasoning,
        )

        tools = get_available_tools()
        if tool_names is not None:
            tools = [t for t in tools if t.name in tool_names]
        # At max depth, a sub-agent cannot delegate further
        if depth >= MAX_DEPTH:
            tools = [t for t in tools if t.name != DELEGATE_TOOL]
        allowed = {t.name for t in tools}
        if tools:
            llm = llm.bind_tools(tools)

        # The system message is never truncated: its tokens are already
        # subtracted from the budget. Only conversation messages are fitted.
        system_messages: list[BaseMessage] = (
            [SystemMessage(content=system_prompt)] if system_prompt else []
        )
        conversation: list[BaseMessage] = [
            *(history or []),
            HumanMessage(content=message),
        ]

        budget = 0
        tools_tokens = 0
        if context_window:
            tools_tokens = estimate_tool_schemas_tokens(tools)
            budget = compute_budget(
                context_window,
                system_prompt=system_prompt,
                tool_schemas_tokens=tools_tokens,
            )

        # Totals for the whole turn: every "usage" event carries them
        dropped_turns = shortened_tools = 0

        for _ in range(MAX_TOOL_ITERATIONS):
            # Fit the conversation into the context budget before each call.
            # Tool results accumulate during the turn, so this runs every loop.
            if context_window:
                conversation, truncated = fit_messages_to_budget(conversation, budget)
                if truncated["oversized"]:
                    yield {
                        "type": "error",
                        "message": (
                            "Message trop grand pour la fenêtre de contexte "
                            f"({context_window} tokens). Réduis ta demande."
                        ),
                    }
                    return
                dropped_turns += truncated["dropped_turns"]
                shortened_tools += truncated["shortened_tools"]

            messages = system_messages + conversation

            if context_window:
                # Estimate the FULL prompt (system + tools + conversation) so the
                # "before" figure is comparable to the real "after" input_tokens.
                yield {
                    "type": "usage",
                    "phase": "before",
                    "context_window": context_window,
                    "budget": budget,
                    "estimated_input_tokens": messages_tokens(messages) + tools_tokens,
                    "dropped_turns": dropped_turns,
                    "shortened_tools": shortened_tools,
                }

            answer = ""
            splitter = ThinkSplitter()
            pending: dict[Any, dict] = {}
            real_usage: dict[str, Any] | None = None

            async for chunk in llm.astream(messages):
                native = chunk.additional_kwargs.get("reasoning_content")
                if native:
                    yield {"type": "reasoning", "content": native}

                if chunk.content:
                    for kind, text in splitter.feed(chunk.content):
                        if kind == "token":
                            answer += text
                        yield {"type": kind, "content": text}

                for fragment in getattr(chunk, "tool_call_chunks", None) or []:
                    _collect_tool_call(pending, fragment)

                usage_meta = getattr(chunk, "usage_metadata", None)
                if usage_meta:
                    real_usage = usage_meta

            for kind, text in splitter.flush():
                if kind == "token":
                    answer += text
                yield {"type": kind, "content": text}

            if context_window and real_usage:
                yield {
                    "type": "usage",
                    "phase": "after",
                    "context_window": context_window,
                    "input_tokens": real_usage.get("input_tokens"),
                    "output_tokens": real_usage.get("output_tokens"),
                    "total_tokens": real_usage.get("total_tokens"),
                    "dropped_turns": dropped_turns,
                    "shortened_tools": shortened_tools,
                }

            tool_calls = [
                {
                    "name": c["name"],
                    "args": _parse_args(c["args"]),
                    "id": c["id"] or uuid.uuid4().hex[:9],
                }
                for c in pending.values()
                if c["name"]
            ]
            if not tool_calls:
                return

            conversation.append(AIMessage(content=answer, tool_calls=tool_calls))

            for call in tool_calls:
                # Sub-agent delegation: run a nested agent loop and stream its
                # events (wrapped with the subagent_id) so the UI can render a
                # live nested trace. The result is fed back to the parent.
                if call["name"] == DELEGATE_TOOL:
                    if call["name"] not in allowed:
                        result = f"Error: tool not available: {DELEGATE_TOOL} (max depth reached)"
                        yield {
                            "type": "tool_result",
                            "name": call["name"],
                            "result": result,
                            "id": call["id"],
                            "denied": False,
                        }
                        conversation.append(
                            ToolMessage(content=result, tool_call_id=call["id"])
                        )
                        continue

                    subagent_id = uuid.uuid4().hex[:9]
                    task = str(call["args"].get("task", ""))
                    sub_context = str(call["args"].get("context", ""))
                    target_name = str(call["args"].get("agent", "")).strip()
                    sub_started = time.time()

                    # Target a named specialist agent, or fall back to the
                    # generic read-only sub-agent.
                    target = (available_agents or {}).get(target_name) if target_name else None
                    if target:
                        sub_system = target.get("system_prompt") or SUBAGENT_SYSTEM_PROMPT
                        sub_tools = target.get("tools")  # None=all, []=none, list
                        sub_provider = target.get("provider") or provider
                        sub_model = target.get("model") or model
                        sub_temperature = target.get("temperature", temperature)
                        sub_workspace = target.get("workspace") or workspace
                        sub_agent_name = target_name
                    else:
                        sub_system = SUBAGENT_SYSTEM_PROMPT + (
                            f"\n\nContext:\n{sub_context}" if sub_context else ""
                        )
                        sub_tools = SUBAGENT_TOOL_NAMES
                        sub_provider = provider
                        sub_model = model
                        sub_temperature = temperature
                        sub_workspace = workspace
                        sub_agent_name = target_name or None

                    yield {
                        "type": "subagent_start",
                        "subagent_id": subagent_id,
                        "task": task,
                        "id": call["id"],
                        "agent_name": sub_agent_name,
                    }
                    sub_result = ""
                    async for ev in run_agent_stream(
                        message=task or sub_context,
                        provider=sub_provider,
                        model=sub_model,
                        system_prompt=sub_system,
                        tool_names=sub_tools,
                        temperature=sub_temperature,
                        reasoning=reasoning,
                        workspace=sub_workspace,
                        context_window=context_window,
                        depth=depth + 1,
                        available_agents=available_agents,
                    ):
                        if ev["type"] == "token":
                            sub_result += ev["content"]
                        elif ev["type"] == "error":
                            sub_result = f"Sub-agent error: {ev['message']}"
                        yield {
                            "type": "subagent_event",
                            "subagent_id": subagent_id,
                            "event": ev,
                        }
                    result = sub_result.strip() or "(no result)"
                    yield {
                        "type": "subagent_end",
                        "subagent_id": subagent_id,
                        "result": result,
                        "duration_ms": int((time.time() - sub_started) * 1000),
                    }
                    conversation.append(
                        ToolMessage(
                            content=result[:MAX_RESULT_CHARS], tool_call_id=call["id"]
                        )
                    )
                    continue

                yield {"type": "tool_call", **call}
                denied = False
                result: Any = None
                run_tool = True

                if call["name"] not in allowed:
                    # The model may invent a call to a disabled tool
                    result = f"Error: tool not available: {call['name']}"
                    run_tool = False
                elif tool_requires_approval(call["name"]):
                    preview = preview_call(call["name"], call["args"])
                    if preview and preview.get("error"):
                        # Impossible modification: tell the model directly,
                        # without asking for an approval.
                        result = preview["error"]
                        run_tool = False
                    else:
                        approval = create_approval(
                            tool_name=call["name"],
                            args=call["args"],
                            tool_call_id=call["id"],
                        )
                        if preview:
                            approval.fingerprint = preview.get("fingerprint")
                        event = {
                            "type": "approval_request",
                            "approval_id": approval.id,
                            **call,
                        }
                        if preview and preview.get("diff"):
                            event["diff"] = preview["diff"]
                        yield event
                        denied = not await wait_for_approval(approval)
                        if not denied and preview and not verify_unchanged(
                            call["name"], call["args"], approval.fingerprint
                        ):
                            result = (
                                "Error: file changed between preview and approval; "
                                "write refused"
                            )
                            denied = True
                            run_tool = False

                if run_tool:
                    if denied:
                        result = "Denied by user"
                    else:
                        try:
                            result = await execute_tool(call["name"], call["args"])
                        except Exception as e:
                            result = f"Error executing tool: {e}"

                if isinstance(result, (dict, list)):
                    result = json.dumps(result, default=str)
                result = str(result)[:MAX_RESULT_CHARS]

                yield {
                    "type": "tool_result",
                    "name": call["name"],
                    "result": result,
                    "id": call["id"],
                    "denied": denied,
                }
                conversation.append(ToolMessage(content=result, tool_call_id=call["id"]))

        yield {
            "type": "token",
            "content": f"\n\n_Stopped after {MAX_TOOL_ITERATIONS} tool iterations._",
        }

    except Exception as e:
        yield {"type": "error", "message": str(e)}
