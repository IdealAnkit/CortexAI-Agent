from __future__ import annotations

import re

from app.tools.schemas import AgentPlan, ToolCall


class FastToolRouter:
    """Bypass model planning for unambiguous, single-tool requests.

    The router is deliberately conservative: any ambiguous or multi-step request is
    left to ``ToolPlanner``. These capability-level routes keep common lookups from
    paying for a full planner completion before an external request can begin.
    """

    _CURRENT_FACT = re.compile(
        r"\b(?:current|today(?:'s|s| is)?|latest|recent|right now|weather|forecast|news)\b",
        flags=re.IGNORECASE,
    )
    _CURRENT_DATE = re.compile(r"\b(?:what(?:'s| is)?\s+(?:the\s+)?date|today(?:'s|s| is)?\s+(?:the\s+)?date)\b", flags=re.IGNORECASE)
    _YOUTUBE = re.compile(r"\b(?:youtube|video|videos)\b", flags=re.IGNORECASE)
    _GITHUB = re.compile(r"\b(?:github|repositories|repository|repos?)\b", flags=re.IGNORECASE)
    _WIKIPEDIA = re.compile(r"^\s*(?:who|what)\s+(?:is|was|are|were)\s+", flags=re.IGNORECASE)
    # A plain sum such as "What is 1234 * 57?", with at least one operator between numbers.
    _ARITHMETIC = re.compile(r"^\s*(?:what(?:'s|\s+is)\s+|calculate\s+)?([\d\s.+*/%^()\-]*\d\s*[+*/%^\-]\s*[\d(][\d\s.+*/%^()\-]*?)\s*[=?.]*\s*$", flags=re.IGNORECASE)
    _CONVERSATION = re.compile(r"\b(?:i|my|me|we|our|you|your|this|that|these|those|it)\b", flags=re.IGNORECASE)
    _CASUAL_MESSAGE = re.compile(
        r"^\s*(?:hi|hello|hey|hiya|yo|good\s+(?:morning|afternoon|evening)|thanks|thank\s+you|how\s+are\s+you|what\s+can\s+you\s+do)[!?.\s]*$",
        flags=re.IGNORECASE,
    )

    def plan(self, user_message: str, available_tools: set[str]) -> AgentPlan | None:
        query = user_message.strip()
        if not query:
            return AgentPlan(complete=True, reasoning="Empty message does not require tools.")
        if self._CASUAL_MESSAGE.fullmatch(query):
            return AgentPlan(complete=True, reasoning="Casual conversation does not require external information.")
        if self._CURRENT_DATE.search(query):
            return AgentPlan(complete=True, reasoning="The server date is already available in the response prompt.")
        arithmetic = self._ARITHMETIC.fullmatch(query)
        # Digits joined only by hyphens are more likely a date or a phone number.
        if arithmetic and "calculator" in available_tools and not re.fullmatch(r"\d+(?:-\d+)+", query):
            return AgentPlan(
                complete=False,
                tool_calls=[ToolCall(name="calculator", arguments={"expression": arithmetic.group(1).strip()})],
                reasoning="Plain arithmetic.",
            )
        if self._YOUTUBE.search(query) and "youtube" in available_tools:
            return self._single("youtube", query, "Clear request for YouTube videos.")
        if self._GITHUB.search(query) and "github" in available_tools:
            return self._single("github", query, "Clear request for GitHub search.")
        if self._CURRENT_FACT.search(query):
            search_tool = "tavily" if "tavily" in available_tools else "duckduckgo" if "duckduckgo" in available_tools else None
            if search_tool is not None:
                return self._single(search_tool, query, "Current or time-sensitive fact requires web search.")
        topic = self._WIKIPEDIA.sub("", query).strip(" ?.!")
        if topic and topic != query.strip(" ?.!") and "wikipedia" in available_tools and not self._CONVERSATION.search(topic):
            return self._single("wikipedia", topic, "Clear stable encyclopedia lookup.")
        return None

    @staticmethod
    def _single(name: str, query: str, reasoning: str) -> AgentPlan:
        return AgentPlan(complete=False, tool_calls=[ToolCall(name=name, arguments={"query": query})], reasoning=reasoning)
