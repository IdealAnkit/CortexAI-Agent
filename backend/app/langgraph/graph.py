from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import cast
from uuid import UUID

from langgraph.graph import END, START, StateGraph

from app.langgraph.nodes.build_prompt import BuildDocumentPromptNode, BuildNormalPromptNode
from app.langgraph.nodes.generate_response import GenerateResponseNode
from app.langgraph.nodes.load_memory import LoadConversationNode
from app.langgraph.nodes.retrieve_documents import DisabledDocumentChatNode, RetrieveDocumentsNode
from app.langgraph.nodes.save_memory import SaveMemoryNode
from app.langgraph.nodes.select_mode import SelectModeNode, route_chat_mode
from app.langgraph.nodes.stream_response import StreamResponseNode
from app.langgraph.nodes.tool_decision import ToolDecisionNode
from app.langgraph.nodes.tool_execution import ToolExecutionNode
from app.langgraph.state import GraphState
from app.rag.generator import ResponseGenerator
from app.rag.pipeline import RAGPipeline
from app.rag.retriever import DocumentRetriever
from app.repositories.conversations import ConversationRepository
from app.schemas.chat import ChatMode
from app.tools.tool_executor import ToolExecutor
from app.tools.planner import ToolPlanner


@dataclass(frozen=True)
class GraphDependencies:
    conversations: ConversationRepository
    generator: ResponseGenerator
    retriever: DocumentRetriever | None
    rag_pipeline: RAGPipeline | None
    rag_enabled: bool
    tool_executor: ToolExecutor
    tool_planner: ToolPlanner
    tools_enabled: bool
    tool_result_max_characters: int
    agent_max_steps: int


class CortexGraph:
    """Compiles the LangGraph preparation and execution stages for one chat turn."""

    def __init__(self, dependencies: GraphDependencies) -> None:
        self._preparation = self._build_preparation_graph(dependencies)
        self._execution = self._build_execution_graph(dependencies)

    async def prepare(self, thread_id: UUID, message: str, mode: ChatMode, document_ids: list[UUID] | None = None) -> GraphState:
        initial_state: GraphState = {
            "thread_id": thread_id,
            "user_message": message,
            "chat_mode": mode,
            "selected_document_ids": document_ids or [],
            "metadata": {},
            "tool_calls": [],
            "tool_executions": [],
            "tool_iteration": 0,
            "continue_after_tool_execution": False,
            "agent_complete": False,
            "agent_reason": "",
            "stream": False,
        }
        return cast(GraphState, await self._preparation.ainvoke(initial_state))

    async def execute(self, state: GraphState) -> GraphState:
        return cast(GraphState, await self._execution.ainvoke({**state, "stream": False}))

    async def stream(self, state: GraphState) -> AsyncIterator[str]:
        async for event in self._execution.astream({**state, "stream": True}, stream_mode="custom"):
            if isinstance(event, str):
                yield event

    @staticmethod
    def _build_preparation_graph(dependencies: GraphDependencies):
        graph = StateGraph(GraphState)
        graph.add_node("load_conversation", LoadConversationNode(dependencies.conversations))
        graph.add_node("select_mode", SelectModeNode(dependencies.rag_enabled))
        graph.add_node("tool_decision", ToolDecisionNode(dependencies.tool_planner, dependencies.tools_enabled, dependencies.agent_max_steps))
        graph.add_node("tool_execution", ToolExecutionNode(dependencies.tool_executor))
        graph.add_node("build_normal_prompt", BuildNormalPromptNode(dependencies.tool_result_max_characters))
        graph.add_edge(START, "load_conversation")
        graph.add_edge("load_conversation", "select_mode")
        graph.add_conditional_edges(
            "select_mode",
            route_chat_mode,
            {"normal": "tool_decision", "document": "retrieve_documents"},
        )
        graph.add_conditional_edges(
            "tool_decision",
            route_tool_decision,
            {"execute": "tool_execution", "normal": "build_normal_prompt", "document": "build_document_prompt"},
        )
        graph.add_conditional_edges(
            "tool_execution",
            route_after_tool_execution,
            {"continue": "tool_decision", "normal": "build_normal_prompt", "document": "build_document_prompt"},
        )
        graph.add_edge("build_normal_prompt", END)

        if dependencies.retriever is not None and dependencies.rag_pipeline is not None:
            graph.add_node("retrieve_documents", RetrieveDocumentsNode(dependencies.retriever))
            graph.add_node("build_document_prompt", BuildDocumentPromptNode(dependencies.rag_pipeline, dependencies.tool_result_max_characters))
            graph.add_edge("retrieve_documents", "tool_decision")
            graph.add_edge("build_document_prompt", END)
        else:
            graph.add_node("retrieve_documents", DisabledDocumentChatNode())
            graph.add_node("build_document_prompt", DisabledDocumentChatNode())
            graph.add_edge("retrieve_documents", "tool_decision")
        return graph.compile(name="cortex-preparation")

    @staticmethod
    def _build_execution_graph(dependencies: GraphDependencies):
        graph = StateGraph(GraphState)
        graph.add_node("generate_response", GenerateResponseNode(dependencies.generator))
        graph.add_node("save_memory", SaveMemoryNode(dependencies.conversations))
        graph.add_node("stream_response", StreamResponseNode())
        graph.add_edge(START, "generate_response")
        graph.add_edge("generate_response", "save_memory")
        graph.add_edge("save_memory", "stream_response")
        graph.add_edge("stream_response", END)
        return graph.compile(name="cortex-execution")


def route_tool_decision(state: GraphState) -> str:
    return "execute" if state.get("tool_calls") else route_chat_mode(state)


def route_after_tool_execution(state: GraphState) -> str:
    return "continue" if state.get("continue_after_tool_execution") else route_chat_mode(state)
