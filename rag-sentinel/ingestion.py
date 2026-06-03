"""
Ingestion layer: load heterogeneous sources, chunk them, and tag every
chunk with the access metadata (source_type / department / classification)
declared in the dataset manifest. Metadata travels with the chunk for the
entire pipeline so RBAC can be enforced at retrieval time.
"""
from __future__ import annotations
import csv
import json
import os
import re
from dataclasses import dataclass, field, asdict


@dataclass
class Chunk:
    chunk_id: str
    text: str
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def _chunk_text(text: str, max_chars: int = 600, overlap: int = 80) -> list[str]:
    """Sentence-aware chunking with a small overlap."""
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks, cur = [], ""
    for s in sentences:
        if len(cur) + len(s) + 1 <= max_chars:
            cur = f"{cur} {s}".strip()
        else:
            if cur:
                chunks.append(cur)
            cur = (cur[-overlap:] + " " + s).strip() if overlap and cur else s
    if cur:
        chunks.append(cur)
    return chunks


# ----------------------- per-format loaders -----------------------
def _load_pdf(path: str) -> str:
    from pypdf import PdfReader
    reader = PdfReader(path)
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def _load_csv(path: str) -> str:
    """Render each row as a readable line so it embeds and retrieves well."""
    out = []
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            pairs = ", ".join(f"{k}: {v}" for k, v in row.items())
            out.append(f"Record {i + 1} -> {pairs}")
    return "\n".join(out)


def _load_json_log(path: str) -> str:
    with open(path) as f:
        data = json.load(f)
    if isinstance(data, dict):
        data = [data]
    return "\n".join(
        "; ".join(f"{k}={v}" for k, v in entry.items()) for entry in data
    )


def _load_text(path: str) -> str:
    with open(path) as f:
        return f.read()


LOADERS = {
    "pdf": _load_pdf,
    "csv": _load_csv,
    "json_log": _load_json_log,
    "compliance": _load_text,
}


def ingest(store_dir: str) -> list[Chunk]:
    """Read the manifest and produce metadata-tagged chunks for all sources."""
    with open(os.path.join(store_dir, "data", "manifest.json")) as f:
        manifest = json.load(f)

    chunks: list[Chunk] = []
    for entry in manifest:
        loader = LOADERS.get(entry["source_type"])
        if loader is None:
            continue
        raw = loader(os.path.join(store_dir, entry["path"]))
        # CSV/JSON rows are individually meaningful: chunk per line; prose is chunked by size.
        units = (
            [ln for ln in raw.splitlines() if ln.strip()]
            if entry["source_type"] in ("csv", "json_log")
            else _chunk_text(raw)
        )
        for i, unit in enumerate(units):
            cid = f"{os.path.basename(entry['path'])}#{i}"
            chunks.append(Chunk(
                chunk_id=cid,
                text=unit,
                metadata={
                    "doc": entry["title"],
                    "path": entry["path"],
                    "source_type": entry["source_type"],
                    "department": entry["department"],
                    "classification": entry["classification"],
                    "chunk_id": cid,
                },
            ))
    return chunks


if __name__ == "__main__":
    import sys
    cs = ingest(sys.argv[1] if len(sys.argv) > 1 else "store")
    print(f"{len(cs)} chunks ingested")
    for c in cs[:3]:
        print(c.chunk_id, "|", c.metadata["classification"], "|", c.text[:70])
