import asyncio

from app.langgraph.state import GraphState
from app.langgraph.utils import node_completed, node_started
from app.repositories.conversations import ConversationRepository


class SaveMemoryNode:
    def __init__(self, conversations: ConversationRepository) -> None:
        self._conversations = conversations

    async def __call__(self, state: GraphState) -> GraphState:
        started_at = node_started("SaveMemoryNode")
        await asyncio.to_thread(
            self._conversations.append_turn,
            state["visitor_id"],
            state["thread_id"],
            state["user_message"],
            state["response"],
            state.get("sources", []),
            state.get("contexts", []),
            state.get("tool_executions", []),
        )
        node_completed("SaveMemoryNode", started_at, sources=len(state.get("sources", [])), tools=len(state.get("tool_executions", [])))
        return {}
