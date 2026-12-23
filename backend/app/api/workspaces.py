"""Workspaces API: named folders that group conversations."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.database import Workspace, get_db

router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])


class WorkspaceCreate(BaseModel):
    name: str
    path: str


class WorkspaceUpdate(BaseModel):
    name: str | None = None
    path: str | None = None


def workspace_to_dict(ws: Workspace, db: Session) -> dict:
    from app.db.database import Conversation

    chat_count = (
        db.query(Conversation)
        .filter(Conversation.workspace_id == ws.id)
        .count()
    )
    return {
        "id": ws.id,
        "name": ws.name,
        "path": ws.path,
        "chat_count": chat_count,
        "created_at": ws.created_at.isoformat(),
        "updated_at": ws.updated_at.isoformat(),
    }


@router.get("/")
async def list_workspaces(db: Session = Depends(get_db)):
    """List all workspaces with their chat counts."""
    workspaces = db.query(Workspace).order_by(Workspace.name).all()
    return [workspace_to_dict(ws, db) for ws in workspaces]


@router.post("/")
async def create_workspace(payload: WorkspaceCreate, db: Session = Depends(get_db)):
    """Create a workspace (named folder)."""
    if not payload.name.strip() or not payload.path.strip():
        raise HTTPException(status_code=400, detail="Name and path are required")

    existing = db.query(Workspace).filter(Workspace.name == payload.name).first()
    if existing:
        raise HTTPException(status_code=400, detail="Workspace name already exists")

    ws = Workspace(name=payload.name.strip(), path=payload.path.strip())
    db.add(ws)
    db.commit()
    db.refresh(ws)
    return workspace_to_dict(ws, db)


@router.patch("/{workspace_id}")
async def update_workspace(
    workspace_id: int,
    payload: WorkspaceUpdate,
    db: Session = Depends(get_db),
):
    """Rename a workspace or change its folder path."""
    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found")

    if payload.name is not None:
        existing = (
            db.query(Workspace)
            .filter(Workspace.name == payload.name, Workspace.id != workspace_id)
            .first()
        )
        if existing:
            raise HTTPException(status_code=400, detail="Name already taken")
        ws.name = payload.name.strip()
    if payload.path is not None:
        ws.path = payload.path.strip()

    db.commit()
    db.refresh(ws)
    return workspace_to_dict(ws, db)


@router.delete("/{workspace_id}")
async def delete_workspace(workspace_id: int, db: Session = Depends(get_db)):
    """Delete a workspace. Its conversations are kept but detached."""
    from app.db.database import Conversation

    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found")

    # Detach conversations instead of deleting them
    db.query(Conversation).filter(Conversation.workspace_id == workspace_id).update(
        {"workspace_id": None}
    )
    db.delete(ws)
    db.commit()
    return {"status": "deleted"}
