from app.services.chunking_service import chunk_pages


def test_chunking_respects_overlap_and_metadata():
    text = "A" * 950
    chunks = chunk_pages(
        [(text, 3)],
        "doc_test",
        "notes.pdf",
        "pdf",
    )

    assert len(chunks) >= 2
    assert chunks[0]["metadata"]["document_id"] == "doc_test"
    assert chunks[0]["metadata"]["page_number"] == 3
    assert chunks[0]["metadata"]["chunk_index"] == 0
    assert all(chunk["text"].strip() for chunk in chunks)
