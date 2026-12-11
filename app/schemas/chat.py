from typing import List, Optional

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    question: str = Field(min_length=1)
    document_id: Optional[str] = None
    top_k: Optional[int] = Field(default=None, ge=1, le=20)
    conversation_id: Optional[str] = None


class Source(BaseModel):
    document_id: str
    filename: str
    page_number: Optional[int] = None
    chunk_index: int


class ChatResponse(BaseModel):
    answer: str
    sources: List[Source]
    retrieval_count: int

