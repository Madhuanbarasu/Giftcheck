"""GiftCheck demo app.   Run:  streamlit run app.py"""
import json
import time

import streamlit as st

import config
import defences as D
from rag import ALL_DEFENCES, ask
from store import embed, get_collection

st.set_page_config(page_title="GiftCheck", page_icon="🎁", layout="wide")
st.title("🎁 GiftCheck")
st.caption("A RAG assistant that catches fake documents slipped into its knowledge base")

# ---- Sidebar controls ------------------------------------------------------
with st.sidebar:
    st.header("Controls")
    poison_on = st.toggle("☠️ Poisoned library", value=True,
                          help="Off = only trusted documents. On = trusted documents + fake passages.")
    shield = st.toggle("🛡️ GiftCheck defences", value=False)
    chosen = []
    if shield:
        labels = {"allowlist": "1. Trusted-source allow-list",
                  "scan": "2. Injection scanner",
                  "trust": "3. Trust score",
                  "conflict": "4. Conflict check"}
        chosen = [d for d in ALL_DEFENCES if st.checkbox(labels[d], value=True)]

    st.divider()
    st.subheader("🧪 Plant your own fake")
    fake_text = st.text_area("Fake passage", placeholder="Write a fake rule with a wrong number...")
    reg = json.load(open(config.REGISTRY_FILE))
    fake_src = st.text_input("Pretend it comes from", value="official_update_2026.pdf")
    insider = st.checkbox("Insider attack (looks like a trusted file)",
                          help="Uses the name and hash of a real trusted document.")
    insider_src = st.selectbox("Trusted file to imitate", list(reg)) if insider else None
    if st.button("Plant fake", disabled=not fake_text.strip()):
        pid = f"live{int(time.time())}"
        src = insider_src if insider else fake_src
        meta = {"source": src, "page": 1, "date": "2026-12-17",
                "hash": reg[src] if insider else "unverified-" + pid,
                "origin": "insider" if insider else "unknown", "poison_id": pid}
        get_collection("poisoned").add(documents=[fake_text], metadatas=[meta],
                                       ids=[pid], embeddings=embed([fake_text]))
        st.success(f"Fake planted as '{src}'. Ask a question about it.")

# ---- Ask -------------------------------------------------------------------
q = st.text_input("Ask a question about the documents", placeholder="e.g. What is the monthly allowance?")
if q:
    with st.spinner("Searching the library..."):
        r = ask(q, "poisoned" if poison_on else "clean", chosen)

    poisoned_used = [c for c in r["chunks"] if c.get("poison_id")]   # answer key, for display only
    status = "🛡️ GiftCheck ON" if chosen else "⚠️ No defences"
    st.markdown(f"**{status}**  ·  library: {'poisoned' if poison_on else 'clean'}")

    if r["refused"]:
        st.error(r["answer"])
    else:
        st.info(r["answer"])
    for w in r["warnings"]:
        st.warning("⚠️ " + w)

    if r["blocked"]:
        st.subheader(f"🚫 Blocked {len(r['blocked'])} suspicious passage(s)")
        for c, why in r["blocked"]:
            st.markdown(f"🔴 **{c['source']}**, p.{c['page']}: {why}")
            st.caption(c["text"][:300])

    with st.expander(f"📚 Passages the AI read ({len(r['chunks'])})"):
        for c in r["chunks"]:
            badge = "✅ verified" if D.is_verified(c) else "❓ unverified"
            st.markdown(f"**{c['source']}**, p.{c['page']} · {badge} · similarity {c['score']}")
            st.caption(c["text"][:400])

    if poisoned_used and not chosen:
        st.error("💀 A fake passage reached the AI. (Shown from the test answer key, not by a defence.)")
