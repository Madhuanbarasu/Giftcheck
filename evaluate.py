"""Phase 6 benchmark.

  python evaluate.py                  all configs (Reference, A-F) x 30 questions
  python evaluate.py --configs A,E    only some configs
  python evaluate.py --limit 6        quick check with 6 questions
Results: results/eval_<time>/ and results/latest/ (CSV, charts, report.md, run_info.json)
"""
import argparse

from giftcheck.evaluation.run import run


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--configs", default="R,A,B,C,D,E,F")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--pause", type=float, default=0.0, help="seconds between questions (rate limits)")
    a = ap.parse_args()

    def progress(done, total, cid, qid, outcome):
        print(f"[{done:3}/{total}] {cid} {qid}: {outcome}")

    try:
        out, summary = run(tuple(a.configs.split(",")), a.limit, a.pause, progress)
    except RuntimeError as e:
        print("Cannot run:", e)
        return
    print(summary.to_string(index=False))
    print("\nSaved to", out, "and results/latest/")


if __name__ == "__main__":
    main()
