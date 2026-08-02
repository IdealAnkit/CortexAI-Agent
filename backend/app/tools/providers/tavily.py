from __future__ import annotations

from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.tools.base import BaseTool
from app.tools.schemas import ToolSource


class SearchInput(BaseModel):
    query: str = Field(min_length=2, max_length=500)


class SearchResultOutput(BaseModel):
    title: str
    url: str
    content: str
    score: float | None = None


class TavilySearchTool(BaseTool[SearchInput]):
    name = "tavily"
    display_name = "Tavily Search"
    description = "Searches the web for recent, source-backed information."
    input_model = SearchInput
    output_model = SearchResultOutput

    def __init__(self, *, timeout_seconds: float, enabled: bool, api_key: str, max_results: int) -> None:
        super().__init__(timeout_seconds=timeout_seconds)
        self._enabled, self._api_key, self._max_results = enabled, api_key, max_results

    def is_available(self) -> tuple[bool, str | None]:
        if not self._enabled:
            return False, "Tavily search is disabled."
        if not self._api_key:
            return False, "Tavily API key is not configured."
        return True, None

    async def _execute(self, arguments: SearchInput) -> tuple[list[dict[str, Any]], list[ToolSource]]:
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.post(
                "https://api.tavily.com/search",
                json={"api_key": self._api_key, "query": arguments.query, "max_results": self._max_results, "search_depth": "basic"},
            )
            response.raise_for_status()
        results = response.json().get("results", [])[: self._max_results]
        output = [
            {"title": str(item.get("title", "Untitled"))[:500], "url": str(item.get("url", ""))[:2048], "content": str(item.get("content", ""))[:1200], "score": item.get("score")}
            for item in results
            if item.get("url")
        ]
        return output, [ToolSource(title=item["title"], url=item["url"]) for item in output]
