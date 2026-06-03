"""
Orchestrator: ties RBAC, routing, hybrid retrieval, and grounded generation
into one query() call, and writes an immutable audit record for every query.
"""
from __future__ import annotations
import json
import os
import time
from datetime import datetime, timezone

from rbac import load_engine, User
from ingestion import ingest
from retrieval import HybridRetriever
from generation import generate


class EnterpriseRAG:
    def __init__(self, store_dir: str = "store", k: int = 5, alpha: float = 0.5):
        self.store_dir = store_dir
        self.k = k
        self.acl = load_engine(os.path.join(store_dir, "policies"))
        chunks = [c.to_dict() for c in ingest(store_dir)]
        self.retriever = HybridRetriever(chunks, alpha=alpha)
        self.audit_path = os.path.join(store_dir, "audit_log.jsonl")

    def users(self) -> dict[str, User]:
        return self.acl.users

    def query(self, user_id: str, question: str, k: int | None = None) -> dict:
        user = self.acl.users.get(user_id)
        if user is None:
            raise ValueError(f"unknown user '{user_id}'")
        t0 = time.time()
        chunks, trace = self.retriever.search(
            question, user, self.acl, k=k or self.k
        )
        result = generate(question, chunks)
        result.update({
            "user": {"id": user.user_id, "name": user.name,
                     "clearance": self.acl.effective_clearance(user).name,
                     "roles": list(user.roles)},
            "retrieval_trace": trace,
            "latency_ms": round((time.time() - t0) * 1000, 1),
        })
        self._audit(user, question, result)
        return result

    def _audit(self, user: User, question: str, result: dict) -> None:
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "user_id": user.user_id,
            "roles": list(user.roles),
            "question": question,
            "routed_sources": result["retrieval_trace"]["routed_sources"],
            "candidates": result["retrieval_trace"]["candidates"],
            "denied_by_rbac": result["retrieval_trace"]["denied_by_rbac"],
            "withheld_docs": [d["doc"] for d in
                              result["retrieval_trace"].get("denied_sources", [])],
            "returned_chunks": [c["chunk_id"] for c in result["citations"]],
            "confidence": result["confidence"],
        }
        with open(self.audit_path, "a") as f:
            f.write(json.dumps(record) + "\n")
