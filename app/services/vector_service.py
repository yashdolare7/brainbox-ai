from pathlib import Path
from typing import Any, Dict, List, Optional

import chromadb

from app.config import CHROMA_PATH
from app.services.embedding_service import embed_texts


class VectorService:
    def __init__(self, path: Path = CHROMA_PATH):
        self.client = chromadb.PersistentClient(path=str(path))
        self.collection = self.client.get_or_create_collection(
            name="brainbox_documents",
            metadata={"hnsw:space": "cosine"},
        )

    def add_chunks(self, chunks: List[Dict[str, Any]]) -> int:
        if not chunks:
            return 0
        embeddings = embed_texts(chunk["text"] for chunk in chunks)
        metadatas = [
            {key: value for key, value in chunk["metadata"].items() if value is not None}
            for chunk in chunks
        ]
        self.collection.add(
            ids=[chunk["id"] for chunk in chunks],
            documents=[chunk["text"] for chunk in chunks],
            embeddings=embeddings,
            metadatas=metadatas,
        )
        return len(chunks)

    def query(
        self,
        question: str,
        top_k: int,
        document_id: Optional[str] = None,
        owner_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        embedding = embed_texts([question])[0]
        filters = []
        if owner_id is not None:
            filters.append({"owner_id": owner_id})
        if document_id is not None:
            filters.append({"document_id": document_id})
        where = (
            filters[0]
            if len(filters) == 1
            else {"$and": filters}
            if filters
            else None
        )
        return self.collection.query(
            query_embeddings=[embedding],
            n_results=min(top_k, max(1, self.collection.count())),
            where=where,
            include=["documents", "metadatas", "distances"],
        )

    def set_document_owner(self, document_id: str, owner_id: str) -> None:
        result = self.collection.get(
            where={"document_id": document_id},
            include=["metadatas"],
        )
        ids = result.get("ids", [])
        metadatas = result.get("metadatas", [])
        if ids:
            self.collection.update(
                ids=ids,
                metadatas=[
                    {**(metadata or {}), "owner_id": owner_id}
                    for metadata in metadatas
                ],
            )

    def delete_document(
        self, document_id: str, owner_id: Optional[str] = None
    ) -> None:
        filters = [{"document_id": document_id}]
        if owner_id is not None:
            filters.append({"owner_id": owner_id})
        where = (
            filters[0] if len(filters) == 1 else {"$and": filters}
        )
        self.collection.delete(where=where)
