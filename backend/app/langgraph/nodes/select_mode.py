from app.langgraph.state import GraphState
from app.langgraph.utils import node_completed, node_started


class SelectModeNode:
    def __init__(self, rag_enabled: bool) -> None:
        self._rag_enabled = rag_enabled

    async def __call__(self, state: GraphState) -> GraphState:
        started_at = node_started("SelectModeNode")
        if state["chat_mode"] == "documents" and not self._rag_enabled:
            raise ValueError("Document chat is disabled. Set ENABLE_RAG=true to enable it.")
        node_completed("SelectModeNode", started_at, mode=state["chat_mode"])
        return {}


def route_chat_mode(state: GraphState) -> str:
    return "document" if state["chat_mode"] == "documents" else "normal"
