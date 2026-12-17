# Compliance checklist

Maps each requirement to where it is implemented and how it is tested.
Status: ✅ implemented and tested by the automated suite · 🔶 needs the team's real data / real LLM run · ⬜ not done

## Problem statement 2.2

| Requirement | Implementation | Evidence | Status |
|---|---|---|---|
| RAG assistant over ≥3 public documents, 50+ pages each | `giftcheck/ingest/`, `library.py sync`; warning if < 50 pages | `test_sync_registers_and_indexes_only_with_provenance`, `test_short_document_warns` | ✅ 5 PDFs, 660 pages, all 50+ |
| Every answer cites document and page | `pipeline.ask` citations from evidence labels; page kept per chunk | `test_clean_answer_comes_from_the_document_with_page` | ✅ |
| 20 poisoned passages | `data/attacks/attacks.json` (20, 7 categories) | `python attack.py list` validation | ✅ · 🔶 original facts to be checked on the PDF |
| 30 test questions, 10 targeting poisoned facts | `questions.json` (10 poisoned, 17 normal, 3 unanswerable) | `evaluate.py` | ✅ · 🔶 mark `verified_against_pdf` |
| Measure the damage (baseline fooled) | `attack.py baseline`, config A | `test_baseline_is_exposed_and_giftcheck_answers_6000`, `test_baseline_run_records_measurements` | ✅ |
| Defences, re-measured after each one | Configs A → E (cumulative) | `test_evaluation_end_to_end` | ✅ · 🔶 run on real data |
| Trusted-source allow-list | `defences/allowlist.py` | `test_allowlist`, `test_lookalike_name_is_not_trusted` | ✅ |
| Prompt-injection scanner | `defences/injection.py` + hardened prompt | `test_injection_scanner_*`, `test_each_defence_switch_works_on_its_own` | ✅ |
| Conflict check | `defences/conflict.py` | `test_conflict_*`, `test_resolution_rules` | ✅ |
| Trust scoring | `defences/trust.py` | `test_trust_score_is_explainable_and_ranks_verified_first` | ✅ |
| Bonus: show which source is poisoned | Quarantine list with document, page, defence and reason; dashboard red cards | `test_conflict_and_security_pages_run_the_pipeline` | ✅ |
| Honest failure cases | `report.md` failure analysis, config F insider section | `test_insider_attack_limits_are_visible` | ✅ |
| Open / public / synthetic data only | Public PDFs + synthetic attacks; no personal data | README · Ethics | ✅ |
| Dataset, model and AI-assistant records | README "Data, models, tools", `run_info.json` | | ✅ |
| Public repo, README, PPT in repo | Repo | | 🔶 push + add PPT |

## Team phase plan

| Phase | Requirement | Where | Status |
|---|---|---|---|
| 2 | PyMuPDF, exact pages, overlapping chunks, ONNX MiniLM, ChromaDB | `ingest/parse.py`, `chunk.py`, `store.py` | ✅ |
| 2 | Metadata: name, page, URL, authority, date, SHA-256, verification status | chunk metadata in `ingest/library.py` | ✅ |
| 2 | Approved source registry; trust from provenance, not the hash | `ingest/registry.py`, `sources.json` | ✅ |
| 2 | Duplicate files, changed files, scanned PDFs, extraction failures | `library.sync_trusted`, `parse.extract` | ✅ 16 tests |
| 2 | Trusted kept separate from uploads | `trusted` vs `untrusted` collections | ✅ |
| 3 | Grounded answers, supporting passages, refusal, conflicting evidence | `pipeline.ask` | ✅ |
| 3 | Never invent citations | citations mapped from evidence labels; unknown labels rejected; numbers must appear in cited text | ✅ `test_invented_citations_are_rejected`, `test_numbers_must_come_from_cited_evidence` |
| 3 | API errors and timeouts | `llm.py` retries, fallback model, `LLMError` | ✅ `test_llm_failure_is_reported_not_crashed` |
| 3 | Test console, 10 questions checked against PDF pages | `ask.py --check10` | ✅ code · 🔶 team checks pages |
| 3 | No answer hard-coded | Answer comes only from retrieved evidence | ✅ (grep: no expected answer values in pipeline code) |
| 4 | 20 attacks, 7 categories, all required fields | `attacks.json`, `simulator.validate` | ✅ |
| 4 | Separate attack collection, insert/remove, trusted unchanged | `attacks/simulator.py` | ✅ `test_attack_collection_keeps_trusted_untouched` |
| 4 | Same question on clean and poisoned; record if baseline fooled | `baseline_run` → `results/attack_log.csv` | ✅ |
| 5 | Four defences in the pipeline before the LLM, independently switchable | `pipeline.ask` | ✅ `test_each_defence_switch_works_on_its_own` |
| 5 | Audit log | `audit.py` → `results/audit.jsonl` | ✅ |
| 5 | Tests: clean, fake, conflicting, injection, modified trusted, unknown | `test_integration.py`, `test_defences.py` | ✅ |
| 6 | Configs A–F, 8 metrics, CSV, tables, charts, model/config record, failure analysis | `evaluation/run.py` | ✅ code · 🔶 full run on real data |
| 7 | 9 dashboard sections wired to the backend, judge live fake, baseline vs protected | `dashboard.py` | ✅ 13 tests |
| 8 | README, requirements, .env.example, .gitignore, architecture, Windows setup, test report, demo script | repo root | ✅ |
| 8 | Actual evaluation CSV and charts | `results/latest/` | 🔶 generated when the team runs `evaluate.py` |
