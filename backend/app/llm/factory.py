"""LLM Factory for creating chat models based on provider."""

from langchain_core.language_models.chat_models import BaseChatModel

from app.core.config import get_settings


def create_chat_model(
    provider: str | None = None,
    model: str | None = None,
    temperature: float | None = None,
    streaming: bool = True,
    reasoning: bool | None = None,
) -> BaseChatModel:
    """Create a chat model based on the configured provider.

    Args:
        provider: Override provider ("ollama" or "mistral"). Uses settings if None.
        model: Override model name. Uses settings default if None.
        temperature: Model temperature (0.0 - 1.0). None = the model's own.
        streaming: Enable streaming responses.
        reasoning: Enable reasoning/thinking mode (supported models only).
            True separates reasoning into additional_kwargs['reasoning_content'].

    Returns:
        Configured chat model instance.
    """
    settings = get_settings()
    provider = provider or settings.llm_provider

    if provider == "ollama":
        from langchain_ollama import ChatOllama

        # Leave unset options out so Ollama uses the Modelfile values.
        kwargs: dict = {}
        if temperature is not None:
            kwargs["temperature"] = temperature
        if settings.ollama_num_ctx:
            kwargs["num_ctx"] = settings.ollama_num_ctx

        return ChatOllama(
            base_url=settings.ollama_base_url,
            model=model or settings.ollama_model,
            streaming=streaming,
            reasoning=reasoning,
            **kwargs,
        )

    elif provider == "mistral":
        from langchain_mistralai import ChatMistralAI

        if not settings.mistral_api_key:
            raise ValueError(
                "MISTRAL_API_KEY not configured. "
                "Add it to your .env file or switch to Ollama provider."
            )

        llm = ChatMistralAI(
            api_key=settings.mistral_api_key,
            model=model or settings.mistral_model,
            streaming=streaming,
            **({} if temperature is None else {"temperature": temperature}),
        )
        if temperature is None:
            # ChatMistralAI defaults to 0.7 and rejects None at construction.
            # Clearing it afterwards makes _default_params omit the request key,
            # leaving the temperature to the API/model default.
            llm = llm.model_copy(update={"temperature": None})
        return llm

    else:
        raise ValueError(f"Unknown provider: {provider}. Use 'ollama' or 'mistral'.")


def create_embeddings(provider: str | None = None, model: str | None = None):
    """Create an embeddings model based on the configured provider.

    Args:
        provider: Override provider ("ollama" or "mistral"). Uses settings if None.
        model: Override model name. Uses settings default if None.

    Returns:
        Configured embeddings model instance.
    """
    settings = get_settings()
    provider = provider or settings.llm_provider

    if provider == "ollama":
        from langchain_ollama import OllamaEmbeddings

        return OllamaEmbeddings(
            base_url=settings.ollama_base_url,
            model=model or settings.ollama_embed_model,
        )

    elif provider == "mistral":
        from langchain_mistralai import MistralAIEmbeddings

        if not settings.mistral_api_key:
            raise ValueError(
                "MISTRAL_API_KEY not configured. "
                "Add it to your .env file or switch to Ollama provider."
            )

        return MistralAIEmbeddings(
            api_key=settings.mistral_api_key,
            model=model or settings.mistral_embed_model,
        )

    else:
        raise ValueError(f"Unknown provider: {provider}. Use 'ollama' or 'mistral'.")


async def list_ollama_models() -> list[dict]:
    """List available models from Ollama."""
    import httpx

    settings = get_settings()
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(f"{settings.ollama_base_url}/api/tags")
            response.raise_for_status()
            data = response.json()
            return [
                {
                    "name": model["name"],
                    "size": model.get("size", 0),
                    "modified_at": model.get("modified_at", ""),
                }
                for model in data.get("models", [])
            ]
        except httpx.HTTPError:
            return []


MISTRAL_MODELS = [
    {"name": "mistral-large-latest", "description": "Most capable Mistral model"},
    {"name": "mistral-small-latest", "description": "Fast and efficient"},
    {"name": "codestral-latest", "description": "Optimized for code"},
    {"name": "open-mistral-nemo", "description": "Open weights model"},
    {"name": "ministral-8b-latest", "description": "Compact model"},
    {"name": "ministral-3b-latest", "description": "Smallest model"},
]


def list_mistral_models() -> list[dict]:
    """List available Mistral models."""
    return MISTRAL_MODELS
