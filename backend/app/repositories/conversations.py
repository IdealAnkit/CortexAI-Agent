from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from uuid import UUID

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from app.rag.types import RetrievedContext, SourceCitation
from app.tools.schemas import ToolExecution


@dataclass(frozen=True)
class ConversationSummary:
    thread_id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class ConversationDetail:
    summary: ConversationSummary
    messages: list[BaseMessage]


class ConversationRepository:
    """Postgres-backed chat threads. Every read and write is limited to one visitor."""

    def __init__(self, pool: ConnectionPool, max_messages: int) -> None:
        self._pool = pool
        self._thread_locks: defaultdict[UUID, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._max_messages = max_messages

    @asynccontextmanager
    async def thread_lock(self, thread_id: UUID) -> AsyncIterator[None]:
        """Serialize reads and writes for a single conversation thread."""
        async with self._thread_locks[thread_id]:
            yield

    def create(self, visitor_id: UUID, thread_id: UUID) -> ConversationSummary:
        now = self._now()
        with self._pool.connection() as connection:
            connection.execute(
                "INSERT INTO conversations (thread_id, visitor_id, title, created_at, updated_at) VALUES (%s, %s, %s, %s, %s)",
                (thread_id, visitor_id, "New chat", now, now),
            )
        return ConversationSummary(thread_id=thread_id, title="New chat", created_at=now, updated_at=now)

    def belongs_to_other_visitor(self, visitor_id: UUID, thread_id: UUID) -> bool:
        with self._pool.connection() as connection:
            row = connection.execute("SELECT visitor_id FROM conversations WHERE thread_id = %s", (thread_id,)).fetchone()
        return row is not None and row["visitor_id"] != visitor_id

    def get(self, visitor_id: UUID, thread_id: UUID) -> ConversationDetail | None:
        with self._pool.connection() as connection:
            conversation = connection.execute(
                "SELECT thread_id, title, created_at, updated_at FROM conversations WHERE thread_id = %s AND visitor_id = %s",
                (thread_id, visitor_id),
            ).fetchone()
            if conversation is None:
                return None
            rows = connection.execute(
                "SELECT role, content, sources, contexts, tool_executions FROM messages WHERE thread_id = %s ORDER BY id",
                (thread_id,),
            ).fetchall()
        return ConversationDetail(
            summary=ConversationSummary(**conversation),
            messages=[self._message_from_row(row) for row in rows],
        )

    def list(self, visitor_id: UUID) -> list[ConversationSummary]:
        with self._pool.connection() as connection:
            rows = connection.execute(
                "SELECT thread_id, title, created_at, updated_at FROM conversations WHERE visitor_id = %s ORDER BY updated_at DESC",
                (visitor_id,),
            ).fetchall()
        return [ConversationSummary(**row) for row in rows]

    def delete(self, visitor_id: UUID, thread_id: UUID) -> bool:
        with self._pool.connection() as connection:
            cursor = connection.execute(
                "DELETE FROM conversations WHERE thread_id = %s AND visitor_id = %s", (thread_id, visitor_id)
            )
        return cursor.rowcount > 0

    def append_turn(
        self,
        visitor_id: UUID,
        thread_id: UUID,
        user_message: str,
        assistant_message: str,
        sources: list[SourceCitation] | None = None,
        contexts: list[RetrievedContext] | None = None,
        tool_executions: list[ToolExecution] | None = None,
    ) -> None:
        now = self._now()
        title = self._title_from_message(user_message)
        with self._pool.connection() as connection:
            saved = connection.execute(
                """
                INSERT INTO conversations (thread_id, visitor_id, title, created_at, updated_at) VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (thread_id) DO UPDATE SET
                    title = CASE WHEN conversations.title = 'New chat' THEN EXCLUDED.title ELSE conversations.title END,
                    updated_at = EXCLUDED.updated_at
                WHERE conversations.visitor_id = EXCLUDED.visitor_id
                RETURNING thread_id
                """,
                (thread_id, visitor_id, title, now, now),
            ).fetchone()
            if saved is None:
                raise ValueError("Chat not found.")
            connection.execute(
                "INSERT INTO messages (thread_id, role, content, created_at) VALUES (%s, 'user', %s, %s)",
                (thread_id, self._clean(user_message), now),
            )
            connection.execute(
                """
                INSERT INTO messages (thread_id, role, content, sources, contexts, tool_executions, created_at)
                VALUES (%s, 'assistant', %s, %s, %s, %s, %s)
                """,
                (
                    thread_id,
                    self._clean(assistant_message),
                    Jsonb(self._clean([asdict(source) | {"document_id": str(source.document_id)} for source in sources or []])),
                    Jsonb(self._clean([asdict(context) | {"document_id": str(context.document_id)} for context in contexts or []])),
                    Jsonb(self._clean([execution.model_dump(mode="json") for execution in tool_executions or []])),
                    now,
                ),
            )
            connection.execute(
                """
                DELETE FROM messages WHERE thread_id = %s AND id NOT IN (
                    SELECT id FROM messages WHERE thread_id = %s ORDER BY id DESC LIMIT %s
                )
                """,
                (thread_id, thread_id, self._max_messages),
            )

    @staticmethod
    def _message_from_row(row: dict) -> BaseMessage:
        if row["role"] == "user":
            return HumanMessage(content=row["content"])
        return AIMessage(
            content=row["content"],
            additional_kwargs={
                "sources": [SourceCitation(**source | {"document_id": UUID(source["document_id"])}) for source in row["sources"]],
                "contexts": [RetrievedContext(**context | {"document_id": UUID(context["document_id"])}) for context in row["contexts"]],
                "tool_executions": [ToolExecution.model_validate(execution) for execution in row["tool_executions"]],
            },
        )

    @classmethod
    def _clean(cls, value):
        """Postgres text cannot hold NUL characters, which some web pages and PDFs contain."""
        if isinstance(value, str):
            return value.replace("\x00", "")
        if isinstance(value, dict):
            return {key: cls._clean(item) for key, item in value.items()}
        if isinstance(value, Sequence):
            return [cls._clean(item) for item in value]
        return value

    @staticmethod
    def _title_from_message(message: str) -> str:
        return " ".join(message.replace("\x00", "").split())[:60] or "New chat"

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)
