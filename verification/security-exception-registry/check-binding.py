"""Actual #302 synthetic byte adapter integration; literal classification oracle."""
import copy
import hashlib
import itertools
import json
from pathlib import Path
import runpy
import sys
from preview import (MODE, FIXTURE_BINDING, digest, preview, preview_bytes, comparable)
from check import need, NOW, EXPIRY

# Existing independent literal fixture generator, not duplicated scanner parser.
fixture = runpy.run_path(str(Path(__file__).resolve().parents[1]/"security-evidence-shadow/check-contract.py"))
REG = fixture["REGISTRY"]
# Exact actual merged source identity, before trusting the existing fixture
# interpreter. Normalize only Git text checkout CRLF to LF for object identity.
PEER = Path(__file__).resolve().parents[1]/"security-evidence-shadow/contract.py"
raw_peer=PEER.read_bytes().replace(b"\r\n",b"\n")
need(hashlib.sha1(b"blob "+str(len(raw_peer)).encode()+b"\0"+raw_peer,usedforsecurity=False).hexdigest()
     == "899e9f7cf627d8be2cc7c7c5a69dcf60b14372cd", "exact #302 adapter blob")
need(hashlib.sha256(REG).hexdigest()=="592660bc3b1395174f1e776d07a0f87727d131c23d35964bf34249824ce11c7f", "exact #301 registry canonical digest")
FP = hashlib.sha256(b'["fixture-source","fixture-shared"]').hexdigest()
BUILD = fixture["build"]


def data(old=("shared", "clean"), new=("shared", "clean")):
    return (*BUILD(*old,"old"), *BUILD(*new,"new"))


def candidate(ev=None, scanner="semgrep-ce"):
    ev = data() if ev is None else ev
    reason, f = comparable(REG, ev, FP, scanner)
    need(reason == "COMPARABLE_SYNTHETIC_ONLY", "positive fixture")
    # Independent literal source/identity/role assertions. Digest binding itself
    # is tested using changed receipt bytes and independently repinned slots.
    need(f["severity"] == ("HIGH" if scanner == "semgrep-ce" else "MEDIUM") and f["origin"] == "EXISTING_DEBT" and f["coverage"] == "COMPLETE"
         and f["fingerprint_sha256"] == FP and f["repository"] == "fixture/only", "literal finding")
    b=copy.deepcopy(FIXTURE_BINDING)
    e=dict(exception_id="synthetic-exception-one",binding_sha256=digest(b),finding_sha256=digest(f),
           author="synthetic-actor-author",rationale="LEGACY_DEBT",remediation="FIX_SOURCE",issue=7,
           created_at="2027-01-02T00:00:00Z",expires_at=EXPIRY)
    a=dict(approval_id="synthetic-approval-one",exception_sha256=digest(e),actor="synthetic-actor-owner",
           approved_at="2027-01-02T00:00:10Z",decision="APPROVE")
    t=dict(binding_sha256=digest(b),finding_sha256=digest(f),scanner_ids=["semgrep-ce","codeql"],
           owner="synthetic-actor-owner",author="synthetic-actor-author",approval_sha256=digest(a),consumed_ids=[])
    return dict(schema_version=2,mode=MODE,binding=b,finding=f,exceptions=[e],approvals=[a]),t


def outcome(fn,v,t,ev,reg=REG):
    r=fn(v,now=NOW,trusted=t,evidence=ev,registry=reg)
    need(r["authority"] is False and r["disposition"] == "HOLD", "actual authority")
    need("INVENTED_PRIVATE_SENTINEL" not in json.dumps(r), "privacy")
    return r["modeled_disposition"],r["reason"]


def main():
    v,t=candidate()
    need(outcome(preview,v,t,data())==("EXEMPTED","SYNTHETIC_EXACT_EXCEPTION"),"literal positive")
    codeql_ev=data(("clean","shared"),("clean","shared"))
    q,u=candidate(codeql_ev,"codeql")
    need(outcome(preview,q,u,codeql_ev)==("EXEMPTED","SYNTHETIC_EXACT_EXCEPTION"),"literal CodeQL positive")
    # Scenario labels supply an independent oracle: both exact complete,
    # semgrep shared in both, codeql has no same-identity conflict.
    types=("missing","clean","shared","distinct","partial","stale","bad")
    valid={"clean","shared","distinct"}; fp=fn=wrong=positives=0
    for a,b,c,d in itertools.product(types,repeat=4):
        ev=data((a,b),(c,d)); complete={a,b,c,d}<=valid
        positive=complete and a==c=="shared" and b!="shared" and d!="shared"
        if positive: x,y=candidate(ev)
        else: x,y=copy.deepcopy(v),copy.deepcopy(t)
        got=outcome(preview,x,y,ev)
        expected_positive=positive
        # Other worlds either incomplete, not existing, conflict, or wrong scanner.
        if not complete: want="EVIDENCE_INCOMPLETE"
        elif not ((a=="shared" or b=="shared") and (c=="shared" or d=="shared")): want="EVIDENCE_NOT_EXISTING_DEBT"
        elif (a==b=="shared") or (c==d=="shared"): want="SEVERITY_CONFLICT"
        elif a!=c or a!="shared":
            # Known comparable codeql-only proof has MEDIUM, while this request
            # targets semgrep; mixed scanner provenance also mismatches severity.
            want="SEVERITY_UNKNOWN_OR_CHANGED" if (a=="shared") != (c=="shared") else "SCANNER_MISMATCH"
        else: want="SYNTHETIC_EXACT_EXCEPTION"
        fp+=int(got[0]=="EXEMPTED" and not expected_positive)
        fn+=int(got[0]!="EXEMPTED" and expected_positive)
        wrong+=int(got[1]!=want)
        positives+=int(expected_positive)
    need((fp,fn,wrong,positives)==(0,0,0,4),f"binding worlds {fp}/{fn}/{wrong}/{positives}")
    cases=[]
    def add(name,x,y,ev,reg,want): cases.append((name,x,y,ev,reg,want))
    x,y=copy.deepcopy(v),copy.deepcopy(t); x["binding"]["catalog_commit"]="9"*40;add("catalog",x,y,data(),REG,("BLOCK","CANONICAL_BINDING_MISMATCH"))
    x,y=copy.deepcopy(v),copy.deepcopy(t); x["finding"]["evidence_sha256"]="9"*64;add("evidence digest",x,y,data(),REG,("BLOCK","COMPARABLE_FINDING_MISMATCH"))
    x,y=copy.deepcopy(v),copy.deepcopy(t); y["owner"]="synthetic-actor-other";add("owner",x,y,data(),REG,("BLOCK","FIXTURE_AUTHORITY_MISMATCH"))
    x,y=copy.deepcopy(v),copy.deepcopy(t); y["scanner_ids"]=["semgrep-ce"];add("scanner list",x,y,data(),REG,("BLOCK","FIXTURE_AUTHORITY_MISMATCH"))
    add("registry",v,t,data(),REG+b" ",("HOLD","REGISTRY_UNBOUND"))
    add("forged normalized",v,t,{},REG,("HOLD","EVIDENCE_UNKNOWN"))
    add("incomplete",v,t,data(("partial","clean")),REG,("HOLD","EVIDENCE_INCOMPLETE"))
    add("conflict",v,t,data(("shared","shared")),REG,("HOLD","SEVERITY_CONFLICT"))
    add("different exact complete receipt",v,t,data(("shared","distinct")),REG,("BLOCK","COMPARABLE_FINDING_MISMATCH"))
    for name,x,y,ev,reg,want in cases: need(outcome(preview,x,y,ev,reg)==want,name)
    # Actual #302 raw receipts, independently repinned after intentionally
    # changing one field. This does not attest a producer, only typed identity.
    def altered(revision, mutate=None, fmt=None, scanner="semgrep-ce"):
        item=fixture["fixture"](scanner,"shared",revision,mutation=mutate,format_override=fmt)
        original=BUILD("shared","clean",revision)
        return (item[0],original[0][1]),(item,original[1][1])
    actual_controls=[
      ("wrong header catalog",altered("old",lambda x:x["header"]["binding"].__setitem__("catalog_commit","9"*40)),"EVIDENCE_INCOMPLETE"),
      ("wrong header inventory",altered("old",lambda x:x["header"].__setitem__("inventory_sha256","9"*64)),"EVIDENCE_INCOMPLETE"),
      ("mistyped measurement",altered("old",lambda x:x["measurement"].__setitem__("end",True)),"EVIDENCE_INCOMPLETE"),
      ("unknown severity",altered("old",lambda x:x["payload"]["results"][0].__setitem__("severity","UNKNOWN")),"SEVERITY_UNKNOWN_OR_CHANGED"),
      ("changed severity",altered("old",lambda x:x["payload"]["results"][0].__setitem__("severity","MEDIUM")),"SEVERITY_UNKNOWN_OR_CHANGED"),
      ("exception reference",altered("old",lambda x:x["payload"]["results"][0].__setitem__("exception","fixture-exception-unverified")),"EVIDENCE_PREEXISTING_EXCEPTION"),
      ("unsupported scanner alias",altered("old",scanner="semgrep"),"EVIDENCE_INCOMPLETE"),
      ("unsupported CodeQL JSON",altered("old",fmt="JSON",scanner="codeql"),"EVIDENCE_INCOMPLETE"),
    ]
    for name,old,want in actual_controls:
        need(outcome(preview,v,t,(*old,*BUILD("shared","clean","new")))==("HOLD",want),name)
    # Independently rehash all exception/approval claims does not cure source
    # identity mismatch or caller-selected owner identities.
    x,y=copy.deepcopy(v),copy.deepcopy(t); x["finding"]["severity"]="LOW"
    x["exceptions"][0]["finding_sha256"]=y["finding_sha256"]=digest(x["finding"])
    x["approvals"][0]["exception_sha256"]=digest(x["exceptions"][0]);y["approval_sha256"]=digest(x["approvals"][0])
    need(outcome(preview,x,y,data())==("BLOCK","COMPARABLE_FINDING_MISMATCH"),"coherent severity downgrade")
    x,y=copy.deepcopy(v),copy.deepcopy(t);x["approvals"][0]["actor"]=y["owner"]="synthetic-actor-other";y["approval_sha256"]=digest(x["approvals"][0])
    need(outcome(preview,x,y,data())==("BLOCK","FIXTURE_AUTHORITY_MISMATCH"),"coherent foreign role")
    # Independently construct four repinned raw #302 receipts, including the
    # clean scanner. Rehash the full comparison, finding, exception and approval
    # so the receipt-reference guard is causal, not an accidental stale digest.
    ref_cases=[]
    for revision,scanner in itertools.product(("old","new"),("semgrep-ce","codeql")):
        old=BUILD("shared","clean","old"); new=BUILD("shared","clean","new")
        index=0 if scanner=="semgrep-ce" else 1
        kind="shared" if index==0 else "clean"
        changed=fixture["fixture"](scanner,kind,revision,mutation=lambda x:x["measurement"].__setitem__("exception_refs",["fixture-exception-unverified"]))
        roster,rows=old if revision=="old" else new
        ro=list(roster); rr=list(rows);ro[index]=changed[0];rr[index]=changed
        amended=(tuple(ro),tuple(rr))
        if revision=="old": old=amended
        else: new=amended
        ev=(*old,*new)
        comparison=fixture["sut"].compare(*ev,registry=REG)
        need(comparison["previous"]["coverage"]==comparison["current"]["coverage"]=="COMPLETE_SYNTHETIC", "receipt reference completeness witness")
        report=comparison["previous" if revision=="old" else "current"]
        matched=[r for r in report["receipts"] if r["scanner"]==scanner]
        need(len(matched)==1 and matched[0]["exception_refs"]==["fixture-exception-unverified"],"receipt-level retained witness")
        need(all(proof["exception"] is None for rep in (comparison["previous"],comparison["current"]) for finding in rep["findings"] for proof in finding["provenance"]),"no finding-level exception witness")
        x,y=copy.deepcopy(v),copy.deepcopy(t)
        x["finding"]["evidence_sha256"]=digest(comparison)
        y["finding_sha256"]=x["exceptions"][0]["finding_sha256"]=digest(x["finding"])
        x["approvals"][0]["exception_sha256"]=digest(x["exceptions"][0]);y["approval_sha256"]=digest(x["approvals"][0])
        want=("HOLD","EVIDENCE_RECEIPT_EXCEPTION_REF")
        need(outcome(preview,x,y,ev)==want,revision+" "+scanner+" receipt exception ref")
        ref_cases.append((x,y,ev))
    raw=json.dumps(v).encode(); need(preview_bytes(raw,now=NOW,trusted=t,evidence=data(),registry=REG)==preview(v,now=NOW,trusted=t,evidence=data(),registry=REG),"bytes roundtrip")
    for bad in (b'{"schema_version":2,"schema_version":2}',b'{"n":1.0}',b"["*33000,b"\xff"):
        need(preview_bytes(bad,now=NOW,trusted=t,evidence=data(),registry=REG)["reason"]=="INVALID_ENCODING","encoding")
    src=(Path(__file__).parent/"preview.py").read_text(encoding="utf-8")
    mutations=[
      ('value["binding"] != FIXTURE_BINDING or not binding_valid(value["binding"])','False',0),
      ('if observed != f:','if False:',1),
      ('trusted["owner"] != FIXTURE_OWNER','False',2),
      ('or trusted["scanner_ids"] != ["semgrep-ce", "codeql"]','or False',3),
      ('hashlib.sha256(registry).hexdigest() == REGISTRY','True',4),
      ('if previous["coverage"] != "COMPLETE_SYNTHETIC" or current["coverage"] != "COMPLETE_SYNTHETIC":','if False:',6),
      ('if curr[0]["severity_conflict"] or old[0]["severity_conflict"]:','if False:',7),
    ]
    for anchor,replacement,i in mutations:
        need(src.count(anchor)==1,"mutation anchor")
        ns={"__name__":"mutant", "__file__":str(Path(__file__).parent/"preview.py")}
        exec(compile(src.replace(anchor,replacement),"<mutant>","exec"),ns)
        name,x,y,ev,reg,want=cases[i]
        # Distinct reason/disposition is observable, even when an independent
        # downstream guard still blocks a mutant; no crash counts.
        need(outcome(ns["preview"],x,y,ev,reg)!=want,"surviving mutant "+name)
    # Removal of only the receipt-level reference guard must cause an actual
    # modeled waiver of each coherent witness, not merely a different reason.
    receipt_guard='if any(receipt["exception_refs"] for report in (previous, current) for receipt in report["receipts"]):'
    need(src.count(receipt_guard)==1,"receipt guard anchor")
    ns={"__name__":"mutant", "__file__":str(Path(__file__).parent/"preview.py")}
    exec(compile(src.replace(receipt_guard,"if False:"),"<receipt-mutant>","exec"),ns)
    for x,y,ev in ref_cases:
        need(outcome(ns["preview"],x,y,ev)==("EXEMPTED","SYNTHETIC_EXACT_EXCEPTION"),"causal receipt reference omission")
    print("2401 comparable receipt worlds FP/FN/wrong=0/0/0 positive=4; 23 literal binding +5 encoding controls; 8 omission mutants rejected (receipt guard mutant admits all 4 negatives); authority NONE")

if __name__=="__main__": main()
