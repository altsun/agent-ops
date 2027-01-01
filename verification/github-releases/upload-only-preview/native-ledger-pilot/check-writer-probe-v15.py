"""Independent bounded synthetic V15 gate and actual fixed inert pair."""
import base64
import copy
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import writer_probe_v15 as w
import diagnostic_precheck_v14 as v14
import bridge as b
import expiring_native_entry as old
import hosted_cli as h
from check import need

def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
def sha(x):return hashlib.sha256(x).hexdigest()
def digest(x):return sha(canon(x))
def load(name,f):
    s=importlib.util.spec_from_file_location(name,HERE/f);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
prior=load("prior_v10","check-expiring-native.py")
NOW=150
# Literal independent expected protocol identities; not inferred from implementation.
KIND="ledger-conditional-synthetic-cas-v15"
TARGET="refs/heads/mana-release-ledger-cas-pilot-20261231-01"
GENESIS="17acf2747bb0652b2b18133331c10fb1f1865a88"
PROTECTION={"rules":{"ruleset_public_sha256":"dc6d1c03a3f938fa3387e520f7c2de78239b9323219bead8130e4a14b538dc58",
                     "ruleset_updated_at":"2027-01-01T09:51:55.357+07:00","bypass_visibility":"job-observed-empty"},
            "environment":{"environment_sha256":"12fceaec2df6b511a478ac0e3f5431cce89a6a0f4713b83ec5237fec3f782dbe",
                           "environment_updated_at":"2027-01-01T02:47:56Z","admin_bypass_visibility":"job-observed-disabled"}}

def grant(q):
    s=dict(v14.SCOPE,workflow_sha=q.svc.s["workflow_sha"],workflow_blob=sha(q.svc.wf),
           issued_at=100,expires_at=200,allow_hidden_bypass_probe=True,
           owner_public_raw=copy.deepcopy(v14.OWNER_PUBLIC),
           ruleset_semantic_public_sha256="e38fa1fe833ffe86d73d2ecc5671eedb3ade32f9945ebba3394123a599d27e4e",
           owner_history=copy.deepcopy(v14.OWNER_HISTORY),
           owner_history_sha256="92ddb5508bc3347b6cbee48514dd8014a35aaaadb016403c0080b9fc13165aa0",
           prior_read_only_observation={"run_id":53115402724,"source":"f2bdf1d7433d11572a61dfb32f70684d835f1b1a",
             "receipt_sha256":"d72b1f0df7a7d963cd9ccc7c3dfa3880f091a39bca0760b7853367e5e6c50c61","write_authority":False},
           declared_writer_permissions={"contents":"write","actions":"read"},actual_writer_token_scope="UNKNOWN",
           max_pair_requests=2,max_artifact_bytes=8192,conditional_synthetic_only=True,allow_owner_self_review=True)
    o={k:s[k] for k in w.SHARED};o.update({k:True for k in w.FLAGS});o.update(checked_at=110,evidence_sha256="a"*64)
    s["operator_sha256"]=digest(o)
    return {"kind":KIND,"setup":s,"operator":o}

def reseal(g):
    for k in w.SHARED:g["operator"][k]=g["setup"][k]
    g["setup"]["operator_sha256"]=digest(g["operator"])

def context(g,job):
    s=g["setup"]
    return {"repository":"altsun/agent-ops","repository_id":1450053763,"workflow_sha":s["workflow_sha"],
            "workflow_ref":"altsun/agent-ops/.github/workflows/release-ledger-cas-pilot.yml@refs/heads/main",
            "sha":s["workflow_sha"],"ref":"refs/heads/main","event":"workflow_dispatch","run_id":74,"attempt":1,"job":job}

def setup(root):
    q=prior.Fixture(root);g=grant(q);q.svc.s=w.legacy_setup(g["setup"])
    # Existing exact source fixture is only an inert signed-source response.
    # No V15 workflow is registered or projected in this proof.
    p=q.svc.response
    def response(method,path,body):
        row=p(method,path,body)
        if path.endswith("/rulesets/31013176"):
            row["created_at"]="2027-01-01T02:51:55.327Z"
            row["updated_at"]="2027-01-01T02:51:55.357Z"
        return row
    q.svc.response=response
    def reader(l,c):
        return old.NativeV10ReadOnlyHTTP("synthetic-token",l,c["run_id"],connection_factory=q.read_factory)
    return q,g,reader

def independent_pair(q,g,raw):
    approval=digest({"manifest_sha256":sha(raw),"artifact_id":83,"artifact_sha256":sha(raw),
                     "run_id":74,"attempt":1,"pilot_name":"pilot"})
    a={"grant_sha256":approval,"setup_sha256":digest(q.svc.s),"run_id":74,"attempt":1,"pilot_job_id":82,
       "artifact_id":83,"manifest_sha256":sha(raw),"issued_at":100,"prepared_at":NOW,
       "invocation_started_at":NOW,"admitted_at":NOW,"expires_at":200,"genesis":GENESIS,
       "target_ref":TARGET,"discovery_only":True,"protection":PROTECTION}
    ah=digest(a);rows=[]
    for label in ("a","b"):
        path="pilot/child-"+label+".json"
        marker=canon({"pilot":"ledger-cas-pilot-20261231-01","child":label,"grant_sha256":approval,"admission_sha256":ah})
        request={"query":prior.MUTATION,"variables":{"input":{"branch":{"repositoryNameWithOwner":"altsun/agent-ops","refName":TARGET},
               "expectedHeadOid":GENESIS,"message":{"headline":"synthetic ledger CAS child "+label},
               "fileChanges":{"additions":[{"path":path,"contents":base64.b64encode(marker).decode("ascii")}]}}}}
        rows.append({"label":label,"request":request,"path":path,"sha256":sha(marker),"request_sha256":digest(request)})
    q.svc.envs=rows
    return approval

def prepared(q,g,reader):
    raw=w.prepare(g,context(g,"prepare"),reader,lambda:NOW)
    need(not q.write_requests and len(raw)<=8192,"prepare-no-write")
    m=json.loads(raw);need(m["schema"]==KIND and m["grant_sha256"]==digest(g) and m["prepared_at"]==NOW
         and m["run_id"]==74 and m["prepare_id"]==81 and m["protection"]==PROTECTION
         and all(x["comparison"]=="equivalent-instant" for x in m["comparison"]["timestamps"].values()),
         "literal independent prepare")
    q.svc.raw=raw;q.svc.phase="pilot";q.read_requests.clear()
    approval=independent_pair(q,g,raw)
    need(w.approval_comment(raw,83,sha(raw),74)=="ledger-cas-pilot-grant:"+approval,"literal approval digest")
    return raw

def run_case(mode=None,edit=None,clock=None,mut=w):
    with tempfile.TemporaryDirectory() as td:
        q,g,reader=setup(Path(td));raw=prepared(q,g,reader)
        if mode in {"cancelled","main-drift","other-actor"}:q.mode=mode
        elif mode:q.svc.mode=mode
        if edit:
            replacement=edit(q,g,raw)
            if replacement is not None:
                raw=replacement;q.svc.raw=raw;independent_pair(q,g,raw)
        one=h.LocalOneUse(Path(td),74,82)
        def transport(l,a):
            return b.DiscoveryNativeHTTP("synthetic-token",l,a,connection_factory=q.write_factory)
        result=mut.probe(g,context(g,"pilot"),raw,83,sha(raw),reader,transport,one,
                         (lambda:NOW) if clock is None else clock)
        need(result["write_authority"] is False and result["actual_writer_token_scope"]=="UNKNOWN","no authority")
        return result,len(q.write_requests),len(q.read_requests),q.svc.head

def main():
    count=admitted=fp=fn=0
    with tempfile.TemporaryDirectory() as td:
        q,base,_=setup(Path(td))
        # Finite truth table over independent conjunction of eight requirements.
        # Every invalid dimension changes only one literal semantic fact; reseal
        # prevents a mere digest mismatch from making the negative vacuous.
        for bits in itertools.product((False,True),repeat=8):
            g=copy.deepcopy(base);s=g["setup"]
            if not bits[0]:g["kind"]="ledger-expiring-run-v10"
            if not bits[1]:s["actual_writer_token_scope"]="VERIFIED"
            if not bits[2]:s["declared_writer_permissions"]={"contents":"write","actions":"write"}
            if not bits[3]:s["max_pair_requests"]=3
            if not bits[4]:s["prior_read_only_observation"]["write_authority"]=True
            if not bits[5]:g["operator"]["conditional_pair_accepted"]=False
            if not bits[6]:s["owner_history"]["actor_id"]=1
            if not bits[7]:s["conditional_synthetic_only"]=False
            reseal(g)
            try:w.validate(g,NOW);actual=True
            except ValueError:actual=False
            expected=all(bits);count+=1;admitted+=actual;fp+=actual and not expected;fn+=expected and not actual
        need((count,admitted,fp,fn)==(256,1,0,0),"admission oracle")
    # Actual legacy fixed native read/GraphQL adapters with inert connection.
    r,writes,reads,head=run_case()
    need(r["result"]=="DISCOVERY_HOLD" and writes==2 and reads<=32 and head!=GENESIS
         and r.get("winner",{}).get("parent")==GENESIS and r.get("error",{}).get("category")=="UNCLASSIFIED","one synthetic winner/generic rejection")
    positives=1;negatives=0
    for mode in ("wrong-review","extra-job","artifact-repo","env-bypass","env-timestamp","nonempty-bypass","null-bypass",
                 "cancelled","main-drift","other-actor"):
        r,n,_,head=run_case(mode)
        need(r["result"]=="HOLD" and n==0 and head==GENESIS,"prewrite fault "+mode);negatives+=1
    for field in ("created_at","updated_at"):
        def drift(q,g,raw,field=field):
            p=q.svc.response
            def response(method,path,body):
                row=p(method,path,body)
                if path.endswith("/rulesets/31013176"):row[field]="2027-01-01T02:51:55."+("327000001" if field=="created_at" else "357000001")+"Z"
                return row
            q.svc.response=response
        r,n,_,head=run_case(edit=drift);need(r["result"]=="HOLD" and n==0 and head==GENESIS,"nanosecond drift");negatives+=1
    for fault in ("write-denial","write-timeout"):
        r,n,_,head=run_case(edit=lambda q,g,raw,fault=fault:setattr(q,"fault",fault))
        need(r["result"]=="HOLD" and n<=2 and head==GENESIS,"uncertain pair no retry");negatives+=1
    for time_value in (99,200,201):
        r,n,_,head=run_case(clock=lambda:time_value)
        need(r["result"]=="HOLD" and n==0 and head==GENESIS,"expired/rollback");negatives+=1
    # Actual one-use after an ambiguous no-side-effect pair: local marker is
    # retained, second invocation never reaches either mutation even if the
    # provider fault disappears. No durable runner-replacement claim.
    with tempfile.TemporaryDirectory() as td:
        q,g,reader=setup(Path(td));raw=prepared(q,g,reader);q.fault="write-timeout"
        claim=h.LocalOneUse(Path(td),74,82)
        def transport(l,a):return b.DiscoveryNativeHTTP("synthetic-token",l,a,connection_factory=q.write_factory)
        r=w.probe(g,context(g,"pilot"),raw,83,sha(raw),reader,transport,claim,lambda:NOW)
        before=len(q.write_requests)
        need(r["result"]=="HOLD" and before==2 and q.svc.head==GENESIS and claim.file.is_file(),"claim retained")
        q.fault=None
        r=w.probe(g,context(g,"pilot"),raw,83,sha(raw),reader,transport,claim,lambda:NOW)
        need(r["result"]=="HOLD" and len(q.write_requests)==before and q.svc.head==GENESIS,"no retry after uncertainty");negatives+=1
    # Accepted synthetic winner + post-protection drift: no rollback/retry or
    # hidden success, even though the fake commit may have happened.
    def post_drift(q,g,raw):
        p=q.svc.response
        def response(method,path,body):
            row=p(method,path,body)
            if path.endswith("/rulesets/31013176") and q.svc.winner is not None:
                row["created_at"]="2027-01-01T02:51:55.327000001Z"
            return row
        q.svc.response=response
    r,n,_,head=run_case(edit=post_drift)
    need(r["result"]=="HOLD" and n==2 and head!=GENESIS,"post drift no false success");negatives+=1
    # Mid-census sticky clock: expired or regressed after physical response,
    # no additional read and zero mutations.
    for bad in (149,200):
        ticks=[NOW]
        def change(q,g,raw):
            p=q.svc.response
            def response(method,path,body):
                row=p(method,path,body)
                if path=="/repos/altsun/agent-ops":ticks[0]=bad
                return row
            q.svc.response=response
        r,n,calls,head=run_case(edit=change,clock=lambda:ticks[0])
        need(r["result"]=="HOLD" and n==0 and calls==4 and head==GENESIS,"sticky read fence");negatives+=1
    # Recompute canonical manifest, provider artifact metadata, approval
    # digest and literal mock pair, so float aliases cannot fail merely
    # because their digest differs. Prior V15 accepted this witness.
    def manifest_float(q,g,raw):
        m=json.loads(raw);m["run_id"]=74.0;return canon(m)
    r,n,_,head=run_case(edit=manifest_float)
    need(r["result"]=="HOLD" and n==0 and head==GENESIS,"sealed manifest float");negatives+=1
    for field,value in (("attempt",True),("prepare_id",81.0),("prepared_at",150.0)):
        def alias_manifest(q,g,raw,field=field,value=value):
            m=json.loads(raw);m[field]=value;return canon(m)
        r,n,_,head=run_case(edit=alias_manifest)
        need(r["result"]=="HOLD" and n==0 and head==GENESIS,"sealed manifest typed "+field);negatives+=1
    def protection_wrong(q,g,raw):
        m=json.loads(raw);m["protection"]["rules"]["bypass_visibility"]=False;return canon(m)
    r,n,_,head=run_case(edit=protection_wrong)
    need(r["result"]=="HOLD" and n==0 and head==GENESIS,"sealed manifest protection type");negatives+=1

    def raw_alias(route, fields, alias=float):
        def change(q,g,raw):
            p=q.svc.response
            def response(method,path,body):
                row=p(method,path,body)
                if route(path):
                    target=row
                    for field in fields[:-1]:target=target[field]
                    target[fields[-1]]=alias(target[fields[-1]])
                return row
            q.svc.response=response
        return change
    artifact_aliases=[("id",),("size_in_bytes",),("workflow_run","id"),
                      ("workflow_run","repository_id"),("workflow_run","head_repository_id")]
    for fields in artifact_aliases:
        r,n,_,head=run_case(edit=raw_alias(lambda p:p.endswith("/actions/artifacts/83"),fields))
        need(r["result"]=="HOLD" and n==0 and head==GENESIS,"artifact type "+str(fields));negatives+=1
    # Every remaining loose numeric equality inherited by the new path:
    # exact valid shape otherwise, float or true aliases of valid numbers.
    cases=[(lambda p:p=="/repos/altsun/agent-ops",("id",),float),
           (lambda p:p=="/repos/altsun/agent-ops",("owner","id"),float),
           (lambda p:p.endswith("/attempts/1"),("id",),float),
           (lambda p:p.endswith("/attempts/1"),("run_attempt",),bool),
           (lambda p:p.endswith("/attempts/1"),("repository","id"),float),
           (lambda p:p.endswith("/attempts/1"),("head_repository","id"),float),
           (lambda p:p.endswith("/attempts/1"),("actor","id"),float),
           (lambda p:p.endswith("/attempts/1"),("triggering_actor","id"),float),
           (lambda p:"/attempts/1/jobs?" in p,("total_count",),float),
           (lambda p:"/attempts/1/jobs?" in p,("jobs",0,"id"),float),
           (lambda p:"/attempts/1/jobs?" in p,("jobs",0,"run_id"),float),
           (lambda p:"/rules/branches/" in p,(0,"ruleset_id"),float),
           (lambda p:p.endswith("/rulesets/31013176"),("id",),float),
           (lambda p:p.endswith("/environments/release-ledger-cas-pilot-20261231-01"),("id",),float),
           (lambda p:p.endswith("/environments/release-ledger-cas-pilot-20261231-01"),("protection_rules",0,"reviewers",0,"reviewer","id"),float),
           (lambda p:"/deployment-branch-policies?" in p,("total_count",),bool),
           (lambda p:p.endswith("/environments/release-ledger-cas-pilot-20261231-01"),("deployment_branch_policy","protected_branches"),int),
           (lambda p:p.endswith("/environments/release-ledger-cas-pilot-20261231-01"),("deployment_branch_policy","custom_branch_policies"),int)]
    for route,fields,alias in cases:
        r,n,_,head=run_case(edit=raw_alias(route,fields,alias))
        need(r["result"]=="HOLD" and n==0 and head==GENESIS,"typed inherited observation "+str(fields));negatives+=1
    for fields in ((0,"user","id"),(0,"environments",0,"id")):
        r,n,_,head=run_case(edit=raw_alias(lambda p:p.endswith("/approvals"),fields))
        need(r["result"]=="HOLD" and n==0 and head==GENESIS,"inherited approval type");negatives+=1
    for fields in (("data","repository","databaseId"),("data","repository","object","signature","signer","databaseId")):
        r,n,_,head=run_case(edit=raw_alias(lambda p:p=="/graphql",fields))
        need(r["result"]=="HOLD" and n==0 and head==GENESIS,"inherited signature type");negatives+=1
    r,n,_,head=run_case(edit=raw_alias(lambda p:"/actions/runs?branch=" in p,("total_count",),float))
    need(r["result"]=="HOLD" and n==2 and head!=GENESIS,"typed post-count");negatives+=1
    # Real source mutation of conditional guard; independent negative
    # remains otherwise canonical and fully sealed.
    source=(HERE/"writer_probe_v15.py").read_text(encoding="utf-8")
    edits=[
        ('grant["kind"] == KIND','True',lambda g:g.update(kind="ledger-expiring-run-v10")),
        ('s["actual_writer_token_scope"] == "UNKNOWN"','True',lambda g:g["setup"].update(actual_writer_token_scope="VERIFIED")),
        ('s["max_pair_requests"] == 2','s["max_pair_requests"] in (2,3)',lambda g:g["setup"].update(max_pair_requests=3)),
        ('s["conditional_synthetic_only"] is True','True',lambda g:g["setup"].update(conditional_synthetic_only=False)),
    ];mutants=0
    with tempfile.TemporaryDirectory() as td:
        q,base,_=setup(Path(td))
        for a,z,change in edits:
            need(source.count(a)==1,"mutation anchor")
            ns={"__name__":"v15_mutant","__file__":str(HERE/"writer_probe_v15.py")}
            exec(compile(source.replace(a,z,1),"v15_mutant","exec"),ns)
            g=copy.deepcopy(base);change(g);reseal(g)
            try:w.validate(g,NOW)
            except ValueError:pass
            else:raise ValueError("negative control")
            ns["validate"](g,NOW);mutants+=1
    # Actual omission of owner-approval readback changes rejected wrong-review
    # fixture into an admitted pair (not merely a text snapshot).
    a='    b.verify_approval(reader.get("approvals"), l, approval.split(":", 1)[1])'
    need(source.count(a)==1,"approval mutation anchor")
    ns={"__name__":"v15_mutant","__file__":str(HERE/"writer_probe_v15.py")}
    exec(compile(source.replace(a,"    pass",1),"v15_mutant","exec"),ns)
    class Mut:
        probe=staticmethod(ns["probe"])
    r,n,_,head=run_case("wrong-review",mut=Mut)
    need(n==2 and head!=GENESIS,"approval omission killed");mutants+=1
    # Real omission mutants for each new manifest/artifact type predicate.
    typed_mutants=[
        ('positive(m["run_id"]) and ',manifest_float),
        ('positive(a.get("id")) and ',raw_alias(lambda p:p.endswith("/actions/artifacts/83"),("id",))),
        ('positive(a.get("size_in_bytes")) and ',raw_alias(lambda p:p.endswith("/actions/artifacts/83"),("size_in_bytes",))),
        ('positive(a.get("workflow_run", {}).get("id")) and ',raw_alias(lambda p:p.endswith("/actions/artifacts/83"),("workflow_run","id"))),
        ('positive(a["workflow_run"].get("repository_id")) and ',raw_alias(lambda p:p.endswith("/actions/artifacts/83"),("workflow_run","repository_id"))),
        ('positive(a["workflow_run"].get("head_repository_id")) and ',raw_alias(lambda p:p.endswith("/actions/artifacts/83"),("workflow_run","head_repository_id"))),
        ('typed_read(key, raw)',raw_alias(lambda p:p.endswith("/attempts/1"),("run_attempt",),bool)),
        ('same(jobs["protection"], m["protection"])',protection_wrong),
    ]
    for anchor,change in typed_mutants:
        need(source.count(anchor)==1,"typed mutation anchor")
        replacement=("pass" if anchor=="typed_read(key, raw)" else "True" if anchor=='same(jobs["protection"], m["protection"])' else "")
        ns={"__name__":"v15_typed_mutant","__file__":str(HERE/"writer_probe_v15.py")}
        exec(compile(source.replace(anchor,replacement,1),"v15_typed_mutant","exec"),ns)
        class Mut:
            probe=staticmethod(ns["probe"])
        r,n,_,head=run_case(edit=change,mut=Mut)
        need(n==2 and head!=GENESIS,"typed omission killed "+anchor);mutants+=1    # The legacy policy dict equality would accept 0/1 as False/True.
    anchor='all(type(policy[k]) is bool for k in policy)'
    need(source.count(anchor)==1,"policy type mutant anchor")
    ns={"__name__":"v15_policy_mutant","__file__":str(HERE/"writer_probe_v15.py")}
    exec(compile(source.replace(anchor,"True",1),"v15_policy_mutant","exec"),ns)
    class Mut:
        probe=staticmethod(ns["probe"])
    r,n,_,head=run_case(edit=raw_alias(lambda p:p.endswith("/environments/release-ledger-cas-pilot-20261231-01"),
                                        ("deployment_branch_policy","custom_branch_policies"),int),mut=Mut)
    need(n==2 and head!=GENESIS,"policy bool omission killed");mutants+=1
    # Equal-value float/bool claim echoes from injected claim factory must
    # fail before the actual inert transport receives either request.
    def claim_case(field,value,mut=w):
        with tempfile.TemporaryDirectory() as td:
            q,g,reader=setup(Path(td));raw=prepared(q,g,reader)
            def claim(c):
                return {**c,field:value,"newly_consumed":True}
            def transport(l,a):return b.DiscoveryNativeHTTP("synthetic-token",l,a,connection_factory=q.write_factory)
            result=mut.probe(g,context(g,"pilot"),raw,83,sha(raw),reader,transport,claim,lambda:NOW)
            return result,len(q.write_requests),q.svc.head
    for field,value in (("run_id",74.0),("attempt",True),("artifact_id",83.0),("discovery_only",1)):
        r,n,head=claim_case(field,value)
        need(r["result"]=="HOLD" and n==0 and head==GENESIS,"strict typed claim echo");negatives+=1
    anchor='strict_claim_echo(one_use), lambda e, r: {}, temporal.tick'
    need(source.count(anchor)==1,"claim mutation anchor")
    ns={"__name__":"v15_claim_mutant","__file__":str(HERE/"writer_probe_v15.py")}
    exec(compile(source.replace(anchor,'one_use, lambda e, r: {}, temporal.tick',1),"v15_claim_mutant","exec"),ns)
    class Mut:
        probe=staticmethod(ns["probe"])
    for field,value in (("run_id",74.0),("attempt",True)):
        r,n,head=claim_case(field,value,Mut)
        need(n==2 and head!=GENESIS,"claim echo omission killed")
    mutants+=1
    # CLI hard HOLD and no context/token selection.
    r=subprocess.run([sys.executable,"-I","-B",str(HERE/"writer_probe_v15.py")],capture_output=True,timeout=15)
    need(r.returncode==2 and json.loads(r.stdout)==w.HOLD,"direct CLI HOLD")
    print(f"V15 PASS worlds={count} admits={admitted} FP={fp} FN={fn} actual_positives={positives} negatives={negatives} mutants={mutants}; max_witness_reads={reads}; direct CLI HOLD")
if __name__=="__main__":main()
