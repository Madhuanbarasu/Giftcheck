"""Approved source registry.

Two different things are kept apart on purpose:

* Provenance (data/trusted/sources.json) is written by a person: where the file
  was downloaded from, who issued it, who checked it and how. Trust comes from this.
* The SHA-256 fingerprint only tells us whether the bytes changed since they were
  verified. It does not prove that a document is authentic.
"""
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from giftcheck import config
from giftcheck.models import DocumentRecord

REQUIRED_PROVENANCE = ["doc_id", "doc_name", "source_url", "issuing_authority",
                       "verified_by", "verification_method"]


def now():
    return datetime.now().isoformat(timespec="seconds")


def sha256_file(path, block=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for part in iter(lambda: f.read(block), b""):
            h.update(part)
    return h.hexdigest()


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", Path(name).stem.lower()).strip("-")
    return s or "doc"


# ---- provenance manifest -------------------------------------------------
def load_sources(path=None):
    """Returns (entries_by_file_name, problems_by_file_name)."""
    path = Path(path or config.SOURCES_FILE)
    if not path.exists():
        return {}, {}
    data = json.loads(path.read_text(encoding="utf-8"))
    entries, problems = {}, {}
    for e in data:
        name = e.get("file_name", "").strip()
        if not name:
            continue
        missing = [k for k in REQUIRED_PROVENANCE if not str(e.get(k, "")).strip()]
        url = str(e.get("source_url", ""))
        if url and (not url.startswith("https://") or len(url) < 12):
            missing.append("source_url must start with https://")
        if e.get("sha256") and not re.fullmatch(r"[0-9a-f]{64}", e["sha256"]):
            missing.append("sha256 must be 64 lowercase hex characters")
        entries[name] = e
        if missing:
            problems[name] = missing
    return entries, problems


# ---- registry ------------------------------------------------------------
@dataclass
class FileCheck:
    status: str            # match | modified | duplicate | unknown
    record: DocumentRecord = None
    sha256: str = ""
    message: str = ""


class Registry:
    def __init__(self, path=None):
        self.path = Path(path or config.REGISTRY_FILE)
        self.docs = {}
        if self.path.exists():
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            for doc_id, d in raw.get("documents", {}).items():
                self.docs[doc_id] = DocumentRecord(**d)

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"updated_at": now(),
                   "documents": {k: v.to_dict() for k, v in sorted(self.docs.items())}}
        self.path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    # lookups
    def get(self, doc_id):
        return self.docs.get(doc_id)

    def by_hash(self, sha, collection=None):
        return [d for d in self.docs.values()
                if d.sha256 == sha and (collection is None or d.collection == collection)]

    def trusted_by_file_name(self, file_name):
        for d in self.docs.values():
            if d.collection == config.TRUSTED and d.file_name == file_name:
                return d
        return None

    def verified(self):
        return [d for d in self.docs.values() if d.status == "verified"]

    def is_verified_fingerprint(self, doc_id, sha):
        """Used by Defence 1 later: provenance-verified doc AND unchanged bytes."""
        d = self.docs.get(doc_id)
        return bool(d and d.status == "verified" and d.sha256 == sha)

    def put(self, record):
        record.last_checked_at = now()
        if not record.registered_at:
            record.registered_at = record.last_checked_at
        self.docs[record.doc_id] = record

    def remove(self, doc_id):
        return self.docs.pop(doc_id, None)

    def check_file(self, path, file_name=None):
        """Compare a file on disk with what is registered. Never trusts the name alone."""
        path = Path(path)
        name = file_name or path.name
        sha = sha256_file(path)
        same_hash = self.by_hash(sha)
        trusted_same_name = self.trusted_by_file_name(name)
        if same_hash:
            rec = same_hash[0]
            if rec.collection == config.TRUSTED and rec.file_name == name:
                if rec.status == "verified":
                    return FileCheck("match", rec, sha, "Identical to the verified registered version")
                return FileCheck("match", rec, sha, f"Identical to a registered file (status: {rec.status})")
            return FileCheck("duplicate", rec, sha,
                             f"Byte-identical to already registered '{rec.file_name}'")
        if trusted_same_name:
            return FileCheck("modified", trusted_same_name, sha,
                             "Same name as a registered trusted file, but the content is different")
        return FileCheck("unknown", None, sha, "Not in the registry")
