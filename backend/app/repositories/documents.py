from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from psycopg_pool import ConnectionPool


@dataclass(frozen=True)
class StoredDocument:
    id: UUID
    filename: str
    original_filename: str
    size: int
    total_pages: int
    total_chunks: int
    upload_time: datetime
    status: str
    error_message: str | None


_COLUMNS = "id, filename, original_filename, size, total_pages, total_chunks, upload_time, status, error_message"


class DocumentRepository:
    """Postgres records of uploaded PDFs. Every read and delete is limited to one visitor."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def create(self, visitor_id: UUID, document_id: UUID, original_filename: str, size: int) -> None:
        with self._pool.connection() as connection:
            connection.execute(
                """
                INSERT INTO documents (id, visitor_id, filename, original_filename, size, upload_time, status)
                VALUES (%s, %s, %s, %s, %s, %s, 'processing')
                """,
                (document_id, visitor_id, f"{document_id}.pdf", original_filename, size, datetime.now(timezone.utc)),
            )

    def get(self, visitor_id: UUID, document_id: UUID) -> StoredDocument | None:
        with self._pool.connection() as connection:
            row = connection.execute(
                f"SELECT {_COLUMNS} FROM documents WHERE id = %s AND visitor_id = %s", (document_id, visitor_id)
            ).fetchone()
        return StoredDocument(**row) if row else None

    def list(self, visitor_id: UUID) -> list[StoredDocument]:
        with self._pool.connection() as connection:
            rows = connection.execute(
                f"SELECT {_COLUMNS} FROM documents WHERE visitor_id = %s ORDER BY upload_time DESC", (visitor_id,)
            ).fetchall()
        return [StoredDocument(**row) for row in rows]

    def mark_completed(self, document_id: UUID, total_pages: int, total_chunks: int) -> None:
        with self._pool.connection() as connection:
            connection.execute(
                "UPDATE documents SET status = 'completed', total_pages = %s, total_chunks = %s, error_message = NULL WHERE id = %s",
                (total_pages, total_chunks, document_id),
            )

    def mark_failed(self, document_id: UUID, error_message: str) -> None:
        with self._pool.connection() as connection:
            connection.execute(
                "UPDATE documents SET status = 'failed', error_message = %s WHERE id = %s", (error_message, document_id)
            )

    def delete(self, visitor_id: UUID, document_id: UUID) -> bool:
        """Delete a document. The database removes its chunks with it."""
        with self._pool.connection() as connection:
            result = connection.execute("DELETE FROM documents WHERE id = %s AND visitor_id = %s", (document_id, visitor_id))
        return result.rowcount > 0
