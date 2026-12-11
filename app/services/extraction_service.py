from pathlib import Path
from typing import List, Tuple

import fitz


class ExtractionError(Exception):
    pass


def normalize_text(text: str) -> str:
    lines = [line.strip() for line in text.splitlines()]
    text = "\n".join(line for line in lines if line)
    return " ".join(text.split())


def extract_pdf(path: Path) -> List[Tuple[str, int]]:
    pages = []
    try:
        with fitz.open(path) as document:
            for page_number, page in enumerate(document, start=1):
                text = normalize_text(page.get_text("text"))
                if text:
                    pages.append((text, page_number))
    except Exception as exc:
        raise ExtractionError(f"Could not read PDF: {exc}") from exc
    return pages


def extract_txt(path: Path) -> List[Tuple[str, int]]:
    for encoding in ("utf-8-sig", "utf-16", "utf-8", "cp1252"):
        try:
            text = path.read_text(encoding=encoding)
            text = normalize_text(text)
            return [(text, 1)] if text else []
        except UnicodeDecodeError:
            continue
        except Exception as exc:
            raise ExtractionError(f"Could not read text file: {exc}") from exc
    raise ExtractionError("Could not decode the text file.")
