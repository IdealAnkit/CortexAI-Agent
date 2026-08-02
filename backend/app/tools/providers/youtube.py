from __future__ import annotations

from typing import Any

import httpx
from pydantic import BaseModel

from app.tools.base import BaseTool
from app.tools.providers.tavily import SearchInput
from app.tools.schemas import ToolSource


class YouTubeSearchOutput(BaseModel):
    title: str
    channel: str
    duration: str | None = None
    published_at: str | None = None
    url: str


class YouTubeSearchTool(BaseTool[SearchInput]):
    name = "youtube"
    display_name = "YouTube Search"
    description = "Searches YouTube videos and returns direct video links."
    input_model = SearchInput
    output_model = YouTubeSearchOutput

    def __init__(self, *, timeout_seconds: float, enabled: bool, api_key: str, max_results: int) -> None:
        super().__init__(timeout_seconds=timeout_seconds)
        self._enabled, self._api_key, self._max_results = enabled, api_key, max_results

    def is_available(self) -> tuple[bool, str | None]:
        if not self._enabled:
            return False, "YouTube search is disabled."
        if not self._api_key:
            return False, "YouTube API key is not configured."
        return True, None

    async def _execute(self, arguments: SearchInput) -> tuple[list[dict[str, Any]], list[ToolSource]]:
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            search_response = await client.get(
                "https://www.googleapis.com/youtube/v3/search",
                params={"key": self._api_key, "q": arguments.query, "part": "snippet", "type": "video", "maxResults": self._max_results},
            )
            search_response.raise_for_status()
            videos = search_response.json().get("items", [])
            ids = [item.get("id", {}).get("videoId") for item in videos if item.get("id", {}).get("videoId")]
            duration_by_id: dict[str, str] = {}
            if ids:
                details_response = await client.get("https://www.googleapis.com/youtube/v3/videos", params={"key": self._api_key, "id": ",".join(ids), "part": "contentDetails"})
                details_response.raise_for_status()
                duration_by_id = {item["id"]: item.get("contentDetails", {}).get("duration", "") for item in details_response.json().get("items", [])}
        output = []
        for item in videos:
            video_id = item.get("id", {}).get("videoId")
            snippet = item.get("snippet", {})
            if not video_id:
                continue
            output.append({"title": str(snippet.get("title", "YouTube video"))[:500], "channel": str(snippet.get("channelTitle", ""))[:500], "duration": duration_by_id.get(video_id) or None, "published_at": snippet.get("publishedAt"), "url": f"https://www.youtube.com/watch?v={video_id}"})
        return output, [ToolSource(title=item["title"], url=item["url"]) for item in output]
