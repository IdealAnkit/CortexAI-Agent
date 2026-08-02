from app.langgraph.state import GraphState
from app.langgraph.utils import node_completed, node_started
from app.llm.prompts import build_chat_messages
from app.rag.pipeline import RAGPipeline
from app.tools.utils import append_tool_context


class BuildNormalPromptNode:
    def __init__(self, tool_result_max_characters: int) -> None:
        self._tool_result_max_characters = tool_result_max_characters

    async def __call__(self, state: GraphState) -> GraphState:
        started_at = node_started("BuildNormalPromptNode")
        prompt = append_tool_context(
            build_chat_messages(state["user_message"], state.get("conversation_messages", [])),
            state.get("tool_executions", []),
            self._tool_result_max_characters,
        )
        node_completed("BuildNormalPromptNode", started_at, messages=len(prompt))
        return {"prompt": prompt, "sources": [], "contexts": [], "fallback_response": None}


class BuildDocumentPromptNode:
    def __init__(self, pipeline: RAGPipeline, tool_result_max_characters: int) -> None:
        self._pipeline = pipeline
        self._tool_result_max_characters = tool_result_max_characters

    async def __call__(self, state: GraphState) -> GraphState:
        started_at = node_started("BuildDocumentPromptNode")
        preparation = self._pipeline.prepare_from_documents(
            state["user_message"], state.get("conversation_messages", []), state.get("retrieved_documents", [])
        )
        node_completed("BuildDocumentPromptNode", started_at, sources=len(preparation.sources), contexts=len(preparation.contexts))
        return {
            "prompt": append_tool_context(preparation.messages or [], state.get("tool_executions", []), self._tool_result_max_characters),
            "sources": preparation.sources,
            "contexts": preparation.contexts,
            "fallback_response": preparation.fallback_response,
        }
