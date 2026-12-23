"""FastAPI main application."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from app.api import agents, chat, files, memory, models, tools, workspaces
from app.core.config import get_settings
from app.db.database import init_db

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    print("Initializing database...")
    init_db()
    print("Database initialized.")

    # Connect MCP servers and register their tools
    from app.tools.mcp_client import init_mcp_tools, close_mcp_tools

    await init_mcp_tools()

    yield

    # Shutdown
    print("Shutting down...")
    await close_mcp_tools()


app = FastAPI(
    title="DIY Agent API",
    description="Multi-agent API with Ollama/Mistral support, MCP tools, and RAG",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def reject_foreign_origins(request: Request, call_next):
    """Refuse state changes coming from another website (CSRF).

    CORS alone does not stop "simple" requests such as a multipart upload.
    """
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin:
        same_origin = origin == f"{request.url.scheme}://{request.headers.get('host')}"
        if not same_origin and origin not in settings.cors_origins_list:
            return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
    return await call_next(request)


# Added last = runs first
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts_list)

# Include routers
app.include_router(chat.router)
app.include_router(agents.router)
app.include_router(models.router)
app.include_router(tools.router)
app.include_router(memory.router)
app.include_router(files.router)
app.include_router(workspaces.router)


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "name": "DIY Agent API",
        "version": "0.1.0",
        "docs": "/docs",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=True,
    )
