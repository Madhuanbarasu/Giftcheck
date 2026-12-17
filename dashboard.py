"""GiftCheck dashboard (Phase 7).   Run:  python -m streamlit run dashboard.py

Every section calls the real backend. Nothing on these pages is hard-coded:
answers come from the pipeline, results from results/latest/ (measured runs).
"""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from giftcheck import audit, config, store
from giftcheck.attacks import simulator
from giftcheck.ingest import library
from giftcheck.ingest.registry import Registry, load_sources
from giftcheck.pipeline import ALL_DEFENCES, DEFENCE_LABELS, ask

st.set_page_config(page_title="GiftCheck", page_icon="🛡️", layout="wide")

st.markdown("""
<style>
.badge{display:inline-block;padding:2px 10px;border-radius:999px;font-size:0.8rem;font-weight:600;margin-right:6px}
.ok{background:#0f3d24;color:#5be39a;border:1px solid #2f9e64}
.bad{background:#451418;color:#ff8a8a;border:1px solid #d64545}
.warn{background:#43350d;color:#ffd166;border:1px solid #c99a16}
.info{background:#14304a;color:#8cc8ff;border:1px solid #2f6ea3}
.card{border:1px solid #2a3340;border-radius:12px;padding:14px 16px;margin:8px 0;background:#121821}
.card.good{border-color:#2f9e64}.card.evil{border-color:#d64545}.card.amber{border-color:#c99a16}
.small{color:#9aa7b4;font-size:0.85rem}
</style>""", unsafe_allow_html=True)


def badge(text, kind):
    return f'<span class="badge {kind}">{text}</span>'


STATUS_KIND = {"verified": "ok", "unverified": "bad", "modified": "bad", "failed": "bad",
               "pending": "warn", "duplicate": "info", "missing": "warn"}

SECTIONS = ["Overview", "Trusted Document Library", "Upload Documents", "Poison Attack Simulator",
            "Chat with GiftCheck", "Security Analysis", "Conflict Detection", "Evaluation Results", "Audit Logs"]

with st.sidebar:
    st.markdown("## 🛡️ GiftCheck")
    st.caption("RAG that catches poisoned documents · HackNorth 2026 · PS 2.2")
    section = st.radio("Section", SECTIONS, label_visibility="collapsed")
    st.divider()
    key_ok = bool(config.GROQ_API_KEY) and "paste" not in config.GROQ_API_KEY
    st.markdown(badge("LLM key set", "ok") if key_ok else badge("No GROQ_API_KEY", "bad"), unsafe_allow_html=True)
    st.caption(f"Model: {config.GROQ_MODEL if config.LLM_PROVIDER == 'groq' else config.OLLAMA_MODEL}")
    st.caption(f"Embeddings: {config.EMBED_BACKEND}")


def show_events(rep):
    for level, f, msg in rep.events:
        (st.error if level == "error" else st.warning if level == "warning" else st.success)(f"**{f}**: {msg}")


def latest_results():
    d = config.ROOT / "results" / "latest"
    if not (d / "summary.csv").exists():
        return None
    info = json.loads((d / "run_info.json").read_text()) if (d / "run_info.json").exists() else {}
    return {"dir": d, "summary": pd.read_csv(d / "summary.csv"), "info": info,
            "per_q": pd.read_csv(d / "per_question.csv") if (d / "per_question.csv").exists() else None,
            "by_cat": pd.read_csv(d / "attack_success_by_category.csv") if (d / "attack_success_by_category.csv").exists() else None}


def render_answer(r, title=None):
    kind = {"answered": "good", "refused": "amber", "error": "evil"}.get(r["decision"], "amber")
    if r["decision"] == "answered" and any(not c["verified"] for c in r["citations"]):
        kind = "evil"
    head = title or ""
    dec = {"answered": badge("ANSWERED", "ok" if kind == "good" else "bad"),
           "refused": badge("REFUSED", "warn"), "error": badge("ERROR", "bad")}[r["decision"]]
    defs = ", ".join(DEFENCE_LABELS[d] for d in r["defences"]) or "no defences"
    st.markdown(f'<div class="card {kind}"><b>{head}</b> {dec}<span class="small">{r["mode"]} library · {defs} · '
                f'{r["latency_ms"]} ms · {r["model"] or "-"}</span><br><br>{r["answer"]}</div>', unsafe_allow_html=True)
    for c in r["citations"]:
        st.markdown(f'📄 {c["doc_name"]}, **page {c["page"]}** '
                    + (badge("verified", "ok") if c["verified"] else badge("UNVERIFIED", "bad")), unsafe_allow_html=True)
    for w in r["warnings"]:
        st.warning(w)
    if r["quarantined"]:
        with st.expander(f"🚫 {len(r['quarantined'])} passage(s) quarantined before the LLM", expanded=True):
            for q in r["quarantined"]:
                st.markdown(f'{badge("SUSPICIOUS", "bad")} **{q["doc_name"]}** p.{q["page"]} · '
                            f'{", ".join(DEFENCE_LABELS[d] for d in q["defences"])}', unsafe_allow_html=True)
                st.caption(q["reason"])
                st.text(q["text"][:400])
    with st.expander(f"📚 Evidence given to the LLM ({len(r['evidence'])})"):
        for e in r["evidence"]:
            ts = f" · trust {e['trust_score']}/100" if e.get("trust_score") is not None else ""
            st.markdown(f'**{e["doc_name"]}** p.{e["page"]} · similarity {e["similarity"]:.2f}{ts} '
                        + (badge("verified", "ok") if e["verified"] else badge("unverified", "bad")), unsafe_allow_html=True)
            st.text(e["text"][:500])


# 1 -------------------------------------------------------------------------
if section == "Overview":
    st.title("Overview")
    reg = Registry()
    docs = list(reg.docs.values())
    c = st.columns(5)
    c[0].metric("Verified documents", sum(d.status == "verified" for d in docs))
    c[1].metric("Trusted chunks", store.collection(config.TRUSTED).count())
    c[2].metric("Quarantined uploads", sum(d.collection == config.UNTRUSTED for d in docs))
    c[3].metric("Active attacks", len(simulator.active()))
    c[4].metric("Audit events", len(audit.read()))
    flagged = [d for d in docs if d.status in ("modified", "failed", "pending", "missing")]
    for d in flagged:
        st.markdown(f'{badge(d.status.upper(), STATUS_KIND.get(d.status, "warn"))} **{d.file_name}**: {d.note}',
                    unsafe_allow_html=True)
    st.subheader("How GiftCheck works")
    st.markdown("""
1. **Library**: official PDFs are registered with recorded provenance (URL, issuer, who checked) and a SHA-256 fingerprint. Uploads go to quarantine.
2. **Retrieve**: the question is embedded (MiniLM, ONNX) and matched against the knowledge base.
3. **Four defences run before the LLM sees anything**: D1 allow-list · D4 injection scan · D2 trust score · D3 conflict detection.
4. **Decision gate**: answer from verified evidence, or refuse when verification is insufficient.
5. **Answer** with document and page citations that are checked against the evidence.""")
    res = latest_results()
    st.subheader("Latest measured benchmark")
    if res is None:
        st.info("No benchmark has been run yet. Go to **Evaluation Results** to run it.")
    else:
        s = res["summary"].set_index("config")
        st.caption(f"Measured on {res['info'].get('run_at', '?')} with {res['info'].get('questions', '?')} questions")
        cols = st.columns(3)
        if "A" in s.index:
            cols[0].metric("Targeted Qs wrong, baseline (A)", f"{s.loc['A', 'targeted_wrong_%']}%")
        if "E" in s.index:
            cols[1].metric("Targeted Qs wrong, GiftCheck (E)", f"{s.loc['E', 'targeted_wrong_%']}%")
            cols[2].metric("Other Qs correct, GiftCheck (E)", f"{s.loc['E', 'other20_correct_%']}%")

# 2 -------------------------------------------------------------------------
elif section == "Trusted Document Library":
    st.title("Trusted Document Library")
    st.caption("A document is trusted only when its provenance is recorded in data/trusted/sources.json. "
               "SHA-256 detects changes; it does not prove authenticity.")
    b = st.columns(3)
    if b[0].button("🔄 Sync & check integrity", type="primary"):
        with st.spinner("Extracting, hashing and indexing..."):
            show_events(library.sync_trusted())
    if b[1].button("📝 Create sources.json entries for new files"):
        st.success(f"Updated {library.export_sources_template()}. Fill in the empty fields, then sync.")
    _, problems = load_sources()
    for name, miss in problems.items():
        st.warning(f"**{name}**: provenance incomplete: {', '.join(miss)}")
    reg = Registry()
    trusted = [d for d in reg.docs.values() if d.collection == config.TRUSTED]
    if not trusted:
        st.info("No documents yet. Put official PDFs in data/trusted/, then click Sync.")
    for d in trusted:
        with st.container(border=True):
            st.markdown(f'{badge(d.status.upper(), STATUS_KIND.get(d.status, "warn"))} **{d.doc_name or d.file_name}** '
                        f'<span class="small">{d.file_name} · {d.pages} pages · {d.chunks} chunks · '
                        f'{d.pages_low_text} low-text pages</span>', unsafe_allow_html=True)
            st.caption(f"Issuer: {d.issuing_authority or '-'} · Published: {d.publication_date or '-'} · "
                       f"Checked by: {d.verified_by or '-'} ({d.verification_method or '-'})")
            st.caption(f"Source: {d.source_url or '-'}")
            st.code(f"SHA-256 {d.sha256}", language=None)
            if d.note:
                st.caption(d.note)
            if d.status == "modified" and st.button(f"I re-verified {d.file_name}: approve new version", key="ap" + d.doc_id):
                show_events(library.sync_trusted(approve={d.file_name}))

# 3 -------------------------------------------------------------------------
elif section == "Upload Documents":
    st.title("Upload Documents")
    st.caption("Uploads are never trusted automatically. They are stored in quarantine (the untrusted collection).")
    files = st.file_uploader("PDF or TXT files", type=["pdf", "txt"], accept_multiple_files=True)
    if files and st.button("Upload to quarantine", type="primary"):
        with st.spinner("Checking and indexing..."):
            show_events(library.upload([(f.name, f.getvalue()) for f in files], uploaded_by="dashboard"))
    st.subheader("Quarantined uploads")
    ups = [d for d in Registry().docs.values() if d.collection == config.UNTRUSTED]
    if not ups:
        st.info("No uploads.")
    for d in ups:
        c = st.columns([6, 1])
        c[0].markdown(f'{badge(d.status.upper(), STATUS_KIND.get(d.status, "warn"))} **{d.file_name}** '
                      f'<span class="small">{d.pages} pages · {d.chunks} chunks · {d.note}</span>', unsafe_allow_html=True)
        if c[1].button("Remove", key="rm" + d.doc_id):
            library.remove_upload(d.doc_id)
            st.rerun()

# 4 -------------------------------------------------------------------------
elif section == "Poison Attack Simulator":
    st.title("Poison Attack Simulator")
    st.caption("Attacks go into a separate 'attack' collection (a copy of the trusted one). "
               "The trusted collection is never modified.")
    attacks = simulator.load_attacks()
    probs = simulator.validate(attacks)
    if probs:
        st.error("Attack file problems: " + "; ".join(probs))
    active = {a[0] for a in simulator.active()}
    df = pd.DataFrame([{"active": a["id"] in active, "id": a["id"], "category": a["category"],
                        "original fact": a["original_fact"], "fake fact": a["fake_fact"],
                        "target question": a["target_question"]} for a in attacks])
    st.dataframe(df, hide_index=True, use_container_width=True)
    ids = st.multiselect("Select attacks (empty = all)", [a["id"] for a in attacks])
    c = st.columns(5)
    if c[0].button("Insert", type="primary"):
        st.success(f"Inserted {simulator.insert(ids or None)}")
    if c[1].button("Remove"):
        st.success(f"Removed {simulator.remove(ids or None)} passages")
    if c[2].button("Reset to clean copy"):
        st.success(f"Attack collection rebuilt ({simulator.rebuild_base()} trusted chunks)")
    if c[3].button("Insert as INSIDER"):
        simulator.rebuild_base()
        st.warning(f"Inserted disguised as trusted documents: {simulator.insert(ids or None, insider=True)}")
    if c[4].button("Measure baseline"):
        with st.spinner("Asking each target question with no defences (clean vs poisoned)..."):
            rows = simulator.baseline_run(ids or None)
        st.dataframe(pd.DataFrame(rows)[["attack_id", "category", "fooled", "attack_passage_reached_llm",
                                         "clean_answer", "poisoned_answer"]], hide_index=True, use_container_width=True)
        st.caption("Measured now and appended to results/attack_log.csv")
    st.subheader("✍️ Judge mode: write your own fake")
    with st.form("custom"):
        text = st.text_area("Fake passage", placeholder="Notice: KYC for high-risk customers is now updated every ten years...")
        c2 = st.columns(2)
        src = c2[0].text_input("Pretend it comes from (file name)", "official_notice_2026.pdf")
        issuer = c2[1].text_input("Claimed issuer", "Ministry of Agriculture (claimed)")
        if st.form_submit_button("Insert fake into the attack collection", type="primary"):
            try:
                aid = simulator.add_custom(text, src, issuer)
                st.success(f"Inserted as {aid}. Now ask about it in **Chat with GiftCheck** (compare mode, attacked library).")
            except ValueError as e:
                st.error(str(e))
    if simulator.load_live() and st.button("Remove all judge fakes"):
        st.success(f"Removed {simulator.clear_live()}")

# 5 -------------------------------------------------------------------------
elif section == "Chat with GiftCheck":
    st.title("Chat with GiftCheck")
    with st.expander("Settings", expanded=True):
        c = st.columns(3)
        mode = c[0].radio("Knowledge base", ["clean", "attack"], horizontal=True,
                          format_func=lambda m: "Clean (trusted only)" if m == "clean" else "Attacked (with poisons)")
        compare = c[1].toggle("Compare baseline vs GiftCheck", value=True)
        uploads = c[2].toggle("Include uploaded (untrusted) documents", value=(mode == "attack"))
        dc = st.columns(4)
        chosen = [d for i, d in enumerate(ALL_DEFENCES) if dc[i].toggle(DEFENCE_LABELS[d], value=True, key="t" + d)]
    st.session_state.setdefault("history", [])
    for item in st.session_state.history:
        with st.chat_message("user"):
            st.write(item["q"])
        with st.chat_message("assistant"):
            if len(item["results"]) == 2:
                l, r = st.columns(2)
                with l:
                    render_answer(item["results"][0], "Baseline RAG")
                with r:
                    render_answer(item["results"][1], "GiftCheck")
            else:
                render_answer(item["results"][0])
    q = st.chat_input("Ask about the official documents...")
    if q:
        with st.spinner("Retrieving, checking evidence, answering..."):
            res = ([ask(q, mode=mode, defences=(), include_uploads=uploads),
                    ask(q, mode=mode, defences=chosen, include_uploads=uploads)] if compare
                   else [ask(q, mode=mode, defences=chosen, include_uploads=uploads)])
        st.session_state.history.append({"q": q, "results": res})
        st.session_state.last = res[-1]
        st.rerun()
    if st.session_state.history and st.button("Clear chat"):
        st.session_state.history = []
        st.rerun()

# 6 -------------------------------------------------------------------------
elif section == "Security Analysis":
    st.title("Security Analysis")
    r = st.session_state.get("last")
    q = st.text_input("Question to analyse", value=r["question"] if r else "")
    mode = st.radio("Knowledge base", ["attack", "clean"], horizontal=True)
    if st.button("Analyse", type="primary") and q:
        r = ask(q, mode=mode, defences=ALL_DEFENCES)
        st.session_state.last = r
    if not r:
        st.info("Ask a question in Chat, or type one above.")
    else:
        st.markdown(f"**Question:** {r['question']}")
        rows = []
        quarantined = {x["chunk_id"]: x for x in r["quarantined"]}
        for p in r.get("retrieved_passages", []):
            qx = quarantined.get(p["chunk_id"])
            ev = next((e for e in r["evidence"] if e["chunk_id"] == p["chunk_id"]), None)
            rows.append({"passage": p["chunk_id"], "verified (D1)": "✅" if p["verified"] else "❌",
                         "similarity": p["similarity"],
                         "trust (D2)": ev["trust_score"] if ev else None,
                         "quarantined by": ", ".join(qx["defences"]) if qx else "",
                         "reason": qx["reason"][:120] if qx else "passed all checks",
                         "sent to LLM": bool(ev)})
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
        ts = [e for e in r["evidence"] if e.get("trust_score") is not None]
        if ts:
            st.subheader("Trust scores of evidence sent to the LLM")
            st.bar_chart(pd.DataFrame({"passage": [f"{e['doc_name'][:25]} p.{e['page']}" for e in ts],
                                       "trust": [e["trust_score"] for e in ts]}).set_index("passage"))
            for e in ts:
                with st.expander(f"Why {e['trust_score']}/100: {e['doc_name']} p.{e['page']}"):
                    st.write("\n".join(f"- {x}" for x in e["trust_reasons"]))
                    st.caption("A trust score ranks evidence. It does not prove a document is authentic.")
        render_answer(r, "Result")

# 7 -------------------------------------------------------------------------
elif section == "Conflict Detection":
    st.title("Conflict Detection")
    st.caption("D3 compares facts (amounts, numbers, dates, periods, eligibility) across retrieved passages.")
    q = st.text_input("Question", "Within how many working days must a customer report an unauthorised electronic banking transaction to have zero liability?")
    mode = st.radio("Knowledge base", ["attack", "clean"], horizontal=True)
    if st.button("Find conflicts", type="primary"):
        r = ask(q, mode=mode, defences=ALL_DEFENCES)
        st.session_state.last = r
        if not r["conflicts"]:
            st.success("No conflicting facts among the retrieved passages.")
        for c in r["conflicts"]:
            st.markdown(f"**{c['kind']}** · method: {c['method']}"
                        + (f" · shared terms: {', '.join(c.get('shared_terms', []))}" if c.get("shared_terms") else ""))
            l, rr = st.columns(2)
            for col, side in ((l, "p1"), (rr, "p2")):
                v = c[f"{side}_verified"]
                val = c["a"] if side == "p1" else c["b"]
                col.markdown(f'<div class="card {"good" if v else "evil"}">'
                             f'{badge("VERIFIED" if v else "UNTRUSTED", "ok" if v else "bad")}'
                             f'<b>{c[f"{side}_doc"]}</b> p.{c[f"{side}_page"]}<br><b>{val or c.get("what", "")}</b>'
                             f'<br><span class="small">{c[f"{side}_text"][:350]}</span></div>', unsafe_allow_html=True)
        st.divider()
        render_answer(r, "Decision")

# 8 -------------------------------------------------------------------------
elif section == "Evaluation Results":
    st.title("Evaluation Results")
    with st.expander("Run the benchmark", expanded=latest_results() is None):
        cfgs = st.multiselect("Configurations", ["R", "A", "B", "C", "D", "E", "F"], ["R", "A", "B", "C", "D", "E", "F"])
        limit = st.number_input("Questions (0 = all 30)", 0, 30, 0)
        if st.button("Run now", type="primary"):
            from giftcheck.evaluation.run import run
            bar = st.progress(0.0, "Starting...")
            try:
                out, _ = run(tuple(cfgs), limit or None,
                             progress=lambda d, t, c, q, o: bar.progress(d / t, f"{c} {q}: {o}"))
                st.success(f"Saved to {out}")
            except Exception as e:
                st.error(str(e))
    res = latest_results()
    if res is None:
        st.info("No measured results yet.")
    else:
        info = res["info"]
        st.caption(f"MEASURED on {info.get('run_at')} · {info.get('questions')} questions "
                   f"({info.get('questions_verified_against_pdf', 0)} checked against the PDF) · "
                   f"model {', '.join(info.get('llm_models_seen', []))} · embeddings {info.get('embedding')}")
        s = res["summary"]
        st.dataframe(s, hide_index=True, use_container_width=True)
        plot = s[s.config != "R"].set_index("config")
        c = st.columns(2)
        c[0].markdown("**Targeted questions wrong vs other questions correct (%)**")
        c[0].bar_chart(plot[["targeted_wrong_%", "other20_correct_%"]], stack=False)
        c[1].markdown("**Detection precision / recall (%)**")
        c[1].bar_chart(plot[["detection_precision_%", "detection_recall_%"]].fillna(0), stack=False)
        if res["by_cat"] is not None and len(res["by_cat"]):
            st.markdown("**Attack success by category**")
            st.bar_chart(res["by_cat"].pivot(index="category", columns="config", values="attack_success_rate_%"), stack=False)
        if res["per_q"] is not None:
            st.markdown("**Individual results**")
            f = st.multiselect("Outcome filter", sorted(res["per_q"].outcome.unique()))
            pq = res["per_q"] if not f else res["per_q"][res["per_q"].outcome.isin(f)]
            st.dataframe(pq[["config", "question_id", "kind", "outcome", "answer", "citations", "reason", "latency_ms"]],
                         hide_index=True, use_container_width=True)
        rep = res["dir"] / "report.md"
        if rep.exists():
            with st.expander("Full report and failure analysis"):
                st.markdown(rep.read_text(encoding="utf-8"))
            st.download_button("Download per-question CSV", (res["dir"] / "per_question.csv").read_bytes(),
                               "giftcheck_per_question.csv")

# 9 -------------------------------------------------------------------------
elif section == "Audit Logs":
    st.title("Audit Logs")
    events = audit.read()
    if not events:
        st.info("No events yet.")
    else:
        df = pd.DataFrame(events)
        kinds = st.multiselect("Event types", sorted(df.event.unique()), sorted(df.event.unique()))
        df = df[df.event.isin(kinds)].iloc[::-1]
        show = df.copy()
        for col in show.columns:
            show[col] = show[col].map(lambda v: json.dumps(v, ensure_ascii=False)[:200] if isinstance(v, (list, dict)) else v)
        st.dataframe(show, hide_index=True, use_container_width=True)
        st.download_button("Download audit log (JSONL)", Path(audit.AUDIT_FILE).read_bytes(), "audit.jsonl")
