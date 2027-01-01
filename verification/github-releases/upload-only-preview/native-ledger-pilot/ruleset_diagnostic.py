"""Read-only ruleset error classification; original bridge gate is authoritative.

Do not emit observed values, IDs, timestamps, responses or exception text.
Do not normalize for admission. All classifications remain HOLD.
"""
from datetime import datetime
import re
import bridge as b

EXPECTED_NAME="Synthetic ledger CAS pilot 20261231-01"
EXPECTED_CREATED="2027-01-01T09:51:55.327+07:00"
REQUIRED={"deletion","non_fast_forward","required_linear_history","required_signatures"}
CODES=frozenset({
    "ruleset-shape","ruleset-id","ruleset-source","ruleset-source-type",
    "ruleset-target","ruleset-enforcement","ruleset-conditions",
    "ruleset-rules-shape","ruleset-rules-count","ruleset-rule-types",
    "ruleset-rule-parameters","ruleset-name-format",
    "ruleset-created-at-invalid","ruleset-updated-at-invalid",
    "ruleset-updated-at-equivalent-instant","ruleset-updated-at-different-instant",
    "ruleset-name-mismatch","ruleset-created-at-equivalent-instant",
    "ruleset-created-at-different-instant","ruleset-public-digest-mismatch",
    "ruleset-observable-unknown",
})

class RulesetFieldDiagnostic(Exception):
    def __init__(self,code):
        super().__init__("ruleset-subfield")
        self.code=code if type(code) is str and code in CODES else "ruleset-observable-unknown"

def instant(value):
    """Exact integer UTC second and nanosecond, diagnostic comparison only."""
    if not b.valid_provider_timestamp(value):
        raise ValueError("invalid timestamp")
    m=re.fullmatch(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]{1,9}))?(Z|[+-][0-9]{2}:[0-9]{2})",value)
    civil=datetime(*(int(z) for z in m.groups()[:6]))
    seconds=civil.toordinal()*86400+civil.hour*3600+civil.minute*60+civil.second
    zone=m.group(8)
    if zone!="Z":
        offset=(int(zone[1:3])*60+int(zone[4:6]))*60
        seconds=seconds-offset if zone[0]=="+" else seconds+offset
    return seconds,int((m.group(7) or "").ljust(9,"0"))

def timestamp_difference(field,observed,expected):
    # Raw inequality stays a failure even if exact represented instant is equal.
    same=instant(observed)==instant(expected)
    return "ruleset-"+field+("-equivalent-instant" if same else "-different-instant")

def observable_reason(rule,s):
    """Same original observable conjunction; report its first fixed subfield."""
    if type(rule) is not dict:
        return "ruleset-shape"
    for key,want,code in (
        ("id",s["rule_id"],"ruleset-id"),
        ("source",b.REPO,"ruleset-source"),
        ("source_type","Repository","ruleset-source-type"),
        ("target","branch","ruleset-target"),
        ("enforcement","active","ruleset-enforcement"),
        ("conditions",{"ref_name":{"include":[b.REF],"exclude":[]}},"ruleset-conditions"),
    ):
        if rule.get(key)!=want:
            return code
    rr=rule.get("rules")
    if type(rr) is not list or any(type(row) is not dict for row in rr):
        return "ruleset-rules-shape"
    if len(rr)!=4:
        return "ruleset-rules-count"
    if any(type(row.get("type")) is not str for row in rr) or {row.get("type") for row in rr}!=REQUIRED:
        return "ruleset-rule-types"
    if any(row.get("parameters") not in (None,{}) for row in rr):
        return "ruleset-rule-parameters"
    if type(rule.get("name")) is not str or not 0<len(rule["name"])<=80:
        return "ruleset-name-format"
    if not b.valid_provider_timestamp(rule.get("created_at")):
        return "ruleset-created-at-invalid"
    if not b.valid_provider_timestamp(rule.get("updated_at")):
        return "ruleset-updated-at-invalid"
    if rule["updated_at"]!=s["ruleset_updated_at"]:
        return timestamp_difference("updated-at",rule["updated_at"],s["ruleset_updated_at"])
    return None

def public_reason(rule,s):
    # Only called after original raw public digest failed. Never recompute
    # acceptance from these comparisons. Prior owner readback pins the
    # exact expected name and created-at representation.
    if observable_reason(rule,s) is not None:
        return "ruleset-observable-unknown"
    if rule["name"]!=EXPECTED_NAME:
        return "ruleset-name-mismatch"
    if rule["created_at"]!=EXPECTED_CREATED:
        return timestamp_difference("created-at",rule["created_at"],EXPECTED_CREATED)
    return "ruleset-public-digest-mismatch"

class Capture:
    def __init__(self,reader):
        self.reader=reader;self.seen=False;self.rule=None
    def get(self,key,value=None):
        result=self.reader.get(key,value)
        if key=="ruleset":
            self.seen=True;self.rule=result
        return result

def read_rules(reader,s):
    """Original exact gate first; classification after failure, no new read."""
    capture=Capture(reader)
    try:
        return b.read_rules(capture,s)
    except Exception as error:
        if capture.seen:
            code=None
            # Only the original exact named gate or malformed shape from
            # that returned response; no provider failure is reinterpreted.
            if type(error) is ValueError and error.args==("ruleset-observable",):
                code=observable_reason(capture.rule,s) or "ruleset-observable-unknown"
            elif type(error) is ValueError and error.args==("ruleset-public-drift",):
                code=public_reason(capture.rule,s)
            elif type(error) in (AttributeError,TypeError,KeyError):
                code=observable_reason(capture.rule,s)
            if code is not None:
                raise RulesetFieldDiagnostic(code) from None
        raise

def receipt(error,stage,route):
    if type(error) is RulesetFieldDiagnostic and stage=="prepare-snapshot" and route=="ruleset":
        code=error.code if type(error.code) is str and error.code in CODES else "ruleset-observable-unknown"
        return {"result":"HOLD","write_authority":False,"stage":stage,"route":route,"reason":code}
    return None
