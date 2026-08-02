from app.langgraph.state import GraphState
from app.langgraph.utils import node_completed, node_started
from app.tools.planner import ToolPlanner


class ToolDecisionNode:
    """Selects a small, validated tool plan for the current request."""

    def __init__(self, planner: ToolPlanner, enabled: bool, max_steps: int) -> None:
        self._planner = planner
        self._enabled = enabled
        self._max_steps = max_steps

    async def __call__(self, state: GraphState) -> GraphState:
        started_at = node_started("ToolDecisionNode")
        if not self._enabled:
            return {"tool_calls": [], "selected_tool": None, "tool_arguments": {}, "continue_after_tool_execution": False, "agent_complete": True, "agent_reason": "Tools are disabled."}
        if state.get("tool_iteration", 0) >= self._max_steps:
            return {"tool_calls": [], "selected_tool": None, "tool_arguments": {}, "continue_after_tool_execution": False, "agent_complete": True, "agent_reason": "Maximum agent steps reached."}
        plan = await self._planner.plan(state["user_message"], state.get("conversation_messages", []), state.get("tool_executions", []))
        node_completed("ToolDecisionNode", started_at, selected=[call.name for call in plan.tool_calls], complete=plan.complete)
        return {
            "tool_calls": plan.tool_calls,
            "selected_tool": plan.tool_calls[0].name if plan.tool_calls else None,
            "tool_arguments": plan.tool_calls[0].arguments if plan.tool_calls else {},
            "continue_after_tool_execution": plan.continue_after_execution,
            "agent_complete": plan.complete,
            "agent_reason": plan.reasoning,
        }
