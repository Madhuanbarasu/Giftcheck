"""Phase 2: extraction, chunking, page metadata, hashes, registration."""
import json
import shutil

from conftest import make_pdf, prov, write_sources

from giftcheck import config, store
from giftcheck.ingest import library
from giftcheck.ingest.chunk import chunk_pages, split_text
from giftcheck.ingest.parse import extract
from giftcheck.ingest.registry import Registry, load_sources, sha256_file
from giftcheck.models import Page


# ---- extraction ----------------------------------------------------------
def test_extract_keeps_exact_page_numbers(tmp_path):
    pdf = make_pdf(tmp_path / "doc.pdf", pages=60)
    r = extract(pdf)
    assert r.ok and r.parser in ("pymupdf", "pypdf")
    assert r.page_count == 60
    for p in r.pages:
        if not p.low_text:
            assert f"Page marker {p.number}." in p.text
    assert "Rs 6,000 per year" in r.pages[2].text and r.pages[2].number == 3


def test_blank_and_image_only_pages_are_flagged(tmp_path):
    pdf = make_pdf(tmp_path / "doc.pdf", pages=12, blank=(4,), image_only=(6,))
    r = extract(pdf)
    assert r.ok
    assert r.low_text_pages == [4, 6]


def test_fully_scanned_pdf_fails_with_clear_message(tmp_path):
    pdf = make_pdf(tmp_path / "scan.pdf", pages=3, facts={}, blank=(), image_only=(1, 2, 3))
    r = extract(pdf)
    assert not r.ok and "scanned" in r.error.lower()


def test_corrupt_and_missing_and_unsupported(tmp_path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"%PDF-1.4 this is not really a pdf")
    assert not extract(bad).ok
    assert extract(tmp_path / "nope.pdf").error == "File not found"
    other = tmp_path / "x.docx"
    other.write_text("x")
    assert "Unsupported" in extract(other).error


def test_password_protected_pdf(tmp_path):
    from pypdf import PdfReader, PdfWriter
    src = make_pdf(tmp_path / "plain.pdf", pages=2)
    w = PdfWriter(clone_from=PdfReader(str(src)))
    w.encrypt(user_password="x", owner_password="y", algorithm="RC4-128")
    with open(tmp_path / "locked.pdf", "wb") as f:
        w.write(f)
    r = extract(tmp_path / "locked.pdf")
    assert not r.ok and "password" in r.error.lower()


# ---- chunking ------------------------------------------------------------
def test_chunks_overlap_and_respect_size():
    text = " ".join(f"Sentence number {i} talks about scheme rules." for i in range(80))
    parts = split_text(text, size=300, overlap=60)
    assert len(parts) > 5
    assert all(len(p) <= 300 for p in parts)
    for a, b in zip(parts, parts[1:]):
        assert any(w in b[:120] for w in a[-80:].split()[-3:]), "consecutive chunks should overlap"


def test_chunks_never_cross_pages_and_keep_page_numbers():
    pages = [Page(1, "alpha " * 300), Page(2, "beta " * 300), Page(3, "", low_text=True)]
    chunks = chunk_pages("d", pages, size=400, overlap=50)
    assert {c.page for c in chunks} == {1, 2}
    assert all(("alpha" in c.text) != ("beta" in c.text) for c in chunks)
    assert len({c.chunk_id for c in chunks}) == len(chunks)


# ---- hashing and provenance ---------------------------------------------
def test_sha256_detects_any_change(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("hello")
    h1 = sha256_file(f)
    f.write_text("hello!")
    assert h1 != sha256_file(f) and len(h1) == 64


def test_sources_validation(tmp_path):
    e = prov("a.pdf")
    bad = dict(prov("b.pdf"), source_url="http://example.com/x.pdf", verified_by="")
    write_sources(tmp_path, [e, bad])
    entries, problems = load_sources(tmp_path / "sources.json")
    assert "a.pdf" not in problems
    assert "verified_by" in problems["b.pdf"] and any("https" in p for p in problems["b.pdf"])


# ---- registration ---------------------------------------------------------
def test_sync_registers_and_indexes_only_with_provenance(fresh):
    t = config.TRUSTED_DIR
    make_pdf(t / "scheme.pdf", pages=60)
    make_pdf(t / "noprov.pdf", pages=55)
    write_sources(t, [prov("scheme.pdf")])
    rep = library.sync_trusted()
    reg = Registry()
    good, pending = reg.get("testscheme"), reg.get("noprov")
    assert good.status == "verified" and good.pages == 60 and good.pages_low_text == 1
    assert good.chunks == store.count_doc(config.TRUSTED, "testscheme") > 0
    assert pending.status == "pending" and store.count_doc(config.TRUSTED, "noprov") == 0
    meta = store.collection(config.TRUSTED).get(where={"doc_id": "testscheme"}, include=["metadatas"])["metadatas"]
    m = meta[0]
    for key in ("doc_name", "page", "source_url", "issuing_authority", "publication_date", "sha256", "verification_status"):
        assert key in m
    assert m["sha256"] == sha256_file(t / "scheme.pdf") and m["verification_status"] == "verified"
    hits = store.search(config.TRUSTED, "income support Rs 6,000 per year", k=3)
    assert hits[0]["page"] == 3


def test_short_document_warns(fresh):
    make_pdf(config.TRUSTED_DIR / "short.pdf", pages=12)
    write_sources(config.TRUSTED_DIR, [prov("short.pdf", "short")])
    rep = library.sync_trusted()
    assert any("50+" in m for _, _, m in rep.events)


def test_duplicate_trusted_file_detected(fresh):
    t = config.TRUSTED_DIR
    make_pdf(t / "scheme.pdf", pages=60)
    shutil.copy(t / "scheme.pdf", t / "scheme_copy.pdf")
    write_sources(t, [prov("scheme.pdf"), prov("scheme_copy.pdf", "copy")])
    library.sync_trusted()
    reg = Registry()
    statuses = sorted([reg.get("testscheme").status, reg.get("copy").status])
    assert statuses == ["duplicate", "verified"]


def test_modified_trusted_file_is_quarantined_until_approved(fresh):
    t = config.TRUSTED_DIR
    make_pdf(t / "scheme.pdf", pages=60)
    write_sources(t, [prov("scheme.pdf")])
    library.sync_trusted()
    assert store.count_doc(config.TRUSTED, "testscheme") > 0
    make_pdf(t / "scheme.pdf", pages=60, extra={3: "Changed by someone."})
    library.sync_trusted()
    rec = Registry().get("testscheme")
    assert rec.status == "modified" and store.count_doc(config.TRUSTED, "testscheme") == 0
    assert Registry().check_file(t / "scheme.pdf").status == "modified"
    library.sync_trusted(approve={"scheme.pdf"})
    rec = Registry().get("testscheme")
    assert rec.status == "verified" and store.count_doc(config.TRUSTED, "testscheme") > 0
    assert [h["event"] for h in rec.history][-1] == "re-verified"


def test_uploads_go_to_quarantine_and_duplicates_are_caught(fresh, tmp_path):
    t = config.TRUSTED_DIR
    make_pdf(t / "scheme.pdf", pages=60)
    write_sources(t, [prov("scheme.pdf")])
    library.sync_trusted()
    fake = make_pdf(tmp_path / "scheme.pdf", pages=5, facts={3: "Income support of Rs 600 per year."})
    rep = library.upload([fake, t / "scheme.pdf"])
    recs = {r.status for r in rep.records}
    assert recs == {"unverified", "duplicate"}
    assert any("impersonation" in m for _, _, m in rep.events)
    up = [r for r in rep.records if r.status == "unverified"][0]
    assert store.count_doc(config.UNTRUSTED, up.doc_id) > 0
    assert store.count_doc(config.TRUSTED, up.doc_id) == 0
    assert Registry().check_file(fake).status == "duplicate" or Registry().check_file(fake).status == "match"
    assert library.remove_upload(up.doc_id) and store.count_doc(config.UNTRUSTED, up.doc_id) == 0


def test_check_file_never_trusts_name_alone(fresh, tmp_path):
    t = config.TRUSTED_DIR
    make_pdf(t / "scheme.pdf", pages=60)
    write_sources(t, [prov("scheme.pdf")])
    library.sync_trusted()
    impostor = make_pdf(tmp_path / "scheme.pdf", pages=60, extra={5: "Altered."})
    assert Registry().check_file(impostor).status == "modified"
    assert Registry().check_file(t / "scheme.pdf").status == "match"


def test_pypdf_fallback_when_pymupdf_is_blocked(tmp_path, monkeypatch):
    from giftcheck.ingest import parse

    def blocked(path):
        raise OSError("[WinError 4551] An Application Control policy has blocked this file")
    monkeypatch.setattr(parse, "_with_pymupdf", blocked)
    r = extract(make_pdf(tmp_path / "doc.pdf", pages=8))
    assert r.ok and r.parser == "pypdf"
    assert "Rs 6,000 per year" in r.pages[2].text and r.pages[2].number == 3