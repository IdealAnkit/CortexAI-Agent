from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel


DocumentStatus = Literal["processing", "completed", "failed"]


class UploadDocumentResponse(BaseModel):
    success: bool = True
    document_id: UUID
    pages: int
    chunks: int
    message: str


class DocumentResponse(BaseModel):
    id: UUID
    filename: str
    original_filename: str
    size: int
    total_pages: int
    total_chunks: int
    upload_time: datetime
    status: DocumentStatus
    error_message: str | None = None


class DocumentChunkResponse(BaseModel):
    id: str
    index: int
    page: int | None
    text: str
    character_count: int
