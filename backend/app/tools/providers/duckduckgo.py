from __future__ import annotations

import asyncio
from typing import Any

from app.tools.base import BaseTool
from app.tools.providers.tavily import SearchInput, SearchResultOutput
from app.tools.schemas import ToolSource


class DuckDuckGoSearchTool(BaseTool[SearchInput]):
    name = "duckduckgo"
    display_name = "DuckDuckGo Search"
    description = "Fallback web search when Tavily is unavailable."
    input_model = SearchInput
    output_model = SearchResultOutput

    def __init__(self, *, timeout_seconds: float, enabled: bool, max_results: int) -> None:
        super().__init__(timeout_seconds=timeout_seconds)
        self._enabled, self._max_results = enabled, max_results

    def is_available(self) -> tuple[bool, str | None]:
        return (True, None) if self._enabled else (False, "DuckDuckGo search is disabled.")

    async def _execute(self, arguments: SearchInput) -> tuple[list[dict[str, Any]], list[ToolSource]]:
        def search() -> list[dict[str, Any]]:
            from ddgs import DDGS

            return list(DDGS().text(arguments.query, max_results=self._max_results))

        results = await asyncio.to_thread(search)
        output = [
            {"title": str(item.get("title", "Untitled"))[:500], "url": str(item.get("href", ""))[:2048], "content": str(item.get("body", ""))[:1200]}
            for item in results[: self._max_results]
            if item.get("href")
        ]
        return output, [ToolSource(title=item["title"], url=item["url"]) for item in output]
