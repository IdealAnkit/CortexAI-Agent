from collections.abc import AsyncIterator
import json
from uuid import uuid4

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse

from app.api.dependencies import ChatServiceDependency
from app.schemas.chat import ChatRequest, ChatResponse, RetrievedContextResponse, SourceResponse, ToolExecutionResponse

router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest, chat_service: ChatServiceDependency) -> ChatResponse:
    try:
        result = await chat_service.respond(request.message.strip(), request.thread_id or uuid4(), request.mode, request.document_ids)
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="The language model could not respond.") from error

    return ChatResponse(
        response=result.response,
        thread_id=result.thread_id,
        sources=[SourceResponse(**source.__dict__) for source in result.sources],
        contexts=[RetrievedContextResponse(**context.__dict__) for context in result.contexts],
        tool_executions=[ToolExecutionResponse(**execution.model_dump()) for execution in result.tool_executions],
    )


@router.post("/chat/stream")
async def stream_chat(request: ChatRequest, chat_service: ChatServiceDependency) -> StreamingResponse:
    thread_id = request.thread_id or uuid4()
    try:
        stream = await chat_service.prepare_stream(request.message.strip(), thread_id, request.mode, request.document_ids)
        return StreamingResponse(
            _stream_response(stream.chunks),
            media_type="text/plain; charset=utf-8",
            headers={
                "Cache-Control": "no-cache",
                "X-Content-Type-Options": "nosniff",
                "X-Thread-ID": str(thread_id),
                "X-RAG-Sources": json.dumps([source.__dict__ | {"document_id": str(source.document_id)} for source in stream.sources]),
                "X-Tool-Executions": json.dumps([execution.model_dump(mode="json") for execution in stream.tool_executions]),
            },
        )
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)) from error


async def _stream_response(chunks: AsyncIterator[str]) -> AsyncIterator[str]:
    try:
        async for chunk in chunks:
            yield chunk
    except Exception:
        # A response has already started; this readable marker lets the UI report it.
        yield "\n\n[Streaming interrupted. Please try again.]"
