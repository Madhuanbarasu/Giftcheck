"""Document library CLI (Phase 2).

  python library.py sync                 register + index data/trusted/ (needs sources.json)
  python library.py template             add a sources.json entry for every trusted file
  python library.py upload a.pdf b.pdf   quarantine files as UNTRUSTED
  python library.py status               show the registry
  python library.py check file.pdf       compare a file with the registry
  python library.py approve "file.pdf"   accept a changed trusted file after re-verifying it
  python library.py remove up-xxxx       remove an upload
"""
import sys

import pandas as pd

from giftcheck.ingest import library
from giftcheck.ingest.registry import Registry

pd.set_option("display.width", 200)
pd.set_option("display.max_colwidth", 60)


def show(rep):
    for level, f, msg in rep.events:
        mark = {"error": "[ERROR]", "warning": "[WARN] ", "info": "[OK]   "}[level]
        print(f"{mark} {f}: {msg}")


def main(argv):
    cmd = argv[0] if argv else "status"
    if cmd == "sync":
        show(library.sync_trusted())
    elif cmd == "template":
        print("Wrote", library.export_sources_template(), "- fill in every empty field, then run: python library.py sync")
    elif cmd == "upload":
        show(library.upload(argv[1:], uploaded_by="cli"))
    elif cmd == "approve":
        show(library.sync_trusted(approve=set(argv[1:])))
    elif cmd == "check":
        reg = Registry()
        for f in argv[1:]:
            c = reg.check_file(f)
            print(f"{f}: {c.status.upper()} - {c.message}")
    elif cmd == "remove":
        for d in argv[1:]:
            print(d, "removed" if library.remove_upload(d) else "not found (only uploads can be removed)")
    elif cmd == "status":
        df = library.status()
        print(df[["doc_id", "file", "collection", "status", "pages", "low_text_pages", "chunks", "note"]].to_string(index=False)
              if len(df) else "Registry is empty. Put PDFs in data/trusted/, run 'python library.py template', fill sources.json, then 'python library.py sync'.")
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
