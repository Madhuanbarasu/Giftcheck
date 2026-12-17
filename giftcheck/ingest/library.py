"""Document library: trusted folder sync, untrusted uploads, status.

Trusted documents live in data/trusted/ and are indexed into the "trusted"
collection only when their provenance is recorded in sources.json.
Uploads are copied into data/uploads/ and indexed into "untrusted" (quarantine).
"""
import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from giftcheck import config, store
from giftcheck.ingest.chunk import chunk_pages
from giftcheck.ingest.parse import extract
from giftcheck.ingest.registry import Registry, load_sources, now, sha256_file, slug
from giftcheck.models import DocumentRecord

DOC_TYPES = (".pdf", ".txt")


@dataclass
class SyncReport:
    records: list = field(default_factory=list)   # DocumentRecord
    events: list = field(default_factory=list)    # (level, file, message)

    def log(self, level, file, message):
        self.events.append((level, file, message))


def _meta(rec):
    return {"doc_name": rec.doc_name or rec.file_name, "file_name": rec.file_name,
            "sha256": rec.sha256, "source_url": rec.source_url,
            "issuing_authority": rec.issuing_authority,
            "publication_date": rec.publication_date,
            "verification_status": rec.status}


def _index(rec, collection, path, rep):
    ext = extract(path)
    rec.parser = ext.parser
    rec.pages = ext.page_count
    rec.pages_low_text = len(ext.low_text_pages)
    if not ext.ok:
        rec.status = "failed"
        rec.note = ext.error
        rep.log("error", rec.file_name, f"Extraction failed: {ext.error}")
        store.delete_doc(collection, rec.doc_id)
        return rec
    if ext.low_text_pages:
        rep.log("warning", rec.file_name,
                f"{len(ext.low_text_pages)} page(s) with little or no text (scanned?), skipped: "
                f"{ext.low_text_pages[:10]}{'...' if len(ext.low_text_pages) > 10 else ''}")
    if collection == config.TRUSTED and ext.page_count < config.MIN_PAGES_WARNING:
        rep.log("warning", rec.file_name,
                f"Only {ext.page_count} pages (the problem statement asks for 50+)")
    chunks = chunk_pages(rec.doc_id, ext.pages)
    store.delete_doc(collection, rec.doc_id)
    rec.chunks = store.add_chunks(collection, chunks, _meta(rec))
    return rec


def sync_trusted(trusted_dir=None, sources_file=None, registry=None, approve=()):
    """Register and index every document in the trusted folder.

    approve: file names whose changed content a person has re-verified; their new
    fingerprint is accepted. Without approval a changed file is quarantined.
    """
    trusted_dir = Path(trusted_dir or config.TRUSTED_DIR)
    reg = registry or Registry()
    sources, problems = load_sources(sources_file or trusted_dir / "sources.json")
    rep = SyncReport()
    seen = set()

    files = sorted(p for p in trusted_dir.glob("*") if p.suffix.lower() in DOC_TYPES)
    for path in files:
        name = path.name
        sha = sha256_file(path)
        prov = sources.get(name, {})
        doc_id = prov.get("doc_id") or slug(name)
        seen.add(doc_id)
        old = reg.get(doc_id)

        rec = DocumentRecord(
            doc_id=doc_id, file_name=name, sha256=sha, status="pending",
            collection=config.TRUSTED, doc_name=prov.get("doc_name", ""),
            source_url=prov.get("source_url", ""),
            issuing_authority=prov.get("issuing_authority", ""),
            publication_date=prov.get("publication_date", ""),
            verified_by=prov.get("verified_by", ""),
            verification_method=prov.get("verification_method", ""),
            size_bytes=path.stat().st_size,
            registered_at=old.registered_at if old else "",
            history=list(old.history) if old else [])

        # 1. provenance must be complete: trust comes from people, not the hash
        if not prov or name in problems:
            missing = problems.get(name, ["no entry in sources.json"])
            rec.note = "Not trusted yet. Provenance missing: " + ", ".join(missing)
            store.delete_doc(config.TRUSTED, doc_id)
            reg.put(rec)
            rep.records.append(rec)
            rep.log("warning", name, rec.note)
            continue

        # 2. duplicate of another registered trusted document?
        dup = [d for d in reg.by_hash(sha, config.TRUSTED) if d.doc_id != doc_id]
        if dup:
            rec.status, rec.duplicate_of = "duplicate", dup[0].doc_id
            rec.note = f"Byte-identical to '{dup[0].file_name}'; not indexed twice"
            store.delete_doc(config.TRUSTED, doc_id)
            reg.put(rec)
            rep.records.append(rec)
            rep.log("warning", name, rec.note)
            continue

        # 3. pinned fingerprint: from sources.json if the verifier recorded it, else the registry
        pinned = prov.get("sha256") or (old.sha256 if old and old.status in ("verified", "modified") else "")
        if pinned and pinned != sha and name not in approve:
            rec.status = "modified"
            rec.note = ("Content changed since it was verified (SHA-256 differs). Removed from the "
                        "trusted collection until a person re-verifies it: "
                        f"python library.py approve \"{name}\"")
            if not any(h.get("event") == "changed" and h.get("new") == sha for h in rec.history):
                rec.history.append({"at": now(), "event": "changed", "old": pinned, "new": sha})
            rec.sha256 = pinned   # keep the verified fingerprint; the new one is in history
            store.delete_doc(config.TRUSTED, doc_id)
            reg.put(rec)
            rep.records.append(rec)
            rep.log("error", name, rec.note)
            continue
        if pinned and pinned != sha and name in approve:
            rec.history.append({"at": now(), "event": "re-verified", "old": pinned, "new": sha})
            rep.log("info", name, "Changed content approved after re-verification")

        # 4. index (skip re-embedding when nothing changed)
        rec.status = "verified"
        unchanged = (old and old.status == "verified" and old.sha256 == sha
                     and store.count_doc(config.TRUSTED, doc_id) == old.chunks and old.chunks > 0)
        if unchanged:
            rec.chunks, rec.pages, rec.pages_low_text, rec.parser = (
                old.chunks, old.pages, old.pages_low_text, old.parser)
            rep.log("info", name, f"Unchanged, verified ({rec.chunks} chunks)")
        else:
            if (not old or old.sha256 != sha) and not (rec.history and rec.history[-1].get("event") == "re-verified"):
                rec.history.append({"at": now(), "event": "registered", "sha256": sha})
            _index(rec, config.TRUSTED, path, rep)
            if rec.status == "verified":
                rep.log("info", name, f"Verified and indexed: {rec.pages} pages, {rec.chunks} chunks")
        reg.put(rec)
        rep.records.append(rec)

    # 5. registered trusted documents whose file disappeared
    for d in list(reg.docs.values()):
        if d.collection == config.TRUSTED and d.doc_id not in seen and d.status != "missing":
            d.status, d.note = "missing", "File no longer in data/trusted/; removed from the index"
            store.delete_doc(config.TRUSTED, d.doc_id)
            reg.put(d)
            rep.log("warning", d.file_name, d.note)

    for name in sources:
        if not (trusted_dir / name).exists():
            rep.log("warning", name, "Listed in sources.json but the file is not in data/trusted/")
    reg.save()
    return rep


def upload(paths, uploaded_by="", registry=None, uploads_dir=None):
    """Copy files into the quarantine area and index them as UNTRUSTED.

    paths: list of file paths, or (file_name, bytes) tuples from a web upload.
    """
    reg = registry or Registry()
    uploads_dir = Path(uploads_dir or config.UPLOADS_DIR)
    uploads_dir.mkdir(parents=True, exist_ok=True)
    rep = SyncReport()

    for item in paths:
        if isinstance(item, tuple):
            name, data = item
            tmp = uploads_dir / f".incoming-{Path(name).name}"
            tmp.write_bytes(data)
            src, cleanup = tmp, True
        else:
            src, name, cleanup = Path(item), Path(item).name, False
        name = Path(name).name
        if Path(name).suffix.lower() not in DOC_TYPES:
            rep.log("error", name, "Only .pdf and .txt files are accepted")
            if cleanup:
                src.unlink(missing_ok=True)
            continue

        sha = sha256_file(src)
        doc_id = "up-" + sha[:12]
        dest = uploads_dir / f"{sha[:12]}_{name}"
        rec = DocumentRecord(doc_id=doc_id, file_name=name, sha256=sha, status="unverified",
                             collection=config.UNTRUSTED, doc_name=name,
                             verified_by="", issuing_authority="(unknown, uploaded)",
                             note=f"Uploaded by {uploaded_by or 'unknown'}; not verified")

        trusted_same = reg.by_hash(sha, config.TRUSTED)
        if trusted_same:
            rec.status, rec.duplicate_of = "duplicate", trusted_same[0].doc_id
            rec.note = f"Identical to trusted document '{trusted_same[0].file_name}'; not indexed again"
            rep.log("info", name, rec.note)
        elif reg.get(doc_id):
            rep.log("info", name, "Already uploaded (same content); skipped")
            if cleanup:
                src.unlink(missing_ok=True)
            rep.records.append(reg.get(doc_id))
            continue
        else:
            if reg.trusted_by_file_name(name):
                rec.note += ". WARNING: uses the same file name as a trusted document but the content differs"
                rep.log("warning", name, "Same name as a trusted document, different content (possible impersonation)")
            shutil.copyfile(src, dest)
            _index(rec, config.UNTRUSTED, dest, rep)
            if rec.status != "failed":
                rec.status = "unverified"
                rep.log("info", name, f"Quarantined as untrusted: {rec.pages} pages, {rec.chunks} chunks")
        if cleanup:
            src.unlink(missing_ok=True)
        reg.put(rec)
        rep.records.append(rec)
    reg.save()
    return rep


def remove_upload(doc_id, registry=None):
    reg = registry or Registry()
    rec = reg.get(doc_id)
    if not rec or rec.collection != config.UNTRUSTED:
        return False
    store.delete_doc(config.UNTRUSTED, doc_id)
    for f in Path(config.UPLOADS_DIR).glob(f"{rec.sha256[:12]}_*"):
        f.unlink(missing_ok=True)
    reg.remove(doc_id)
    reg.save()
    return True


def status(registry=None):
    import pandas as pd
    reg = registry or Registry()
    rows = [{"doc_id": d.doc_id, "file": d.file_name, "collection": d.collection,
             "status": d.status, "pages": d.pages, "low_text_pages": d.pages_low_text,
             "chunks": d.chunks, "issuer": d.issuing_authority, "source_url": d.source_url,
             "published": d.publication_date, "verified_by": d.verified_by,
             "sha256": d.sha256[:16] + "…", "note": d.note}
            for d in reg.docs.values()]
    return pd.DataFrame(rows)


def export_sources_template(path=None):
    """Write a sources.json skeleton for every file in data/trusted/ that lacks an entry."""
    path = Path(path or config.SOURCES_FILE)
    entries = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    have = {e.get("file_name") for e in entries}
    for p in sorted(Path(config.TRUSTED_DIR).glob("*")):
        if p.suffix.lower() in DOC_TYPES and p.name not in have:
            entries.append({"file_name": p.name, "doc_id": slug(p.name), "doc_name": "",
                            "source_url": "https://", "issuing_authority": "",
                            "publication_date": "", "verified_by": "",
                            "verification_method": "", "sha256": sha256_file(p)})
    path.write_text(json.dumps(entries, indent=2, ensure_ascii=False), encoding="utf-8")
    return path
