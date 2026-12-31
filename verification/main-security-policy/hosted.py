"""Inactive synthetic hosted coordinator; Docker calls only via injected test backend.

No executable scanner or event-file reader is provided. An eventual reviewed
caller must supply only selected trusted GitHub push metadata, not raw payload.
"""
import json
import os
import stat
from contextlib import contextmanager
import re
from pathlib import Path, PurePosixPath

import admission as p
import wrapper as w

REPO="altsun/forklens"
FIELDS={"scope","repository","owner","event","ref","default_branch","private",
        "fork","archived","created","deleted","forced","before","after","sha",
        "actions","runner_os","runner_environment","permissions","run_id","attempt"}
CID=re.compile(r"[0-9a-f]{64}\Z")
DIGEST_REF="semgrep/semgrep@sha256:"+p.IMAGE.rsplit("@sha256:",1)[1]
FIXTURE=b"""const node = document.createElement('div');
const text = 'synthetic';
node.textContent = text;
node.innerHTML = text;
eval(text);
JSON.parse(text);
"""
FIXTURE_EXPECTED={("browser-raw-html",4),("browser-dynamic-code",5)}


def gate(raw):
    """Exact selected metadata only, no access to full webhook or environment."""
    try:
        if type(raw) is not bytes or not 0<len(raw)<=8192:
            return None
        d=json.loads(raw.decode("utf-8",errors="strict"),object_pairs_hook=p.unique,
                     parse_constant=lambda _: (_ for _ in ()).throw(ValueError("constant")))
        if type(d) is not dict or set(d)!=FIELDS:
            return None
        if not (d["scope"]=="synthetic-hosted-event" and d["repository"]==REPO
                and d["owner"]=="altsun" and d["event"]=="push"
                and d["ref"]=="refs/heads/main" and d["default_branch"]=="main"
                and d["private"] is False and d["fork"] is False and d["archived"] is False
                and d["created"] is False and d["deleted"] is False and d["forced"] is False
                and d["actions"] is True and d["runner_os"]=="Linux"
                and d["runner_environment"]=="github-hosted"
                and d["permissions"]=={"contents":"read"}
                and type(d["run_id"]) is int and 0<d["run_id"]<=2**53-1
                and type(d["attempt"]) is int and d["attempt"]==1):
            return None
        if not all(type(d[k]) is str and p.SHA.fullmatch(d[k]) and d[k]!="0"*40
                   for k in ("before","after","sha")):
            return None
        if d["after"]!=d["sha"] or d["before"]==d["after"]:
            return None
        return {"before":d["before"],"head":d["after"],
                "name":f'altsun-sast-{d["run_id"]}-{d["attempt"]}-{d["after"][:12]}'}
    except (ValueError,UnicodeError,RecursionError):
        return None


def report(status,reason,cleanup="NOT_STARTED",summary=None):
    return {"status":status,"reason":reason,"cleanup":cleanup,
            "counts":{} if summary is None else summary["counts"],
            "files":0 if summary is None else summary["files"],
            "scope":"synthetic-coordinator-only","actual_scan":False,"authority":False}


def fixture_complete(raw,rc,err):
    manifest=[{"path":"src/fixture.mjs"}]
    if w.summary(raw,rc,err,manifest)!={"status":"SYNTHETIC_RECEIPT_COMPLETE",
                                        "counts":{"browser-raw-html":1,"browser-dynamic-code":1},"files":1}:
        return False
    try:
        obj=json.loads(raw.decode("utf-8"),object_pairs_hook=p.unique)
        got={(r["check_id"].removeprefix("rules."),r["start"]["line"]) for r in obj["results"]}
        return len(obj["results"])==2 and got==FIXTURE_EXPECTED
    except (ValueError,KeyError,TypeError,UnicodeError):
        return False


def process(backend,argv,timeout,cap):
    """Typed synthetic subprocess contract. No raw output in exceptions."""
    value=backend(argv,timeout,cap)
    if type(value) is not tuple or len(value)!=3:
        raise w.Unverified("process_shape")
    rc,out,err=value
    if type(rc) is not int or type(out) is not bytes or type(err) is not bytes or len(out)>cap or len(err)>cap:
        raise w.Unverified("process_shape")
    return rc,out,err


def command(backend,argv,timeout=10,cap=65536):
    rc,out,err=process(backend,argv,timeout,cap)
    if rc!=0 or err:
        raise w.Unverified("command_failed")
    return out


def census(backend,name):
    raw=command(backend,["docker","ps","--all","--no-trunc","--filter","name=^/"+name+"$",
                         "--format","{{.ID}}"])
    try:
        ids=raw.decode("ascii").splitlines()
    except UnicodeError:
        raise w.Unverified("census") from None
    if len(ids)>1 or any(CID.fullmatch(x) is None for x in ids):
        raise w.Unverified("census")
    return ids


def owned(backend,cid,name):
    raw=command(backend,["docker","container","inspect","--format",
        '{{.Id}} {{.Name}} {{index .Config.Labels "org.altsun.sast.run"}} {{.Config.Image}}',cid])
    return raw==f"{cid} /{name} {name} {p.IMAGE}\n".encode("ascii")


def running(backend,cid):
    raw=command(backend,["docker","container","inspect","--format","{{.State.Running}}",cid])
    if raw not in (b"true\n",b"false\n"):
        raise w.Unverified("running_state")
    return raw==b"true\n"


def clean(backend,cid,name):
    """Only exact owned container; no broad prune/force/remove-by-name."""
    try:
        if not owned(backend,cid,name):
            return False
        if running(backend,cid):
            command(backend,["docker","stop","--time","3",cid],timeout=10)
        if running(backend,cid):
            return False
        command(backend,["docker","rm",cid],timeout=10)
        return census(backend,name)==[]
    except (w.Unverified,OSError,TimeoutError):
        return False


def readback_ok(readback):
    try:
        return readback() is True
    except (w.Unverified,OSError,TypeError,ValueError):
        return False


def manifest_ok(manifest):
    return (type(manifest) is list and 0<len(manifest)<=p.MAX_FILES
            and all(type(r) is dict and p.source_language(REPO,r.get("path")) for r in manifest)
            and p.consistent_topology([r["path"] for r in manifest]))


def coordinate(raw,root,argv,manifest,readback,fixture,backend):
    """Synthetic orchestration only. backend mandatory; no production default.

    readback test seam models the exact wrapper-owned stage validation before
    and after execution. Actual caller must use w.scanner_argv + verify_stage
    and verify trusted runner metadata, not supply arbitrary bool evidence.
    """
    ctx=gate(raw)
    if ctx is None:
        return report("HOLD","event")
    if not w.canonical_mount(root) or argv!=w._argv(root):
        return report("HOLD","argv")
    if (not manifest_ok(manifest) or not readback_ok(readback)
            or type(fixture) is not tuple or len(fixture)!=3 or not fixture_complete(*fixture)):
        return report("HOLD","stage_or_fixture")
    name=ctx["name"]
    cid=None
    created=False
    cleanup="NOT_STARTED"
    result=None
    reason="incomplete"
    try:
        raw_digest=command(backend,["docker","image","inspect","--format","{{json .RepoDigests}}",p.IMAGE])
        digests=json.loads(raw_digest.decode("utf-8"),object_pairs_hook=p.unique)
        if type(digests) is not list or DIGEST_REF not in digests:
            raise w.Unverified("image_identity")
        if census(backend,name)!=[]:
            return report("HOLD","name_collision")
        if not readback_ok(readback):
            return report("HOLD","stage_drift")
        # Create, never run --rm. Exact owned container ID supports cleanup
        # even after bounded client timeout. No image acquisition in argv.
        create=["docker","create","--name",name,"--label","org.altsun.sast.run="+name,*argv[3:]]
        created=True
        rc,out,err=process(backend,create,20,65536)
        if rc==0 and not err:
            candidate=out.decode("ascii").strip()
            if CID.fullmatch(candidate):
                cid=candidate
        if cid is None:
            raise w.Unverified("create_unverified")
        if not owned(backend,cid,name):
            raise w.Unverified("ownership")
        if not readback_ok(readback):
            raise w.Unverified("stage_drift")
        rc,out,err=process(backend,["docker","start","--attach",cid],180,w.MAX_OUTPUT)
        if not readback_ok(readback):
            raise w.Unverified("stage_drift")
        summary=w.summary(out,rc,err,manifest)
        if summary["status"]!="SYNTHETIC_RECEIPT_COMPLETE":
            raise w.Unverified("receipt")
        result=summary
        reason="synthetic_receipt"
    except (w.Unverified,OSError,TimeoutError,ValueError,UnicodeError):
        reason="incomplete"
    finally:
        if created:
            try:
                if cid is None:
                    ids=census(backend,name)
                    cid=ids[0] if ids else None
                # Empty census after an attempted create is not terminal
                # daemon evidence: a timed-out client may lose its response
                # before the daemon creates the named container.
                cleanup="COMPLETE" if (cid is not None and clean(backend,cid,name)) else "UNVERIFIED"
            except (w.Unverified,OSError,TimeoutError):
                cleanup="UNVERIFIED"
    if cleanup!="COMPLETE" or result is None or not readback_ok(readback):
        return report("HOLD",reason,cleanup)
    return report("SYNTHETIC_COMPLETE",reason,cleanup,result)


def synthetic_stage(raw,repo,parent):
    ctx=gate(raw)
    if ctx is None:
        raise w.Unverified("event")
    return w.stage(repo,ctx["before"],ctx["head"],parent)


@contextmanager
def sealed_linux_stage(work,manifest):
    """Grant only the private synthetic mount read/traverse, restore by fd.

    Linux only; the same UID may mutate its own files. The hosted runner must
    isolate concurrent writers and revalidate before/after each scanner.
    """
    argv=w.scanner_argv(work,manifest)
    handles={}
    root=Path(work.name)
    try:
        flags=os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY
        rootfd=os.open(root,flags)
        handles[""]=(rootfd,stat.S_IMODE(os.fstat(rootfd).st_mode))
        check=lambda cond: None if cond else (_ for _ in ()).throw(w.Unverified("seal"))
        info=os.fstat(rootfd)
        check((info.st_dev,info.st_ino)==work._sast_stage_identity and info.st_uid==os.getuid())
        paths=["rules.yml"]+["source/"+r["path"] for r in manifest]
        for name in paths:
            parts=PurePosixPath(name).parts
            for i,part in enumerate(parts,1):
                key="/".join(parts[:i])
                if key in handles:
                    continue
                parent="/".join(parts[:i-1])
                final=i==len(parts)
                fd=os.open(part,os.O_RDONLY|os.O_NOFOLLOW|(0 if final else os.O_DIRECTORY),
                           dir_fd=handles[parent][0])
                info=os.fstat(fd)
                handles[key]=(fd,stat.S_IMODE(info.st_mode))
                check(info.st_uid==os.getuid() and (stat.S_ISREG(info.st_mode) if final else stat.S_ISDIR(info.st_mode)))
        # No broad permission changes: exact stage path descriptors only.
        for key,(fd,_) in handles.items():
            os.fchmod(fd,0o555 if stat.S_ISDIR(os.fstat(fd).st_mode) else 0o444)
        check(w.verify_stage(root,manifest))
        yield argv
    finally:
        restore_failed=False
        for fd, mode in reversed(list(handles.values())):
            try:
                os.fchmod(fd,mode)
            except OSError:
                restore_failed=True
            finally:
                try:
                    os.close(fd)
                except OSError:
                    restore_failed=True
        if restore_failed:
            raise w.Unverified("seal_restore")


def caller_sketch():
    """Deliberately inactive; exact central commit/admission not authorized."""
    return """# INACTIVE ONLY - no .github/workflows installation
name: Main SAST advisory
on:
  push:
    branches: [main]
    paths:
      - 'src/**'
      - '.github/workflows/main-sast-advisory.yml'
permissions:
  contents: read
jobs:
  advisory:
    if: >-
      github.repository == 'altsun/forklens' &&
      github.repository_owner == 'altsun' &&
      github.event_name == 'push' &&
      github.ref == 'refs/heads/main' &&
      github.event.repository.default_branch == 'main' &&
      github.event.repository.private == false &&
      github.event.repository.fork == false &&
      github.event.repository.archived == false
    uses: altsun/agent-ops/.github/workflows/main-sast-advisory.yml@REVIEWED_CENTRAL_COMMIT_REQUIRED
"""
