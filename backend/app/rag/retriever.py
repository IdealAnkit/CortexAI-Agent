import asyncio
import logging
from collections.abc import Callable
from uuid import UUID

from langchain_core.documents import Document

from app.core.config import Settings
from app.rag.embeddings import EmbeddingProvider
from app.rag.vectordb import PgVectorStore

logger = logging.getLogger(__name__)


class DocumentRetriever:
    """Finds the chunks of a visitor's own documents that best match a question."""

    def __init__(self, settings: Settings, embedding_factory: Callable[[], EmbeddingProvider], vector_store: PgVectorStore) -> None:
        if settings.search_type.strip().lower() != "similarity":
            raise ValueError("SEARCH_TYPE must be 'similarity'.")
        self._embedding_factory = embedding_factory
        self._vector_store = vector_store
        self._top_k = settings.top_k
        self._minimum_score = settings.min_similarity_score

    async def retrieve(self, visitor_id: UUID, question: str, document_ids: list[UUID] | None = None) -> list[Document]:
        if not await asyncio.to_thread(self._vector_store.has_documents, visitor_id):
            logger.info("This visitor has no indexed documents.")
            return []
        [embedding] = await self._embedding_factory().aembed_documents([question])
        documents = await asyncio.to_thread(
            self._vector_store.search, visitor_id, embedding, self._top_k, self._minimum_score, document_ids
        )
        logger.info("Retrieved chunks count=%s", len(documents))
        return documents
