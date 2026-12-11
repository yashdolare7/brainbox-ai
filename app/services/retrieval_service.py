from typing import Dict, Any, List, Optional

from app.config import SIMILARITY_THRESHOLD
from app.services.vector_service import VectorService


def retrieve_chunks(
    vector_store: VectorService,
    question: str,
    top_k: int,
    document_id: Optional[str] = None,
    similarity_threshold: float = SIMILARITY_THRESHOLD,
    owner_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    if owner_id is None:
        result = vector_store.query(question, top_k, document_id)
    else:
        result = vector_store.query(
            question, top_k, document_id, owner_id=owner_id
        )
    documents = result.get("documents", [[]])[0]
    metadatas = result.get("metadatas", [[]])[0]
    distances = result.get("distances", [[]])[0]

    chunks = []
    for document, metadata, distance in zip(documents, metadatas, distances):
        similarity = 1.0 - float(distance)
        if similarity >= similarity_threshold:
            chunks.append(
                {
                    "text": document,
                    "metadata": metadata,
                    "similarity": similarity,
                }
            )
    return chunks
