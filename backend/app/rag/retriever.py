import asyncio
import logging
from collections.abc import Callable
from uuid import UUID

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings

from app.core.config import Settings
from app.rag.embeddings import EmbeddingProvider

logger = logging.getLogger(__name__)


class ProviderEmbeddings(Embeddings):
    """Adapts the configurable async embedding provider to LangChain's vector-store API."""

    def __init__(self, provider_factory: Callable[[], EmbeddingProvider]) -> None:
        self._provider_factory = provider_factory

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._embed([text])[0]

    def _embed(self, texts: list[str]) -> list[list[float]]:
        return asyncio.run(self._provider_factory().aembed_documents(texts))


class DocumentRetriever:
    """Retrieves relevant chunks from the persistent Phase 2.1 Chroma collection."""

    def __init__(self, settings: Settings, embedding_factory: Callable[[], EmbeddingProvider]) -> None:
        if settings.search_type.strip().lower() != "similarity":
            raise ValueError("SEARCH_TYPE must be 'similarity' in Phase 2.2.")

        self._vector_store = Chroma(
            collection_name=settings.collection_name,
            persist_directory=settings.chroma_path,
            embedding_function=ProviderEmbeddings(embedding_factory),
        )
        self._collection = self._vector_store._collection
        self._top_k = settings.top_k
        self._minimum_score = settings.min_similarity_score

    async def retrieve(self, question: str, document_ids: list[UUID] | None = None) -> list[Document]:
        if await asyncio.to_thread(self._collection.count) == 0:
            logger.info("No indexed document chunks are available for retrieval.")
            return []

        search_kwargs: dict[str, object] = {"k": self._top_k, "score_threshold": self._minimum_score}
        if document_ids:
            search_kwargs["filter"] = {"document_id": {"$in": [str(document_id) for document_id in document_ids]}}

        retriever = self._vector_store.as_retriever(search_type="similarity_score_threshold", search_kwargs=search_kwargs)
        logger.info("Generating query embedding and searching Chroma selected_documents=%s", len(document_ids or []))
        documents = await asyncio.to_thread(retriever.invoke, question)
        logger.info("Retrieved chunks count=%s", len(documents))
        return documents
