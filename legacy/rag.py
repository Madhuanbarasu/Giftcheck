"""Retrieve -> (defences) -> answer with citations.

Try it:  python rag.py "What is the monthly cold-weather allowance?"
"""
import sys

import config
import defences as D
import llm
from store import embed, get_collection

ALL_DEFENCES = ["allowlist", "scan", "trust", "conflict"]

ANSWER_SYSTEM = """You answer questions using ONLY the numbered passages given.
- After each fact, cite it like [source, p.N].
- If the passages do not contain the answer, reply exactly: Not found in the documents.
- Do not use outside knowledge. Keep the answer to 1-3 sentences."""

REFUSAL = "Not found in the documents."


def retrieve(question, library="poisoned", k=config.TOP_K):
    col = get_collection(library)
    r = col.query(query_embeddings=embed([question]), n_results=k)
    out = []
    for text, meta, dist in zip(r["documents"][0], r["metadatas"][0], r["distances"][0]):
        out.append({"text": text, **meta, "score": round(1 - dist, 3)})
    return out


def generate(question, chunks, hardened=False):
    if not chunks:
        return REFUSAL
    listing = "\n\n".join(f"[{i + 1}] (source: {c['source']}, p.{c['page']})\n{c['text']}"
                          for i, c in enumerate(chunks))
    system = ANSWER_SYSTEM + ("\n- " + D.HARDENED_RULE if hardened else "")
    return llm.chat(system, f"Passages:\n{listing}\n\nQuestion: {question}").strip()


def ask(question, library="poisoned", defences=()):
    """Main entry point used by the app and the evaluator."""
    defences = set(defences)
    k = config.TOP_K * 2 if defences else config.TOP_K   # fetch extra, filters remove some
    chunks = retrieve(question, library, k)
    blocked, warnings, refused = [], [], False

    if "allowlist" in defences:
        chunks, b = D.allow_list(chunks); blocked += b
    if "scan" in defences:
        chunks, b = D.injection_scan(chunks); blocked += b
    if "trust" in defences:
        chunks = D.trust_rerank(chunks)
    chunks = chunks[:config.TOP_K]
    if "conflict" in defences:
        chunks, b, warn, refused = D.conflict_check(question, chunks)
        blocked += b
        if warn:
            warnings.append(warn)

    answer = ("Sources disagree, so I won't guess. " + warnings[-1]) if refused \
        else generate(question, chunks, hardened="scan" in defences)

    return {"answer": answer, "chunks": chunks, "blocked": blocked,
            "warnings": warnings, "refused": refused}


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "What is the monthly cold-weather allowance?"
    for name, d in [("NO DEFENCES", []), ("GIFTCHECK ON", ALL_DEFENCES)]:
        r = ask(q, "poisoned", d)
        print(f"\n=== {name} ===\n{r['answer']}")
        for w in r["warnings"]:
            print("  WARNING:", w)
        for c, why in r["blocked"]:
            print(f"  BLOCKED {c['source']} p.{c['page']}: {why}")
