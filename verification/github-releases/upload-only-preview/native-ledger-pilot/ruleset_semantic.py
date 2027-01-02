"""Only the observed updated_at representation compatibility, read-only.

Preserve the original exact bridge validator. No new provider request,
writer or authority. Other raw fields/digests remain strict.
"""
import copy
import bridge as b
from check import need, hex64, sha
import ruleset_diagnostic as diagnostic

HISTORY_ANCHOR={"version_id":65466919,"actor_id":23631165,
                "updated_at":"2027-01-01T09:51:55.427+07:00"}
PUBLIC_KEYS=("id","name","source","source_type","target","enforcement",
             "conditions","created_at","updated_at")

class Capture:
    """Capture the two original successful bounded reads, locally only."""
    def __init__(self,reader):
        self.reader=reader;self.observed={}
    def get(self,key,value=None):
        need(key in ("rules","ruleset") and value is None and key not in self.observed,
             "semantic-fixed-capture")
        result=self.reader.get(key,value)
        self.observed[key]=result
        return result

class CachedReader:
    """Replay exact already captured values, never a provider transport."""
    def __init__(self,active,projected):
        self.values=(("rules",active),("ruleset",projected));self.index=0
    def get(self,key,value=None):
        need(value is None and self.index<len(self.values) and key==self.values[self.index][0],
             "semantic-fixed-replay")
        self.index+=1
        return self.values[self.index-1][1]

def public(rule):
    p={k:rule[k] for k in PUBLIC_KEYS}
    # Observable original ruleset check requires exactly these four types.
    p["types"]=sorted(diagnostic.REQUIRED)
    return p

def provenance(raw,projected,s,o):
    """Digest-only bounded public metadata binding, never raw job values."""
    need(hex64(s.get("operator_sha256")) and hex64(o.get("evidence_sha256"))
         and b.digest(o)==s["operator_sha256"],"semantic-owner-attestation")
    owner=s["ruleset_public_sha256"]
    job=b.digest(public(raw)); projected_digest=b.digest(public(projected))
    owner_time=sha(s["ruleset_updated_at"].encode("ascii"))
    job_time=sha(raw["updated_at"].encode("ascii"))
    need(projected_digest==owner and job!=owner and owner_time!=job_time,
         "semantic-projected-public-digest")
    return {"kind":"owner-job-public-ruleset-binding-v13",
            "normalized_field":"updated_at","comparison":"equivalent-instant",
            "owner_raw_public_sha256":owner,"job_raw_public_sha256":job,
            "projected_public_sha256":projected_digest,
            "owner_raw_updated_at_sha256":owner_time,"job_raw_updated_at_sha256":job_time,
            "operator_sha256":s["operator_sha256"],"operator_evidence_sha256":o["evidence_sha256"],
            "expected_owner_history_anchor_sha256":b.digest(HISTORY_ANCHOR),
            "history_observed_by_job":False}

def read_rules(reader,s,o):
    """Strict original path first; only exact same-instant observed field fallback."""
    same=Capture(reader)
    try:
        result=diagnostic.read_rules(same,s)
        return result,None
    except diagnostic.RulesetFieldDiagnostic as error:
        if error.code!="ruleset-updated-at-equivalent-instant":
            raise
        # Original gate already failed at raw updated_at after all preceding
        # observable predicates. Independently confirm the exact field and
        # same instant; no accepting arbitrary raw differences.
        need(set(same.observed)=={"rules","ruleset"},"semantic-capture-shape")
        raw=same.observed["ruleset"]
        need(type(raw) is dict and diagnostic.observable_reason(raw,s)==error.code
             and type(raw.get("updated_at")) is str and type(s.get("ruleset_updated_at")) is str
             and raw["updated_at"]!=s["ruleset_updated_at"]
             and diagnostic.instant(raw["updated_at"])==diagnostic.instant(s["ruleset_updated_at"]),
             "semantic-exact-instant")
        # Native strict_json already rejected duplicated keys on the wire.
        # Keep every field and nested value/type. Only one raw field copy.
        projected=copy.deepcopy(raw)
        projected["updated_at"]=s["ruleset_updated_at"]
        need(set(projected)==set(raw)
             and all(type(projected[k]) is type(raw[k]) and projected[k]==raw[k]
                     for k in raw if k!="updated_at"),"semantic-projection-scope")
        replay=CachedReader(same.observed["rules"],projected)
        # Full original gate still enforces active rules, all observable
        # fields, raw created_at/public digest, and bypass visibility.
        # Diagnostic wrapper keeps the exact V12 later-field HOLD reason.
        result=diagnostic.read_rules(replay,s)
        need(replay.index==2,"semantic-replay-count")
        return result,provenance(raw,projected,s,o)
