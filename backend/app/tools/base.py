from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from time import perf_counter
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ValidationError

from app.tools.schemas import ToolExecution

logger = logging.getLogger(__name__)

InputT = TypeVar("InputT", bound=BaseModel)


class BaseTool(ABC, Generic[InputT]):
    """Common validation, timeout, telemetry, and error boundary for tools."""

    name: str
    display_name: str
    description: str
    input_model: type[InputT]
    output_model: type[BaseModel]
    allows_repeated_calls: bool = False
    requires_numeric_provenance: bool = False

    def __init__(self, *, timeout_seconds: float) -> None:
        self.timeout_seconds = timeout_seconds

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def validate(self, arguments: dict[str, Any]) -> InputT:
        return self.input_model.model_validate(arguments)

    def invoke(self, arguments: dict[str, Any]) -> ToolExecution:
        """Synchronous convenience entrypoint for scripts and future workers."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.ainvoke(arguments))
        raise RuntimeError("Use 'ainvoke' when invoking a CortexAI tool from async code.")

    async def ainvoke(self, arguments: dict[str, Any]) -> ToolExecution:
        started_at = perf_counter()
        try:
            validated = self.validate(arguments)
        except ValidationError as error:
            return self._failure(arguments, started_at, "Invalid tool input.", error)

        available, reason = self.is_available()
        if not available:
            return self._failure(validated.model_dump(), started_at, reason or "Tool is unavailable.")

        try:
            output, sources = await asyncio.wait_for(self._execute(validated), timeout=self.timeout_seconds)
            output = [self.output_model.model_validate(item).model_dump(mode="json") for item in output]
            elapsed_ms = (perf_counter() - started_at) * 1000
            logger.info("Tool completed tool=%s duration_ms=%.1f results=%d", self.name, elapsed_ms, len(output))
            return ToolExecution(
                tool_name=self.name,
                display_name=self.display_name,
                input=validated.model_dump(),
                output=output,
                sources=sources,
                execution_time_ms=elapsed_ms,
                success=True,
            )
        except asyncio.TimeoutError:
            return self._failure(validated.model_dump(), started_at, f"Timed out after {self.timeout_seconds:g} seconds.")
        except Exception as error:  # Tools must not break the graph.
            logger.warning("Tool failed tool=%s error=%s", self.name, type(error).__name__, exc_info=True)
            return self._failure(validated.model_dump(), started_at, "The tool request could not be completed.", error)

    def _failure(self, arguments: dict[str, Any], started_at: float, message: str, error: Exception | None = None) -> ToolExecution:
        elapsed_ms = (perf_counter() - started_at) * 1000
        logger.warning("Tool unavailable or failed tool=%s duration_ms=%.1f detail=%s", self.name, elapsed_ms, message)
        return ToolExecution(
            tool_name=self.name,
            display_name=self.display_name,
            input=arguments,
            execution_time_ms=elapsed_ms,
            success=False,
            error=message if error is None else f"{message} ({type(error).__name__})",
        )

    @abstractmethod
    async def _execute(self, arguments: InputT) -> tuple[list[dict[str, Any]], list[Any]]:
        """Return bounded, JSON-serializable items and source links."""
