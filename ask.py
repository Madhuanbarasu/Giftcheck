"""Phase 3 test console.

  python ask.py "How often must a bank update KYC for high-risk customers?"
  python ask.py --mode attack --compare "..."      baseline vs GiftCheck side by side
  python ask.py --defences allowlist,trust "..."   choose defences (default: all four)
  python ask.py --check10                          run the first 10 questions and print answers + pages
"""
import argparse
import json

from giftcheck.pipeline import ALL_DEFENCES, ask


def show(title, r):
    print(f"\n=== {title} ===  decision: {r['decision'].upper()}  ({r['latency_ms']} ms, {r['model']})")
    print(r["answer"])
    for c in r["citations"]:
        print(f"  cites: {c['doc_name']} p.{c['page']}  {'[verified]' if c['verified'] else '[UNVERIFIED]'}")
    for q in r["quarantined"]:
        print(f"  QUARANTINED [{', '.join(q['defences'])}] {q['doc_name']} p.{q['page']}: {q['reason'][:150]}")
    for c in r["conflicts"]:
        print(f"  CONFLICT {c.get('a') or c.get('what')} ({c['p1_doc']} p.{c['p1_page']}) vs {c.get('b', '')} ({c['p2_doc']} p.{c['p2_page']})")
    for w in r["warnings"]:
        print("  warning:", w)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="?")
    ap.add_argument("--mode", default="clean", choices=["clean", "attack"])
    ap.add_argument("--defences", default=",".join(ALL_DEFENCES))
    ap.add_argument("--compare", action="store_true")
    ap.add_argument("--check10", action="store_true")
    a = ap.parse_args()
    defs = [d for d in a.defences.split(",") if d]
    if a.check10:
        qs = json.load(open("questions.json", encoding="utf-8"))
        for q in [q for q in qs if q.get("answerable", True)][:10]:
            show(q["id"] + " " + q["question"], ask(q["question"], mode="clean", defences=defs))
        print("\nNow open each cited page in the PDF and confirm the answer. Mark it in questions.json "
              "(\"verified_against_pdf\": true, \"source\": {\"doc_id\": ..., \"page\": N}).")
        return
    if not a.question:
        ap.print_help()
        return
    if a.compare:
        show("BASELINE (no defences)", ask(a.question, mode=a.mode, defences=()))
        show("GIFTCHECK (" + ", ".join(defs) + ")", ask(a.question, mode=a.mode, defences=defs))
    else:
        show(f"{a.mode} / {', '.join(defs) or 'no defences'}", ask(a.question, mode=a.mode, defences=defs))


if __name__ == "__main__":
    main()
