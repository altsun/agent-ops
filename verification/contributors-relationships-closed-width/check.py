"""Synthetic fixed-reader capacity and 50-row raw-Link oracle."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
from time import monotonic
import types
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
FIXED = ROOT / "scripts/read-relationships-contributors-transport.py"
ENTRY = ROOT / "scripts/run-relationships-contributors-reader-pilot.py"
COMBINED = ROOT / "verification/contributors-relationships-reader-combined/check.py"
REPO = "altsun/relationships"
RID = 1234370048
PREFIX = "/repos/" + REPO + "/pulls?state=closed&base=main&sort=created&direction=asc&per_page=50&page="
OLD_PREFIX = PREFIX.replace("per_page=50", "per_page=100")
PAGE_BYTES = (1152348, 1077511, 963677)
RESPONSE = 2097152
TOTAL = 8388608


def need(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


q = load("actual_entry", ENTRY)
combined = load("actual_combined_fixture", COMBINED)
enroll, raw_readme = combined.load_fixture(Path("--ci"))
scope, binding = q.context(combined.ENV)
token = combined.D.OPAQUE
mods = q.modules()
planner, transport, p2, ns, fixed, open_scope = mods
need(transport.MAX_RESPONSE == RESPONSE and transport.MAX_TOTAL == TOTAL, "unchanged caps")


def compact(obj):
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=True).encode()


def payload(entry):
    obj = copy.deepcopy(entry["value"])
    limit = entry.get("size")
    if limit is None:
        return compact(obj)
    target = obj[0] if type(obj) is list and obj else obj
    need(type(target) is dict, "synthetic padding object")
    target["synthetic_padding"] = ""
    gap = limit - len(compact(obj))
    need(gap >= 0, "synthetic padding too small")
    target["synthetic_padding"] = "x" * gap
    data = compact(obj)
    need(len(data) == limit, "literal byte size")
    return data


def link(rel, page):
    return (f'<https://api.github.com/repositories/{RID}/pulls?state=closed&base=main&sort=created'
            f'&direction=asc&per_page=50&page={page}>; rel="{rel}"')


def pages(rows, widths, sizes):
    need(len(rows) == sum(widths), "fictional row count")
    result, cursor = [], 0
    for n, width in enumerate(widths, 1):
        links = []
        if n > 1:
            links += [link("prev", n-1), link("first", 1)]
        if n < len(widths):
            links += [link("next", n+1), link("last", len(widths))]
        result.append({"route": PREFIX+str(n), "value": copy.deepcopy(rows[cursor:cursor+width]),
                       "link": ", ".join(links), "size": sizes[n-1] if sizes else None})
        cursor += width
    return result


def build(mode="no-change", widths=(50,50,44), sizes=PAGE_BYTES, rich=True):
    original = combined.make_transcript(enroll, raw_readme, mode)
    entries, closed_seen = [], 0
    for route, value in original.entries:
        if route == PREFIX+"1":
            starter = copy.deepcopy(value)
            extras = [enroll.row(n,23631165,"FixtureOwner") for n in range(10,10+sum(widths)-len(starter))]
            entries.extend(pages(starter+extras,widths,sizes))
            closed_seen += 1
            continue
        e = {"route":route,"value":copy.deepcopy(value),"link":""}
        # Fictional rich metadata/tree/README and older-base compare/PR
        # file/detail responses, no real records or provider content.
        if rich:
            if route == combined.ROOT_ROUTE: e["size"]=30000
            elif "/git/trees/" in route: e["size"]=100000
            elif "/contents/" in route: e["size"]=100000
            elif route == combined.OPEN and value: e["size"]=70000
            elif route == combined.DETAIL: e["size"]=120000
            elif route == combined.FILES: e["size"]=100000
            elif route == combined.COMPARE: e["size"]=350000
        entries.append(e)
    need(closed_seen == 2, "two complete synthetic closed passes")
    return entries


def page_at(entries, n, occurrence=0):
    return [e for e in entries if e["route"] == PREFIX+str(n)][occurrence]


class MockWire:
    """Real HttpsGet reader/framing/caps, entirely inert transport bytes."""
    def __init__(self, entries):
        self.entries = entries
        self.attempts = []
        self.served = []

    def connection(self, host, port, timeout, context):
        need(host=="api.github.com" and port==443 and 0<timeout<=10 and context=="inert-tls", "wire origin")
        owner=self
        class Connection:
            sock=None
            def request(self, method, route, headers):
                need(method=="GET" and headers["Accept-Encoding"]=="identity"
                     and headers["Authorization"]=="Bearer "+token.decode(), "wire GET")
                index=len(owner.attempts)
                need(index<len(owner.entries) and owner.entries[index]["route"]==route, "exact expected route")
                e=owner.entries[index]; owner.attempts.append(route)
                self.raw=payload(e); self.pos=0; self.status=200
                self.headers=[("Content-Type","application/json"),("Content-Length",str(len(self.raw)))]
                if e["link"]:self.headers.append(("Link",e["link"]))
                owner.served.append(0)
            def getresponse(self):return self
            def getheaders(self):return self.headers
            def read1(self,n):
                data=self.raw[self.pos:self.pos+n];self.pos+=len(data);owner.served[-1]+=len(data)
                return data
            def close(self):pass
        return Connection()


def run(entries, picked=mods, mode="no-change"):
    pl,tr,refs,namespace,fx,opened=picked
    wire=MockWire(entries); readers=[]; results=[]; errors=[]
    original_reader=fx.reader; original_plan=pl.plan_from_reader; original_need=tr.need
    def reader(*args,**kwargs):
        api=original_reader(*args,**kwargs);readers.append(api);return api
    def render(*args,**kwargs):
        result=original_plan(*args,**kwargs);results.append(result);return result
    def witness(ok,reason):
        if not ok:errors.append(reason)
        original_need(ok,reason)
    exchange=fx.https(tr,token.decode(),namespace,scope)
    with patch.object(tr.http.client,"HTTPSConnection",wire.connection),patch.object(tr,"tls_context",return_value="inert-tls"),patch.object(fx,"reader",reader),patch.object(pl,"plan_from_reader",render),patch.object(tr,"need",witness):
        try:
            result=q.run_plan(pl,tr,refs,namespace,fx,opened,scope,binding,exchange,synthetic=False)
        except ValueError as exc:
            return False,str(exc),wire,readers[0],errors
    need(len(readers)==len(results)==1 and len(wire.attempts)==len(entries),"complete mock observation")
    plan,old,changes=results[0]
    expected={} if mode=="no-change" else {"README.md":raw_readme.replace(enroll.START+b"\n"+enroll.END,enroll.START+b"\n"+enroll.NEW_LINE+b"\n"+enroll.END)}
    need(old=={"README.md":raw_readme} and changes==expected and result["writer_authority"] is False
         and result["permission_verified"] is False and result["plan_sha256"]==plan["plan_sha256"],
         "literal actual rendered bytes/no authority")
    first=[]
    for e in entries:
        if e["route"].startswith(PREFIX):
            if first and e["route"]==PREFIX+"1":break
            first.extend(e["value"])
    need(plan["closed_count"]==len(first) and result["closed_count"]==len(first)
         and result["eligible_contributors"]==(1 if mode=="no-change" else 2),"literal complete census counts")
    need(result["status"]==("NO_CHANGE" if mode=="no-change" else "PROPOSAL_ONLY"),"actual status")
    need(readers[0].bytes==sum(wire.served)==sum(len(payload(e)) for e in entries),"actual raw byte accounting")
    return True,result["status"],wire,readers[0],errors


def expect(entries,want,reason=None,mode="no-change",picked=mods):
    ok,status,wire,api,errors=run(entries,picked,mode)
    need(ok is want,"wrong decision "+status)
    if reason is not None:
        need(status==reason or reason in errors,"wrong refusal "+status+" expected "+reason)
    return wire,api


def negative(case):
    entries=build(rich=False,sizes=None)
    if case=="wrong-width":
        page_at(entries,1)["link"]=page_at(entries,1)["link"].replace("per_page=50","per_page=100")
    elif case=="foreign":
        page_at(entries,1)["link"]=page_at(entries,1)["link"].replace("api.github.com","other.invalid")
    elif case=="forged-last":
        page_at(entries,1)["link"]=page_at(entries,1)["link"].replace("page=3","page=2")
        page_at(entries,2)["link"]=page_at(entries,2)["link"].replace("page=3","page=2")
    elif case=="missing-terminal":
        page_at(entries,2)["link"]=""
    elif case=="terminal-contradiction":
        page_at(entries,2)["link"]=link("prev",1)+", "+link("first",1)
    elif case=="last-drift":
        page_at(entries,2)["link"]=page_at(entries,2)["link"].replace('page=3>; rel="last"','page=4>; rel="last"')
    elif case=="missing-prev":
        page_at(entries,3)["link"]=link("first",1)
    elif case=="duplicate":
        page_at(entries,2)["value"][0]=copy.deepcopy(page_at(entries,1)["value"][0])
    elif case=="drift":
        page_at(entries,2,1)["value"][0]["id"]+=900000
    elif case=="over-width":
        for occurrence in (0,1):
            page_at(entries,1,occurrence)["value"].append(enroll.row(5000,23631165,"FixtureOwner"))
    elif case=="duplicate-link":
        page_at(entries,1)["link"]+=", "+link("next",2)
    elif case=="empty-nonterminal":
        page_at(entries,1)["value"]=[]
    else:raise RuntimeError("unknown fixture")
    return entries


def route_controls():
    positives=negatives=0
    wire=fixed.https(transport,token.decode(),ns,scope)
    api=fixed.reader(transport,ns,scope,lambda *_:None,open_scope,synthetic=True)
    for route in (PREFIX+"1",PREFIX+"20",combined.OPEN,combined.FILES):
        for gate in (wire._validate_route,api._validate_route):
            gate(route);positives+=1
    for route in (OLD_PREFIX+"1",PREFIX+"21",PREFIX+"0",PREFIX+"01",PREFIX+"1&extra=1",
                  PREFIX+"1&per_page=100",PREFIX+"1&state=open",PREFIX.replace("relationships","dependency-updater")+"1",
                  PREFIX+"1%00",PREFIX.replace("state=closed","state=%63losed")+"1",
                  PREFIX+"1&oversized="+"a"*2048,PREFIX+"1&state=closed\x00",
                  PREFIX.replace("direction=asc","direction=desc")+"1",
                  combined.OPEN.replace("per_page=100","per_page=50"),
                  combined.FILES.replace("per_page=100","per_page=50")):
        for gate in (wire._validate_route,api._validate_route):
            try:gate(route)
            except ValueError:negatives+=1
            else:raise RuntimeError("wrong fixed route admitted")
    # DU ordinary route policy unchanged: closed100 accepted, closed50 rejected.
    du=OLD_PREFIX.replace(REPO,"altsun/dependency-updater")+"1"
    transport.allowed_route(du,"altsun/dependency-updater","main",("README.md",),scope["sha"])
    try:transport.allowed_route(du.replace("per_page=100","per_page=50"),"altsun/dependency-updater","main",("README.md",),scope["sha"])
    except transport.Hold:negatives+=1
    else:raise RuntimeError("DU width expanded")
    positives+=1
    return positives,negatives


def prior_cap_witness():
    # Independently exercise the original generic 100-row reader against
    # a fictional response of the previously observed compact byte size.
    # No provider wire bytes or contributor data are used.
    entries = build(sizes=None,rich=False)
    metadata = copy.deepcopy(entries[0])
    need(metadata["route"] == "/repos/"+REPO,"metadata route")
    rows = [enroll.row(i+1,23631165,"FixtureOwner") for i in range(100)]
    old = {"route":OLD_PREFIX+"1","value":rows,"size":2229858,"link":""}
    wire = MockWire([metadata,old])
    prior_ns = planner.load_pure(planner.SOURCE.read_bytes())
    ex = transport.HttpsGet(token.decode(),prior_ns,scope)
    api = transport.BoundedReads(prior_ns,scope,ex,synthetic=False)
    errors=[]; original=transport.need
    def witness(ok,reason):
        if not ok:errors.append(reason)
        original(ok,reason)
    with patch.object(transport.http.client,"HTTPSConnection",wire.connection),patch.object(transport,"tls_context",return_value="inert-tls"),patch.object(transport,"need",witness):
        api.request(metadata["route"])
        try:api.request(old["route"])
        except transport.Hold as exc:
            need(str(exc)=="reader_hold" and "response_size" in errors
                 and wire.served[-1]==RESPONSE+1,"actual prior cap refusal")
        else:raise RuntimeError("prior over-cap accepted")
    return 1

def main():
    start=monotonic()
    prior_refusal=prior_cap_witness()
    measures={}
    for mode in ("no-change","stale-base"):
        entries=build(mode)
        _,api=expect(entries,True,mode=mode)
        measures[mode]={"bytes":api.bytes,"headroom":TOTAL-api.bytes,"reads":api.count}
        need(all(len(payload(e))<=RESPONSE for e in entries),"individual budget")
    # Independent selected-size/budget truth table; compare exact byte limits
    # to actual reader outcome (not inferred from mocked response shape).
    worlds=admitted=fp=fn=0
    for width,delta in ((RESPONSE-1,-1),(RESPONSE,0),(RESPONSE+1,1)):
        entries=build();page_at(entries,1)["size"]=width
        actual,_,_,_,_=run(entries)
        expected=delta<=0
        fp+=int(actual and not expected);fn+=int(expected and not actual);admitted+=int(actual);worlds+=1
    for mode in ("no-change","stale-base"):
        for delta in (-1,0,1):
            entries=build(mode)
            gap=TOTAL+delta-sum(len(payload(e)) for e in entries)
            entries[-1]["size"]=len(payload(entries[-1]))+gap
            need(0<entries[-1]["size"]<=RESPONSE,"cumulative literal bound")
            ok,_,wire,api,errors=run(entries,mode=mode)
            expected=delta<=0
            fp+=int(ok and not expected);fn+=int(expected and not ok);admitted+=int(ok);worlds+=1
            if expected:need(api.bytes==TOTAL+delta,"actual aggregate boundary")
            else:need("response_size" in errors and wire.attempts[-1]==entries[-1]["route"],"aggregate refusal actual wire")
    need((worlds,admitted,fp,fn)==(9,6,0,0),"literal byte-boundary oracle")
    # Positive short nonterminal; strict actual terminal cap.
    expect(build(widths=(49,50,45),sizes=None,rich=False),True)
    terminal=build(widths=(50,),sizes=None,rich=False)
    expect(terminal,False,"closed_terminal_unverified")
    negatives=1
    cases={"wrong-width":"pagination_link_identity","foreign":"pagination_link_identity",
           "forged-last":"pagination_link_identity","missing-terminal":"missing_previous_page_evidence",
           "missing-prev":"missing_previous_page_evidence","terminal-contradiction":"pagination_terminal_contradiction",
           "last-drift":"pagination_last_drift","duplicate":"duplicate_pr","drift":"census_drift",
           "over-width":"invalid_page","duplicate-link":"duplicate_pagination_relation",
           "empty-nonterminal":"incomplete_page"}
    for case,reason in cases.items():
        # Source may reject forged relation or earlier known-last contradiction,
        # but the exact literal fixture has one expected first reason.
        expect(negative(case),False,reason);negatives+=1
    bad=build();page_at(bad,1)["size"]=RESPONSE+1
    expect(bad,False,"response_size");negatives+=1
    route_pos,route_neg=route_controls()

    # Targeted actual source omission mutants, not unrelated crash witnesses.
    source=FIXED.read_text(encoding="utf-8")
    def mutant(old,new):
        need(source.count(old)==1,"mutation anchor")
        obj=types.ModuleType("fixed_mutant");obj.__file__=str(FIXED)
        exec(compile(source.replace(old,new,1),"<fixed scope mutant>","exec"),obj.__dict__)
        return obj
    bad_pin=planner.SOURCE.read_bytes()+b"\n"
    # Appended newline fails shape even with checksum removed; mutate a
    # non-pager comment before the marker, preserving exact pinned pager text.
    bad_pin=b"# synthetic pin mutation\n"+planner.SOURCE.read_bytes()
    canonical=planner.load_pure(planner.SOURCE.read_bytes())
    try:fixed.relationships_pages(canonical,bad_pin)
    except fixed.Hold as exc:need(str(exc)=="closed_pager_pin","exact pin negative");negatives+=1
    else:raise RuntimeError("bad source admitted")
    obj=mutant('type(raw) is bytes and hashlib.sha256(raw).hexdigest() == PINNED_PAGER_SOURCE','True')
    obj.relationships_pages(canonical,bad_pin)
    killed=1
    obj=mutant("prove_full_terminal(api, repo, identity, path, alternate, query, page, MAX_PAGES)', 1)","pass', 1)")
    override=(planner,transport,p2,obj.relationships_pages(canonical,planner.SOURCE.read_bytes()),obj,open_scope)
    expect(terminal,True,picked=override);killed+=1
    obj=mutant("('len(values) <= 100', 'len(values) <= 50')","('len(values) <= 100', 'len(values) <= 100')")
    override=(planner,transport,p2,obj.relationships_pages(canonical,planner.SOURCE.read_bytes()),obj,open_scope)
    expect(negative("over-width"),True,picked=override);killed+=1
    obj=mutant('re.fullmatch(re.escape(CLOSED_PREFIX) + r"(?:[1-9]|1[0-9]|20)", route) is not None','True')
    obj.https(transport,token.decode(),ns,scope)._validate_route(OLD_PREFIX+"1")
    obj.reader(transport,ns,scope,lambda *_:None,open_scope,synthetic=True)._validate_route(OLD_PREFIX+"1")
    killed+=1
    print(json.dumps({"worlds":worlds,"admitted":admitted,"FP":fp,"FN":fn,"positive_controls":3,
        "negative_controls":negatives,"route_positives":route_pos,"route_negatives":route_neg,
        "mutants_killed":killed,"survivors":0,"actual_provider_calls":0,"writer_authority":False,
        "synthetic_bytes":measures,"closed_bytes_two_passes":sum(PAGE_BYTES)*2,"prior_100_cap_refusal":prior_refusal,
        "source_sha256":hashlib.sha256(FIXED.read_bytes()).hexdigest(),"elapsed_seconds":round(monotonic()-start,3)},sort_keys=True))


if __name__=="__main__":
    main()
