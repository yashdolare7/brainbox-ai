from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class DocumentRecord(BaseModel):
    document_id: str
    filename: str
    file_type: str
    status: str
    chunks_count: int = 0
    created_at: datetime
    error_message: Optional[str] = None


class DocumentUploadResponse(BaseModel):
    document_id: str
    filename: str
    status: str
    chunks_created: int
    message: str


class DocumentListResponse(BaseModel):
    documents: list[DocumentRecord]

