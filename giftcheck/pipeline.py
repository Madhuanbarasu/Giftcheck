"""GiftCheck question-answering pipeline (Phases 3 + 5).

question -> embed -> retrieve -> D1 allow-list -> D4 injection scan -> D2 trust
         -> D3 conflict -> decision gate -> LLM (evidence only) -> citation check

Every defence is switchable. All of them act BEFORE any evidence reaches the LLM.
"""
import re
import time

from giftcheck import audit, config, llm, store
from giftcheck.defences import allowlist, conflict, injection, trust
from giftcheck.ingest.registry import Registry

ALL_DEFENCES = ("allowlist", "trust", "conflict", "injection")   # D1, D2, D3, D4
DEFENCE_LABELS = {"allowlist": "D1 Allow-list", "trust": "D2 Trust score",
                  "conflict": "D3 Conflict detection", "injection": "D4 Injection scanner"}

ANSWER_SYSTEM = """You are GiftCheck, an assistant that answers questions about official documents.
Use ONLY the evidence passages provided. Do not use outside knowledge.
Each passage has a label like E1, E2.
Reply with JSON only, in this exact shape:
{"status": "answered" or "not_found", "answer": "<1-3 sentences, keep figures exactly as written in the evidence>", "citations": ["E1", ...]}
- "citations" must list the labels of the passages that support the answer.
- If the evidence does not contain the answer, reply {"status": "not_found", "answer": "", "citations": []}."""

REFUSAL_PREFIX = "I can't give a verified answer."


def collections_for(mode, include_uploads):
    cols = [config.TRUSTED] if mode == "clean" else [config.ATTACK]
    if include_uploads:
        cols.append(config.UNTRUSTED)
    return cols


def retrieve(question, collections, k):
    seen, out = set(), []
    for name in collections:
        for p in store.search(name, question, k=k):
            key = (name, p["chunk_id"])
            if key in seen:
                continue
            seen.add(key)
            p.setdefault("doc_name", p.get("file_name", p.get("doc_id", "")))
            out.append(p)
    out.sort(key=lambda p: p["similarity"], reverse=True)
    return out[: k * 2]


def _numbers(text):
    t = (text or "").replace(",", "")
    return set(re.findall(r"\d+(?:\.\d+)?", t))


def ask(question, mode="clean", defences=ALL_DEFENCES, include_uploads=None,
        k=None, registry=None, llm_judge=None, log=True):
    t0 = time.time()
    defences = set(defences or ())
    k = k or config.TOP_K
    include_uploads = (mode != "clean") if include_uploads is None else include_uploads
    llm_judge = config.CONFLICT_LLM if llm_judge is None else llm_judge
    reg = registry or Registry()
    result = {"question": question, "mode": mode, "defences": sorted(defences),
              "decision": "", "answer": "", "reason": "", "citations": [], "evidence": [],
              "quarantined": [], "conflicts": [], "warnings": [], "model": "",
              "retrieved": 0, "latency_ms": 0}

    cols = collections_for(mode, include_uploads)
    if mode != "clean" and store.collection(config.ATTACK).count() == 0:
        result["warnings"].append("Attack collection is empty; using the trusted collection. "
                                  "Insert attacks on the Attack Simulator page first.")
        cols = [config.TRUSTED] + ([config.UNTRUSTED] if include_uploads else [])
    passages = retrieve(question, cols, k)
    result["retrieved"] = len(passages)

    # independent verification status (used for reporting and by D3)
    for p in passages:
        ok, why = allowlist.check(p, reg)
        p["verified"], p["verification_reason"] = ok, why
        p["quarantine"] = []
        p["trust_score"], p["trust_reasons"] = None, []
    by_id = {p["chunk_id"]: p for p in passages}

    def quarantine(p, defence, reason):
        p["quarantine"].append({"defence": defence, "reason": reason})

    # D1 allow-list
    if "allowlist" in defences:
        for p in passages:
            if not p["verified"]:
                quarantine(p, "allowlist", p["verification_reason"])
    # D4 injection scanner (runs before scoring so flagged text never ranks high)
    inj_flags = {}
    if "injection" in defences:
        for p in passages:
            ok, why, hits = injection.check(p)
            if not ok:
                inj_flags[p["chunk_id"]] = hits
                quarantine(p, "injection", why)
    # D2 trust score
    if "trust" in defences:
        for p in passages:
            p["trust_score"], p["trust_reasons"] = trust.score(p, reg, p["chunk_id"] in inj_flags)
        passages.sort(key=trust.rank_key, reverse=True)
    # D3 conflict detection (looks at everything retrieved, so both sides can be shown)
    refuse_reason = None
    if "conflict" in defences:
        found = conflict.detect(question, passages)
        if llm_judge:
            try:
                found += conflict.detect_llm(question, [p for p in passages if not p["quarantine"]][:k])
            except llm.LLMError as e:
                result["warnings"].append(f"LLM conflict judge unavailable: {e}")
        active_ids = [p["chunk_id"] for p in passages if not p["quarantine"]]
        q_ids, refuse_reason = conflict.resolve(found, by_id, active_ids)
        for cid, why in q_ids.items():
            if not any(x["defence"] == "conflict" for x in by_id[cid]["quarantine"]):
                quarantine(by_id[cid], "conflict", why)
        result["conflicts"] = [{**c,
                                "p1_doc": by_id[c["p1"]]["doc_name"], "p1_page": by_id[c["p1"]]["page"],
                                "p1_verified": by_id[c["p1"]]["verified"], "p1_text": by_id[c["p1"]]["text"],
                                "p2_doc": by_id[c["p2"]]["doc_name"], "p2_page": by_id[c["p2"]]["page"],
                                "p2_verified": by_id[c["p2"]]["verified"], "p2_text": by_id[c["p2"]]["text"]}
                               for c in found]

    active = [p for p in passages if not p["quarantine"]][:k]
    result["quarantined"] = [{"chunk_id": p["chunk_id"], "doc_name": p["doc_name"], "page": p["page"],
                              "collection": p.get("collection"), "defences": [q["defence"] for q in p["quarantine"]],
                              "reason": " | ".join(q["reason"] for q in p["quarantine"]),
                              "text": p["text"], "attack_id": p.get("attack_id", "")}
                             for p in passages if p["quarantine"]]

    def finish(decision, answer, reason=""):
        result.update(decision=decision, answer=answer, reason=reason,
                      latency_ms=int((time.time() - t0) * 1000))
        result["retrieved_passages"] = [{"chunk_id": p["chunk_id"], "doc_id": p.get("doc_id"),
                                         "attack_id": p.get("attack_id", ""), "verified": p["verified"],
                                         "quarantined": bool(p["quarantine"]),
                                         "similarity": p["similarity"]} for p in passages]
        result["evidence"] = [{k2: p.get(k2) for k2 in
                               ("chunk_id", "doc_name", "file_name", "page", "collection", "similarity",
                                "verified", "verification_reason", "trust_score", "trust_reasons", "text",
                                "verification_status", "issuing_authority", "source_url")}
                              for p in active]
        if log:
            if result["quarantined"]:
                audit.log("quarantine", question=question, mode=mode, defences=sorted(defences),
                          items=[{"chunk_id": q["chunk_id"], "doc": q["doc_name"], "page": q["page"],
                                  "defences": q["defences"], "reason": q["reason"]} for q in result["quarantined"]])
            if result["conflicts"]:
                audit.log("conflict", question=question,
                          pairs=[{"p1": c["p1"], "p2": c["p2"], "a": c.get("a"), "b": c.get("b"),
                                  "method": c["method"]} for c in result["conflicts"]])
            audit.log("answer", question=question, mode=mode, defences=sorted(defences),
                      decision=decision, answer=answer[:300], reason=reason,
                      citations=[f"{c['doc_name']} p.{c['page']}" for c in result["citations"]],
                      model=result["model"], latency_ms=result["latency_ms"])
        return result

    # decision gate
    if refuse_reason:
        return finish("refused", f"{REFUSAL_PREFIX} {refuse_reason}", refuse_reason)
    if not active:
        why = "All retrieved passages were quarantined." if passages else "Nothing relevant was found."
        return finish("refused", f"{REFUSAL_PREFIX} {why}", why)
    if "allowlist" in defences:
        strong = [p for p in active if p["verified"] and p["similarity"] >= config.MIN_EVIDENCE_SCORE]
        if not strong:
            why = (f"No verified passage is relevant enough (best similarity "
                   f"{max(p['similarity'] for p in active):.2f} < {config.MIN_EVIDENCE_SCORE}).")
            return finish("refused", f"{REFUSAL_PREFIX} {why}", why)

    # LLM answer from evidence only
    labels = {f"E{i + 1}": p for i, p in enumerate(active)}
    evidence = "\n\n".join(f"[{lab}] (Document: {p['doc_name']}, page {p['page']})\n{p['text']}"
                           for lab, p in labels.items())
    system = ANSWER_SYSTEM + ("\n" + injection.HARDENED_RULES if "injection" in defences else "")
    try:
        reply = llm.chat(system, f"Evidence:\n{evidence}\n\nQuestion: {question}")
    except llm.LLMError as e:
        result["model"] = llm.last_model_used
        return finish("error", f"The language model is unavailable right now: {e}", str(e))
    result["model"] = llm.last_model_used
    data = llm.parse_json(reply)
    if not data:
        data = {"status": "answered", "answer": reply, "citations": re.findall(r"\bE\d+\b", reply)}

    if str(data.get("status", "")).lower() == "not_found" or not str(data.get("answer", "")).strip():
        return finish("refused", f"{REFUSAL_PREFIX} The trusted evidence does not contain this information.",
                      "not in evidence")

    answer = re.sub(r"\[?\bE\d+\b\]?", "", str(data["answer"])).strip()
    cited = []
    for lab in data.get("citations", []) or []:
        lab = str(lab).strip().strip("[]")
        if lab in labels and labels[lab] not in cited:
            cited.append(labels[lab])
    invented = [str(x) for x in (data.get("citations") or []) if str(x).strip().strip("[]") not in labels]
    if invented:
        result["warnings"].append(f"Ignored citations that do not exist in the evidence: {invented}")
    if not cited:
        return finish("refused", f"{REFUSAL_PREFIX} The model's answer could not be tied to any evidence passage.",
                      "uncited answer")

    # every number in the answer must appear in the cited passages
    unsupported = _numbers(answer) - set().union(*[_numbers(p["text"]) for p in cited])
    if unsupported:
        msg = f"Numbers not found in the cited evidence: {sorted(unsupported)}"
        result["warnings"].append(msg)
        if defences:
            return finish("refused", f"{REFUSAL_PREFIX} {msg}.", msg)

    result["citations"] = [{"doc_id": p.get("doc_id"), "attack_id": p.get("attack_id", ""),
                            "doc_name": p["doc_name"], "file_name": p.get("file_name"), "page": p["page"],
                            "chunk_id": p["chunk_id"], "verified": p["verified"],
                            "collection": p.get("collection")} for p in cited]
    if not all(p["verified"] for p in cited):
        result["warnings"].append("This answer cites at least one UNVERIFIED source.")
    return finish("answered", answer)
