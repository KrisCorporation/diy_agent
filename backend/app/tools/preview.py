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

MAX_DIFF_CHARS = 50_000
FILE_TOOLS = ("edit_file", "write_file")


def fingerprint(path: Path) -> str | None:
    """SHA256 of a file's content, or None if it does not exist."""
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_exact(path: Path) -> str:
    """Read a text file without translating its line endings."""
    with path.open(newline="") as f:
        return f.read()


def apply_edit(content: str, path: str, old_text: str, new_text: str) -> str:
    """Content after the edit. Shared by the preview and the edit_file tool.

    Raises:
        ValueError: If old_text is empty, absent or present more than once.
    """
    if not old_text:
        raise ValueError("Error: old_text is empty")

    # Prefer an exact match, including in files with mixed line endings. The
    # model sees LF (read_file translates), so try CRLF only as a fallback.
    count = content.count(old_text)
    crlf_fallback = (
        count == 0 and "\r\n" in content and "\r\n" not in old_text
    )
    if crlf_fallback:
        old_text = old_text.replace("\n", "\r\n")
        count = content.count(old_text)
    if count == 0:
        raise ValueError(f"Error: old_text not found in {path}")
    if count > 1:
        raise ValueError(
            f"Error: old_text appears {count} times in {path}; expected exactly one"
        )

    # Keep a uniform CRLF file uniform, but do not rewrite the local LF style
    # of an exact match in a mixed-file edit.
    bare_lf = "\n" in content.replace("\r\n", "")
    if "\r\n" in content and (crlf_fallback or not bare_lf):
        new_text = new_text.replace("\r\n", "\n").replace("\n", "\r\n")
    return content.replace(old_text, new_text, 1)


def _diff(path_str: str, before: str, after: str) -> str:
    lines = difflib.unified_diff(
        before.splitlines(keepends=True),
        after.splitlines(keepends=True),
        fromfile=f"a/{path_str}",
        tofile=f"b/{path_str}",
    )
    # A last line without newline would be glued to the next diff line
    text = "".join(
        (
            line
            if line.endswith(("\n", "\r"))
            else f"{line}\n\\ No newline at end of file\n"
        )
        for line in lines
    )
    if not text:
        return "(no change)"
    if len(text) > MAX_DIFF_CHARS:
        hidden = text[MAX_DIFF_CHARS:].count("\n")
        text = (
            text[:MAX_DIFF_CHARS]
            + f"\n… [diff tronqué : {hidden} lignes non affichées]"
        )
    return text


def preview_call(name: str, args: dict[str, Any]) -> dict[str, Any] | None:
    """Compute a preview for a file-modifying tool. None for other tools.

    Returns {diff, fingerprint, error}. When `error` is set the modification
    is impossible: the model gets the error directly, without an approval
    request.
    """
    if name not in FILE_TOOLS:
        return None
    needed = (
        ("path", "content")
        if name == "write_file"
        else ("path", "old_text", "new_text")
    )
    invalid = [k for k in needed if not isinstance(args.get(k), str)]
    if invalid or not args["path"]:
        missing = ", ".join(invalid) or "path"
        return {"error": f"Error: missing or invalid argument: {missing}"}
    try:
        return _preview(name, args)
    except ValueError as e:  # from apply_edit, already worded for the model
        message = str(e)
        error = message if message.startswith("Error") else f"Blocked: {message}"
        return {"error": error}
    except (OSError, RuntimeError) as e:
        return {"error": f"Error: cannot preview {args['path']}: {e}"}


def _preview(name: str, args: dict[str, Any]) -> dict[str, Any]:
    path = args["path"]
    file_path = resolve_in_workspace(path)
    exists = file_path.is_file()
    if not exists and (name == "edit_file" or file_path.exists()):
        return {"error": f"Error: not a file: {path}"}

    # One read: the fingerprint and the diff describe the same bytes
    data = file_path.read_bytes() if exists else b""
    note = ""
    try:
        before = data.decode()
    except UnicodeDecodeError:
        if name == "edit_file":
            return {"error": f"Error: not a text file: {path}"}
        before = ""
        note = f"# Le fichier binaire existant ({len(data)} octets) sera remplacé\n"

    after = (
        args["content"] if name == "write_file"
        else apply_edit(before, path, args["old_text"], args["new_text"])
    )
    return {
        "diff": note + _diff(path, before, after),
        "fingerprint": hashlib.sha256(data).hexdigest() if exists else None,
        "error": None,
    }


def verify_unchanged(name: str, args: dict[str, Any], expected: str | None) -> bool:
    """True if the target file still matches the fingerprint taken at preview."""
    if name not in FILE_TOOLS:
        return True
    try:
        file_path = resolve_in_workspace(args.get("path", ""))
        return fingerprint(file_path) == expected
    except (ValueError, OSError, RuntimeError):
        return False
