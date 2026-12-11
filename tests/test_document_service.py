import asyncio
import sqlite3
from io import BytesIO

from fastapi import UploadFile

from app.services.document_service import DocumentService


class FakeVectorStore:
    def add_chunks(self, chunks):
        return len(chunks)


def test_index_upload_saves_complete_file_content(tmp_path, monkeypatch):
    from app.services import document_service

    content = b"sample PDF bytes"
    upload = UploadFile(
        filename="notes.pdf",
        file=BytesIO(content),
    )
    service = DocumentService(FakeVectorStore(), tmp_path / "uploads")
    monkeypatch.setattr(
        document_service,
        "extract_pdf",
        lambda path: [("Sample document text.", 1)],
    )

    result = asyncio.run(service.index_upload(upload, max_upload_mb=20))

    assert result["status"] == "indexed"
    saved_file = next((tmp_path / "uploads").iterdir())
    assert saved_file.read_bytes() == content
    with sqlite3.connect(service.db_path) as db:
        status = db.execute(
            "SELECT status FROM documents WHERE document_id = ?",
            (result["document_id"],),
        ).fetchone()[0]
    assert status == "indexed"


def test_document_listing_and_lookup_are_owner_scoped(tmp_path):
    service = DocumentService(FakeVectorStore(), tmp_path / "uploads")
    with sqlite3.connect(service.db_path) as db:
        db.executemany(
            """
            INSERT INTO documents
                (document_id, filename, file_type, status, created_at, owner_id)
            VALUES (?, ?, 'txt', 'indexed', '2026-01-01T00:00:00', ?)
            """,
            [
                ("doc_a", "private-a.txt", "user_a"),
                ("doc_b", "private-b.txt", "user_b"),
            ],
        )

    assert [doc["document_id"] for doc in service.list_documents("user_a")] == [
        "doc_a"
    ]
    assert service.get_document("doc_b", owner_id="user_a") is None
