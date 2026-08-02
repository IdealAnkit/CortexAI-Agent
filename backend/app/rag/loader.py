from pathlib import Path
from uuid import UUID

from langchain_community.document_loaders import PyPDFLoader
from langchain_core.documents import Document


class PDFLoader:
    def load(self, file_path: Path, document_id: UUID, original_filename: str) -> list[Document]:
        try:
            pages = PyPDFLoader(str(file_path)).load()
        except Exception as error:
            raise ValueError("The PDF could not be read. It may be corrupted or password protected.") from error

        if not pages:
            raise ValueError("The PDF contains no readable pages.")

        for page in pages:
            page.metadata.update(
                {
                    "document_id": str(document_id),
                    "source": str(file_path),
                    "filename": original_filename,
                    "page_number": int(page.metadata.get("page", 0)) + 1,
                }
            )
        return pages
