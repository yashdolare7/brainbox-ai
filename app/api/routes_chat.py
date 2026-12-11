from fastapi import APIRouter, Depends, HTTPException

from app.api.routes_auth import get_current_principal
from app.config import TOP_K
from app.schemas.chat import ChatRequest
from app.services.auth_service import Principal
from app.services.document_service import DocumentService
from app.services.llm_service import LLMError, generate_answer
from app.services.prompt_service import build_prompt
from app.services.retrieval_service import retrieve_chunks
from app.services.vector_service import VectorService


router = APIRouter(prefix="/chat", tags=["chat"])


def configure(
    vector_store: VectorService, document_service: DocumentService
) -> APIRouter:
    @router.post("/ask")
    async def ask(
        request: ChatRequest,
        principal: Principal = Depends(get_current_principal),
    ):
        question = request.question.strip()
        if not question:
            raise HTTPException(
                status_code=400,
                detail={
                    "error": {
                        "code": "QUESTION_EMPTY",
                        "message": "Please enter a question.",
                    }
                },
            )

        if request.document_id and not document_service.get_document(
            request.document_id, owner_id=principal.id
        ):
            raise HTTPException(
                status_code=404,
                detail={
                    "error": {
                        "code": "DOCUMENT_NOT_FOUND",
                        "message": "Document not found.",
                    }
                },
            )

        chunks = retrieve_chunks(
            vector_store,
            question,
            request.top_k or TOP_K,
            request.document_id,
            owner_id=principal.id,
        )
        system_prompt, prompt = build_prompt(question, chunks)
        try:
            answer = generate_answer(system_prompt, prompt)
        except LLMError as exc:
            status_code = 401 if exc.code == "GROQ_AUTHENTICATION_ERROR" else 429 if exc.code == "GROQ_RATE_LIMIT" else 504 if exc.code == "GROQ_TIMEOUT" else 502
            raise HTTPException(
                status_code=status_code,
                detail={"error": {"code": exc.code, "message": exc.message}},
            ) from exc

        if not chunks:
            answer = f"**General answer (not found in your documents):**\n\n{answer}"

        sources = []
        for chunk in chunks:
            metadata = chunk["metadata"]
            sources.append(
                {
                    "document_id": metadata.get("document_id", ""),
                    "filename": metadata.get("document_name", "Unknown"),
                    "page_number": metadata.get("page_number"),
                    "chunk_index": metadata.get("chunk_index", 0),
                }
            )

        unique_sources = []
        seen = set()
        for source in sources:
            key = (
                source["document_id"],
                source["filename"],
                source["page_number"],
            )
            if key not in seen:
                seen.add(key)
                unique_sources.append(source)

        return {
            "answer": answer,
            "sources": unique_sources,
            "retrieval_count": len(chunks),
        }

    return router
