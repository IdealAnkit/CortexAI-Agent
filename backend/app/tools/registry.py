from __future__ import annotations

from app.core.config import Settings
from app.tools.base import BaseTool
from app.tools.providers.calculator import CalculatorTool
from app.tools.providers.duckduckgo import DuckDuckGoSearchTool
from app.tools.providers.github import GitHubSearchTool
from app.tools.providers.tavily import TavilySearchTool
from app.tools.providers.wikipedia import WikipediaTool
from app.tools.providers.youtube import YouTubeSearchTool


class ToolRegistry:
    """Single application-level catalog. Graph nodes only look tools up here."""

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"A tool named '{tool.name}' is already registered.")
        self._tools[tool.name] = tool

    def get(self, name: str) -> BaseTool | None:
        return self._tools.get(name)

    def names(self) -> set[str]:
        return set(self._tools)

    def availability(self) -> dict[str, bool]:
        return {name: tool.is_available()[0] for name, tool in self._tools.items()}

    def planner_catalog(self) -> list[dict[str, object]]:
        """Expose only currently usable tools and their machine-readable schemas."""
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "input_schema": tool.input_model.model_json_schema(),
            }
            for tool in self._tools.values()
            if tool.is_available()[0]
        ]

    def native_tool_definitions(self) -> list[dict[str, object]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.input_model.model_json_schema(),
                },
            }
            for tool in self._tools.values()
            if tool.is_available()[0]
        ]


def build_tool_registry(settings: Settings) -> ToolRegistry:
    registry = ToolRegistry()
    timeout = settings.tool_timeout_seconds
    registry.register(CalculatorTool(timeout_seconds=timeout, enabled=settings.enable_calculator))
    registry.register(TavilySearchTool(timeout_seconds=timeout, enabled=settings.enable_tavily, api_key=settings.tavily_api_key, max_results=settings.tool_max_results))
    registry.register(DuckDuckGoSearchTool(timeout_seconds=timeout, enabled=settings.enable_duckduckgo, max_results=settings.tool_max_results))
    registry.register(WikipediaTool(timeout_seconds=timeout, enabled=settings.enable_wikipedia))
    registry.register(GitHubSearchTool(timeout_seconds=timeout, enabled=settings.enable_github, token=settings.github_token, max_results=settings.tool_max_results))
    registry.register(YouTubeSearchTool(timeout_seconds=timeout, enabled=settings.enable_youtube, api_key=settings.youtube_api_key, max_results=settings.tool_max_results))
    return registry
