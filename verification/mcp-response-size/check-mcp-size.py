import json, math
if not __debug__:
    raise SystemExit("Verification requires assertions (no -O)")
K = "reported_compact_jsonrpc_bytes"
S = "synthetic_utf8_sample_bytes"
MAX = (1 << 53) - 1
def project(kind, value):
    if kind not in (K, S): return ("unsupported", "invalid", None)
    if value is None: return (kind, "unknown", None)
    if type(value) is int:
        integral = value
    elif type(value) is float and math.isfinite(value) and value.is_integer():
        integral = int(value)
    else:
        return (kind, "invalid", None)
    if not 0 <= integral <= MAX: return (kind, "invalid", None)
    return (kind, "known", integral)
values = [(None,"unknown"),(0,"known"),(1,"known"),(16,"known"),(MAX,"known"),(-1,"invalid"),(1.5,"invalid"),(True,"invalid"),("1","invalid"),(MAX+1,"invalid"),(float("nan"),"invalid"),(float("inf"),"invalid"),({},"invalid"),([],"invalid")]
worlds = []
for k in (K,S,"unverified"):
    for v, state in values:
        oracle = ("unsupported","invalid",None) if k=="unverified" else (k,state,v if state=="known" else None)
        worlds.append((k,v,oracle))
# Identical literal JSON boundary cases on both language runtimes.
shared_json=[
    ("1.0","known",1),("1e0","known",1),("-0.0","known",0),("0e5","known",0),
    ("1.5","invalid",None),("1e-1","invalid",None),("9007199254740991.0","known",MAX),
    ("9007199254740992.0","invalid",None),("-1.0","invalid",None),("true","invalid",None),
    ("false","invalid",None),("null","unknown",None),('"1.0"',"invalid",None),("1e400","invalid",None)
]
for k in (K,S,"unverified"):
    for wire,state,expected_bytes in shared_json:
        oracle=("unsupported","invalid",None) if k=="unverified" else (k,state,expected_bytes)
        worlds.append((k,json.loads(wire),oracle))
def matches(result, expected):
    return result==expected and (result[1]!="known" or type(result[2]) is int)
assert all(matches(project(k,v),e) for k,v,e in worlds)
# Deliberate legacy regression: float representation is rejected, despite
# mathematically integral post-parse value. Literal case must detect it.
def legacy(k,v):
    if type(v) is float: return (k,"invalid",None)
    return project(k,v)
assert not matches(legacy(K,json.loads("1.0")),(K,"known",1))
assert not matches((K,"known",1.0),(K,"known",1))
assert not matches((K,"known",-0.0),(K,"known",0))
def agg(rows):
    result=[]
    for k in (K,S):
        group=[x for x in rows if x[0]==k]
        inputs=sorted(v for _,s,v in group if s=="known")
        rank=lambda p:inputs[math.ceil(len(inputs)*p)-1] if inputs else None
        result.append((k,len(inputs),sum(s=="unknown" for _,s,_ in group),sum(s=="invalid" for _,s,_ in group),str(sum(inputs)) if inputs else None,rank(.5),rank(.95)))
    return result
E=lambda k,n,u,i,s,p,q:(k,n,u,i,s,p,q)
samples=[([], [E(K,0,0,0,None,None,None),E(S,0,0,0,None,None,None)]), ([(K,"unknown",None),(K,"invalid",None),(S,"known",0)], [E(K,0,1,1,None,None,None),E(S,1,0,0,"0",0,0)]), ([(K,"known",20),(K,"known",0),(K,"known",10),(K,"unknown",None),(S,"known",3),(S,"known",7)], [E(K,3,1,0,"30",10,20),E(S,2,0,0,"10",3,7)]), ([(K,"known",MAX),(K,"known",MAX)],[E(K,2,0,0,"18014398509481982",MAX,MAX),E(S,0,0,0,None,None,None)]), ([(K,"known",i) for i in range(1,21)],[E(K,20,0,0,"210",10,19),E(S,0,0,0,None,None,None)]), ([(K,"known",MAX),(K,"known",2)],[E(K,2,0,0,"9007199254740993",2,MAX),E(S,0,0,0,None,None,None)])]
assert all(agg(rows)==e for rows,e in samples)
known=[("",0),("A",1),("\u00e9",2),("\u6f22",3),("\U0001f642",4),("a\u00e9\u6f22\U0001f642",10),("e\u0301",3),("\r\n",2)]
assert all(len(s.encode("utf-8"))==n for s,n in known)
try: "\ud800".encode("utf-8")
except UnicodeEncodeError: pass
else: raise AssertionError("lone surrogate not refused")
print(json.dumps({"synthetic_scalar_worlds":len(worlds),"shared_json_worlds":len(shared_json)*3,"legacy_representation_control":True,"canonical_integer_controls":2,"exact_mismatches":0,"known":sum(e[1]=="known" for _,_,e in worlds),"aggregate_batches":len(samples),"utf8_literal_cases":len(known),"lone_surrogate_refused":True,"actual_provider_calls":0,"filesystem_writes":0}))