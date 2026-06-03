"""
Pluggable dense-embedding backend.

Default backend is TF-IDF (scikit-learn): zero downloads, fully offline,
good enough to demonstrate the pipeline. For production semantic quality,
set EMBEDDING_BACKEND=sentence-transformers (requires the package and a
one-time model download) — the rest of the system is unchanged.
"""
from __future__ import annotations
import os
import numpy as np


class TfidfEmbedder:
    name = "tfidf"

    def __init__(self):
        from sklearn.feature_extraction.text import TfidfVectorizer
        self._vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
        self._fitted = False

    def fit(self, corpus: list[str]) -> "TfidfEmbedder":
        self._matrix = self._vec.fit_transform(corpus).astype(np.float32)
        self._fitted = True
        return self

    def doc_matrix(self) -> np.ndarray:
        return self._matrix  # sparse; cosine handled in retrieval

    def encode_query(self, q: str):
        return self._vec.transform([q]).astype(np.float32)


class SentenceTransformerEmbedder:
    name = "sentence-transformers"

    def __init__(self, model="all-MiniLM-L6-v2"):
        from sentence_transformers import SentenceTransformer
        self._model = SentenceTransformer(model)

    def fit(self, corpus: list[str]) -> "SentenceTransformerEmbedder":
        self._matrix = self._model.encode(
            corpus, normalize_embeddings=True, convert_to_numpy=True
        ).astype(np.float32)
        return self

    def doc_matrix(self) -> np.ndarray:
        return self._matrix

    def encode_query(self, q: str) -> np.ndarray:
        return self._model.encode(
            [q], normalize_embeddings=True, convert_to_numpy=True
        ).astype(np.float32)


def get_embedder():
    backend = os.environ.get("EMBEDDING_BACKEND", "tfidf").lower()
    if backend in ("st", "sentence-transformers"):
        return SentenceTransformerEmbedder()
    return TfidfEmbedder()
