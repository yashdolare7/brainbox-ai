from pathlib import Path

import fitz

from app.services.extraction_service import extract_pdf, extract_txt


def test_txt_extraction(tmp_path: Path):
    path = tmp_path / "notes.txt"
    path.write_text("Binary search divides a sorted list.", encoding="utf-8")

    pages = extract_txt(path)

    assert pages[0][0] == "Binary search divides a sorted list."
    assert pages[0][1] == 1


def test_pdf_extraction_preserves_page_number(tmp_path: Path):
    path = tmp_path / "notes.pdf"
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "Binary search")
    document.save(path)
    document.close()

    pages = extract_pdf(path)

    assert pages
    assert pages[0][1] == 1
    assert "Binary search" in pages[0][0]
