"""Agent factory MCP server: create specialist agents, with user approval.

Registered as untrusted in mcp_client.py, so `create_agent` automatically
requires user approval through the existing approval flow (the user reviews
the proposed agent config and approves/denies before anything is written).
"""

from fastmcp import FastMCP

from app.db.database import Agent, SessionLocal

mcp = FastMCP("agent-factory")


@mcp.tool
def create_agent(
    name: str,
    description: str,
    system_prompt: str = "",
    provider: str = "ollama",
    model: str = "",
    workspace: str = "",
) -> str:
    """Create a new specialist agent. REQUIRES USER APPROVAL.

    Use this when the user asks to add a new specialized agent. The user will
    review and approve the configuration before the agent is created.

    Args:
        name: Unique agent name (e.g. 'CodeExpert'). Used to route/delegate to it.
        description: What this agent specializes in — the router and the main
            agent use it to decide when to delegate to this agent. Be specific.
        system_prompt: Instructions for the agent.
        provider: 'ollama' or 'mistral'.
        model: Model name (empty = follow the global default).
        workspace: Default workspace folder for its file/bash tools (empty = global).
    """
    name = (name or "").strip()
    description = (description or "").strip()
    if not name:
        return "Error: 'name' is required"
    if not description:
        return "Error: 'description' is required (it drives routing/delegation)"
    if provider not in ("ollama", "mistral"):
        return f"Error: provider must be 'ollama' or 'mistral', got '{provider}'"

    with SessionLocal() as db:
        if db.query(Agent).filter(Agent.name == name).first():
            return f"Error: an agent named '{name}' already exists"
        agent = Agent(
            name=name,
            description=description,
            system_prompt=system_prompt,
            provider=provider,
            model=model,
            workspace=workspace,
            tools="null",  # every tool by default
        )
        db.add(agent)
        db.commit()
        db.refresh(agent)
        return f"Created agent '{name}' (id={agent.id}). It now appears in routing and delegation."
