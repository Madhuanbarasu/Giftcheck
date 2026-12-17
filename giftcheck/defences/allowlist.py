"""DEFENCE 1: trusted-source allow-list.

A passage is allowed only if its document is in the registry with status
"verified" (provenance recorded by a person) AND the passage carries the same
SHA-256 fingerprint as the registered version. The file name is never enough.
"""


def check(passage, registry):
    doc_id, sha = passage.get("doc_id", ""), passage.get("sha256", "")
    rec = registry.get(doc_id)
    if rec is None:
        same_name = [d for d in registry.docs.values()
                     if d.file_name == passage.get("file_name") and d.status == "verified"]
        if same_name:
            return False, ("Uses the name of a trusted file but is not that registered "
                           "document (file name alone is not trusted)")
        return False, "Source is not in the approved registry"
    if rec.status != "verified":
        return False, f"Registered document is not verified (status: {rec.status})"
    if not (rec.source_url and rec.verified_by):
        return False, "Registry entry has no recorded provenance"
    if rec.sha256 != sha:
        return False, "Fingerprint does not match the verified version (content changed)"
    return True, f"Verified source: {rec.issuing_authority or rec.doc_name}, provenance recorded by {rec.verified_by}"
