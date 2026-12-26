from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from langchain_core.documents import Document
from psycopg_pool import ConnectionPool


@dataclass(frozen=True)
class StoredChunk:
    id: str
    index: int
    text: str
    page: int | None


class PgVectorStore:
    """Document chunks and their embeddings, stored in Postgres with pgvector."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def add(self, document_id: UUID, chunks: Sequence[Document], embeddings: Sequence[Sequence[float]]) -> None:
        if len(chunks) != len(embeddings):
            raise ValueError("Chunk and embedding counts do not match.")
        with self._pool.connection() as connection, connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO document_chunks (document_id, chunk_index, page, content, embedding) VALUES (%s, %s, %s, %s, %s::vector)",
                [
                    (document_id, index, chunk.metadata.get("page_number"), chunk.page_content.replace("\x00", ""), _to_vector(embedding))
                    for index, (chunk, embedding) in enumerate(zip(chunks, embeddings, strict=True))
                ],
            )

    def get_document_chunks(self, document_id: UUID) -> list[StoredChunk]:
        with self._pool.connection() as connection:
            rows = connection.execute(
                "SELECT chunk_index, page, content FROM document_chunks WHERE document_id = %s ORDER BY chunk_index", (document_id,)
            ).fetchall()
        return [
            StoredChunk(id=f"{document_id}:{row['chunk_index']}", index=row["chunk_index"], text=row["content"], page=row["page"])
            for row in rows
        ]

    def has_documents(self, visitor_id: UUID) -> bool:
        with self._pool.connection() as connection:
            row = connection.execute(
                "SELECT 1 FROM documents WHERE visitor_id = %s AND status = 'completed' LIMIT 1", (visitor_id,)
            ).fetchone()
        return row is not None

    def search(
        self, visitor_id: UUID, embedding: Sequence[float], limit: int, minimum_score: float, document_ids: Sequence[UUID] | None = None
    ) -> list[Document]:
        """Return this visitor's closest chunks, best first. Score 1 means the same meaning."""
        vector = _to_vector(embedding)
        with self._pool.connection() as connection:
            rows = connection.execute(
                """
                SELECT c.document_id, d.original_filename, c.page, c.content, 1 - (c.embedding <=> %(vector)s::vector) AS score
                FROM document_chunks c JOIN documents d ON d.id = c.document_id
                WHERE d.visitor_id = %(visitor)s AND d.status = 'completed'
                  AND (%(ids)s::uuid[] IS NULL OR d.id = ANY(%(ids)s::uuid[]))
                ORDER BY c.embedding <=> %(vector)s::vector
                LIMIT %(limit)s
                """,
                {"vector": vector, "visitor": visitor_id, "ids": list(document_ids) if document_ids else None, "limit": limit},
            ).fetchall()
        return [
            Document(
                page_content=row["content"],
                metadata={"document_id": str(row["document_id"]), "filename": row["original_filename"], "page_number": row["page"]},
            )
            for row in rows
            if row["score"] >= minimum_score
        ]


def _to_vector(embedding: Sequence[float]) -> str:
    return "[" + ",".join(repr(float(value)) for value in embedding) + "]"
