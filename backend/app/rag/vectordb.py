from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import chromadb
from langchain_core.documents import Document


@dataclass(frozen=True)
class StoredChunk:
    id: str
    index: int
    text: str
    page: int | None


class ChromaVectorStore:
    """Persistent Chroma collection used only for indexing in this phase."""

    def __init__(self, persist_path: str, collection_name: str) -> None:
        Path(persist_path).mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=persist_path)
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def add(self, document_id: UUID, chunks: Sequence[Document], embeddings: Sequence[Sequence[float]]) -> None:
        if len(chunks) != len(embeddings):
            raise ValueError("Chunk and embedding counts do not match.")

        self._collection.add(
            ids=[f"{document_id}:{index}" for index in range(len(chunks))],
            documents=[chunk.page_content for chunk in chunks],
            metadatas=[self._metadata(chunk.metadata) for chunk in chunks],
            embeddings=list(embeddings),
        )

    def delete_document(self, document_id: UUID) -> None:
        self._collection.delete(where={"document_id": str(document_id)})

    def count_document(self, document_id: UUID) -> int:
        result = self._collection.get(where={"document_id": str(document_id)}, include=[])
        return len(result["ids"])

    def get_document_chunks(self, document_id: UUID) -> list[StoredChunk]:
        result = self._collection.get(
            where={"document_id": str(document_id)},
            include=["documents", "metadatas"],
        )
        chunks: list[StoredChunk] = []
        for identifier, text, metadata in zip(result["ids"], result["documents"], result["metadatas"], strict=True):
            chunk_index = self._chunk_index(identifier)
            page_number = metadata.get("page_number") if metadata else None
            chunks.append(
                StoredChunk(
                    id=identifier,
                    index=chunk_index,
                    text=text or "",
                    page=int(page_number) + 1 if isinstance(page_number, int) else None,
                )
            )
        return sorted(chunks, key=lambda chunk: chunk.index)

    def close(self) -> None:
        system = getattr(self._client, "_system", None)
        if system is not None:
            system.stop()

    @staticmethod
    def _metadata(metadata: dict[str, object]) -> dict[str, str | int | float | bool]:
        supported = (str, int, float, bool)
        return {key: value if isinstance(value, supported) else str(value) for key, value in metadata.items() if value is not None}

    @staticmethod
    def _chunk_index(identifier: str) -> int:
        try:
            return int(identifier.rsplit(":", maxsplit=1)[1])
        except (IndexError, ValueError):
            return 0
