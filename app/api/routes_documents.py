from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, status

from app.config import MAX_UPLOAD_MB
from app.api.routes_auth import get_current_principal
from app.services.auth_service import Principal
from app.services.document_service import DocumentService, DocumentServiceError


router = APIRouter(prefix="/documents", tags=["documents"])


def configure(document_service: DocumentService) -> APIRouter:
    @router.post("/upload")
    async def upload_document(
        file: UploadFile = File(...),
        principal: Principal = Depends(get_current_principal),
    ):
        try:
            return await document_service.index_upload(
                file, MAX_UPLOAD_MB, owner_id=principal.id
            )
        except DocumentServiceError as exc:
            http_status = (
                status.HTTP_400_BAD_REQUEST
                if exc.code not in {"INTERNAL_SERVER_ERROR"}
                else status.HTTP_500_INTERNAL_SERVER_ERROR
            )
            raise HTTPException(
                status_code=http_status,
                detail={"error": {"code": exc.code, "message": exc.message}},
            ) from exc

    @router.get("")
    async def list_documents(
        principal: Principal = Depends(get_current_principal),
    ):
        return {
            "documents": document_service.list_documents(owner_id=principal.id)
        }

    @router.get("/{document_id}")
    async def get_document(
        document_id: str,
        principal: Principal = Depends(get_current_principal),
    ):
        document = document_service.get_document(
            document_id, owner_id=principal.id
        )
        if not document:
            raise HTTPException(
                status_code=404,
                detail={
                    "error": {
                        "code": "DOCUMENT_NOT_FOUND",
                        "message": "Document not found.",
                    }
                },
            )
        return document

    @router.delete("/{document_id}")
    async def delete_document(
        document_id: str,
        principal: Principal = Depends(get_current_principal),
    ):
        if not document_service.delete_document(
            document_id, owner_id=principal.id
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
        return {"message": "Document and associated vectors deleted."}

    return router
