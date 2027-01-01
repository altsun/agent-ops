"""Upload-only adapter and deterministic handoff bundle; inactive by default.

No executable live bridge is enabled. Tests inject an inert transport.
The only write method on NativeAssets is the existing canonical asset upload.
"""
from pathlib import Path
import argparse
import base64
import os
import copy
import hashlib
import io
import json
import stat
import sqlite3
import sys
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
from preview import validate_plan, preview_next, reconcile, sha, need, hold, unique, invalid_constant
from grant_ledger import verify_grant, TimeFence, enc
from release_publication import GitHubReleaseClient, PublicationError, _validate_upload_url

MAX_BUNDLE=65*1024*1024
# This is a source candidate, not approved hosted configuration. A future
# change needs independently verified exact environment authorization and
# explicit owner activation. Neither a supplied variable nor a token enables it.
LIVE_AUTHORITY_BRIDGE=False

def bundle_bytes(plan_raw, assets):
    validate_plan(plan_raw,assets)
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,"w",compression=zipfile.ZIP_STORED) as z:
        for name,raw in sorted({"release-plan.json":plan_raw,**assets}.items()):
            info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0))
            info.create_system=3
            info.external_attr=(stat.S_IFREG|0o644)<<16
            z.writestr(info,raw)
    raw=stream.getvalue()
    need(0<len(raw)<=MAX_BUNDLE,"bundle-cap")
    return raw

def unpack_bundle(raw, expected_sha):
    need(type(raw) is bytes and 0<len(raw)<=MAX_BUNDLE and sha(raw)==expected_sha,"bundle-identity")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist()
        need(len(infos)==4 and len({i.filename for i in infos})==4,"bundle-members")
        need(sum(i.file_size for i in infos)<=MAX_BUNDLE,"bundle-cap")
        out={}
        for info in infos:
            name=info.filename
            need(name and "/" not in name and "\\" not in name and ":" not in name and name not in (".","..")
                 and not info.is_dir() and stat.S_IFMT(info.external_attr>>16)==stat.S_IFREG
                 and info.compress_type==zipfile.ZIP_STORED and not info.flag_bits&1
                 and 0<info.file_size<=64*1024*1024,"bundle-member-shape")
            with z.open(info) as f:data=f.read(info.file_size+1)
            need(len(data)==info.file_size,"bundle-member-size")
            out[name]=data
    need("release-plan.json" in out,"bundle-plan")
    plan=out.pop("release-plan.json")
    validate_plan(plan,out)
    return plan,out

def pack_directory(source, output):
    # Existing release_gate output only; never build/rebuild package here.
    source=source.resolve(strict=True)
    need(source.is_dir(),"source-directory")
    entries=list(source.iterdir())
    need(len(entries)==4 and all(p.is_file() and not p.is_symlink() and p.resolve().parent==source
                                  and 0<p.stat().st_size<=64*1024*1024 for p in entries),"source-members")
    data={p.name:p.read_bytes() for p in entries}
    need("release-plan.json" in data,"source-plan")
    plan=data.pop("release-plan.json")
    raw=bundle_bytes(plan,data)
    with output.open("xb") as f:f.write(raw)
    return {"bundle_sha256":sha(raw),"plan_sha256":sha(plan),"tag_object":validate_plan(plan,data)["tag_object"]}

def inspect_manifest(encoded, bundle, producer):
    """Bind the exact public approval manifest to actual bytes and producer
    observations. This is identity validation, not approval authentication.
    A separate live bridge must establish trusted owner/environment authority.
    """
    need(type(encoded) is str and 0<len(encoded)<=65536,"approval-encoded-size")
    decoded=base64.b64decode(encoded,validate=True)
    need(0<len(decoded)<=32768,"approval-size")
    manifest=json.loads(decoded.decode("utf-8"),object_pairs_hook=unique,parse_constant=invalid_constant)
    keys={"repository","tag","commit","tag_object","draft_id","plan_sha256",
          "run_id","run_attempt","artifact_id","artifact_sha256","environment"}
    need(type(manifest) is dict and set(manifest)==keys and enc(manifest)==decoded,"approval-shape")
    need(type(producer) is dict and set(producer)==keys,"producer-shape")
    need(all(type(manifest[k]) is type(producer[k]) and manifest[k]==producer[k] for k in keys),
         "producer-manifest-mismatch")
    plan_raw,assets=unpack_bundle(bundle,manifest["artifact_sha256"])
    plan=validate_plan(plan_raw,assets)
    need(manifest["plan_sha256"]==sha(plan_raw) and all(manifest[k]==plan[k] for k in
         ("repository","tag","commit","tag_object")) and manifest["environment"]=="release-assets",
         "plan-manifest-mismatch")
    need(all(type(manifest[k]) is int and 0<manifest[k]<=2**63-1 for k in
         ("draft_id","run_id","run_attempt","artifact_id")) and manifest["run_attempt"]==1,"manifest-integer")
    return {"manifest_sha256":sha(decoded),"bundle_sha256":sha(bundle),
            "plan_sha256":sha(plan_raw),"authority_verified":False}

class NativeAssets:
    """Narrow facade over existing official REST implementation.

    No token is read or native transport constructed by the offline harness.
    """
    def __init__(self, token):
        self.client=GitHubReleaseClient("altsun/agent-ops",token,"https://api.github.com")
    def require_tag(self, plan):
        self.client.require_tag(plan)
    def draft(self, tag):
        return self.client.get_release_by_tag(tag)
    def upload(self, release, name, raw):
        url=_validate_upload_url(release.get("upload_url"),self.client.api_url,self.client.repository,release.get("id"))
        self.client.upload_asset(url,name,raw)

def execute_upload_only(transport, plan_raw, assets, approval, context, grant, bridge, ledger, clock):
    """Reserve once and persist terminal state; failed reservation does no transport."""
    try:
        assets, approval, context, grant, bridge = copy.deepcopy((assets,approval,context,grant,bridge))
        verify_grant(approval,grant,bridge)
        fence=TimeFence(grant,bridge,clock)
        if not ledger.reserve(approval,grant,fence.check()):
            return _stopped("grant-or-run-already-reserved")
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,RecursionError):
        return _stopped("grant-or-ledger-unverified")
    # A crash before terminal commit leaves RESERVED and cannot replay.
    result=_execute_reserved(transport,plan_raw,assets,approval,context,fence)
    try:
        ledger.finish(approval,grant,"COMPLETE" if result["result"]=="COMPLETE" else "UNCERTAIN")
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error):
        return _stopped("ledger-terminal-unverified",result["uploaded"])
    return result

def _stopped(reason, uploaded=None):
    return {"result":"HOLD","reason":reason,"uploaded":[] if uploaded is None else uploaded,"publish":False}

def _execute_reserved(transport, plan_raw, assets, approval, context, fence):
    """Actual adapter control flow with explicit injected transport.

    Context must be supplied by a separately verified, owner-authorized
    environment bridge. Never use this as authorization by itself.
    """
    completed=[];previous=None
    try:
        need(type(context) is dict and type(approval) is dict,"context-shape")
        observed=dict(context)
        need("draft" not in observed,"context-draft-not-trusted")
        plan=validate_plan(plan_raw,assets)
        # Before any transport call validate the owner approval, observations,
        # local plan and exact bytes. Fake draft solely for preliminary shape:
        # it cannot authorize the actual write; every write needs fresh real
        # tag and draft observations below.
        preliminary={**observed,"draft":{
            "id":approval.get("draft_id"),"draft":True,"immutable":False,
            "tag_name":plan["tag"],"target_commitish":plan["commit"],"name":plan["name"],
            "body":plan["body"],"prerelease":False,"assets":[]}}
        if preview_next(plan_raw,assets,approval,preliminary)["action"]=="HOLD":
            return {"result":"HOLD","reason":"preflight","uploaded":[],"publish":False}
        for _ in range(4):
            fence.check()
            transport.require_tag(plan)
            before=copy.deepcopy(transport.draft(plan["tag"]))
            if previous is not None and before!=previous:
                return {"result":"HOLD","reason":"inter-read-drift","uploaded":completed,"publish":False}
            before_observation={**observed,"draft":before}
            decision=preview_next(plan_raw,assets,approval,before_observation)
            if decision["action"]=="COMPLETE_PREVIEW":
                fence.check()
                return {"result":"COMPLETE","reason":"exact-draft-assets","uploaded":completed,"publish":False}
            if decision["action"]!="UPLOAD_ONE_PREVIEW":
                return {"result":"HOLD","reason":decision["reason"],"uploaded":completed,"publish":False}
            name=decision["upload"]
            # Fresh tag read immediately before write, strict upload URL in
            # NativeAssets. No retries, no create, publish, edit, or deletion.
            transport.require_tag(plan)
            fence.check()
            transport.upload(before,name,assets[name])
            fence.check()
            transport.require_tag(plan)
            after=copy.deepcopy(transport.draft(plan["tag"]))
            fence.check()
            post={**observed,"draft":after}
            confirmed=reconcile(plan_raw,assets,approval,before_observation,post,"success")
            if confirmed["action"]!="EXACT_READBACK_PREVIEW":
                return {"result":"HOLD","reason":confirmed["reason"],"uploaded":completed,"publish":False}
            completed.append(name)
            previous=after
        return {"result":"HOLD","reason":"attempt-cap","uploaded":completed,"publish":False}
    except (PublicationError,ValueError,TypeError,KeyError,OSError,UnicodeError,RecursionError):
        # A transport may have committed before timeout. Never retry that
        # unknown attempt, never infer rollback, and retain confirmed prefix.
        return {"result":"HOLD","reason":"attempt-uncertain-or-invalid","uploaded":completed,"publish":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    pack=sub.add_parser("pack")
    pack.add_argument("--source",type=Path,required=True)
    pack.add_argument("--output",type=Path,required=True)
    upload=sub.add_parser("upload")
    upload.add_argument("--bundle",type=Path,required=True)
    # Optional identity-only preflight; live authority remains unavailable.
    upload.add_argument("--identity-only",action="store_true")
    # The environment-controlled manifest/metadata bridge is not established.
    # Do not create a live client or accept user supplied booleans.
    args=parser.parse_args()
    try:
        if args.command=="pack":
            print(json.dumps(pack_directory(args.source,args.output),sort_keys=True))
            return 0
        if args.identity_only:
            # All fields are required from exact same-run producer/context,
            # not obtained from the approval manifest itself.
            producer={"repository":os.environ["GITHUB_REPOSITORY"],
                      "tag":os.environ["GITHUB_REF_NAME"],"commit":os.environ["GITHUB_SHA"],
                      "tag_object":os.environ["PRODUCER_TAG_OBJECT"],
                      "draft_id":int(os.environ["DRAFT_ID"]),
                      "plan_sha256":os.environ["PLAN_SHA256"],
                      "run_id":int(os.environ["GITHUB_RUN_ID"]),
                      "run_attempt":int(os.environ["GITHUB_RUN_ATTEMPT"]),
                      "artifact_id":int(os.environ["ARTIFACT_ID"]),
                      "artifact_sha256":os.environ["ARTIFACT_DIGEST"],
                      "environment":"release-assets"}
            need(os.environ["GITHUB_REF"]=="refs/tags/"+producer["tag"]
                 and os.environ["GITHUB_EVENT_NAME"]=="workflow_dispatch","dispatch-context")
            need(args.bundle.is_file() and not args.bundle.is_symlink()
                 and 0<args.bundle.stat().st_size<=MAX_BUNDLE,"bundle-file")
            result=inspect_manifest(os.environ["APPROVAL_B64"],args.bundle.read_bytes(),producer)
            print(json.dumps(result,sort_keys=True))
        if not LIVE_AUTHORITY_BRIDGE:
            print("HOLD: exact live authority bridge not configured")
            return 2
        # Enabling the constant alone is not sufficient: an independently
        # reviewed native authorization bridge must be added before execution.
        print("HOLD: no verified native authority input")
        return 2
    except (ValueError,OSError,zipfile.BadZipFile,UnicodeError,KeyError):
        print("HOLD: invalid handoff bytes")
        return 2

if __name__=="__main__":sys.exit(main())
