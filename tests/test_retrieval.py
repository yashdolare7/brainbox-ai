import pytest

from app.services.retrieval_service import retrieve_chunks


class FakeVectorStore:
    def query(self, question, top_k, document_id=None):
        return {
            "documents": [["Binary search works on sorted data."]],
            "metadatas": [
                [
                    {
                        "document_id": "doc_1",
                        "document_name": "notes.txt",
                        "page_number": None,
                        "chunk_index": 0,
                    }
                ]
            ],
            "distances": [[0.1]],
        }


def test_retrieval_returns_chunks_above_threshold():
    chunks = retrieve_chunks(FakeVectorStore(), "binary search", 5)

    assert len(chunks) == 1
    assert chunks[0]["metadata"]["document_id"] == "doc_1"


def test_retrieval_can_reject_irrelevant_context():
    class IrrelevantStore(FakeVectorStore):
        def query(self, question, top_k, document_id=None):
            return {
                "documents": [["Unrelated information."]],
                "metadatas": [
                    [
                        {
                            "document_id": "doc_1",
                            "document_name": "notes.txt",
                            "page_number": None,
                            "chunk_index": 0,
                        }
                    ]
                ],
                "distances": [[0.9]],
            }

    assert retrieve_chunks(IrrelevantStore(), "binary search", 5) == []


def test_retrieval_keeps_relevant_chunk_just_below_previous_cutoff():
    class RelevantStore(FakeVectorStore):
        def query(self, question, top_k, document_id=None):
            result = super().query(question, top_k, document_id)
            result["distances"] = [[0.57]]
            return result

    chunks = retrieve_chunks(RelevantStore(), "what is llm", 5)

    assert len(chunks) == 1
    assert chunks[0]["similarity"] == pytest.approx(0.43)


def test_retrieval_passes_owner_filter():
    class OwnerAwareStore(FakeVectorStore):
        requested_owner = None

        def query(self, question, top_k, document_id=None, owner_id=None):
            self.requested_owner = owner_id
            return super().query(question, top_k, document_id)

    store = OwnerAwareStore()
    retrieve_chunks(store, "binary search", 5, owner_id="user_123")

    assert store.requested_owner == "user_123"
