"""
FastAPI backend.

    pip install fastapi uvicorn
    uvicorn api:app --reload
    # open http://localhost:8000/

Endpoints:
    GET  /api/users          -> selectable identities (role switcher)
    POST /api/query          -> {user_id, question} -> grounded answer + trace
    GET  /api/audit          -> recent audit records
"""
from __future__ import annotations
import json
import os
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from pipeline import EnterpriseRAG
import data_gen

STORE = os.environ.get("RAG_STORE", "store")
if not os.path.exists(os.path.join(STORE, "data", "manifest.json")):
    data_gen.generate(STORE)

app = FastAPI(title="Enterprise RAG Intelligence")
rag = EnterpriseRAG(STORE)


class QueryIn(BaseModel):
    user_id: str
    question: str
    k: int | None = None


@app.get("/api/users")
def users():
    return [
        {"user_id": u.user_id, "name": u.name, "department": u.department,
         "roles": list(u.roles),
         "clearance": rag.acl.effective_clearance(u).name}
        for u in rag.acl.users.values()
    ]


@app.post("/api/query")
def query(body: QueryIn):
    try:
        return rag.query(body.user_id, body.question, k=body.k)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/audit")
def audit(limit: int = 20):
    path = rag.audit_path
    if not os.path.exists(path):
        return []
    with open(path) as f:
        lines = f.readlines()[-limit:]
    return [json.loads(ln) for ln in lines]


@app.get("/")
def index():
    here = os.path.dirname(os.path.abspath(__file__))
    return FileResponse(os.path.join(here, "web", "index.html"))
