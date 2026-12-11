import os
from pathlib import PurePath

from fastapi import UploadFile


SUPPORTED_EXTENSIONS = {".pdf", ".txt"}


async def validate_upload(file: UploadFile, max_upload_mb: int) -> str:
    suffix = PurePath(file.filename or "").suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError("UNSUPPORTED_FILE_TYPE")

    content = await file.read()
    if not content:
        raise ValueError("DOCUMENT_TEXT_NOT_FOUND")

    if len(content) > max_upload_mb * 1024 * 1024:
        raise ValueError("FILE_TOO_LARGE")

    return suffix
