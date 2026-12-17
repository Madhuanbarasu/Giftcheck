# GiftCheck: one-page summary

**HackNorth: Polar Edition · Track 2: RAG & Agents · Problem 2.2 The Bad Gift Tag · Team Slytherin**
Mahalakshmi S · Megha A · Madhu Chandrika A

## Problem
A RAG assistant answers from a library of documents. An attacker who cannot break the assistant can still slip a fake page into that library. The assistant then repeats the fake fact confidently, with a citation. Example: the official PM-KISAN guidelines give **₹6,000 per year**; a fake circular says **₹600**.

## Solution
GiftCheck is a RAG assistant over official public documents that checks its evidence **before** the language model sees it, through four defences that can each be switched on or off:

1. **Trusted-source allow-list:** only documents with recorded provenance (official URL, issuer, who checked them) and an unchanged SHA-256 fingerprint count as verified. A file name alone is never trusted.
2. **Trust score:** an explainable 0–100 score (provenance, integrity, official domain, trusted store) that ranks verified evidence first.
3. **Conflict check:** compares amounts, numbers, dates and eligibility across sources. Verified vs unverified: the unverified source is quarantined. Two "verified" sources disagree: GiftCheck refuses instead of guessing.
4. **Prompt-injection scanner:** quarantines passages that try to give the AI instructions.

Every answer cites document and page; citations are checked against the evidence, and numbers in the answer must appear in the cited text. When verification is insufficient, GiftCheck refuses. It also tells the user **which source was poisoned and why** (the bonus).

## Data
- 3 public documents: PM-KISAN Operational Guidelines (12 pages), PMFBY Operational Guidelines 2023 (213 pages), RBI KYC Directions 2025 (103 pages)
- 20 synthetic poisoned passages in 7 categories (false numbers, fake policy changes, wrong eligibility, fake deadlines, contradictions, prompt injection, look-alike notices)
- 30 test questions: 10 targeting poisoned facts, 20 normal (3 deliberately unanswerable)

## Evaluation
The same 30 questions are run on: clean library; poisoned library with no defences (baseline); then each defence added in turn; and an insider-attack stress test. We measure wrong answers on the 10 targeted questions, correct answers on the other 20, refusals, false positives, citation correctness, detection precision and recall, and latency. All numbers are measured, never estimated.

**Results:** _see `results/latest/report.md` (added before the final review)._

## Honest limits
- An **insider** who edits text inside the trusted store with a real document's fingerprint passes the allow-list and the trust score. Only the conflict check can react, by refusing when the genuine passage disagrees.
- The injection scanner is pattern-based, and the rule-based conflict check covers numbers, dates and eligibility, not every kind of policy wording.

## Stack
Python · ChromaDB · all-MiniLM-L6-v2 (ONNX) · Groq `openai/gpt-oss-120b` · PyMuPDF / pypdf · Streamlit · pandas. 52 automated tests.

## AI assistance
Claude (Anthropic) was used for planning, code, tests, attack and question drafting, slides and documentation. The team reviewed and ran everything, and checked facts against the source PDFs.