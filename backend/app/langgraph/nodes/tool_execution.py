from app.langgraph.state import GraphState
from app.langgraph.utils import node_completed, node_started
from app.tools.tool_executor import ToolExecutor


class ToolExecutionNode:
    """Runs the tool plan without allowing provider failures to interrupt chat."""

    def __init__(self, executor: ToolExecutor) -> None:
        self._executor = executor

    async def __call__(self, state: GraphState) -> GraphState:
        started_at = node_started("ToolExecutionNode")
        executions = await self._executor.execute(state.get("tool_calls", []))
        all_executions = [*state.get("tool_executions", []), *executions]
        node_completed(
            "ToolExecutionNode",
            started_at,
            tools=[execution.tool_name for execution in executions],
            successful=sum(execution.success for execution in executions),
        )
        return {"tool_executions": all_executions, "tool_iteration": state.get("tool_iteration", 0) + 1}
