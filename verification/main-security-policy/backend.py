"""Actual bounded backend source; inactive caller pending explicit pilot approval."""
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
import time
from pathlib import Path

import admission as p
import hosted as h
import wrapper as w

REPO_ID="1513733717"
OWNER_ID="23631165"
PILOT_BASE="1540c3d301f877e0c0350b695c43910042d6faa3"
ACTIVATION="approved-one-public-main-pilot"


def project(env):
    """Read only selected trusted GitHub runner variables, never webhook."""
    def value(k):
        v=env.get(k)
        if type(v) is not str or not 0<len(v)<=256:
            raise w.Unverified("event_projection")
        return v
    def boolean(k):
        v=value(k)
        if v not in ("true","false"):
            raise w.Unverified("event_projection")
        return v=="true"
    def integer(k):
        v=value(k)
        if re.fullmatch(r"[1-9][0-9]{0,15}",v) is None:
            raise w.Unverified("event_projection")
        return int(v)
    try:
        if (value("GITHUB_REPOSITORY_ID")!=REPO_ID or value("GITHUB_REPOSITORY_OWNER_ID")!=OWNER_ID
                or value("SAST_VISIBILITY")!="public" or value("SAST_ACTIVATION")!=ACTIVATION
                or value("SAST_BEFORE")!=PILOT_BASE or value("RUNNER_ARCH")!="X64"):
            return None
        d={"scope":"synthetic-hosted-event","repository":value("GITHUB_REPOSITORY"),
           "owner":value("GITHUB_REPOSITORY_OWNER"),"event":value("GITHUB_EVENT_NAME"),
           "ref":value("GITHUB_REF"),"default_branch":value("SAST_DEFAULT_BRANCH"),
           "private":boolean("SAST_PRIVATE"),"fork":boolean("SAST_FORK"),
           "archived":boolean("SAST_ARCHIVED"),"created":boolean("SAST_CREATED"),
           "deleted":boolean("SAST_DELETED"),"forced":boolean("SAST_FORCED"),
           "before":value("SAST_BEFORE"),"after":value("SAST_AFTER"),"sha":value("GITHUB_SHA"),
           "actions":boolean("GITHUB_ACTIONS"),"runner_os":value("RUNNER_OS"),
           "runner_environment":value("RUNNER_ENVIRONMENT"),
           "permissions":{"contents":"read"},"run_id":integer("GITHUB_RUN_ID"),
           "attempt":integer("GITHUB_RUN_ATTEMPT")}
        raw=json.dumps(d,separators=(",",":")).encode("utf-8")
        return raw if h.gate(raw) is not None else None
    except (w.Unverified,ValueError):
        return None


NAME=re.compile(r"altsun-sast-[1-9][0-9]{0,15}-1-[0-9a-f]{12}(?:-fixture)?\Z")
INSPECT_FORMAT='{{.Id}} {{.Name}} {{index .Config.Labels "org.altsun.sast.run"}} {{.Config.Image}}'


def allowed(argv):
    """Exact bounded Docker grammar, not a general Docker/shell proxy."""
    if type(argv) is not list or len(argv)<2 or argv[0]!="docker" or any(type(x) is not str or "\0" in x for x in argv):
        return False
    if argv==["docker","image","inspect","--format","{{json .RepoDigests}}",p.IMAGE]:
        return True
    if len(argv)==8 and argv[:5]==["docker","ps","--all","--no-trunc","--filter"] and argv[6:]==["--format","{{.ID}}"]:
        pattern=argv[5]
        return pattern.startswith("name=^/") and pattern.endswith("$") and NAME.fullmatch(pattern[7:-1]) is not None
    if argv[1]=="create" and len(argv)>6 and argv[2]=="--name" and NAME.fullmatch(argv[3]) and argv[4:6]==["--label","org.altsun.sast.run="+argv[3]]:
        mounts=[v for v in argv[6:] if v.startswith("type=bind,src=") and v.endswith(",dst=/src,readonly")]
        if len(mounts)!=1:
            return False
        root=mounts[0][len("type=bind,src="):-len(",dst=/src,readonly")]
        return w.canonical_mount(root) and argv[6:]==w._argv(root)[3:]
    if len(argv)==6 and argv[:4]==["docker","container","inspect","--format"]:
        return argv[4] in (INSPECT_FORMAT,"{{.State.Running}}") and h.CID.fullmatch(argv[5]) is not None
    if len(argv)==4 and argv[:3]==["docker","start","--attach"]:
        return h.CID.fullmatch(argv[3]) is not None
    if len(argv)==5 and argv[:4]==["docker","stop","--time","3"]:
        return h.CID.fullmatch(argv[4]) is not None
    if len(argv)==3 and argv[:2]==["docker","rm"]:
        return h.CID.fullmatch(argv[2]) is not None
    return False


class Backend:
    """Trusted argv dispatcher. Prefix replacement is a test seam only."""
    def __init__(self,prefix,env,*,test_timeout=None):
        self.prefix=tuple(prefix); self.env=dict(env); self.test_timeout=test_timeout
        self.deadline=time.monotonic()+300
    def __call__(self,argv,timeout,cap):
        if not allowed(argv) or type(timeout) not in (int,float) or type(cap) is not int or not 0<timeout<=180 or not 0<cap<=w.MAX_OUTPUT:
            raise w.Unverified("backend_scope")
        remaining=self.deadline-time.monotonic()
        # Reserve sixty seconds for exact stop/inspect/rm/census after
        # create/start client failures. Never rely only on hosted kill.
        if argv[1] in ("create","start"):
            remaining-=60
        if remaining<=0:
            raise w.Unverified("backend_deadline")
        bound=min(timeout,remaining)
        if self.test_timeout is not None:
            bound=min(bound,self.test_timeout)
        return w.bounded([*self.prefix,*argv[1:]],timeout=bound,cap=cap,env=self.env)


def real_backend(home):
    home=Path(home)
    binary=Path("/usr/bin/docker")
    if os.name!="posix" or not home.is_dir() or home.is_symlink():
        raise w.Unverified("backend_host")
    info=binary.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_mode&0o022:
        raise w.Unverified("backend_binary")
    # No inherited token, auth config, proxy, alternate daemon or shell.
    config=home/"docker-config"; config.mkdir(mode=0o700)
    return Backend((str(binary),),{"PATH":"/usr/bin:/bin","HOME":str(home),
        "DOCKER_CONFIG":str(config),"DOCKER_HOST":"unix:///var/run/docker.sock",
        "LANG":"C.UTF-8"})


def fixture_stage(parent):
    work=tempfile.TemporaryDirectory(prefix="sast-stage-",dir=parent)
    root=Path(work.name)
    try:
        rules=w.RULE_FILE.read_bytes()
        if hashlib.sha256(rules).hexdigest()!=p.RULES_SHA256:
            raise w.Unverified("rules_digest")
        (root/"rules.yml").write_bytes(rules)
        path=root/"source/src/fixture.mjs"; path.parent.mkdir(parents=True)
        path.write_bytes(h.FIXTURE)
        manifest=[{"path":"src/fixture.mjs","size":len(h.FIXTURE),
                   "sha256":hashlib.sha256(h.FIXTURE).hexdigest()}]
        st=root.stat()
        work._sast_stage_identity=(st.st_dev,st.st_ino)
        work._sast_manifest_sha256=w.manifest_digest(manifest)
        if not w.verify_stage(root,manifest):
            raise w.Unverified("fixture_stage")
        return work,manifest
    except BaseException:
        work.cleanup()
        raise


def fixture_run(raw,root,argv,manifest,readback,backend):
    """Actual fixture lifecycle; source only after exact receipt+cleanup."""
    ctx=h.gate(raw)
    expected=[{"path":"src/fixture.mjs","size":len(h.FIXTURE),
               "sha256":hashlib.sha256(h.FIXTURE).hexdigest()}]
    if (ctx is None or manifest!=expected or not w.canonical_mount(root)
            or argv!=w._argv(root) or not h.readback_ok(readback)):
        return None,"NOT_STARTED"
    name=ctx["name"]+"-fixture"; cid=None; attempted=False; output=None; cleanup="NOT_STARTED"
    try:
        digests=json.loads(h.command(backend,["docker","image","inspect","--format","{{json .RepoDigests}}",p.IMAGE]).decode("utf-8"),
                           object_pairs_hook=p.unique)
        if type(digests) is not list or h.DIGEST_REF not in digests:
            raise w.Unverified("image_identity")
        if h.census(backend,name)!=[]:
            return None,"NOT_STARTED"
        if not h.readback_ok(readback):
            return None,"NOT_STARTED"
        create=["docker","create","--name",name,"--label","org.altsun.sast.run="+name,*argv[3:]]
        attempted=True
        rc,out,err=h.process(backend,create,20,65536)
        if rc==0 and not err:
            candidate=out.decode("ascii").strip()
            if h.CID.fullmatch(candidate):
                cid=candidate
        if cid is None or not h.owned(backend,cid,name) or not h.readback_ok(readback):
            raise w.Unverified("fixture_create")
        rc,out,err=h.process(backend,["docker","start","--attach",cid],180,w.MAX_OUTPUT)
        if not h.readback_ok(readback) or not h.fixture_complete(out,rc,err):
            raise w.Unverified("fixture_receipt")
        output=(out,rc,err)
    except (w.Unverified,OSError,TimeoutError,ValueError,UnicodeError):
        output=None
    finally:
        if attempted:
            try:
                if cid is None:
                    ids=h.census(backend,name); cid=ids[0] if ids else None
                cleanup="COMPLETE" if cid is not None and h.clean(backend,cid,name) else "UNVERIFIED"
            except (w.Unverified,OSError,TimeoutError):
                cleanup="UNVERIFIED"
    return (output if cleanup=="COMPLETE" and h.readback_ok(readback) else None),cleanup


def js_only(manifest):
    return (type(manifest) is list and bool(manifest)
            and all(type(r) is dict and p.source_language(h.REPO,r.get("path"))=="javascript"
                    and r["path"].endswith((".js",".mjs",".cjs")) for r in manifest))


def pipeline(raw,repo,parent,backend):
    """Actual Git staging, fixture and source lifecycle via explicit backend."""
    if h.gate(raw) is None:
        return h.report("HOLD","event")
    fixture=None; cleanup="NOT_STARTED"; source_attempted=False
    try:
        # Source admission precedes any scanner; irrelevant or unverified
        # pushes cannot acquire/run fixture or source containers.
        source,manifest=h.synthetic_stage(raw,repo,parent)
        with source as place:
            if not js_only(manifest):
                return h.report("HOLD","pilot_language")
            fx,fx_manifest=fixture_stage(parent)
            with fx as fx_place:
                with h.sealed_linux_stage(fx,fx_manifest) as argv:
                    fixture,cleanup=fixture_run(raw,fx_place,argv,fx_manifest,
                        lambda:w.verify_stage(fx_place,fx_manifest),backend)
            if fixture is None:
                return h.report("HOLD","fixture",cleanup)
            with h.sealed_linux_stage(source,manifest) as argv:
                source_attempted=True
                result=h.coordinate(raw,place,argv,manifest,
                    lambda:w.verify_stage(place,manifest),fixture,backend)
            if result["status"]=="SYNTHETIC_COMPLETE":
                result.update(head=h.gate(raw)["head"],source_manifest_sha256=w.manifest_digest(manifest),
                    source_bytes=sum(r["size"] for r in manifest),rules_sha256=p.RULES_SHA256,
                    image=p.IMAGE,fixture_cleanup=cleanup,
                    fixture_controls={"browser-raw-html":1,"browser-dynamic-code":1})
            return result
    except (w.Unverified,OSError,TimeoutError,ValueError):
        return h.report("HOLD","pipeline","UNVERIFIED" if source_attempted else cleanup)


def precheck(raw,repo):
    ctx=h.gate(raw)
    if ctx is None:
        return False
    rows=w.inventory(repo,ctx["head"])
    changed=w.changed_paths(repo,ctx["before"],ctx["head"])
    d={"scope":"synthetic","repository":h.REPO,"owner":"altsun","event":"push",
       "ref":"refs/heads/main","default_branch":"main","public":True,"fork":False,
       "archived":False,"head":ctx["head"],"checkout":ctx["head"],"permissions":{"contents":"read"},
       "runner":"github-hosted-ubuntu","changes_complete":True,"tree_complete":True,
       "changed":changed,"inventory":[{k:v for k,v in r.items() if k!="oid"} for r in rows]}
    selected=[r for r in rows if p.source_language(h.REPO,r["path"])]
    return p.admitted(d)["status"]=="PROPOSED" and js_only(selected)


def main():
    # Not installed in a workflow. Owner-reviewed inactive caller invokes
    # exact steps only after explicit real pilot authorization.
    raw=project(os.environ)
    mode=sys.argv[1:]
    if raw is None or os.name!="posix" or mode not in (["--preflight"],["--acquire"],["--run"]):
        result=h.report("HOLD","event")
    else:
        try:
            central=Path(__file__).resolve().parents[2]
            reviewed=os.environ.get("SAST_CENTRAL_SHA","")
            if not p.SHA.fullmatch(reviewed) or w.text_oid(w.git(central,"rev-parse","HEAD"))!=reviewed:
                raise w.Unverified("central_revision")
            if w.git(central,"status","--porcelain"):
                raise w.Unverified("central_dirty")
            workspace=Path(os.environ["GITHUB_WORKSPACE"]).resolve(strict=True)
            if central!=workspace/"pilot-source":
                raise w.Unverified("central_path")
            repo=workspace/"consumer"
            parent=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
            if not precheck(raw,repo):
                raise w.Unverified("scope_preflight")
            if mode==["--preflight"]:
                result=h.report("PRECHECK_COMPLETE","exact_source_scope")
            else:
                with tempfile.TemporaryDirectory(prefix="sast-private-",dir=parent) as private:
                    private=Path(private)
                    backend=real_backend(private)
                    if mode==["--acquire"]:
                        # Explicit acquisition gate, never implicit in a scan.
                        # Do not invoke this until the owner approves the exact
                        # free hosted pilot and immutable public image pull.
                        rc,out,err=w.bounded(["/usr/bin/docker","pull",p.IMAGE],
                            timeout=60,cap=w.MAX_OUTPUT,env=backend.env)
                        if type(rc) is not int or rc!=0:
                            raise w.Unverified("pull")
                        digests=json.loads(h.command(backend,["docker","image","inspect","--format",
                            "{{json .RepoDigests}}",p.IMAGE]).decode("utf-8"),object_pairs_hook=p.unique)
                        if type(digests) is not list or h.DIGEST_REF not in digests:
                            raise w.Unverified("image_identity")
                        result=h.report("ACQUISITION_COMPLETE","immutable_image")
                    else:
                        result=pipeline(raw,repo,private,backend)
                if result["status"]=="SYNTHETIC_COMPLETE":
                    result=dict(result,status="ADVISORY_RECEIPT_COMPLETE",
                                scope="exact-public-main-sast-advisory",actual_scan=True)
        except (w.Unverified,OSError,KeyError,ValueError):
            result=h.report("HOLD","hosted_preflight")
    print(json.dumps(result,sort_keys=True,separators=(",",":")))
    return 0 if result["status"] in ("PRECHECK_COMPLETE","ACQUISITION_COMPLETE","ADVISORY_RECEIPT_COMPLETE") else 2


if __name__=="__main__":
    raise SystemExit(main())
