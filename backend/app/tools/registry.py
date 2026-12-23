"""Tool registry for local and MCP tools."""

import logging
from datetime import datetime
from typing import Any

from langchain_core.tools import BaseTool, tool

from app.tools.calculator import evaluate
from app.tools.preview import apply_edit, read_exact
from app.tools.workspace import (
    get_workspace,
    missing_workspace_error,
    resolve_in_workspace,
    run_bash_in_workspace,
)

logger = logging.getLogger(__name__)

MAX_FILE_CHARS = 100_000
MAX_LISTED_FILES = 100


# ---------------------------------------------------------------------------
# Local tools
# ---------------------------------------------------------------------------

@tool
def get_current_time() -> str:
    """Get the current date and time. Useful for knowing what time it is."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@tool
def calculate(expression: str) -> str:
    """Evaluate a mathematical expression.

    Args:
        expression: A math expression like '2 + 2 * 3' or 'sqrt(16) + 5'
    """
    try:
        return str(evaluate(expression))
    except Exception as e:
        return f"Error: {e}"


@tool
def get_weather(city: str) -> str:
    """Get the current weather for a city (simulated data for demo).

    Args:
        city: The name of the city
    """
    weather_data = {
        "paris": "Sunny, 22°C",
        "london": "Cloudy, 15°C",
        "new york": "Rainy, 18°C",
        "tokyo": "Clear, 25°C",
    }
    return weather_data.get(city.lower(), f"Weather data not available for {city}")


@tool
def bash(command: str) -> str:
    """Execute a bash command INSIDE the workspace directory. REQUIRES USER APPROVAL.

    The command runs sandboxed: only the workspace is writable, the home
    directory is not readable and the network is disabled by default.

    Args:
        command: The bash command to execute (e.g. 'ls -la', 'cat file.txt')
    """
    try:
        return run_bash_in_workspace(command)
    except Exception as e:
        return f"Error: {e}"


@tool
def read_file(path: str) -> str:
    """Read a text file from the workspace directory.

    Args:
        path: File path relative to the workspace root (e.g. 'src/main.py')
    """
    try:
        file_path = resolve_in_workspace(path)
        if not file_path.is_file():
            return f"Error: not a file: {path}"
        with file_path.open() as f:
            content = f.read(MAX_FILE_CHARS + 1)
        if len(content) > MAX_FILE_CHARS:
            return content[:MAX_FILE_CHARS] + "\n[truncated]"
        return content
    except ValueError as e:
        return f"Blocked: {e}"
    except Exception as e:
        return f"Error reading file: {e}"


@tool
def write_file(path: str, content: str) -> str:
    """Write content to a file in the workspace directory. REQUIRES USER APPROVAL.

    Args:
        path: File path relative to the workspace root (e.g. 'notes.md')
        content: The text content to write
    """
    try:
        file_path = resolve_in_workspace(path)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, newline="")
        return f"Wrote {len(content)} characters to {path}"
    except ValueError as e:
        return f"Blocked: {e}"
    except Exception as e:
        return f"Error writing file: {e}"


@tool
def edit_file(path: str, old_text: str, new_text: str) -> str:
    """Replace exactly one occurrence of old_text with new_text in a workspace file. REQUIRES USER APPROVAL.

    Args:
        path: File path relative to the workspace root (e.g. 'src/main.py')
        old_text: The text to replace — must appear exactly once in the file
        new_text: The replacement text
    """
    try:
        file_path = resolve_in_workspace(path)
        if not file_path.is_file():
            return f"Error: not a file: {path}"
        content = read_exact(file_path)
        try:
            new_content = apply_edit(content, path, old_text, new_text)
        except ValueError as e:
            return str(e)
        file_path.write_text(new_content, newline="")
        return f"Edited {path}"
    except ValueError as e:
        return f"Blocked: {e}"
    except Exception as e:
        return f"Error editing file: {e}"


@tool
def delegate(task: str, context: str = "", agent: str = "") -> str:
    """Delegate a focused sub-task to a sub-agent that works independently and reports back.

    IMPORTANT: when the user's request matches a specialist agent's domain
    (listed in your instructions), you MUST call this tool with that
    specialist's name in `agent` BEFORE answering, instead of answering yourself.

    Use this to isolate a sub-problem (research, analysis, file exploration)
    so the main agent stays focused. The sub-agent cannot delegate further.

    Args:
        task: The precise sub-task to delegate (be specific)
        context: Optional background information for the sub-agent
        agent: Optional name of a specialist agent to handle the task (see the
            specialist agents listed in your instructions). Leave empty for a
            generic read-only sub-agent.
    """
    # Intercepted by the runner, which runs a nested agent loop and streams
    # the sub-agent's events. This body only runs if executed directly.
    return "Error: 'delegate' is only available during an agent run"


@tool
def list_files(path: str = ".", pattern: str = "*") -> str:
    """List files in the workspace directory.

    Args:
        path: Directory relative to workspace root (default: '.')
        pattern: Glob pattern to filter (default: '*', e.g. '*.py')
    """
    try:
        workspace = get_workspace()
        if not workspace.is_dir():
            return missing_workspace_error(workspace)
        dir_path = resolve_in_workspace(path)
        if not dir_path.is_dir():
            return f"Error: not a directory: {path}"
        # A pattern such as '../*' must not list outside the workspace
        files = sorted(
            f for f in dir_path.glob(pattern)
            if f.resolve().is_relative_to(workspace)
        )
        if not files:
            return f"(no files matching '{pattern}' in {path} — workspace: {workspace})"
        return "\n".join(
            f"{'d' if f.is_dir() else 'f'} {f.relative_to(dir_path)}"
            for f in files[:MAX_LISTED_FILES]
        )
    except ValueError as e:
        return f"Blocked: {e}"
    except Exception as e:
        return f"Error listing files: {e}"


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------

_local_tools: list[BaseTool] = [
    get_current_time,
    calculate,
    get_weather,
    bash,
    read_file,
    write_file,
    edit_file,
    delegate,
    list_files,
]
_mcp_tools: list[BaseTool] = []

# Tools that require explicit user approval before execution
_requires_approval: set[str] = {"bash", "write_file", "edit_file"}


def tool_requires_approval(name: str) -> bool:
    return name in _requires_approval


def register_mcp_tools(tools: list[BaseTool], server: str, trusted: bool) -> None:
    """Add the tools of one MCP server.

    A name already taken is prefixed with the server name. Tools of untrusted
    (external) servers require user approval.
    """
    taken = {t.name for t in get_available_tools()}
    for t in tools:
        if t.name in taken:
            new_name = f"{server}_{t.name}"
            logger.warning(f"Tool '{t.name}' already exists, renamed '{new_name}'")
            t = t.model_copy(update={"name": new_name})
        taken.add(t.name)
        _mcp_tools.append(t)
        if not trusted:
            _requires_approval.add(t.name)


def clear_mcp_tools() -> None:
    for t in _mcp_tools:
        _requires_approval.discard(t.name)
    _mcp_tools.clear()


def get_available_tools() -> list[BaseTool]:
    return [*_local_tools, *_mcp_tools]


def _normalize_result(result: Any) -> Any:
    """Extract the text of MCP content blocks [{'type': 'text', ...}]."""
    if isinstance(result, list) and result and isinstance(result[0], dict):
        texts = [
            block["text"]
            for block in result
            if block.get("type") == "text" and "text" in block
        ]
        if texts:
            return "\n".join(texts)
    return result


async def execute_tool(name: str, arguments: dict[str, Any]) -> Any:
    """Execute a tool by name.

    ainvoke runs synchronous tools in a worker thread (with a copy of the
    context, hence the right workspace), so the event loop is never blocked.
    """
    for t in get_available_tools():
        if t.name == name:
            return _normalize_result(await t.ainvoke(arguments))
    raise ValueError(f"Tool not found: {name}")


def _schema_to_dict(args_schema: Any) -> dict:
    if isinstance(args_schema, dict):
        return args_schema
    if hasattr(args_schema, "model_json_schema"):
        return args_schema.model_json_schema()
    return {}


def list_tools() -> list[dict]:
    """List all available tools with their schemas."""
    return [
        {
            "name": t.name,
            "description": t.description,
            "source": source,
            "schema": _schema_to_dict(t.args_schema),
            "requires_approval": tool_requires_approval(t.name),
        }
        for source, tools in (("local", _local_tools), ("mcp", _mcp_tools))
        for t in tools
    ]
