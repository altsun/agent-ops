"""Independent literal oracle and mutation witnesses for the offline intent bridge."""
import base64
import copy
import hashlib
import importlib.util
import json
from itertools import product
from pathlib import Path
import subprocess
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(__file__).with_name("bridge.py")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


b = load("bridge", SOURCE)
f = load("existing_literal_fixture", ROOT / "verification/contributors-planner/check.py")
mods = b.modules()
TARGET = "automation/contributors-readme"
BASE = "a" * 40
CENTRAL = "445ba5f6391b2b68cd7139c2cbb2a332efea9c02"
GENERATOR = "86653ca430f0d792d247169bb8cb61863900aadd"


def need(ok, message):
    if not ok:
        raise RuntimeError(message)


def row(repo, ref, sha, node):
    return {"ref": "refs/heads/" + ref, "node_id": node,
            "url": "https://api.github.com/repos/" + repo + "/git/refs/heads/" + ref,
            "object": {"type": "commit", "sha": sha,
                       "url": "https://api.github.com/repos/" + repo + "/git/commits/" + sha}}


def reference(repo, target, values):
    return {"route": "/repos/" + repo + "/git/matching-refs/heads/" + target,
            "status": 200, "value": copy.deepcopy(values), "link": ""}


def observation(run=71, t=1000, **kwargs):
    transcript, old, want = f.fixture(**kwargs)
    repo = transcript["repository"]
    if not kwargs.get("existing_text", False):
        idx = next(i for i, e in enumerate(transcript["reads"]) if e["status"] == 404)
        control = [row(repo, "main", BASE, "main_node")]
        transcript["reads"][idx:idx + 1] = [reference(repo, "main", control),
                    reference(repo, TARGET, []), reference(repo, TARGET, []), reference(repo, "main", control)]
    return {"schema": "synthetic-intent-observation-v1", "central_sha": CENTRAL, "run_id": run,
            "attempt": 1, "observed_at": t, "transcript": transcript}, old, want


def digest(value):
    # Independent construction of literal known-answer payload; JSON encoding
    # convention and SHA primitive are deliberately shared specification.
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def oid(data):
    return hashlib.sha1(("blob %d" % len(data)).encode() + bytes([0]) + data).hexdigest()


def literal_intent(repo, old, want):
    stamp = "2026-01-01T00:00:00Z"
    # Literal expected normalized closed census from existing fictional PR rows;
    # no calls to the implementation's census, digest, render or blob helpers.
    records = {1: [9000010001, stamp, 23631165, "FixtureOwner", "User"],
               2: [9000010002, stamp, 9000000001, "FixtureAlice", "User"],
               3: [9000010003, stamp, 9000000002, "FixtureBob", "User"],
               4: [9000010004, stamp, 9000000001, "FixtureAlice", "User"],
               5: [9000010005, stamp, 9000000003, "FixtureBot[bot]", "Bot"],
               6: [9000010006, None]}
    return {"schema": "contributors-intent-v1", "owner_id": 23631165,
            "repository": repo, "repository_id": f.ALLOWED[repo][0],
            "base_branch": "main", "base_sha": BASE, "central_sha": CENTRAL,
            "generator_blob": GENERATOR, "census_sha256": digest(records),
            "baseline": [{"path": p, "old_blob": oid(old[p]),
                          "old_sha256": hashlib.sha256(old[p]).hexdigest()} for p in sorted(old)],
            "changes": [{"path": p, "old_blob": oid(old[p]), "new_blob": oid(want[p]),
                         "old_sha256": hashlib.sha256(old[p]).hexdigest(),
                         "new_sha256": hashlib.sha256(want[p]).hexdigest()} for p in sorted(want)]}


def request():
    before, _, _ = observation()
    fresh, _, _ = observation(72, 1010, other_open=True)
    r, _ = b.observe(before, mods)
    return {"schema": "synthetic-intent-handoff-v1", "before": before, "fresh": fresh,
            "expected": {"receipt_sha256": r["receipt_sha256"], "intent_sha256": r["intent_sha256"]},
            "now": 1015}


def read(fresh, substring, occurrence=0):
    return [e for e in fresh["transcript"]["reads"] if substring in e["route"]][occurrence]


def observed_unchanged_vi(run, t, suffix):
    x, _, want = observation(run, t, repo="altsun/manga-reader")
    raw = want["README.vi.md"] + suffix
    tree = read(x, "/git/trees/")["value"]["tree"]
    next(e for e in tree if e["path"] == "README.vi.md")["sha"] = oid(raw)
    entry = read(x, "/contents/README.vi.md")["value"]
    entry.update(sha=oid(raw), size=len(raw), content=base64.b64encode(raw).decode())
    return x

def mutate_case(q, case):
    if case == "receipt":
        q["expected"]["receipt_sha256"] = "b" * 64
    elif case == "intent":
        # Same marker output; changed complete stable census still invalidates.
        for i in (0, 1):
            rows = read(q["fresh"], "state=closed", i)["value"]
            extra = copy.deepcopy(rows[-1]); extra["id"] += 100; extra["number"] += 100
            rows.append(extra)
    elif case == "late":
        q["now"] = 1071  # 61 seconds after fresh observation
    elif case == "run":
        q["fresh"]["run_id"] = q["before"]["run_id"]
    elif case == "branch":
        repo = q["fresh"]["transcript"]["repository"]
        for i in (0, 1):
            read(q["fresh"], "/git/matching-refs/heads/" + TARGET, i)["value"] = [row(repo, TARGET, "b"*40, "target")]
    elif case == "overlap":
        read(q["fresh"], "/pulls/999/files")["value"][0]["filename"] = "README.md"
    elif case == "missing_refs":
        q["fresh"]["transcript"]["reads"] = [e for e in q["fresh"]["transcript"]["reads"]
                                              if "/git/matching-refs/" not in e["route"]]
    elif case == "central":
        q["fresh"]["central_sha"] = "d" * 40
    else:
        raise RuntimeError("unknown fixture")


def held(q, reason, compare=b.compare):
    try:
        compare(q, mods)
    except b.Hold as exc:
        need(str(exc) == reason, "unexpected refusal " + str(exc) + " vs " + reason)
        return
    raise RuntimeError("negative admitted: " + reason)


def main():
    start = monotonic()
    literal = 0
    for repo, ack, crlf, other in product(f.ALLOWED, (False, True), (False, True), (False, True)):
        x, old, want = observation(repo=repo, ack=ack, crlf=crlf, other_open=other)
        observed, intent = b.observe(x, mods)
        expect = literal_intent(repo, old, want)
        need(intent == expect and observed["intent_sha256"] == digest(expect), "literal intended bytes")
        need(observed["writer_authority"] is False and observed["actual_provider_calls"] is False, "authority")
        literal += 1
    q = request()
    x, old = b.observe(q["before"], mods)
    y, new = b.observe(q["fresh"], mods)
    need(old == new and x["intent_sha256"] == y["intent_sha256"]
         and x["plan_sha256"] != y["plan_sha256"] and x["receipt_sha256"] != y["receipt_sha256"],
         "non-vacuous distinct read manifests same intent")
    q["now"] = 1070
    need(b.compare(q, mods)["status"] == "MATCHED_SYNTHETIC_INTENT_ONLY", "inclusive freshness")
    q = request(); q["fresh"]["observed_at"] = 1840; q["now"] = 1900
    need(b.compare(q, mods)["status"] == "MATCHED_SYNTHETIC_INTENT_ONLY", "inclusive original age")
    cases = ("receipt", "intent", "late", "run", "branch", "overlap", "central")
    reasons = ("receipt_binding", "intent_mismatch", "freshness", "freshness",
               "read_scope_unverified", "read_scope_unverified", "central_identity")
    fp = fn = admitted = worlds = 0
    for bits in product((False, True), repeat=len(cases)):
        q = request()
        for case, bit in zip(cases, bits):
            if bit:
                mutate_case(q, case)
        expected = not any(bits)  # independent closed conjunction of seven guards.
        try:
            result = b.compare(q, mods)
            need(result["writer_authority"] is False and result["actual_provider_calls"] is False, "authority")
            actual = result["status"] == "MATCHED_SYNTHETIC_INTENT_ONLY"
        except b.Hold:
            actual = False
        fp += int(actual and not expected); fn += int(expected and not actual)
        admitted += int(actual); worlds += 1
    need((worlds, admitted, fp, fn) == (128, 1, 0, 0), "world oracle")
    for case, reason in zip(cases, reasons):
        q = request(); mutate_case(q, case); held(q, reason)
    negative = len(cases)
    for key, value, reason in (("attempt", 2, "run_identity"), ("attempt", True, "run_identity"),
                               ("observed_at", 999, "freshness"), ("observed_at", 1016, "freshness"),
                               ("schema", "live", "synthetic_only")):
        q = request(); q["fresh"][key] = value; held(q, reason); negative += 1
    q = request(); q["fresh"]["observed_at"] = 1841; q["now"] = 1901; held(q, "freshness"); negative += 1
    q = request(); q["fresh"], _, _ = observation(72, 1010, existing_text=True); held(q, "changed_scope"); negative += 1
    q = request(); q["fresh"], _, _ = observation(72, 1010, repo="altsun/manga-reader"); held(q, "intent_mismatch"); negative += 1
    q = request(); q["fresh"]["transcript"]["ref"] = "refs/heads/other"; held(q, "scope"); negative += 1
    q = request(); q["fresh"]["transcript"]["evidence"] = "live"; held(q, "synthetic_only"); negative += 1
    q = request(); q["expected"]["intent_sha256"] = "c"*64; held(q, "receipt_binding"); negative += 1
    q = request(); q["fresh"]["transcript"]["reads"].pop(); held(q, "read_scope_unverified"); negative += 1
    q = request(); q["fresh"]["transcript"]["reads"].append(copy.deepcopy(q["fresh"]["transcript"]["reads"][-1])); held(q, "read_scope_unverified"); negative += 1

    q = request(); mutate_case(q, "missing_refs"); held(q, "read_scope_unverified"); negative += 1
    q = request(); q["now"] = True; held(q, "freshness"); negative += 1
    # Both observations render the same English change; the Vietnamese
    # README is already correct, but an unrelated baseline byte drifts.
    q = request()
    q["before"] = observed_unchanged_vi(71, 1000, b"historic A\n")
    q["fresh"] = observed_unchanged_vi(72, 1010, b"historic B\n")
    prior, old_intent = b.observe(q["before"], mods)
    _, new_intent = b.observe(q["fresh"], mods)
    need(old_intent["changes"] == new_intent["changes"] and len(old_intent["changes"]) == 1
         and old_intent["baseline"] != new_intent["baseline"], "unchanged language baseline witness")
    q["expected"] = {k: prior[k] for k in ("receipt_sha256", "intent_sha256")}
    held(q, "intent_mismatch"); negative += 1
    # Actual bridge source omission mutations: a formerly rejected witness
    # must now return MATCHED, not merely crash. Existing planner/P2 scopes
    # are independently exercised above; their original mutations preserved.
    source = SOURCE.read_text(encoding="utf-8")
    mutants = [
        ('before["receipt_sha256"] == expected["receipt_sha256"]\n         and before["intent_sha256"] == expected["intent_sha256"]',
         'True', "receipt"),
        ('prior_intent == fresh_intent and before["intent_sha256"] == fresh["intent_sha256"]',
         'True', "intent"),
        ('now - fresh["observed_at"] <= 60', 'True', "late"),
        ('before["run_id"] != fresh["run_id"]', 'True', "run"),
        ('observation["central_sha"] == CENTRAL', 'True', "central"),
        ('refs.branch_absent(api, repo, base, sha_value)', 'if observation["run_id"] == 71: refs.branch_absent(api, repo, base, sha_value)', "missing_refs"),
    ]
    for a, z, case in mutants:
        need(source.count(a) == 1, "mutation anchor")
        namespace = {"__name__": "bridge_mutant", "__file__": str(SOURCE)}
        exec(compile(source.replace(a, z, 1), "<synthetic bridge mutant>", "exec"), namespace)
        q = request(); mutate_case(q, case)
        need(namespace["compare"](q, mods)["status"] == "MATCHED_SYNTHETIC_INTENT_ONLY", "mutant survived witness")
    # Actual CLI: normal or optimized interpreter as selected; no output of raw
    # fixture on malformed, duplicate-key, noninteger or out-of-scope input.
    cmd = [sys.executable, "-B"] + (["-O"] if sys.flags.optimize else []) + [str(SOURCE)]
    good = subprocess.run(cmd, input=json.dumps(request()).encode(), capture_output=True, timeout=10)
    need(good.returncode == 0 and json.loads(good.stdout) == b.compare(request(), mods), "CLI positive")
    bad_inputs = [b'{"secret":"synthetic-never-echo"}', b'{"schema":1,"schema":2}',
                  b'{"now":1e999}', b'{"now":NaN}']
    for raw in bad_inputs:
        p = subprocess.run(cmd, input=raw, capture_output=True, timeout=10)
        need(p.returncode == 1 and json.loads(p.stdout) == {"status": "HOLD", "writer_authority": False,
             "actual_provider_calls": False} and not p.stderr and b"synthetic-never-echo" not in p.stdout, "CLI HOLD")
    print(json.dumps({"literal_worlds": literal, "worlds": worlds, "admitted": admitted, "FP": fp, "FN": fn,
                      "negative_controls": negative, "mutants_killed": len(mutants), "survivors": 0,
                      "cli_positive": 1, "cli_negative": len(bad_inputs),
                      "actual_provider_calls": False, "writer_authority": False,
                      "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
                      "elapsed_seconds": round(monotonic()-start, 3)}, sort_keys=True))


if __name__ == "__main__":
    main()
