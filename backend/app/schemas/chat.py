from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field
from typing import Any

ChatMode = Literal["normal", "documents"]


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12_000, description="The user's chat message.")
    thread_id: UUID | None = Field(default=None, description="Conversation thread identifier.")
    mode: ChatMode = Field(default="normal", description="Normal chat or document-grounded chat.")
    document_ids: list[UUID] = Field(default_factory=list, description="Optional document scope for document chat.")


class SourceResponse(BaseModel):
    document_id: UUID
    filename: str
    page: int


class RetrievedContextResponse(SourceResponse):
    chunk_order: int
    text: str


class ToolSourceResponse(BaseModel):
    title: str
    url: str


class ToolExecutionResponse(BaseModel):
    tool_name: str
    display_name: str
    input: dict[str, Any] = Field(default_factory=dict)
    output: list[dict[str, Any]] = Field(default_factory=list)
    sources: list[ToolSourceResponse] = Field(default_factory=list)
    execution_time_ms: float
    success: bool
    error: str | None = None
    fallback_from: str | None = None


class ChatResponse(BaseModel):
    response: str
    thread_id: UUID
    sources: list[SourceResponse] = Field(default_factory=list)
    contexts: list[RetrievedContextResponse] = Field(default_factory=list)
    tool_executions: list[ToolExecutionResponse] = Field(default_factory=list)
