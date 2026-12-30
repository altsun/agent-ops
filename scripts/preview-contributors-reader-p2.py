"""Inactive P2 matching-ref and supervised receipt prototype; no live entrypoint."""
import json
import multiprocessing
import re
import time

MAX_REFS=99
MAX_RECEIPT=2048
MAX_SUPERVISOR=125.0
KILL_WAIT=2.0
HOST="https://api.github.com"
TARGET="automation/contributors-readme"


class Hold(ValueError):
    pass


def need(ok,reason):
    if not ok:
        raise Hold(reason)


def refs(api, repo, branch):
    """Documented endpoint has no pagination controls; any Link holds."""
    rows,link=api.request("/repos/"+repo+"/git/matching-refs/heads/"+branch)
    need(not link and type(rows) is list and len(rows)<=MAX_REFS,"ref_census")
    prefix="refs/heads/"+branch
    names=set()
    nodes=set()
    normalized=[]
    for row in rows:
        need(type(row) is dict,"ref_row")
        name,node,obj=row.get("ref"),row.get("node_id"),row.get("object")
        need(type(name) is str and name.startswith(prefix) and len(name)<=256
             and re.fullmatch(r"refs/heads/[A-Za-z0-9_./-]+",name) is not None
             and ".." not in name and "//" not in name and not name.endswith(("/","."))
             and all(not part.startswith(".") and not part.endswith(".lock") for part in name.split("/")),"ref_name")
        need(type(node) is str and 0<len(node)<=512 and re.fullmatch(r"[A-Za-z0-9_+/=-]+",node) is not None
             and node not in nodes and name not in names,"ref_duplicate")
        need(type(obj) is dict and obj.get("type")=="commit" and type(obj.get("sha")) is str
             and re.fullmatch(r"[0-9a-f]{40}",obj["sha"]) is not None,"ref_object")
        sha=obj["sha"]
        need(row.get("url")==HOST+"/repos/"+repo+"/git/"+name
             and obj.get("url")==HOST+"/repos/"+repo+"/git/commits/"+sha,"ref_identity")
        nodes.add(node);names.add(name);normalized.append((name,node,sha))
    return tuple(sorted(normalized))


def branch_absent(api, repo, base, sha):
    """Positive default ref control, stable bounded target census, no writer authority."""
    known=refs(api,repo,base)
    target=refs(api,repo,TARGET)
    again=refs(api,repo,TARGET)
    known_again=refs(api,repo,base)
    expected="refs/heads/"+TARGET
    control="refs/heads/"+base
    need(known==known_again and target==again,"ref_drift")
    need(len([r for r in known if r[0]==control and r[2]==sha])==1,"ref_positive_control")
    need(not any(r[0]==expected for r in target),"branch_present")
    # Descendant refs prevent creating the exact path despite exact absence.
    need(not any(r[0].startswith(expected+"/") for r in target),"branch_namespace_conflict")


def preview(planner, transport, ns, scope, exchange):
    """Trusted injected synthetic exchange only; no live caller or credential."""
    need(not isinstance(exchange,transport.HttpsGet),"live_disabled")
    api=transport.BoundedReads(ns,scope,exchange,synthetic=True)
    repo=api.repo
    rid,base,fork,files=ns["REPOS"][repo]
    exercised=False
    def checked(api,repo,base,sha):
        nonlocal exercised
        branch_absent(api,repo,base,sha)
        exercised=True
    receipt,_,_=planner.plan_from_reader(ns,repo,rid,base,fork,files,api.sha,api,
                    evidence="SYNTHETIC_MATCHING_REFS_ONLY",check_branch=checked)
    changed=receipt["status"]=="PROPOSAL_ONLY"
    need(exercised==changed,"scope_claim")
    receipt["competing_open_scope"]="SYNTHETIC_VERIFIED" if changed else "NOT_RUN"
    receipt["branch_absence"]="SYNTHETIC_VERIFIED" if changed else "NOT_RUN"
    receipt["connectivity_only"]=not changed
    receipt["plan_sha256"]=planner.digest(planner.canonical({k:v for k,v in receipt.items() if k!="plan_sha256"}))
    return receipt


def supervised(worker, *, timeout=MAX_SUPERVISOR):
    """Bounded synthetic trusted child seam. No token, env lookup, shell or live worker.

    Spawned caller code is trusted local code, not arbitrary external plugin.
    Child sends a single small JSON receipt and has no allowed descendants.
    Parent waits for child exit before reading so a partial pipe frame cannot
    block beyond the deadline; a child blocked on output is killed.
    """
    need(type(timeout) in (int,float) and 0<timeout<=MAX_SUPERVISOR,"timeout")
    ctx=multiprocessing.get_context("spawn")
    recv,send=ctx.Pipe(duplex=False)
    child=ctx.Process(target=worker,args=(send,),daemon=True)
    started=False
    deadline=time.monotonic()+timeout
    try:
        child.start()
        started=True
        child.join(max(0.0,deadline-time.monotonic()))
        need(not child.is_alive() and child.exitcode==0 and time.monotonic()<=deadline,"supervisor_deadline")
        send.close()
        need(recv.poll(0),"missing_receipt")
        raw=recv.recv_bytes(MAX_RECEIPT)
        need(_eof(recv),"extra_receipt")
        data=json.loads(raw,object_pairs_hook=_unique)
        need(type(data) is dict and set(data)=={"status","evidence","writer_authority","actual_provider_calls"}
             and data["status"]=="PASS" and data["evidence"]=="SYNTHETIC_SUPERVISOR_ONLY"
             and data["writer_authority"] is False and data["actual_provider_calls"] is False,"receipt")
        return data
    except (OSError,ValueError,TypeError,EOFError,OverflowError):
        raise Hold("supervisor_hold") from None
    finally:
        send.close();recv.close()
        if started:
            if child.is_alive():
                child.kill()
                child.join(KILL_WAIT)
            need(not child.is_alive(),"termination_unverified")
            child.close()


def _eof(conn):
    try:conn.recv_bytes(MAX_RECEIPT)
    except EOFError:return True
    return False


def _unique(pairs):
    out={}
    for key,value in pairs:
        need(key not in out,"duplicate_receipt")
        out[key]=value
    return out
