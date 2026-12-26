from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, status

from app.api.dependencies import ConversationRepositoryDependency, VisitorDependency
from app.repositories.conversations import ConversationDetail, ConversationSummary
from app.schemas.chat import ToolExecutionResponse
from app.schemas.conversation import ConversationDetailResponse, ConversationMessageResponse, ConversationSummaryResponse
from app.schemas.chat import RetrievedContextResponse, SourceResponse

router = APIRouter(prefix="/chats", tags=["chats"])


@router.get("", response_model=list[ConversationSummaryResponse])
def list_chats(conversations: ConversationRepositoryDependency, visitor_id: VisitorDependency) -> list[ConversationSummaryResponse]:
    return [_summary_response(conversation) for conversation in conversations.list(visitor_id)]


@router.post("", response_model=ConversationDetailResponse, status_code=status.HTTP_201_CREATED)
def create_chat(conversations: ConversationRepositoryDependency, visitor_id: VisitorDependency) -> ConversationDetailResponse:
    summary = conversations.create(visitor_id, uuid4())
    return ConversationDetailResponse(**_summary_response(summary).model_dump(), messages=[])


@router.get("/{thread_id}", response_model=ConversationDetailResponse)
def get_chat(thread_id: UUID, conversations: ConversationRepositoryDependency, visitor_id: VisitorDependency) -> ConversationDetailResponse:
    conversation = conversations.get(visitor_id, thread_id)
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")
    return _detail_response(conversation)


@router.delete("/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chat(thread_id: UUID, conversations: ConversationRepositoryDependency, visitor_id: VisitorDependency) -> None:
    if not conversations.delete(visitor_id, thread_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")


def _summary_response(conversation: ConversationSummary) -> ConversationSummaryResponse:
    return ConversationSummaryResponse(
        thread_id=conversation.thread_id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


def _detail_response(conversation: ConversationDetail) -> ConversationDetailResponse:
    return ConversationDetailResponse(
        **_summary_response(conversation.summary).model_dump(),
        messages=[
            ConversationMessageResponse(
                role="user" if message.type == "human" else "assistant",
                content=message.text,
                sources=[SourceResponse(**source.__dict__) for source in message.additional_kwargs.get("sources", [])],
                contexts=[RetrievedContextResponse(**context.__dict__) for context in message.additional_kwargs.get("contexts", [])],
                tool_executions=[ToolExecutionResponse(**execution.model_dump()) for execution in message.additional_kwargs.get("tool_executions", [])],
            )
            for message in conversation.messages
        ],
    )
