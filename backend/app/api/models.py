"""Models and settings API endpoints."""

import os
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, field_validator

from app.core.config import get_settings
from app.llm.factory import list_mistral_models, list_ollama_models

router = APIRouter(prefix="/api", tags=["models"])

ENV_FILE = Path(__file__).resolve().parent.parent.parent / ".env"


class ProviderInfo(BaseModel):
    """Provider information."""

    name: str
    models: list[dict]
    configured: bool


class SettingsUpdate(BaseModel):
    """Settings update payload."""

    llm_provider: str | None = None
    ollama_model: str | None = None
    ollama_embed_model: str | None = None
    mistral_model: str | None = None
    mistral_embed_model: str | None = None
    mistral_api_key: str | None = None

    @field_validator("*")
    @classmethod
    def single_line(cls, value: str | None) -> str | None:
        """A newline would inject extra variables into .env."""
        if value is not None and value.splitlines() not in ([], [value]):
            raise ValueError("must be a single line")
        return value


def update_env_file(updates: dict[str, str]) -> None:
    """Update values in the .env file."""
    if not ENV_FILE.exists():
        ENV_FILE.touch()

    lines = ENV_FILE.read_text().splitlines()
    new_lines = []
    updated_keys = set()

    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in line:
            key = line.split("=", 1)[0].strip()
            # Map lowercase field names to uppercase env names
            env_key = key.upper()
            if env_key in updates:
                new_lines.append(f"{env_key}={updates[env_key]}")
                updated_keys.add(env_key)
                continue
        new_lines.append(line)

    # Add any new keys that weren't in the file
    for key, value in updates.items():
        if key not in updated_keys:
            new_lines.append(f"{key}={value}")

    ENV_FILE.write_text("\n".join(new_lines) + "\n")

    # Clear the settings cache so new values are loaded
    get_settings.cache_clear()


@router.get("/models")
async def list_models():
    """List available models from all providers."""
    settings = get_settings()

    ollama_models = await list_ollama_models()
    mistral_models = list_mistral_models()

    return {
        "providers": [
            {
                "name": "ollama",
                "display_name": "Ollama (Local)",
                "models": ollama_models,
                "configured": True,
                "current_model": settings.ollama_model,
            },
            {
                "name": "mistral",
                "display_name": "Mistral API",
                "models": mistral_models,
                "configured": bool(settings.mistral_api_key),
                "current_model": settings.mistral_model,
            },
        ],
        "active_provider": settings.llm_provider,
    }


@router.get("/models/{provider}")
async def list_provider_models(provider: str):
    """List models for a specific provider."""
    if provider == "ollama":
        models = await list_ollama_models()
    elif provider == "mistral":
        models = list_mistral_models()
    else:
        raise HTTPException(status_code=400, detail="Unknown provider")

    return {"provider": provider, "models": models}


@router.get("/settings")
async def get_settings_endpoint():
    """Get current settings (without sensitive data)."""
    settings = get_settings()
    return {
        "llm_provider": settings.llm_provider,
        "ollama_base_url": settings.ollama_base_url,
        "ollama_model": settings.ollama_model,
        "ollama_embed_model": settings.ollama_embed_model,
        "mistral_model": settings.mistral_model,
        "mistral_embed_model": settings.mistral_embed_model,
        "mistral_configured": bool(settings.mistral_api_key),
        "workspace_dir": settings.workspace_dir,
    }


@router.put("/settings")
async def update_settings_endpoint(payload: SettingsUpdate):
    """Update settings and persist to .env file."""
    updates: dict[str, str] = {}

    if payload.llm_provider is not None:
        if payload.llm_provider not in ("ollama", "mistral"):
            raise HTTPException(
                status_code=400,
                detail="Invalid provider. Use 'ollama' or 'mistral'.",
            )
        updates["LLM_PROVIDER"] = payload.llm_provider

    if payload.ollama_model is not None:
        updates["OLLAMA_MODEL"] = payload.ollama_model

    if payload.ollama_embed_model is not None:
        updates["OLLAMA_EMBED_MODEL"] = payload.ollama_embed_model

    if payload.mistral_model is not None:
        updates["MISTRAL_MODEL"] = payload.mistral_model

    if payload.mistral_embed_model is not None:
        updates["MISTRAL_EMBED_MODEL"] = payload.mistral_embed_model

    if payload.mistral_api_key is not None:
        updates["MISTRAL_API_KEY"] = payload.mistral_api_key

    if not updates:
        raise HTTPException(status_code=400, detail="No settings to update")

    try:
        update_env_file(updates)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update .env: {e}")

    # Return updated settings
    settings = get_settings()
    return {
        "success": True,
        "settings": {
            "llm_provider": settings.llm_provider,
            "ollama_model": settings.ollama_model,
            "ollama_embed_model": settings.ollama_embed_model,
            "mistral_model": settings.mistral_model,
            "mistral_embed_model": settings.mistral_embed_model,
            "mistral_configured": bool(settings.mistral_api_key),
        },
    }


@router.get("/health")
async def health_check():
    """Health check endpoint."""
    settings = get_settings()

    # Check Ollama connection
    ollama_status = "unknown"
    try:
        models = await list_ollama_models()
        ollama_status = "connected" if models else "no_models"
    except Exception:
        ollama_status = "disconnected"

    return {
        "status": "healthy",
        "provider": settings.llm_provider,
        "ollama": ollama_status,
        "mistral_configured": bool(settings.mistral_api_key),
    }
