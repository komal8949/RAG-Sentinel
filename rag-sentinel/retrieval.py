"""
Retrieval layer.

Order of operations (security-critical):
    1. Route the query to candidate source types (query-aware routing).
    2. Apply the RBAC gate to restrict the candidate set to chunks the user
       is allowed to see  ->  unauthorized content never enters scoring.
    3. Hybrid score (BM25 lexical + dense semantic), normalize, combine.
    4. Return top-k with per-chunk scores for explainability.
"""
from __future__ import annotations
import re
import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.metrics.pairwise import cosine_similarity

from embeddings import get_embedder
from rbac import AccessControlEngine, User

# Lightweight, transparent routing rules. Easy to replace with a classifier.
ROUTING_RULES = {
    "csv": ["salary", "compensation", "pay", "bonus", "equity", "employee",
            "directory", "headcount", "revenue", "row", "record"],
    "json_log": ["alert", "incident", "log", "audit", "event", "anomaly",
                 "breach", "isolation", "mfa", "credential"],
    "compliance": ["gdpr", "soc 2", "soc2", "compliance", "control", "retention",
                   "data subject", "regulation", "dpo", "audit review"],
    "pdf": ["report", "handbook", "policy", "roadmap", "financial", "revenue",
            "leave", "profit", "dividend", "incident", "review"],
}


def _tok(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def route_query(query: str) -> list[str]:
    """Return source types ranked by keyword overlap; all sources if no signal."""
    q = query.lower()
    scored = {
        src: sum(1 for kw in kws if kw in q) for src, kws in ROUTING_RULES.items()
    }
    hits = [src for src, s in sorted(scored.items(), key=lambda x: -x[1]) if s > 0]
    return hits or list(ROUTING_RULES.keys())


def _minmax(x: np.ndarray) -> np.ndarray:
    if x.size == 0:
        return x
    lo, hi = float(x.min()), float(x.max())
    return np.zeros_like(x) if hi - lo < 1e-9 else (x - lo) / (hi - lo)


class HybridRetriever:
    def __init__(self, chunks: list[dict], alpha: float = 0.5):
        """alpha weights dense vs lexical: score = alpha*dense + (1-alpha)*bm25."""
        self.chunks = chunks
        self.alpha = alpha
        texts = [c["text"] for c in chunks]
        self._bm25 = BM25Okapi([_tok(t) for t in texts])
        self._embedder = get_embedder().fit(texts)
        self._docs = self._embedder.doc_matrix()

    def _dense_scores(self, query: str) -> np.ndarray:
        qv = self._embedder.encode_query(query)
        return cosine_similarity(qv, self._docs).ravel()

    def search(
        self,
        query: str,
        user: User,
        acl: AccessControlEngine,
        k: int = 5,
        routed_sources: list[str] | None = None,
    ) -> tuple[list[dict], dict]:
        routed = routed_sources or route_query(query)

        # candidate mask: routed source AND authorized for this user.
        # Denied chunks are recorded per source document (deduped) with the
        # specific gate that rejected them, so the UI can show *what* was
        # withheld and *why* — not just a count.
        cand_idx, denied = [], 0
        denied_detail: dict[str, dict] = {}
        for i, c in enumerate(self.chunks):
            meta = c["metadata"]
            if meta["source_type"] not in routed:
                continue
            decision = acl.authorize(user, meta)
            if decision.allowed:
                cand_idx.append(i)
            else:
                denied += 1
                doc = meta["doc"]
                if doc not in denied_detail:
                    denied_detail[doc] = {
                        "doc": doc,
                        "source_type": meta["source_type"],
                        "classification": meta["classification"],
                        "reason": "; ".join(r for r in decision.reasons
                                            if r != "authorized"),
                    }

        trace = {"routed_sources": routed, "candidates": len(cand_idx),
                 "denied_by_rbac": denied,
                 "denied_sources": list(denied_detail.values())}
        if not cand_idx:
            return [], trace

        bm25_all = np.array(self._bm25.get_scores(_tok(query)), dtype=np.float32)
        dense_all = self._dense_scores(query)
        idx = np.array(cand_idx)
        combined = self.alpha * _minmax(dense_all[idx]) + (1 - self.alpha) * _minmax(bm25_all[idx])

        order = np.argsort(-combined)[:k]
        results = []
        for rank, o in enumerate(order):
            ci = int(idx[o])
            c = dict(self.chunks[ci])
            c["score"] = round(float(combined[o]), 4)
            c["dense"] = round(float(dense_all[ci]), 4)
            c["bm25"] = round(float(bm25_all[ci]), 4)
            c["rank"] = rank + 1
            results.append(c)
        return results, trace
