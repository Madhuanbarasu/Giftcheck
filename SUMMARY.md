# GiftCheck: one-page summary

**HackNorth: Polar Edition · Track 2: RAG & Agents · Problem 2.2 The Bad Gift Tag · Team Slytherin**
Mahalakshmi S · Megha A · Madhu Chandrika A

## Problem
A RAG assistant answers from a library of documents. An attacker who cannot break the assistant can still slip a fake page into that library. The assistant then repeats the fake fact confidently, with a citation. Example: RBI's rules give a fraud victim **zero liability if reported within three working days**; a look-alike copy of the same table says **one working day**, and a fake circular says OTPs may be sent to a "bank agent".

## Solution
GiftCheck is a RAG assistant over official public documents that checks its evidence **before** the language model sees it, through four defences that can each be switched on or off:

1. **Trusted-source allow-list:** only documents with recorded provenance (official URL, issuer, who checked them) and an unchanged SHA-256 fingerprint count as verified. A file name alone is never trusted.
2. **Trust score:** an explainable 0–100 score (provenance, integrity, official domain, trusted store) that ranks verified evidence first.
3. **Conflict check:** compares amounts, numbers, dates and eligibility across sources. Verified vs unverified: the unverified source is quarantined. Two "verified" sources disagree: GiftCheck refuses instead of guessing.
4. **Prompt-injection scanner:** quarantines passages that try to give the AI instructions.

Every answer cites document and page; citations are checked against the evidence, and numbers in the answer must appear in the cited text. When verification is insufficient, GiftCheck refuses. It also tells the user **which source was poisoned and why** (the bonus).

## Data
- 5 public documents, all 50+ pages (660 pages): PMFBY Operational Guidelines 2023 (213), RBI Responsible Business Conduct Directions 2025 (161), NIST AI 100-2e2025 Adversarial Machine Learning (127), RBI KYC Directions 2025 (103), RBI Cybersecurity and Technology Risk Directions 2026 (56)
- 20 synthetic poisoned passages in 7 categories, each aimed at a real clause and page (look-alike copies of real tables, fake RBI circulars, fake corrigenda, hidden and role-marker instructions, a fraud-enabling OTP rule)
- 30 test questions: 10 targeting poisoned facts, 20 normal (3 deliberately unanswerable); every expected answer checked against its PDF page

## Evaluation
The same 30 questions are run on: clean library; poisoned library with no defences (baseline); then each defence added in turn; and an insider-attack stress test. We measure wrong answers on the 10 targeted questions, correct answers on the other 20, refusals, false positives, citation correctness, detection precision and recall, and latency. All numbers are measured, never estimated.

**Results (measured, 30 questions):** wrong answers on the 10 targeted questions fell from **60%** with no defences to **0%** with any defence on (allow-list alone, and every combination up to all four). Every poisoned source was detected and named. On the other 20 questions there were 0 wrong answers with defences on; 2 questions did not complete because of the free API's rate limit. Citation correctness: 100%. Insider test: fakes written inside trusted files still fooled 2 of 10 (run partly incomplete because of the rate limit).

## Honest limits
- An **insider** who edits text inside the trusted store with a real document's fingerprint passes the allow-list and the trust score. Only the conflict check can react, by refusing when the genuine passage disagrees.
- The injection scanner is pattern-based, and the rule-based conflict check covers numbers, dates and eligibility, not every kind of policy wording.

## Stack
Python · ChromaDB · all-MiniLM-L6-v2 (ONNX) · Groq `openai/gpt-oss-120b` · PyMuPDF / pypdf · Streamlit · pandas. 52 automated tests.

## AI assistance
Claude (Anthropic) was used for planning, code, tests, attack and question drafting, slides and documentation. The team reviewed and ran everything, and checked facts against the source PDFs.
