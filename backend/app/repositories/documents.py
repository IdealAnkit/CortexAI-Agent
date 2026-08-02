import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from uuid import UUID


@dataclass(frozen=True)
class StoredDocument:
    id: UUID
    filename: str
    original_filename: str
    path: str
    size: int
    total_pages: int
    total_chunks: int
    upload_time: datetime
    status: str
    error_message: str | None


class DocumentRepository:
    """SQLite persistence for document indexing metadata."""

    def __init__(self, database_path: str) -> None:
        path = Path(database_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._lock = RLock()
        self._initialize()

    def _initialize(self) -> None:
        with self._lock:
            self._connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    original_filename TEXT NOT NULL,
                    path TEXT NOT NULL,
                    size INTEGER NOT NULL,
                    total_pages INTEGER NOT NULL DEFAULT 0,
                    total_chunks INTEGER NOT NULL DEFAULT 0,
                    upload_time TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('processing', 'completed', 'failed')),
                    error_message TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_documents_upload_time ON documents(upload_time DESC);
                """
            )
            columns = {row["name"] for row in self._connection.execute("PRAGMA table_info(documents)")}
            if "total_chunks" not in columns:
                self._connection.execute("ALTER TABLE documents ADD COLUMN total_chunks INTEGER NOT NULL DEFAULT 0")
            self._connection.commit()

    def create(self, document: StoredDocument) -> None:
        with self._lock:
            self._connection.execute(
                """INSERT INTO documents
                (id, filename, original_filename, path, size, total_pages, total_chunks, upload_time, status, error_message)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    str(document.id), document.filename, document.original_filename, document.path, document.size,
                    document.total_pages, document.total_chunks, document.upload_time.isoformat(), document.status, document.error_message,
                ),
            )
            self._connection.commit()

    def get(self, document_id: UUID) -> StoredDocument | None:
        with self._lock:
            row = self._connection.execute("SELECT * FROM documents WHERE id = ?", (str(document_id),)).fetchone()
        return self._from_row(row) if row else None

    def list(self) -> list[StoredDocument]:
        with self._lock:
            rows = self._connection.execute("SELECT * FROM documents ORDER BY upload_time DESC").fetchall()
        return [self._from_row(row) for row in rows]

    def mark_completed(self, document_id: UUID, total_pages: int, total_chunks: int) -> None:
        self._update(document_id, status="completed", total_pages=total_pages, total_chunks=total_chunks, error_message=None)

    def mark_failed(self, document_id: UUID, error_message: str) -> None:
        self._update(document_id, status="failed", error_message=error_message)

    def delete(self, document_id: UUID) -> bool:
        with self._lock:
            result = self._connection.execute("DELETE FROM documents WHERE id = ?", (str(document_id),))
            self._connection.commit()
        return result.rowcount > 0

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def _update(self, document_id: UUID, **fields: object) -> None:
        assignments = ", ".join(f"{column} = ?" for column in fields)
        with self._lock:
            self._connection.execute(
                f"UPDATE documents SET {assignments} WHERE id = ?", (*fields.values(), str(document_id)),
            )
            self._connection.commit()

    @staticmethod
    def new_processing(document_id: UUID, filename: str, original_filename: str, path: str, size: int) -> StoredDocument:
        return StoredDocument(
            id=document_id,
            filename=filename,
            original_filename=original_filename,
            path=path,
            size=size,
            total_pages=0,
            total_chunks=0,
            upload_time=datetime.now(timezone.utc),
            status="processing",
            error_message=None,
        )

    @staticmethod
    def _from_row(row: sqlite3.Row) -> StoredDocument:
        return StoredDocument(
            id=UUID(row["id"]), filename=row["filename"], original_filename=row["original_filename"], path=row["path"],
            size=row["size"], total_pages=row["total_pages"], total_chunks=row["total_chunks"], upload_time=datetime.fromisoformat(row["upload_time"]),
            status=row["status"], error_message=row["error_message"],
        )
