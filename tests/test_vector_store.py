from unittest.mock import patch

from app.services.vector_service import VectorService


def test_vector_store_add_query_delete(tmp_path):
    with patch(
        "app.services.vector_service.embed_texts",
        return_value=[[0.1, 0.2, 0.3]],
    ):
        store = VectorService(tmp_path)
        count = store.add_chunks(
            [
                {
                    "id": "doc_test_chunk_0",
                    "text": "Binary search divides a sorted search space.",
                    "metadata": {
                        "document_id": "doc_test",
                        "document_name": "notes.txt",
                        "file_type": "txt",
                        "page_number": None,
                        "chunk_index": 0,
                    },
                }
            ]
        )
        assert count == 1

        result = store.query("What is binary search?", 5)
        assert result["documents"]

        store.delete_document("doc_test")
        assert store.collection.count() == 0
