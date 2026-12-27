import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from app.rag.embeddings import EmbeddingProvider
from app.rag.loader import PDFLoader
from app.rag.splitter import DocumentSplitter
from app.rag.vectordb import PgVectorStore

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IndexingResult:
    pages: int
    chunks: int


class DocumentIndexer:
    def __init__(self, loader: PDFLoader, splitter: DocumentSplitter, embedding_factory: Callable[[], EmbeddingProvider], vector_store: PgVectorStore, max_chunks: int) -> None:
        self._loader = loader
        self._splitter = splitter
        self._embedding_factory = embedding_factory
        self._vector_store = vector_store
        self._max_chunks = max_chunks

    async def index(self, document_id: UUID, file_path: Path, original_filename: str) -> IndexingResult:
        logger.info("Loading PDF document_id=%s", document_id)
        pages = await asyncio.to_thread(self._loader.load, file_path, document_id, original_filename)
        logger.info("Splitting PDF document_id=%s pages=%s", document_id, len(pages))
        chunks = await asyncio.to_thread(self._splitter.split, pages)
        if len(chunks) > self._max_chunks:
            raise ValueError("This PDF has too much text for the free demo. The limit is about 20 full pages.")
        logger.info("Generating embeddings document_id=%s chunks=%s", document_id, len(chunks))
        embeddings = await self._embedding_factory().aembed_documents([chunk.page_content for chunk in chunks])
        logger.info("Saving vectors document_id=%s chunks=%s", document_id, len(chunks))
        await asyncio.to_thread(self._vector_store.add, document_id, chunks, embeddings)
        return IndexingResult(pages=len(pages), chunks=len(chunks))
