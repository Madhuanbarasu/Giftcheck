"""LLM client (Groq, OpenAI-compatible) with timeout, retries and model fallback.

Uses only Python's standard library (urllib) to call the API, so there are no
compiled packages for Windows Smart App Control to block.
Errors never crash the app: callers get an LLMError with a readable message.
"""
import hashlib
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from giftcheck import config


class LLMError(Exception):
    pass


def _endpoint():
    """Return (url, headers, timeout) for the configured provider."""
    headers = {"Content-Type": "application/json", "User-Agent": "GiftCheck/1.0"}
    if config.LLM_PROVIDER == "ollama":
        return "http://localhost:11434/v1/chat/completions", headers, 120
    key = (config.GROQ_API_KEY or "").strip()
    if not key or "paste" in key:
        raise LLMError("GROQ_API_KEY is missing. Put your key in the .env file and restart.")
    headers["Authorization"] = f"Bearer {key}"
    return "https://api.groq.com/openai/v1/chat/completions", headers, 45


def _post(url, headers, payload, timeout):
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                 headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"HTTP {e.code}: {body}") from None


def models():
    if config.LLM_PROVIDER == "ollama":
        return [config.OLLAMA_MODEL]
    fallbacks = [m.strip() for m in (config.GROQ_FALLBACK_MODEL or "").split(",")]
    return [m for m in [config.GROQ_MODEL, *fallbacks] if m]


last_model_used = ""
CACHE_FILE = Path(config.ROOT / "results" / "llm_cache.jsonl")
_cache = None
use_cache = False   # turned on by the evaluator


def _cache_get(key):
    global _cache
    if _cache is None:
        _cache = {}
        if CACHE_FILE.exists():
            for line in CACHE_FILE.read_text(encoding="utf-8").splitlines():
                try:
                    r = json.loads(line)
                    _cache[r["key"]] = r
                except (json.JSONDecodeError, KeyError):
                    pass
    return _cache.get(key)


def _cache_put(key, model, reply):
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    rec = {"key": key, "model": model, "reply": reply}
    _cache[key] = rec
    with open(CACHE_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


MAX_RATE_WAIT = 90  # seconds; longer waits mean a daily/hourly quota, so stop instead of hanging


def _retry_after(text):
    """Seconds Groq asks us to wait ("Please try again in 1m2.5s" / "in 750ms"), or None."""
    m = re.search(r"try again in\s+((?:\d+h)?(?:\d+m(?!s))?(?:[\d.]+s)?(?:[\d.]+ms)?)", text)
    if not m or not m.group(1):
        return None
    total = 0.0
    for num, unit in re.findall(r"([\d.]+)(ms|h|m|s)", m.group(1)):
        total += float(num) * {"h": 3600, "m": 60, "s": 1, "ms": 0.001}[unit]
    return total


def chat(system, user, max_tokens=900, retries=6, cache=None):
    """Return the reply text. Tries the main model, then the fallback model.

    With cache on (evaluation), identical prompts reuse the stored reply, so a
    benchmark can be re-run reproducibly without spending rate limit again.
    """
    global last_model_used
    cache = use_cache if cache is None else cache
    key = hashlib.sha256(json.dumps([models(), system, user, max_tokens]).encode()).hexdigest()
    if cache:
        hit = _cache_get(key)
        if hit:
            last_model_used = hit["model"] + " (cached)"
            return hit["reply"]
    url, headers, timeout = _endpoint()
    errors = []
    for model in models():
        for attempt in range(retries):
            try:
                data = _post(url, headers, {
                    "model": model, "temperature": 0, "max_tokens": max_tokens,
                    "messages": [{"role": "system", "content": system},
                                 {"role": "user", "content": user}]}, timeout)
                last_model_used = model
                reply = (data["choices"][0]["message"].get("content") or "").strip()
                if cache and reply:
                    _cache_put(key, model, reply)
                return reply
            except Exception as e:
                msg = f"{type(e).__name__}: {str(e)[:200]}"
                errors.append(f"{model}: {msg}")
                text = str(e).lower()
                if "model" in text and ("not found" in text or "decommissioned" in text
                                        or "does not exist" in text or "http 404" in text):
                    break  # try the fallback model
                if "http 401" in text or "invalid api key" in text:
                    raise LLMError("Groq rejected the API key (401). Check GROQ_API_KEY in .env.")
                wait = _retry_after(str(e))
                if wait is not None and wait > MAX_RATE_WAIT:
                    errors.append(f"{model}: rate limit, asks to wait {int(wait)} s (daily or hourly limit)")
                    break  # try the fallback model instead of waiting
                time.sleep(wait + 1 if wait is not None else min(20, 4 * (attempt + 1)))
    raise LLMError("LLM unavailable after retries. " + " | ".join(errors[-3:]))


def parse_json(text):
    """Extract the first JSON object from a reply (models sometimes add prose or ``` fences)."""
    if not text:
        return None
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
