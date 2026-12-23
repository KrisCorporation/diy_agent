"""Shared setup: a throwaway database and workspace, set before importing app."""

import os
import tempfile
from pathlib import Path

ROOT = Path(tempfile.mkdtemp(prefix="diy-agent-tests-")).resolve()
WORKSPACE = ROOT / "ws"
WORKSPACE.mkdir()

os.environ["DATABASE_URL"] = f"sqlite:///{ROOT}/test.db"
os.environ["CHROMA_PERSIST_DIRECTORY"] = str(ROOT / "chroma")
os.environ["WORKSPACE_DIR"] = str(WORKSPACE)
os.environ["SANDBOX_ALLOW_NETWORK"] = "false"
os.environ["ALLOWED_HOSTS"] = "localhost,127.0.0.1,testserver"
os.environ["CORS_ORIGINS"] = "http://localhost:5173"
os.environ["LLM_PROVIDER"] = "ollama"
