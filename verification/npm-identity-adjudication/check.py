"""Known-answer oracle and finite compositional worlds; no network or file data."""
from pathlib import Path
import itertools
import json

HERE = Path(__file__).resolve().parent
SRC = (HERE/"adjudicate.py").read_text(encoding="utf-8")

def require(ok, why):
    if not ok:
        raise RuntimeError(why)

def module(source):
    ns = {"__name__": "adjudication_test"}
    exec(compile(source, str(HERE/"adjudicate.py"), "exec"), ns)
    return ns

def entry(eco, name, purl=...):
    package = {"ecosystem": eco, "name": name}
    if purl is not ...:
        package["purl"] = purl
    return {"package": package}

H, D, X = "HOLD", "DELEGATE_COMPARATOR", "IDENTITY_DISJOINT"
# Literal expected outcomes, root owns a; uploader owns b. These labels are
# derived from distinct identities (not computed using parser or regex).
FIXTURES = [
    (entry("npm","a","pkg:npm/a"),(D,X),("ordinary-locked","ordinary-disjoint")),
    (entry("npm","b"),(X,D),("ordinary-disjoint","ordinary-locked")),
    (entry("npm","other"),(X,X),("ordinary-disjoint","ordinary-disjoint")),
    (entry("npm","A","pkg:npm/A"),(H,X),("legacy-casefold-alias","legacy-casefold-disjoint")),
    (entry("npm","B","pkg:npm/B"),(X,H),("legacy-casefold-disjoint","legacy-casefold-alias")),
    (entry("npm","Example","pkg:npm/Example"),(X,X),("legacy-casefold-disjoint","legacy-casefold-disjoint")),
    (entry("npm","Example"),(H,H),("legacy-purl-missing","legacy-purl-missing")),
    (entry("npm","Example","pkg:npm/example"),(H,H),("npm-purl-conflict","npm-purl-conflict")),
    (entry("npm","other","pkg:npm/a"),(H,H),("npm-purl-conflict","npm-purl-conflict")),
    (entry("npm","Other","pkg:npm/%4Fther"),(H,H),("npm-purl-conflict","npm-purl-conflict")),
    (entry("npm","@scope/Example","pkg:npm/%40scope/Example"),(X,X),("legacy-casefold-disjoint","legacy-casefold-disjoint")),
    (entry("npm","@scope/Example","pkg:npm/@scope/Example"),(H,H),("npm-purl-conflict","npm-purl-conflict")),
    (entry("npm","@scope/.","pkg:npm/%40scope/."),(H,H),("malformed-npm-name","malformed-npm-name")),
    (entry("npm","@scope/..","pkg:npm/%40scope/.."),(H,H),("malformed-npm-name","malformed-npm-name")),
    (entry("npm","@Scope/..","pkg:npm/%40Scope/.."),(H,H),("malformed-npm-name","malformed-npm-name")),
    (entry("npm","@scope/.x","pkg:npm/%40scope/.x"),(H,H),("malformed-npm-name","malformed-npm-name")),
    (entry("npm","@scope/_x","pkg:npm/%40scope/_x"),(H,H),("malformed-npm-name","malformed-npm-name")),
    (entry("npm","@scope/x_2","pkg:npm/%40scope/x_2"),(X,X),("ordinary-disjoint","ordinary-disjoint")),
    (entry("npm","other/name","pkg:npm/other/name"),(H,H),("malformed-npm-name","malformed-npm-name")),
    (entry("npm","other:name","pkg:npm/other:name"),(H,H),("malformed-npm-name","malformed-npm-name")),
    (entry("npm",".Example","pkg:npm/.Example"),(H,H),("malformed-npm-name","malformed-npm-name")),
    (entry("npm","A"*215,"pkg:npm/"+"A"*215),(H,H),("malformed-package","malformed-package")),
    (entry("npm ","other","pkg:npm/other"),(H,H),("foreign-unmodeled","foreign-unmodeled")),
    (entry("Hex","a","pkg:hex/a"),(X,X),("foreign-exact","foreign-exact")),
    (entry("Hex","a","pkg:npm/a"),(H,H),("foreign-identity-conflict","foreign-identity-conflict")),
    (entry("Hex","A","pkg:hex/A"),(H,H),("foreign-identity-conflict","foreign-identity-conflict")),
    (entry("Pub","example_2","pkg:pub/example_2"),(X,X),("foreign-exact","foreign-exact")),
    (entry("Pub","example_2"),(H,H),("foreign-identity-conflict","foreign-identity-conflict")),
    (entry("SwiftURL","github.com/owner/Repo","pkg:swift/github.com/owner/Repo"),(X,X),("foreign-exact","foreign-exact")),
    (entry("SwiftURL","github.com/owner/Repo","pkg:swift/github.com/owner/repo"),(H,H),("foreign-identity-conflict","foreign-identity-conflict")),
    (entry("SwiftURL","git.example/owner/Repo","pkg:swift/git.example/owner/Repo"),(H,H),("foreign-identity-conflict","foreign-identity-conflict")),
    (entry("GitHub Actions","owner/repo"),(X,X),("foreign-exact","foreign-exact")),
    (entry("GitHub Actions","owner/repo",None),(H,H),("foreign-identity-conflict","foreign-identity-conflict")),
    (entry("GitHub Actions","owner/repo","pkg:npm/a"),(H,H),("foreign-identity-conflict","foreign-identity-conflict")),
    (entry("GitHub Actions","owner/repo/extra"),(H,H),("foreign-identity-conflict","foreign-identity-conflict")),
    (entry("Unknown","other","pkg:unknown/other"),(H,H),("foreign-unmodeled","foreign-unmodeled")),
    ({"ranges":[]},(H,H),("unscoped-or-malformed","unscoped-or-malformed")),
    (entry("npm","other",None),(H,H),("npm-purl-conflict","npm-purl-conflict")),
]
def record(*entries):
    return {"id":"CVE-2026-1234","affected":list(entries)}

def dominant(statuses):
    # Independent precedence specification over literal expected outcomes.
    return min(statuses, key={H:0,D:1,X:2}.get)

def worlds(ns):
    check = ns["classify"]
    topologies = [({"root":{"a"}},(0,)),
                  ({"nested":{"a"}},(0,)),
                  ({"root":{"a"},"uploader":{"b"}},(0,1))]
    fp = fn = wrong_reason = worlds = 0
    witnesses = set()
    for scope_names, slots in topologies:
        for i,j in itertools.product(range(len(FIXTURES)), repeat=2):
            pair = [FIXTURES[i],FIXTURES[j]]
            actual = check(record(*(x[0] for x in pair)),scope_names)
            for scope,slot in zip(scope_names,slots):
                expected = dominant(x[1][slot] for x in pair)
                reasons = sorted({x[2][slot] for x in pair})
                got = actual[scope]
                fp += expected == X and got["status"] != X
                fn += expected != X and got["status"] == X
                wrong_reason += got["status"] != expected or got["reasons"] != reasons
                witnesses.add((scope,got["status"]))
                worlds += 1
    return worlds,fp,fn,wrong_reason,witnesses

def rejected(fn, reason):
    try:
        fn()
    except (ValueError,UnicodeError) as error:
        require(str(error)==reason, "wrong rejection: "+str(error))
        return
    raise RuntimeError("negative control admitted: "+reason)

def main():
    n=module(SRC)
    count, fp,fn,wrong,witness=worlds(n)
    require(count==5776 and fp==fn==wrong==0 and len(witness)==9,"bounded identity oracle")
    # Literal controls for invalid topology, record envelope, strict JSON and
    # sanitized receipt. No actual source/coverage authority claimed.
    controls=0
    for topology in ({},{"uploader":{"b"}},{"root":{"a"},"nested":{"a"}},{"root":{"A"}},{"root":set()}):
        rejected(lambda:n["classify"](record(FIXTURES[0][0]),topology),
                 "scope topology" if topology in ({},{"uploader":{"b"}},{"root":{"a"},"nested":{"a"}}) else
                 "inventory shape" if topology=={"root":set()} else "inventory identity")
        controls+=1
    for obj in ({},{"affected":[]},{"affected":[{}],"withdrawn":"x"}):
        require(n["classify"](obj,{"root":{"a"}})["root"]=={"status":H,"reasons":["record-shape-or-withdrawal"]},"record envelope")
        controls+=1
    rejected(lambda:n["preview_row"](b'{"id":"x","id":"y"}',{"root":{"a"}}),"duplicate JSON member");controls+=1
    rejected(lambda:n["preview_row"](b'{"id":"x","affected":[NaN]}',{"root":{"a"}}),"non-JSON constant");controls+=1
    raw=n["packed"](record(FIXTURES[5][0]))
    row=n["preview_row"](raw,{"root":{"a"}})
    require(row["record_sha256"]==n["sha"](raw) and row["id"]=="CVE-2026-1234","exact input bytes")
    meta=("1"*64,{"root":"2"*64},"3"*40)
    receipt=n["receipt"]([row],*meta)
    require(receipt["counts"]=={"root":{X:1}} and not any(receipt[k] for k in ("gate_authority","security_pass","coverage_verified")),"preview flags")
    controls+=2
    rejected(lambda:n["receipt"]([row,row],*meta),"row identity");controls+=1
    rejected(lambda:n["receipt"]([dict(row,id="CVE-2026-9999")],*meta),"display id mismatch");controls+=1
    rejected(lambda:n["receipt"]([row],meta[0],{"nested":"2"*64},meta[2]),"row scopes");controls+=1
    rejected(lambda:n["receipt"]([row],meta[0],meta[1],"0"*40),"commit");controls+=1
    rejected(lambda:n["receipt"]([], *meta),"rows cap");controls+=1
    # Literal independent receipt reason/status examples (reason list order
    # itself is part of the wire contract). Contradictory rows must not publish.
    valid_receipt_cases = [
        (H, ["legacy-casefold-alias"]),
        (D, ["ordinary-locked"]),
        (X, ["ordinary-disjoint"]),
        (H, ["legacy-casefold-alias", "ordinary-locked"]),
        (D, ["foreign-exact", "ordinary-locked"]),
        (X, ["foreign-exact", "ordinary-disjoint"]),
        (H, ["record-shape-or-withdrawal"]),
    ]
    invalid_receipt_cases = [
        (X, ["legacy-casefold-alias"], "row status/reason contradiction"),
        (X, ["ordinary-locked"], "row status/reason contradiction"),
        (D, ["legacy-casefold-alias", "ordinary-locked"], "row status/reason contradiction"),
        (H, ["ordinary-disjoint"], "row status/reason contradiction"),
        (X, ["ordinary-disjoint","ordinary-disjoint"], "row reason order or duplicate"),
        (X, ["ordinary-disjoint","foreign-exact"], "row reason order or duplicate"),
        (H, ["unknown"], "row state"),
        (H, [[]], "row state"),
        (H, ["ordinary-disjoint","record-shape-or-withdrawal"], "row envelope contradiction"),
    ]
    def fabricated(status,reasons):
        return dict(row,scopes={"root":{"status":status,"reasons":reasons}})
    for status,reasons in valid_receipt_cases:
        require(n["receipt"]([fabricated(status,reasons)],*meta)["counts"]=={"root":{status:1}},
                "receipt lattice positive")
        controls+=1
    for status,reasons,problem in invalid_receipt_cases:
        rejected(lambda:n["receipt"]([fabricated(status,reasons)],*meta),problem)
        controls+=1
    rows=[n["preview_row"](n["packed"]({"id":"x"*4000+str(i),"affected":[FIXTURES[5][0]]}),{"root":{"a"}}) for i in range(130)]
    bounded=n["receipt"](rows,*meta)
    require(bounded["identity_rows"]["count"]==130 and bounded["identity_rows"]["truncated"]
            and len(bounded["identity_rows"]["rows"])==128
            and all(x["id"] is None for x in bounded["identity_rows"]["rows"])
            and len(n["packed"](bounded))<=98304,"bounded redaction")
    controls+=1
    # Reuse the previously admitted foreign types only in narrow literal forms.
    # Each positive has its own contradictory PURL and name grammar negative.
    for eco,name,purl,badname in [
        ("Maven","org.example:core","pkg:maven/org.example/core","org.example/core"),
        ("Go","github.com/owner/repo/v2","pkg:golang/github.com/owner/repo/v2","githubXcom/owner/repo"),
        ("NuGet","Example","pkg:nuget/Example","Example/extra"),
        ("RubyGems","example","pkg:gem/example","EXAMPLE"),
        ("crates.io","example","pkg:cargo/example","example/extra"),
        ("Packagist","org/example","pkg:composer/org/example","org/example/extra"),
        ("PyPI","example-lib","pkg:pypi/example-lib","Example-lib"),
    ]:
        result=n["classify"](record(entry(eco,name,purl)),{"root":{"a"}})["root"]
        require(result=={"status":X,"reasons":["foreign-exact"]},"known foreign literal")
        for val,badpurl in [(name,"pkg:npm/a"),(badname,purl)]:
            result=n["classify"](record(entry(eco,val,badpurl)),{"root":{"a"}})["root"]
            require(result=={"status":H,"reasons":["foreign-identity-conflict"]},"foreign literal negative")
        controls+=3
    mutated=[]
    for old,new in [
        ('if name.casefold() in folded:', 'if False:'),
        ('if not has:\n            return HOLD, "legacy-purl-missing"', 'if False:\n            return HOLD, "legacy-purl-missing"'),
        ('if has and purl != exact_purl("npm", name):','if False:'),
        ('if not valid_name(name):','if False:'),
        ('*/[A-Za-z0-9][A-Za-z0-9_.-]*|','*/[A-Za-z0-9_.-]+|'),
        ('if grammar.fullmatch(name) is None or not has or purl != exact_purl(kind, identity):','if False:'),
        ('if ACTIONS.fullmatch(name) is None or has:','if False:'),
        ('return HOLD, "foreign-unmodeled"','return DISJOINT, "foreign-unmodeled"'),
        ('verdict = HOLD if HOLD in statuses else DELEGATE if DELEGATE in statuses else DISJOINT',
         'verdict = DELEGATE if DELEGATE in statuses else DISJOINT'),
    ]:
        require(SRC.count(old)==1,"mutation anchor")
        _,a,b,c,_=worlds(module(SRC.replace(old,new)))
        require(a+b+c>0,"surviving source mutation")
        mutated.append([a,b,c])
    receipt_mutants=[]
    for old,new,status,reasons in [
        ('need(state["status"] == derived, "row status/reason contradiction")',
         'need(True, "row status/reason contradiction")', X, ["legacy-casefold-alias"]),
        ('need(reasons == sorted(set(reasons)), "row reason order or duplicate")',
         'need(True, "row reason order or duplicate")', X, ["ordinary-disjoint","ordinary-disjoint"]),
        ('need("record-shape-or-withdrawal" not in reasons or len(reasons) == 1, "row envelope contradiction")',
         'need(True, "row envelope contradiction")', H, ["ordinary-disjoint","record-shape-or-withdrawal"]),
    ]:
        require(SRC.count(old)==1,"receipt mutation anchor")
        changed=module(SRC.replace(old,new))
        require(changed["receipt"]([fabricated(status,reasons)],*meta)["counts"]=={"root":{status:1}},
                "receipt omission mutant did not admit its literal counterexample")
        receipt_mutants.append(old.split(",")[0])
    print(json.dumps({"worlds":count,"FP":fp,"FN":fn,"wrong_verdict_or_reason":wrong,
                      "nonvacuity":len(witness),"literal_entries":len(FIXTURES),"controls":controls,
                      "actual_source_mutants_killed":len(mutated)+len(receipt_mutants),"identity_mutant_mismatch_counts":mutated,"receipt_omission_mutants":len(receipt_mutants)},sort_keys=True))

if __name__=="__main__":
    main()
