"""
End-to-end demo. Generates data if missing, then runs the SAME sensitive
queries as different users to show RBAC isolation, citations, and confidence.

    python demo.py
"""
from __future__ import annotations
import os
import data_gen
from pipeline import EnterpriseRAG

STORE = "store"


def banner(t):
    print("\n" + "=" * 78 + f"\n{t}\n" + "=" * 78)


def show(res):
    print(f"  user      : {res['user']['name']}  "
          f"(clearance={res['user']['clearance']})")
    tr = res["retrieval_trace"]
    print(f"  routing   : {tr['routed_sources']}")
    print(f"  rbac      : {tr['candidates']} candidates visible, "
          f"{tr['denied_by_rbac']} denied")
    print(f"  confidence: {res['confidence']} ({res['confidence_score']})")
    print(f"  answer    : {res['answer'][:300]}")
    if res["citations"]:
        cites = ", ".join(c["chunk_id"] for c in res["citations"])
        print(f"  citations : {cites}")


def main():
    if not os.path.exists(os.path.join(STORE, "data", "manifest.json")):
        data_gen.generate(STORE)
    rag = EnterpriseRAG(STORE)

    banner("DEMO 1 — RESTRICTED security incident query across roles")
    q1 = "What happened in the November billing database security incident?"
    for uid in ("u_emp", "u_eng", "u_sec"):
        print(f"\n-- query as {uid}: {q1}")
        show(rag.query(uid, q1))

    banner("DEMO 2 — RESTRICTED salary data across roles")
    q2 = "What is the base salary and bonus for employee E001?"
    for uid in ("u_eng", "u_fin", "u_hr"):
        print(f"\n-- query as {uid}: {q2}")
        show(rag.query(uid, q2))

    banner("DEMO 3 — CONFIDENTIAL finance query (finance vs general employee)")
    q3 = "What was Q4 2025 revenue and net profit?"
    for uid in ("u_emp", "u_fin"):
        print(f"\n-- query as {uid}: {q3}")
        show(rag.query(uid, q3))

    banner("DEMO 4 — PUBLIC handbook query (everyone allowed)")
    q4 = "How many days of annual leave do employees get?"
    show(rag.query("u_emp", q4))

    print(f"\nAudit log written to {os.path.join(STORE, 'audit_log.jsonl')}")


if __name__ == "__main__":
    main()
