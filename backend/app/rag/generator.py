from collections.abc import AsyncIterator, Sequence

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage


class ResponseGenerator:
    """Shared LLM generation boundary for normal and document chat strategies."""

    def __init__(self, chat_model: BaseChatModel) -> None:
        self._chat_model = chat_model

    async def generate(self, messages: Sequence[BaseMessage]) -> str:
        response = await self._chat_model.ainvoke(messages)
        return self.content_to_text(response.content)

    async def stream(self, messages: Sequence[BaseMessage]) -> AsyncIterator[str]:
        async for chunk in self._chat_model.astream(messages):
            text = self.content_to_text(chunk.content)
            if text:
                yield text

    @staticmethod
    def content_to_text(content: str | list[str | dict[object, object]]) -> str:
        if isinstance(content, str):
            return content
        return "".join(
            part if isinstance(part, str) else part["text"]
            for part in content
            if isinstance(part, str) or (isinstance(part, dict) and isinstance(part.get("text"), str))
        )
