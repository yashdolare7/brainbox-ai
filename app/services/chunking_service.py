from typing import Iterable, List, Dict, Any

from app.config import CHUNK_SIZE, CHUNK_OVERLAP


def chunk_pages(
    pages: Iterable[tuple[str, int]],
    document_id: str,
    document_name: str,
    file_type: str,
    owner_id: str = "legacy",
) -> List[Dict[str, Any]]:
    chunks = []
    chunk_index = 0

    for text, page_number in pages:
        start = 0
        while start < len(text):
            end = min(start + CHUNK_SIZE, len(text))
            chunk = text[start:end].strip()
            if chunk:
                chunks.append(
                    {
                        "id": f"{document_id}_chunk_{chunk_index}",
                        "text": chunk,
                        "metadata": {
                            "document_id": document_id,
                            "document_name": document_name,
                            "file_type": file_type,
                            "owner_id": owner_id,
                            "page_number": page_number if file_type == "pdf" else None,
                            "chunk_index": chunk_index,
                        },
                    }
                )
                chunk_index += 1
            if end == len(text):
                break
            start = max(0, end - CHUNK_OVERLAP)

    return chunks
