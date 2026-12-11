from functools import lru_cache
from typing import Iterable, List

from sentence_transformers import SentenceTransformer

from app.config import EMBEDDING_MODEL


@lru_cache(maxsize=1)
def get_embedding_model() -> SentenceTransformer:
    return SentenceTransformer(EMBEDDING_MODEL)


def embed_texts(texts: Iterable[str]) -> List[List[float]]:
    values = list(texts)
    if not values:
        return []
    embeddings = get_embedding_model().encode(values, normalize_embeddings=True)
    return embeddings.tolist()
