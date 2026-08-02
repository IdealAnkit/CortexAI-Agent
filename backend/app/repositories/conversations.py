from __future__ import annotations

import asyncio
import json
import sqlite3
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from uuid import UUID

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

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
    """SQLite-backed chat threads for the current local user.

    This is the persistence boundary for a future authenticated, multi-user
    repository. It stores only user and assistant text messages in Phase 1.
    """

    def __init__(self, database_path: str, max_messages: int) -> None:
        path = Path(database_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._database_lock = RLock()
        self._thread_locks: defaultdict[UUID, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._max_messages = max_messages
        self._initialize()

    def _initialize(self) -> None:
        with self._database_lock:
            self._connection.executescript(
                """
                PRAGMA foreign_keys = ON;

                CREATE TABLE IF NOT EXISTS conversations (
                    thread_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    thread_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (thread_id) REFERENCES conversations(thread_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_messages_thread_id ON messages(thread_id, id);
                CREATE INDEX IF NOT EXISTS idx_conversations_updated_at ON conversations(updated_at DESC);

                CREATE TABLE IF NOT EXISTS message_sources (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    message_id INTEGER NOT NULL,
                    document_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    page INTEGER NOT NULL,
                    UNIQUE(message_id, document_id, page),
                    FOREIGN KEY (message_id) REFERENCES messages(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_message_sources_message_id ON message_sources(message_id);

                CREATE TABLE IF NOT EXISTS message_contexts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    message_id INTEGER NOT NULL,
                    document_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    page INTEGER NOT NULL,
                    chunk_order INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    UNIQUE(message_id, chunk_order),
                    FOREIGN KEY (message_id) REFERENCES messages(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_message_contexts_message_id ON message_contexts(message_id);

                CREATE TABLE IF NOT EXISTS message_tool_executions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    message_id INTEGER NOT NULL,
                    tool_order INTEGER NOT NULL,
                    tool_name TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    input_json TEXT NOT NULL,
                    output_json TEXT NOT NULL,
                    sources_json TEXT NOT NULL,
                    execution_time_ms REAL NOT NULL,
                    success INTEGER NOT NULL,
                    error TEXT,
                    fallback_from TEXT,
                    UNIQUE(message_id, tool_order),
                    FOREIGN KEY (message_id) REFERENCES messages(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_message_tool_executions_message_id ON message_tool_executions(message_id);
                """
            )
            self._connection.commit()

    def close(self) -> None:
        with self._database_lock:
            self._connection.close()

    @asynccontextmanager
    async def thread_lock(self, thread_id: UUID) -> AsyncIterator[None]:
        """Serialize reads and writes for a single conversation thread."""
        async with self._thread_locks[thread_id]:
            yield

    def create(self, thread_id: UUID) -> ConversationSummary:
        now = self._now()
        with self._database_lock:
            self._connection.execute(
                "INSERT OR IGNORE INTO conversations (thread_id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (str(thread_id), "New chat", now.isoformat(), now.isoformat()),
            )
            self._connection.commit()
        return self.get(thread_id).summary  # type: ignore[union-attr]

    def get(self, thread_id: UUID) -> ConversationDetail | None:
        with self._database_lock:
            conversation = self._connection.execute(
                "SELECT thread_id, title, created_at, updated_at FROM conversations WHERE thread_id = ?", (str(thread_id),)
            ).fetchone()
            if conversation is None:
                return None
            rows = self._connection.execute(
                "SELECT id, role, content FROM messages WHERE thread_id = ? ORDER BY id", (str(thread_id),)
            ).fetchall()
            source_rows = self._connection.execute(
                """
                SELECT message_id, document_id, filename, page
                FROM message_sources
                WHERE message_id IN (SELECT id FROM messages WHERE thread_id = ?)
                ORDER BY id
                """,
                (str(thread_id),),
            ).fetchall()
            context_rows = self._connection.execute(
                """
                SELECT message_id, document_id, filename, page, chunk_order, text
                FROM message_contexts
                WHERE message_id IN (SELECT id FROM messages WHERE thread_id = ?)
                ORDER BY chunk_order
                """,
                (str(thread_id),),
            ).fetchall()
            tool_rows = self._connection.execute(
                """
                SELECT message_id, tool_name, display_name, input_json, output_json, sources_json,
                       execution_time_ms, success, error, fallback_from
                FROM message_tool_executions
                WHERE message_id IN (SELECT id FROM messages WHERE thread_id = ?)
                ORDER BY tool_order
                """,
                (str(thread_id),),
            ).fetchall()

        sources_by_message: defaultdict[int, list[SourceCitation]] = defaultdict(list)
        for source in source_rows:
            sources_by_message[source["message_id"]].append(
                SourceCitation(document_id=UUID(source["document_id"]), filename=source["filename"], page=source["page"])
            )
        contexts_by_message: defaultdict[int, list[RetrievedContext]] = defaultdict(list)
        for context in context_rows:
            contexts_by_message[context["message_id"]].append(
                RetrievedContext(
                    document_id=UUID(context["document_id"]),
                    filename=context["filename"],
                    page=context["page"],
                    chunk_order=context["chunk_order"],
                    text=context["text"],
                )
            )
        tools_by_message: defaultdict[int, list[ToolExecution]] = defaultdict(list)
        for tool in tool_rows:
            tools_by_message[tool["message_id"]].append(
                ToolExecution.model_validate(
                    {
                        "tool_name": tool["tool_name"],
                        "display_name": tool["display_name"],
                        "input": json.loads(tool["input_json"]),
                        "output": json.loads(tool["output_json"]),
                        "sources": json.loads(tool["sources_json"]),
                        "execution_time_ms": tool["execution_time_ms"],
                        "success": bool(tool["success"]),
                        "error": tool["error"],
                        "fallback_from": tool["fallback_from"],
                    }
                )
            )
        messages: list[BaseMessage] = [
            HumanMessage(content=row["content"])
            if row["role"] == "user"
            else AIMessage(
                content=row["content"],
                additional_kwargs={
                    "sources": sources_by_message[row["id"]],
                    "contexts": contexts_by_message[row["id"]],
                    "tool_executions": tools_by_message[row["id"]],
                },
            )
            for row in rows
        ]
        return ConversationDetail(summary=self._summary_from_row(conversation), messages=messages)

    def list(self) -> list[ConversationSummary]:
        with self._database_lock:
            rows = self._connection.execute(
                "SELECT thread_id, title, created_at, updated_at FROM conversations ORDER BY updated_at DESC"
            ).fetchall()
        return [self._summary_from_row(row) for row in rows]

    def delete(self, thread_id: UUID) -> bool:
        with self._database_lock:
            cursor = self._connection.execute("DELETE FROM conversations WHERE thread_id = ?", (str(thread_id),))
            self._connection.commit()
        return cursor.rowcount > 0

    def append_turn(
        self,
        thread_id: UUID,
        user_message: str,
        assistant_message: str,
        sources: list[SourceCitation] | None = None,
        contexts: list[RetrievedContext] | None = None,
        tool_executions: list[ToolExecution] | None = None,
    ) -> None:
        now = self._now()
        with self._database_lock:
            conversation = self._connection.execute(
                "SELECT title FROM conversations WHERE thread_id = ?", (str(thread_id),)
            ).fetchone()
            if conversation is None:
                title = self._title_from_message(user_message)
                self._connection.execute(
                    "INSERT INTO conversations (thread_id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                    (str(thread_id), title, now.isoformat(), now.isoformat()),
                )
            else:
                title = self._title_from_message(user_message) if conversation["title"] == "New chat" else conversation["title"]
                self._connection.execute(
                    "UPDATE conversations SET title = ?, updated_at = ? WHERE thread_id = ?",
                    (title, now.isoformat(), str(thread_id)),
                )

            self._connection.execute(
                "INSERT INTO messages (thread_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (str(thread_id), "user", user_message, now.isoformat()),
            )
            assistant_cursor = self._connection.execute(
                "INSERT INTO messages (thread_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (str(thread_id), "assistant", assistant_message, now.isoformat()),
            )
            if sources:
                self._connection.executemany(
                    "INSERT OR IGNORE INTO message_sources (message_id, document_id, filename, page) VALUES (?, ?, ?, ?)",
                    [(assistant_cursor.lastrowid, str(source.document_id), source.filename, source.page) for source in sources],
                )
            if contexts:
                self._connection.executemany(
                    """
                    INSERT OR REPLACE INTO message_contexts
                    (message_id, document_id, filename, page, chunk_order, text) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (assistant_cursor.lastrowid, str(context.document_id), context.filename, context.page, context.chunk_order, context.text)
                        for context in contexts
                    ],
                )
            if tool_executions:
                self._connection.executemany(
                    """
                    INSERT INTO message_tool_executions
                    (message_id, tool_order, tool_name, display_name, input_json, output_json, sources_json,
                     execution_time_ms, success, error, fallback_from)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            assistant_cursor.lastrowid,
                            index,
                            execution.tool_name,
                            execution.display_name,
                            json.dumps(execution.input, ensure_ascii=False),
                            json.dumps(execution.output, ensure_ascii=False),
                            json.dumps([source.model_dump(mode="json") for source in execution.sources], ensure_ascii=False),
                            execution.execution_time_ms,
                            int(execution.success),
                            execution.error,
                            execution.fallback_from,
                        )
                        for index, execution in enumerate(tool_executions)
                    ],
                )
            self._trim_messages(thread_id)
            self._connection.commit()

    def _trim_messages(self, thread_id: UUID) -> None:
        self._connection.execute(
            """
            DELETE FROM messages
            WHERE thread_id = ? AND id NOT IN (
                SELECT id FROM messages WHERE thread_id = ? ORDER BY id DESC LIMIT ?
            )
            """,
            (str(thread_id), str(thread_id), self._max_messages),
        )

    @staticmethod
    def _summary_from_row(row: sqlite3.Row) -> ConversationSummary:
        return ConversationSummary(
            thread_id=UUID(row["thread_id"]),
            title=row["title"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )

    @staticmethod
    def _title_from_message(message: str) -> str:
        return " ".join(message.split())[:60] or "New chat"

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)
