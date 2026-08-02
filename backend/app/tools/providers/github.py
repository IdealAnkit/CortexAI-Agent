from __future__ import annotations

from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field

from app.tools.base import BaseTool
from app.tools.schemas import ToolSource


class GitHubSearchInput(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    search_type: Literal["repositories", "users", "code", "issues"] = "repositories"


class GitHubSearchOutput(BaseModel):
    title: str
    url: str
    repository: str | None = None
    description: str | None = None
    stars: int | None = None
    language: str | None = None
    user: str | None = None
    state: str | None = None
    path: str | None = None


class GitHubSearchTool(BaseTool[GitHubSearchInput]):
    name = "github"
    display_name = "GitHub Search"
    description = "Searches public GitHub repositories, users, code, or issues."
    input_model = GitHubSearchInput
    output_model = GitHubSearchOutput

    def __init__(self, *, timeout_seconds: float, enabled: bool, token: str, max_results: int) -> None:
        super().__init__(timeout_seconds=timeout_seconds)
        self._enabled, self._token, self._max_results = enabled, token, max_results

    def is_available(self) -> tuple[bool, str | None]:
        return (True, None) if self._enabled else (False, "GitHub search is disabled.")

    async def _execute(self, arguments: GitHubSearchInput) -> tuple[list[dict[str, Any]], list[ToolSource]]:
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        async with httpx.AsyncClient(timeout=self.timeout_seconds, headers=headers) as client:
            response = await client.get(f"https://api.github.com/search/{arguments.search_type}", params={"q": arguments.query, "per_page": self._max_results})
            response.raise_for_status()
        output = [self._item(item, arguments.search_type) for item in response.json().get("items", [])[: self._max_results]]
        return output, [ToolSource(title=item["title"], url=item["url"]) for item in output if item.get("url")]

    @staticmethod
    def _item(item: dict[str, Any], search_type: str) -> dict[str, Any]:
        if search_type == "repositories":
            return {"title": item.get("full_name", "Untitled repository"), "repository": item.get("full_name"), "description": item.get("description") or "", "stars": item.get("stargazers_count", 0), "language": item.get("language"), "url": item.get("html_url", "")}
        if search_type == "users":
            return {"title": item.get("login", "GitHub user"), "user": item.get("login"), "description": item.get("type", "User"), "url": item.get("html_url", "")}
        if search_type == "issues":
            return {"title": item.get("title", "GitHub issue"), "repository": item.get("repository_url", "").rsplit("/", 1)[-1], "state": item.get("state"), "url": item.get("html_url", "")}
        return {"title": item.get("name", "GitHub code result"), "repository": item.get("repository", {}).get("full_name", ""), "path": item.get("path", ""), "url": item.get("html_url", "")}
