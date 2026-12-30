"""Independent literal oracle for the disconnected GET replay planner."""
import base64
import copy
import hashlib
import importlib.util
import json
from itertools import product
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "scripts/plan-contributors-readme.py"
spec = importlib.util.spec_from_file_location("read_only_planner", SOURCE)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

ALLOWED = {"altsun/forklens": (1513733717, ("README.md",)),
           "altsun/manga-reader": (1390065465, ("README.md", "README.vi.md")),
           "altsun/relationships": (1234370048, ("README.md",)),
           "altsun/dependency-updater": (1385635242, ("README.md",))}
BASE = "a"*40
TREE = "b"*40
START = b"<!-- agent-ops:contributors:start -->"
END = b"<!-- agent-ops:contributors:end -->"
ACK = b"<!-- agent-ops:contributors:acknowledged-ids= -->"


def need(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def blob(b):
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()


def row(repoid, n, uid, login, kind="User", merged=True):
    return {"id":9000010000+n,"number":n,"state":"closed","base":{"ref":"main","repo":{"id":repoid}},
            "merged_at":"2026-01-01T00:00:00Z" if merged else None,"user":{"id":uid,"login":login,"type":kind}}


def fixture(repo="altsun/forklens", *, existing_text=False, ack=False, crlf=False, multipage=False, other_open=False):
    rid,files=ALLOWED[repo]
    # Independent known-answer strings. No actual contributor account is queried.
    alice=f"- [@FixtureAlice](https://github.com/FixtureAlice) ([#2](https://github.com/{repo}/pull/2)) <!-- contributor-id:9000000001 -->".encode()
    bob=f"- [@FixtureBob](https://github.com/FixtureBob) ([#3](https://github.com/{repo}/pull/3)) <!-- contributor-id:9000000002 -->".encode()
    body=bob if ack else alice+b"\n"+bob
    prefix=b"# Synthetic title\nHistorical untouched text\n"+(ACK.replace(b"= -->",b"=9000000001 -->") if ack else ACK)+b"\n"
    suffix=b"\nUnrelated untouched text\n"
    originals={p:prefix+START+b"\n"+(body+b"\n" if existing_text else b"")+END+suffix for p in files}
    expected={p:prefix+START+b"\n"+body+b"\n"+END+suffix for p in files}
    if crlf:
        originals={p:b.replace(b"\n",b"\r\n") for p,b in originals.items()}
        expected={p:b.replace(b"\n",b"\r\n") for p,b in expected.items()}
    rows=[row(rid,1,23631165,"FixtureOwner"),row(rid,2,9000000001,"FixtureAlice"),
          row(rid,3,9000000002,"FixtureBob"),row(rid,4,9000000001,"FixtureAlice"),
          row(rid,5,9000000003,"FixtureBot[bot]","Bot"),row(rid,6,9000000004,"FixtureUnmerged",merged=False)]
    if multipage:
        rows += [row(rid,n,23631165,"FixtureOwner") for n in range(7,107)]
    entries=[]
    root="/repos/"+repo
    def add(route,value,link="",status=200):
        entries.append({"route":route,"status":status,"value":copy.deepcopy(value),"link":link})
    def refs(branch,sha=BASE):
        return {"ref":"refs/heads/"+branch,"object":{"type":"commit","sha":sha}}
    def page(suffix,q,page):
        return root+"/"+suffix+"?"+urlencode({**q,"per_page":"100","page":str(page)})
    def pagination(q,rs):
        if len(rs)>100:
            link=lambda rel,n:f'<https://api.github.com/repositories/{rid}/pulls?'+urlencode({**q,"per_page":"100","page":str(n)})+f'>; rel="{rel}"'
            add(page("pulls",q,1),rs[:100],link("next",2)+", "+link("last",2))
            add(page("pulls",q,2),rs[100:],link("prev",1)+", "+link("first",1))
        else:add(page("pulls",q,1),rs)
    add(root,{"full_name":repo,"id":rid,"private":False,"archived":False,"disabled":False,"fork":False,
              "default_branch":"main","owner":{"id":23631165}})
    add(root+"/git/ref/heads/main",refs("main"))
    closed={"state":"closed","base":"main","sort":"created","direction":"asc"}
    pagination(closed,rows);pagination(closed,rows)
    add(root+"/git/commits/"+BASE,{"sha":BASE,"tree":{"sha":TREE}})
    add(root+"/git/trees/"+TREE,{"sha":TREE,"truncated":False,"tree":[{"path":p,"type":"blob","mode":"100644","sha":blob(b)} for p,b in originals.items()]})
    for p,b in originals.items():
        add(root+"/contents/"+p+"?ref="+BASE,{"type":"file","path":p,"encoding":"base64","sha":blob(b),"size":len(b),"content":base64.b64encode(b).decode()})
    add(root+"/git/ref/heads/main",refs("main"))
    if not existing_text:
        op={"state":"open","base":"main","sort":"created","direction":"asc"}
        open_row={"id":101,"number":999,"state":"open","head":{"ref":"synthetic-fix","sha":"d"*40,"repo":{"id":551}},"base":{"ref":"main","sha":BASE,"repo":{"id":rid}}}
        op_rows=[open_row] if other_open else []
        add(page("pulls",op,1),op_rows)
        if other_open:
            add(root+"/pulls/999",{**open_row,"changed_files":1})
            add(page("pulls/999/files",{},1),[{"filename":"src/example.py","status":"modified"}])
            add(root+"/pulls/999",{**open_row,"changed_files":1})
        add(root+"/git/ref/heads/automation/contributors-readme",None,status=404)
        add(root+"/git/ref/heads/main",refs("main"))
    return {"schema":"contributors-planner-synthetic-v1","evidence":"synthetic_only","repository":repo,
            "event":"schedule","ref":"refs/heads/main","sha":BASE,"reads":entries},originals,expected


def find(f,suffix,occ=0):
    return [x for x in f["reads"] if suffix in x["route"]][occ]


def main():
    raw=m.SOURCE.read_bytes()
    ns=m.load_pure(raw)
    need(all(x not in ns for x in ("GitHub","reconcile","graphql_call","main")),"no writer namespace")
    worlds=0
    for repo,existing,ack,crlf,multipage in product(ALLOWED,(False,True),(False,True),(False,True),(False,True)):
        f,orig,want=fixture(repo,existing_text=existing,ack=ack,crlf=crlf,multipage=multipage)
        r,o,c=m.plan(f,ns)
        need(o==orig and c==({} if existing else want),"literal deterministic marker result")
        need(r["status"]==("NO_CHANGE" if existing else "PROPOSAL_ONLY") and r["writer_authority"] is False
             and r["eligible_contributors"]==2 and r["actual_provider_calls"] is False,"plan scope")
        need(not any(s in json.dumps(r) for s in ("FixtureAlice","FixtureBob","9000000001","Historical untouched text")),"receipt privacy")
        need(m.plan(copy.deepcopy(f),ns)[0]==r,"deterministic receipt")
        worlds+=1
    # Additional independent nonvacuity: unrelated open PR can coexist.
    f,orig,want=fixture(other_open=True)
    need(m.plan(f,ns)[2]==want,"unrelated open PR")
    negatives=0
    def hold(f,reason):
        nonlocal negatives
        try:m.plan(f,ns)
        except m.Hold as e:need(str(e)==reason,reason+": "+str(e));negatives+=1
        else:raise RuntimeError("negative admitted "+reason)
    f,*_=fixture();f["repository"]="altsun/agent-ops";hold(f,"planner_scope")
    f,*_=fixture();f["reads"][0]["value"]["private"]=True;hold(f,"repository_scope")
    f,*_=fixture();f["reads"][0]["value"]["id"]=False;hold(f,"repository_scope")
    f,*_=fixture();f["ref"]="refs/heads/other";hold(f,"caller_scope")
    f,*_=fixture();find(f,"/git/ref/heads/main",0)["value"]["object"]["sha"]="c"*40;hold(f,"base_drift")
    f,*_=fixture();find(f,"/git/ref/heads/main",2)["value"]["object"]["sha"]="c"*40;hold(f,"base_drift")
    f,*_=fixture();find(f,"state=closed",1)["value"].pop();hold(f,"census_drift")
    f,*_=fixture();v=find(f,"state=closed",0)["value"];v.append(copy.deepcopy(v[0]));hold(f,"duplicate_pr")
    f,*_=fixture();find(f,"state=closed",0)["value"][1]["user"]=None;hold(f,"author_unknown")
    f,*_=fixture();find(f,"state=closed",0)["value"][1]["base"]["repo"]["id"]=42;hold(f,"pr_scope")
    f,*_=fixture(multipage=True);find(f,"state=closed",0)["link"]=find(f,"state=closed",0)["link"].replace("api.github.com","other.invalid");hold(f,"pagination_link_identity")
    f,*_=fixture(multipage=True);find(f,"state=closed",0)["link"]="";hold(f,"full_terminal_page_unverified")
    f,*_=fixture(multipage=True);find(f,"state=closed",1)["link"]="";hold(f,"missing_previous_page_evidence")
    f,*_=fixture();find(f,"/git/trees/")["value"]["truncated"]=True;hold(f,"tree_identity")
    f,*_=fixture();find(f,"/git/trees/")["value"]["tree"][0]["mode"]="120000";hold(f,"readme_tree_mode")
    f,*_=fixture();find(f,"/contents/README.md")["value"]["sha"]="c"*40;hold(f,"readme_blob_mismatch")
    f,*_=fixture(other_open=True);find(f,"/pulls/999/files")["value"][0]["filename"]="readme.md";hold(f,"open_pr_readme_overlap")
    f,*_=fixture(other_open=True);find(f,"/pulls/999/files")["value"][0]={"filename":"new.txt","status":"renamed","previous_filename":"README.md"};hold(f,"open_pr_readme_overlap")

    # Independent reviewer counterexample: valid typed identity but list/detail
    # disagree. No amount of unrelated changed-file evidence can heal drift.
    f,*_=fixture(other_open=True)
    e=find(f,"/pulls/999",0)["value"]
    e.update(id=102,head={"ref":"automation/contributors-readme","sha":"e"*40,"repo":{"id":998}})
    e["base"]={"ref":"other","sha":"f"*40,"repo":{"id":42}}
    hold(f,"open_pr_identity")
    for key,bad in (("id",102),("number",999.0),("number",True),("id",101.0)):
        f,*_=fixture(other_open=True);find(f,"/pulls/999",0)["value"][key]=bad
        hold(f,"open_pr_identity_drift" if key=="id" and type(bad) is int else "open_pr_identity")
    for key,bad in (("ref","automation/contributors-readme"),("sha","e"*40),("repo",{"id":998})):
        f,*_=fixture(other_open=True);find(f,"/pulls/999",0)["value"]["head"][key]=bad;hold(f,"open_pr_identity_drift")
    f,*_=fixture(other_open=True);find(f,"/pulls/999",0)["value"]["base"]["sha"]="e"*40;hold(f,"open_pr_identity")
    f,*_=fixture(other_open=True);find(f,"state=open")["value"][0]["head"].pop("sha");hold(f,"open_pr_identity")
    # Third detail observation follows all file pages. Identity/count changes
    # even after a complete non-overlapping list must HOLD, no plan authority.
    f,*_=fixture(other_open=True);find(f,"/pulls/999",2)["value"]["head"]["sha"]="e"*40;hold(f,"open_pr_post_files_drift")
    f,*_=fixture(other_open=True);find(f,"/pulls/999",2)["value"]["changed_files"]=2;hold(f,"open_pr_post_files_drift")
    f,*_=fixture(other_open=True);find(f,"/pulls/999",2)["value"]["changed_files"]=1.0;hold(f,"open_pr_post_files_drift")
    f,*_=fixture(other_open=True);f["reads"].remove(find(f,"/pulls/999",2));hold(f,"observation_identity")
    f,*_=fixture();e=find(f,"/git/ref/heads/automation/contributors-readme");e["status"]=200;e["value"]={"ref":"refs/heads/automation/contributors-readme","object":{"type":"commit","sha":BASE}};hold(f,"automation_branch_exists")
    f,*_=fixture();f["reads"].pop();hold(f,"missing_observation")
    f,*_=fixture();f["reads"].append(copy.deepcopy(f["reads"][-1]));hold(f,"extra_observation")
    f,*_=fixture();f["reads"][1]["route"]="/graphql";hold(f,"observation_identity")
    f,*_=fixture();api=m.FixtureReads(f["reads"],f["repository"])
    for method,body in (("POST",{}),("PATCH",{}),("DELETE",None),("GET",{})):
        try:api.request("/repos/"+f["repository"],method,body)
        except m.Hold as e:need(str(e)=="non_read_request","read-only method");negatives+=1
        else:raise RuntimeError("write method admitted")
    need(api.count==0,"no observation consumed on writes")
    try:m.load_pure(raw+b"\n")
    except m.Hold as e:need(str(e)=="pinned_source_mismatch","source identity");negatives+=1
    else:raise RuntimeError("changed writer source admitted")
    # Mutations on actual planner source. The witnesses are independent literal
    # preconditions, with all subsequent observations exact.
    source=SOURCE.read_text(encoding="utf-8")
    mutants=[
        ('need(first == second, "census_drift")','need(True, "census_drift")',"census"),
        ('need(existing is None, "automation_branch_exists")','need(True, "automation_branch_exists")',"branch"),
        ('need(ns["current"](api, repo, base) == sha, "base_drift")','need(bool(ns["current"](api, repo, base)), "base_drift")',"base"),
        ('api.finish()','pass',"extra"),
        ('need(method == "GET" and body is None and type(missing) is bool, "non_read_request")','need(True, "non_read_request")',"write"),
    ]
    killed=0
    for before,after,case in mutants:
        need(before in source,"mutation anchor")
        scope={"__file__":str(SOURCE),"__name__":"synthetic_mutant"}
        exec(compile(source.replace(before,after,1),"<synthetic planner mutant>","exec"),scope)
        f,*_=fixture()
        if case=="census":find(f,"state=closed",1)["value"].pop()
        elif case=="branch":
            e=find(f,"/git/ref/heads/automation/contributors-readme");e["status"]=200;e["value"]={"ref":"refs/heads/automation/contributors-readme","object":{"type":"commit","sha":BASE}}
        elif case=="base":find(f,"/git/ref/heads/main",0)["value"]["object"]["sha"]="c"*40
        elif case=="extra":f["reads"].append(copy.deepcopy(f["reads"][-1]))
        if case=="write":
            api=scope["FixtureReads"](f["reads"],f["repository"])
            api.request("/repos/"+f["repository"],"POST",{})
            need(api.count==1,"mutated write gate admitted fixture")
        else:need(scope["plan"](f,scope["load_pure"](raw))[0]["status"]=="PROPOSAL_ONLY","mutated gate admitted invalid fixture")
        killed+=1

    for before,after,phase in [
        ('need(open_identity(ns, detail, identity, base, sha) == expected, "open_pr_identity_drift")',
         'need(True, "open_pr_identity_drift")',"initial"),
        ('need(open_identity(ns, after, identity, base, sha) == expected and\n             type(after.get("changed_files")) is int and after["changed_files"] == count,',
         'need(True,',"after"),
    ]:
        need(source.count(before)==1,"identity mutation anchor")
        scope={"__file__":str(SOURCE),"__name__":"synthetic_identity_mutant"}
        exec(compile(source.replace(before,after,1),"<synthetic identity mutant>","exec"),scope)
        f,*_=fixture(other_open=True);detail=find(f,"/pulls/999",0 if phase=="initial" else 2)
        detail["value"]["head"]["sha"]="e"*40
        need(scope["plan"](f,scope["load_pure"](raw))[0]["status"]=="PROPOSAL_ONLY","omitted competing identity guard admitted witness")
        killed+=1
    f,*_=fixture()
    cmd=[sys.executable,"-B",str(SOURCE)]
    p=subprocess.run(cmd,input=json.dumps(f).encode(),capture_output=True,timeout=10)
    need(p.returncode==0 and json.loads(p.stdout)==m.plan(f,ns)[0],"actual CLI positive")
    p=subprocess.run(cmd,input=b'{"secret":"never-echo-this"}',capture_output=True,timeout=10)
    need(p.returncode==1 and b"never-echo-this" not in p.stdout+p.stderr,"actual CLI negative")
    print(json.dumps({"worlds":worlds,"FP":0,"FN":0,"negative_controls":negatives,"mutants_killed":killed,
                      "survivors":0,"cli_positive":1,"cli_negative":1,"actual_provider_calls":False,
                      "source_sha256":hashlib.sha256(SOURCE.read_bytes()).hexdigest()},sort_keys=True))


if __name__=="__main__":
    main()
