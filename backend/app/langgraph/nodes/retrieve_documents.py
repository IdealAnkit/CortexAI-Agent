import logging

from openai import RateLimitError

from app.langgraph.state import GraphState
from app.langgraph.utils import node_completed, node_started
from app.rag.retriever import DocumentRetriever

logger = logging.getLogger(__name__)


class RetrieveDocumentsNode:
    def __init__(self, retriever: DocumentRetriever) -> None:
        self._retriever = retriever

    async def __call__(self, state: GraphState) -> GraphState:
        started_at = node_started("RetrieveDocumentsNode")
        try:
            documents = await self._retriever.retrieve(state["visitor_id"], state["user_message"], state.get("selected_document_ids"))
        except RateLimitError:
            raise
        except Exception as error:
            # Saying "not found in your documents" here would be wrong, because nothing was searched.
            logger.exception("RetrieveDocumentsNode failed.")
            raise RuntimeError("Document search is not available right now. Please try again in a minute.") from error
        node_completed("RetrieveDocumentsNode", started_at, documents=len(documents))
        return {"retrieved_documents": documents}


class DisabledDocumentChatNode:
    async def __call__(self, state: GraphState) -> GraphState:
        raise ValueError("Document chat is disabled. Set ENABLE_RAG=true to enable it.")
