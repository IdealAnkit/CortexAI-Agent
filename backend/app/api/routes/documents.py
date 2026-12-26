from uuid import UUID

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from openai import RateLimitError

from app.api.dependencies import DocumentServiceDependency, VisitorDependency
from app.repositories.documents import StoredDocument
from app.repositories.usage import DailyLimitReached
from app.schemas.document import DocumentChunkResponse, DocumentResponse, UploadDocumentResponse

router = APIRouter(tags=["documents"])


@router.post("/upload/pdf", response_model=UploadDocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_pdf(documents: DocumentServiceDependency, visitor_id: VisitorDependency, file: UploadFile = File(...)) -> UploadDocumentResponse:
    try:
        document, result = await documents.upload(visitor_id, file)
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)) from error
    except OSError as error:
        raise HTTPException(status_code=status.HTTP_507_INSUFFICIENT_STORAGE, detail="The PDF could not be saved.") from error
    except RuntimeError as error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)) from error
    except (DailyLimitReached, RateLimitError):
        raise
    except Exception as error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Document indexing failed. Please try again.") from error

    return UploadDocumentResponse(document_id=document.id, pages=result.pages, chunks=result.chunks, message="Document indexed successfully.")


@router.get("/documents", response_model=list[DocumentResponse])
def list_documents(documents: DocumentServiceDependency, visitor_id: VisitorDependency) -> list[DocumentResponse]:
    return [_document_response(document) for document in documents.list(visitor_id)]


@router.get("/documents/{document_id}", response_model=DocumentResponse)
def get_document(document_id: UUID, documents: DocumentServiceDependency, visitor_id: VisitorDependency) -> DocumentResponse:
    document = documents.get(visitor_id, document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return _document_response(document)


@router.get("/documents/{document_id}/chunks", response_model=list[DocumentChunkResponse])
def get_document_chunks(document_id: UUID, documents: DocumentServiceDependency, visitor_id: VisitorDependency) -> list[DocumentChunkResponse]:
    if documents.get(visitor_id, document_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return [
        DocumentChunkResponse(id=chunk.id, index=chunk.index, page=chunk.page, text=chunk.text, character_count=len(chunk.text))
        for chunk in documents.get_chunks(document_id)
    ]


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: UUID, documents: DocumentServiceDependency, visitor_id: VisitorDependency) -> None:
    try:
        deleted = documents.delete(visitor_id, document_id)
    except Exception as error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Document deletion failed. Please try again.") from error
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")


def _document_response(document: StoredDocument) -> DocumentResponse:
    return DocumentResponse(
        id=document.id,
        filename=document.filename,
        original_filename=document.original_filename,
        size=document.size,
        total_pages=document.total_pages,
        total_chunks=document.total_chunks,
        upload_time=document.upload_time,
        status=document.status,
        error_message=document.error_message,
    )
