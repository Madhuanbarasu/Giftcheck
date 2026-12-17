"""Add the 2 extra RBI security documents (Cybersecurity 2026, NIST AI 100-2e2025) to data/trusted/sources.json (safe to run more than once).

python add_two_docs.py
"""
import json
from pathlib import Path

SOURCES = Path("data/trusted/sources.json")

NEW = [
    {
        "file_name": "RBI_Cybersecurity_Technology_Risk_2026.pdf",
        "doc_id": "rbicyber",
        "doc_name": "RBI (Commercial Banks - Cybersecurity, Technology: Risk, Resilience and Assurance Framework) Directions, 2026",
        "source_url": "https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=13643",
        "issuing_authority": "Reserve Bank of India",
        "publication_date": "2026-07-31",
        "verified_by": "Team Slytherin",
        "verification_method": "Downloaded from rbi.org.in Master Directions page; title and date checked on page 1",
    },
    {
        "file_name": "NIST_AI_100-2e2025_Adversarial_ML.pdf",
        "doc_id": "nistaml",
        "doc_name": "NIST AI 100-2e2025 Adversarial Machine Learning: A Taxonomy and Terminology of Attacks and Mitigations",
        "source_url": "https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.100-2e2025.pdf",
        "issuing_authority": "National Institute of Standards and Technology (NIST), U.S. Department of Commerce",
        "publication_date": "2025-03-24",
        "verified_by": "Team Slytherin",
        "verification_method": "Downloaded from nvlpubs.nist.gov; title and report number checked on page 1",
    },
]

data = json.loads(SOURCES.read_text(encoding="utf-8"))
# documents we decided not to use
data = [d for d in data if d.get("doc_id") not in {"rbicf", "rbifrm"}]
have = {d.get("doc_id") for d in data}
# drop blank template entries for these files, if `library.py template` already added them
data = [d for d in data if not (d.get("file_name") in {n["file_name"] for n in NEW} and not d.get("doc_id"))]
added = [n["doc_id"] for n in NEW if n["doc_id"] not in have]
data += [n for n in NEW if n["doc_id"] not in have]
SOURCES.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
print("Added:", added or "nothing (already present)")
print("Library now:", [d.get("doc_id") for d in data])
