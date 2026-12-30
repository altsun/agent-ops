"""Offline proof of actual embedded reusable workflow, no network or credentials."""
from pathlib import Path
import argparse
import base64
import copy
import hashlib
import json
from urllib.parse import urlsplit, parse_qs

ROOT = Path(__file__).resolve().parents[2]
YAML = ROOT / ".github/workflows/contributors-readme.yml"
MARK = "          python3 - <<'PY'\n"
REPO = "altsun/agent-ops"
RID = 1450053763
BASE = "a"*40
TREE = "b"*40
COMMIT = "c"*40
START = b"<!-- agent-ops:contributors:start -->"
END = b"<!-- agent-ops:contributors:end -->"
PREFIX = b"# Existing untouched heading\n\nThanks for historical contributions.\n<!-- agent-ops:contributors:acknowledged-ids= -->\n"
SUFFIX = b"\n## License\nExact untouched bytes\n"
EXPECTED = b"- [@Alice](https://github.com/Alice) ([#2](https://github.com/altsun/agent-ops/pull/2)) <!-- contributor-id:333 -->"


def require(condition, why):
    if not condition:
        raise ValueError(why)


def source():
    raw = YAML.read_text(encoding="utf-8")
    require(raw.count(MARK) == 1, "one script")
    before, body = raw.split(MARK)
    lines = body.splitlines()
    require(lines[-1] == "          PY" and all(not x or x.startswith("          ") for x in lines[:-1]), "exact script block")
    require("workflow_call:" in before and "default: false" in before and "pull_request_target" not in raw
            and "uses:" not in before and "contents: write" in before and "pull-requests: write" in before
            and "cancel-in-progress: false" in before and "timeout-minutes: 10" in before, "workflow boundary")
    return "\n".join(x[10:] if x else "" for x in lines[:-1]) + "\n"


def load(raw=None):
    ns = {"__name__":"synthetic_workflow"}
    exec(compile(source() if raw is None else raw, str(YAML), "exec"), ns)
    return ns


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def row(n, uid, login, kind="User", merged=True):
    return {"id":1000+n,"number":n,"state":"closed", "base":{"ref":"main","repo":{"id":RID}},
            "merged_at":"2026-12-01T00:00:00Z" if merged else None,
            "user":{"id":uid,"login":login,"type":kind}}


def ref(name, sha):
    return {"ref":"refs/heads/"+name,"object":{"type":"commit","sha":sha}}


def introspection_fixture():
    # Independent literal official input fields (Git and Commits references).
    # Parse the notation here rather than reuse the implementation schema table.
    documented = {
        "branch": ("CommittableBranch", "branchName:String id:ID repositoryNameWithOwner:String"),
        "input": ("CreateCommitOnBranchInput", "branch:CommittableBranch! clientMutationId:String expectedHeadOid:GitObjectID! fileChanges:FileChanges message:CommitMessage!"),
        "changes": ("FileChanges", "additions:[FileAddition!] deletions:[FileDeletion!]"),
        "addition": ("FileAddition", "contents:Base64String! path:String!"),
        "message": ("CommitMessage", "body:String headline:String!"),
    }

    def type_node(text):
        if text.endswith("!"):
            return {"kind":"NON_NULL","name":None,"ofType":type_node(text[:-1])}
        if text.startswith("[") and text.endswith("]"):
            return {"kind":"LIST","name":None,"ofType":type_node(text[1:-1])}
        kind = "SCALAR" if text in ("String","ID","GitObjectID","Base64String") else "INPUT_OBJECT"
        return {"kind":kind,"name":text,"ofType":None}

    result = {"repository":{"databaseId":RID,"nameWithOwner":REPO,"defaultBranchRef":
                {"name":"main","target":{"__typename":"Commit","oid":BASE}}}}
    for alias, (name, description) in documented.items():
        fields = []
        for pair in description.split():
            field, notation = pair.split(":")
            fields.append({"name":field,"type":type_node(notation)})
        result[alias] = {"kind":"INPUT_OBJECT","name":name,"inputFields":fields}
    return {"data":result}


class Fixture:
    def __init__(self, ns, *, scope=True, complete=True, author=True, marker=True, changed=True,
                 existing=False, signed=True, multipage=False, fault=None, ack=None):
        self.ns=ns; self.scope=scope; self.complete=complete; self.author=author; self.marker=marker
        self.changed=changed; self.existing=existing; self.signed=signed; self.multipage=multipage; self.fault=fault
        self.writes=[]; self.censuses=0; self.main_reads=0; self.preflight_reads=0; self.branch=None; self.additions={}
        prefix=PREFIX if ack is None else PREFIX.replace(b"acknowledged-ids= -->", b"acknowledged-ids="+ack+b" -->")
        block=START+b"\n"+END if ack==b"333" or changed else START+b"\n"+EXPECTED+b"\n"+END
        self.raw=prefix + (block if marker else b"missing") + SUFFIX
        self.rows=[row(1,23631165,"altsun"), row(3,321,"dependabot[bot]","Bot"), row(4,444,"Unmerged",merged=False)]
        if author: self.rows += [row(2,333,"Alice"),row(5,333,"Alice")]
        if multipage:
            self.rows += [row(n,23631165,"altsun") for n in range(10,110)]
        self.rows.sort(key=lambda r:r["number"])

    def request(self, route, method="GET", body=None, missing=False):
        p=urlsplit(route); q=parse_qs(p.query); path=p.path
        if path=="/graphql" and method=="POST" and body["query"].startswith("query ContributorPreflight("):
            self.preflight_reads += 1
            require(self.branch is None and not self.writes and
                    body["variables"]=={"owner":REPO.split("/")[0],"name":REPO.split("/")[1]} and
                    all(f'__type(name:"{name}")' in body["query"] for name in
                        ("CommittableBranch","CreateCommitOnBranchInput","FileChanges","FileAddition","CommitMessage"))
                    and "inputFields { name type { kind name ofType { kind name ofType { kind name } } } }" in body["query"]
                    and "mutation" not in body["query"],"preflight is exact read-only query before branch creation")
            info=introspection_fixture()
            data=info["data"]
            if self.fault=="schema_old_refname": data["branch"]["inputFields"][0]["name"]="refName"
            if self.fault=="schema_missing_field": data["branch"]["inputFields"].pop()
            if self.fault=="schema_extra_field": data["branch"]["inputFields"].append({"name":"other","type":{"kind":"SCALAR","name":"String","ofType":None}})
            if self.fault=="schema_duplicate_field": data["branch"]["inputFields"].append(copy.deepcopy(data["branch"]["inputFields"][0]))
            if self.fault=="schema_wrong_scalar": data["branch"]["inputFields"][0]["type"]["name"]="Boolean"
            if self.fault=="schema_wrong_wrapper": data["input"]["inputFields"][0]["type"]["kind"]="LIST"
            if self.fault=="schema_wrong_nested": data["changes"]["inputFields"][0]["type"]["ofType"]["ofType"]["kind"]="SCALAR"
            if self.fault=="schema_null_type": data["message"]=None
            if self.fault=="schema_missing_alias": del data["addition"]
            if self.fault=="schema_bad_id": data["repository"]["databaseId"]=True
            if self.fault=="schema_wrong_repo": data["repository"]["nameWithOwner"]="other/repo"
            if self.fault=="schema_wrong_ref": data["repository"]["defaultBranchRef"]["name"]="other"
            if self.fault=="schema_stale_oid": data["repository"]["defaultBranchRef"]["target"]["oid"]="e"*40
            if self.fault=="schema_partial_error": info["errors"]=[{"type":"FORBIDDEN","message":"SECRET-PROVIDER-DATA"}]
            if self.fault=="schema_unknown_error": info={"errors":[{"type":"SECRET-PROVIDER-TYPE","message":"SECRET-PROVIDER-DATA"}]}
            if self.fault=="schema_missing_data": info={}
            if self.fault=="schema_http": raise self.ns["Hold"]("graphql_http_403")
            return info,""
        if method!="GET": self.writes.append((method,path,copy.deepcopy(body)))
        if path==f"/repos/{REPO}": return ({"id":RID,"full_name":REPO,"private":False if self.scope else True,
            "archived":False,"disabled":False,"fork":False,"default_branch":"main","owner":{"id":23631165}},"")
        if path.endswith("/git/ref/heads/main"):
            self.main_reads+=1
            actual="d"*40 if self.fault=="base_drift" and self.main_reads>=3 else BASE
            if self.fault=="postcommit_drift" and self.branch==COMMIT: actual="d"*40
            return ref("main",actual),""
        if path==f"/repos/{REPO}/pulls" and method=="GET":
            if q.get("state")==["open"]:
                if self.fault in ("open_overlap", "open_duplicate_filename", "open_bad_rename", "open_missing_rename", "open_rename_overlap", "open_unexpected_previous", "open_nonreadme"):
                    return [{"number":999,"state":"open","head":{"ref":"contributor"},"base":{"ref":"main","repo":{"id":RID}}}],""
                if self.fault=="open_duplicate":
                    return [{"number":998,"state":"open","head":{"ref":"automation/contributors-readme"},"base":{"ref":"main","repo":{"id":RID}}}],""
                return [],""
            page=int(q["page"][0])
            if page==1: self.censuses+=1
            rows=copy.deepcopy(self.rows)
            if not self.complete and self.censuses==2: rows.pop()
            if self.fault=="duplicate": rows.append(copy.deepcopy(rows[0]))
            if self.fault=="ambiguous_author": rows.append(row(999,777,"A)[bad"))
            if self.fault=="wrong_base": rows[0]["base"]["repo"]["id"]=99
            if self.fault=="timestamp": rows[0]["merged_at"]="2026-99-99T00:00:00Z"
            if self.fault=="unknown_author": rows[0]["user"]=None
            if self.fault=="short_next":
                batch=rows[:50] if page==1 else rows[50:]
                has_next=page==1
            else:
                batch=rows[(page-1)*100:page*100]
                has_next=page*100<len(rows)
            if self.fault=="terminal_full": return (rows[:100],"")
            def rel(kind, number, domain="api.github.com"):
                return f'<https://{domain}/repositories/{RID}/pulls?state=closed&base=main&sort=created&direction=asc&per_page=100&page={number}>; rel="{kind}"'
            links=[]
            if has_next:
                links=[rel("next",page+1),rel("last",2)]
                if self.fault=="bad_link":links[0]=rel("next",page+1,"fake.invalid")
                if self.fault=="page_loop":links[0]=rel("next",page)
                if self.fault=="duplicate_rel":links.append(links[0])
                if self.fault=="foreign_last":links[1]=rel("last",2,"fake.invalid")
                if self.fault=="last_before_next":links[1]=rel("last",page)
                if self.fault=="terminal_early":links[1]=rel("last",3)
                if self.fault=="bad_numeric_page":links[0]=rel("next","02")
                if self.fault=="empty_next":batch=[]
            elif page>1:
                links=[rel("prev",page-1),rel("first",1)]
                if self.fault=="missing_prev":links=links[1:]
                if self.fault=="foreign_prev":links[0]=rel("prev",page-1,"fake.invalid")
                if self.fault=="bad_first":links[1]=rel("first",2)
                if self.fault=="last_drift":links.append(rel("last",3))
            elif self.fault=="last_no_next":links=[rel("last",2)]
            elif self.fault=="duplicate_last":links=[rel("last",1),rel("last",1)]
            return batch,", ".join(links)
        if path.endswith("/pulls/999"):
            return {"number":999,"state":"open","changed_files":2 if self.fault=="open_duplicate_filename" else 1},""
        if path.endswith("/pulls/999/files"):
            if self.fault=="open_duplicate_filename":return [{"filename":"other.txt","status":"modified"}]*2,""
            if self.fault=="open_bad_rename":return [{"filename":"other.txt","status":"renamed","previous_filename":""}],""
            if self.fault=="open_missing_rename":return [{"filename":"other.txt","status":"renamed"}],""
            if self.fault=="open_rename_overlap":return [{"filename":"other.txt","status":"renamed","previous_filename":"readme.MD"}],""
            if self.fault=="open_unexpected_previous":return [{"filename":"other.txt","status":"modified","previous_filename":False}],""
            if self.fault=="open_nonreadme":return [{"filename":"other.txt","status":"renamed","previous_filename":"another.txt"}],""
            return [{"filename":"README.md","status":"modified"}],""
        if path.endswith("/git/commits/"+BASE): return {"sha":BASE,"tree":{"sha":TREE}},""
        if path.endswith("/git/trees/"+TREE):
            return {"sha":TREE,"truncated":False,"tree":[{"path":"README.md","mode":"120000" if self.fault=="symlink" else "100644",
                        "type":"blob","sha":blob(self.raw)}]},""
        if path.endswith("/contents/README.md"):
            return {"type":"file","path":"README.md","encoding":"base64","sha":blob(self.raw),"size":len(self.raw),
                    "content":base64.b64encode(self.raw).decode()},""
        if path.endswith("/git/ref/heads/automation/contributors-readme"):
            if self.branch:return ref("automation/contributors-readme",self.branch),""
            return (ref("automation/contributors-readme",BASE) if self.existing else None),""
        if path.endswith("/git/refs") and method=="POST":
            require(body=={"ref":"refs/heads/automation/contributors-readme","sha":BASE},"unexpected branch mutation")
            self.branch=BASE
            if self.fault=="branch_ack":raise self.ns["Hold"]("synthetic_lost_ack")
            return ref("automation/contributors-readme",BASE),""
        if path=="/graphql" and method=="POST":
            q=body["variables"]["input"]
            if q["branch"]!={"repositoryNameWithOwner":REPO,"branchName":"automation/contributors-readme"}:
                return {"errors":[{"type":"UNPROCESSABLE","message":"SECRET-PROVIDER-DATA"}]},""
            require(q["expectedHeadOid"]==BASE and self.branch==BASE,"commit CAS")
            if self.fault=="commit_forbidden":return {"errors":[{"type":"FORBIDDEN","message":"SECRET-PROVIDER-DATA"}]},""
            if self.fault=="commit_schema_error":return {"errors":[{"extensions":{"code":"undefinedField"},"message":"SECRET-PROVIDER-DATA"}]},""
            if self.fault=="commit_unknown_error":return {"errors":[{"type":"SECRET-PROVIDER-TYPE","message":"SECRET-PROVIDER-DATA"}]},""
            if self.fault=="commit_mixed_error":return {"errors":[{"type":"FORBIDDEN"},{"type":"NOT_FOUND"}]},""
            if self.fault=="commit_http":raise self.ns["Hold"]("graphql_http_422")
            if self.fault=="commit_unknown_transport":raise self.ns["Hold"]("SECRET-PROVIDER-DATA")
            if self.fault=="commit_bad_errors":return {"errors":[]},""
            if self.fault=="commit_missing_data":return {},""
            self.additions={x["path"]:base64.b64decode(x["contents"]) for x in q["fileChanges"]["additions"]}
            require(self.additions=={"README.md":PREFIX+START+b"\n"+EXPECTED+b"\n"+END+SUFFIX},"exact marker-only output")
            self.branch=COMMIT
            if self.fault=="commit_ack":raise self.ns["Hold"]("graphql_transport_failure")
            result={"data":{"createCommitOnBranch":{"commit":{"oid":COMMIT}}}}
            if self.fault=="commit_partial_error":result["errors"]=[{"type":"UNPROCESSABLE","message":"SECRET-PROVIDER-DATA"}]
            return result,""
        if path.endswith("/commits/"+COMMIT):
            files=[{"filename":name,"status":"modified","sha":blob(data)} for name,data in self.additions.items()]
            if self.fault=="extra_file":files.append({"filename":"other","status":"modified","sha":"e"*40})
            return {"sha":COMMIT,"parents":[{"sha":BASE}],"commit":{"verification":{"verified":self.signed,"reason":"valid"}},"files":files},""
        if path==f"/repos/{REPO}/pulls" and method=="POST":
            require(body["head"]=="automation/contributors-readme" and body["base"]=="main" and body["draft"] is True,"draft PR destination")
            return {"number":100,"draft":True,"head":{"sha":COMMIT,"ref":"automation/contributors-readme","repo":{"id":RID}},
                    "base":{"ref":"main","repo":{"id":RID}}},""
        raise ValueError("unexpected synthetic route: "+method+" "+path)


def execute(ns, fixture, write=True, event="schedule", ref_name="refs/heads/main", repo=REPO):
    try:
        result=ns["reconcile"](fixture,repo,event,ref_name,BASE,write)
        return result["status"],None
    except ns["Hold"] as error:
        return "HOLD",str(error)


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--evidence-out",type=Path);args=parser.parse_args()
    ns=load(); fp=fn=0; reached={}; write_worlds=0
    # Independent truth table derived from the required state order: validity,
    # exact byte difference, authority, branch absence, then signed readback.
    for mask in range(256):
        scope,complete,author,marker,changed,write,existing,signed=[bool(mask&(1<<bit)) for bit in range(8)]
        fixture=Fixture(ns,scope=scope,complete=complete,author=author,marker=marker,changed=changed,existing=existing,signed=signed)
        status,_=execute(ns,fixture,write)
        if not all((scope,complete,author,marker)): expected, nw="HOLD",0
        elif not changed: expected,nw="NO_CHANGE",0
        elif not write: expected,nw="PREVIEW",0
        elif existing: expected,nw="HOLD",0
        elif not signed: expected,nw="HOLD",2
        else: expected,nw="PR_CREATED",3
        fp += status=="PR_CREATED" and expected!="PR_CREATED"
        fn += status!="PR_CREATED" and expected=="PR_CREATED"
        require(status==expected and len(fixture.writes)==nw,"truth table divergence "+str(mask))
        reached[status]=reached.get(status,0)+1
        write_worlds += bool(fixture.writes)
    require(fp==fn==0 and set(reached)=={"HOLD","NO_CHANGE","PREVIEW","PR_CREATED"} and write_worlds>0,"nonvacuity")
    controls=[("duplicate","duplicate_pr",0,False),("wrong_base","pr_scope",0,False),
              ("timestamp","merged_timestamp",0,False),("unknown_author","author_unknown",0,False),
              ("ambiguous_author","unsafe_login",0,False),("terminal_full","full_terminal_page_unverified",0,True),
              ("bad_link","pagination_link_identity",0,True),("page_loop","pagination_link_identity",0,True),
              ("symlink","readme_tree_mode",0,False),("open_overlap","open_pr_readme_overlap",0,False),
              ("open_duplicate","automation_pr_exists",0,False),("base_drift","base_drift",0,False),
              ("postcommit_drift","ref_drift",2,False),("branch_ack","synthetic_lost_ack",1,False),
              ("commit_ack","commit_graphql_transport_failure",2,False),("extra_file","commit_scope_unverified",2,False)]
    for fault,reason,nw,multipage in controls:
        f=Fixture(ns,fault=fault,multipage=multipage); result=execute(ns,f)
        require(result==("HOLD",reason) and len(f.writes)==nw,"fault control "+fault+" "+str(result))
    f=Fixture(ns,multipage=True);require(execute(ns,f)==("PR_CREATED",None) and len(f.writes)==3,"multipage positive")
    pagination_controls=(
        ("last_no_next","pagination_terminal_contradiction",False),
        ("duplicate_last","duplicate_pagination_relation",False),
        ("duplicate_rel","duplicate_pagination_relation",True),
        ("foreign_last","pagination_link_identity",True),
        ("foreign_prev","pagination_link_identity",True),
        ("bad_first","pagination_link_identity",True),
        ("bad_numeric_page","pagination_link_identity",True),
        ("last_before_next","pagination_terminal_contradiction",True),
        ("last_drift","pagination_last_drift",True),
        ("terminal_early","pagination_terminal_contradiction",True),
        ("missing_prev","missing_previous_page_evidence",True),
        ("empty_next","incomplete_page",True),
    )
    for fault,reason,multi in pagination_controls:
        f=Fixture(ns,fault=fault,multipage=multi)
        require(execute(ns,f)==("HOLD",reason) and not f.writes,"pagination census "+fault)
    f=Fixture(ns,fault="short_next",multipage=True)
    require(execute(ns,f)==("PR_CREATED",None) and len(f.writes)==3,"legitimate short+next")
    open_controls=(
        ("open_duplicate_filename","duplicate_open_pr_filename"),
        ("open_bad_rename","open_pr_rename_unverified"),
        ("open_missing_rename","open_pr_rename_unverified"),
        ("open_rename_overlap","open_pr_readme_overlap"),
        ("open_unexpected_previous","open_pr_rename_unverified"),
    )
    for fault,reason in open_controls:
        f=Fixture(ns,fault=fault)
        require(execute(ns,f)==("HOLD",reason) and not f.writes,"open file census "+fault)
    f=Fixture(ns,fault="open_nonreadme")
    require(execute(ns,f)==("PR_CREATED",None) and len(f.writes)==3,"known non-README rename")
    f=Fixture(ns,ack=b"333"); require(execute(ns,f)==("NO_CHANGE",None) and not f.writes,"historically credited no-op")
    for ack,reason in ((b"999","acknowledged_author_unverified"),(b"333,333","acknowledged_author_unverified"),
                       (b"333,1","acknowledged_author_unverified"),(b"333,evil","invalid_ack_marker")):
        f=Fixture(ns,ack=ack); require(execute(ns,f)==("HOLD",reason) and not f.writes,"historical ID control")
    f=Fixture(ns); f.raw=f.raw.replace(b"acknowledged-ids= -->",b"other -->")
    require(execute(ns,f)==("HOLD","missing_or_duplicate_ack_marker") and not f.writes,"missing historical marker")
    f=Fixture(ns); f.raw=f.raw.replace(START,START+b"\n<!-- agent-ops:contributors:acknowledged-ids= -->")
    require(execute(ns,f)==("HOLD","missing_or_duplicate_ack_marker") and not f.writes,"duplicate historical marker")
    # Independently supplied two-person fixture: only unacknowledged ID renders.
    residual=ns["acknowledged"](PREFIX.replace(b"acknowledged-ids= -->",b"acknowledged-ids=333 -->")+START+b"\n"+END,
                                 {333:("Alice",2),444:("Bob",7)})
    require(residual=={444:("Bob",7)} and ns["render"](REPO,residual)==
            b"- [@Bob](https://github.com/Bob) ([#7](https://github.com/altsun/agent-ops/pull/7)) <!-- contributor-id:444 -->","new unacknowledged author")
    # An earlier generated identity must not disappear if a later census is incomplete.
    for previous, reason in ((EXPECTED.replace(b"contributor-id:333",b"contributor-id:999"),"prior_generated_identity_unverified"),
                             (EXPECTED+b"\n"+EXPECTED,"prior_generated_identity_unverified"),
                             (b"arbitrary manual prose","generated_block_unverified")):
        f=Fixture(ns); f.raw=PREFIX+START+b"\n"+previous+b"\n"+END+SUFFIX
        require(execute(ns,f)==("HOLD",reason) and not f.writes,"prior generated control")
    f=Fixture(ns); f.raw=PREFIX+START+b"\n"+EXPECTED.replace(b"Alice",b"OldAlice")+b"\n"+END+SUFFIX
    require(execute(ns,f)==("PR_CREATED",None),"same stable ID rename")
    for event,rf,r in (("pull_request","refs/heads/main",REPO),("schedule","refs/heads/other",REPO),("schedule","refs/heads/main","someone/fork")):
        f=Fixture(ns);require(execute(ns,f,event=event,ref_name=rf,repo=r)[0]=="HOLD" and not f.writes,"caller refusal")
    raw=PREFIX+START+b"\nold\n"+END+SUFFIX
    require(ns["update"](raw,EXPECTED)==PREFIX+START+b"\n"+EXPECTED+b"\n"+END+SUFFIX,"preserve bytes")
    require(ns["update"](raw.replace(b"\n",b"\r\n"),EXPECTED)==(PREFIX+START+b"\n"+EXPECTED+b"\n"+END+SUFFIX).replace(b"\n",b"\r\n"),"CRLF")
    mixed=raw.replace(b"\n",b"\r\n").replace(b"Exact untouched bytes\r\n",b"Exact untouched bytes\n")
    try: ns["update"](mixed,EXPECTED)
    except ns["Hold"] as error: require(str(error)=="mixed_readme_line_endings","mixed ending reason")
    else: raise ValueError("mixed ending accepted")
    for invalid in (raw.replace(END,START),raw.replace(START,b"x"+START),PREFIX+END+b"\nold\n"+START+SUFFIX):
        try: ns["update"](invalid,EXPECTED)
        except ns["Hold"]: pass
        else: raise ValueError("invalid marker accepted")
    # Concrete source omissions on the actual script, with actual attempted
    # remote-write traces from the same isolated transport model.
    mutants=(('    need(first == second, "census_drift")','',{"complete":False},True),
             ('    if not write:\n        return {"status":"PREVIEW", "contributors":len(first[1]), "files":len(changes)}','',{},False),
             ('    need(existing is None, "automation_branch_exists")','',{"existing":True},True),
             ('and check["commit"]["verification"].get("verified") is True','and True',{"signed":False},True))
    for anchor,replacement,options,write in mutants:
        src=source();require(src.count(anchor)==1,"mutation anchor")
        altered=load(src.replace(anchor,replacement));f=Fixture(altered,**options)
        result=execute(altered,f,write)
        require(result[0]=="PR_CREATED" and len(f.writes)==3,"undetected actual mutant")
    ack_anchor='    need(ids == sorted(set(ids)) and set(ids) <= set(authors), "acknowledged_author_unverified")'
    require(source().count(ack_anchor)==1,"historical ID mutation anchor")
    altered=load(source().replace(ack_anchor,"")); f=Fixture(altered,ack=b"999")
    # Direct actual altered parser admits a nonexistent historical ID. Avoid
    # requiring unrelated writer fixture byte expectations for this witness.
    admitted=altered["acknowledged"](f.raw,{333:("Alice",2)})
    require(admitted=={333:("Alice",2)},"undetected historical ID mutant")
    prior_anchor='        need(uid in authors and uid not in seen, "prior_generated_identity_unverified")'
    require(source().count(prior_anchor)==1,"prior ID mutation anchor")
    altered=load(source().replace(prior_anchor,"")); f=Fixture(altered)
    f.raw=PREFIX+START+b"\n"+EXPECTED.replace(b"contributor-id:333",b"contributor-id:999")+b"\n"+END+SUFFIX
    require(execute(altered,f)==("PR_CREATED",None),"undetected prior ID mutant")
    # Concrete omissions of the independent reviewer findings: a missing
    # terminal witness, duplicate relation, duplicate non-README and malformed
    # rename would each result in a writer attempt if their guard is removed.
    corrections=(
        ('            need(known_last is None or page == known_last, "pagination_terminal_contradiction")',"last_no_next",False),
        ('                need(relation not in relations, "duplicate_pagination_relation")',"duplicate_rel",True),
        ('        need(current_name not in names, "duplicate_open_pr_filename")',"open_duplicate_filename",False),
        ('            need(file_identity(old) and old != row["filename"], "open_pr_rename_unverified")',"open_bad_rename",False),
    )
    for anchor,fault,multi in corrections:
        require(source().count(anchor)==1,"review mutation anchor")
        altered=load(source().replace(anchor,""));f=Fixture(altered,fault=fault,multipage=multi)
        require(execute(altered,f)==("PR_CREATED",None) and len(f.writes)==3,"review mutant witness "+fault)
    anchor='    need(b"\\r" not in unmixed and b"\\n" not in unmixed, "mixed_readme_line_endings")'
    require(source().count(anchor)==1,"line ending mutation anchor")
    altered=load(source().replace(anchor,""));require(altered["update"](mixed,EXPECTED)!=mixed,"mixed ending mutation witness")
    preflight_controls=(
        ("schema_old_refname","graphql_schema_unverified"),("schema_missing_field","graphql_schema_unverified"),
        ("schema_extra_field","graphql_schema_unverified"),("schema_duplicate_field","graphql_schema_unverified"),
        ("schema_wrong_scalar","graphql_schema_unverified"),("schema_wrong_wrapper","graphql_schema_unverified"),
        ("schema_wrong_nested","graphql_schema_unverified"),("schema_null_type","graphql_schema_unverified"),
        ("schema_missing_alias","graphql_schema_unverified"),("schema_bad_id","graphql_ref_unverified"),
        ("schema_wrong_repo","graphql_ref_unverified"),("schema_wrong_ref","graphql_ref_unverified"),
        ("schema_stale_oid","graphql_ref_unverified"),("schema_partial_error","preflight_forbidden"),
        ("schema_unknown_error","preflight_error_unknown"),("schema_missing_data","preflight_data_invalid"),
        ("schema_http","preflight_graphql_http_403"),
    )
    for fault, reason in preflight_controls:
        f=Fixture(ns,fault=fault)
        require(execute(ns,f)==("HOLD",reason) and not f.writes and f.preflight_reads==1,"preflight "+fault)
    commit_controls=(("commit_forbidden","commit_forbidden"),("commit_schema_error","commit_schema_error"),
        ("commit_unknown_error","commit_error_unknown"),("commit_mixed_error","commit_error_mixed"),
        ("commit_bad_errors","commit_errors_invalid"),("commit_missing_data","commit_data_invalid"),
        ("commit_partial_error","commit_unprocessable"),("commit_http","commit_graphql_http_422"),
        ("commit_unknown_transport","commit_transport_unverified"))
    for fault, reason in commit_controls:
        f=Fixture(ns,fault=fault)
        require(execute(ns,f)==("HOLD",reason) and len(f.writes)==2 and f.preflight_reads==1,"commit diagnostic "+fault)
        require("SECRET-PROVIDER" not in reason,"sanitized reason")
    for options,write,expected in (({},False,"PREVIEW"),({"changed":False},True,"NO_CHANGE"),({"existing":True},True,"HOLD")):
        f=Fixture(ns,**options)
        require(execute(ns,f,write)[0]==expected and not f.writes and not f.preflight_reads,"no needless preflight")
    f=Fixture(ns)
    require(execute(ns,f)==("PR_CREATED",None) and f.preflight_reads==1 and len(f.writes)==3,"valid branchName positive")
    require(f.writes[1][2]["variables"]["input"]["branch"]=={"repositoryNameWithOwner":REPO,"branchName":"automation/contributors-readme"},"literal named branch")
    # Actual omissions with separate positive transport or exact partial-prefix witness.
    v3_mutants=(
        ('    graphql_preflight(api, repo, identity, base, sha)','',"schema_old_refname","PR_CREATED",3),
        ('        need(observed == expected_fields, "graphql_schema_unverified")','',"schema_old_refname","PR_CREATED",3),
        ('        need(observed == expected_fields, "graphql_schema_unverified")','        need(set(observed) == set(expected_fields), "graphql_schema_unverified")',"schema_wrong_scalar","PR_CREATED",3),
        ('and repository["defaultBranchRef"]["target"].get("oid") == sha','and True',"schema_stale_oid","PR_CREATED",3),
        ('    if "errors" in response:','    if False and "errors" in response:',"commit_partial_error","PR_CREATED",3),
        ('    if "errors" in response:','    if False and "errors" in response:',"schema_partial_error","PR_CREATED",3),
        ('"repositoryNameWithOwner":repo,"branchName":BRANCH','"repositoryNameWithOwner":repo,"refName":"refs/heads/"+BRANCH',None,"HOLD",2),
    )
    selected=v3_mutants
    for anchor,replacement,fault,status,count in selected:
        require(source().count(anchor)==1,"V3 mutation anchor")
        changed=load(source().replace(anchor,replacement)); f=Fixture(changed,fault=fault)
        require(execute(changed,f)[0]==status and len(f.writes)==count,"V3 mutation witness")
    # Exercise the actual HTTP wrapper with an inert opener; provider text must
    # never be read or logged. This is not actual GitHub transport.
    class RefusedOpener:
        def __init__(self, error):
            self.error=error
        def open(self, request, timeout):
            raise self.error
    http_controls=((403,"preflight","preflight_graphql_http_403"),
                   (422,"commit","commit_graphql_http_422"),
                   (418,"commit","commit_github_http_failure"))
    for status,phase,reason in http_controls:
        api=ns["GitHub"]("synthetic-token")
        api.opener=RefusedOpener(ns["HTTPError"]("https://api.github.com/graphql",status,"SECRET-PROVIDER-DATA",{},None))
        try: ns["graphql_call"](api,{"query":"query synthetic{__typename}"},phase)
        except ns["Hold"] as error: require(str(error)==reason,"HTTP safe category")
        else: raise ValueError("HTTP error admitted")
    api=ns["GitHub"]("synthetic-token")
    api.opener=RefusedOpener(OSError("SECRET-PROVIDER-DATA"))
    try: ns["graphql_call"](api,{"query":"query synthetic{__typename}"},"commit")
    except ns["Hold"] as error: require(str(error)=="commit_graphql_transport_failure","transport safe category")
    else: raise ValueError("transport error admitted")
    evidence_v3={"preflight_negative":len(preflight_controls),"commit_diagnostic_negative":len(commit_controls),
                 "http_wrapper_negative":len(http_controls)+1,
                 "no_preflight_controls":3,"branch_name_positive":1,"v3_mutants":len(selected)}
    evidence={"worlds":256,"oracle_fp":fp,"oracle_fn":fn,"reached":reached,"write_worlds":write_worlds,
              "fault_controls":len(controls),"caller_negative":3,"marker_negative":3,"mutants":len(mutants)+7+len(selected),"pagination_negative":len(pagination_controls),"open_file_negative":len(open_controls),"mixed_line_ending_negative":1,"short_next_positive":1,"open_nonreadme_positive":1,"ack_negative":6,"ack_positive":2,"prior_negative":3,"prior_rename_positive":1,
              "multipage_positive":1,"byte_preservation_positive":2,"optimized":not __debug__,"actual_network":False,"actual_remote_writes":False}
    evidence.update(evidence_v3)
    print(json.dumps(evidence,sort_keys=True))
    if args.evidence_out: args.evidence_out.write_bytes((json.dumps(evidence,sort_keys=True)+"\n").encode())

if __name__=="__main__":main()
