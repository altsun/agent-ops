"""Independent literal oracle and actual CLI controls, only synthetic data."""
import copy
import itertools
import json
import subprocess
import sys
import types
from pathlib import Path

import preflight

ROOT = Path(__file__).resolve().parent
NOW = 10000
SHA = "a"*64
OTHER = "b"*64
BUILD = "c"*64
NAME = "types-demo-1.0.0-py3-none-any.whl"


def origin(name=NAME, kind="registry"):
    return {"kind": kind, "identity": ("https://registry.example.invalid/artifacts/"
                                      if kind == "registry" else "file:")+name}


def fresh():
    a = {"name": NAME, "role": "build-wheel", "host": "any", "sha256": SHA,
         "size": 123, "origin": origin(), "approval": "required"}
    c = {"name": NAME, "host": "any", "state": "available", "sha256": SHA,
         "size": 123, "origin": origin(), "observed_at": NOW,
         "metadata_state": "available", "manager_source": "available"}
    return {"schema": 1, "scope": "synthetic:runtime-lock-pilot", "as_of": NOW,
            "requirements": {"host": "linux-x64", "shell":"bash", "lane":"combined-tests",
                "runtime_sha256":{"node":"1"*64,"python":"2"*64,"uv":"3"*64}, "runtimes": {
                "node": "24.0.0", "python": "3.12.0", "uv": "0.14.0"},
                "lock_sha256": OTHER, "build_sha256": BUILD, "artifacts": [a]},
            "observation": {"host": "linux-x64", "shell":"bash", "lane":"combined-tests", "closure":"complete",
                "runtime_sha256":{"node":"1"*64,"python":"2"*64,"uv":"3"*64}, "runtimes": {
                "node": "24.0.0", "python": "3.12.0", "uv": "0.14.0"},
                "lock_sha256": OTHER, "build_sha256": BUILD, "observed_at": NOW,
                "artifacts": [c]}}


def require(yes, msg):
    if not yes:
        raise RuntimeError(msg)


def world(bits):
    tool, lock, build, origin_ok, size_ok, fresh_ok, same_host, present = bits
    x = fresh()
    o = x["observation"]
    a = o["artifacts"][0]
    if not tool:
        o["runtimes"]["uv"] = "0.13.7"
    if not lock:
        o["lock_sha256"] = "d"*64
    if not build:
        o["build_sha256"] = "d"*64
    if not origin_ok:
        a["origin"] = origin(kind="file")
    if not size_ok:
        a["size"] = 124
    if not fresh_ok:
        o["observed_at"] = NOW-3601
    if not same_host:
        o["host"] = "windows-x64"
    if not present:
        a.update(state="missing", sha256=None, size=None, manager_source="missing")
    # Independent literal admission table: freshness unknown, observed exact
    # presence necessary for READY; no plan when identity/runtime is mismatched.
    # Size is relevant only when bytes are actually present.
    if not fresh_ok:
        expected = ("UNKNOWN", False)
    elif tool and lock and build and origin_ok and same_host and (size_ok or not present):
        expected = ("READY", False) if present else ("HOLD", True)
    else:
        expected = ("HOLD", False)
    return x, expected


def oracle(evaluate):
    worlds = fp = fn = ready = plans = 0
    for bits in itertools.product((False, True), repeat=8):
        x, want = world(bits)
        y = evaluate(x)
        got = (y["status"], y["plan"] is not None)
        worlds += 1
        fp += int(got[0] == "READY" and want[0] != "READY")
        fn += int(got[0] != "READY" and want[0] == "READY")
        ready += int(got[0] == "READY")
        plans += int(got[1])
        require(got == want, "literal 256-world oracle")
        require(not any(y["authority"].values()), "authority must remain false")
    require((worlds, fp, fn, ready, plans) == (256, 0, 0, 1, 2), "non-vacuity")
    return {"worlds": worlds, "FP": fp, "FN": fn, "ready": ready, "plans": plans}


def controls(e=preflight.evaluate):
    x = fresh()
    count = 0
    def expect(change, status, reason=None):
        nonlocal count
        y = copy.deepcopy(x)
        change(y)
        r = e(y)
        require(r["status"] == status and (reason is None or reason in r["reasons"]),
                "targeted control " + str(reason))
        count += 1
    expect(lambda y: y.update(scope="actual-project"), "UNKNOWN", "synthetic_scope")
    expect(lambda y: y["observation"].update(observed_at=NOW-3600), "READY")
    expect(lambda y: y["observation"].update(observed_at=NOW-3601), "UNKNOWN", "observation_stale_or_future")
    expect(lambda y: y["observation"].update(observed_at=NOW+1), "UNKNOWN", "observation_stale_or_future")
    expect(lambda y: y["observation"]["artifacts"][0].update(observed_at=NOW-3601), "UNKNOWN", "cache_stale_or_future")
    expect(lambda y: y["observation"]["runtimes"].pop("uv"), "UNKNOWN", "runtime_observation")
    expect(lambda y: y["observation"]["runtimes"].update(uv="00.14.0"), "UNKNOWN", "runtime_observation")
    expect(lambda y: y["observation"]["runtimes"].update(node="26.0.0"), "HOLD", "runtime_mismatch:node")
    expect(lambda y: y["observation"]["runtimes"].update(python="3.10.0"), "HOLD", "runtime_mismatch:python")
    expect(lambda y: y["requirements"].update(build_sha256=None), "UNKNOWN", "build_pin_missing")
    expect(lambda y: y["observation"].update(artifacts=[]), "UNKNOWN", "cache_inventory_incomplete_or_extra")
    expect(lambda y: y["requirements"]["artifacts"].append(copy.deepcopy(y["requirements"]["artifacts"][0])), "UNKNOWN", "duplicate_manifest_identity")
    expect(lambda y: y["observation"]["artifacts"].append(copy.deepcopy(y["observation"]["artifacts"][0])), "UNKNOWN", "duplicate_or_unsafe_cache_name")
    expect(lambda y: y["requirements"]["artifacts"][0].update(size=True), "UNKNOWN", "artifact_identity")
    expect(lambda y: y["requirements"]["artifacts"][0].update(name="../secret"), "UNKNOWN", "artifact_identity")
    expect(lambda y: y["requirements"]["artifacts"][0].update(origin={"kind":"registry","identity":"https://registry.example.invalid/x?token=secret"}), "UNKNOWN", "artifact_origin")
    expect(lambda y: y["requirements"]["artifacts"][0].update(host="windows-x64"), "UNKNOWN", "wheel_tag_unsupported")
    expect(lambda y: y["observation"].update(host="linux-arm64"), "UNKNOWN", "host_unsupported")
    expect(lambda y: y["observation"]["artifacts"].append({"name":"extra.whl","host":"any","state":"missing","sha256":None,"size":None,"origin":origin("extra.whl"),"observed_at":NOW,"metadata_state":"available","manager_source":"missing"}), "UNKNOWN", "cache_inventory_incomplete_or_extra")
    expect(lambda y: y["observation"]["artifacts"][0].update(sha256="d"*64), "HOLD", "artifact_bytes_mismatch")
    expect(lambda y: y["observation"]["artifacts"][0].update(state="missing",manager_source="missing"), "UNKNOWN", "missing_claimed_bytes")
    expect(lambda y: y["observation"]["artifacts"][0].update(origin=origin(kind="file")), "HOLD", "origin_mismatch")
    def local_miss(y):
        y["requirements"]["artifacts"][0]["origin"] = origin(kind="file")
        y["observation"]["artifacts"][0].update(origin=origin(kind="file"), state="missing", sha256=None, size=None, manager_source="missing")
    expect(local_miss, "HOLD", "missing_local_source")
    expect(lambda y: y["observation"].update(closure="unknown"), "UNKNOWN", "operation_closure_unverified")
    expect(lambda y: y["observation"].update(closure="incomplete"), "UNKNOWN", "operation_closure_unverified")
    expect(lambda y: y["observation"].update(shell="powershell"), "HOLD", "runtime_lane_mismatch")
    expect(lambda y: y["observation"].update(lane="node-tests"), "HOLD", "runtime_lane_mismatch")
    expect(lambda y: y["requirements"]["runtimes"].pop("node"), "UNKNOWN", "lane_runtime_missing")
    expect(lambda y: y["observation"]["runtime_sha256"].update(node="2"*64), "UNKNOWN", "runtime_identity")
    expect(lambda y: y["observation"]["artifacts"][0].update(metadata_state="not_applicable"), "HOLD", "manager_metadata_missing")
    expect(lambda y: y["observation"]["runtime_sha256"].update(uv="4"*64), "HOLD", "runtime_executable_mismatch:uv")
    expect(lambda y: y["observation"]["artifacts"][0].update(manager_source="missing"), "HOLD", "manager_source_missing")
    expect(lambda y: y["observation"]["artifacts"][0].update(manager_source="unknown"), "UNKNOWN", "manager_source_unverified")
    expect(lambda y: y["observation"]["artifacts"][0].update(metadata_state="missing"), "HOLD", "manager_metadata_missing")
    # Literal selected-Python requirement controls. A universal Python 3
    # tag is not independent of the selected interpreter. Exercise both
    # roles with known bytes and explicit misses, including absent Python.
    for role, py, present in itertools.product(
            ("wheel", "build-wheel"), ("2.7.18", "3.12.0", "4.0.0", None), (False, True)):
        y = fresh()
        y["requirements"]["artifacts"][0]["role"] = role
        for item in (y["requirements"], y["observation"]):
            if py is None:
                item["runtimes"].pop("python")
                item["runtime_sha256"].pop("python")
                item["lane"] = "node-tests"
            else:
                item["runtimes"]["python"] = py
        if not present:
            y["observation"]["artifacts"][0].update(
                state="missing", sha256=None, size=None, manager_source="missing")
        r = e(y)
        want = ("READY", False) if present else ("HOLD", True)
        if py != "3.12.0":
            want = ("UNKNOWN", False)
            require(r["reasons"] == ["wheel_python3_required"], "wheel Python major/missing reason")
        require((r["status"], r["plan"] is not None) == want, "wheel Python major/missing admission")
        count += 1
    # Exact bounded platform wheel: a matching CPython and host tag succeeds.
    y = fresh()
    n = "demo-1.0.0-cp312-cp312-manylinux_2_28_x86_64.whl"
    y["requirements"]["artifacts"][0].update(name=n, role="wheel", host="linux-x64", origin=origin(n))
    y["observation"]["artifacts"][0].update(name=n, host="linux-x64", origin=origin(n))
    require(e(y)["status"]=="READY","native wheel positive")
    count += 1
    y["requirements"]["runtimes"]["python"]="3.10.0"
    y["observation"]["runtimes"]["python"]="3.10.0"
    require(e(y)["reasons"]==["wheel_tag_unsupported"],"wrong Python wheel tag")
    count += 1
    # Synthetic explicit cache misses: three independent names and hashes, grouped
    # by recorded approval declaration, no actual authority. Exact cap boundary.
    def partition(sizes):
        y = fresh()
        y["requirements"]["artifacts"] = []
        y["observation"]["artifacts"] = []
        for i,n in enumerate(sizes):
            a = "demo-"+str(i)+"-1.0.0-py3-none-any.whl"
            y["requirements"]["artifacts"].append({"name":a,"role":"wheel","host":"any",
                "sha256":str(i+1)*64,"size":n,"origin":origin(a),
                "approval":"declared-approved" if i==0 else "required"})
            y["observation"]["artifacts"].append({"name":a,"host":"any","state":"missing",
                "sha256":None,"size":None,"origin":origin(a),"observed_at":NOW,
                "metadata_state":"available","manager_source":"missing"})
        return y
    y = partition([preflight.MAX_ARTIFACT, preflight.MAX_ARTIFACT])
    r = e(y)
    require(r["status"]=="HOLD" and r["plan"]["total_bytes"]==preflight.MAX_PLAN, "exact cap")
    count += 1
    y = partition([preflight.MAX_ARTIFACT, preflight.MAX_ARTIFACT, 1])
    require(e(y)["reasons"]==["plan_size_limit"] and e(y)["plan"] is None, "cap+1")
    count += 1
    y = partition([100,200,300])
    r = e(y)
    require(r["plan"]["lock_sha256"]==OTHER and r["plan"]["host"]=="linux-x64"
            and r["plan"]["total_bytes"]==600 and r["plan"]["declared_approved_count"]==1
            and r["plan"]["approval_groups"]==1 and len(r["plan"]["artifacts"])==3, "grouped plan")
    count += 1
    # Determinism independent of list order.
    y["requirements"]["artifacts"].reverse()
    y["observation"]["artifacts"].reverse()
    require(e(y)==r,"order independent")
    count += 1
    y["requirements"]["artifacts"][1]["sha256"]=y["requirements"]["artifacts"][0]["sha256"]
    require(e(y)["reasons"]==["duplicate_manifest_identity"],"duplicate digest")
    count += 1
    return count, {"simulated_iterative_unapproved_approvals": 2,
                   "simulated_grouped_unapproved_approvals": 1,
                   "explicit_missing_artifacts": 3, "declared_preapproved": 1}


def mutations():
    src = (ROOT/"preflight.py").read_text(encoding="utf-8")
    pairs = (
        ('if req["host"] != obs["host"]:', 'if False:'),
        ('if req["runtimes"][name] != obs["runtimes"][name]:', 'if False:'),
        ('if req["lock_sha256"] != obs["lock_sha256"]:', 'if False:'),
        ('if req["build_sha256"] != obs["build_sha256"]:', 'if False:'),
        ('if m["origin"] != c["origin"]:', 'if False:'),
        ('if m["sha256"] != c["sha256"] or m["size"] != c["size"]:', 'if False:'),
        ('require(fresh(now, obs["observed_at"]), "observation_stale_or_future")', 'pass'),
        ('if not misses:', 'if True:'),
    )
    killed = 0
    for old,new in pairs:
        require(src.count(old)==1,"unique mutation anchor")
        mod=types.ModuleType("mutant")
        exec(compile(src.replace(old,new),"<mutant>","exec"),mod.__dict__)
        try:
            oracle(mod.evaluate)
        except RuntimeError as exc:
            require(str(exc)=="literal 256-world oracle","unrelated mutation failure")
            killed += 1
        else:
            raise RuntimeError("surviving mutant")
    target_pairs = (
        ('require(py is not None and py.split(".")[0] == "3" and observed_py is not None and observed_py.split(".")[0] == "3", "wheel_python3_required")', 'pass'),
        ('require(fresh(now, a["observed_at"]), "cache_stale_or_future")', 'pass'),
        ('require(name.casefold() not in folded and a["sha256"] not in hashes, "duplicate_manifest_identity")', 'pass'),
        ('require(name.endswith(f"{TAG}"), "wheel_tag_unsupported")', 'pass'),
        ('if total > MAX_PLAN:', 'if False:'),
        ('if m["origin"]["kind"] != "registry":', 'if False:'),
        ('require(obs["closure"] == "complete", "operation_closure_unverified")', 'pass'),
        ('if req["runtime_sha256"][name] != obs["runtime_sha256"][name]:', 'if False:'),
        ('if c["manager_source"] != "available":', 'if False:'),
        ('if c["metadata_state"] == "missing" or (\n                m["origin"]["kind"] == "registry" and c["metadata_state"] == "not_applicable"):', 'if False:'),
    )
    for old,new in target_pairs:
        old=old.replace("{TAG}", "{tag}-{tag}-{platform}.whl").replace('f"{tag}', 'f"-{tag}')
        require(src.count(old)==1,"unique targeted mutation anchor")
        mod=types.ModuleType("target_mutant")
        exec(compile(src.replace(old,new),"<target mutant>","exec"),mod.__dict__)
        try:
            controls(mod.evaluate)
        except RuntimeError as exc:
            require(str(exc).startswith("targeted control ") or str(exc) in
                    ("wrong Python wheel tag","cap+1","duplicate digest","wheel Python major/missing reason","wheel Python major/missing admission"),"unrelated targeted failure")
            killed += 1
        else:
            raise RuntimeError("surviving targeted mutant")
    return killed


def cli():
    args=[sys.executable,"-B"]
    if sys.flags.optimize:
        args.append("-O")
    args.append(str(ROOT/"preflight.py"))
    x=fresh()
    bad=fresh()
    for item in (bad["requirements"], bad["observation"]):
        item["runtimes"]["python"]="2.7.18"
    bad_miss=copy.deepcopy(bad)
    bad_miss["observation"]["artifacts"][0].update(
        state="missing", sha256=None, size=None, manager_source="missing")
    for raw,code,status in ((json.dumps(x).encode(),0,"READY"),
                            (json.dumps(bad).encode(),2,"UNKNOWN"),
                            (json.dumps(bad_miss).encode(),2,"UNKNOWN"),
                            (json.dumps(world((False,True,True,True,True,True,True,True))[0]).encode(),1,"HOLD"),
                            (b'{"schema":1,"schema":1}',2,"UNKNOWN"),
                            (b"x"*(preflight.MAX_INPUT+1),2,"UNKNOWN")):
        p=subprocess.run(args,input=raw,capture_output=True,check=False,timeout=20)
        result=json.loads(p.stdout)
        require(p.returncode==code and result["status"]==status and not p.stderr,"actual CLI")
        if status=="UNKNOWN":
            require(result["plan"] is None,"UNKNOWN CLI must not plan")
    return 6


if __name__=="__main__":
    result=oracle(preflight.evaluate)
    result["targeted_controls"],result["simulated_approval_comparison"]=controls()
    result["mutants_killed"]=mutations()
    result["cli_controls"]=cli()
    print(json.dumps(result,sort_keys=True))
