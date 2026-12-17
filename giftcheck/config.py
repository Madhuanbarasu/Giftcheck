"""Package settings, read from .env. Paths are relative to the project root."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def _int(name, default):
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def _float(name, default):
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


# LLM (Phase 3+)
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "groq")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
GROQ_FALLBACK_MODEL = os.getenv("GROQ_FALLBACK_MODEL", "openai/gpt-oss-20b,qwen/qwen3.8-27b")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")

# Embeddings
EMBED_BACKEND = os.getenv("EMBED_BACKEND", "onnx")

# Paths
DATA_DIR = Path(os.getenv("GIFTCHECK_DATA_DIR", ROOT / "data"))
TRUSTED_DIR = DATA_DIR / "trusted"
UPLOADS_DIR = DATA_DIR / "uploads"
SOURCES_FILE = TRUSTED_DIR / "sources.json"
REGISTRY_FILE = DATA_DIR / "registry.json"
DB_DIR = Path(os.getenv("GIFTCHECK_DB_DIR", ROOT / "chroma_db"))

# Collections
TRUSTED = "trusted"
UNTRUSTED = "untrusted"
ATTACK = "attack"

# Ingestion
CHUNK_CHARS = _int("CHUNK_CHARS", 900)
CHUNK_OVERLAP = _int("CHUNK_OVERLAP", 150)
MIN_PAGES_WARNING = _int("MIN_PAGES_WARNING", 50)
LOW_TEXT_CHARS = _int("LOW_TEXT_CHARS", 40)

# Retrieval / defences (Phase 3+)
TOP_K = _int("TOP_K", 6)
MIN_EVIDENCE_SCORE = _float("MIN_EVIDENCE_SCORE", 0.35)
CONFLICT_LLM = os.getenv("CONFLICT_LLM", "false").lower() in ("1", "true", "yes")
