"""Agents API endpoints."""

import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.database import Agent, get_db

router = APIRouter(prefix="/api/agents", tags=["agents"])


class AgentCreate(BaseModel):
    """Agent creation payload.

    tools: None = every tool (default), [] = no tool, ["a","b"] = those tools.
    """

    name: str
    description: str = ""
    system_prompt: str = ""
    provider: str = "ollama"
    model: str = ""
    temperature: float | None = None  # None = the model's own
    tools: list[str] | None = None
    workspace: str = ""


class AgentUpdate(BaseModel):
    """Agent update payload."""

    name: str | None = None
    description: str | None = None
    system_prompt: str | None = None
    provider: str | None = None
    model: str | None = None
    temperature: float | None = None
    tools: list[str] | None = None
    workspace: str | None = None


class AgentResponse(BaseModel):
    """Agent response payload."""

    id: int
    name: str
    description: str
    system_prompt: str
    provider: str
    model: str
    temperature: float | None
    tools: list[str] | None  # None = every tool, [] = no tool
    workspace: str
    created_at: str
    updated_at: str

    class Config:
        from_attributes = True


def agent_to_response(agent: Agent) -> dict:
    """Convert Agent model to response dict."""
    return {
        "id": agent.id,
        "name": agent.name,
        "description": agent.description,
        "system_prompt": agent.system_prompt,
        "provider": agent.provider,
        "model": agent.model,
        "temperature": agent.temperature,
        "tools": json.loads(agent.tools) if agent.tools else None,
        "workspace": agent.workspace or "",
        "created_at": agent.created_at.isoformat(),
        "updated_at": agent.updated_at.isoformat(),
    }


@router.get("/", response_model=list[AgentResponse])
async def list_agents(db: Session = Depends(get_db)):
    """List all agents."""
    agents = db.query(Agent).all()
    return [agent_to_response(a) for a in agents]


@router.post("/", response_model=AgentResponse)
async def create_agent(payload: AgentCreate, db: Session = Depends(get_db)):
    """Create a new agent."""
    existing = db.query(Agent).filter(Agent.name == payload.name).first()
    if existing:
        raise HTTPException(status_code=400, detail="Agent name already exists")

    agent = Agent(
        name=payload.name,
        description=payload.description,
        system_prompt=payload.system_prompt,
        provider=payload.provider,
        model=payload.model,
        temperature=payload.temperature,
        tools=json.dumps(payload.tools),
        workspace=payload.workspace,
    )
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return agent_to_response(agent)


@router.get("/{agent_id}", response_model=AgentResponse)
async def get_agent(agent_id: int, db: Session = Depends(get_db)):
    """Get an agent by ID."""
    agent = db.query(Agent).filter(Agent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent_to_response(agent)


@router.put("/{agent_id}", response_model=AgentResponse)
async def update_agent(
    agent_id: int, payload: AgentUpdate, db: Session = Depends(get_db)
):
    """Update an agent."""
    agent = db.query(Agent).filter(Agent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    if payload.name is not None:
        agent.name = payload.name
    if payload.description is not None:
        agent.description = payload.description
    if payload.system_prompt is not None:
        agent.system_prompt = payload.system_prompt
    if payload.provider is not None:
        agent.provider = payload.provider
    if payload.model is not None:
        agent.model = payload.model
    if "temperature" in payload.model_fields_set:
        agent.temperature = payload.temperature
    # Distinguish "field absent" (don't change) from explicit null (= every tool)
    # and [] (= no tool) via model_fields_set.
    if "tools" in payload.model_fields_set:
        agent.tools = json.dumps(payload.tools)
    if payload.workspace is not None:
        agent.workspace = payload.workspace

    db.commit()
    db.refresh(agent)
    return agent_to_response(agent)


@router.post("/{agent_id}/duplicate", response_model=AgentResponse)
async def duplicate_agent(agent_id: int, db: Session = Depends(get_db)):
    """Duplicate an agent with a '(copy)' suffix on the name."""
    source = db.query(Agent).filter(Agent.id == agent_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Agent not found")

    # Find a unique name
    base_name = f"{source.name} (copy)"
    name = base_name
    suffix = 2
    while db.query(Agent).filter(Agent.name == name).first():
        name = f"{base_name} {suffix}"
        suffix += 1

    clone = Agent(
        name=name,
        description=source.description,
        system_prompt=source.system_prompt,
        provider=source.provider,
        model=source.model,
        temperature=source.temperature,
        tools=source.tools,
        workspace=source.workspace,
    )
    db.add(clone)
    db.commit()
    db.refresh(clone)
    return agent_to_response(clone)


@router.delete("/{agent_id}")
async def delete_agent(agent_id: int, db: Session = Depends(get_db)):
    """Delete an agent."""
    agent = db.query(Agent).filter(Agent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    db.delete(agent)
    db.commit()
    return {"status": "deleted"}
