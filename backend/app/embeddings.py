"""
Local embedding component — deliberately isolated behind a tiny interface so
it can be swapped (e.g. for bge-small, OpenAI-compatible embeddings, etc.)
without touching any other module. Groq does not serve an embeddings endpoint,
so we run a small sentence-transformers model locally/CPU.
"""
from functools import lru_cache
from typing import List
from sentence_transformers import SentenceTransformer
from .config import settings

_model = None


def get_model():
    global _model
    if _model is None:
        _model = SentenceTransformer(settings.embedding_model)
    return _model


def embed_texts(texts: List[str]) -> List[List[float]]:
    if not texts:
        return []
    model = get_model()
    vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    return [v.tolist() for v in vectors]


def embed_query(text: str) -> List[float]:
    return embed_texts([text])[0]
