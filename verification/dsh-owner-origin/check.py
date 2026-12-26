"""Bounded source-bound DSH HTTP origin policy, using only local mock transport."""
import ast
import contextlib
import hashlib
import ipaddress
import itertools
import io
import re
import threading
import json
import pathlib
import sys
import types
import uuid
from urllib.parse import parse_qs, urlsplit, urlunsplit
from typing import Any, Iterator
import httpx

ROOT = pathlib.Path(__file__).resolve().parents[2]
BASE_SHA = 'b260f1653d77d89f0428192ea6f03af257d5ba7d0c6a560dcb0914637b189d89'
CAND_SHA = '4b3d5d8c558b78a65cb0134b8724c4c413e3a50ed77f3417e996b74c53c04b90'
NAMES = {'_local_origin', '_admit_owner_url', '_origin', '_open_owner_client', '_rpc'}
def need(ok, why):
    if not ok:
        raise RuntimeError(why)
def digest(b):
    return hashlib.sha256(b).hexdigest()
class Error(RuntimeError):
    pass
def scope(raw, names):
    return {n.name:n for n in ast.parse(raw).body if isinstance(n, ast.FunctionDef) and n.name in names}
def load(raw, handler=None):
    funcs = scope(raw, NAMES)
    need(set(funcs)==NAMES, 'function coverage')
    real = httpx.Client
    def factory(*a, **k):
        need(handler is not None, 'unplanned HTTP client')
        return real(*a, **k, transport=httpx.MockTransport(handler))
    proxy = types.SimpleNamespace(Client=factory, Timeout=httpx.Timeout, HTTPError=httpx.HTTPError, InvalidURL=httpx.InvalidURL)
    env = dict(ipaddress=ipaddress, urlsplit=urlsplit, urlunsplit=urlunsplit, parse_qs=parse_qs,
               DshConnectError=Error, httpx=proxy, contextmanager=contextlib.contextmanager,
               Iterator=Iterator, Any=Any, uuid=uuid, re=re)
    exec(compile(ast.Module(body=list(funcs.values()),type_ignores=[]), '<source-exact>', 'exec'),env)
    return env
def cases():
    # Host classifications are literal fixture labels, not derived by the code under test.
    for expected,selected,foreign in [('192.168.1.20','192.168.1.20','192.0.2.10'),
                                      ('2001:db8::1','[2001:db8::1]','[2001:db8::2]')]:
        hosts=[(selected,True),('127.0.0.1',True),('[::1]',True),(foreign,False),('fixture.invalid',False)]
        for (host,allowed),(scheme,schemeok),(suffix,port),(query,tokenok),userinfo,fragment,fixed in itertools.product(
            hosts,[('http',True),('https',True),('ftp',False)],
            [(':3080',3080),(':3081',3081),(':0',0),(':65536',65536),('',None)],
            [('?token=test',True),('?token=',False),('?x=1',False),('?token=x&token=y',False)],
            ['', 'fixture@'],['','#fragment'],[0,3080]):
            effective = port if port is not None else (443 if scheme=='https' else 80)
            want = allowed and schemeok and 1<=effective<=65535 and (fixed==0 or fixed==effective) and tokenok and not userinfo and not fragment
            url=f'{scheme}://{userinfo}{host}{suffix}/fixture{query}{fragment}'
            yield (url,expected,fixed,want)
def check_admission(raw):
    f=load(raw)['_admit_owner_url']; accepted=rejected=errors=0
    for url,host,port,want in cases():
        got=f(url,host,port)
        if want: accepted+=1
        else: rejected+=1
        if (got is not None)!=want: errors+=1
        if got is not None and want:
            need(got==url.split('?')[0]+'/', 'base path preservation')
    need(accepted>0 and rejected>0, 'vacuous corpus')
    return accepted,rejected,errors
def login(raw, route):
    seen=[]
    def handler(req):
        seen.append((req.method,str(req.url),req.headers.get('cookie','')))
        if len(seen)<=len(route):
            return httpx.Response(303,headers={'Location':route[len(seen)-1], 'Set-Cookie':'fixture=yes; Path=/'})
        return httpx.Response(200)
    e=load(raw,handler)
    try:
        with e['_open_owner_client']('http://192.168.1.20:3080/?token=fixture'):
            ok=True
    except Error:
        ok=False
    return ok,seen
def login_cases(raw):
    failures=0; count=0; good=0; bad=0
    # Route labels encode independent allowed origin: relative/same absolute, changed scheme, host or port.
    labels=[('/local',True),('http://192.168.1.20:3080/local',True),
            ('http://192.0.2.10:3080/local',False),('https://192.168.1.20:3080/local',False),
            ('http://192.168.1.20:3081/local',False)]
    for n in range(4):
        for route in itertools.product(labels,repeat=n):
            first_bad=next((i for i,(_,allowed) in enumerate(route) if not allowed),None)
            wanted=first_bad is None
            expected_count=(len(route)+1 if wanted else first_bad+1)
            ok,seen=login(raw,[x for x,_ in route])
            count+=1; good+=wanted; bad+=not wanted
            if ok!=wanted or len(seen)!=expected_count: failures+=1
            elif wanted and n and 'fixture=yes' not in seen[-1][2]: failures+=1
    # bounded five hops; the sixth response must not initiate another request.
    for n in (5,6,7):
        ok,seen=login(raw,['/local']*n);count+=1
        good+=n==5;bad+=n!=5
        if ok!=(n==5) or len(seen)!=6: failures+=1
    return count,good,bad,failures
def rpc_control(raw):
    seen=[]
    def handler(req):
        seen.append(str(req.url))
        return httpx.Response(307,headers={'Location':'http://192.0.2.10:3080/fixture'})
    e=load(raw,handler)
    with httpx.Client(transport=httpx.MockTransport(handler),follow_redirects=True) as c:
        try:
            e['_rpc'](c,'http://192.168.1.20:3080/','fixture',{})
        except (Error,httpx.HTTPError):
            pass
        else:
            raise RuntimeError('redirect admitted')
    return len(seen)==1
def mutate(raw, before, after):
    need(raw.count(before)==1,'mutation anchor')
    return raw.replace(before,after,1)
def normalization_control(raw, malformed=False):
    seen=[]
    def handler(req):
        seen.append(str(req.url)); return httpx.Response(200)
    class Client(httpx.Client):
        def build_request(self,*args,**kwargs):
            # Independent witness: the prepared request has a different authority.
            return httpx.Request("GET", "http://fixture.invalid:3080/" if malformed else "http://192.0.2.10:3080/")
    env=load(raw,handler)
    env['httpx'].Client=lambda *a,**k: Client(*a,**k,transport=httpx.MockTransport(handler))
    try:
        with env['_open_owner_client']('http://192.168.1.20:3080/?token=fixture'):
            return False
    except Error:
        return not seen
def malformed_redirect_control(raw):
    seen=[]
    def handler(req):
        seen.append(str(req.url)); return httpx.Response(303,headers={'Location':'http://[invalid'})
    env=load(raw,handler)
    try:
        with env['_open_owner_client']('http://192.168.1.20:3080/?token=fixture'):
            return False
    except Error:
        return len(seen)==1
def redaction_controls(raw):
    tree=ast.parse(raw)
    env=load(raw)
    consts=[n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id in {'_ANSI_RE','_URL_RE','_TOKEN_QUERY_RE'} for t in n.targets)]
    host=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='DshWebHost')
    methods=[n for n in host.body if isinstance(n,ast.FunctionDef) and n.name in {'_read_output','_startup_failure'}]
    need(len(consts)==3 and len(methods)==2,'diagnostic scope')
    funcs=list(scope(raw,{'_redact'}).values())
    need(len(funcs)==1,'redaction function')
    exec(compile(ast.Module(body=consts+funcs+methods,type_ignores=[]),'<diagnostic-source>','exec'),env)
    count=0; problems=0
    for key,(authority,admitted),padding in itertools.product(('token','%74oken'), [('192.168.1.20:3080',True),('192.0.2.10:3080',False),('fixture.invalid:3080',False),('192.168.1.20:0',False)], (0,100,570,700)):
        url=f'http://{authority}/?{key}=fixture-marker'
        obj=types.SimpleNamespace(proc=types.SimpleNamespace(stdout=io.StringIO('listen EADDRINUSE '+'x'*padding+' '+url+'\\n')), _tail=[],_ready=threading.Event(),_eof=threading.Event(),expected_host='192.168.1.20',expected_port=3080,base_url=None,_token_url=None)
        env['_read_output'](obj)
        diag=env['_startup_failure'](obj,3)
        count+=1
        if obj._ready.is_set()!=admitted or 'fixture-marker' in diag or url in diag or 'port is in use' not in diag: problems+=1
    return count,problems
def main():
    need(len(sys.argv)==2,'supply exact prior PR source file')
    base=pathlib.Path(sys.argv[1]).read_bytes(); raw=(ROOT/'src/agentops/dsh_connect.py').read_bytes()
    need(digest(base)==BASE_SHA and digest(raw)==CAND_SHA,'source identity')
    for f in ('_desktop_launch','build_launch'):
        need(ast.dump(scope(base,{f})[f])==ast.dump(scope(raw,{f})[f]),'launch regression')
    cand=raw.decode()
    a,r,err=check_admission(cand); n,g,b,re=login_cases(cand)
    dc,de=redaction_controls(cand)
    need(err==0 and re==0 and rpc_control(cand) and dc==32 and de==0 and normalization_control(cand) and normalization_control(cand,True) and malformed_redirect_control(cand),'candidate policy mismatch')
    mutations={
        'host':('if address != expected and address not in','if False and address != expected and address not in'),
        'port':('if expected_port != 0 and port != expected_port:', 'if False and expected_port != 0 and port != expected_port:'),
        'token':('if len(tokens) != 1 or not tokens[0] or parsed.fragment:', 'if parsed.fragment:'),
        'redirect':('if request is None or _local_origin(str(request.url)) != origin:', 'if request is None:'),
        'redirect_budget':('for _ in range(5):','for _ in range(8):'),
        'initial_normalization':('if _local_origin(str(first.url)) != origin:', 'if False:'),
        'log_redaction':('line = re.sub(r"https?://\\S+", "<redacted-url>", line, flags=re.IGNORECASE)', 'line = line'),
        'rpc_redirect':('headers={"Origin": _origin(base_url)},\n            follow_redirects=False,','headers={"Origin": _origin(base_url)},\n            follow_redirects=True,'),
    }
    results={}
    for name,(old,new) in mutations.items():
        mutated=mutate(cand,old,new)
        if name in ('host','port','token'): caught=check_admission(mutated)[2]>0
        elif name=='rpc_redirect': caught=not rpc_control(mutated)
        elif name=='initial_normalization': caught=not normalization_control(mutated)
        elif name=='log_redaction': caught=redaction_controls(mutated)[1]>0
        else: caught=login_cases(mutated)[3]>0
        need(caught,'mutation survived: '+name);results[name]=caught
    print(json.dumps(dict(source_sha256=CAND_SHA,baseline_sha256=BASE_SHA,admission={'accepted':a,'rejected':r,'mismatch':err},redirect={'cases':n,'passed_paths':g,'refused_paths':b,'mismatch':re},rpc_refusal=True,prepared_origin_controls=2,malformed_redirect_control=True,diagnostic_controls={'cases':dc,'mismatch':de},unchanged_launch_functions=2,mutations=results,scope='bounded literal IP/port/token and mocked HTTP requests only; no real DSH, socket, DNS, credentials or service identity'),sort_keys=True))
if __name__=='__main__': main()
