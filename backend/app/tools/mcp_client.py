"""MCP client: connects FastMCP servers and exposes their tools to the agent.

Two kinds of servers:
- In-process (Python FastMCP instances, e.g. sqlite_explorer)
- External, configured in mcp_servers.json:
    - stdio: {"command": "npx", "args": [...]}  (subprocess)
    - HTTP:  {"url": "http://host:port/mcp"}

Uses the official LangChain MCP adapters (langchain.mcp.as_langchain_tool).
External client connections are kept open for the app lifetime (stdio
subprocesses stay alive); in-process servers are reentrant.

Note: langchain.mcp is in beta — the warning is silenced here.
"""

import json
import logging
import warnings
from pathlib import Path

from fastmcp import Client
from langchain_core.tools import BaseTool

from app.tools.registry import clear_mcp_tools, register_mcp_tools

# Silence the beta warning for langchain.mcp (API may change)
from langchain_core._api import LangChainBetaWarning

warnings.filterwarnings("ignore", category=LangChainBetaWarning)

from langchain.mcp import as_langchain_tool

logger = logging.getLogger(__name__)

CONFIG_PATH = Path(__file__).resolve().parent.parent.parent / "mcp_servers.json"

# External client connections kept open for the app lifetime
_clients: dict[str, Client] = {}


def _load_external_config() -> dict:
    """Load external MCP server definitions from mcp_servers.json."""
    if not CONFIG_PATH.exists():
        return {}
    try:
        data = json.loads(CONFIG_PATH.read_text())
        servers = data.get("mcpServers", {})
        # Filter to enabled servers only (keys starting with _ are comments)
        return {
            name: cfg
            for name, cfg in servers.items()
            if not name.startswith("_") and cfg.get("enabled", False)
        }
    except Exception as e:
        logger.error(f"Failed to load {CONFIG_PATH}: {e}")
        return {}


async def _connect_external(name: str, cfg: dict) -> list[BaseTool]:
    """Connect to an external MCP server (stdio or HTTP) and convert tools."""
    if "url" in cfg:
        client = Client(cfg["url"])
    else:
        # stdio: standard MCP config format
        client = Client({
            "mcpServers": {
                name: {
                    "command": cfg["command"],
                    "args": cfg.get("args", []),
                    **({"env": cfg["env"]} if "env" in cfg else {}),
                }
            }
        })

    await client.__aenter__()
    _clients[name] = client

    mcp_tools = await client.list_tools()
    tools = [await as_langchain_tool(t, client) for t in mcp_tools]
    logger.info(f"MCP externe '{name}': {len(tools)} tools: {[t.name for t in tools]}")
    return tools


async def init_mcp_tools() -> None:
    """Connect all configured MCP servers and register their tools."""

    # 1. In-process servers
    from app.mcp_servers.sqlite_explorer import mcp as sqlite_explorer

    try:
        async with Client(sqlite_explorer) as client:
            mcp_tools = await client.list_tools()
            tools = [await as_langchain_tool(t, client) for t in mcp_tools]
        register_mcp_tools(tools, "sqlite", trusted=True)
        logger.info(f"MCP in-process 'sqlite-explorer': {len(tools)} tools")
    except Exception as e:
        logger.error(f"Failed to connect in-process sqlite-explorer: {e}")

    # Agent factory: creating agents is sensitive -> registered untrusted so
    # every call goes through the user-approval flow.
    from app.mcp_servers.agent_factory import mcp as agent_factory

    try:
        async with Client(agent_factory) as client:
            mcp_tools = await client.list_tools()
            tools = [await as_langchain_tool(t, client) for t in mcp_tools]
        register_mcp_tools(tools, "agent_factory", trusted=False)
        logger.info(f"MCP in-process 'agent-factory': {len(tools)} tools (approval required)")
    except Exception as e:
        logger.error(f"Failed to connect in-process agent-factory: {e}")

    # 2. External servers from mcp_servers.json: every call needs approval
    for name, cfg in _load_external_config().items():
        try:
            tools = await _connect_external(name, cfg)
            register_mcp_tools(tools, name, trusted=False)
        except Exception as e:
            logger.error(f"Failed to connect MCP server '{name}': {e}")


async def close_mcp_tools() -> None:
    """Close external MCP client connections (stdio subprocesses)."""
    for name, client in _clients.items():
        try:
            await client.__aexit__(None, None, None)
            logger.info(f"Closed MCP client '{name}'")
        except Exception as e:
            logger.error(f"Error closing MCP client '{name}': {e}")
    _clients.clear()
    clear_mcp_tools()
