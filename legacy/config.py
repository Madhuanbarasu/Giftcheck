"""Shared settings. Values come from .env (never commit .env)."""
import os
from dotenv import load_dotenv

load_dotenv()

# LLM: "groq" (main) or "ollama" (offline backup)
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "groq")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")

# Embeddings (runs locally, free)
EMBED_MODEL = os.getenv("EMBED_MODEL", "BAAI/bge-small-en-v1.5")

# Paths
CLEAN_DIR = "data/clean"            # trusted public documents (.pdf or .txt)
POISON_FILE = "data/poison/poison.json"
REGISTRY_FILE = "data/trusted_registry.json"
QUESTIONS_FILE = "questions.json"
DB_DIR = "db"

# Retrieval
CHUNK_CHARS = 900
CHUNK_OVERLAP = 150
TOP_K = 6
