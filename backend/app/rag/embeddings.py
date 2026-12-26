import logging
from typing import Protocol

from huggingface_hub import AsyncInferenceClient
from langchain_openai import OpenAIEmbeddings

from app.core.config import Settings

logger = logging.getLogger(__name__)


class EmbeddingProvider(Protocol):
    async def aembed_documents(self, texts: list[str]) -> list[list[float]]: ...


class HuggingFaceInferenceEmbeddings:
    """Embedding adapter for Hugging Face Inference Providers."""

    def __init__(self, *, model: str, api_key: str, timeout: float) -> None:
        self._client = AsyncInferenceClient(
            model=model,
            provider="hf-inference",
            api_key=api_key,
            timeout=timeout,
        )

    async def aembed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        try:
            embeddings = await self._client.feature_extraction(texts)
        except Exception as exc:
            raise RuntimeError(
                "Hugging Face embedding request failed. Verify EMBEDDING_MODEL, "
                "the token permissions, and Inference Provider availability."
            ) from exc

        vectors = embeddings.tolist() if hasattr(embeddings, "tolist") else embeddings
        if not isinstance(vectors, list) or not all(isinstance(vector, list) for vector in vectors):
            raise RuntimeError("Hugging Face returned an invalid embedding response.")

        return [[float(value) for value in vector] for vector in vectors]


def create_embedding_provider(settings: Settings) -> EmbeddingProvider:
    provider = settings.embedding_provider.strip().lower()
    api_key = settings.embedding_api_key or settings.llm_api_key
    if not api_key:
        raise ValueError("EMBEDDING_API_KEY or LLM_API_KEY must be configured for embeddings.")

    if provider == "openai":
        return OpenAIEmbeddings(
            model=settings.embedding_model,
            api_key=api_key,
            base_url=settings.embedding_base_url or settings.llm_base_url or None,
            # Send plain text in small groups: Gemini does not accept token lists or more than 100 texts.
            check_embedding_ctx_length=False,
            chunk_size=100,
        )

    if provider in {"huggingface", "huggingface_api", "hf-inference", "hf_inference"}:
        if settings.embedding_base_url:
            logger.info(
                "EMBEDDING_BASE_URL is ignored for huggingface_api; "
                "the Hugging Face client routes requests to hf-inference."
            )
        return HuggingFaceInferenceEmbeddings(
            model=settings.embedding_model,
            api_key=api_key,
            timeout=float(settings.llm_timeout_seconds),
        )

    raise ValueError(
        f"Unsupported EMBEDDING_PROVIDER '{settings.embedding_provider}'. "
        "Configure 'openai' or 'huggingface_api', or add a provider adapter."
    )
