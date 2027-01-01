"""Actual dormant hosted CLI wiring with synthetic context and inert APIs."""
import base64
import copy
import json
import shutil
import tempfile
from pathlib import Path
import sys
import yaml
import importlib.util

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import hosted_cli as h
import bridge as b
spec=importlib.util.spec_from_file_location("bridge_checker_fixture",HERE/"check-bridge.py")
fixture_module=importlib.util.module_from_spec(spec);spec.loader.exec_module(fixture_module)
Service=fixture_module.Service
from check import REPO,REPO_ID,REF,ENV,WF,enc,sha,digest,need


class Harness:
    def __init__(self,root,skip=False):
        self.svc=Service();self.root=root;self.attempts=0;self.skip=skip
        s=self.svc.s
        o={k:s[k] for k in ("repository_id","owner_id","environment_id","target_ref","workflow_sha","rules_sha256","environment_sha256","ruleset_public_sha256","ruleset_updated_at","environment_updated_at","allow_hidden_bypass_probe")}
        o.update(checked_at=115,evidence_sha256="a"*64,admin_bypass_disabled=True,pre_bypass_actors_empty=True,
                 exact_setup_readback_confirmed=True,source_reviewed=True,native_token_scope_confirmed=True,
                 no_unexpected_triggers_confirmed=True,single_nonreentrant_job_confirmed=True,free_budget_confirmed=True)
        s["operator_setup_sha256"]=digest(o);self.operator=o
        self.env={h.ENABLE:"true",h.SETUP_VAR:base64.b64encode(enc({"setup":s,"operator":o})).decode(),
                  "GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted","GITHUB_SERVER_URL":"https://github.com",
                  "GITHUB_API_URL":"https://api.github.com","GITHUB_GRAPHQL_URL":"https://api.github.com/graphql",
                  "GITHUB_REPOSITORY":REPO,"GITHUB_REPOSITORY_ID":str(REPO_ID),"GITHUB_WORKFLOW_SHA":s["workflow_sha"],
                  "GITHUB_WORKFLOW_REF":s["workflow_ref"],"GITHUB_SHA":s["workflow_sha"],"GITHUB_REF":"refs/heads/main",
                  "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_RUN_ID":"74","GITHUB_RUN_ATTEMPT":"1","GITHUB_JOB":"prepare",
                  "GITHUB_ACTOR_ID":"99","GITHUB_TOKEN":"synthetic-token","RUNNER_TEMP":str(root)}
    def reader(self,token,s,c):
        need(token=="synthetic-token" and s==self.svc.s and c["run_id"]==74,"only exact inert credentials/context")
        return self.svc.reader()
    def transport(self,token,s,a):
        need(token=="synthetic-token" and s==self.svc.s and a["discovery_only"] is True,"exact synthetic transport")
        self.svc.envs=b.envelopes(s,a)
        if self.skip:
            class NoSideEffect:
                def post_exact(_,e):
                    self.attempts+=1
                    return {"status":"transport-hold","body":b"","rate_remaining":None}
            return NoSideEffect()
        return b.DiscoveryNativeHTTP(token,s,a,connection_factory=self.svc.factory)
    def run(self,phase,env=None,execute=None,clock=None):
        return (h.run if execute is None else execute)(phase,self.env if env is None else env,self.reader,self.transport,
                       (lambda:122) if clock is None else clock)
    def prepared(self):
        r=self.run("prepare");need(r["result"]=="PREPARED_READ_ONLY" and not self.svc.writes,"actual prepare")
        p=self.root/h.MANIFEST;self.svc.raw=p.read_bytes()
        self.env["ARTIFACT_ID"]="83";self.env["ARTIFACT_DIGEST"]=sha(self.svc.raw)
        no_token=dict(self.env);del no_token["GITHUB_TOKEN"]
        r=self.run("receipt",no_token);need(r["result"]=="OWNER_REVIEW_REQUIRED" and r["approval_comment"]=="ledger-cas-pilot-grant:"+b.approval_digest(self.svc.raw,83,sha(self.svc.raw),74),"actual receipt no token")
        target=self.root/"ledger-cas-pilot-manifest";target.mkdir();shutil.copyfile(p,target/h.MANIFEST)
        self.svc.phase="pilot";self.env["GITHUB_JOB"]="pilot"
        return r


def verify_workflow(text):
    d=yaml.load(text,Loader=yaml.BaseLoader)
    need(d["permissions"]=={} and set(d["on"])=={"workflow_dispatch"} and set(d["on"]["workflow_dispatch"]["inputs"])=={"setup_b64"},"workflow scope")
    need(d["concurrency"]=={"group":"mana-release-ledger-cas-pilot-20261231-01","cancel-in-progress":"false"} and set(d["jobs"])=={"prepare","pilot"},"one pair jobs")
    p=d["jobs"]["prepare"];j=d["jobs"]["pilot"]
    cond="${{ vars.AGENT_OPS_LEDGER_PILOT_ENABLED == 'true' && github.repository == 'altsun/agent-ops' && github.repository_id == '1450053763' && github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main' && github.run_attempt == 1 }}"
    need(p["if"]==j["if"]==cond and p["name"]=="prepare" and j["name"]=="pilot"
         and p["permissions"]=={"contents":"read","actions":"read"}
         and j["permissions"]=={"contents":"write","actions":"read"} and j["needs"]=="prepare" and j["environment"]==ENV
         and p["timeout-minutes"]==j["timeout-minutes"]=="5","workflow permissions/gate")
    need(len(p["steps"])==5 and len(j["steps"])==4,"one CLI per phase")
    for step in (p["steps"][0],j["steps"][0]):
        need(set(step)=={"name","shell","env","run"} and step["shell"]=="bash"
             and step["env"]=={h.ENABLE:"${{ vars.AGENT_OPS_LEDGER_PILOT_ENABLED }}"}
             and step["run"].splitlines()==["set -euo pipefail",'[ "${AGENT_OPS_LEDGER_PILOT_ENABLED:-}" = "true" ]'],"exact lowercase pre-checkout guard")
    for step in (p["steps"][1],j["steps"][1]):
        need(step["uses"]=="actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"
             and step["with"]=={"ref":"${{ github.workflow_sha }}","persist-credentials":"false"},"checkout pin")
    up=p["steps"][3];down=j["steps"][2]
    need(up["uses"]=="actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9"
         and up["with"]=={"path":"${{ runner.temp }}/ledger-cas-pilot-manifest.json","archive":"false","overwrite":"false",
                         "if-no-files-found":"error","retention-days":"1"}
         and down["uses"]=="actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333"
         and down["with"]["artifact-ids"]=="${{ needs.prepare.outputs.artifact_id }}"
         and down["with"]["skip-decompress"]=="true" and down["with"]["digest-mismatch"]=="error","artifact exact")
    for step,phase in ((p["steps"][2],"prepare"),(p["steps"][4],"receipt"),(j["steps"][3],"pilot")):
        need(step["run"].splitlines()==["set -euo pipefail","python3 -I -B verification/github-releases/upload-only-preview/native-ledger-pilot/hosted_cli.py "+phase],"single command")
        e=step["env"];need(e[h.ENABLE]=="${{ vars.AGENT_OPS_LEDGER_PILOT_ENABLED }}" and e[h.SETUP_VAR]=="${{ inputs.setup_b64 }}","exact inputs")
        need(("GITHUB_TOKEN" not in e) if phase=="receipt" else e["GITHUB_TOKEN"]=="${{ github.token }}","native token only")
    return True


def check():
    # Default false: any lookup except activation flag forbidden.
    class Inactive(dict):
        def __getitem__(self,key):raise RuntimeError("unexpected lookup")
    need(h.run("pilot",Inactive())["result"]=="HOLD","default-false")
    for phase in ("prepare","receipt","pilot"):
        need(h.run(phase,Inactive({h.ENABLE:"TRUE"}))["result"]=="HOLD","uppercase before any other lookup")
    count=4
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);q=Harness(root);q.prepared()
        r=q.run("pilot")
        need(r["result"]=="DISCOVERY_HOLD" and r["pair_executor_invoked"] is True and r["signer"]["signer_id"]==91
             and r["error"]["category"]=="SYNTHETIC_ONLY" and len(q.svc.writes)==2,"actual end-to-end discovery with unknown error HOLD")
        need(q.run("pilot")["result"]=="HOLD" and len(q.svc.writes)==2,"no same grant retry")
        count+=3
    with tempfile.TemporaryDirectory() as td:
        q=Harness(Path(td),skip=True);q.prepared()
        need(q.run("pilot")["result"]=="HOLD" and q.attempts==2 and q.svc.head==q.svc.s["genesis"],"uncertain no-side-effect pair")
        need(q.run("pilot")["result"]=="HOLD" and q.attempts==2,"local marker consumes before uncertain")
        count+=2
    for field,val in ((h.ENABLE,"false"),("GITHUB_RUN_ATTEMPT","2"),("GITHUB_RUN_ATTEMPT","01"),
                      ("GITHUB_REF","refs/heads/evil"),("GITHUB_REPOSITORY","other/repo"),
                      ("GITHUB_REPOSITORY_ID","999"),("GITHUB_JOB","unexpected"),("RUNNER_ENVIRONMENT","self-hosted"),
                      ("GITHUB_API_URL","https://example.invalid"),("GITHUB_ACTOR_ID","98"),("SSLKEYLOGFILE","synthetic-forbidden"),
                      ("ARTIFACT_DIGEST","0"*64),("ARTIFACT_ID","999")):
        with tempfile.TemporaryDirectory() as td:
            q=Harness(Path(td));q.prepared();e=dict(q.env,**{field:val})
            need(q.run("pilot",e)["result"]=="HOLD" and not q.svc.writes,"invalid actual CLI "+field);count+=1
    # Exact prior Astra witness: first invocation tick150, then admission
    # candidate123. Must not consume local marker or dispatch any mutation.
    for ticks in ((150,123),(122,150,123),(122,123,150,149)):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);q=Harness(root);q.prepared();it=iter(ticks)
            need(q.run("pilot",clock=lambda:next(it,123))["result"]=="HOLD"
                 and not q.svc.writes and not list(root.glob("ledger-cas-pilot-consumed-*")),
                 "invocation rollback before claim")
            count+=1
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);q=Harness(root);it=iter([150,123])
        need(q.run("prepare",clock=lambda:next(it,123))["result"]=="HOLD"
             and not (root/h.MANIFEST).exists() and not q.svc.writes,"prepare rollback")
        count+=1
    # Malformed or unverified operator attestation, no provider calls.
    with tempfile.TemporaryDirectory() as td:
        q=Harness(Path(td));raw=json.loads(base64.b64decode(q.env[h.SETUP_VAR]));raw["operator"]["admin_bypass_disabled"]=False
        raw["setup"]["operator_setup_sha256"]=digest(raw["operator"]);q.env[h.SETUP_VAR]=base64.b64encode(enc(raw)).decode()
        need(q.run("prepare")["result"]=="HOLD" and not q.svc.reads,"admin bypass unverified");count+=1

    # Actual owner-attested hidden probe path; only synthetic discovery HOLD.
    with tempfile.TemporaryDirectory() as td:
        q=Harness(Path(td));q.svc.mode="hidden-both";q.svc.s["allow_hidden_bypass_probe"]=True
        q.operator["allow_hidden_bypass_probe"]=True;q.svc.s["operator_setup_sha256"]=digest(q.operator)
        q.env[h.SETUP_VAR]=base64.b64encode(enc({"setup":q.svc.s,"operator":q.operator})).decode()
        q.prepared();r=q.run("pilot")
        need(r["result"]=="DISCOVERY_HOLD" and r["post_owner_attestation_required"] is True
             and r["write_authority"] is False and len(q.svc.writes)==2,"actual hidden owner-attested probe")
        count+=1
    with tempfile.TemporaryDirectory() as td:
        q=Harness(Path(td));q.operator["pre_bypass_actors_empty"]=False
        q.svc.s["operator_setup_sha256"]=digest(q.operator)
        q.env[h.SETUP_VAR]=base64.b64encode(enc({"setup":q.svc.s,"operator":q.operator})).decode()
        need(q.run("prepare")["result"]=="HOLD" and not q.svc.reads,"owner pre no-bypass proof absent")
        count+=1
    text=(HERE/"activation.workflow.yml.disabled").read_text()
    need(verify_workflow(text),"actual inactive activation projection")
    edits=(("vars.AGENT_OPS_LEDGER_PILOT_ENABLED == 'true'","true"),("github.run_attempt == 1","true"),
           ("contents: read","contents: write"),("environment: release-ledger-cas-pilot-20261231-01","environment: production"),
           ('[ "${AGENT_OPS_LEDGER_PILOT_ENABLED:-}" = "true" ]',"true"),
           ("persist-credentials: false","persist-credentials: true"),("archive: false","archive: true"),
           ("digest-mismatch: error","digest-mismatch: warn"),("hosted_cli.py pilot","hosted_cli.py prepare"))
    for old,new in edits:
        need(old in text,"workflow mutation anchor")
        try:verify_workflow(text.replace(old,new,1))
        except (ValueError,KeyError,TypeError):continue
        raise RuntimeError("workflow mutant survived")
    source=(HERE/"hosted_cli.py").read_text()
    mutations=(
        ('if env.get(ENABLE)!="true":return held()','if False:return held()',"default"),
        ('if env.get(ENABLE)!="true":return held()','if env.get(ENABLE,"").lower()!="true":return held()',"upper"),
        ('and r.get("actor",{}).get("id")==actor','and True',"actor"),
        ('self.file.open("xb")','self.file.open("wb")',"marker"),
        ('sha(raw)==artifact_sha,"receipt-artifact"','True,"receipt-artifact"',"receipt"),
        ('(self.last is None or self.last<=now)','True',"clock"),
        ('not env.get("SSLKEYLOGFILE")','True',"keylog")
    )
    for old,new,kind in mutations:
        need(source.count(old)==1,"CLI mutant anchor")
        ns={"__file__":str(HERE/"hosted_cli.py"),"__name__":"inert_mutant"}
        exec(compile(source.replace(old,new),str(HERE/"hosted_cli.py"),"exec"),ns)
        if kind in ("default","upper"):
            try:ns["run"]("pilot",Inactive({h.ENABLE:"TRUE"}) if kind=="upper" else Inactive())
            except RuntimeError:continue
            raise RuntimeError("default omission not witnessed")
        with tempfile.TemporaryDirectory() as td:
            q=Harness(Path(td),skip=kind=="marker");q.prepared()
            execfn=ns["run"]
            if kind=="actor":
                env=dict(q.env,GITHUB_ACTOR_ID="98")
                need(q.run("pilot",env,execfn)["result"]=="DISCOVERY_HOLD" and len(q.svc.writes)==2,"actor omission")
            elif kind=="marker":
                need(q.run("pilot",execute=execfn)["result"]=="HOLD" and q.attempts==2,"first uncertain")
                need(q.run("pilot",execute=execfn)["result"]=="HOLD" and q.attempts==4,"marker omission replay")
            elif kind=="clock":
                ticks=iter([122,150,123])
                need(q.run("pilot",execute=execfn,clock=lambda:next(ticks,123))["result"]=="DISCOVERY_HOLD"
                     and len(q.svc.writes)==2,"global clock omission witness")
            elif kind=="keylog":
                e=dict(q.env,SSLKEYLOGFILE="synthetic-forbidden")
                need(q.run("pilot",e,execfn)["result"]=="DISCOVERY_HOLD" and len(q.svc.writes)==2,"ambient CLI gate omission")
            else:
                e=dict(q.env,GITHUB_JOB="prepare",ARTIFACT_DIGEST="c"*64)
                need(q.run("receipt",e,execfn)["result"]=="OWNER_REVIEW_REQUIRED","receipt omission")
    print(json.dumps({"hosted_cli_controls":count,"workflow_mutants":len(edits),"cli_mutants":len(mutations),
          "fake_end_to_end_pair":2,"no_side_effect_uncertain_replay_refused":True,"actual_hosted":False},sort_keys=True))


if __name__=="__main__":check()
