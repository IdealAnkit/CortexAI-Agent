from __future__ import annotations

import logging
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import UploadFile

from app.rag.indexer import DocumentIndexer, IndexingResult
from app.rag.vectordb import ChromaVectorStore, StoredChunk
from app.repositories.documents import DocumentRepository, StoredDocument

logger = logging.getLogger(__name__)


class FileStorage:
    _allowed_content_types = {"application/pdf", "application/x-pdf", "application/acrobat"}

    def __init__(self, upload_dir: str, max_upload_size: int) -> None:
        self._upload_dir = Path(upload_dir)
        self._upload_dir.mkdir(parents=True, exist_ok=True)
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
                        raise ValueError("The PDF exceeds the 25 MB upload limit.")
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

    def delete(self, path: str) -> None:
        Path(path).unlink(missing_ok=True)


class DocumentService:
    def __init__(self, documents: DocumentRepository, storage: FileStorage, indexer: DocumentIndexer, vector_store: ChromaVectorStore) -> None:
        self._documents = documents
        self._storage = storage
        self._indexer = indexer
        self._vector_store = vector_store

    async def upload(self, upload: UploadFile) -> tuple[StoredDocument, IndexingResult]:
        document_id = uuid4()
        logger.info("Saving upload document_id=%s", document_id)
        path, size, original_filename = await self._storage.save_pdf(upload, document_id)
        document = DocumentRepository.new_processing(document_id, path.name, original_filename, str(path), size)
        try:
            self._documents.create(document)
        except Exception:
            self._storage.delete(str(path))
            raise

        try:
            result = await self._indexer.index(document_id, path, original_filename)
            self._documents.mark_completed(document_id, result.pages, result.chunks)
            logger.info("Document indexed document_id=%s", document_id)
            return self._documents.get(document_id) or document, result
        except Exception as error:
            logger.exception("Document indexing failed document_id=%s", document_id)
            self._documents.mark_failed(document_id, str(error))
            raise

    def list(self) -> list[StoredDocument]:
        return [self._with_chunk_count(document) for document in self._documents.list()]

    def get(self, document_id: UUID) -> StoredDocument | None:
        document = self._documents.get(document_id)
        return self._with_chunk_count(document) if document else None

    def get_chunks(self, document_id: UUID) -> list[StoredChunk]:
        return self._vector_store.get_document_chunks(document_id)

    def delete(self, document_id: UUID) -> bool:
        document = self._documents.get(document_id)
        if document is None:
            return False
        self._vector_store.delete_document(document_id)
        self._storage.delete(document.path)
        return self._documents.delete(document_id)

    def _with_chunk_count(self, document: StoredDocument) -> StoredDocument:
        if document.status != "completed" or document.total_chunks:
            return document
        total_chunks = self._vector_store.count_document(document.id)
        self._documents.mark_completed(document.id, document.total_pages, total_chunks)
        return self._documents.get(document.id) or document
