"""Vector store (Chroma) + local embedding model.

EMBED_BACKEND in .env picks how text becomes vectors:
  onnx  (default) Chroma's built-in all-MiniLM-L6-v2 model on ONNX Runtime. No PyTorch needed.
  st    sentence-transformers (needs PyTorch; blocked on some Windows laptops)
  hash  pure-numpy keyword vectors. Last resort: always works, lower quality.
"""
import hashlib
import os
import re

import chromadb
import numpy as np

import config

BACKEND = os.getenv("EMBED_BACKEND", "onnx")
_model = None
_client = None


def _hash_embed(texts, dim=1024):
    out = []
    for t in texts:
        v = np.zeros(dim, dtype=np.float32)
        words = re.findall(r"[a-z0-9]+", t.lower())
        for w in words + [a + "_" + b for a, b in zip(words, words[1:])]:
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % dim] += 1.0
        n = np.linalg.norm(v)
        out.append((v / n if n else v).tolist())
    return out


def embed(texts):
    global _model
    texts = list(texts)
    if BACKEND == "hash":
        return _hash_embed(texts)
    if _model is None:
        if BACKEND == "st":
            from sentence_transformers import SentenceTransformer
            _model = SentenceTransformer(config.EMBED_MODEL)
        else:
            from chromadb.utils import embedding_functions
            _model = embedding_functions.DefaultEmbeddingFunction()
    if BACKEND == "st":
        return _model.encode(texts, normalize_embeddings=True).tolist()
    return [list(map(float, v)) for v in _model(texts)]


def db():
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(path=config.DB_DIR)
    return _client


def get_collection(name):
    return db().get_or_create_collection(name, metadata={"hnsw:space": "cosine"})


def reset_collection(name):
    try:
        db().delete_collection(name)
    except Exception:
        pass
    return get_collection(name)
