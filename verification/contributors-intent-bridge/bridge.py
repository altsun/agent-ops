"""Verification-only contributor intent bridge. Synthetic evidence, never authority."""
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CENTRAL = "445ba5f6391b2b68cd7139c2cbb2a332efea9c02"
GENERATOR = "86653ca430f0d792d247169bb8cb61863900aadd"
OWNER = 23631165
POLICY = "contributors-intent-v1"
MAX_INPUT = 16 * 1024 * 1024
SCOPE = {
    "altsun/forklens": (1513733717, ("README.md",)),
    "altsun/manga-reader": (1390065465, ("README.md", "README.vi.md")),
    "altsun/relationships": (1234370048, ("README.md",)),
    "altsun/dependency-updater": (1385635242, ("README.md",)),
}


class Hold(ValueError):
    pass


def need(ok, reason):
    if not ok:
        raise Hold(reason)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def hex_value(value, length):
    return type(value) is str and re.fullmatch("[0-9a-f]{" + str(length) + "}", value) is not None


def fields(value, names):
    need(type(value) is dict and set(value) == set(names), "shape")


def integer(value):
    return type(value) is int and 0 < value < 2**63


def module(name, path, expected):
    need(sha(path.read_bytes()) == expected, "pinned_source")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def modules():
    planner = module("intent_pinned_planner", ROOT / "scripts/plan-contributors-readme.py",
                     "8194895770ef868412e240146bca7469f8f561d94ed215f62f4d17dbb85c6ca1")
    refs = module("intent_pinned_refs", ROOT / "scripts/preview-contributors-reader-p2.py",
                  "021160d908d3c92635bbd3c2cd0c716f319c4c59654c4989777ae51dd0ced3bd")
    return planner, refs, planner.load_pure(planner.SOURCE.read_bytes())


def observe(observation, mods):
    fields(observation, ("schema", "central_sha", "run_id", "attempt", "observed_at", "transcript"))
    need(observation["schema"] == "synthetic-intent-observation-v1", "synthetic_only")
    need(observation["central_sha"] == CENTRAL, "central_identity")
    need(integer(observation["run_id"]) and type(observation["attempt"]) is int
         and observation["attempt"] == 1 and integer(observation["observed_at"]), "run_identity")
    f = observation["transcript"]
    fields(f, ("schema", "evidence", "repository", "event", "ref", "sha", "reads"))
    need(f["schema"] == "contributors-planner-synthetic-v1" and f["evidence"] == "synthetic_only",
         "synthetic_only")
    repo = f["repository"]
    need(type(repo) is str and repo in SCOPE and f["ref"] == "refs/heads/main"
         and f["event"] in ("schedule", "workflow_dispatch") and hex_value(f["sha"], 40), "scope")
    rid, files = SCOPE[repo]
    planner, refs, ns = mods
    need(ns["OWNER_ID"] == OWNER and ns["REPOS"][repo] == (rid, "main", False, files), "pinned_scope")
    api = planner.FixtureReads(f["reads"], repo)
    evaluated = False

    def branch_check(api, repo, base, sha_value):
        nonlocal evaluated
        refs.branch_absent(api, repo, base, sha_value)
        evaluated = True

    try:
        plan, old, new = planner.plan_from_reader(ns, repo, rid, "main", False, files, f["sha"],
                    api, evidence="SYNTHETIC_INTENT_ONLY", provider_calls=False, check_branch=branch_check)
    except (planner.Hold, refs.Hold) as exc:
        # Planner reasons already fixed; do not transfer arbitrary fixture values.
        raise Hold("read_scope_unverified") from exc
    need(plan["status"] == "PROPOSAL_ONLY" and evaluated and new and set(old) == set(files)
         and set(new) <= set(files), "changed_scope")
    # Build from independently re-rendered actual bytes, not supplied digest fields.
    changes = [{"path": p, "old_blob": blob(old[p]), "new_blob": blob(new[p]),
                "old_sha256": sha(old[p]), "new_sha256": sha(new[p])} for p in sorted(new)]
    need(plan["changes"] == changes and all(old[p] != new[p] for p in new), "render_identity")
    need(hex_value(plan["census_sha256"], 64) and
         plan["plan_sha256"] == sha(canonical({k: v for k, v in plan.items() if k != "plan_sha256"})),
         "plan_identity")
    baseline = [{"path": p, "old_blob": blob(old[p]), "old_sha256": sha(old[p])} for p in sorted(old)]
    intent = {"schema": POLICY, "owner_id": OWNER, "repository": repo, "repository_id": rid,
              "base_branch": "main", "base_sha": f["sha"], "central_sha": CENTRAL,
              "generator_blob": GENERATOR, "census_sha256": plan["census_sha256"],
              "baseline": baseline, "changes": changes}
    receipt = {"schema": "synthetic-intent-observation-receipt-v1", "run_id": observation["run_id"],
               "attempt": observation["attempt"], "observed_at": observation["observed_at"],
               "event": f["event"], "plan_sha256": plan["plan_sha256"], "intent_sha256": sha(canonical(intent)),
               "writer_authority": False, "actual_provider_calls": False}
    receipt["receipt_sha256"] = sha(canonical(receipt))
    return receipt, intent


def compare(request, mods):
    fields(request, ("schema", "before", "fresh", "expected", "now"))
    need(request["schema"] == "synthetic-intent-handoff-v1", "synthetic_only")
    expected = request["expected"]
    fields(expected, ("receipt_sha256", "intent_sha256"))
    need(all(hex_value(x, 64) for x in expected.values()), "receipt_binding")
    before, prior_intent = observe(request["before"], mods)
    need(before["receipt_sha256"] == expected["receipt_sha256"]
         and before["intent_sha256"] == expected["intent_sha256"], "receipt_binding")
    fresh, fresh_intent = observe(request["fresh"], mods)
    now = request["now"]
    need(integer(now) and before["observed_at"] <= fresh["observed_at"] <= now
         and now - before["observed_at"] <= 900 and now - fresh["observed_at"] <= 60
         and before["run_id"] != fresh["run_id"], "freshness")
    need(prior_intent == fresh_intent and before["intent_sha256"] == fresh["intent_sha256"], "intent_mismatch")
    return {"status": "MATCHED_SYNTHETIC_INTENT_ONLY", "intent_sha256": before["intent_sha256"],
            "prior_receipt_sha256": before["receipt_sha256"], "fresh_receipt_sha256": fresh["receipt_sha256"],
            "writer_authority": False, "actual_provider_calls": False}


def unique(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, "duplicate_json")
        result[key] = value
    return result


def reject_number(_):
    raise Hold("noninteger_json")


def main():
    try:
        data = sys.stdin.buffer.read(MAX_INPUT + 1)
        need(0 < len(data) <= MAX_INPUT, "input_size")
        value = json.loads(data, object_pairs_hook=unique, parse_float=reject_number, parse_constant=reject_number)
        output = compare(value, modules())
        print(json.dumps(output, sort_keys=True))
        return 0
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        print('{"status":"HOLD","writer_authority":false,"actual_provider_calls":false}')
        return 1


if __name__ == "__main__":
    sys.exit(main())
