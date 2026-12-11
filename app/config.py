import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent


def int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def float_env(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
CHROMA_PATH = Path(os.getenv("CHROMA_PATH", str(BASE_DIR / "data" / "chroma")))
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "data" / "uploads")))
EMBEDDING_MODEL = os.getenv(
    "EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
)
CHUNK_SIZE = int_env("CHUNK_SIZE", 800)
CHUNK_OVERLAP = int_env("CHUNK_OVERLAP", 150)
TOP_K = int_env("TOP_K", 5)
SIMILARITY_THRESHOLD = float_env("SIMILARITY_THRESHOLD", 0.35)
MAX_UPLOAD_MB = int_env("MAX_UPLOAD_MB", 20)
AUTH_SESSION_HOURS = int_env("AUTH_SESSION_HOURS", 12)
DEMO_SESSION_HOURS = int_env("DEMO_SESSION_HOURS", 2)
LEGACY_CLAIM_TTL_MINUTES = int_env("LEGACY_CLAIM_TTL_MINUTES", 15)
LEGACY_DOCUMENT_OWNER_EMAIL = os.getenv(
    "LEGACY_DOCUMENT_OWNER_EMAIL", ""
).strip().casefold()
SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
SMTP_PORT = int_env("SMTP_PORT", 587)
SMTP_USERNAME = os.getenv("SMTP_USERNAME", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM_EMAIL = os.getenv("SMTP_FROM_EMAIL", "").strip()
SMTP_USE_TLS = os.getenv("SMTP_USE_TLS", "true").strip().casefold() == "true"

CHROMA_PATH.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

