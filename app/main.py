from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.config import GROQ_MODEL, EMBEDDING_MODEL, CHROMA_PATH, MAX_UPLOAD_MB
from app.api.routes_auth import configure as configure_auth_routes
from app.api.routes_chat import configure as configure_chat_routes
from app.api.routes_documents import configure as configure_document_routes
from app.services.auth_service import AuthService
from app.services.document_service import DocumentService
from app.services.vector_service import VectorService


app = FastAPI(title="BrainBox", version="1.0")

vector_store = VectorService(CHROMA_PATH)
document_service = DocumentService(vector_store)
auth_service = AuthService(document_service.db_path, vector_store)
app.state.auth_service = auth_service

app.include_router(configure_auth_routes(document_service))
app.include_router(configure_document_routes(document_service))
app.include_router(configure_chat_routes(vector_store, document_service))


@app.get("/")
async def root():
    return {"name": "BrainBox", "status": "running", "message": "Personal AI knowledge assistant"}


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.get("/config")
async def config():
    return {
        "groq_model": GROQ_MODEL,
        "embedding_model": EMBEDDING_MODEL,
        "max_upload_mb": MAX_UPLOAD_MB,
    }


@app.exception_handler(Exception)
async def internal_error_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_SERVER_ERROR",
                "message": "An unexpected server error occurred.",
            }
        },
    )
