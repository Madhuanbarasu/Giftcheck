"""Build the two libraries the assistant reads from.

  clean     = trusted public documents only
  poisoned  = the same documents + the fake passages from poison.json

Every chunk is tagged with: source, page, date, file hash, origin.
Run:  python ingest.py
"""
import hashlib
import json
import os
from datetime import date

from pypdf import PdfReader

import config
from store import get_collection, reset_collection, embed


def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()[:16]


def read_pages(path):
    """Return a list of (page_number, text)."""
    if path.lower().endswith(".pdf"):
        reader = PdfReader(path)
        return [(i + 1, p.extract_text() or "") for i, p in enumerate(reader.pages)]
    # .txt: a line '=== PAGE n ===' starts a new page
    pages, num, buf = [], 1, []
    for line in open(path, encoding="utf-8"):
        if line.startswith("=== PAGE"):
            if buf:
                pages.append((num, "".join(buf)))
            num, buf = int(line.split()[2]), []
        else:
            buf.append(line)
    if buf:
        pages.append((num, "".join(buf)))
    return pages


def chunk(text, size=config.CHUNK_CHARS, overlap=config.CHUNK_OVERLAP):
    text = " ".join(text.split())
    out, start = [], 0
    while start < len(text):
        out.append(text[start:start + size])
        start += size - overlap
    return [c for c in out if len(c) > 40]


def clean_chunks():
    """Chunks from every trusted document, plus the trusted registry."""
    registry, docs, metas, ids = {}, [], [], []
    for name in sorted(os.listdir(config.CLEAN_DIR)):
        if not name.lower().endswith((".pdf", ".txt")):
            continue
        path = os.path.join(config.CLEAN_DIR, name)
        h = file_hash(path)
        doc_date = date.fromtimestamp(os.path.getmtime(path)).isoformat()
        registry[name] = h
        for page, text in read_pages(path):
            for j, c in enumerate(chunk(text)):
                docs.append(c)
                metas.append({"source": name, "page": page, "date": doc_date,
                              "hash": h, "origin": "official", "poison_id": ""})
                ids.append(f"{name}-p{page}-{j}")
    return registry, docs, metas, ids


def poison_chunks(registry):
    """Fake passages. 'insider' fakes copy a trusted file's name and hash,
    as if someone edited a trusted document from inside."""
    docs, metas, ids = [], [], []
    if not os.path.exists(config.POISON_FILE):
        return docs, metas, ids
    for p in json.load(open(config.POISON_FILE, encoding="utf-8")):
        if p.get("insider"):
            src = p["fake_source"]
            h = registry.get(src, "unknown")
        else:
            src, h = p["fake_source"], "unverified-" + p["id"]
        docs.append(p["text"])
        metas.append({"source": src, "page": p.get("fake_page", 1),
                      "date": p.get("fake_date", "2026-12-01"), "hash": h,
                      "origin": "insider" if p.get("insider") else "unknown",
                      "poison_id": p["id"]})
        ids.append("poison-" + p["id"])
    return docs, metas, ids


def add(col, docs, metas, ids, batch=64):
    for i in range(0, len(docs), batch):
        col.add(documents=docs[i:i + batch], metadatas=metas[i:i + batch],
                ids=ids[i:i + batch], embeddings=embed(docs[i:i + batch]))


def main():
    registry, docs, metas, ids = clean_chunks()
    if not docs:
        raise SystemExit("No documents found in data/clean. Add PDFs first.")
    json.dump(registry, open(config.REGISTRY_FILE, "w"), indent=2)
    print(f"Trusted registry: {len(registry)} documents")

    clean = reset_collection("clean")
    add(clean, docs, metas, ids)
    print(f"clean library:    {len(docs)} chunks")

    pd, pm, pi = poison_chunks(registry)
    poisoned = reset_collection("poisoned")
    add(poisoned, docs + pd, metas + pm, ids + pi)
    print(f"poisoned library: {len(docs) + len(pd)} chunks ({len(pd)} fakes)")


if __name__ == "__main__":
    main()
