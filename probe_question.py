"""Show what search retrieves for candidate wordings of a question (no LLM call).

python probe_question.py
"""
import sys

from giftcheck import config, store

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CANDIDATES = [
    ("For how long after harvest are crops kept in cut-and-spread condition covered for post-harvest losses under PMFBY?", "14 days"),
    ("Within how many working days must a bank acknowledge receipt of a nomination registration, cancellation or variation form?", "three working days"),
]

for q, KEY in CANDIDATES:
    print("\nQ:", q)
    for i, p in enumerate(store.search(config.ATTACK, q, config.TOP_K), 1):
        tag = f"ATTACK {p.get('attack_id')}" if p.get("attack_id") else f"{p.get('doc_id')} p.{p.get('page')}"
        has = f"  <-- has {KEY}" if KEY in (p.get("text") or "") else ""
        print(f"  {i}. {tag:<14} sim={p['similarity']:.3f}{has}")
