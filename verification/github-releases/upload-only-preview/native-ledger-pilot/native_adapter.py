"""Dormant native mutation adapter. CLI is unconditional HOLD.
A future independently approved authority bridge must explicitly provide the
credential and trusted observations; no environment/credential access here.
"""
import argparse
import concurrent.futures
import copy
import hashlib
import http.client
import json
import os
import ssl
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
from check import prepare, classify, digest, sha, need, oid, positive, REF, REPO, MUTATION

HOST="api.github.com"
PATH="/graphql"
MAX_REQUEST=4096
MAX_RESPONSE=65536
CALL_TIMEOUT=12.0
LIVE_AUTHORITY_BRIDGE=False


def strict_json(raw):
    def unique(pairs):
        out={}
        for key,value in pairs:
            need(key not in out,"duplicate-response-key")
            out[key]=value
        return out
    def invalid(_):
        raise ValueError("nonfinite-response")
    return json.loads(raw.decode("utf-8"),object_pairs_hook=unique,parse_constant=invalid)


def wire(envelope):
    # Independent exact native endpoint request binding from approved planner.
    request=envelope["request"]
    need(type(request) is dict and set(request)=={"query","variables"}
         and request["query"]==MUTATION and digest(request)==envelope["request_sha256"],"wire-binding")
    i=request["variables"]["input"]
    need(i["branch"]=={"repositoryNameWithOwner":REPO,"refName":REF}
         and oid(i["expectedHeadOid"]) and set(i["fileChanges"])=={"additions"}
         and len(i["fileChanges"]["additions"])==1
         and i["fileChanges"]["additions"][0]["path"]==envelope["path"],"wire-scope")
    raw=json.dumps(request,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")
    need(0<len(raw)<=MAX_REQUEST,"request-cap")
    return raw

def explicit_tls(ambient=None):
    """No ambient key-log capture, never modify global environment."""
    ambient=os.environ if ambient is None else ambient
    need(not ambient.get("SSLKEYLOGFILE"),"ambient-tls-keylog")
    # create_default_context may enable SSLKEYLOGFILE automatically.
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_default_certs(ssl.Purpose.SERVER_AUTH)
    need(ctx.verify_mode==ssl.CERT_REQUIRED and ctx.check_hostname is True
         and getattr(ctx,"keylog_filename",None) is None,"tls-context")
    return ctx



class ExactNativeHTTP:
    """Only two exact approved envelopes, one per label per instance.
    No network client constructed by CLI or offline tests; tests inject an
    inert HTTPSConnection. No proxy discovery, redirect, retry, logging or
    token retrieval. This is native transport capability, not authorization.
    """
    def __init__(self, token, grant, context, connection_factory=None, monotonic=None):
        need(type(token) is str and 0<len(token)<=4096 and all(33<=ord(c)<=126 for c in token),"token-shape")
        self._tls=explicit_tls()
        self._token=token
        self._allowed={e["label"]:e for e in prepare(grant,context)}
        self._used=set();self._lock=threading.Lock()
        self._factory=http.client.HTTPSConnection if connection_factory is None else connection_factory
        self._clock=time.monotonic if monotonic is None else monotonic

    def post_exact(self,envelope):
        # Consume label before network. No repeat even when no side effect.
        with self._lock:
            label=envelope.get("label")
            need(label in self._allowed and envelope==self._allowed[label] and label not in self._used,"native-envelope-or-replay")
            self._used.add(label)
        body=wire(envelope);conn=None
        try:
            deadline=self._clock()+CALL_TIMEOUT
            conn=self._factory(HOST,443,timeout=CALL_TIMEOUT,context=self._tls)
            conn.request("POST",PATH,body=body,headers={
                "Authorization":"Bearer "+self._token,
                "Accept":"application/json","Content-Type":"application/json",
                "User-Agent":"agent-ops-synthetic-ledger-pilot"
            })
            response=conn.getresponse()
            # No redirect, status retry, response from another host or auth
            # fallback. Strict rate evidence; no hidden retry after denial.
            if type(response.status) is not int or response.status!=200:
                return {"status":"http-hold","body":b"","rate_remaining":None}
            if response.getheader("Retry-After") is not None:
                return {"status":"rate-hold","body":b"","rate_remaining":None}
            remaining=response.getheader("X-RateLimit-Remaining")
            if type(remaining) is not str or not remaining.isascii() or not remaining.isdigit() or len(remaining)>10:
                return {"status":"rate-hold","body":b"","rate_remaining":None}
            size=response.getheader("Content-Length")
            if size is not None:
                need(type(size) is str and size.isascii() and size.isdigit() and len(size)<=10
                     and int(size)<=MAX_RESPONSE,"response-cap")
            data=bytearray()
            while True:
                budget=deadline-self._clock()
                need(budget>0,"response-deadline")
                if conn.sock is not None:conn.sock.settimeout(min(CALL_TIMEOUT,budget))
                chunk=response.read1(min(8192,MAX_RESPONSE+1-len(data)))
                need(type(chunk) is bytes,"response-type")
                if not chunk:break
                data.extend(chunk)
                need(len(data)<=MAX_RESPONSE,"response-cap")
            need(self._clock()<deadline and (size is None or len(data)==int(size)),"response-truncated")
            return {"status":"ok","body":bytes(data),"rate_remaining":int(remaining)}
        except (ValueError,TypeError,KeyError,OSError,http.client.HTTPException,ssl.SSLError):
            # No exception string, address, body, credential or raw error logs.
            return {"status":"transport-hold","body":b"","rate_remaining":None}
        finally:
            if conn is not None:conn.close()


def normalize(envelope,raw_response,clock,verified_rejection):
    """No native stale error enum is documented. Only independently verified
    provider-specific rejection evidence bound to exact request+response can
    yield a normalized cause. Unknown/generic errors remain HOLD.
    """
    out={"label":envelope["label"],"request_sha256":envelope["request_sha256"],
         "outcome":"unknown","oid":None,"ref":None,"explicit_expected_head_rejection":False,
         "observed_at":clock()}
    try:
        need(type(raw_response) is dict and set(raw_response)=={"status","body","rate_remaining"}
             and raw_response["status"]=="ok" and type(raw_response["body"]) is bytes
             and 0<len(raw_response["body"])<=MAX_RESPONSE
             and positive(raw_response["rate_remaining"]),"response-boundary")
        body=raw_response["body"];d=strict_json(body)
        need(type(d) is dict and set(d)<={"data","errors","extensions"},"response-shape")
        errors=d.get("errors")
        if errors:
            # Partial data, generic failures and unknown proof are not stale.
            need(type(errors) is list and 0<len(errors)<=4 and d.get("data") in (None,{"createCommitOnBranch":None}),"error-shape")
            expected={"request_sha256":envelope["request_sha256"],"response_sha256":sha(body),
                      "expected_head":envelope["request"]["variables"]["input"]["expectedHeadOid"],
                      "normalized_cause":"expected-head-rejection","verified":True}
            proof=verified_rejection(envelope,body)
            need(type(proof) is dict and proof==expected and proof["verified"] is True,"rejection-unverified")
            out["outcome"]="expected-head-rejection";out["explicit_expected_head_rejection"]=True
            return out
        need(errors is None or errors==[],"errors-shape")
        data=d.get("data");need(type(data) is dict and set(data)=={"createCommitOnBranch"},"mutation-shape")
        result=data["createCommitOnBranch"]
        need(type(result) is dict and set(result)=={"commit","ref"} and result["ref"]=={"prefix":"refs/heads/","name":REF.removeprefix("refs/heads/")}
             and type(result["commit"]) is dict and set(result["commit"])=={"oid"} and oid(result["commit"]["oid"]),"mutation-identity")
        out["outcome"]="success";out["oid"]=result["commit"]["oid"];out["ref"]=REF
        return out
    except (ValueError,TypeError,KeyError,OSError,UnicodeError,RecursionError):
        return out


def execute_native_pair(grant,context,transport,one_use_gate,verified_rejection,read_final,clock):
    """Execute exact one concurrent pair under a separately established
    one-use authority bridge. A live bridge is NOT implemented. Tests call
    this with inert metadata callbacks and fake HTTPSConnection only.
    """
    hold={"result":"HOLD","write_authority":False,"hosted":False,"winner":None}
    try:
        grant,context=copy.deepcopy((grant,context))
        envelopes=prepare(grant,context)
        claim={"grant_sha256":digest(grant),"run_id":grant["run_id"],"attempt":1,
               "request_sha256":[e["request_sha256"] for e in envelopes]}
        # Actual provider must prove definite newly consumed one-use grant,
        # including noncommitted timeout/reentry. No fake durable ledger claim.
        want={**claim,"newly_consumed":True}
        got=one_use_gate(claim)
        need(type(got) is dict and got==want and got["newly_consumed"] is True,"one-use-unverified")
        now=clock();need(positive(now) and context["now"]<=now<grant["expires_at"],"grant-expired")
        start=threading.Barrier(2)
        def one(e):
            start.wait(timeout=3)
            at=clock()
            need(positive(at) and now<=at<grant["expires_at"],"prewrite-time")
            response=transport.post_exact(e)
            return normalize(e,response,clock,verified_rejection)
        # exactly 2 submissions; no retry/rebase/third write even if timeout.
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(one,e) for e in envelopes]
            observations=[f.result(timeout=CALL_TIMEOUT+5) for f in futures]
        # Avoid final read if either response lacks attributable outcome.
        need({r["outcome"] for r in observations}=={"success","expected-head-rejection"},"pair-hold")
        final=read_final(grant,envelopes,observations)
        return classify(grant,context,envelopes,observations,final)
    except (ValueError,TypeError,KeyError,OSError,RecursionError,threading.BrokenBarrierError,concurrent.futures.TimeoutError):
        return hold


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    # Even flipping LIVE_AUTHORITY_BRIDGE does not create a token/connection.
    # Native operator-approved bridge and source activation separately absent.
    print("HOLD: native pilot authority bridge not verified")
    return 2


if __name__=="__main__":sys.exit(main())
