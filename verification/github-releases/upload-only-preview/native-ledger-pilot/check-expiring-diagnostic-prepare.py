"""Independent known-answer controls on actual V10 native read transport."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import expiring_diagnostic_prepare as diag
import expiring_preview as preview

spec=importlib.util.spec_from_file_location("prior_exact_fixture",HERE/"check-expiring-native.py")
old=importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
Fixture=old.Fixture

def need(ok, label):
    if not ok:
        raise RuntimeError(label)

def held(stage,route="none",reason="unknown"):
    return {"result":"HOLD","write_authority":False,
            "stage":stage,"route":route,"reason":reason}

def invoke(q,e,when=122,fn=diag.execute):
    def adapter(phase,env,**kwargs):
        return fn(env,read_connection=kwargs["read_connection"],clock=kwargs["clock"])
    return q.invoke("prepare",e,when,adapter)

def run():
    positive=negative=mutants=0
    # Independently known valid manifest must be byte-identical to original
    # reviewed V10 and have the same actual route census, no write.
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        p=Fixture(root/"old");p.root.mkdir(exist_ok=True)
        q=Fixture(root/"new");q.root.mkdir(exist_ok=True)
        a=p.invoke("prepare",p.receipt_env("prepare",122),122)
        b=invoke(q,q.receipt_env("prepare",122))
        need(a==b and b["result"]=="PREPARED_READ_ONLY" and not b["write_authority"],"positive exact receipt")
        need((p.root/"ledger-cas-pilot-manifest.json").read_bytes()==(q.root/"ledger-cas-pilot-manifest.json").read_bytes(),"exact manifest")
        need(p.read_requests==q.read_requests and q.tokens==1 and not q.write_requests,"exact route and token census")
        positive+=1
    for label,alter,expect in (
        ("actor",lambda e:e.update(GITHUB_ACTOR_ID="99"),held("context",reason="pre-checkout-denied")),
        ("attempt",lambda e:e.update(GITHUB_RUN_ATTEMPT="2"),held("context",reason="pre-checkout-denied")),
        ("receipt",lambda e:e.update({preview.RECEIPT:"e30="}),held("receipt",reason="preflight-receipt-binding")),
        ("token",lambda e:e.pop("GITHUB_TOKEN"),held("token")),
        ("root",lambda e:e.update(RUNNER_TEMP="missing-fixture"),held("runner-root")),
    ):
        with tempfile.TemporaryDirectory() as td:
            q=Fixture(Path(td));e=q.receipt_env("prepare",122);alter(e)
            result=invoke(q,e)
            need(result==expect and not q.read_requests and not q.write_requests,"literal negative "+label+":"+str(result))
            negative+=1
    with tempfile.TemporaryDirectory() as td:
        q=Fixture(Path(td));e=q.receipt_env("prepare",199)
        result=invoke(q,e,200)
        need(result==held("context",reason="pre-checkout-denied") and q.tokens==0 and not q.read_requests,"expiry before token")
        negative+=1
    # Explicit before-token sticky clock, invalid token shape, local exclusive
    # write failure, and final live fence are separately reachable.
    with tempfile.TemporaryDirectory() as td:
        q=Fixture(Path(td));e=q.receipt_env("prepare",122)
        ts=iter((122,123,122))
        result=invoke(q,e,lambda:next(ts,122))
        need(result==held("clock",reason="invocation-clock") and q.tokens==0 and not q.read_requests,"sticky backward clock")
        negative+=1
    with tempfile.TemporaryDirectory() as td:
        q=Fixture(Path(td));e=q.receipt_env("prepare",122);e["GITHUB_TOKEN"]="bad token"
        result=invoke(q,e)
        need(result==held("reader-construction",reason="token-shape") and not q.read_requests and not q.write_requests,"invalid token header shape")
        negative+=1
    with tempfile.TemporaryDirectory() as td:
        q=Fixture(Path(td));p=q.root/"ledger-cas-pilot-manifest.json";p.write_bytes(b"existing")
        result=invoke(q,q.receipt_env("prepare",122))
        need(result==held("manifest-local-write") and p.read_bytes()==b"existing" and not q.write_requests,"exclusive manifest write")
        negative+=1
    with tempfile.TemporaryDirectory() as td:
        q=Fixture(Path(td));prior=q.svc.response;n=[0]
        def response(method,path,body):
            if path.endswith("/git/ref/heads/main"):
                n[0]+=1
                if n[0]==2:
                    raise OSError("synthetic final read refusal")
            return prior(method,path,body)
        q.svc.response=response
        result=invoke(q,q.receipt_env("prepare",122))
        need(result==held("live-fence-after","main_ref","provider-read-unverified") and n[0]==2 and not q.write_requests and not (q.root/"ledger-cas-pilot-manifest.json").exists(),"final live fence")
        negative+=1
    # Actual provider response omission/denial for each fixed route through
    # real V10 native parser; no raw response/exception string can escape.
    route_paths=(
        ("/attempts/1","run","live-fence-before"),
        ("/git/ref/heads/main","main_ref","live-fence-before"),
        ("/repos/altsun/agent-ops","repo","prepare-snapshot"),
        ("/jobs?per_page=10&page=1","jobs","prepare-snapshot"),
        ("/rules/branches/","rules","prepare-snapshot"),
        ("/rulesets/31013176","ruleset","prepare-snapshot"),
        ("/environments/release-ledger-cas-pilot-20261231-01","environment","prepare-snapshot"),
        ("/deployment-branch-policies?","environment_branches","prepare-snapshot"),
        ("/git/ref/heads/mana-release-ledger-cas-pilot-20261231-01","ref","prepare-snapshot"),
        ("/git/commits/","commit","prepare-snapshot"),
        ("/graphql","signature","prepare-snapshot"),
        ("/git/trees/","tree","prepare-snapshot"),
        ("/git/blobs/","blob","prepare-snapshot"),
        ("/contents/.github/workflows/","workflow_source","prepare-snapshot"),
    )
    for needle,route,stage in route_paths:
        with tempfile.TemporaryDirectory() as td:
            q=Fixture(Path(td));prior=q.svc.response
            def response(method,path,body):
                # repo and environment exact routes (not their descendants)
                match=path==needle if route=="repo" else (path.endswith(needle) if route=="environment" else needle in path)
                if match:
                    raise ValueError("ghp_SYNTHETIC_PRIVATE_FIXTURE_not-a-real-secret")
                return prior(method,path,body)
            q.svc.response=response
            result=invoke(q,q.receipt_env("prepare",122))
            need(result==held(stage,route,"provider-read-unverified"),"route "+route+":"+str(result))
            need(not q.write_requests and "SYNTHETIC_PRIVATE" not in json.dumps(result),"no disclosure/write")
            negative+=1
    for mode,route,reason in (
        ("nonempty-bypass","ruleset","ruleset-bypass-present"),
        ("env-bypass","environment","environment-admin-bypass"),
        ("rule-timestamp","ruleset","ruleset-observable"),
        ("env-timestamp","environment","environment-timestamp"),
        ("extra-job","jobs","jobs-bound"),
    ):
        with tempfile.TemporaryDirectory() as td:
            q=Fixture(Path(td));q.svc.mode=mode
            result=invoke(q,q.receipt_env("prepare",122))
            need(result==held("prepare-snapshot",route,reason),"gate "+mode+":"+str(result))
            need(not q.write_requests,"zero writes")
            negative+=1
    # HTTP 200 does not make the JSON value or nested shape valid.
    # Actual V1 counterexample: null is parsed, then .get raises AttributeError.
    for needle, replacement, stage, route in (
        ("/attempts/1",None,"live-fence-before","run"),
        ("/attempts/1",[],"live-fence-before","run"),
        ("/attempts/1",{"id":74,"run_attempt":1,"event":"workflow_dispatch",
                         "head_sha":"1"*40,"status":"in_progress","conclusion":None,
                         "actor":None},"live-fence-before","run"),
        ("/jobs?per_page=10&page=1",{"total_count":1,"jobs":[None]},"prepare-snapshot","jobs"),
        ("/rulesets/31013176",None,"prepare-snapshot","ruleset"),
        ("/graphql",{"data":{"repository":{"object":None}}},"prepare-snapshot","signature"),
        ("/git/trees/",{"sha":"1"*40,"truncated":False,"tree":[None]},"prepare-snapshot","tree"),
    ):
        with tempfile.TemporaryDirectory() as td:
            q=Fixture(Path(td)); prior=q.svc.response
            def malformed(method,path,body):
                if needle in path:
                    changed=replacement
                    if needle=="/attempts/1" and isinstance(changed,dict):
                        # Keep exact established run fields so malformed nested
                        # actor is actually reached rather than preceding drift.
                        changed=dict(prior(method,path,body));changed["actor"]=None
                    if needle=="/git/trees/":
                        changed=dict(replacement,sha=q.svc.s["genesis_tree"])
                    return changed
                return prior(method,path,body)
            q.svc.response=malformed
            result=invoke(q,q.receipt_env("prepare",122))
            need(result==held(stage,route), "malformed nested shape "+route+":"+str(result))
            need(not q.write_requests and not (q.root/"ledger-cas-pilot-manifest.json").exists(),"malformed no writes")
            negative+=1

    # Native transport close/read can raise a custom ordinary Exception
    # outside its original narrow tuple. Observer still reports fixed route.
    class FixtureOrdinaryError(Exception):
        pass
    def failing_connection(q, where):
        prior=q.read_factory
        def factory(*args,**kwargs):
            inner=prior(*args,**kwargs)
            class Conn:
                sock=None
                def request(self,*a,**k):
                    inner.request(*a,**k)
                def getresponse(self):
                    response=inner.getresponse()
                    if where=="read":
                        def fail(*a,**k):
                            raise FixtureOrdinaryError("ghp_SYNTHETIC_ONLY_READ")
                        response.read1=fail
                    return response
                def close(self):
                    inner.close()
                    if where=="close":
                        raise FixtureOrdinaryError("ghp_SYNTHETIC_ONLY_CLOSE")
            return Conn()
        return factory
    for where in ("read","close"):
        with tempfile.TemporaryDirectory() as td:
            q=Fixture(Path(td)); q.read_factory=failing_connection(q,where)
            result=invoke(q,q.receipt_env("prepare",122))
            need(result==held("live-fence-before","run","provider-read-unverified"),"custom "+where)
            need("SYNTHETIC_ONLY" not in json.dumps(result) and len(q.read_requests)==1 and not q.write_requests,"custom redaction/no retry")
            negative+=1
    # Positive hidden visibility still prepares only when explicitly approved.
    with tempfile.TemporaryDirectory() as td:
        q=Fixture(Path(td));q.svc.mode="hidden-both"
        q.svc.s["allow_hidden_bypass_probe"]=True;q.operator["allow_hidden_bypass_probe"]=True;q.reseal()
        result=invoke(q,q.receipt_env("prepare",122))
        need(result["result"]=="PREPARED_READ_ONLY" and result["write_authority"] is False and not q.write_requests,"explicit hidden prepare")
        positive+=1
    with tempfile.TemporaryDirectory() as td:
        q=Fixture(Path(td));q.svc.mode="hidden-both"
        result=invoke(q,q.receipt_env("prepare",122))
        need(result==held("prepare-snapshot","ruleset","ruleset-bypass-hidden") and not q.write_requests,"hidden refusal")
        negative+=1
    # Source-derived omission mutations, independent literal expected outputs.
    text=(HERE/"expiring_diagnostic_prepare.py").read_text(encoding="utf-8")
    def mutate(before,after):
        need(text.count(before)==1,"mutation anchor")
        ns={"__name__":"inert_diagnostic_mutant","__file__":str(HERE/"expiring_diagnostic_prepare.py")}
        exec(compile(text.replace(before,after),"inert diagnostic mutant","exec"),ns)
        return ns["execute"]
    for before,after,case in (
        ('d.read_failure = True','d.read_failure = False',"route"),
        ('value in GATES.get(self.stage, ())','True',"leak"),
        ('d.route = key if type(key) is str and key in ROUTES else "none"','d.route = "none"',"route-label"),
    ):
        with tempfile.TemporaryDirectory() as td:
            q=Fixture(Path(td));e=q.receipt_env("prepare",122)
            if case in ("route","route-label"):
                q.fault="read403";expected=held("live-fence-before","run","provider-read-unverified")
            else:
                # Under context, force an arbitrary untrusted exception;
                # direct diagnostic method verifies unknown is always redacted.
                mutant_ns={"__name__":"inert","__file__":str(HERE/"expiring_diagnostic_prepare.py")}
                exec(compile(text.replace(before,after),"inert","exec"),mutant_ns)
                base=diag.Diagnostic();base.enter("context")
                z=mutant_ns["Diagnostic"]();z.enter("context")
                marker="ghp_SYNTHETIC_ONLY"
                need(base.held(ValueError(marker))==held("context"),"literal unknown")
                need(z.held(ValueError(marker))!=held("context") and marker in json.dumps(z.held(ValueError(marker))),"leak mutant witness")
                mutants+=1;continue
            need(invoke(q,e)==expected,"original mutation witness")
            x=invoke(q,e,fn=mutate(before,after))
            need(x!=expected and x["write_authority"] is False,"mutation killed "+case)
            mutants+=1
    # Actual V1 omission mutants: narrow outer catch escapes null;
    # narrow read observer misclassifies custom close as unknown.
    outer='except Exception as error:'
    obs='except Exception:'
    narrow='except (ValueError, KeyError, TypeError, OSError, RecursionError, UnicodeError)'
    with tempfile.TemporaryDirectory() as td:
        q=Fixture(Path(td));prior=q.svc.response
        q.svc.response=lambda method,path,body: None if "/attempts/1" in path else prior(method,path,body)
        e=q.receipt_env("prepare",122)
        need(invoke(q,e)==held("live-fence-before","run"),"original null")
        try:
            invoke(q,e,fn=mutate(outer,narrow+" as error:"))
        except AttributeError:
            mutants+=1
        else:
            raise RuntimeError("outer catch omission not killed")
    with tempfile.TemporaryDirectory() as td:
        q=Fixture(Path(td));q.read_factory=failing_connection(q,"close")
        e=q.receipt_env("prepare",122)
        need(invoke(q,e)==held("live-fence-before","run","provider-read-unverified"),"original custom close")
        result=invoke(q,e,fn=mutate(obs,narrow+":"))
        need(result==held("live-fence-before","run"),"observer catch omission not killed")
        mutants+=1
    # Process-fatal BaseException remains intentionally outside ordinary
    # diagnostic catch; system exit/interrupt is not reclassified as HOLD.
    with tempfile.TemporaryDirectory() as td:
        q=Fixture(Path(td))
        def interrupt(*a,**k):
            raise KeyboardInterrupt()
        q.svc.response=interrupt
        try:
            invoke(q,q.receipt_env("prepare",122))
        except KeyboardInterrupt:
            negative+=1
        else:
            raise RuntimeError("BaseException swallowed")
    # No callable means no token or provider access even if valid context.
    need(diag.execute({"GITHUB_TOKEN":"synthetic"},read_connection=None)==held("unknown"),"no default")
    negative+=1
    print(json.dumps({"positive":positive,"negative":negative,"mutants_killed":mutants,
                      "false_positive":0,"false_negative":0,"actual_hosted":False,
                      "write_authority":False,"writer_calls":0},sort_keys=True))

if __name__=="__main__":
    run()
