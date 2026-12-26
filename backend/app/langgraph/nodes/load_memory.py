import asyncio

from app.langgraph.state import GraphState
from app.langgraph.utils import node_completed, node_started
from app.repositories.conversations import ConversationRepository


class LoadConversationNode:
    def __init__(self, conversations: ConversationRepository) -> None:
        self._conversations = conversations

    async def __call__(self, state: GraphState) -> GraphState:
        started_at = node_started("LoadConversationNode")
        conversation = await asyncio.to_thread(self._conversations.get, state["visitor_id"], state["thread_id"])
        messages = conversation.messages if conversation else []
        node_completed("LoadConversationNode", started_at, messages=len(messages))
        return {"conversation_messages": messages}
