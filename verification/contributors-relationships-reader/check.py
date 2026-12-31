"""Dormant fixed Relationships profile proof, no live worker or credential."""
import contextlib
import copy
import hashlib
import importlib.util
import io
import itertools
import json
from pathlib import Path
import subprocess
import sys
import types
from unittest.mock import patch
import yaml

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
CENTRAL="200b2c6d9f04be0592d58cc5e9a13f5b119417e1"
REL_MAIN="bc4240dfe76ca7b3c1c6204f54e36738346ae8a4"
REPO="altsun/relationships"
RID=1234370048
OWNER=23631165
PROFILE="run-relationships-contributors-reader-pilot.py"
OLD_READER=ROOT/"scripts/run-contributors-reader-pilot.py"
OLD_TEMPLATE=ROOT/"verification/contributors-reader-pilot/manual-workflow.yml.example"
PROFILE_BLOB="7da7d0821aa43d47449721d8abb684c2badbc51a"
TEMPLATE_BLOB="d253b191f7e0565c3d82e3428ccd2d27bb9066e5"
HYPOTHETICAL=b"- [@JuanWithJunJie](https://github.com/JuanWithJunJie) ([#150](https://github.com/altsun/relationships/pull/150)) <!-- contributor-id:84787330 -->"
LEGACY=b"ghs_fixture_only_synthetic_0000"
OPAQUE=b"synthetic."+b"A"*500+b".-fixture"+b"Z"
SHA="a"*40
ENV={"GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted","GITHUB_EVENT_NAME":"workflow_dispatch",
     "GITHUB_REPOSITORY":REPO,"GITHUB_REPOSITORY_ID":"1234370048","GITHUB_REPOSITORY_OWNER":"altsun",
     "GITHUB_REPOSITORY_OWNER_ID":"23631165","GITHUB_ACTOR":"altsun","GITHUB_ACTOR_ID":"23631165",
     "GITHUB_TRIGGERING_ACTOR":"altsun","GITHUB_REF":"refs/heads/main","GITHUB_REF_TYPE":"branch",
     "GITHUB_WORKFLOW_REF":"altsun/relationships/.github/workflows/contributors-reader-pilot.yml@refs/heads/main",
     "GITHUB_RUN_ATTEMPT":"1","GITHUB_SERVER_URL":"https://github.com","GITHUB_API_URL":"https://api.github.com",
     "PILOT_CONFIRM":"approved-one-read-only-observation","GITHUB_SHA":SHA,"GITHUB_WORKFLOW_SHA":SHA,
     "PILOT_CENTRAL_SHA":CENTRAL,"GITHUB_RUN_ID":"123"}


def need(ok,msg):
    if not ok:raise RuntimeError(msg)


def blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()


def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args])


def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def replace(raw,pairs):
    for a,b in pairs:
        need(raw.count(a)==1,"exact profile anchor")
        raw=raw.replace(a,b)
    return raw


def exact_profile(raw,template):
    source=OLD_READER.read_bytes();old_template=OLD_TEMPLATE.read_bytes()
    need(blob(source)=="cdc37db2fcc40b028642774f232d4db046466c3d"
         and blob(old_template)=="95f7682375d4ad239c5f871029b8f40cceb1d923","exact DU V2 source/template")
    expected=replace(source,[(b"Dormant Dependency Updater manual reader.",b"Dormant Relationships manual reader."),
        (b'REPO="altsun/dependency-updater"',b'REPO="altsun/relationships"'),
        (b'RID="1385635242"',b'RID="1234370048"'),
        (b'if __name__=="__main__":\n    sys.exit(main())',
         b'if __name__=="__main__":\n    # Dormant profile example cannot execute directly. Separate reviewed\n    # installation is required for a real fixed Relationships caller.\n    sys.exit(1)')])
    expected_template=replace(old_template,[(b"github.repository == 'altsun/dependency-updater'",b"github.repository == 'altsun/relationships'"),
        (b"github.repository_id == 1385635242",b"github.repository_id == 1234370048"),
        (b"scripts/run-contributors-reader-pilot.py --manual",b"scripts/run-relationships-contributors-reader-pilot.py --manual")])
    need(raw==expected and blob(raw)==PROFILE_BLOB and template==expected_template and blob(template)==TEMPLATE_BLOB,
         "exact static derivation")
    doc=yaml.load(template,Loader=yaml.BaseLoader)
    need(set(doc["on"])=={"workflow_dispatch"} and doc["permissions"]=={"contents":"read","pull-requests":"read"}
         and set(doc["jobs"])=={"observe"} and doc["jobs"]["observe"]["timeout-minutes"]=="3"
         and template.count(b"__REVIEWED_CENTRAL_COMMIT_SHA__")==4
         and not (ROOT/"scripts"/PROFILE).exists(),"dormant exact manual profile")


def profile_module(raw):
    m=types.ModuleType("dormant_profile")
    # Hypothetical eventual installed path: no file installed there.
    m.__file__=str(ROOT/"scripts"/PROFILE)
    exec(compile(raw,"<exact dormant profile>","exec"),m.__dict__)
    return m


def refused(fn,hold):
    try:fn()
    except hold:return True
    return False


def fixture(enroll,raw,*,new=False):
    # Real public unmerged #150 identity is used ONLY in a fictional future
    # merged transcript; it is not an actual historical observation.
    original_row=enroll.row
    def row(n,uid,login,*args,**kwargs):
        if n==999:return original_row(150,84787330,"JuanWithJunJie",*args,**kwargs)
        return original_row(n,uid,login,*args,**kwargs)
    with patch.object(enroll,"row",row):
        return enroll.fixture(raw,new=new)


def worker(q,mods,enroll,raw,token,new=False):
    planner,transport,p2,ns=mods
    sha,entries=fixture(enroll,raw,new=new)
    root="/repos/"+REPO
    known={"ref":"refs/heads/main","node_id":"fixture_main","url":"https://api.github.com/repos/"+REPO+"/git/refs/heads/main",
           "object":{"type":"commit","sha":sha,"url":"https://api.github.com/repos/"+REPO+"/git/commits/"+sha}}
    # P3 outer positive default and final read controls around the actual
    # P2/planner transcript.
    meta=copy.deepcopy(entries[0]);ref=copy.deepcopy(entries[1])
    known=(root+"/git/matching-refs/heads/main",[known])
    entries=[copy.deepcopy(meta),copy.deepcopy(known)]+entries+[copy.deepcopy(known),copy.deepcopy(meta),copy.deepcopy(ref)]
    ex=enroll.Exchange(entries);captured=[]
    original=planner.plan_from_reader
    def witness(*args,**kwargs):
        result=original(*args,**kwargs);captured.append((result[1],result[2]));return result
    def wire(instance,route,timeout,cap):
        need(instance._token.encode("ascii")==token,"exact fictional opaque input")
        return ex(route,timeout,cap)
    with patch.object(q,"modules",return_value=mods),patch.object(transport.HttpsGet,"__call__",wire),patch.object(planner,"plan_from_reader",witness),contextlib.redirect_stdout(io.StringIO()) as out:
        rc=q.main(["--worker"],ENV,io.BytesIO(token))
    text=out.getvalue();r=json.loads(text)
    literal=raw.replace(enroll.START+b"\n"+enroll.END,enroll.START+b"\n"+HYPOTHETICAL+b"\n"+enroll.END)
    expected={"README.md":literal} if new else {}
    need(rc==0 and r["repository"]==REPO and r["repository_id"]==RID and r["status"]==("PROPOSAL_ONLY" if new else "NO_CHANGE")
         and r["read_count"]==len(ex.calls)==len(entries) and captured==[({"README.md":raw},expected)]
         and r["writer_authority"] is False and r["permission_verified"] is False and token.decode() not in text,
         "actual mock worker scope/bytes/no authority")
    need(r["connectivity_only"] is (not new) and r["branch_absence"]==r["competing_open_scope"]==
         ("LIVE_OBSERVED_UNVERIFIED_COMPLETENESS" if new else "NOT_RUN"),"conditional scope")
    need(not new or literal.index(HYPOTHETICAL)<literal.index(b"\n## Contributing and license\n"),"literal section")
    return r


def intent_check(enroll,raw):
    bridge=load("intent",ROOT/"verification/contributors-intent-bridge/bridge.py")
    _,entries=fixture(enroll,raw,new=True)
    # FixtureReads doesn't perform BoundedReads' final metadata/ref checks;
    # prior reviewed bridge reconstructs its own complete transcript.
    reads=[{"route":route,"status":200,"value":value,"link":""} for route,value in entries[:-2]]
    f={"schema":"contributors-planner-synthetic-v1","evidence":"synthetic_only","repository":REPO,
       "event":"workflow_dispatch","ref":"refs/heads/main","sha":SHA,"reads":reads}
    before={"schema":"synthetic-intent-observation-v1","central_sha":bridge.CENTRAL,
            "run_id":11,"attempt":1,"observed_at":1000,"transcript":f}
    fresh={**before,"run_id":12,"observed_at":1010}
    mods=bridge.modules();r,intent=bridge.observe(before,mods)
    literal=raw.replace(enroll.START+b"\n"+enroll.END,enroll.START+b"\n"+HYPOTHETICAL+b"\n"+enroll.END)
    need(intent["repository"]==REPO and intent["repository_id"]==RID and intent["changes"]==[
        {"path":"README.md","old_blob":blob(raw),"new_blob":blob(literal),
         "old_sha256":hashlib.sha256(raw).hexdigest(),"new_sha256":hashlib.sha256(literal).hexdigest()}],"literal intent bytes")
    req={"schema":"synthetic-intent-handoff-v1","before":before,"fresh":fresh,
         "expected":{"receipt_sha256":r["receipt_sha256"],"intent_sha256":r["intent_sha256"]},"now":1020}
    result=bridge.compare(req,mods)
    need(result["status"]=="MATCHED_SYNTHETIC_INTENT_ONLY" and result["writer_authority"] is False
         and result["actual_provider_calls"] is False,"synthetic intent match only")
    for bad in ({**req,"now":1100},{**req,"fresh":dict(fresh,run_id=11)},
                {**req,"expected":{**req["expected"],"intent_sha256":"0"*64}},
                {**req,"fresh":dict(fresh,central_sha=CENTRAL)}):
        need(refused(lambda:bridge.compare(bad,mods),bridge.Hold),"intent negative admitted")


def main():
    rel=Path(sys.argv[1]).resolve()
    need(git(rel,"rev-parse","HEAD").decode().strip()==REL_MAIN,"exact Relationships source")
    raw=git(rel,"show","HEAD:README.md")
    need(blob(raw)=="2922703bcaf2067d84175cd29f4498f3755064d0","exact enrolled README")
    enrollment=rel/"verification/contributors-readme-enrollment/check.py"
    need(blob(enrollment.read_bytes())=="76b3b8491e2ea81595051da9e20d9c21f77039fc","exact existing enrollment fixture")
    enroll=load("enrollment_fixture",enrollment)
    source=(HERE/(PROFILE+".example")).read_bytes();template=(HERE/"manual-workflow.yml.example").read_bytes()
    exact_profile(source,template);q=profile_module(source)
    inactive=subprocess.run([sys.executable,"-I","-B",str(HERE/(PROFILE+".example")),"--manual"],
                            input=b"",stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=5)
    need(inactive.returncode==1 and inactive.stdout==inactive.stderr==b"","direct dormant CLI refuses")
    facts=(("GITHUB_REPOSITORY","altsun/dependency-updater"),("GITHUB_REPOSITORY_ID","1385635242"),
           ("GITHUB_REPOSITORY_OWNER_ID","1"),("GITHUB_ACTOR_ID","1"),("GITHUB_EVENT_NAME","schedule"),
           ("GITHUB_REF","refs/heads/other"),("GITHUB_RUN_ATTEMPT","2"),("PILOT_CONFIRM","no"))
    worlds=fp=fn=admitted=0
    for bits in itertools.product((False,True),repeat=len(facts)):
        env=dict(ENV)
        for bit,(k,v) in zip(bits,facts):
            if bit:env[k]=v
        expected=not any(bits);got=not refused(lambda:q.context(env),q.Hold)
        fp+=int(got and not expected);fn+=int(expected and not got);admitted+=int(got);worlds+=1
    need(worlds==256 and admitted==1 and fp==fn==0,"exact profile truth table")
    class NeverRead:
        def read(self,*a):raise SystemExit("invalid profile read token")
    for env in (dict(ENV,GITHUB_REPOSITORY="altsun/dependency-updater",GITHUB_REPOSITORY_ID="1385635242"),
                dict(ENV,GITHUB_WORKFLOW_REF="altsun/dependency-updater/.github/workflows/contributors-reader-pilot.yml@refs/heads/main"),
                dict(ENV,GITHUB_WORKFLOW_SHA="b"*40),dict(ENV,GITHUB_RUN_ATTEMPT="2")):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc=q.main(["--worker"],env,NeverRead())
        need(rc==1 and json.loads(out.getvalue())["failure_stage"]=="CONTEXT","pre-token context gate")
    mods=q.modules()
    receipts=[worker(q,mods,enroll,raw,t,new=n) for t,n in itertools.product((LEGACY,OPAQUE),(False,True))]
    binding=q.context(ENV)[1]
    need(refused(lambda:q.validate_receipt({**receipts[0],"repository":"altsun/dependency-updater"},binding,synthetic=False),q.Hold),"foreign receipt")
    # Actual parent invocation seam binds the single future fixed script path,
    # never a caller-selected executable; no process or network spawned.
    def supervised(command,env,token,passed):
        need(command[-2:]==[str(ROOT/"scripts"/PROFILE),"--worker"] and token==OPAQUE
             and token.decode() not in json.dumps(command) and passed==binding,"fixed private stdin worker")
        return receipts[2]
    with patch.object(q,"supervise",supervised),contextlib.redirect_stdout(io.StringIO()) as out:
        need(q.main(["--manual"],ENV,io.BytesIO(OPAQUE))==0,"mock parent acceptance")
    need(json.loads(out.getvalue())==receipts[2],"mock parent receipt")
    intent_check(enroll,raw)
    # Candidate source/template regressions must fail exact derivation;
    # targeted real guard omission additionally witnesses the invalid context.
    mutants=0
    for bad_s,bad_t in ((source.replace(b'REPO="altsun/relationships"',b'REPO="altsun/dependency-updater"'),template),
                       (source.replace(b'RID="1234370048"',b'RID="1385635242"'),template),
                       (source.replace(b'MAX_TOKEN=4096',b'MAX_TOKEN=512'),template),
                       (source.replace(b"    sys.exit(1)\n",b"    sys.exit(main())\n"),template),
                       (source,template.replace(b"contents: read",b"contents: write")),
                       (source,template.replace(b"workflow_dispatch:",b"schedule:")),
                       (source,template.replace(PROFILE.encode(),b"run-contributors-reader-pilot.py"))):
        need(refused(lambda:exact_profile(bad_s,bad_t),RuntimeError),"derivation mutant survived");mutants+=1
    anchor=b'need(all(env.get(k)==v for k,v in FIXED.items()),"context")'
    need(source.count(anchor)==1,"scope mutation anchor")
    m=profile_module(source.replace(anchor,b"pass"))
    need(not refused(lambda:m.context(dict(ENV,GITHUB_ACTOR_ID="1")),m.Hold),"scope omission nonvacuity");mutants+=1
    print(json.dumps({"worlds":worlds,"admitted":admitted,"FP":fp,"FN":fn,"pre_token_negatives":4,
          "worker_mocked_NO_CHANGE":2,"worker_mocked_PROPOSAL_ONLY":2,"foreign_receipt_negative":1,
          "mock_parent_positive":1,"direct_dormant_negative":1,"intent_match":1,"intent_negatives":4,"mutants_killed":mutants,"survivors":0,
          "actual_provider_calls":0,"writer_authority":False,"profile_blob":PROFILE_BLOB,"template_blob":TEMPLATE_BLOB,
          "hypothetical_pr_150_only":True},sort_keys=True))


if __name__=="__main__":main()
