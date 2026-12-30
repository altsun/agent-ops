"""Literal offline compatibility oracle and targeted source mutations."""
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "scripts" / "preview-grok-rules.py"
spec = importlib.util.spec_from_file_location("preview_grok_rules", SOURCE)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def need(ok, label):
    if not ok:
        raise RuntimeError(label)


def packed(x):
    return json.dumps(x, separators=(",", ":")).encode()


def fixture():
    manifest = {"schema_version":1,"catalog":{"ref":"a"*40,"profile":"default"}}
    snap = {"schema_version":1,"catalog_commit":"a"*40,"profile":"default","renderer_version":"0.1.0",
            "unreproducible":False,"files":{"AGENTS.md":"synthetic-only"},"skills":[]}
    snap["config_revision"] = m.fingerprint({k:snap[k] for k in ("profile","files","renderer_version")})
    lock = {k:v for k,v in snap.items() if k!="files"}
    lock["managed_outputs"]=[{"path":"AGENTS.md","mode":"section","content_hash":m.fingerprint("synthetic-only")}]
    b=m.catalog_binding(manifest,lock,snap)
    return {"schema":"agentops-grok-synthetic-v1","evidence":"synthetic_only","expected_binding":b,
            "observed_binding":copy.deepcopy(b),"cwd":"pkg/sub","rules":[],
            "versions":{"grok-tui":"2.0.31","grok-desktop":"unknown","cursor-legacy":"unknown"}},manifest,lock,snap


def rec(path, always=False, globs=False, desc=False, ignored=False, fm="valid"):
    return {"path":path,"ignored":ignored,"link":False,"body_hash":"sha256:"+"a"*64,
            "frontmatter":fm,"always":always,"globs":globs,"description":desc}


# Literal known-answer table independently transcribed from documented discovery/activation.
# Four MDC modes, no runtime promise. Desktop scoped rule is not TUI pointer activation.
ROWS=[
    (".cursor/rules/p.mdc",True,False,False,"valid",("FULL","ALWAYS"),("RULE","ALWAYS")),
    (".cursor/rules/p.mdc",False,True,False,"valid",("POINTER","UNKNOWN"),("RULE","FILE_MATCH")),
    (".cursor/rules/p.mdc",False,False,True,"valid",("POINTER","UNKNOWN"),("RULE","RELEVANCE")),
    (".cursor/rules/p.mdc",False,False,False,"valid",("NOT_DISCOVERED","NONE"),("RULE","MANUAL")),
    (".cursor/rules/nested/p.mdc",True,False,False,"valid",("NOT_DISCOVERED","NONE"),("RULE","ALWAYS")),
    (".cursor/rules/nested/p.mdc",False,True,False,"valid",("NOT_DISCOVERED","NONE"),("RULE","FILE_MATCH")),
    (".cursor/rules/p.md",False,True,False,"valid",("FULL","ALWAYS"),("NOT_DISCOVERED","NONE")),
    (".claude/rules/p.md",False,False,True,"valid",("FULL","ALWAYS"),("UNKNOWN","UNKNOWN")),
    (".grok/rules/p.md",False,False,False,"absent",("FULL","ALWAYS"),("UNKNOWN","UNKNOWN")),
    ("AGENTS.md",False,False,False,"absent",("FULL","ALWAYS"),("UNKNOWN","UNKNOWN")),
    ("pkg/AGENTS.md",False,False,False,"absent",("FULL","ALWAYS"),("UNKNOWN","UNKNOWN")),
    ("other/AGENTS.md",False,False,False,"absent",("NOT_DISCOVERED","NONE"),("UNKNOWN","UNKNOWN")),
    ("pkg/sub/.cursor/rules/p.md",False,True,False,"valid",("FULL","ALWAYS"),("UNKNOWN","UNKNOWN")),
    ("other/.cursor/rules/p.md",False,True,False,"valid",("NOT_DISCOVERED","NONE"),("UNKNOWN","UNKNOWN")),
    (".cursorrules",False,False,False,"absent",("NOT_DISCOVERED","NONE"),("UNKNOWN","UNKNOWN")),
    (".cursor/rules/p.mdc",False,False,False,"unknown",("UNKNOWN","UNKNOWN"),("UNKNOWN","UNKNOWN")),
    (".cursor/rules/p.mdc",False,False,False,"absent",("UNKNOWN","UNKNOWN"),("UNKNOWN","UNKNOWN")),
]


def evaluate(module):
    mismatches=0
    worlds=0
    for path,a,g,d,fm,tui,desktop in ROWS:
        for ignored in (False,True):
            # Independent explicit ignored expectations: TUI skip always;
            # Desktop ignores plain MD by format, ignored MDC is unknown.
            expected_tui=("NOT_DISCOVERED","NONE") if ignored else tui
            expected_desktop=("UNKNOWN","UNKNOWN") if ignored and path.startswith(".cursor/rules/") and path.endswith(".mdc") else desktop
            data,*_=fixture();data["rules"]=[rec(path,a,g,d,ignored,fm)]
            r=module.preview(packed(data))["rules"][0]
            mismatches+=tuple(r["tui"])!=expected_tui or tuple(r["desktop"])!=expected_desktop or r["cursor_legacy"]!=["UNKNOWN","UNKNOWN"]
            worlds+=1
    return worlds,mismatches


def main():
    worlds,errors=evaluate(m);need(errors==0,"literal oracle")
    data,manifest,lock,snap=fixture()
    data["rules"]=[rec(".cursor/rules/a.mdc",globs=True),rec(".cursor/rules/z.md",desc=True)]
    r=m.preview(packed(data))
    need(all("possible_duplicate_content" in item["losses"] for item in r["rules"]),"duplicate content")
    need(any("no_autoattach_claim" in item["losses"] for item in r["rules"]),"pointer loss")
    need(any("compat_frontmatter_stripped" in item["losses"] for item in r["rules"]),"frontmatter loss")
    flipped=copy.deepcopy(data);flipped["rules"].reverse()
    need(m.preview(packed(flipped))==r,"order deterministic")
    changed=copy.deepcopy(data);changed["rules"][0]["body_hash"]="sha256:"+"b"*64
    need(m.preview(packed(changed))["receipt_hash"]!=r["receipt_hash"],"content identity bound")
    need(not any(x in json.dumps(r) for x in (".cursor/rules", "synthetic-only", "pkg/sub")),"raw data not emitted")
    positive=copy.deepcopy(data);positive["rules"]=[]
    need(m.preview(packed(positive))["rules"]==[],"empty nonvacuity")
    negatives=0
    def hold(raw,reason):
        nonlocal negatives
        try:m.preview(raw)
        except ValueError as e:need(str(e)==reason, f"reason {reason}: {e}");negatives+=1
        else:raise RuntimeError("negative admitted "+reason)
    hold(b'{"schema":1,"schema":2}',"duplicate_key")
    hold(b"x"*(m.LIMIT+1),"input_size")
    for path in ("../AGENTS.md","C:/x","/x","a\\b","a//b","a/./b","NUL.md","a/CON","x.","a/../x"):
        x=copy.deepcopy(data);x["rules"][0]["path"]=path;hold(packed(x),"unsafe_path")
    for key,val,reason in (("link",True,"symlink_or_junction"),("ignored",1,"invalid_boolean"),
                           ("body_hash","raw prompt","body_hash"),("frontmatter","bad","frontmatter"),
                           ("frontmatter","absent","frontmatter_inconsistent")):
        x=copy.deepcopy(data);x["rules"][0][key]=val;hold(packed(x),reason)
    x=copy.deepcopy(data);x["rules"][1]["path"]=".CURSOR/RULES/A.MDC";hold(packed(x),"duplicate_or_case_collision")
    x=copy.deepcopy(data);x["observed_binding"]["config_revision"]="sha256:"+"b"*64;hold(packed(x),"binding_drift")
    x=copy.deepcopy(data);x["versions"]["grok-tui"]="unverified";hold(packed(x),"unsupported_version")
    x=copy.deepcopy(data);x["rules"][0]["prompt"]="sensitive";hold(packed(x),"unknown_or_missing_field")
    x=copy.deepcopy(data);x["rules"]=[x["rules"][0]]*257;hold(packed(x),"rule_count")
    for variant,reason in (("snapshot","snapshot_content_hash_mismatch"),("lock","managed_content_hash_mismatch"),("manifest","manifest_binding")):
        a,b,c=copy.deepcopy((manifest,lock,snap))
        if variant=="snapshot":c["files"]["AGENTS.md"]="drift"
        elif variant=="lock":b["managed_outputs"][0]["content_hash"]="sha256:"+"c"*64
        else:a["catalog"]["ref"]="b"*40
        try:m.catalog_binding(a,b,c)
        except ValueError as e:need(str(e)==reason,reason);negatives+=1
        else:raise RuntimeError("binding admitted")

    # Independent literal topology oracle, both source orders. Valid shared
    # directories are not collisions; all case aliases and file/dir conflicts
    # are rejected (including cwd, not merely equal file paths).
    topology_rows = [
        (".cursor/rules/a.mdc", ".cursor/rules/b.mdc", None),
        (".cursor/rules/a.mdc", ".cursor/rules/a.mdc/b.mdc", "file_directory_conflict"),
        (".cursor/rules/a.mdc", ".CURSOR/rules/b.mdc", "duplicate_or_case_collision"),
        ("pkg", "other/p.md", "file_directory_conflict"),
        ("PKG/AGENTS.md", "other/p.md", "duplicate_or_case_collision"),
        ("pkg/AGENTS.md", "pkg/sub/AGENTS.md", None),
        ("other/a.md", "other/sub/b.md", None),
        ("a.md", "A.md", "duplicate_or_case_collision"),
    ]
    topology_worlds=0
    for a,b,reason in topology_rows:
        for paths in ((a,b),(b,a)):
            x=copy.deepcopy(data);x["rules"]=[rec(path) for path in paths]
            if reason:hold(packed(x),reason)
            else:need(len(m.preview(packed(x))["rules"])==2,"valid shared topology")
            topology_worlds+=1
    def rebound_snapshot(extra):
        a,b,c=copy.deepcopy((manifest,lock,snap))
        c["files"].update(extra)
        c["config_revision"]=m.fingerprint({k:c[k] for k in ("profile","files","renderer_version")})
        b["config_revision"]=c["config_revision"]
        b["managed_outputs"]=[{"path":path,"mode":"section" if path=="AGENTS.md" else "file",
                              "content_hash":m.fingerprint(content)} for path,content in sorted(c["files"].items())]
        return a,b,c
    good_snapshot=rebound_snapshot({".agents/skills/foo/SKILL.md":"one",".agents/skills/foo/helper.md":"two"})
    need(m.catalog_binding(*good_snapshot)["config_revision"]==good_snapshot[2]["config_revision"],"valid snapshot dirs")
    for extra,reason in [
        ({"agents.md":"bad"},"duplicate_or_case_collision"),
        ({"AGENTS.md/nested.md":"bad"},"file_directory_conflict"),
        ({".agents/skills/a/SKILL.md":"one",".AGENTS/skills/b/SKILL.md":"two"},"duplicate_or_case_collision"),
    ]:
        try:m.catalog_binding(*rebound_snapshot(extra))
        except ValueError as e:need(str(e)==reason,reason);negatives+=1
        else:raise RuntimeError("invalid rebound topology admitted")
    source=SOURCE.read_text(encoding="utf-8")
    mutations=[
        ('return "POINTER", "UNKNOWN"','return "RULE", a'),
        ('if x["ignored"]:','if False:'),
        ('if a == "MANUAL":','if False:'),
        ('parts[:-3] == cwd[:len(parts)-3]','True'),
        ('parts[:2] == (".cursor", "rules")','False'),
    ]
    killed=0
    for before,after in mutations:
        need(source.count(before)==1,"mutation anchor")
        class Mut:pass
        module=Mut();ns={};exec(compile(source.replace(before,after,1),"<synthetic mutant>","exec"),ns)
        module.preview=ns["preview"]
        _,bad=evaluate(module);need(bad>0,"surviving mutation "+before);killed+=1
    for before,after,key,bad in [
        ('require(x["link"] is False, "symlink_or_junction")','require(True, "symlink_or_junction")',"link",True),
        ('require(data["expected_binding"] == data["observed_binding"], "binding_drift")','require(True, "binding_drift")',None,None)]:
        need(source.count(before)==1,"mutation anchor")
        ns={};exec(compile(source.replace(before,after,1),"<synthetic safety mutant>","exec"),ns)
        x=copy.deepcopy(data)
        if key:x["rules"][0][key]=bad
        else:x["observed_binding"]["config_revision"]="sha256:"+"b"*64
        need(ns["preview"](packed(x))["runtime_discovery"]=="NOT_RUN","mutant admitted invalid witness");killed+=1

    for before,after,probe in [
        ('validate_topology(file_parts, [cwd])','validate_topology([], [cwd])',"preview"),
        ('validate_topology([path_parts(path) for path in snapshot["files"]])','validate_topology([])',"snapshot"),
    ]:
        need(source.count(before)==1,"topology mutation anchor")
        ns={};exec(compile(source.replace(before,after,1),"<synthetic topology mutant>","exec"),ns)
        if probe=="preview":
            x=copy.deepcopy(data);x["rules"]=[rec(".cursor/rules/a.mdc"),rec(".cursor/rules/a.mdc/b.mdc")]
            need(len(ns["preview"](packed(x))["rules"])==2,"omitted preview topology mutation")
        else:
            a,b,c=rebound_snapshot({"agents.md":"bad"})
            need(ns["catalog_binding"](a,b,c)["config_revision"]==c["config_revision"],"omitted catalog topology mutation")
        killed+=1
    # Entry point actual subprocess, positive and adversarial no-echo negative.
    cmd=[sys.executable,"-B",str(SOURCE)]
    p=subprocess.run(cmd,input=packed(data),capture_output=True,timeout=10)
    need(p.returncode==0 and json.loads(p.stdout)==r,"CLI positive")
    p=subprocess.run(cmd,input=b'{"secret":"never-echo-this"}',capture_output=True,timeout=10)
    need(p.returncode==1 and b"never-echo-this" not in p.stdout+p.stderr,"CLI negative privacy")
    print(json.dumps({"worlds":worlds,"topology_worlds":topology_worlds,"FP":0,"FN":0,"mismatches":errors,"negative_controls":negatives,
                      "mutants_killed":killed,"survivors":0,"cli_positive":1,"cli_negative":1,
                      "runtime_discovery":"NOT_RUN","source_sha":m.fingerprint(source)},sort_keys=True))


if __name__=="__main__":
    main()
