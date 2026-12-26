from __future__ import annotations

import asyncio
from typing import Any

from pydantic import BaseModel

from app.tools.base import BaseTool
from app.tools.providers.tavily import SearchInput
from app.tools.schemas import ToolSource


class WikipediaOutput(BaseModel):
    title: str
    url: str
    summary: str


class WikipediaTool(BaseTool[SearchInput]):
    name = "wikipedia"
    display_name = "Wikipedia"
    description = "Finds a concise encyclopedia summary for people, places, and concepts."
    input_model = SearchInput
    output_model = WikipediaOutput

    def __init__(self, *, timeout_seconds: float, enabled: bool) -> None:
        super().__init__(timeout_seconds=timeout_seconds)
        self._enabled = enabled

    def is_available(self) -> tuple[bool, str | None]:
        return (True, None) if self._enabled else (False, "Wikipedia search is disabled.")

    async def _execute(self, arguments: SearchInput) -> tuple[list[dict[str, Any]], list[ToolSource]]:
        def load() -> list[Any]:
            import wikipedia
            from langchain_community.utilities import WikipediaAPIWrapper

            # Wikipedia refuses requests that use a default library name.
            wikipedia.set_user_agent("CortexAI-Agent-demo/1.0")
            return WikipediaAPIWrapper(top_k_results=1, doc_content_chars_max=1_600).load(arguments.query)

        documents = await asyncio.to_thread(load)
        if not documents:
            return [], []
        document = documents[0]
        title = str(document.metadata.get("title") or arguments.query)[:500]
        url = str(document.metadata.get("source") or f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}")[:2048]
        summary = str(document.page_content).strip()[:1_600]
        return ([{"title": title, "url": url, "summary": summary}], [ToolSource(title=title, url=url)])
