from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ToolCall(BaseModel):
    """A validated request selected by the tool-decision node."""

    name: str = Field(min_length=1, max_length=64)
    arguments: dict[str, Any] = Field(default_factory=dict)


class AgentPlan(BaseModel):
    """The planner's next action after considering its observations."""

    complete: bool = False
    tool_calls: list[ToolCall] = Field(default_factory=list, max_length=3)
    continue_after_execution: bool = False
    reasoning: str = Field(default="", max_length=1_000)


class ToolSource(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    url: str = Field(min_length=1, max_length=2_048)


class ToolExecution(BaseModel):
    """Serializable record retained with an assistant message."""

    tool_name: str
    display_name: str
    input: dict[str, Any] = Field(default_factory=dict)
    output: list[dict[str, Any]] = Field(default_factory=list)
    sources: list[ToolSource] = Field(default_factory=list)
    execution_time_ms: float = Field(ge=0)
    success: bool
    error: str | None = None
    fallback_from: str | None = None
