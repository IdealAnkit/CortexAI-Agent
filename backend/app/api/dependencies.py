from functools import lru_cache
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, status
from psycopg_pool import ConnectionPool

from app.core.config import Settings, get_settings
from app.langgraph.graph import CortexGraph, GraphDependencies
from app.llm.factory import create_chat_model
from app.repositories.conversations import ConversationRepository
from app.repositories.database import create_pool
from app.repositories.documents import DocumentRepository
from app.repositories.usage import UsageRepository
from app.rag.embeddings import create_embedding_provider
from app.rag.generator import ResponseGenerator
from app.rag.indexer import DocumentIndexer
from app.rag.loader import PDFLoader
from app.rag.pipeline import RAGPipeline
from app.rag.retriever import DocumentRetriever
from app.rag.splitter import DocumentSplitter
from app.rag.vectordb import PgVectorStore
from app.services.chat_service import ChatService
from app.services.document_service import DocumentService, FileStorage
from app.tools.registry import ToolRegistry, build_tool_registry
from app.tools.tool_executor import ToolExecutor
from app.tools.planner import ToolPlanner


def get_visitor_id(x_visitor_id: Annotated[UUID, Header()]) -> UUID:
    """A random ID made by each browser. It keeps visitors' chats and documents apart."""
    return x_visitor_id


VisitorDependency = Annotated[UUID, Depends(get_visitor_id)]


@lru_cache
def get_database_pool() -> ConnectionPool:
    return create_pool(get_settings().database_url)


@lru_cache
def get_chat_service() -> ChatService:
    try:
        settings = get_settings()
        retriever = DocumentRetriever(settings, lambda: create_embedding_provider(settings), get_vector_store()) if settings.enable_rag else None
        return ChatService(
            graph=CortexGraph(
                GraphDependencies(
                    conversations=get_conversation_repository(),
                    generator=ResponseGenerator(create_chat_model(settings)),
                    retriever=retriever,
                    rag_pipeline=RAGPipeline() if retriever else None,
                    rag_enabled=settings.enable_rag,
                    tool_executor=get_tool_executor(),
                    tool_planner=get_tool_planner(),
                    tools_enabled=settings.enable_tools,
                    tool_result_max_characters=settings.tool_result_max_characters,
                    agent_max_steps=settings.agent_max_steps,
                )
            ),
            conversations=get_conversation_repository(),
            usage=get_usage_repository(),
            settings=settings,
        )
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from error


SettingsDependency = Annotated[Settings, Depends(get_settings)]
ChatServiceDependency = Annotated[ChatService, Depends(get_chat_service)]


@lru_cache
def get_tool_registry() -> ToolRegistry:
    return build_tool_registry(get_settings())


@lru_cache
def get_tool_executor() -> ToolExecutor:
    return ToolExecutor(get_tool_registry())


@lru_cache
def get_tool_planner() -> ToolPlanner:
    settings = get_settings()
    return ToolPlanner(
        create_chat_model(
            settings,
            temperature=settings.agent_planner_temperature,
            model=settings.agent_planner_model or None,
            timeout_seconds=settings.agent_planner_timeout_seconds,
            max_retries=settings.agent_planner_max_retries,
        ),
        get_tool_registry(),
        settings.agent_max_tool_calls_per_step,
    )


@lru_cache
def get_conversation_repository() -> ConversationRepository:
    return ConversationRepository(get_database_pool(), get_settings().memory_max_messages)


ConversationRepositoryDependency = Annotated[ConversationRepository, Depends(get_conversation_repository)]


@lru_cache
def get_document_repository() -> DocumentRepository:
    return DocumentRepository(get_database_pool())


@lru_cache
def get_vector_store() -> PgVectorStore:
    return PgVectorStore(get_database_pool())


@lru_cache
def get_usage_repository() -> UsageRepository:
    return UsageRepository(get_database_pool())


@lru_cache
def get_document_service() -> DocumentService:
    settings = get_settings()
    return DocumentService(
        documents=get_document_repository(),
        storage=FileStorage(settings.max_upload_size),
        indexer=DocumentIndexer(
            loader=PDFLoader(),
            splitter=DocumentSplitter(settings.chunk_size, settings.chunk_overlap),
            embedding_factory=lambda: create_embedding_provider(settings),
            vector_store=get_vector_store(),
            max_chunks=settings.max_document_chunks,
        ),
        vector_store=get_vector_store(),
        usage=get_usage_repository(),
        settings=settings,
    )


DocumentServiceDependency = Annotated[DocumentService, Depends(get_document_service)]
