"""Preview diffs for file-modifying tools, without writing anything.

Used by the runner's approval flow: before asking the user, compute the diff
that *would* be applied and a fingerprint of the current file. After the
user approves, verify the file has not changed in between (TOCTOU check).
"""

import difflib
import hashlib
from pathlib import Path
from typing import Any

from app.tools.workspace import resolve_in_workspace

MAX_DIFF_CHARS = 6000
FILE_TOOLS = ("edit_file", "write_file")


def fingerprint(path: Path) -> str | None:
    """SHA256 of a file's content, or None if it does not exist."""
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _diff(path_str: str, before: str, after: str) -> str:
    text = "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=f"a/{path_str}",
            tofile=f"b/{path_str}",
        )
    )
    if not text:
        return "(no change)"
    if len(text) > MAX_DIFF_CHARS:
        text = text[:MAX_DIFF_CHARS] + "\n… [diff tronqué]"
    return text


def preview_call(name: str, args: dict[str, Any]) -> dict[str, Any] | None:
    """Compute a preview for a file-modifying tool. None for other tools.

    Returns {diff, fingerprint, error}. When `error` is set the modification
    is impossible: the model gets the error directly, without an approval
    request.
    """
    if name == "edit_file":
        return _preview_edit(args)
    if name == "write_file":
        return _preview_write(args)
    return None


def _preview_edit(args: dict[str, Any]) -> dict[str, Any]:
    path = args.get("path", "")
    old_text = args.get("old_text", "")
    new_text = args.get("new_text", "")
    try:
        file_path = resolve_in_workspace(path)
    except ValueError as e:
        return {"error": f"Blocked: {e}"}
    if not file_path.is_file():
        return {"error": f"Error: not a file: {path}"}
    content = file_path.read_text()
    count = content.count(old_text)
    if count == 0:
        return {"error": f"Error: old_text not found in {path}"}
    if count > 1:
        return {
            "error": f"Error: old_text appears {count} times in {path}; expected exactly one"
        }
    new_content = content.replace(old_text, new_text, 1)
    return {
        "diff": _diff(path, content, new_content),
        "fingerprint": fingerprint(file_path),
        "error": None,
    }


def _preview_write(args: dict[str, Any]) -> dict[str, Any]:
    path = args.get("path", "")
    content = args.get("content", "")
    try:
        file_path = resolve_in_workspace(path)
    except ValueError as e:
        return {"error": f"Blocked: {e}"}
    before = file_path.read_text() if file_path.is_file() else ""
    return {
        "diff": _diff(path, before, content),
        "fingerprint": fingerprint(file_path),
        "error": None,
    }


def verify_unchanged(name: str, args: dict[str, Any], expected: str | None) -> bool:
    """True if the target file still matches the fingerprint taken at preview."""
    if name not in FILE_TOOLS:
        return True
    try:
        file_path = resolve_in_workspace(args.get("path", ""))
    except ValueError:
        return False
    return fingerprint(file_path) == expected
