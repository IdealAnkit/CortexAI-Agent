from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class SourceCitation:
    document_id: UUID
    filename: str
    page: int


@dataclass(frozen=True)
class RetrievedContext:
    document_id: UUID
    filename: str
    page: int
    chunk_order: int
    text: str
