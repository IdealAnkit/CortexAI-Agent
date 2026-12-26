from __future__ import annotations

import asyncio
import logging
import tempfile
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import UploadFile

from app.core.config import Settings
from app.rag.indexer import DocumentIndexer, IndexingResult
from app.rag.vectordb import PgVectorStore, StoredChunk
from app.repositories.documents import DocumentRepository, StoredDocument
from app.repositories.usage import UsageRepository

logger = logging.getLogger(__name__)


class FileStorage:
    _allowed_content_types = {"application/pdf", "application/x-pdf", "application/acrobat"}

    def __init__(self, max_upload_size: int) -> None:
        self._upload_dir = Path(tempfile.gettempdir())
        self._max_upload_size = max_upload_size

    async def save_pdf(self, upload: UploadFile, document_id: UUID) -> tuple[Path, int, str]:
        original_filename = Path(upload.filename or "document.pdf").name
        if not original_filename.lower().endswith(".pdf"):
            raise ValueError("Only PDF files are accepted.")
        if upload.content_type and upload.content_type not in self._allowed_content_types:
            raise ValueError("Only PDF files are accepted.")

        destination = self._upload_dir / f"{document_id}.pdf"
        temporary = destination.with_suffix(".upload")
        total_size = 0
        header = b""
        try:
            with temporary.open("wb") as file:
                while chunk := await upload.read(1024 * 1024):
                    total_size += len(chunk)
                    if total_size > self._max_upload_size:
                        raise ValueError(f"The PDF exceeds the {self._max_upload_size // (1024 * 1024)} MB upload limit.")
                    if len(header) < 5:
                        header += chunk[: 5 - len(header)]
                    file.write(chunk)
            if not header.startswith(b"%PDF-"):
                raise ValueError("The uploaded file is not a valid PDF.")
            temporary.replace(destination)
            return destination, total_size, original_filename
        except Exception:
            temporary.unlink(missing_ok=True)
            destination.unlink(missing_ok=True)
            raise
        finally:
            await upload.close()


class DocumentService:
    def __init__(
        self,
        documents: DocumentRepository,
        storage: FileStorage,
        indexer: DocumentIndexer,
        vector_store: PgVectorStore,
        usage: UsageRepository,
        settings: Settings,
    ) -> None:
        self._documents = documents
        self._storage = storage
        self._indexer = indexer
        self._vector_store = vector_store
        self._usage = usage
        self._settings = settings

    async def upload(self, visitor_id: UUID, upload: UploadFile) -> tuple[StoredDocument, IndexingResult]:
        document_id = uuid4()
        path, size, original_filename = await self._storage.save_pdf(upload, document_id)
        try:
            await asyncio.to_thread(
                self._usage.count, visitor_id, "uploads", self._settings.daily_uploads_per_visitor, self._settings.daily_uploads_total
            )
            await asyncio.to_thread(self._documents.create, visitor_id, document_id, original_filename, size)
            try:
                result = await self._indexer.index(document_id, path, original_filename)
                await asyncio.to_thread(self._documents.mark_completed, document_id, result.pages, result.chunks)
            except Exception as error:
                logger.exception("Document indexing failed document_id=%s", document_id)
                reason = str(error) if isinstance(error, ValueError) else "Indexing failed. Please try again."
                await asyncio.to_thread(self._documents.mark_failed, document_id, reason)
                raise
        finally:
            # Only the text and vectors are kept, not the PDF file.
            path.unlink(missing_ok=True)
        document = await asyncio.to_thread(self._documents.get, visitor_id, document_id)
        if document is None:
            raise RuntimeError("The document was deleted while it was being indexed.")
        return document, result

    def list(self, visitor_id: UUID) -> list[StoredDocument]:
        return self._documents.list(visitor_id)

    def get(self, visitor_id: UUID, document_id: UUID) -> StoredDocument | None:
        return self._documents.get(visitor_id, document_id)

    def get_chunks(self, document_id: UUID) -> list[StoredChunk]:
        return self._vector_store.get_document_chunks(document_id)

    def delete(self, visitor_id: UUID, document_id: UUID) -> bool:
        return self._documents.delete(visitor_id, document_id)
