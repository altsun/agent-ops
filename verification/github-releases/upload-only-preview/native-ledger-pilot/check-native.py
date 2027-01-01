"""Actual dormant native HTTP adapter exercised with inert HTTPSConnection.
No system credential access, network connection or provider execution.
"""
import copy
import json
from pathlib import Path
import ssl
import subprocess
import sys
import threading

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import native_adapter as n
from check import fixture,prepare,REF,REPO,REPO_ID,sha,digest,enc,need

EMPTY=b""
TOKEN="synthetic-token"
NOW=121


class Response:
    def __init__(self,status,body,headers=None):
        self.status=status;self.body=body;self.idx=0
        self.headers={"X-RateLimit-Remaining":"99","Content-Length":str(len(body))}
        if headers:self.headers.update(headers)
    def getheader(self,name):return self.headers.get(name)
    def read1(self,count):
        result=self.body[self.idx:self.idx+count];self.idx+=len(result);return result


class Service:
    """Inert expected-head service plus fake native HTTPS request recorder."""
    def __init__(self,mode="ok"):
        self.g,self.c=fixture();self.envs=prepare(self.g,self.c)
        self.mode=mode;self.head=self.g["genesis"];self.winner=None
        self.lock=threading.Lock();self.calls=[];self.claims=set();self.final_calls=0;self.close_count=0
    def gate(self,claim):
        key=claim["grant_sha256"],claim["run_id"]
        with self.lock:
            new=key not in self.claims;self.claims.add(key)
        return dict(claim,newly_consumed=new)
    def factory(self,host,port,timeout,context):
        need(host=="api.github.com" and port==443 and timeout==n.CALL_TIMEOUT
             and context.verify_mode==ssl.CERT_REQUIRED and context.check_hostname and context.keylog_filename is None,"canonical TLS")
        service=self
        class Connection:
            sock=None
            def request(self,method,path,body,headers):
                need(method=="POST" and path=="/graphql" and headers=={
                    "Authorization":"Bearer "+TOKEN,"Accept":"application/json","Content-Type":"application/json",
                    "User-Agent":"agent-ops-synthetic-ledger-pilot"},"actual native request")
                request=json.loads(body)
                e=next(e for e in service.envs if e["request"]==request)
                with service.lock:
                    service.calls.append(e["label"])
                    if service.mode=="redirect":self.response=Response(302,b"",{"Location":"https://invalid.example"});return
                    if service.mode=="denied":self.response=Response(403,b"");return
                    if service.mode=="rate":self.response=Response(200,b"{}",{"Retry-After":"1"});return
                    if service.mode=="timeout":raise OSError("inert")
                    if service.mode=="over-cap":self.response=Response(200,b"x"*(n.MAX_RESPONSE+1),{"Content-Length":None});return
                    if service.mode=="truncated":self.response=Response(200,b"{}",{"Content-Length":"5"});return
                    if service.mode=="duplicate":self.response=Response(200,b'{"data":null,"data":null}');return
                    expected=request["variables"]["input"]["expectedHeadOid"]
                    if service.head==expected:
                        service.head=sha(e["label"].encode())[:40];service.winner=e["label"]
                        resp={"data":{"createCommitOnBranch":{"commit":{"oid":service.head},
                              "ref":{"prefix":"refs/heads/","name":REF.removeprefix("refs/heads/")}}}}
                        if service.mode=="bad-success-ref":resp["data"]["createCommitOnBranch"]["ref"]["name"]="main"
                    else:
                        resp={"data":{"createCommitOnBranch":None},"errors":[{"message":"synthetic mismatch","type":"synthetic-only"}]}
                        if service.mode=="partial":resp["data"]={"createCommitOnBranch":{"commit":{"oid":"1"*40}}}
                        if service.mode=="unknown-error":resp["errors"]=[{"message":"generic failure"}]
                    self.response=Response(200,enc(resp))
            def getresponse(self):return self.response
            def close(self):
                with service.lock:service.close_count+=1
        return Connection()
    def proof(self,e,body):
        d=json.loads(body)
        # Synthetic-only reason, no claim this is a GitHub error schema.
        if d.get("errors")!=[{"message":"synthetic mismatch","type":"synthetic-only"}]:return {}
        result={"request_sha256":e["request_sha256"],"response_sha256":sha(body),
                "expected_head":self.g["genesis"],"normalized_cause":"expected-head-rejection","verified":True}
        if self.mode=="bad-proof":result["response_sha256"]="0"*64
        return result
    def final(self,grant,envelopes,observations):
        self.final_calls+=1
        win=next(e for e in envelopes if e["label"]==self.winner)
        f={"repo_id":REPO_ID,"ref":REF,"head":self.head,"parents":[grant["genesis"]],
           "signature_verified":True,"signer_id":grant["writer_id"],"complete":True,
           "added":{win["path"]:win["sha256"]},"modified":[],"deleted":[],
           "observed_at":NOW+1,"same_rules_sha256":grant["rules_sha256"],"no_unexpected_trigger":True}
        if self.mode=="unsigned":f["signature_verified"]=False
        if self.mode=="other-signer":f["signer_id"]=99
        if self.mode=="wrong-parent":f["parents"]=["9"*40]
        if self.mode=="extra":f["added"]["other"]="0"*64
        return f


def call(s,transport=None,gate=None,execute=None):
    transport=n.ExactNativeHTTP(TOKEN,s.g,s.c,connection_factory=s.factory) if transport is None else transport
    execute=n.execute_native_pair if execute is None else execute
    return execute(s.g,s.c,transport,s.gate if gate is None else gate,s.proof,s.final,lambda:NOW)


def check():
    s=Service();t=n.ExactNativeHTTP(TOKEN,s.g,s.c,connection_factory=s.factory)
    r=call(s,t);need(r["result"]=="PASS_PREVIEW" and r["write_authority"] is False and sorted(s.calls)==["a","b"]
                     and s.close_count==2 and s.final_calls==1,"native exact pair")
    old=list(s.calls)
    try:t.post_exact(s.envs[0])
    except ValueError:pass
    else:raise RuntimeError("third write allowed")
    need(s.calls==old,"no third native call")
    need(call(s)["result"]=="HOLD" and s.calls==old,"fresh instance cannot replay same consumed grant")
    count=3
    try:n.explicit_tls({"SSLKEYLOGFILE":"synthetic-forbidden"})
    except ValueError:count+=1
    else:raise RuntimeError("ambient keylog allowed")
    ctx=n.explicit_tls({})
    need(ctx.keylog_filename is None and ctx.verify_mode==ssl.CERT_REQUIRED and ctx.check_hostname,"explicit TLS no keylog")
    count+=1
    for mode in ("redirect","denied","rate","timeout","over-cap","truncated","duplicate","bad-success-ref",
                 "partial","unknown-error","bad-proof","unsigned","other-signer","wrong-parent","extra"):
        s=Service(mode);r=call(s)
        need(r["result"]=="HOLD" and r["write_authority"] is False and len(s.calls)==2 and s.close_count==2,"native HOLD "+mode)
        need(s.final_calls==(1 if mode in ("unsigned","other-signer","wrong-parent","extra") else 0),"no extra read "+mode)
        need(call(s)["result"]=="HOLD" and len(s.calls)==2,"no replay after "+mode)
        count+=2
    s=Service();t=n.ExactNativeHTTP(TOKEN,s.g,s.c,connection_factory=s.factory)
    for field,value in (("refName","refs/heads/main"),("repositoryNameWithOwner","altsun/manga-translator")):
        e=copy.deepcopy(s.envs[0]);e["request"]["variables"]["input"]["branch"][field]=value
        e["request_sha256"]=digest(e["request"])
        try:t.post_exact(e)
        except ValueError:count+=1
        else:raise RuntimeError("wrong target")
    need(not s.calls,"bad request never sent")
    for bad_gate in (lambda claim:{},lambda claim:dict(claim,newly_consumed=False),
                     lambda claim:dict(claim,newly_consumed=1),lambda claim:dict(claim,newly_consumed=True,run_id=99)):
        s=Service();need(call(s,gate=bad_gate)["result"]=="HOLD" and not s.calls,"exact one-use gate");count+=1
    # Targeted actual source omissions; no live transport.
    source=(HERE/"native_adapter.py").read_text(encoding="utf-8")
    def mutant(old,new):
        need(source.count(old)==1,"mutation anchor")
        ns={"__file__":str(HERE/"native_adapter.py"),"__name__":"inert_native_mutant"}
        exec(compile(source.replace(old,new),str(HERE/"native_adapter.py"),"exec"),ns);return ns
    m=mutant('label not in self._used','True')
    s=Service();t=m["ExactNativeHTTP"](TOKEN,s.g,s.c,connection_factory=s.factory)
    need(call(s,t)["result"]=="PASS_PREVIEW","mutant baseline");t.post_exact(s.envs[0])
    need(len(s.calls)==3,"third-write omission witness")
    m=mutant('got==want and got["newly_consumed"] is True','True')
    s=Service();need(call(s,gate=lambda claim:{},execute=m["execute_native_pair"])["result"]=="PASS_PREVIEW","gate omission")
    m=mutant('proof==expected and proof["verified"] is True','True')
    s=Service("bad-proof");need(call(s,execute=m["execute_native_pair"])["result"]=="PASS_PREVIEW","proof omission")
    m=mutant('result["ref"]=={"prefix":"refs/heads/","name":REF.removeprefix("refs/heads/")}','True')
    s=Service("bad-success-ref");need(call(s,execute=m["execute_native_pair"])["result"]=="PASS_PREVIEW","ref omission")
    m=mutant('need(not ambient.get("SSLKEYLOGFILE"),"ambient-tls-keylog")','need(True,"ambient-tls-keylog")')
    need(m["explicit_tls"]({"SSLKEYLOGFILE":"synthetic-forbidden"}).keylog_filename is None,"ambient refusal omission")
    # Verify unavailable live CLI is hard stop and no credentials read.
    proc=subprocess.run([sys.executable,"-I","-B",str(HERE/"native_adapter.py")],capture_output=True,text=True,timeout=5)
    need(proc.returncode==2 and proc.stdout.strip()=="HOLD: native pilot authority bridge not verified","CLI hard hold")
    print(json.dumps({"direct_native_controls":count,"adapter_omission_mutants_killed":5,"actual_native_http_transport":"inert-only",
                      "max_mutation_calls":2,"hosted":False,"hard_cli_hold":True},sort_keys=True))


if __name__=="__main__":check()
