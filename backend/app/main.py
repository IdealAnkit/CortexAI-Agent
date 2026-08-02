from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.dependencies import get_conversation_repository, get_document_repository, get_vector_store
from app.api.routes.chat import router as chat_router
from app.api.routes.conversations import router as conversations_router
from app.api.routes.documents import router as documents_router
from app.core.config import get_settings


@asynccontextmanager
async def lifespan(_: FastAPI):
    repository = get_conversation_repository()
    document_repository = get_document_repository()
    vector_store = get_vector_store()
    try:
        yield
    finally:
        repository.close()
        document_repository.close()
        vector_store.close()


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(title="CortexAI-Agent API", version="0.4.0", lifespan=lifespan)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["POST", "GET", "DELETE"],
        allow_headers=["Content-Type"],
        expose_headers=["X-Thread-ID", "X-RAG-Sources", "X-Tool-Executions"],
    )
    application.include_router(chat_router)
    application.include_router(conversations_router)
    application.include_router(documents_router)

    @application.get("/health", tags=["health"])
    async def health_check() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
