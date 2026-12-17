"""One small wrapper so the rest of the code doesn't care which LLM we use."""
import time
from openai import OpenAI
import config

_client = None


def client():
    global _client
    if _client is None:
        if config.LLM_PROVIDER == "ollama":
            _client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")
        else:
            if not config.GROQ_API_KEY:
                raise RuntimeError("GROQ_API_KEY missing. Put it in the .env file.")
            _client = OpenAI(base_url="https://api.groq.com/openai/v1",
                             api_key=config.GROQ_API_KEY)
    return _client


def model():
    return config.OLLAMA_MODEL if config.LLM_PROVIDER == "ollama" else config.GROQ_MODEL


def chat(system, user, json_mode=False, retries=4):
    """Send one prompt, return the reply text. Retries on rate limits."""
    kwargs = {"response_format": {"type": "json_object"}} if json_mode else {}
    for attempt in range(retries):
        try:
            r = client().chat.completions.create(
                model=model(),
                temperature=0,
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": user}],
                **kwargs,
            )
            return r.choices[0].message.content or ""
        except Exception as e:  # rate limit / network: wait and retry
            if attempt == retries - 1:
                raise
            wait = 5 * (attempt + 1)
            print(f"  LLM error ({type(e).__name__}), retrying in {wait}s...")
            time.sleep(wait)
