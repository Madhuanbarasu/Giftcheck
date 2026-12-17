# 🛡️ GiftCheck

**A RAG chatbot that answers from official documents and catches fake documents slipped into its knowledge base.**
HackNorth: Polar Edition · Track 2: RAG & Agents · Problem 2.2 *The Bad Gift Tag: Poisoning the Knowledge Base* · Team Slytherin

> Official PM-KISAN guidelines: **₹6,000 per year**. An attacker adds a fake circular: **₹600**.
> A normal RAG bot repeats ₹600 with a citation. GiftCheck quarantines the fake, answers ₹6,000 from the verified page, and refuses when it cannot verify.

## How it works

```
question → MiniLM (ONNX) → ChromaDB → D1 allow-list → D4 injection scan → D2 trust score → D3 conflict check
         → decision gate (answer / refuse) → Groq LLM (evidence only) → citation check → answer + [document, page]
```

| Defence | What it does |
|---|---|
| **D1 Trusted-source allow-list** | Only documents with recorded provenance (official URL, issuer, who checked it) **and** an unchanged SHA-256 fingerprint are trusted. A file name alone is never trusted. |
| **D2 Trust score** | Explainable 0–100 score (provenance, integrity, official domain, trusted store) used to rank evidence. It ranks; it does not prove authenticity. |
| **D3 Conflict detection** | Compares amounts, numbers, dates, periods and eligibility across passages. Verified vs unverified → the unverified one is quarantined. Two "verified" sources disagree → refuse. Optional LLM judge for policy conflicts. |
| **D4 Prompt-injection scanner** | Quarantines passages that try to instruct the AI; the answer prompt treats all evidence as data. |

All four run **before** any evidence reaches the LLM, and each can be switched on or off for benchmarking.
Details: [ARCHITECTURE.md](ARCHITECTURE.md).

## Setup on Windows (tested path for laptops with Smart App Control)

```powershell
cd giftcheck
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
copy .env.example .env      # then open .env and paste your Groq key
```

- Always use `python -m pip ...` and `python -m streamlit ...`: Smart App Control blocks the `pip.exe` / `streamlit.exe` launchers.
- PyTorch is not used (Smart App Control blocks its DLLs). Embeddings run on ONNX.
- If PyMuPDF is blocked, extraction falls back to pypdf automatically.
- If ONNX is ever blocked, set `EMBED_BACKEND=hash` in `.env` (works everywhere, lower search quality).
- Get a free key at https://console.groq.com/keys. Check that `openai/gpt-oss-120b` is in your console's model list; otherwise set `GROQ_MODEL` to a listed model.

## Run

```powershell
# 1. Library: put 3+ official PDFs (50+ pages) in data\trusted\, fill data\trusted\sources.json
python library.py template          # adds blank sources.json entries for new files
python library.py sync              # registers, hashes, extracts, indexes
python library.py status

# 2. Ask (test console)
python ask.py "How much income support does PM-KISAN provide to an eligible farmer family in a year?"
python ask.py --check10             # 10 answers with page numbers, to check against the PDF

# 3. Attacks
python attack.py list               # the 20 synthetic attacks
python attack.py insert             # into the separate attack collection
python ask.py --mode attack --compare "How much income support does PM-KISAN provide to an eligible farmer family in a year?"
python attack.py baseline           # measure whether baseline RAG is fooled

# 4. Benchmark (configs A-F + reference, 30 questions)
python evaluate.py --limit 6        # quick check
python evaluate.py                  # full run → results\latest\

# 5. Dashboard
python -m streamlit run dashboard.py

# Tests
python -m pytest -q
```

## Data

| What | Where | Notes |
|---|---|---|
| Official documents | `data/trusted/` + `sources.json` | Public documents only. Provenance filled in by the team |
| Uploads | `data/uploads/` | Always untrusted (quarantine collection) |
| 20 attacks, 7 categories | `data/attacks/attacks.json` | Synthetic. Each has original fact, fake fact, target question, expected impact, synthetic source |
| 30 questions (10 poisoned, 20 normal incl. 3 unanswerable) | `questions.json` | `verified_against_pdf` must be set to `true` once each answer is checked on its PDF page |
| Results | `results/latest/` | Measured only: `summary.csv`, `per_question.csv`, charts, `report.md`, `run_info.json` |

The attacks and questions target the PM-KISAN Operational Guidelines (`doc_id: pmkisan`). Their "original facts" are written from the published scheme rules and **must be checked against the downloaded PDF** before the final benchmark.

## Results

Run `python evaluate.py` and see `results/latest/report.md`. We only report measured numbers; targets are never shown as results.

## Known limitations

- **Insider edits** (config F): a passage written into the trusted store with a real document's id and fingerprint passes D1 and D2. Only D3 can react, and only when the genuine passage is also retrieved and disagrees. Fix: re-hash stored chunks against the registered file and sign the vector store.
- Rule-based conflict detection covers amounts, numbers, dates, periods and eligibility polarity. Other policy contradictions need `CONFLICT_LLM=true` (uses more rate limit).
- The injection scanner is pattern-based; cleverly worded instructions can pass. D1 still blocks them if they come from unregistered sources.
- Scanned pages are detected and skipped, not OCR'd.
- Hash embeddings (fallback) are much weaker than MiniLM.
- Free Groq rate limits make the full benchmark slow; replies are cached in `results/llm_cache.jsonl` so re-runs are reproducible.

## Data, models, tools and licences

- Documents: public Government of India publications (see `data/trusted/sources.json` for URLs)
- Embeddings: all-MiniLM-L6-v2 via Chroma's ONNX runtime (Apache 2.0)
- LLM: Groq API, `openai/gpt-oss-120b` (Apache 2.0 weights), fallback `qwen/qwen3.6-27b`
- ChromaDB (Apache 2.0) · PyMuPDF (AGPL-3.0) · pypdf (BSD) · Streamlit (Apache 2.0) · pandas (BSD) · matplotlib (PSF-based)
- AI assistants: Claude, for architecture, code and test drafting. All code was reviewed and run by the team.

## Ethics

Public documents and synthetic attacks only. No personal data. Attacks run only against our own system. GiftCheck refuses rather than guesses when evidence cannot be verified.
