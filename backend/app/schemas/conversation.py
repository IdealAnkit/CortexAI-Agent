from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.chat import RetrievedContextResponse, SourceResponse, ToolExecutionResponse


class ConversationSummaryResponse(BaseModel):
    thread_id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationMessageResponse(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    sources: list[SourceResponse] = Field(default_factory=list)
    contexts: list[RetrievedContextResponse] = Field(default_factory=list)
    tool_executions: list[ToolExecutionResponse] = Field(default_factory=list)


class ConversationDetailResponse(ConversationSummaryResponse):
    messages: list[ConversationMessageResponse]
