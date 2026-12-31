"""Offline real Git stager and normalized Semgrep receipt adapter for ForkLens.

No scanner invocation is exposed. Synthetic fixture tests exercise Git and bounded
subprocess execution; Docker argv is constructed for future reviewed pilot only.
"""
import hashlib
import json
import os
import re
import subprocess
import tempfile
import threading
from pathlib import Path, PurePosixPath

import admission as policy

REPO = "altsun/forklens"
MAX_OUTPUT = 4 * 1024 * 1024
MAX_TREE = 1024 * 1024
RULE_FILE = Path(__file__).resolve().parent / "rules.yml"
OID = re.compile(r"[0-9a-f]{40}\Z")


class Unverified(ValueError):
    pass


def check(ok, reason):
    if not ok:
        raise Unverified(reason)


def bounded(argv, *, timeout=20, cap=MAX_OUTPUT, env=None):
    """Capture no more than cap bytes per stream; kill on excess or timeout.

    No raw output is printed. Only trusted argv, no shell or stdin. Children
    used by current tests are simple local Python/Git processes.
    """
    p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, shell=False, env=env)
    overflow = threading.Event()
    reader_failed = threading.Event()
    buffers = [bytearray(), bytearray()]
    def reader(stream, buf):
        try:
            while True:
                chunk = stream.read1(8192)
                if not chunk:
                    break
                if len(buf)+len(chunk)>cap:
                    overflow.set()
                    try:
                        p.kill()
                    except ProcessLookupError:
                        pass
                    break
                buf.extend(chunk)
        except OSError:
            reader_failed.set()
            try:
                p.kill()
            except ProcessLookupError:
                pass
        finally:
            stream.close()
    threads = [threading.Thread(target=reader,args=(stream,buf),daemon=True)
               for stream,buf in zip((p.stdout,p.stderr),buffers)]
    for t in threads:
        t.start()
    try:
        rc = p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait(timeout=5)
        rc = None
    for t in threads:
        t.join(timeout=5)
    check(not overflow.is_set() and rc is not None and not reader_failed.is_set() and not any(t.is_alive() for t in threads),
          "bounded_process_failed")
    return rc, bytes(buffers[0]), bytes(buffers[1])


def git(repo, *args, cap=MAX_TREE):
    rc, out, err = bounded(["git","--no-replace-objects","-C",str(repo),*args], cap=cap)
    check(rc==0 and not err, "git_metadata_unverified")
    return out


def text_oid(raw):
    try:
        value=raw.decode("ascii").strip()
    except UnicodeError:
        raise Unverified("oid_invalid") from None
    check(OID.fullmatch(value) is not None, "oid_invalid")
    return value


def inventory(repo, head):
    check(OID.fullmatch(head) is not None, "head_invalid")
    check(Path(git(repo,"rev-parse","--show-toplevel").decode("utf-8").strip()).resolve()==Path(repo).resolve(), "repo_root")
    check(text_oid(git(repo,"rev-parse","HEAD"))==head, "head_mismatch")
    raw=git(repo,"ls-tree","-r","-l","-z","--full-tree",head)
    rows=[]
    try:
        for entry in raw.split(b"\0")[:-1]:
            meta, path = entry.split(b"\t",1)
            mode, typ, oid, size=meta.decode("ascii").split()
            p=path.decode("utf-8")
            check(OID.fullmatch(oid) is not None,"blob_oid_invalid")
            n=int(size) if size!="-" else None
            rows.append({"path":p,"mode":mode,"type":typ,"size":n,"oid":oid})
    except (UnicodeError,ValueError):
        raise Unverified("tree_schema") from None
    check(raw.endswith(b"\0") and 0<len(rows)<=policy.MAX_RECORDS,"tree_bound")
    return rows


def changed_paths(repo,before,head):
    check(OID.fullmatch(before) is not None and OID.fullmatch(head) is not None,"change_oid")
    git(repo,"merge-base","--is-ancestor",before,head)
    raw=git(repo,"diff","--name-only","--no-renames","-z",before,head)
    check(not raw or raw.endswith(b"\0"),"changed_schema")
    try:
        return [p.decode("utf-8") for p in raw.split(b"\0")[:-1]]
    except UnicodeError:
        raise Unverified("changed_schema") from None


def stage(repo, before, head, parent):
    """Synthetic-local staging only. Own temporary directory; no worktree reads."""
    rows=inventory(repo,head)
    paths=changed_paths(repo,before,head)
    ctx={"scope":"synthetic","repository":REPO,"owner":"altsun","event":"push",
         "ref":"refs/heads/main","default_branch":"main","public":True,"fork":False,
         "archived":False,"head":head,"checkout":head,"permissions":{"contents":"read"},
         "runner":"github-hosted-ubuntu","changes_complete":True,"tree_complete":True,
         "changed":paths,"inventory":[{k:v for k,v in r.items() if k!="oid"} for r in rows]}
    decision=policy.admitted(ctx)
    check(decision["status"]=="PROPOSED","stage_not_admitted")
    expected=[r for r in rows if policy.source_language(REPO,r["path"])]
    check(len(expected)==decision["files"],"stage_count")
    # Only fixture callers provide a private disposable parent directory.
    parent=Path(parent)
    check(parent.is_dir() and parent.absolute()==parent.resolve() and not parent.is_symlink()
          and not (hasattr(parent,"is_junction") and parent.is_junction()),"stage_parent")
    work=tempfile.TemporaryDirectory(prefix="sast-stage-",dir=parent)
    root=Path(work.name)
    manifest=[]
    try:
        rules=RULE_FILE.read_bytes()
        check(hashlib.sha256(rules).hexdigest()==policy.RULES_SHA256,"rules_digest")
        (root/"rules.yml").write_bytes(rules)
        for r in expected:
            dest=root/"source"/r["path"]
            dest.parent.mkdir(parents=True,exist_ok=True)
            data=git(repo,"cat-file","blob",r["oid"],cap=policy.MAX_FILE)
            check(len(data)==r["size"] and hashlib.sha1(
                b"blob "+str(len(data)).encode("ascii")+b"\0"+data).hexdigest()==r["oid"],"blob_bytes")
            with dest.open("xb") as f:
                f.write(data)
            manifest.append({"path":r["path"],"oid":r["oid"],"size":len(data),
                             "sha256":hashlib.sha256(data).hexdigest()})
        check(len(manifest)==decision["files"] and sum(r["size"] for r in manifest)==decision["bytes"],
              "stage_coverage")
        check(verify_stage(root,manifest),"stage_readback")
        stat=root.stat()
        work._sast_stage_identity=(stat.st_dev,stat.st_ino)
        work._sast_manifest_sha256=manifest_digest(manifest)
        return work, manifest
    except BaseException:
        work.cleanup()
        raise


def verify_stage(root,manifest):
    """Private staging readback, exact source files plus pinned rules."""
    root=Path(root)
    expected={"source/"+r["path"]:r for r in manifest}
    actual=set()
    try:
        pending=[root]
        while pending:
            directory=pending.pop()
            if directory.is_symlink() or (hasattr(directory,"is_junction") and directory.is_junction()):
                return False
            for p in directory.iterdir():
                if p.is_symlink() or (hasattr(p,"is_junction") and p.is_junction()):
                    return False
                if p.is_dir():
                    pending.append(p)
                    continue
                if not p.is_file():
                    return False
                name=p.relative_to(root).as_posix()
                actual.add(name)
                if name=="rules.yml":
                    if hashlib.sha256(p.read_bytes()).hexdigest()!=policy.RULES_SHA256:
                        return False
                elif name not in expected:
                    return False
                else:
                    r=expected[name]
                    if p.stat().st_size!=r["size"] or hashlib.sha256(p.read_bytes()).hexdigest()!=r["sha256"]:
                        return False

        return actual==set(expected)|{"rules.yml"}
    except OSError:
        return False


def canonical_mount(root):
    """Reject root, dot/alias/drive/control paths rather than normalize."""
    return (type(root) is str and re.fullmatch(r"/[A-Za-z0-9_./-]+",root) is not None
            and str(PurePosixPath(root)) == root and not root.startswith("//")
            and len(PurePosixPath(root).parts)>=3
            and all(part not in (".","..") for part in PurePosixPath(root).parts)
            and PurePosixPath(root).name.startswith("sast-stage-"))


def manifest_digest(manifest):
    return hashlib.sha256(json.dumps(manifest,sort_keys=True,separators=(",",":")).encode("utf-8")).hexdigest()


def owned_identity(expected,observed,owner,uid,expected_manifest,observed_manifest):
    return expected==observed and owner==uid and expected_manifest==observed_manifest


def scanner_argv(work,manifest):
    """Construct only from the retained, validated own stage; never invoke."""
    check(os.name=="posix" and type(work) is tempfile.TemporaryDirectory
          and hasattr(work,"_sast_stage_identity") and hasattr(work,"_sast_manifest_sha256"),"linux_owned_stage")
    root=Path(work.name)
    check(canonical_mount(str(root)) and root.is_dir() and not root.is_symlink()
          and root.absolute()==root.resolve(),"linux_stage_mount")
    stat=root.stat()
    check(owned_identity(work._sast_stage_identity,(stat.st_dev,stat.st_ino),stat.st_uid,os.getuid(),
                         work._sast_manifest_sha256,manifest_digest(manifest)),"linux_owned_stage")
    check(verify_stage(root,manifest),"stage_readback")
    return _argv(str(root))


def _argv(root):
    """Internal pure rendering; only scanner_argv admits a mount."""
    return ["docker","run","--rm","--pull=never","--network=none","--cap-drop=ALL",
            "--security-opt=no-new-privileges","--read-only","--memory=512m",
            "--cpus=1","--pids-limit=128","--tmpfs","/tmp:rw,nosuid,nodev,size=64m",
            "--user","65534:65534","--env","HOME=/tmp","--env","XDG_CACHE_HOME=/tmp",
            "--mount","type=bind,src="+root+",dst=/src,readonly","--workdir","/src",
            "--entrypoint","semgrep",policy.IMAGE,"scan","--metrics=off","--disable-version-check",
            "--disable-nosem","--strict","--config","/src/rules.yml","--json","source"]


def normalized_path(path):
    if type(path) is not str:
        return None
    for prefix in ("/src/source/","./source/","source/"):
        if path.startswith(prefix):
            return path[len(prefix):]
    return None


def summary(raw, exit_code, stderr, manifest):
    """Convert bounded synthetic-shaped native scanner output to counts only."""
    unknown={"status":"NOT_VERIFIED","counts":{},"files":0}
    if type(exit_code) is not int or exit_code!=0 or type(stderr) is not bytes or stderr or type(raw) is not bytes or not 0<len(raw)<=MAX_OUTPUT:
        return unknown
    try:
        obj=json.loads(raw.decode("utf-8",errors="strict"),object_pairs_hook=policy.unique,
                       parse_constant=lambda _: (_ for _ in ()).throw(ValueError("constant")))
        if type(obj) is not dict or obj.get("errors") != [] or type(obj.get("results")) is not list:
            return unknown
        paths=obj.get("paths")
        if type(paths) is not dict or type(paths.get("scanned")) is not list or paths.get("skipped")!=[]:
            return unknown
        if len(obj["results"])>4096:
            return unknown
        expected=[r["path"] for r in manifest]
        scanned=[normalized_path(p) for p in paths["scanned"]]
        findings=[]
        for f in obj["results"]:
            if type(f) is not dict or type(f.get("check_id")) is not str or type(f.get("start")) is not dict:
                return unknown
            rid=f["check_id"]
            if rid.startswith("rules."):
                rid=rid[len("rules."):]
            findings.append({"path":normalized_path(f.get("path")),"rule":rid,"line":f["start"].get("line")})
        return policy.receipt_summary(REPO,expected,{"scanned":scanned,"errors":[],"findings":findings})
    except (ValueError,UnicodeError,RecursionError,TypeError,KeyError):
        return unknown
