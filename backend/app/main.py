import logging
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from openai import RateLimitError
from psycopg_pool import PoolTimeout

from app.api.dependencies import get_database_pool
from app.api.routes.chat import router as chat_router
from app.api.routes.conversations import router as conversations_router
from app.api.routes.documents import router as documents_router
from app.api.routes.chat import AI_BUSY_MESSAGE
from app.core.config import get_settings
from app.repositories.usage import DailyLimitReached

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    if get_database_pool.cache_info().currsize:
        get_database_pool().close()


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(title="CortexAI-Agent API", version="0.4.0", lifespan=lifespan)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["POST", "GET", "DELETE"],
        allow_headers=["Content-Type", "X-Visitor-ID"],
        expose_headers=["X-Thread-ID", "X-RAG-Sources", "X-Tool-Executions"],
    )
    application.include_router(chat_router)
    application.include_router(conversations_router)
    application.include_router(documents_router)

    @application.get("/health", tags=["health"])
    def health_check() -> dict[str, str]:
        with get_database_pool().connection() as connection:
            connection.execute("SELECT 1")
        return {"status": "ok", "database": "ok"}

    @application.exception_handler(DailyLimitReached)
    async def daily_limit_reached(_: Request, error: DailyLimitReached) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=429)

    @application.exception_handler(RateLimitError)
    async def ai_busy(_: Request, error: RateLimitError) -> JSONResponse:
        logger.warning("AI provider rate limit reached.")
        return JSONResponse({"detail": AI_BUSY_MESSAGE}, status_code=429)

    @application.exception_handler(PoolTimeout)
    @application.exception_handler(psycopg.OperationalError)
    async def database_unavailable(_: Request, error: Exception) -> JSONResponse:
        logger.error("Database unavailable: %s", type(error).__name__)
        return JSONResponse({"detail": "The database is not reachable right now. Please try again in a minute."}, status_code=503)

    return application


app = create_app()
