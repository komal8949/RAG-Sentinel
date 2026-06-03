# RAG·Sentinel — Enterprise RAG Intelligence (RBAC-first)

A production-shaped Retrieval-Augmented Generation pipeline for the
**Enterprise RAG Intelligence Challenge**. It retrieves across heterogeneous
data silos (PDFs, CSV/SQL dumps, JSON logs, compliance records), reasons over
multiple sources, generates grounded answers with citations and a confidence
indicator — and enforces strict **role-based access control** so that *the same
question returns different answers depending on who is asking*.

> **Merged build.** This is the consolidated version of two implementations,
> keeping the stronger base (FastAPI + web console + immutable audit log +
> 3-gate RBAC) and grafting in three quality features:
> 1. **Relevance gate** — refuses (`"I don't have authorized information…"`)
>    instead of answering from an authorized-but-off-topic passage.
> 2. **Per-source "Withheld by RBAC"** detail — every blocked document is named
>    with the exact gate that rejected it (shown in the API, web UI, and audit log).
> 3. **Sentence-level extractive synthesis** — stitches the most query-relevant
>    sentences (each cited) rather than dumping whole chunks.

## The one idea that matters

**RBAC is enforced at the retrieval layer, before any content reaches the LLM.**

Unauthorized chunks are filtered out of the candidate set *before* scoring and
*before* prompt assembly. Nothing the user can't see ever enters the model's
context, so no prompt injection inside a document and no clever phrasing in a
query can leak restricted data. Filtering "in the prompt" is not security; this
system filters in the data path.

```
query
  └─► query-aware routing        (which source types are relevant?)
        └─► RBAC gate  ◄── user roles + clearance + dept + source scope
              └─► hybrid retrieval   (BM25 lexical + dense semantic)
                    └─► top-k context (authorized only)
                          └─► grounded generation + citations + confidence
                                └─► immutable audit record
```

## Quick start

```bash
pip install -r requirements.txt
python demo.py                 # CLI: same queries across roles, prints RBAC isolation
uvicorn api:app --reload       # then open http://localhost:8000/  (web console)
streamlit run streamlit_app.py # alternative UI at http://localhost:8501/
```

Two UIs ship with the project — a single-file web console (`web/index.html`,
served by the API) and a Streamlit console (`streamlit_app.py`); both call the
same `EnterpriseRAG` engine.

The first run auto-generates a synthetic dataset under `store/`.
Everything runs **offline** by default (TF-IDF embeddings + extractive answers).

### Optional upgrades (no code changes)
- Better semantics: `pip install sentence-transformers && export EMBEDDING_BACKEND=sentence-transformers`
- LLM answers: `pip install anthropic && export ANTHROPIC_API_KEY=...`

## Access model (RBAC + ABAC)

A chunk is visible to a user only if **all three** gates pass:

| Gate | Rule |
|------|------|
| Clearance | `user.clearance >= chunk.classification` (PUBLIC < INTERNAL < CONFIDENTIAL < RESTRICTED) |
| Department | `chunk.department ∈ user's departments` (or `SHARED`) |
| Source type | `chunk.source_type ∈ user's allowed sources` |

Clearance/departments/sources are the **union of all the user's roles**.
Policies live in `store/policies/access_policies.json`; identities in
`store/policies/users.json`. Try the same query as *General Employee* vs
*Security Lead* to see the blocked-chunk count change.

## Files

| File | Role |
|------|------|
| `rbac.py` | Access-control engine (the security gate) |
| `data_gen.py` | Synthetic multi-format dataset + policies + users |
| `ingestion.py` | Loaders (PDF/CSV/JSON/MD) + chunking + metadata tagging |
| `embeddings.py` | Pluggable embedder (TF-IDF default, sentence-transformers optional) |
| `retrieval.py` | Query routing + hybrid search with RBAC pre-filter |
| `generation.py` | Grounded answer, citations, confidence, injection-safe prompt |
| `pipeline.py` | Orchestrator + audit log |
| `api.py` | FastAPI endpoints |
| `web/index.html` | Single-file console UI with role switcher + RBAC trace |
| `demo.py` | End-to-end proof across roles |

## How each challenge requirement is met

- **Multi-format data** — PDF, CSV, JSON logs, compliance markdown via per-format loaders.
- **Intelligent retrieval** — query-aware routing + hybrid BM25/dense search.
- **Cross-source reasoning** — top-k can span PDFs, logs, and structured rows together.
- **Secure access control** — three-gate RBAC enforced *before* generation; restricted queries return a safe refusal.
- **Grounded answers + citations** — answers cite `[chunk_id]`; model told to refuse when unsupported.
- **Minimal hallucination** — context-only prompt + extractive fallback; "I don't have authorized information to answer that."
- **Explainability** — every response carries a retrieval trace (routed sources, visible vs. RBAC-blocked counts, per-chunk scores) and a confidence band.
- **Auditability** — every query appends an immutable record to `store/audit_log.jsonl`.

## Notes for hardening toward real production

- Swap TF-IDF for a hosted embedding model + a real vector DB (pgvector / Qdrant) with metadata filters pushed *into* the index query.
- Add a cross-encoder reranker after hybrid retrieval.
- Move identity to your IdP (OIDC/SAML); derive roles from group claims.
- Sign/ship the audit log to an append-only store (WORM / SIEM).
- Add PII detection + redaction on ingestion for defense-in-depth.
