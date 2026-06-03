"""Streamlit console for RAG·Sentinel — same engine as api.py / demo.py.

    pip install streamlit
    streamlit run streamlit_app.py

Pick an identity, ask a question, and see the grounded answer, citations,
confidence, the full retrieval trace, and every RBAC decision side by side.
"""
from __future__ import annotations
import os
import streamlit as st

import data_gen
from pipeline import EnterpriseRAG

STORE = os.environ.get("RAG_STORE", "store")

st.set_page_config(page_title="RAG·Sentinel — Enterprise RAG Intelligence",
                   layout="wide")


@st.cache_resource
def get_rag() -> EnterpriseRAG:
    if not os.path.exists(os.path.join(STORE, "data", "manifest.json")):
        data_gen.generate(STORE)
    return EnterpriseRAG(STORE)


rag = get_rag()
users = list(rag.acl.users.values())

st.title("🔐 RAG·Sentinel — Enterprise RAG Intelligence")
st.caption("Access-aware retrieval-augmented generation — the answer changes with "
           "*who* is asking. RBAC is enforced at the retrieval layer, before any "
           "content reaches the model, so no prompt injection can leak restricted data.")

SAMPLES = [
    "What happened in the November billing database security incident?",
    "What is the base salary and bonus for employee E001?",
    "What was Q4 2025 revenue and net profit?",
    "How many days of annual leave do employees get?",
    "What does our GDPR data retention policy say?",
]

col_id, col_q = st.columns([1, 3])
with col_id:
    uid = st.selectbox(
        "Identity",
        [u.user_id for u in users],
        format_func=lambda k: (f"{rag.acl.users[k].name}  ·  "
                               f"{rag.acl.effective_clearance(rag.acl.users[k]).name}"),
    )
with col_q:
    query = st.text_input("Ask a question", SAMPLES[0])
st.caption("Try:  " + "   •   ".join(SAMPLES))

if st.button("Ask", type="primary") and query:
    res = rag.query(uid, query)
    u = res["user"]
    st.info(f"**{u['name']}** — clearance `{u['clearance']}` · roles {u['roles']}")

    left, right = st.columns([3, 2])
    with left:
        st.subheader("Answer")
        if res.get("grounded") is False:
            st.error("🔒 " + res["answer"])
        else:
            st.markdown(res["answer"])
        c1, c2 = st.columns(2)
        c1.metric("Confidence", res["confidence"])
        c2.metric("Score", res["confidence_score"])

        if res["citations"]:
            st.subheader("Citations")
            for c in res["citations"]:
                st.markdown(f"**[{c['chunk_id']}]** {c['doc']} — "
                            f"`{c['source_type']}` · score {c.get('score')}")

    with right:
        t = res["retrieval_trace"]
        st.subheader("Explainability")
        st.write({
            "routed_sources": t["routed_sources"],
            "visible_chunks": t["candidates"],
            "blocked_by_rbac": t["denied_by_rbac"],
            "latency_ms": res["latency_ms"],
        })
        denied = t.get("denied_sources", [])
        if denied:
            st.subheader("⛔ Withheld by RBAC")
            for d in denied:
                st.markdown(f"- **{d['doc']}** (`{d['classification']}`) — {d['reason']}")
        st.caption(f"This query was appended to the immutable audit log: `{rag.audit_path}`")
