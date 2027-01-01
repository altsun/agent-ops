"""V14 typed dual timestamp projection; existing original rule gate remains."""
import copy
import bridge as b
from check import need,hex64,sha
import diagnostic_precheck_v14 as pre
import ruleset_diagnostic as diag
from ruleset_semantic import Capture,CachedReader,public

ALLOWED_REPRESENTATION_REASONS=frozenset({
 "ruleset-updated-at-equivalent-instant","ruleset-created-at-equivalent-instant",
})

def receipt(raw,projected,s,o):
    # Independent raw owner binding from explicitly typed new envelope.
    owner=s["owner_public_raw"]
    need(pre.canonical(owner)==pre.canonical(pre.OWNER_PUBLIC)
         and pre.digest(owner)==s["ruleset_public_sha256"]
         and pre.digest(s["owner_history"])==s["owner_history_sha256"]
         and pre.canonical(s["owner_history"])==pre.canonical(pre.OWNER_HISTORY)
         and hex64(o["evidence_sha256"]) and b.digest(o)==s["operator_sha256"],
         "dual-owner-evidence")
    raw_job=public(raw); projected_public=public(projected)
    owner_raw=pre.digest(owner);job_raw=pre.digest(raw_job);projected_raw=pre.digest(projected_public)
    owner_semantic=pre.digest(pre.semantic_public(owner));job_semantic=pre.digest(pre.semantic_public(raw_job))
    need(projected_raw==owner_raw==s["ruleset_public_sha256"]
         and pre.canonical(projected_public)==pre.canonical(owner)
         and owner_semantic==job_semantic==s["ruleset_semantic_public_sha256"],
         "dual-public-digest")
    per_field={}
    for field in pre.FIELDS:
        observed=raw[field];expected=owner[field]
        need(pre.instant(observed)==pre.instant(expected),"dual-instant")
        per_field[field]={"comparison":"raw-exact" if observed==expected else "equivalent-instant",
                          "owner_raw_sha256":sha(expected.encode("ascii")),
                          "job_raw_sha256":sha(observed.encode("ascii"))}
    return {"kind":"owner-job-dual-timestamp-binding-v14",
            "owner_raw_public_sha256":owner_raw,"job_raw_public_sha256":job_raw,
            "projected_raw_public_sha256":projected_raw,
            "owner_semantic_public_sha256":owner_semantic,"job_semantic_public_sha256":job_semantic,
            "timestamps":per_field,"operator_sha256":s["operator_sha256"],
            "operator_evidence_sha256":o["evidence_sha256"],
            "owner_attested_history_sha256":s["owner_history_sha256"],"history_observed_by_job":False}

def read_rules(reader,s,o):
    capture=Capture(reader)
    try:
        result=diag.read_rules(capture,s)
        raw=capture.observed["ruleset"]
        # Raw exact route still verifies typed dual owner and job semantic
        # digest, and returns the same bounded success-only receipt.
        return result,receipt(raw,raw,s,o)
    except diag.RulesetFieldDiagnostic as error:
        if error.code not in ALLOWED_REPRESENTATION_REASONS:
            raise
        need(set(capture.observed)=={"rules","ruleset"},"dual-capture-shape")
        raw=capture.observed["ruleset"]
        need(type(raw) is dict and type(s["owner_public_raw"]) is dict,"dual-raw-shape")
        owner=s["owner_public_raw"]
        # The first original failure may be updated_at, with created_at
        # still untested. Check BOTH strictly before any projection.
        for field in pre.FIELDS:
            expected=owner[field]; observed=raw.get(field)
            try:
                equal=pre.instant(observed)==pre.instant(expected)
            except (ValueError,OverflowError,TypeError):
                raise diag.RulesetFieldDiagnostic("ruleset-"+field.replace("_","-")+"-invalid") from None
            if not equal:
                raise diag.RulesetFieldDiagnostic("ruleset-"+field.replace("_","-")+"-different-instant")
        projected=copy.deepcopy(raw)
        for field in pre.FIELDS:
            projected[field]=owner[field]
        need(set(projected)==set(raw)
             and all(type(projected[k]) is type(raw[k]) and projected[k]==raw[k]
                     for k in raw if k not in pre.FIELDS),"dual-projection-scope")
        # Full original gate: active rules, raw name/status/conditions/types,
        # raw owner public digest and bypass. No new reader connection.
        replay=CachedReader(capture.observed["rules"],projected)
        result=diag.read_rules(replay,s)
        need(replay.index==2,"dual-replay-count")
        return result,receipt(raw,projected,s,o)
