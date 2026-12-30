"""Independent literal route/oracle and complete mocked wire/reader controls."""
import copy
import importlib.util
import json
import os
import tempfile
from itertools import product
from pathlib import Path
import sys
import types
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
t=module("reader",ROOT/"scripts/read-contributors-transport.py")
f=module("fixtures",ROOT/"verification/contributors-planner/check.py")
ns=f.m.load_pure(f.m.SOURCE.read_bytes())

def need(ok,msg):
    if not ok: raise RuntimeError(msg)

def scope(fixture):
    repo=fixture["repository"]
    return dict(repository=repo,repository_id=f.ALLOWED[repo][0],owner_id=23631165,
                ref=fixture["ref"],sha=fixture["sha"],event=fixture["event"])

def wire(entry):
    body=json.dumps(entry["value"] if entry["status"]!=404 else {"message":"Not Found"}).encode()
    headers=[("Content-Type","application/json; charset=utf-8"),("Content-Length",str(len(body)))]
    if entry["link"]:headers.append(("Link",entry["link"]))
    return entry["status"],headers,body

class Exchange:
    def __init__(self,fixture):
        entries=copy.deepcopy(fixture["reads"])
        entries.extend((copy.deepcopy(entries[0]),copy.deepcopy(entries[1])))
        self.entries=entries;self.calls=[]
    def __call__(self,route,timeout,cap):
        need(0<timeout<=10 and 0<cap<=2*1024*1024,"wire limits")
        i=len(self.calls);self.calls.append(route)
        need(i<len(self.entries) and self.entries[i]["route"]==route,"literal exact sequence")
        e=self.entries[i]
        return e["wire"] if "wire" in e else wire(e)

def holds(fn):
    try:fn()
    except (t.Hold,f.m.Hold):return True
    return False

def run(mod,fixture,exchange):
    return mod.preview(f.m,ns,scope(fixture),exchange)

def main():
    worlds=0
    for repo,existing,ack,crlf,multipage in product(f.ALLOWED,(False,True),(False,True),(False,True),(False,True)):
        fixture,orig,want=f.fixture(repo,existing_text=existing,ack=ack,crlf=crlf,multipage=multipage)
        ex=Exchange(fixture);r,o,c=run(t,fixture,ex)
        need(o==orig and c==({} if existing else want),"independent literal READMEs")
        need(r["evidence"]=="SYNTHETIC_TRANSPORT_ONLY" and r["actual_provider_calls"] is False
             and r["writer_authority"] is False and not r["runtime_schedule"]
             and len(ex.calls)==len(ex.entries)==r["read_count"],"scope versus proof")
        need("FixtureAlice" not in json.dumps(r) and "FixtureBob" not in json.dumps(r),"privacy")
        worlds+=1
    fixture,*_=f.fixture(other_open=True);ex=Exchange(fixture);run(t,fixture,ex)
    need(len(ex.calls)==len(ex.entries),"unrelated open positive")
    negatives=0
    def reject(fn):
        nonlocal negatives
        need(holds(fn),"negative admitted");negatives+=1

    fixture,*_=f.fixture()
    sc=scope(fixture)
    for key,value in [("repository","altsun/agent-ops"),("repository_id",float(sc["repository_id"])),
                      ("owner_id",True),("ref","refs/heads/other"),("sha","a"*39),("event","pull_request_target")]:
        bad={**sc,key:value};ex=Exchange(fixture)
        reject(lambda:t.BoundedReads(ns,bad,ex,synthetic=True))
        need(not ex.calls,"scope zero wire")
    for route in ["/repos/altsun/agent-ops", "https://api.github.com/repos/altsun/forklens",
                  "//evil.invalid/repos/altsun/forklens", "/repos/altsun/forklens/%2e%2e",
                  "/repos/altsun/forklens/git/ref/heads/main?extra=1","/repos/altsun/forklens/issues",
                  "/repos/altsun/forklens/pulls?state=closed&base=main&sort=created&direction=asc&per_page=100&page=21",
                  "/repos/altsun/forklens/pulls?state=closed&base=main&sort=created&direction=asc&per_page=100&page=1&page=2",
                  "/repos/altsun/forklens/git/commits/"+"c"*40]:
        ex=Exchange(fixture);api=t.BoundedReads(ns,sc,ex,synthetic=True)
        reject(lambda:api.request(route));need(not ex.calls,"route zero wire")
    # Reject all ASCII C0/DEL before urlsplit normalization (including
    # the actual independently reported leading NUL witness).
    for control in (*range(32),127):
        for route in (chr(control)+"/repos/"+sc["repository"],"/repos/"+sc["repository"]+chr(control)):
            ex=Exchange(fixture);api=t.BoundedReads(ns,sc,ex,synthetic=True)
            reject(lambda:api.request(route));need(not ex.calls,"raw control zero wire")
    for method,body in [("POST",None),("GET",b""),("PATCH",b"{}")]:
        ex=Exchange(fixture);api=t.BoundedReads(ns,sc,ex,synthetic=True)
        reject(lambda:api.request("/repos/"+sc["repository"],method,body));need(not ex.calls,"method zero wire")
    ex=Exchange(fixture);api=t.BoundedReads(ns,sc,ex,synthetic=True)
    reject(lambda:api.request(ex.entries[1]["route"]));need(not ex.calls,"initial identity before reads")

    def badwire(status=None,headers=None,raw=None,at=0,fixture=fixture,live=False):
        ex=Exchange(fixture);entry=ex.entries[at];a,b,c=wire(entry)
        entry["wire"]=(a if status is None else status,b if headers is None else headers,c if raw is None else raw)
        if live:
            api=t.BoundedReads(ns,scope(fixture),ex,synthetic=False)
            repo=fixture["repository"];rid,base,fork,files=ns["REPOS"][repo]
            return lambda:f.m.plan_from_reader(ns,repo,rid,base,fork,files,fixture["sha"],api,
                                              evidence="UNVERIFIED_TRANSPORT",provider_calls=None),ex
        return lambda:run(t,fixture,ex),ex
    a,b,c=wire(fixture["reads"][0])
    for status in (301,302,307,308,304,401,403,429,500,True):
        fn,ex=badwire(status=status);reject(fn);need(len(ex.calls)==1,"no retry")
    for headers in (b+[("Location","https://evil.invalid")],b+[("Link","foreign")],b+[("Content-Length",str(len(c)))],
                    b+[("Content-Encoding","gzip")],b+[("Transfer-Encoding","chunked")],
                    [("Content-Type","text/html"),b[1]], [b[0],("Content-Length","1")], [b[0]],
                    b+[("Retry-After","1")]):
        fn,ex=badwire(headers=headers);reject(fn);need(len(ex.calls)==1,"header stop")
    for raw in (b'{"id":1,"id":2}',b'{"id":NaN}',b'bad',b'x'*(t.MAX_RESPONSE+1)):
        fn,ex=badwire(headers=[b[0],("Content-Length",str(len(raw)))],raw=raw);reject(fn)
    # Exact metadata drift and revision drift at the added final observations.
    ex=Exchange(fixture);ex.entries[-2]["value"]["id"]=42;reject(lambda:run(t,fixture,ex))
    ex=Exchange(fixture);ex.entries[-1]["value"]["object"]["sha"]="c"*40;reject(lambda:run(t,fixture,ex))
    ex=Exchange(fixture);ex.entries[0]["value"]["private"]=True;reject(lambda:run(t,fixture,ex));need(len(ex.calls)==1,"metadata before scope")
    fixture2,*_=f.fixture(multipage=True);ex=Exchange(fixture2);ex.entries[2]["link"]=ex.entries[2]["link"].replace("api.github.com","evil.invalid")
    reject(lambda:run(t,fixture2,ex));need(len(ex.calls)==3,"foreign link not followed")
    ex=Exchange(fixture2);ex.entries[2]["link"]="";reject(lambda:run(t,fixture2,ex))
    ex=Exchange(fixture);idx=next(i for i,e in enumerate(ex.entries) if e["status"]==404)
    fn,ex=badwire(at=idx,live=True);reject(fn);need(len(ex.calls)==idx+1,"live unknown 404 hold")
    ex=Exchange(fixture);api=t.BoundedReads(ns,sc,ex,synthetic=True);api.count=t.MAX_READS
    reject(lambda:api.request("/repos/"+sc["repository"]));need(not ex.calls,"read cap")
    ex=Exchange(fixture);api=t.BoundedReads(ns,sc,ex,synthetic=True);api.bytes=t.MAX_TOTAL
    reject(lambda:api.request("/repos/"+sc["repository"]));need(not ex.calls,"byte cap")
    ex=Exchange(fixture);clock=iter((0.0,121.0));api=t.BoundedReads(ns,sc,ex,synthetic=True,clock=lambda:next(clock))
    reject(lambda:api.request("/repos/"+sc["repository"]));need(not ex.calls,"elapsed budget")
    ex=Exchange(fixture);clock=iter((0.0,0.0,0.0,11.0));api=t.BoundedReads(ns,sc,ex,synthetic=True,clock=lambda:next(clock))
    reject(lambda:api.request("/repos/"+sc["repository"]));need(len(ex.calls)==1,"slow response")
    # Independent transport admission matrix; positive and negative wire
    # counts observable rather than deriving expected outcomes from guards.
    admission_worlds=admitted_worlds=fp=fn=0
    for repo,method,body_present,foreign,correct_owner in product(f.ALLOWED,("GET","POST"),(False,True),(False,True),(False,True)):
        fixture3,*_=f.fixture(repo)
        sc3=scope(fixture3)
        if not correct_owner:sc3["owner_id"]=1
        ex3=Exchange(fixture3)
        route="/repos/"+("altsun/agent-ops" if foreign else repo)
        expected=method=="GET" and not body_present and not foreign and correct_owner
        try:
            api3=t.BoundedReads(ns,sc3,ex3,synthetic=True)
            api3.request(route,method,b"" if body_present else None)
            got=True
        except t.Hold:got=False
        fp+=int(got and not expected);fn+=int(expected and not got)
        admission_worlds+=1;admitted_worlds+=int(got)
        need(len(ex3.calls)==int(expected),"literal transport admission/zero-wire")
    need(admission_worlds==64 and admitted_worlds==4 and fp==fn==0,"admission nonvacuity")
    # Actual inert TLS constructor under a synthetic ambient key-log setting.
    # No socket is opened; a create_default_context regression would create
    # the synthetic key log immediately, even before the first connection.
    with tempfile.TemporaryDirectory(prefix="reader-synthetic-tls-") as tmp:
        log=Path(tmp)/"synthetic-only.keys"
        with patch.dict(os.environ,{"SSLKEYLOGFILE":str(log)}):
            ctx=t.tls_context()
            need(ctx.keylog_filename is None and not log.exists()
                 and ctx.verify_mode==t.ssl.CERT_REQUIRED and ctx.check_hostname,"ambient key log")
    # Actual stdlib adapter call intercepted entirely; no socket/DNS/provider.
    class Response:
        status=200
        def __init__(self):self.chunks=[c,b""]
        def getheaders(self):return b
        def read1(self,n):return self.chunks.pop(0)
    calls=[]
    class Conn:
        sock=None
        def __init__(self,host,port,**kwargs):calls.append(("connect",host,port,kwargs))
        def request(self,method,route,**kwargs):calls.append(("request",method,route,kwargs))
        def getresponse(self):return Response()
        def close(self):calls.append(("close",))
    with patch.object(t.http.client,"HTTPSConnection",Conn):
        w=t.HttpsGet("synthetic_token",ns,sc)
        need(w("/repos/"+sc["repository"],10.0,t.MAX_RESPONSE)==(a,b,c),"actual wire return")
        need(calls[0][1:3]==("api.github.com",443) and calls[0][3]["context"].check_hostname
             and calls[1][1:3]==("GET","/repos/"+sc["repository"]) and "body" not in calls[1][3]
             and calls[1][3]["headers"]["Authorization"]=="Bearer synthetic_token" and calls[2]==("close",),"wire identity")
        n=len(calls);reject(lambda:w("/repos/altsun/agent-ops",10.0,t.MAX_RESPONSE));need(len(calls)==n,"direct scope")
        reject(lambda:t.preview(f.m,ns,sc,w));need(len(calls)==n,"no live entry")

    # Actual source omission mutations and independent distinguishing witnesses.
    source=(ROOT/"scripts/read-contributors-transport.py").read_text(encoding="utf-8")
    mutations=[
        ('need(not self._failed and method=="GET" and body is None and type(missing) is bool,"method")',
         'need(not self._failed and type(missing) is bool,"method")',"method"),
        ('need(not u.scheme and not u.netloc and not u.fragment, "route")','need(True,"route")',"route"),
        ('need(not header(headers,"location",2048) and not header(headers,"retry-after",32),"redirect")','need(True,"redirect")',"redirect"),
        ('need(self.synthetic and missing and not link and type(obj) is dict and obj.get("message")=="Not Found","missing")',
         'need(missing and not link and type(obj) is dict and obj.get("message")=="Not Found","missing")',"404"),
        ('need(self.ns["current"](self,self.repo,self.base)==self.sha,"base_drift")','pass',"base"),
        ('need(self._metadata is not None or route==root,"initial_identity")','pass',"initial"),
        ('         and all(32 <= ord(c) < 127 for c in route)\n','',"raw_control"),
        ('    context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)\n    context.load_default_certs(ssl.Purpose.SERVER_AUTH)\n',
         '    context=ssl.create_default_context()\n',"tls_context")]
    killed=0
    for old,new,case in mutations:
        need(source.count(old)==1,"mutation anchor "+case)
        mod=types.ModuleType("mutant");exec(compile(source.replace(old,new),"<mutant>","exec"),mod.__dict__)
        ex=Exchange(fixture)
        if case=="method":
            api=mod.BoundedReads(ns,sc,ex,synthetic=True);api.request("/repos/"+sc["repository"],"POST"); admitted=bool(ex.calls)
        elif case=="route":
            mod.allowed_route("https://api.github.com/repos/"+sc["repository"],sc["repository"],"main",("README.md",),sc["sha"])
            admitted=True
        elif case=="redirect":
            ex.entries[0]["wire"]=(a,b+[("Location","https://evil.invalid")],c);run(mod,fixture,ex);admitted=True
        elif case=="404":
            api=mod.BoundedReads(ns,sc,ex,synthetic=False);rid,base,fork,files=ns["REPOS"][sc["repository"]]
            f.m.plan_from_reader(ns,sc["repository"],rid,base,fork,files,sc["sha"],api);admitted=True
        elif case=="base":
            ex.entries[-1]["value"]["object"]["sha"]="c"*40;run(mod,fixture,ex);admitted=True
        elif case=="raw_control":
            mod.allowed_route("\\x00".encode().decode("unicode_escape")+"/repos/"+sc["repository"],
                              sc["repository"],"main",("README.md",),sc["sha"])
            admitted=True
        elif case=="tls_context":
            with tempfile.TemporaryDirectory(prefix="reader-synthetic-mutant-") as tmp:
                log=Path(tmp)/"synthetic-only.keys"
                with patch.dict(os.environ,{"SSLKEYLOGFILE":str(log)}):
                    try:mod.tls_context()
                    except mod.Hold:pass
                    admitted=log.exists()
        else:
            # Direct request with no prior metadata; use exact route's fixture response.
            ex.entries.pop(0);api=mod.BoundedReads(ns,sc,ex,synthetic=True)
            api.request(ex.entries[0]["route"]);admitted=bool(ex.calls)
        need(admitted,"mutant failed to distinguish "+case);killed+=1
    print(json.dumps(dict(worlds=worlds,FP=0,FN=0,negative_controls=negatives,mutants_killed=killed,
                          survivors=0,actual_github_calls=0,mocked_stdlib_wire=1,
                          admission_worlds=admission_worlds,admitted_worlds=admitted_worlds,
                          admission_FP=fp,admission_FN=fn),sort_keys=True))

if __name__=="__main__":main()
