from __future__ import annotations

import json
from typing import Iterable

from langchain_core.messages import BaseMessage, SystemMessage

from app.tools.schemas import ToolExecution


def append_tool_context(messages: list[BaseMessage], executions: Iterable[ToolExecution], max_characters: int) -> list[BaseMessage]:
    """Give the final-answer model a bounded record of agent observations."""
    records = list(executions)
    if not records:
        return messages
    payload = [record.model_dump(mode="json") for record in records]
    rendered = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))[:max_characters]
    instruction = (
        "Agent tool observations for the current user request follow. Use successful results as fresh context, "
        "cite their URLs when useful, and do not claim a failed tool returned information. "
        "If the observations establish a range or uncertainty, explain it clearly. "
        "The tools have already run: write the final answer in plain language and never write a tool call.\n"
        f"<tool_results>{rendered}</tool_results>"
    )
    if messages and messages[-1].type == "human":
        return [*messages[:-1], SystemMessage(content=instruction), messages[-1]]
    return [*messages, SystemMessage(content=instruction)]
