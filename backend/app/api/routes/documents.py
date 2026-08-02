from uuid import UUID

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.api.dependencies import DocumentServiceDependency
from app.repositories.documents import StoredDocument
from app.schemas.document import DocumentChunkResponse, DocumentResponse, UploadDocumentResponse

router = APIRouter(tags=["documents"])


@router.post("/upload/pdf", response_model=UploadDocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_pdf(documents: DocumentServiceDependency, file: UploadFile = File(...)) -> UploadDocumentResponse:
    try:
        document, result = await documents.upload(file)
    except ValueError as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)) from error
    except OSError as error:
        raise HTTPException(status_code=status.HTTP_507_INSUFFICIENT_STORAGE, detail="The PDF could not be saved to local storage.") from error
    except RuntimeError as error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Document indexing failed. Check embedding and Chroma configuration.") from error

    return UploadDocumentResponse(document_id=document.id, pages=result.pages, chunks=result.chunks, message="Document indexed successfully.")


@router.get("/documents", response_model=list[DocumentResponse])
async def list_documents(documents: DocumentServiceDependency) -> list[DocumentResponse]:
    return [_document_response(document) for document in documents.list()]


@router.get("/documents/{document_id}", response_model=DocumentResponse)
async def get_document(document_id: UUID, documents: DocumentServiceDependency) -> DocumentResponse:
    document = documents.get(document_id)
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return _document_response(document)


@router.get("/documents/{document_id}/chunks", response_model=list[DocumentChunkResponse])
async def get_document_chunks(document_id: UUID, documents: DocumentServiceDependency) -> list[DocumentChunkResponse]:
    if documents.get(document_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")
    return [
        DocumentChunkResponse(id=chunk.id, index=chunk.index, page=chunk.page, text=chunk.text, character_count=len(chunk.text))
        for chunk in documents.get_chunks(document_id)
    ]


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: UUID, documents: DocumentServiceDependency) -> None:
    try:
        deleted = documents.delete(document_id)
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
