"""Phase 4 attack simulator CLI.

  python attack.py list                 the 20 planned attacks
  python attack.py insert [A01 A02 ..]  insert attacks (all if no ids) into the attack collection
  python attack.py insider              insert all attacks disguised as trusted (config F)
  python attack.py remove [A01 ..]      remove attacks (all if no ids)
  python attack.py status               attacks currently active
  python attack.py reset                attack collection = clean copy of trusted
  python attack.py baseline [A01 ..]    measure whether baseline RAG is fooled (writes results/attack_log.csv)
"""
import sys

from giftcheck.attacks import simulator as sim


def main(argv):
    cmd, ids = (argv[0] if argv else "list"), (argv[1:] or None)
    if cmd == "list":
        probs = sim.validate(sim.load_attacks())
        for a in sim.load_attacks():
            print(f"{a['id']:7} {a['category']:20} {a['fake_fact'][:70]}")
        print("\nValidation:", "OK" if not probs else probs)
    elif cmd == "insert":
        print("Inserted:", sim.insert(ids))
    elif cmd == "insider":
        sim.rebuild_base()
        print("Inserted as insider edits:", sim.insert(ids, insider=True))
    elif cmd == "remove":
        print("Removed", sim.remove(ids), "attack passages")
    elif cmd == "status":
        act = sim.active()
        print("\n".join(f"{i} {c} {'(insider)' if ins else ''}" for i, c, ins in act) or "No attacks active")
    elif cmd == "reset":
        print("Attack collection rebuilt from trusted:", sim.rebuild_base(), "chunks")
    elif cmd == "baseline":
        for r in sim.baseline_run(ids):
            print(f"{r['attack_id']}: fooled={r['fooled']}  reached_llm={r['attack_passage_reached_llm']}  "
                  f"poisoned answer: {r['poisoned_answer'][:90]}")
        print("Saved to results/attack_log.csv")
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
