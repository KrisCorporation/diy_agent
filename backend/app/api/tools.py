"""Tools API endpoints."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.tools.registry import execute_tool, list_tools, tool_requires_approval

router = APIRouter(prefix="/api/tools", tags=["tools"])


class ToolExecuteRequest(BaseModel):
    """Tool execution request."""

    name: str
    arguments: dict = {}
    confirmed: bool = False  # required for sensitive tools


@router.get("/")
async def get_tools():
    """List all available tools."""
    return {"tools": list_tools()}


@router.post("/execute")
async def execute_tool_endpoint(request: ToolExecuteRequest):
    """Execute a tool directly."""
    if tool_requires_approval(request.name) and not request.confirmed:
        raise HTTPException(status_code=403, detail="This tool requires confirmation")
    try:
        result = await execute_tool(request.name, request.arguments)
        return {"success": True, "result": result}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        return {"success": False, "error": str(e)}
