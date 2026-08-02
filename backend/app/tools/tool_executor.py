from __future__ import annotations

import logging

from app.tools.registry import ToolRegistry
from app.tools.schemas import ToolCall, ToolExecution

logger = logging.getLogger(__name__)


class ToolExecutor:
    """Executes selected tools sequentially and applies provider fallbacks."""

    def __init__(self, registry: ToolRegistry) -> None:
        self._registry = registry

    async def execute(self, calls: list[ToolCall]) -> list[ToolExecution]:
        executions: list[ToolExecution] = []
        for call in calls[:3]:
            tool = self._registry.get(call.name)
            if tool is None:
                logger.warning("Unknown tool requested tool=%s", call.name)
                continue
            execution = await tool.ainvoke(call.arguments)
            executions.append(execution)
            if call.name == "tavily" and not execution.success:
                fallback = self._registry.get("duckduckgo")
                if fallback is not None:
                    fallback_execution = await fallback.ainvoke(call.arguments)
                    fallback_execution.fallback_from = "tavily"
                    executions.append(fallback_execution)
        return executions
