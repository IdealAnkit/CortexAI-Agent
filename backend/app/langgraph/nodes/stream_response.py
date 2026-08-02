from app.langgraph.state import GraphState
from app.langgraph.utils import node_completed, node_started


class StreamResponseNode:
    async def __call__(self, state: GraphState) -> GraphState:
        started_at = node_started("StreamResponseNode")
        node_completed("StreamResponseNode", started_at, streamed=bool(state.get("stream")))
        return {}
