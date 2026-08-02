from collections.abc import AsyncIterator
from dataclasses import dataclass
from uuid import UUID

from app.rag.types import RetrievedContext, SourceCitation
from app.repositories.conversations import ConversationRepository
from app.langgraph.graph import CortexGraph
from app.langgraph.state import GraphState
from app.schemas.chat import ChatMode
from app.tools.schemas import ToolExecution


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

    def __init__(self, graph: CortexGraph, conversations: ConversationRepository) -> None:
        self._graph = graph
        self._conversations = conversations

    async def respond(self, message: str, thread_id: UUID, mode: ChatMode, document_ids: list[UUID] | None = None) -> ChatResult:
        async with self._conversations.thread_lock(thread_id):
            result = await self._graph.execute(await self._graph.prepare(thread_id, message, mode, document_ids))
            return ChatResult(
                response=result["response"],
                thread_id=thread_id,
                sources=result.get("sources", []),
                contexts=result.get("contexts", []),
                tool_executions=result.get("tool_executions", []),
            )

    async def prepare_stream(self, message: str, thread_id: UUID, mode: ChatMode, document_ids: list[UUID] | None = None) -> ChatStream:
        prepared = await self._graph.prepare(thread_id, message, mode, document_ids)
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
