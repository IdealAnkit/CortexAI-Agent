from collections.abc import Sequence
from datetime import datetime

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage

SYSTEM_PROMPT = """You are CortexAI-Agent, a helpful, clear, and concise AI assistant.
Answer the user's request directly. If context is missing, ask a focused follow-up question rather than inventing details or writing code.
When providing code, always wrap it in a triple-backtick Markdown code fence and include the language identifier."""


def build_chat_messages(message: str, history: Sequence[BaseMessage]) -> list[BaseMessage]:
    """Build messages for one thread while keeping system instructions authoritative."""
    current_date = datetime.now().astimezone().date().isoformat()
    system_message = f"{SYSTEM_PROMPT}\nThe current server date is {current_date}. Use it for questions about today's date unless the user asks for a different location or time zone."
    return [SystemMessage(content=system_message), *history, HumanMessage(content=message)]
