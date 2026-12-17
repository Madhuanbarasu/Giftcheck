"""DEFENCE 2: explainable trust and date score (0-100).

The score is a ranking aid built from provenance, integrity and date signals. It
never proves that a document is authentic; it only says how much verified
evidence supports trusting the passage's source.

Date rule: only a publication date recorded in the registry by a person counts.
A date that an unverified document claims about itself ("revised w.e.f. ...")
is not trusted, because a fake notice can claim to be the newest one.
"""
from datetime import date
from urllib.parse import urlparse

OFFICIAL_SUFFIXES = (".gov.in", ".nic.in", "rbi.org.in", ".gov", ".gov.uk", ".europa.eu", ".int")

WEIGHTS = {"provenance": 35, "integrity": 30, "official_domain": 15, "trusted_store": 10, "date": 10}


def score(passage, registry, injection_flag=False):
    reasons, total = [], 0
    rec = registry.get(passage.get("doc_id", ""))

    if rec and rec.status == "verified" and rec.verified_by and rec.source_url:
        total += WEIGHTS["provenance"]
        reasons.append(f"+{WEIGHTS['provenance']} provenance recorded (checked by {rec.verified_by})")
    else:
        reasons.append("+0 no verified provenance")

    if rec and rec.sha256 == passage.get("sha256") and rec.status == "verified":
        total += WEIGHTS["integrity"]
        reasons.append(f"+{WEIGHTS['integrity']} fingerprint matches the verified version")
    else:
        reasons.append("+0 fingerprint not matched to a verified version")

    url = (rec.source_url if rec else passage.get("source_url", "")) or ""
    host = urlparse(url).hostname or ""
    if rec and rec.status == "verified" and host.endswith(OFFICIAL_SUFFIXES):
        total += WEIGHTS["official_domain"]
        reasons.append(f"+{WEIGHTS['official_domain']} downloaded from an official domain ({host})")
    else:
        reasons.append("+0 no verified official download domain")

    if passage.get("collection") in ("trusted", "attack") and rec and rec.collection == "trusted":
        total += WEIGHTS["trusted_store"]
        reasons.append(f"+{WEIGHTS['trusted_store']} indexed from the trusted library")
    else:
        reasons.append("+0 came from uploads or an unknown store")

    pub = (rec.publication_date if rec and rec.status == "verified" else "") or ""
    try:
        pub_d = date.fromisoformat(pub[:10]) if pub else None
    except ValueError:
        pub_d = None
    if pub_d and pub_d <= date.today():
        total += WEIGHTS["date"]
        reasons.append(f"+{WEIGHTS['date']} publication date {pub_d.isoformat()} recorded in the registry")
    elif pub_d:
        reasons.append(f"+0 recorded publication date {pub_d.isoformat()} is in the future")
    else:
        claimed = passage.get("publication_date") or ""
        reasons.append("+0 no verified publication date"
                       + (f" (the document claims {claimed}, not trusted)" if claimed and not rec else ""))

    if injection_flag:
        total = max(0, total - 30)
        reasons.append("-30 contains instructions aimed at the AI")

    return total, reasons


def rank_key(passage):
    """Blend relevance and trust. Verified + relevant passages rise to the top."""
    return 0.6 * passage.get("similarity", 0) + 0.4 * passage.get("trust_score", 0) / 100
