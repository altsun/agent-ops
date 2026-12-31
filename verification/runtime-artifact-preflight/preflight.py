"""Synthetic-only offline runtime, lock and artifact preflight."""
import json
import re
import sys

MAX_INPUT = 64 * 1024
MAX_COUNT = 64
MAX_ARTIFACT = 50 * 1024 * 1024
MAX_PLAN = 100 * 1024 * 1024
MAX_AGE = 3600
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
VERSION = re.compile(r"(?:0|[1-9][0-9]{0,3})(?:\.(?:0|[1-9][0-9]{0,3})){2}\Z")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}\Z")
HOSTS = {"linux-x64", "windows-x64"}
TOOLS = {"node", "python", "uv"}
ROLES = {"runtime", "wheel", "build-wheel"}
AUTHORITY = {"acquire": False, "install": False, "grant": False,
             "write_cache": False, "ci": False, "merge": False, "deploy": False}


class Unknown(ValueError):
    """Input cannot establish a trustworthy declared observation."""


def require(ok, reason):
    if not ok:
        raise Unknown(reason)


def keys(value, expected):
    return type(value) is dict and set(value) == set(expected)


def digest(value):
    return type(value) is str and DIGEST.fullmatch(value) is not None


def version(value):
    return type(value) is str and VERSION.fullmatch(value) is not None


def safe_name(value):
    return (type(value) is str and NAME.fullmatch(value) is not None
            and not value.endswith(".") and value.split(".")[0].upper() not in
            {"CON", "PRN", "AUX", "NUL", *("COM"+str(i) for i in range(1, 10)),
             *("LPT"+str(i) for i in range(1, 10))})


def timestamp(value):
    return type(value) is int and 0 <= value <= 2**53-1


def size(value):
    return type(value) is int and 0 < value <= MAX_ARTIFACT


def fresh(as_of, observed):
    return timestamp(observed) and 0 <= as_of - observed <= MAX_AGE


def valid_origin(value, name):
    # Only a fictional public registry identity or synthetic file alias.
    # No actual location, user path, credential, query or fragment accepted.
    return keys(value, ("kind", "identity")) and (
        (value["kind"] == "registry" and
         value["identity"] == "https://registry.example.invalid/artifacts/" + name)
        or (value["kind"] == "file" and value["identity"] == "file:" + name))


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, "duplicate_json_key")
        obj[key] = value
    return obj


def decision(status, reasons=(), plan=None):
    return {"schema": 1, "status": status, "reasons": sorted(set(reasons)),
            "plan": plan, "authority": dict(AUTHORITY),
            "scope": "synthetic_metadata_only"}


def evaluate(data):
    try:
        return checked(data)
    except Unknown as exc:
        return decision("UNKNOWN", [str(exc)])


def checked(data):
    require(keys(data, ("schema", "scope", "as_of", "requirements", "observation")), "schema")
    require(type(data["schema"]) is int and data["schema"] == 1, "schema")
    require(type(data["scope"]) is str and
            re.fullmatch(r"synthetic:[a-z0-9-]{1,40}", data["scope"]) is not None, "synthetic_scope")
    now = data["as_of"]
    require(timestamp(now), "as_of")
    req, obs = data["requirements"], data["observation"]
    require(keys(req, ("host", "shell", "lane", "runtimes", "runtime_sha256", "lock_sha256", "build_sha256", "artifacts")), "requirements")
    require(keys(obs, ("host", "shell", "lane", "runtimes", "runtime_sha256", "lock_sha256", "build_sha256", "observed_at", "closure", "artifacts")), "observation")
    require(type(req["host"]) is str and req["host"] in HOSTS, "host_unsupported")
    require(type(obs["host"]) is str and obs["host"] in HOSTS, "host_unsupported")
    for item in (req, obs):
        require(item["shell"] in ("powershell", "bash") and
                item["lane"] in ("python-tests", "node-tests", "combined-tests"), "lane_or_shell")
    require(obs["closure"] in ("complete", "incomplete", "unknown"), "closure_schema")
    require(obs["closure"] == "complete", "operation_closure_unverified")
    require(fresh(now, obs["observed_at"]), "observation_stale_or_future")
    require(type(req["runtimes"]) is dict and 1 <= len(req["runtimes"]) <= 3
            and set(req["runtimes"]) <= TOOLS and all(version(v) for v in req["runtimes"].values()), "runtime_requirements")
    lane_tools = {"node-tests": {"node"}, "python-tests": {"python"},
                  "combined-tests": {"node", "python"}}
    require(lane_tools[req["lane"]] <= set(req["runtimes"]), "lane_runtime_missing")
    require(type(obs["runtimes"]) is dict and set(obs["runtimes"]) == set(req["runtimes"])
            and all(version(v) for v in obs["runtimes"].values()), "runtime_observation")
    for item in (req, obs):
        require(type(item["runtime_sha256"]) is dict and
                set(item["runtime_sha256"]) == set(item["runtimes"]) and
                all(digest(v) for v in item["runtime_sha256"].values())
                and len(set(item["runtime_sha256"].values())) == len(item["runtime_sha256"]), "runtime_identity")
    require(digest(req["lock_sha256"]) and digest(obs["lock_sha256"]), "lock_digest")
    require(req["build_sha256"] is None or digest(req["build_sha256"]), "build_pin")
    require(obs["build_sha256"] is None or digest(obs["build_sha256"]), "build_pin")
    require(type(req["artifacts"]) is list and 1 <= len(req["artifacts"]) <= MAX_COUNT,
            "manifest_count")
    require(type(obs["artifacts"]) is list and len(obs["artifacts"]) <= MAX_COUNT,
            "cache_count")
    blockers = []
    if req["host"] != obs["host"]:
        blockers.append("host_mismatch")
    if req["shell"] != obs["shell"] or req["lane"] != obs["lane"]:
        blockers.append("runtime_lane_mismatch")
    for name in req["runtimes"]:
        if req["runtime_sha256"][name] != obs["runtime_sha256"][name]:
            blockers.append("runtime_executable_mismatch:" + name)
        if req["runtimes"][name] != obs["runtimes"][name]:
            blockers.append("runtime_mismatch:" + name)
    if req["lock_sha256"] != obs["lock_sha256"]:
        blockers.append("lock_mismatch")
    if req["build_sha256"] != obs["build_sha256"]:
        blockers.append("build_pin_mismatch")
    manifest, folded, hashes = {}, set(), set()
    for a in req["artifacts"]:
        require(keys(a, ("name", "role", "host", "sha256", "size", "origin", "approval")), "manifest_record")
        name = a["name"]
        require(safe_name(name) and digest(a["sha256"]) and size(a["size"]), "artifact_identity")
        require(type(a["role"]) is str and a["role"] in ROLES, "artifact_role")
        require(type(a["host"]) is str and a["host"] in HOSTS | {"any"}, "artifact_host")
        require(a["host"] != "any" or a["role"] != "runtime", "artifact_host")
        require(a["approval"] in ("declared-approved", "required"), "approval_declaration")
        require(valid_origin(a["origin"], name), "artifact_origin")
        require(name.casefold() not in folded and a["sha256"] not in hashes, "duplicate_manifest_identity")
        folded.add(name.casefold())
        hashes.add(a["sha256"])
        manifest[name] = a
        if a["host"] not in ("any", req["host"]):
            blockers.append("artifact_not_applicable")
        if a["role"] == "build-wheel":
            require(req["build_sha256"] is not None and obs["build_sha256"] is not None,
                    "build_pin_missing")
        if a["role"] in ("wheel", "build-wheel"):
            py = req["runtimes"].get("python")
            observed_py = obs["runtimes"].get("python")
            require(py is not None and py.split(".")[0] == "3" and observed_py is not None and observed_py.split(".")[0] == "3", "wheel_python3_required")
            if a["host"] == "any":
                require(name.endswith("-py3-none-any.whl"), "wheel_tag_unsupported")
            else:
                tag = "cp" + "".join(py.split(".")[:2])
                platform = {"linux-x64": "manylinux_2_28_x86_64",
                            "windows-x64": "win_amd64"}[a["host"]]
                require(name.endswith(f"-{tag}-{tag}-{platform}.whl"), "wheel_tag_unsupported")
    cache, aliases, observed_hashes = {}, set(), set()
    for a in obs["artifacts"]:
        require(keys(a, ("name", "host", "state", "sha256", "size", "origin", "observed_at", "metadata_state", "manager_source")), "cache_record")
        name = a["name"]
        require(safe_name(name) and name.casefold() not in aliases, "duplicate_or_unsafe_cache_name")
        aliases.add(name.casefold())
        require(type(a["host"]) is str and a["host"] in HOSTS | {"any"}, "cache_host")
        require(valid_origin(a["origin"], name), "cache_origin")
        require(fresh(now, a["observed_at"]), "cache_stale_or_future")
        require(a["state"] in ("available", "missing"), "cache_state")
        require(a["metadata_state"] in ("available", "missing", "not_applicable") and
                a["manager_source"] in ("available", "missing"), "manager_source_unverified")
        require(a["state"] != "missing" or a["manager_source"] == "missing",
                "manager_source_contradiction")
        if a["state"] == "available":
            require(digest(a["sha256"]) and size(a["size"]), "cache_identity")
            require(a["sha256"] not in observed_hashes, "duplicate_cache_digest")
            observed_hashes.add(a["sha256"])
        else:
            require(a["sha256"] is None and a["size"] is None, "missing_claimed_bytes")
        cache[name] = a
    require(set(cache) == set(manifest), "cache_inventory_incomplete_or_extra")
    misses = []
    for name in sorted(manifest):
        m, c = manifest[name], cache[name]
        if m["host"] != c["host"]:
            blockers.append("cache_host_mismatch")
        if m["origin"] != c["origin"]:
            blockers.append("origin_mismatch")
        if c["metadata_state"] == "missing" or (
                m["origin"]["kind"] == "registry" and c["metadata_state"] == "not_applicable"):
            blockers.append("manager_metadata_missing")
        if c["state"] == "available":
            if c["manager_source"] != "available":
                blockers.append("manager_source_missing")
            if m["sha256"] != c["sha256"] or m["size"] != c["size"]:
                blockers.append("artifact_bytes_mismatch")
        else:
            if m["origin"]["kind"] != "registry":
                blockers.append("missing_local_source")
            misses.append({"name": name, "sha256": m["sha256"], "size": m["size"],
                           "origin": m["origin"], "host": m["host"],
                           "approval": m["approval"]})
    if blockers:
        return decision("HOLD", blockers)
    if not misses:
        return decision("READY")
    total = sum(a["size"] for a in misses)
    if total > MAX_PLAN:
        return decision("HOLD", ["plan_size_limit"])
    plan = {"host": req["host"], "shell": req["shell"], "lane": req["lane"],
            "runtimes": dict(req["runtimes"]), "runtime_sha256": dict(req["runtime_sha256"]),
            "lock_sha256": req["lock_sha256"], "build_sha256": req["build_sha256"],
            "as_of": now, "artifacts": misses, "total_bytes": total,
            "approval_groups": int(any(a["approval"] == "required" for a in misses)),
            "declared_approved_count": sum(a["approval"] == "declared-approved" for a in misses)}
    return decision("HOLD", ["explicit_cache_miss"], plan)


def main():
    raw = sys.stdin.buffer.read(MAX_INPUT + 1)
    try:
        require(0 < len(raw) <= MAX_INPUT, "input_size")
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                           parse_constant=lambda _: (_ for _ in ()).throw(Unknown("json_constant")))
        result = evaluate(value)
    except (Unknown, UnicodeError, json.JSONDecodeError, RecursionError, ValueError):
        result = decision("UNKNOWN", ["invalid_input"])
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return {"READY": 0, "HOLD": 1, "UNKNOWN": 2}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
