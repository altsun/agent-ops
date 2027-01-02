import copy
import itertools
import json
from pathlib import Path
from preview import MODE, digest, _record_decision as preview

NOW = "2027-01-02T00:00:20Z"
EXPIRY = "2027-01-02T00:00:30Z"


def need(ok, message):
    if not ok:
        raise ValueError(message)


def fixture():
    b = dict(catalog_commit="1"*40, head="2"*40, tree="3"*40,
             manifest_sha256="4"*64, merge_profile_sha256="5"*64,
             registry_sha256="6"*64, visibility="PUBLIC")
    f = dict(repository="fixture/only", scanner="semgrep-ce",
             scope_sha256="7"*64, fingerprint_sha256="8"*64, evidence_sha256="a"*64, severity="HIGH",
             kind="SOURCE", origin="EXISTING_DEBT", coverage="COMPLETE", execution="FINDING", paid=False,
             secret=False, protection=True)
    e = dict(exception_id="synthetic-exception-one", binding_sha256=digest(b),
             finding_sha256=digest(f), author="synthetic-actor-author",
             rationale="LEGACY_DEBT", remediation="FIX_SOURCE", issue=7,
             created_at="2027-01-02T00:00:00Z", expires_at=EXPIRY)
    a = dict(approval_id="synthetic-approval-one", exception_sha256=digest(e),
             actor="synthetic-actor-owner", approved_at="2027-01-02T00:00:10Z",
             decision="APPROVE")
    v = dict(schema_version=2, mode=MODE, binding=b, finding=f, exceptions=[e], approvals=[a])
    t = dict(binding_sha256=digest(b), finding_sha256=digest(f), scanner_ids=["semgrep-ce"],
             owner="synthetic-actor-owner", author="synthetic-actor-author",
             approval_sha256=digest(a), consumed_ids=[])
    return v,t


def reapprove(v,t):
    # Only fixture helper; independent synthetic approval is supplied by oracle setup.
    a=v["approvals"][0]
    a["exception_sha256"]=digest(v["exceptions"][0])
    t["approval_sha256"]=digest(a)


def rebind_finding(v,t):
    f=digest(v["finding"])
    v["exceptions"][0]["finding_sha256"]=f
    t["finding_sha256"]=f
    reapprove(v,t)


def outcome(fn,v,t,now=NOW):
    r=fn(v,now=now,trusted=t)
    need(r["authority"] is False and r["disposition"]=="HOLD", "live authority")
    need(set(r)=={"schema_version","mode","authority","disposition","modeled_disposition","reason","finding_sha256"}, "output disclosure")
    return r["modeled_disposition"],r["reason"]


def worlds():
    # Independent truth table: precedence is literal specification of distinct
    # exclusion conditions; positive only if all ten binary axes are healthy.
    axes=("paid","secret","protection","missing","untrusted","scope","approval","self","replay","expired")
    expected=[
      ("paid",("BLOCK","HARD_PROHIBITION")), ("secret",("BLOCK","HARD_PROHIBITION")),
      ("protection",("BLOCK","HARD_PROHIBITION")), ("missing",("BLOCK","NOT_COMPLETE_FINDING")),
      ("untrusted",("HOLD","UNKNOWN_AUTHORITY")), ("scope",("BLOCK","SCOPE_MISMATCH")),
      ("approval",("BLOCK","APPROVAL_MISMATCH")), ("self",("BLOCK","INVALID_AUTHORITY")),
      ("replay",("BLOCK","REPLAY")), ("expired",("HOLD","EXPIRED")),
    ]
    fp=fn=wrong=positive=0
    for bits in itertools.product((False,True),repeat=len(axes)):
        bad=set(k for k,b in zip(axes,bits) if b)
        v,t=fixture()
        f,e,a=v["finding"],v["exceptions"][0],v["approvals"][0]
        f.update(paid="paid" in bad,secret="secret" in bad,protection="protection" not in bad,
                 coverage="MISSING" if "missing" in bad else "COMPLETE")
        rebind_finding(v,t)
        if "scope" in bad: e["finding_sha256"]="9"*64
        if "self" in bad: a["actor"]=e["author"]
        reapprove(v,t)
        if "approval" in bad: t["approval_sha256"]="a"*64
        if "replay" in bad: t["consumed_ids"]=[a["approval_id"]]
        if "untrusted" in bad: t=None
        want=next((x for k,x in expected if k in bad),("EXEMPTED","SYNTHETIC_EXACT_EXCEPTION"))
        got=outcome(preview,v,t,EXPIRY if "expired" in bad else NOW)
        fp+=got[0]=="EXEMPTED" and want[0]!="EXEMPTED"
        fn+=got[0]!="EXEMPTED" and want[0]=="EXEMPTED"
        wrong+=got!=want
        positive+=want[0]=="EXEMPTED"
    need((fp,fn,wrong,positive)==(0,0,0,1),f"matrix {fp}/{fn}/{wrong}/{positive}")
    print("1024 bounded worlds; FP=0 FN=0 wrong disposition/reason=0; positive=1")


def direct():
    v,t=fixture()
    need(outcome(preview,v,t,"2027-01-02T00:00:29Z")[0]=="EXEMPTED","last valid second")
    need(outcome(preview,v,t,EXPIRY)==("HOLD","EXPIRED"),"expiry fence")
    need(outcome(preview,v,t,"2027-01-02T00:00:31Z")==("HOLD","EXPIRED"),"after expiry")
    cases=[]
    def case(name,mutate,want):
        x,y=fixture(); mutate(x,y); cases.append((name,x,y,want))
    case("missing expiry",lambda x,y:x["exceptions"][0].pop("expires_at"),("BLOCK","INVALID_REGISTRY"))
    case("malformed expiry",lambda x,y:x["exceptions"][0].__setitem__("expires_at","2027-01-02T00:00:30+00:00"),("BLOCK","INVALID_INPUT"))
    case("wildcard repo",lambda x,y:x["finding"].__setitem__("repository","*"),("BLOCK","INVALID_INPUT"))
    case("future head",lambda x,y:x["binding"].__setitem__("head","a"*40),("BLOCK","UNTRUSTED_BINDING"))
    case("wrong scanner",lambda x,y:y.__setitem__("scanner_ids",["codeql"]),("BLOCK","UNTRUSTED_BINDING"))
    case("duplicate exception",lambda x,y:x["exceptions"].append(copy.deepcopy(x["exceptions"][0])),("BLOCK","CONFLICT"))
    case("duplicate approval",lambda x,y:x["approvals"].append(copy.deepcopy(x["approvals"][0])),("BLOCK","CONFLICT"))
    case("missing approval",lambda x,y:x["approvals"].clear(),("HOLD","MISSING_EXCEPTION_OR_APPROVAL"))
    case("wrong policy",lambda x,y:x["binding"].__setitem__("catalog_commit","b"*40),("BLOCK","UNTRUSTED_BINDING"))
    case("wrong scope",lambda x,y:x["finding"].__setitem__("scope_sha256","c"*64),("BLOCK","UNTRUSTED_BINDING"))
    case("wrong fingerprint",lambda x,y:x["finding"].__setitem__("fingerprint_sha256","c"*64),("BLOCK","UNTRUSTED_BINDING"))
    case("unknown actor",lambda x,y:y.__setitem__("owner","synthetic-actor-other"),("BLOCK","INVALID_AUTHORITY"))
    for state in ("ERROR","TIMEOUT","SKIPPED","MISSING","CLEAN"):
        case(state,lambda x,y,state=state:x["finding"].__setitem__("execution",state),("BLOCK","NOT_COMPLETE_FINDING"))
    case("renewal without new evidence",lambda x,y:x["exceptions"][0].__setitem__("expires_at","2027-01-03T00:00:30Z"),("BLOCK","APPROVAL_MISMATCH"))
    case("privacy field",lambda x,y:x["exceptions"][0].__setitem__("raw","synthetic-secret-sentinel"),("BLOCK","INVALID_REGISTRY"))
    case("new high",lambda x,y:x["finding"].__setitem__("origin","NEW"),("BLOCK","NONEXEMPTIBLE_FINDING"))
    case("critical workflow",lambda x,y:x["finding"].update(kind="WORKFLOW",severity="CRITICAL"),("BLOCK","NONEXEMPTIBLE_FINDING"))
    case("unknown baseline",lambda x,y:x["finding"].__setitem__("origin","UNKNOWN"),("HOLD","UNKNOWN_BASELINE"))
    case("future approval",lambda x,y:(x["approvals"][0].__setitem__("approved_at","2027-01-02T00:00:21Z"),reapprove(x,y)),("BLOCK","INVALID_CHRONOLOGY"))
    for name,x,y,want in cases:
        need(outcome(preview,x,y)==want,name)
    print(f"{len(cases)+3} internal predicate direct controls")



def mutations():
    src=(Path(__file__).parent/"preview.py").read_text(encoding="utf-8")
    mutants=[
      ("if tick >= expires:", "if False:", lambda v,t: None, EXPIRY),
      ('or a["actor"] == e["author"]', 'or False', lambda v,t:(v["approvals"][0].__setitem__("actor",v["exceptions"][0]["author"]),t.__setitem__("owner",v["exceptions"][0]["author"]),reapprove(v,t)), NOW),
      ('if e["binding_sha256"] != bh or e["finding_sha256"] != fh:', 'if False:', lambda v,t:(v["exceptions"][0].__setitem__("finding_sha256","9"*64),reapprove(v,t)), NOW),
      ('if a["approval_id"] in trusted["consumed_ids"]:', 'if False:', lambda v,t:t.__setitem__("consumed_ids",[v["approvals"][0]["approval_id"]]), NOW),
      ('if a["decision"] != "APPROVE":','if False:',lambda v,t:(v["approvals"][0].__setitem__("decision","REJECT"),reapprove(v,t)),NOW),
      ('if f["coverage"] != "COMPLETE" or f["execution"] != "FINDING":','if False:',lambda v,t:(v["finding"].__setitem__("coverage","MISSING"),rebind_finding(v,t)),NOW),
      ('if (f["origin"] == "NEW" and f["severity"] in ("HIGH", "CRITICAL")) or (f["kind"] == "WORKFLOW" and f["severity"] == "CRITICAL"):', 'if False:', lambda v,t:(v["finding"].__setitem__("origin","NEW"),rebind_finding(v,t)),NOW),
      ('if f["paid"] or f["secret"] or f["kind"] == "SECRET" or not f["protection"]:','if False:',lambda v,t:(v["finding"].__setitem__("paid",True),rebind_finding(v,t)),NOW),
      ('or trusted["approval_sha256"] != digest(a)','or False',lambda v,t:t.__setitem__("approval_sha256","9"*64),NOW),
      ('or not approved < expires','or False',lambda v,t:(v["approvals"][0].__setitem__("approved_at",EXPIRY),reapprove(v,t)), "2027-01-02T00:00:31Z"),
    ]
    killed=0
    for anchor,replacement,mutate,now in mutants:
        need(src.split("# Exact merged #302 fixture adapter",1)[0].count(anchor)==1,"mutation anchor")
        ns={"__name__":"mutant", "__file__":str(Path(__file__).parent/"preview.py")}
        exec(compile(src.replace(anchor,replacement,1),"<mutant>","exec"),ns)
        v,t=fixture();mutate(v,t)
        expected=outcome(preview,v,t,now)
        changed=outcome(ns["_record_decision"],v,t,now)
        need(expected!=changed,"surviving mutant: "+anchor)
        killed+=1
    print(f"{killed}/{len(mutants)} actual source mutants killed")


if __name__=="__main__":
    worlds(); direct(); mutations()
