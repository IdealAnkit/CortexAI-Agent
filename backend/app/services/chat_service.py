import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass
from uuid import UUID

from app.core.config import Settings
from app.rag.types import RetrievedContext, SourceCitation
from app.repositories.conversations import ConversationRepository
from app.repositories.usage import UsageRepository
from app.langgraph.graph import CortexGraph
from app.langgraph.state import GraphState
from app.schemas.chat import ChatMode
from app.tools.schemas import ToolExecution


class ChatNotFound(Exception):
    """The chat does not exist or belongs to another visitor."""


@dataclass(frozen=True)
class ChatResult:
    response: str
    thread_id: UUID
    sources: list[SourceCitation]
    contexts: list[RetrievedContext]
    tool_executions: list[ToolExecution]


@dataclass(frozen=True)
class ChatStream:
    chunks: AsyncIterator[str]
    sources: list[SourceCitation]
    contexts: list[RetrievedContext]
    tool_executions: list[ToolExecution]


class ChatService:
    """Coordinates a single thread-scoped chat exchange."""

    def __init__(self, graph: CortexGraph, conversations: ConversationRepository, usage: UsageRepository, settings: Settings) -> None:
        self._graph = graph
        self._conversations = conversations
        self._usage = usage
        self._settings = settings

    def _admit(self, visitor_id: UUID, thread_id: UUID) -> None:
        if self._conversations.belongs_to_other_visitor(visitor_id, thread_id):
            raise ChatNotFound("Chat not found.")
        self._usage.count(visitor_id, "messages", self._settings.daily_messages_per_visitor, self._settings.daily_messages_total)

    async def respond(self, visitor_id: UUID, message: str, thread_id: UUID, mode: ChatMode, document_ids: list[UUID] | None = None) -> ChatResult:
        await asyncio.to_thread(self._admit, visitor_id, thread_id)
        async with self._conversations.thread_lock(thread_id):
            result = await self._graph.execute(await self._graph.prepare(visitor_id, thread_id, message, mode, document_ids))
            return ChatResult(
                response=result["response"],
                thread_id=thread_id,
                sources=result.get("sources", []),
                contexts=result.get("contexts", []),
                tool_executions=result.get("tool_executions", []),
            )

    async def prepare_stream(self, visitor_id: UUID, message: str, thread_id: UUID, mode: ChatMode, document_ids: list[UUID] | None = None) -> ChatStream:
        await asyncio.to_thread(self._admit, visitor_id, thread_id)
        prepared = await self._graph.prepare(visitor_id, thread_id, message, mode, document_ids)
        return ChatStream(
            chunks=self._stream_prepared(prepared),
            sources=prepared.get("sources", []),
            contexts=prepared.get("contexts", []),
            tool_executions=prepared.get("tool_executions", []),
        )

    async def _stream_prepared(self, prepared: GraphState) -> AsyncIterator[str]:
        async with self._conversations.thread_lock(prepared["thread_id"]):
            async for token in self._graph.stream(prepared):
                yield token
