"""Filesystem browsing endpoints for the workspace folder picker.

Browsing is restricted to the user's home directory tree for safety.
Manual path entry remains possible in the UI for paths outside home.
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/files", tags=["files"])

MAX_DIRS = 200


@router.get("/browse")
async def browse_directory(path: str = ""):
    """List subdirectories of a path (within the home directory tree).

    Args:
        path: Directory to browse. Defaults to the user's home.
    """
    home = Path.home().resolve()
    target = Path(path).expanduser().resolve() if path else home

    # Restrict browsing to the home directory tree
    if target != home and home not in target.parents:
        raise HTTPException(
            status_code=403,
            detail="Browsing is restricted to your home directory",
        )

    if not target.exists():
        raise HTTPException(status_code=404, detail="Directory not found")
    if not target.is_dir():
        raise HTTPException(status_code=400, detail="Not a directory")

    try:
        dirs = sorted(
            (
                d
                for d in target.iterdir()
                if d.is_dir() and not d.name.startswith(".")
            ),
            key=lambda d: d.name.lower(),
        )
    except PermissionError:
        raise HTTPException(status_code=403, detail="Permission denied")

    return {
        "path": str(target),
        "parent": str(target.parent) if target != home else None,
        "is_home": target == home,
        "directories": [
            {"name": d.name, "path": str(d)} for d in dirs[:MAX_DIRS]
        ],
        "truncated": len(dirs) > MAX_DIRS,
    }
