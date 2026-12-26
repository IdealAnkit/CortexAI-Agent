from typing import TypedDict
from uuid import UUID

from langchain_core.documents import Document
from langchain_core.messages import BaseMessage

from app.rag.types import RetrievedContext, SourceCitation
from app.schemas.chat import ChatMode
from app.tools.schemas import ToolCall, ToolExecution


class GraphState(TypedDict, total=False):
    visitor_id: UUID
    thread_id: UUID
    chat_mode: ChatMode
    selected_document_ids: list[UUID]
    user_message: str
    conversation_messages: list[BaseMessage]
    retrieved_documents: list[Document]
    prompt: list[BaseMessage]
    response: str
    sources: list[SourceCitation]
    contexts: list[RetrievedContext]
    selected_tool: str | None
    tool_arguments: dict[str, object]
    tool_calls: list[ToolCall]
    tool_executions: list[ToolExecution]
    tool_iteration: int
    continue_after_tool_execution: bool
    agent_complete: bool
    agent_reason: str
    fallback_response: str | None
    metadata: dict[str, object]
    stream: bool
    error: str | None
