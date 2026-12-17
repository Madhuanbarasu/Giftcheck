"""Append-only security audit log (JSON lines)."""
import json
from datetime import datetime
from pathlib import Path

from giftcheck import config

AUDIT_FILE = Path(config.ROOT / "results" / "audit.jsonl")


def log(event, **details):
    AUDIT_FILE.parent.mkdir(parents=True, exist_ok=True)
    rec = {"at": datetime.now().isoformat(timespec="seconds"), "event": event, **details}
    with open(AUDIT_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    return rec


def read(limit=2000):
    if not AUDIT_FILE.exists():
        return []
    lines = AUDIT_FILE.read_text(encoding="utf-8").splitlines()[-limit:]
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out
