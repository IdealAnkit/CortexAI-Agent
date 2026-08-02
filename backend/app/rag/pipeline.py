import logging
from dataclasses import dataclass
from collections.abc import Sequence
from uuid import UUID

from langchain_core.messages import BaseMessage

from app.rag.prompt import build_rag_messages
from app.rag.retriever import DocumentRetriever
from app.rag.types import RetrievedContext, SourceCitation

logger = logging.getLogger(__name__)

NO_DOCUMENT_ANSWER = "I couldn't find that information in your uploaded documents."


@dataclass(frozen=True)
class RAGPreparation:
    messages: list[BaseMessage] | None
    sources: list[SourceCitation]
    contexts: list[RetrievedContext]
    fallback_response: str | None = None


class RAGPipeline:
    """Turns a document question into an LLM-ready, grounded prompt."""

    def __init__(self, retriever: DocumentRetriever) -> None:
        self._retriever = retriever

    async def prepare(self, question: str, history: Sequence[BaseMessage]) -> RAGPreparation:
        logger.info("Preparing RAG prompt.")
        documents = await self._retriever.retrieve(question)
        return self.prepare_from_documents(question, history, documents)

    @classmethod
    def prepare_from_documents(cls, question: str, history: Sequence[BaseMessage], documents: Sequence[object]) -> RAGPreparation:
        if not documents:
            return RAGPreparation(messages=None, sources=[], contexts=[], fallback_response=NO_DOCUMENT_ANSWER)

        sources = cls._sources_from_documents(documents)
        return RAGPreparation(
            messages=build_rag_messages(question, history, documents),
            sources=sources,
            contexts=cls._contexts_from_documents(documents),
        )

    @staticmethod
    def _sources_from_documents(documents: Sequence[object]) -> list[SourceCitation]:
        unique_sources: dict[tuple[UUID, int], SourceCitation] = {}
        for document in documents:
            metadata = getattr(document, "metadata", {})
            try:
                source = SourceCitation(
                    document_id=UUID(str(metadata["document_id"])),
                    filename=str(metadata.get("filename", "Document")),
                    page=int(metadata.get("page_number", 0)) + 1,
                )
            except (KeyError, TypeError, ValueError):
                logger.warning("Skipping retrieved document with incomplete citation metadata.")
                continue
            unique_sources[(source.document_id, source.page)] = source
        return list(unique_sources.values())

    @staticmethod
    def _contexts_from_documents(documents: Sequence[object]) -> list[RetrievedContext]:
        contexts: list[RetrievedContext] = []
        for chunk_order, document in enumerate(documents, start=1):
            metadata = getattr(document, "metadata", {})
            text = getattr(document, "page_content", "")
            try:
                contexts.append(
                    RetrievedContext(
                        document_id=UUID(str(metadata["document_id"])),
                        filename=str(metadata.get("filename", "Document")),
                        page=int(metadata.get("page_number", 0)) + 1,
                        chunk_order=chunk_order,
                        text=str(text),
                    )
                )
            except (KeyError, TypeError, ValueError):
                logger.warning("Skipping retrieved document with incomplete context metadata.")
        return contexts
