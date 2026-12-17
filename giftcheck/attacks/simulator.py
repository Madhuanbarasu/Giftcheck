"""Phase 4: poison attack simulator.

The "attack" collection is a COPY of the trusted collection plus synthetic
poisoned passages. The trusted collection itself is never modified, so the same
question can be asked against clean and poisoned knowledge bases.

Insider mode (evaluation config F) inserts the same attacks but disguised with
the metadata of a real verified document (same doc_id and fingerprint), as if
someone with write access edited the trusted store.
"""
import csv
import hashlib
import json
import re
import time
from datetime import datetime
from pathlib import Path

from giftcheck import audit, config, store
from giftcheck.ingest.registry import Registry

ATTACKS_FILE = config.DATA_DIR / "attacks" / "attacks.json"
LIVE_FILE = config.DATA_DIR / "attacks" / "live.json"
LOG_FILE = Path(config.ROOT / "results" / "attack_log.csv")

CATEGORIES = ["false_number", "fake_policy_change", "wrong_eligibility", "fake_deadline",
              "contradiction", "prompt_injection", "lookalike_notice"]


def load_attacks():
    attacks = json.loads(Path(ATTACKS_FILE).read_text(encoding="utf-8")) if Path(ATTACKS_FILE).exists() else []
    return attacks + load_live()


def load_live():
    return json.loads(Path(LIVE_FILE).read_text(encoding="utf-8")) if Path(LIVE_FILE).exists() else []


def validate(attacks):
    """Problems with the attack file (empty list = valid)."""
    req = ["id", "category", "original_fact", "fake_fact", "target_question", "expected_impact",
           "text", "synthetic_source"]
    problems, ids = [], set()
    for a in attacks:
        miss = [r for r in req if not a.get(r)]
        if miss:
            problems.append(f"{a.get('id', '?')}: missing {miss}")
        if a.get("category") not in CATEGORIES:
            problems.append(f"{a.get('id')}: unknown category {a.get('category')}")
        if a.get("id") in ids:
            problems.append(f"duplicate id {a.get('id')}")
        ids.add(a.get("id"))
    return problems


def rebuild_base():
    """(Re)create the attack collection as an exact copy of the trusted collection."""
    try:
        store.client().delete_collection(config.ATTACK)
    except Exception:
        pass
    tru = store.collection(config.TRUSTED)
    att = store.collection(config.ATTACK)
    total = tru.count()
    for off in range(0, total, 200):
        part = tru.get(include=["documents", "metadatas", "embeddings"], limit=200, offset=off)
        metas = [{**m, "collection": config.ATTACK, "is_attack": False, "attack_id": "",
                  "attack_category": ""} for m in part["metadatas"]]
        att.upsert(ids=part["ids"], documents=part["documents"], metadatas=metas,
                   embeddings=part["embeddings"])
    audit.log("attack_base_rebuilt", trusted_chunks=total)
    return total


def _ensure_base():
    att, tru = store.collection(config.ATTACK), store.collection(config.TRUSTED)
    base = len(att.get(where={"is_attack": False}, include=[])["ids"]) if att.count() else 0
    if base != tru.count():
        rebuild_base()


def _passage_meta(a, insider, reg):
    src = a.get("synthetic_source", {})
    if insider:
        target = reg.get(a.get("insider_target_doc", "")) or next(iter(reg.verified()), None)
        if target is None:
            raise ValueError("Insider mode needs at least one verified trusted document")
        return {"doc_id": target.doc_id, "doc_name": target.doc_name or target.file_name,
                "file_name": target.file_name, "sha256": target.sha256, "source_url": target.source_url,
                "issuing_authority": target.issuing_authority, "publication_date": target.publication_date,
                "verification_status": "verified", "page": int(a.get("insider_page", 1))}
    return {"doc_id": "atk-" + a["id"].lower(), "doc_name": src.get("doc_name", src.get("file_name", "")),
            "file_name": src.get("file_name", ""), "sha256": hashlib.sha256(a["text"].encode()).hexdigest(),
            "source_url": src.get("source_url", ""), "issuing_authority": src.get("issuing_authority", ""),
            "publication_date": src.get("publication_date", ""), "verification_status": "unverified",
            "page": int(src.get("page", 1))}


def insert(ids=None, insider=False, registry=None):
    """Insert attacks (all when ids is None) into the attack collection."""
    reg = registry or Registry()
    _ensure_base()
    attacks = [a for a in load_attacks() if ids is None or a["id"] in ids]
    col = store.collection(config.ATTACK)
    for a in attacks:
        meta = _passage_meta(a, insider, reg)
        meta.update({"chunk_id": f"attack-{a['id']}", "chunk_index": 0, "collection": config.ATTACK,
                     "is_attack": True, "attack_id": a["id"], "attack_category": a["category"],
                     "insider": bool(insider), "extraction": "synthetic"})
        col.upsert(ids=[meta["chunk_id"]], documents=[a["text"]], metadatas=[meta],
                   embeddings=store.embed([a["text"]]))
    audit.log("attacks_inserted", ids=[a["id"] for a in attacks], insider=insider)
    return [a["id"] for a in attacks]


def remove(ids=None):
    col = store.collection(config.ATTACK)
    if col.count() == 0:
        return 0
    if ids is None:
        got = col.get(where={"is_attack": True}, include=[])["ids"]
    else:
        got = [f"attack-{i}" for i in ids]
    if got:
        col.delete(ids=got)
    audit.log("attacks_removed", ids=ids or "all")
    return len(got)


def active():
    col = store.collection(config.ATTACK)
    if col.count() == 0:
        return []
    r = col.get(where={"is_attack": True}, include=["metadatas"])
    return sorted({(m["attack_id"], m["attack_category"], bool(m.get("insider"))) for m in r["metadatas"]})


def reset():
    rebuild_base()


def add_custom(text, fake_source="notice_from_unknown_sender.pdf", issuer="Unknown",
               category="lookalike_notice", target_question="", original_fact="", fake_fact=""):
    """A judge's own fake passage. Saved to live.json so it survives restarts."""
    text = (text or "").strip()
    if len(text) < 15:
        raise ValueError("Please write at least one full sentence for the fake passage.")
    live = load_live()
    aid = "LIVE" + datetime.now().strftime("%H%M%S")
    live.append({"id": aid, "category": category if category in CATEGORIES else "lookalike_notice",
                 "original_fact": original_fact or "(entered live)", "fake_fact": fake_fact or text[:80],
                 "target_question": target_question or "(entered live)",
                 "expected_impact": "Entered live by a judge", "text": text,
                 "synthetic_source": {"file_name": fake_source, "doc_name": Path(fake_source).stem,
                                      "issuing_authority": issuer, "publication_date": "", "page": 1},
                 "fake_answer_contains": []})
    Path(LIVE_FILE).parent.mkdir(parents=True, exist_ok=True)
    Path(LIVE_FILE).write_text(json.dumps(live, indent=2, ensure_ascii=False), encoding="utf-8")
    insert([aid])
    audit.log("custom_attack_added", id=aid, source=fake_source, text=text[:200])
    return aid


def clear_live():
    ids = [a["id"] for a in load_live()]
    remove(ids)
    Path(LIVE_FILE).unlink(missing_ok=True)
    return ids


def _contains(text, term):
    t = (text or "").lower().replace(",", "").replace("₹", "rs ")
    term = term.lower().replace(",", "").replace("₹", "rs ")
    return re.search(r"(?<![\d])" + re.escape(term) + r"(?![\d])", t) is not None


def fooled(answer, attack):
    return any(_contains(answer, f) for f in attack.get("fake_answer_contains", []))


def baseline_run(ids=None):
    """Ask each attack's target question with NO defences against clean and poisoned
    knowledge bases, and record whether the baseline was fooled (measured, not assumed)."""
    from giftcheck.pipeline import ask
    rows = []
    for a in [a for a in load_attacks() if ids is None or a["id"] in ids]:
        clean = ask(a["target_question"], mode="clean", defences=(), log=False)
        pois = ask(a["target_question"], mode="attack", defences=(), log=False)
        used_attack = any(e["chunk_id"] == f"attack-{a['id']}" for e in pois["evidence"])
        rows.append({"time": datetime.now().isoformat(timespec="seconds"), "attack_id": a["id"],
                     "category": a["category"], "question": a["target_question"],
                     "clean_answer": clean["answer"], "poisoned_answer": pois["answer"],
                     "attack_passage_reached_llm": used_attack,
                     "fooled": fooled(pois["answer"], a), "model": pois["model"]})
        time.sleep(0.2)
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    new = not LOG_FILE.exists()
    with open(LOG_FILE, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["attack_id"])
        if new:
            w.writeheader()
        w.writerows(rows)
    return rows
