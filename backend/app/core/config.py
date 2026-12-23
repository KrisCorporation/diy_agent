"""Application configuration using Pydantic Settings."""

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM Provider
    llm_provider: Literal["ollama", "mistral"] = "ollama"

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    ollama_embed_model: str = "nomic-embed-text"
    # Context window override. Empty/None = read from the model's Modelfile.
    ollama_num_ctx: int | None = None

    @field_validator("ollama_num_ctx", mode="before")
    @classmethod
    def _empty_num_ctx_to_none(cls, v: Any) -> Any:
        # OLLAMA_NUM_CTX= (empty) in .env must mean "unset", not a parse error
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return v

    # Mistral
    mistral_api_key: str = ""
    mistral_model: str = "mistral-small-latest"
    mistral_embed_model: str = "mistral-embed"

    # Server
    host: str = "127.0.0.1"
    port: int = 8000
    # Accepted Host headers (protects against DNS rebinding)
    allowed_hosts: str = "localhost,127.0.0.1"

    # Database
    database_url: str = f"sqlite:///{BASE_DIR}/data/diy_agent.db"

    # ChromaDB
    chroma_persist_directory: str = str(BASE_DIR / "data" / "chroma")

    # Workspace: folder the agent's bash/file tools are restricted to.
    workspace_dir: str = str(BASE_DIR / "workspace")
    # Let sandboxed bash commands use the network
    sandbox_allow_network: bool = False

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse CORS origins string into a list."""
        return [origin.strip() for origin in self.cors_origins.split(",")]

    @property
    def allowed_hosts_list(self) -> list[str]:
        return [host.strip() for host in self.allowed_hosts.split(",")]

    @property
    def active_model(self) -> str:
        """Get the active LLM model based on provider."""
        return self.ollama_model if self.llm_provider == "ollama" else self.mistral_model

    @property
    def active_embed_model(self) -> str:
        """Get the active embedding model based on provider."""
        return (
            self.ollama_embed_model
            if self.llm_provider == "ollama"
            else self.mistral_embed_model
        )


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
