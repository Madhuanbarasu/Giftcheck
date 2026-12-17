"""Chroma vector store + embeddings for the package.

EMBED_BACKEND: onnx (default, Chroma's all-MiniLM-L6-v2, no PyTorch)
               hash (pure numpy keyword vectors, always works, lower quality)
               st   (sentence-transformers, needs PyTorch)
"""
import hashlib
import re

import numpy as np

from giftcheck import config

_model = None
_clients = {}


def _hash_embed(texts, dim=384):
    out = []
    for t in texts:
        v = np.zeros(dim, dtype=np.float32)
        words = re.findall(r"[a-z0-9]+", t.lower())
        for w in words + [a + "_" + b for a, b in zip(words, words[1:])]:
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % dim] += 1.0
        n = np.linalg.norm(v)
        out.append((v / n if n else v).tolist())
    return out


def embed(texts, backend=None):
    global _model
    texts = list(texts)
    backend = backend or config.EMBED_BACKEND
    if backend == "hash":
        return _hash_embed(texts)
    if _model is None:
        if backend == "st":
            from sentence_transformers import SentenceTransformer
            _model = ("st", SentenceTransformer("all-MiniLM-L6-v2"))
        else:
            from chromadb.utils import embedding_functions
            _model = ("onnx", embedding_functions.DefaultEmbeddingFunction())
    kind, m = _model
    if kind == "st":
        return m.encode(texts, normalize_embeddings=True).tolist()
    return [list(map(float, v)) for v in m(texts)]


def client(db_dir=None):
    import chromadb
    key = str(db_dir or config.DB_DIR)
    if key not in _clients:
        _clients[key] = chromadb.PersistentClient(path=key)
    return _clients[key]


def collection(name, db_dir=None):
    return client(db_dir).get_or_create_collection(name, metadata={"hnsw:space": "cosine"})


def add_chunks(name, chunks, doc_meta, db_dir=None, batch=64):
    """chunks: list[Chunk]; doc_meta: metadata shared by every chunk of the document."""
    col = collection(name, db_dir)
    for i in range(0, len(chunks), batch):
        part = chunks[i:i + batch]
        metas = []
        for c in part:
            m = {k: ("" if v is None else v) for k, v in doc_meta.items()}
            m.update({"chunk_id": c.chunk_id, "doc_id": c.doc_id, "page": c.page,
                      "chunk_index": c.chunk_index, "collection": name})
            metas.append(m)
        col.upsert(ids=[c.chunk_id for c in part], documents=[c.text for c in part],
                   metadatas=metas, embeddings=embed([c.text for c in part]))
    return len(chunks)


def delete_doc(name, doc_id, db_dir=None):
    col = collection(name, db_dir)
    before = col.count()
    col.delete(where={"doc_id": doc_id})
    return before - col.count()


def count_doc(name, doc_id, db_dir=None):
    return len(collection(name, db_dir).get(where={"doc_id": doc_id}, include=[])["ids"])


def search(name, query, k=6, db_dir=None, where=None):
    col = collection(name, db_dir)
    if col.count() == 0:
        return []
    r = col.query(query_embeddings=embed([query]), n_results=min(k, col.count()), where=where)
    return [{"text": t, **m, "similarity": round(1 - d, 4)}
            for t, m, d in zip(r["documents"][0], r["metadatas"][0], r["distances"][0])]
