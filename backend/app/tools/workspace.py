"""Workspace: the folder the agent's file and bash tools are confined to.

- File tools go through resolve_in_workspace().
- Bash commands run under sandbox_exec.py (Landlock + seccomp).
"""

import os
import signal
import subprocess
import sys
import tempfile
from contextvars import ContextVar
from pathlib import Path

from app.core.config import get_settings

SANDBOX_EXEC = Path(__file__).with_name("sandbox_exec.py")
MAX_OUTPUT = 20_000

# Per-request workspace override. Set by the runner at the start of each
# turn; tools read it via get_workspace(). Task-local in asyncio, so
# concurrent conversations each see their own workspace.
_workspace_override: ContextVar[str | None] = ContextVar(
    "workspace_override", default=None
)


def set_workspace(path: str | None) -> None:
    """Set the workspace override for the current async context."""
    _workspace_override.set(path or None)


def get_workspace() -> Path:
    """Get the effective workspace: request override > global config.

    Does NOT create the directory: a typo'd path should surface as an
    error, not silently become an empty workspace.
    """
    path = _workspace_override.get() or get_settings().workspace_dir
    return Path(path).expanduser().resolve()


def resolve_in_workspace(relative_path: str) -> Path:
    """Resolve a path inside the workspace, following symlinks.

    Raises:
        ValueError: If the path escapes the workspace.
    """
    workspace = get_workspace()
    candidate = (workspace / relative_path).resolve()

    if not candidate.is_relative_to(workspace):
        raise ValueError(
            f"Path '{relative_path}' escapes the workspace ({workspace})"
        )
    return candidate


def missing_workspace_error(workspace: Path) -> str:
    return (
        f"Error: workspace does not exist: {workspace}\n"
        "Set a valid workspace folder (click the folder icon in the chat header)."
    )


def run_bash_in_workspace(command: str, timeout: int = 30) -> str:
    """Execute a bash command confined to the workspace."""
    workspace = get_workspace()
    if not workspace.is_dir():
        return missing_workspace_error(workspace)

    allow_network = "1" if get_settings().sandbox_allow_network else "0"

    with tempfile.TemporaryDirectory(prefix="agent-") as tmpdir:
        # Clean environment: the server's variables (keys...) are not inherited
        env = {
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "HOME": tmpdir,
            "TMPDIR": tmpdir,
            "LANG": os.environ.get("LANG", "C.UTF-8"),
        }
        process = subprocess.Popen(
            [sys.executable, "-I", str(SANDBOX_EXEC),
             str(workspace), tmpdir, allow_network, command],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
            env=env,
            start_new_session=True,
        )
        def kill_group() -> None:
            # The whole group, background children included
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            kill_group()
            process.communicate()
            return f"Error: command timed out after {timeout}s"
        finally:
            kill_group()

    output = stdout
    if stderr:
        output += f"\n[stderr]\n{stderr}"
    if process.returncode != 0:
        output += f"\n[exit code: {process.returncode}]"
    return output.strip()[:MAX_OUTPUT] or "(no output)"
