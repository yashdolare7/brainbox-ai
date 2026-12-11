import hashlib
import sqlite3
import uuid
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import UploadFile

from app.config import MAX_UPLOAD_MB

from app.config import UPLOAD_DIR
from app.services.chunking_service import chunk_pages
from app.services.extraction_service import (
    ExtractionError,
    extract_pdf,
    extract_txt,
)
from app.services.vector_service import VectorService
from app.utils.file_validation import validate_upload


class DocumentServiceError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class DocumentService:
    DEMO_OWNER_ID = "demo"
    DEMO_DOCUMENTS_DIR = Path(__file__).resolve().parent.parent / "demo_documents"

    def __init__(self, vector_store: VectorService, upload_dir: Path = UPLOAD_DIR):
        self.vector_store = vector_store
        self.upload_dir = upload_dir
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.upload_dir.parent / "brainbox.db"
        self._initialize_db()

    def _initialize_db(self) -> None:
        with sqlite3.connect(self.db_path) as db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    document_id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    chunks_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    error_message TEXT,
                    file_hash TEXT,
                    file_path TEXT,
                    owner_id TEXT NOT NULL DEFAULT 'legacy'
                )
                """
            )
            columns = {
                row[1] for row in db.execute("PRAGMA table_info(documents)")
            }
            if "owner_id" not in columns:
                db.execute(
                    "ALTER TABLE documents ADD COLUMN owner_id TEXT NOT NULL "
                    "DEFAULT 'legacy'"
                )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_documents_owner_id "
                "ON documents(owner_id)"
            )

    def _document_row(self, row: tuple) -> Dict[str, Any]:
        return {
            "document_id": row[0],
            "filename": row[1],
            "file_type": row[2],
            "status": row[3],
            "chunks_count": row[4],
            "created_at": datetime.fromisoformat(row[5]),
            "error_message": row[6],
        }

    async def index_upload(
        self,
        file: UploadFile,
        max_upload_mb: int,
        owner_id: str = "legacy",
    ) -> Dict[str, Any]:
        try:
            suffix = await validate_upload(file, max_upload_mb)
        except ValueError as exc:
            code = str(exc)
            messages = {
                "UNSUPPORTED_FILE_TYPE": "Only PDF and TXT files are supported.",
                "FILE_TOO_LARGE": f"File exceeds the configured {max_upload_mb} MB limit.",
                "DOCUMENT_TEXT_NOT_FOUND": "The uploaded file is empty.",
            }
            raise DocumentServiceError(code, messages[code]) from exc

        await file.seek(0)
        content = await file.read()
        file_hash = hashlib.sha256(content).hexdigest()

        with sqlite3.connect(self.db_path) as db:
            duplicate = db.execute(
                "SELECT document_id FROM documents "
                "WHERE file_hash = ? AND owner_id = ?",
                (file_hash, owner_id),
            ).fetchone()
        if duplicate:
            raise DocumentServiceError(
                "DUPLICATE_DOCUMENT",
                "This file has already been indexed.",
            )

        document_id = f"doc_{uuid.uuid4().hex[:12]}"
        safe_name = f"{document_id}{suffix}"
        file_path = self.upload_dir / safe_name
        file_path.write_bytes(content)
        created_at = datetime.utcnow()

        with sqlite3.connect(self.db_path) as db:
            db.execute(
                """
                INSERT INTO documents
                (document_id, filename, file_type, status, chunks_count, created_at,
                 error_message, file_hash, file_path, owner_id)
                VALUES (?, ?, ?, 'processing', 0, ?, NULL, ?, ?, ?)
                """,
                (
                    document_id,
                    file.filename or safe_name,
                    suffix.lstrip("."),
                    created_at.isoformat(),
                    file_hash,
                    str(file_path),
                    owner_id,
                ),
            )

        try:
            pages = (
                extract_pdf(file_path)
                if suffix == ".pdf"
                else extract_txt(file_path)
            )
            if not pages:
                message = (
                    "No selectable text was found. This PDF may be scanned; OCR is not supported."
                    if suffix == ".pdf"
                    else "The text file contains no usable text."
                )
                raise DocumentServiceError("DOCUMENT_TEXT_NOT_FOUND", message)

            chunks = chunk_pages(
                pages,
                document_id,
                file.filename or safe_name,
                suffix.lstrip("."),
                owner_id,
            )
            chunks_count = self.vector_store.add_chunks(chunks)

            with sqlite3.connect(self.db_path) as db:
                db.execute(
                    """
                    UPDATE documents
                    SET status = 'indexed', chunks_count = ?, error_message = NULL
                    WHERE document_id = ?
                    """,
                    (chunks_count, document_id),
                )

            return {
                "document_id": document_id,
                "filename": file.filename or safe_name,
                "status": "indexed",
                "chunks_created": chunks_count,
                "message": "Document indexed successfully.",
            }
        except DocumentServiceError as exc:
            self._mark_failed(document_id, exc.message)
            raise
        except ExtractionError as exc:
            self._mark_failed(document_id, str(exc))
            raise DocumentServiceError("DOCUMENT_TEXT_NOT_FOUND", str(exc)) from exc
        except Exception as exc:
            self._mark_failed(document_id, str(exc))
            raise DocumentServiceError(
                "INTERNAL_SERVER_ERROR",
                "An unexpected document processing error occurred.",
            ) from exc

    def _mark_failed(self, document_id: str, message: str) -> None:
        with sqlite3.connect(self.db_path) as db:
            db.execute(
                """
                UPDATE documents
                SET status = 'failed', error_message = ?
                WHERE document_id = ?
                """,
                (message, document_id),
            )

    def list_documents(self, owner_id: str = "legacy") -> List[Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as db:
            rows = db.execute(
                """
                SELECT document_id, filename, file_type, status, chunks_count,
                       created_at, error_message
                FROM documents WHERE owner_id = ? ORDER BY created_at DESC
                """,
                (owner_id,),
            ).fetchall()
        return [self._document_row(row) for row in rows]

    def get_document(
        self, document_id: str, owner_id: str = "legacy"
    ) -> Optional[Dict[str, Any]]:
        with sqlite3.connect(self.db_path) as db:
            row = db.execute(
                """
                SELECT document_id, filename, file_type, status, chunks_count,
                       created_at, error_message
                FROM documents WHERE document_id = ? AND owner_id = ?
                """,
                (document_id, owner_id),
            ).fetchone()
        return self._document_row(row) if row else None

    def delete_document(self, document_id: str, owner_id: str = "legacy") -> bool:
        with sqlite3.connect(self.db_path) as db:
            row = db.execute(
                "SELECT file_path FROM documents WHERE document_id = ? AND owner_id = ?",
                (document_id, owner_id),
            ).fetchone()
            if not row:
                return False
            db.execute(
                "DELETE FROM documents WHERE document_id = ? AND owner_id = ?",
                (document_id, owner_id),
            )

        self.vector_store.delete_document(document_id, owner_id)
        file_path = Path(row[0])
        if file_path.exists():
            file_path.unlink()
        return True

    async def ensure_demo_documents(
        self, owner_id: str = DEMO_OWNER_ID
    ) -> None:
        with sqlite3.connect(self.db_path) as db:
            rows = db.execute(
                """
                SELECT document_id, file_hash, status FROM documents
                WHERE owner_id = ?
                """,
                (owner_id,),
            ).fetchall()
        existing_hashes = {
            row[1] for row in rows if row[1] and row[2] == "indexed"
        }
        failed_documents = {
            row[1]: row[0] for row in rows if row[1] and row[2] == "failed"
        }

        for path in sorted(self.DEMO_DOCUMENTS_DIR.glob("*.txt")):
            content = path.read_bytes()
            file_hash = hashlib.sha256(content).hexdigest()
            if file_hash in existing_hashes:
                continue
            failed_document_id = failed_documents.get(file_hash)
            if failed_document_id:
                self.delete_document(failed_document_id, owner_id)
            upload = UploadFile(filename=path.name, file=BytesIO(content))
            await self.index_upload(
                upload,
                max_upload_mb=MAX_UPLOAD_MB,
                owner_id=owner_id,
            )
            existing_hashes.add(file_hash)
