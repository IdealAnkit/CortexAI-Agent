from langchain_openai import ChatOpenAI

from app.core.config import Settings


def create_chat_model(
    settings: Settings,
    *,
    temperature: float | None = None,
    model: str | None = None,
    timeout_seconds: float | None = None,
    max_retries: int | None = None,
) -> ChatOpenAI:
    """Create the OpenAI-compatible LangChain chat model for this deployment."""
    if not settings.llm_api_key:
        raise ValueError("LLM_API_KEY is not configured. Add it to backend/.env.")

    return ChatOpenAI(
        api_key=settings.llm_api_key,
        model=model or settings.llm_model,
        base_url=settings.llm_base_url or None,
        temperature=settings.llm_temperature if temperature is None else temperature,
        timeout=settings.llm_timeout_seconds if timeout_seconds is None else timeout_seconds,
        max_retries=max_retries,
    )
