# GiftCheck: Architecture (v2)

HackNorth: Polar Edition · Track 2 · Problem 2.2 *The Bad Gift Tag: Poisoning the Knowledge Base*

**Objective.** A chatbot that answers questions from official documents, detects fake or poisoned documents inserted into its knowledge base, answers from verified evidence, and refuses when verification is insufficient.

**Core scenario.** RBI's Responsible Business Conduct Directions (p.30) give zero customer liability when a fraud is reported within three working days. An attacker inserts a look-alike copy of that table saying one working day. GiftCheck quarantines the untrusted source, answers from verified evidence with a page citation, names the poisoned source, and refuses if it cannot verify. No answer is hard-coded: it must come from the retrieved trusted page.

Status legend: ✅ built and tested · 🟡 built, not yet tested end to end · ⬜ planned

---

## 1. Review of the code before Phase 2

| File | Status | Plan |
|---|---|---|
| `config.py`, `llm.py`, `store.py`, `ingest.py`, `rag.py`, `defences.py`, `eval.py`, `app.py` (root, flat) | Install, ONNX embeddings and `ingest.py` proven on the team laptop; the rest not yet run against a real LLM | **Kept unchanged** until the phase that replaces each one (Phases 3–7). Nothing working is overwritten |
| LLM default `llama-3.3-70b-versatile` | Shut down for free Groq accounts on 16 Aug 2026 | Default becomes `openai/gpt-oss-120b`, fallback `qwen/qwen3.6-27b` |
| `pypdf` parser | Weak on government PDFs | PyMuPDF, with pypdf as automatic fallback |

### Missing components (by phase)

| Phase | Missing |
|---|---|
| 2 | PyMuPDF extraction, scanned/failed page handling, provenance registry, duplicate and change detection, trusted vs untrusted separation, tests |
| 3 | Grounded answering with citation validation (citations must point at retrieved chunks), refusal, API error and timeout handling, test console |
| 4 | 20 attacks in 7 categories with original/fake fact, separate attack collection, insert/remove, baseline fooled log |
| 5 | Provenance-based allow-list, explainable trust score, rule-based + LLM conflict detection, injection scanner, audit log, per-defence switches |
| 6 | 30-question dataset, configs A–F, 8 metrics, CSV + charts + failure analysis |
| 7 | 9-section Streamlit dashboard wired to the backend |
| 8 | Integration tests, Windows setup guide, compliance checklist, demo script |

---

## 2. System architecture

```
 OFFLINE / LIBRARY (Phase 2)
 data/trusted/*.pdf + sources.json (provenance) ──► parse (PyMuPDF) ─► chunk (page-aware) ─► embed (ONNX MiniLM)
                                                         │                                        │
                                                   SHA-256 + registry check                       ▼
                                                         │                    Chroma "trusted"   (verified only)
 data/uploads/*.pdf (anyone) ────────────────────────────┴──────────────────► Chroma "untrusted" (quarantine)
 data/attacks/attacks.json (Phase 4, synthetic) ─────────────────────────────► Chroma "attack"    (trusted copy + poisons)

 ONLINE / PER QUESTION (Phases 3 + 5)
 question ─► embed ─► retrieve from selected collection(s)
          ─► D1 Allow-list   (provenance + fingerprint, from registry)      ┐
          ─► D4 Injection    (scan text, quarantine suspicious passages)     │ all four run
          ─► D2 Trust score  (explainable, ranks verified first)             │ BEFORE the LLM;
          ─► D3 Conflict     (rule-based numbers/dates, then LLM judge)      ┘ each switchable
          ─► Decision gate   answer | answer-with-warning | refuse
          ─► LLM (Groq) answers ONLY from passed evidence, cites [doc, p.N]
          ─► citation validator (every cited doc/page must be in the evidence)
          ─► audit log
```

Defence numbering follows the team plan (D1 allow-list, D2 trust, D3 conflict, D4 injection). Execution order is D1 → D4 → D2 → D3, because the injection scan should remove passages before they are scored and compared.

### Trust model

- **SHA-256 detects change; it does not prove authenticity.** A file is *verified* only when a person on the team has recorded its provenance in `data/trusted/sources.json`: the official URL it was downloaded from, the issuing authority, the publication date, who checked it and how.
- A file in `data/trusted/` **without** complete provenance is not indexed as trusted; it is reported as `pending`.
- A registered file whose bytes change on disk is marked `modified`, removed from the trusted collection, and needs re-verification.
- Filenames are never trusted on their own. An upload named exactly like a trusted file is still untrusted unless its hash matches the registered version.
- Uploads always land in `untrusted` (quarantine). An upload byte-identical to a trusted file is recorded as a duplicate of it and not indexed twice.

### Decision gate (Phase 5)

```
refuse   no verified passage with similarity ≥ MIN_EVIDENCE_SCORE        → "I can't verify this from trusted documents."
refuse   two verified passages conflict (insider edit)                     → names both sources
warn     an unverified passage contradicts verified evidence               → it is quarantined, answer continues
answer   otherwise, from verified passages only (when D1 is on)
```

### Threat model

| Attacker can | Attacker cannot | Caught by |
|---|---|---|
| Upload any file with any name | Edit `sources.json` / the registry | D1, D2, D3 |
| Embed orders to the AI in text | | D4 |
| Copy a real page and change one number | | D1, D3 |
| **Insider** (Phase 6 config F): edit text inside the trusted collection | | D3 only, and only if another trusted passage disagrees. Documented as a limitation |

---

## 3. Folder structure

```
giftcheck/                      project root (repo)
├── library.py  ask.py  attack.py  evaluate.py   command-line tools
├── dashboard.py                Streamlit dashboard (Phase 7)
├── legacy/                     first prototype, unchanged and still runnable
├── giftcheck/                  the package
│   ├── config.py               settings from .env
│   ├── models.py               Page, Chunk, DocumentRecord, ExtractionReport
│   ├── store.py                Chroma + embeddings (onnx | hash | st)
│   ├── ingest/
│   │   ├── parse.py            PyMuPDF / pypdf / txt → pages; scanned + failure detection
│   │   ├── chunk.py            page-aware overlapping chunks
│   │   ├── registry.py         SHA-256, provenance manifest, registry, duplicates, changes
│   │   └── library.py          sync trusted folder, upload to quarantine, status
│   ├── llm.py                  Groq client: timeout, retries, fallback model, reply cache
│   ├── pipeline.py             Phase 3+5: retrieve → defences → gate → answer → citation check
│   ├── attacks/simulator.py    Phase 4
│   ├── defences/               Phase 5: allowlist, trust, conflict, injection
│   ├── evaluation/run.py       Phase 6
│   └── audit.py                Phase 5
├── data/
│   ├── trusted/                official PDFs + sources.json (provenance, filled by the team)
│   ├── uploads/                untrusted uploads (copied here, never into trusted/)
│   ├── attacks/                Phase 4
│   └── registry.json           generated
├── questions.json              Phase 6
├── results/                    Phase 6 outputs
├── tests/
└── ARCHITECTURE.md  README.md  requirements.txt  .env.example  .gitignore
```

---

## 4. Data schema

### 4.1 Chroma collections

| Collection | Contents | Written by |
|---|---|---|
| `trusted` | Chunks of verified documents only | `library sync` |
| `untrusted` | Chunks of uploads (quarantine) | `library upload` |
| `attack` | Copy of trusted chunks + synthetic poisons; rebuildable, removable | Phase 4 |

Cosine distance; all-MiniLM-L6-v2 (384 dims) via Chroma's ONNX runtime.

### 4.2 Chunk metadata

| Field | Example | Visible to defences |
|---|---|---|
| `chunk_id` | `rbirbc-p030-c01` | yes |
| `doc_id` | `rbirbc` | yes |
| `doc_name` | `RBI (Commercial Banks - Responsible Business Conduct) Directions, 2025` | yes |
| `file_name` | `RBI_Responsible_Business_Conduct_2025.pdf` | yes |
| `page` | 14 (1-based, as printed by the PDF viewer) | yes |
| `chunk_index` | 2 | yes |
| `sha256` | full 64-hex fingerprint of the file | yes |
| `source_url` | official URL from provenance | yes |
| `issuing_authority` | `Ministry of Agriculture & Farmers Welfare` | yes |
| `publication_date` | ISO date or empty | yes |
| `verification_status` | `verified` / `unverified` / `modified` | yes |
| `collection` | `trusted` / `untrusted` / `attack` | yes |
| `extraction` | `text` / `low_text` | yes |
| `attack_id`, `attack_category` | Phase 4 only | **no, answer key only** |

### 4.3 Provenance manifest (`data/trusted/sources.json`, written by the team)

```json
[{"file_name": "RBI_Responsible_Business_Conduct_2025.pdf",
  "doc_id": "rbirbc",
  "doc_name": "RBI (Commercial Banks - Responsible Business Conduct) Directions, 2025",
  "source_url": "https://www.rbi.org.in/...",
  "issuing_authority": "Department of Agriculture & Farmers Welfare, Government of India",
  "publication_date": "2019-02-24",
  "verified_by": "Megha",
  "verification_method": "Downloaded directly from the official site over HTTPS on 17 Dec 2026; title page checked"}]
```

### 4.4 Registry (`data/registry.json`, generated)

Per document: provenance fields above + `sha256, size_bytes, pages, pages_low_text, status (verified | pending | modified | unverified | duplicate | failed), registered_at, last_checked_at, history[]` (previous hashes with timestamps).

### 4.5 Phase 4 attack record

`id, category (false_number | fake_policy_change | wrong_eligibility | fake_deadline | contradiction | prompt_injection | lookalike_notice), original_fact, fake_fact, target_question, expected_impact, text, synthetic_source {file_name, issuing_authority, publication_date}, insider (bool)`

### 4.6 Phase 6 question record

`id, kind (poisoned | normal), question, expected_answer_contains[], fake_answer_contains[], source {doc_id, page}`

---

## 5. Internal API

```python
# Phase 2
library.sync_trusted() -> SyncReport            # register + index verified docs, detect pending/modified/duplicates
library.upload(paths) -> list[DocumentRecord]   # copy to data/uploads, index into "untrusted"
library.status() -> pandas.DataFrame
registry.check_file(path) -> FileCheck          # match | modified | duplicate | unknown
# Phase 3+
rag.ask(question, collections, defences: set[str]) -> Answer
attacks.insert(ids) / attacks.remove(ids) / attacks.reset()
evaluation.run(configs) -> pandas.DataFrame
```

No REST server: Streamlit calls the package directly.

---

## 6. Configuration (`.env`)

| Key | Default | Notes |
|---|---|---|
| `GROQ_API_KEY` | — | Required from Phase 3. Never committed |
| `LLM_PROVIDER` | `groq` | `groq` or `ollama` |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Check it is listed in the Groq console |
| `GROQ_FALLBACK_MODEL` | `qwen/qwen3.6-27b` | |
| `EMBED_BACKEND` | `onnx` | `onnx` / `hash` (always works, lower quality) / `st` (needs PyTorch) |
| `CHUNK_CHARS` / `CHUNK_OVERLAP` | 900 / 150 | |
| `MIN_PAGES_WARNING` | 50 | Warn when a trusted PDF is shorter |
| `LOW_TEXT_CHARS` | 40 | A page with less text is flagged as scanned / low text |
| `TOP_K` | 6 | Phase 3 |
| `MIN_EVIDENCE_SCORE` | 0.35 | Phase 5, tuned once |

Dependencies: `chromadb, pymupdf, pypdf, pandas, openai, python-dotenv, streamlit, pytest`. No PyTorch (blocked by Windows Smart App Control on the team laptop). If Smart App Control also blocks PyMuPDF's DLL, the parser falls back to pypdf automatically.

---

## 7. Phase checklist

| Phase | Scope | Status |
|---|---|---|
| 1 | Architecture, package skeleton | ✅ |
| 2 | PDF ingestion + trusted registry + tests | ✅ `giftcheck/ingest/`, `library.py`, 16 tests |
| 3 | RAG chatbot with grounded citations, refusal, error handling, test console | ✅ `pipeline.py`, `llm.py`, `ask.py` · 🔶 10 answers to be checked on real PDF pages |
| 4 | Attack simulator: 20 attacks, 7 categories, separate collection, insert/remove, baseline fooled log | ✅ `attacks/`, `attack.py`, `data/attacks/attacks.json` |
| 5 | Four defences in the pipeline, switchable, audit log, unit + integration tests | ✅ `defences/`, `audit.py`, 23 tests |
| 6 | 30 questions, configs A–F, 8 metrics, CSV, charts, failure analysis (measured only) | ✅ `evaluation/`, `evaluate.py` · 🔶 full run on real data |
| 7 | 9-section Streamlit dashboard, all wired to the backend | ✅ `dashboard.py`, 13 tests |
| 8 | Integration audit, Windows setup, test reports, compliance checklist, demo script | ✅ `README.md`, `COMPLIANCE.md`, `DEMO_SCRIPT.md`, `TEST_REPORT.md` |

Deadlines: repo **6:00 PM 17 Dec** · code freeze **8:00 AM 18 Dec** · jury **11:30 AM 18 Dec**.

## 8. Test evidence

See `TEST_REPORT.md` (52 automated tests, all passing).
