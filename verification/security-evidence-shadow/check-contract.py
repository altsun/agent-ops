"""Independent literal fixture oracle for the inactive contract."""
import hashlib
import itertools
import json
from pathlib import Path
import sys
import types

sys.path.insert(0, str(Path(__file__).resolve().parent))
import contract as sut

FP = {"shared": hashlib.sha256(b'["fixture-source","fixture-shared"]').hexdigest(),
      "distinct": hashlib.sha256(b'["fixture-source","fixture-distinct"]').hexdigest(),
      "other": hashlib.sha256(b'["fixture-source","fixture-other"]').hexdigest()}
# Independently read exact merged registry; canonical byte digest checked literally.
REGISTRY_PATH = Path(__file__).resolve().parents[1] / "security-scanner-registry/registry.v1.json"
def registry_pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise RuntimeError("duplicate registry field")
        result[key] = value
    return result


REGISTRY_DOC = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"), object_pairs_hook=registry_pairs)
REGISTRY = json.dumps(REGISTRY_DOC, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
if hashlib.sha256(REGISTRY).hexdigest() != "592660bc3b1395174f1e776d07a0f87727d131c23d35964bf34249824ce11c7f":
    raise RuntimeError("canonical registry digest")
CANARY = "INVENTED_PRIVATE_SENTINEL_not_a_credential"
TYPES = ("missing", "clean", "shared", "distinct", "partial", "stale", "bad")


def check(actual, expected, reason):
    if actual != expected:
        raise AssertionError(reason)


def report(impl, *args):
    return impl.report(*args, registry=REGISTRY)


def compare(impl, *args):
    return impl.compare(*args, registry=REGISTRY)


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def fixture(scanner, kind, revision="new", *, mutation=None, impl=sut, format_override=None):
    is_sem = scanner == "semgrep-ce"
    fmt = format_override if format_override is not None else ("JSON" if is_sem else "SARIF")
    run = 11 if is_sem else 12
    version, tool, rule_digest = ("fixture-1", "5", "6") if is_sem else ("fixture-2", "7", "8")
    head, tree = ("1", "2") if revision == "new" else ("a", "b")
    header = {"repository": "fixture/only", "binding": {
        "catalog_commit": "379d47e6b6e3199d1ed0564f61616ea4ef243a40", "manifest_sha256": "d"*64, "merge_profile_sha256": "e"*64,
        "registry_sha256": "592660bc3b1395174f1e776d07a0f87727d131c23d35964bf34249824ce11c7f", "visibility": "PUBLIC", "head": head*40, "tree": tree*40},
        "scope": "fixture-source", "inventory_sha256": "3"*64, "policy_sha256": "4"*64,
        "scanner": scanner, "scanner_version": version, "tool_sha256": tool*64,
        "rules_sha256": rule_digest*64, "run": run, "attempt": 1, "format": fmt}
    severity = "HIGH" if is_sem else "MEDIUM"
    rule = "fixture-rule-a" if is_sem else "fixture-rule-b"
    path = "fixture-b.py" if is_sem and kind == "distinct" else "fixture-a.py"
    line = 8 if not is_sem and kind == "distinct" else 7
    row = {"rule": rule, "path": path, "line": line, "severity": severity, "exception": None}
    sarif_row = {"ruleId": rule, "level": "error" if is_sem else "warning",
                 "message": {"text": CANARY}, "locations": [{"physicalLocation": {
                     "artifactLocation": {"uri": path}, "region": {"startLine": line}}}],
                 "properties": {"severity": severity, "exception": None}}
    finding = kind in ("shared", "distinct", "partial", "stale")
    rows = [row] if finding else []
    sarif_rows = [sarif_row] if finding else []
    obj = {"schema": "synthetic-security-evidence.v1", "mode": "SYNTHETIC_ONLY", "header": header,
           "measurement": {"state": "INCOMPLETE" if kind == "partial" else "COMPLETE",
                           "start": 950, "end": 960, "database_at": 899 if kind == "stale" else 900,
                           "rules_at": 900, "inventory_complete": kind != "partial", "exception_refs": []},
           "payload": {"results": rows} if fmt == "JSON" else {"version": "2.1.0", "runs": [
               {"tool": {"driver": {"name": scanner, "version": version}}, "results": sarif_rows}]}}
    if mutation:
        mutation(obj)
    raw = encode(obj)
    slot = impl.Slot(scanner, fmt, run, 1, hashlib.sha256(raw).hexdigest())
    if kind == "bad":
        raw = raw + b" "
    return slot, raw


def relation(a, b):
    groups = {}
    for scanner_index, kind in enumerate((a, b)):
        if kind in ("shared", "partial", "stale"):
            groups.setdefault("shared", []).append(scanner_index)
        elif kind == "distinct":
            groups.setdefault("distinct" if scanner_index == 0 else "other", []).append(scanner_index)
    return groups


def build(a, b, revision="new", impl=sut):
    s1 = fixture("semgrep-ce", a, revision, impl=impl)
    s2 = fixture("codeql", b, revision, impl=impl)
    return (s1[0], s2[0]), tuple(s for kind, s in zip((a, b), (s1, s2)) if kind != "missing")


def exercise(impl=sut):
    worlds = complete_count = wrong = leaks = fp = fn = 0
    for a, b in itertools.product(TYPES, repeat=2):
        slots, rows = build(a, b, impl=impl)
        actual = report(impl, "new", slots, rows)
        # Closed-form: complete iff both independently labeled complete; groups
        # independently enumerated from scenario names, not implementation fingerprints.
        complete = a in {"clean", "shared", "distinct"} and b in {"clean", "shared", "distinct"}
        groups = relation(a, b)
        leaks += int(CANARY in json.dumps(actual))
        check(CANARY in json.dumps(actual), False, "privacy projection")
        observed = {f["fingerprint"]: sorted(p["scanner"] for p in f["provenance"]) for f in actual["findings"]}
        expect = {FP[k]: sorted(("semgrep-ce", "codeql")[idx] for idx in members) for k, members in groups.items()}
        actual_complete = actual["coverage"] == "COMPLETE_SYNTHETIC"
        fp += int(actual_complete and not complete)
        fn += int(complete and not actual_complete)
        wrong += int(observed != expect)
        check(actual_complete, complete, "coverage")
        check(observed, expect, "dedup/provenance")
        check(actual["finding_status"], "FINDINGS" if groups else
              ("NO_KNOWN_FIXTURE_FINDINGS" if complete else "UNKNOWN"), "finding status")
        check(all(f["severity_conflict"] == (len(groups[next(k for k, v in FP.items() if v == f["fingerprint"])]) == 2)
                  for f in actual["findings"]), True, "conflict")
        replay = report(impl, "new", slots[::-1], rows[::-1] + rows)
        check(actual, replay, "replay")
        complete_count += int(complete)
        worlds += 1
    check((worlds, complete_count, fp, fn, wrong, leaks), (49, 9, 0, 0, 0, 0), "partition")
    # Full old/current Cartesian product including independently known/unknown sides.
    comparisons = 0
    for a, b, c, d in itertools.product(TYPES, repeat=4):
        old, old_rows = build(a, b, "old", impl)
        new, new_rows = build(c, d, "new", impl)
        result = compare(impl, old, old_rows, new, new_rows)
        before, after = set(relation(a, b)), set(relation(c, d))
        old_known = {a, b} <= {"clean", "shared", "distinct"}
        new_known = {c, d} <= {"clean", "shared", "distinct"}
        expected = {"existing_debt": before & after,
                    "new_findings": (after-before) if old_known else set(),
                    "previous_unknown": (after-before) if not old_known else set(),
                    "not_observed_current": (before-after) if new_known else set(),
                    "current_unknown": (before-after) if not new_known else set()}
        for k, v in expected.items():
            check(result[k], sorted(FP[x] for x in v), "comparison unknown/observed")
        comparisons += 1
    return worlds, comparisons


def invalid_controls(impl=sut):
    base = fixture("semgrep-ce", "clean", impl=impl)
    other = fixture("codeql", "clean", impl=impl)
    invalid = [
        ("schema", lambda x: x.update(schema="v999")),
        ("mode", lambda x: x.update(mode="LIVE")),
        ("unknown root", lambda x: x.update(secret=CANARY)),
        ("repository", lambda x: x["header"].update(repository=CANARY)),
        ("head", lambda x: x["header"]["binding"].update(head="a"*40)),
        ("tree", lambda x: x["header"]["binding"].update(tree="b"*40)),
        ("catalog", lambda x: x["header"]["binding"].update(catalog_commit="a"*40)),
        ("previous pre-merge catalog", lambda x: x["header"]["binding"].update(
            catalog_commit="7b0c7d2b386935a16edeb84a059baa6c0fe55c7d")),
        ("manifest", lambda x: x["header"]["binding"].update(manifest_sha256="a"*64)),
        ("profile", lambda x: x["header"]["binding"].update(merge_profile_sha256="a"*64)),
        ("registry", lambda x: x["header"]["binding"].update(registry_sha256="a"*64)),
        ("previous synthetic registry pin", lambda x: x["header"]["binding"].update(registry_sha256="f"*64)),
        ("private", lambda x: x["header"]["binding"].update(visibility="PRIVATE")),
        ("scope", lambda x: x["header"].update(scope=CANARY)),
        ("inventory", lambda x: x["header"].update(inventory_sha256="a"*64)),
        ("policy", lambda x: x["header"].update(policy_sha256="a"*64)),
        ("version", lambda x: x["header"].update(scanner_version=CANARY)),
        ("tool", lambda x: x["header"].update(tool_sha256="a"*64)),
        ("rules", lambda x: x["header"].update(rules_sha256="a"*64)),
        ("run", lambda x: x["header"].update(run=999)),
        ("attempt bool", lambda x: x["header"].update(attempt=True)),
        ("format", lambda x: x["header"].update(format="SARIF")),
        ("unknown state", lambda x: x["measurement"].update(state="PASS")),
        ("future", lambda x: x["measurement"].update(end=1001)),
        ("future rules", lambda x: x["measurement"].update(rules_at=951)),
        ("negative", lambda x: x["measurement"].update(database_at=-1)),
        ("backwards", lambda x: x["measurement"].update(start=970)),
        ("bool time", lambda x: x["measurement"].update(database_at=True)),
        ("bool completeness", lambda x: x["measurement"].update(inventory_complete=1)),
        ("raw exception", lambda x: x["measurement"].update(exception_refs=[CANARY])),
        ("raw fields", lambda x: x["payload"].update(raw=CANARY)),
        ("bad findings", lambda x: x["payload"].update(results=[{}])),
    ]
    for name, change in invalid:
        item = fixture("semgrep-ce", "clean", mutation=change, impl=impl)
        result = report(impl, "new", (item[0], other[0]), (item, other))
        check(result["coverage"], "UNKNOWN", name)
        check(result["finding_status"], "UNKNOWN", name)
        check(CANARY in json.dumps(result), False, name)
    # Duplicate inside object, malformed UTF8, float etc. Re-pin independently
    # so every parser negative is reached, not rejected by digest before parsing.
    raws = (base[1].replace(b'"mode":', b'"mode":"SYNTHETIC_ONLY","mode":', 1),
            b'\xff', b'{"x":NaN}', b'{"x":1.0}', b'{"x":"\\ud800"}', b'[]',
            b'{"x":' + b'['*12 + b'0' + b']'*12 + b'}', b' '*16385)
    for raw in raws:
        item = impl.Slot("semgrep-ce", "JSON", 11, 1, hashlib.sha256(raw).hexdigest()), raw
        check(report(impl, "new", (item[0], other[0]), (item, other))["coverage"], "UNKNOWN", "parse")
    # Adapter-specific negatives and literal finding preservation.
    for change in (
        lambda x: x["payload"].update(version="2.2"),
        lambda x: x["payload"]["runs"][0]["tool"]["driver"].update(name="semgrep-ce"),
        lambda x: x["payload"]["runs"][0]["results"][0]["properties"].update(severity="CRITICAL"),
        lambda x: x["payload"]["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"].update(uri=CANARY),
        lambda x: x["payload"]["runs"][0]["results"][0].update(partialFingerprints={"raw": CANARY}),
    ):
        item = fixture("codeql", "shared", mutation=change, impl=impl)
        check(report(impl, "new", (base[0], item[0]), (base, item))["coverage"], "UNKNOWN", "SARIF")
    item = fixture("semgrep-ce", "shared", mutation=lambda x: x["measurement"].update(rules_at=899), impl=impl)
    actual = report(impl, "new", (item[0], other[0]), (item, other))
    check((actual["coverage"], actual["finding_status"]), ("UNKNOWN", "FINDINGS"), "stale rules")
    check(report(impl, "new", (base[0], other[0]), (base, other))["coverage"], "COMPLETE_SYNTHETIC", "positive")
    check(report(impl, "new", (base[0], other[0]), (base, other, (base[0], base[1]+b' ')))["coverage"],
          "UNKNOWN", "conflicting replay")
    # Real entry-point controls for repeated/conflicting results within one producer.
    def duplicate(x):
        row = x["payload"]["results"][0]
        x["payload"]["results"].extend([dict(row), {**row, "severity": "CRITICAL"},
                                         {**row, "path": "fixture-b.py"}])
    item = fixture("semgrep-ce", "shared", mutation=duplicate, impl=impl)
    actual = report(impl, "new", (item[0], other[0]), (item, other))
    group = {f["fingerprint"]: f for f in actual["findings"]}
    check(set(group), {FP["shared"], FP["distinct"]}, "one-producer multi-finding")
    check(sorted(p["severity"] for p in group[FP["shared"]]["provenance"]),
          ["CRITICAL", "HIGH"], "one-producer conflict")
    check(group[FP["shared"]]["severity_conflict"], True, "one-producer conflict")
    for state in ("ERROR", "TIMEOUT", "SKIPPED", "INCOMPLETE"):
        item = fixture("semgrep-ce", "shared", mutation=lambda x: x["measurement"].update(state=state), impl=impl)
        actual = report(impl, "new", (item[0], other[0]), (item, other))
        check((actual["coverage"], actual["finding_status"]), ("UNKNOWN", "FINDINGS"), state)
    item = fixture("semgrep-ce", "shared", mutation=lambda x: x["measurement"].update(
        exception_refs=["fixture-exception-unverified"]), impl=impl)
    check(report(impl, "new", (item[0], other[0]), (item, other))["finding_status"], "FINDINGS", "exception no waiver")
    for n in (32, 33):
        item = fixture("semgrep-ce", "shared", mutation=lambda x: x["payload"].update(
            results=x["payload"]["results"] * n), impl=impl)
        check(report(impl, "new", (item[0], other[0]), (item, other))["coverage"],
              "COMPLETE_SYNTHETIC" if n == 32 else "UNKNOWN", "result bound")
    check(report(impl, "new", (base[0], other[0]), (base, other)*32)["coverage"],
          "COMPLETE_SYNTHETIC", "replay bound")
    check(report(impl, "new", (base[0], other[0]), (base, other)*33)["coverage"],
          "UNKNOWN", "replay bound exceeded")
    # Pair-specific controls use matching independently pinned byte digests,
    # headers, and real adapter payloads, not malformed or stale inputs.
    for fmt in ("JSON", "SARIF"):
        allowed = fixture("semgrep-ce", "shared", format_override=fmt, impl=impl)
        qual = fixture("codeql", "shared", format_override="SARIF", impl=impl)
        result = report(impl, "new", (allowed[0], qual[0]), (allowed, qual))
        check((result["coverage"], result["finding_status"]),
              ("COMPLETE_SYNTHETIC", "FINDINGS"), "allowed scanner format pair")
        check(result["findings"][0]["fingerprint"], FP["shared"], "allowed pair dedup")
    denied = fixture("codeql", "shared", format_override="JSON", impl=impl)
    result = report(impl, "new", (base[0], denied[0]), (base, denied))
    check((result["coverage"], result["finding_status"], result["findings"]),
          ("UNKNOWN", "UNKNOWN", []), "unsupported scanner format pair")
    check(impl.normalize("new", denied[0], denied[1], registry=REGISTRY), None, "unsupported direct format pair")
    # The canonical registry must be the exact merged contract, not just a plausible pair map.
    check({s["id"]: s["outputs"] for s in REGISTRY_DOC["scanners"] if s["id"] in ("semgrep-ce", "codeql")},
          {"semgrep-ce": ["JSON", "SARIF"], "codeql": ["SARIF"]}, "canonical registry pairs")
    check(hashlib.sha256(REGISTRY).hexdigest(), "592660bc3b1395174f1e776d07a0f87727d131c23d35964bf34249824ce11c7f", "canonical registry digest")
    changed = json.loads(REGISTRY)
    next(s for s in changed["scanners"] if s["id"] == "codeql")["outputs"].append("JSON")
    bad_registry = (None, b"", REGISTRY + b" ", encode(changed))
    for artifact in bad_registry:
        result = impl.report("new", (base[0], other[0]), (base, other), registry=artifact)
        check((result["coverage"], result["finding_status"]), ("UNKNOWN", "UNKNOWN"), "unbound canonical registry")
        check(impl.normalize("new", base[0], base[1], registry=artifact), None, "unbound direct registry")
    legacy = fixture("semgrep-ce", "shared", impl=impl)
    legacy_obj = json.loads(legacy[1])
    legacy_obj["header"]["scanner"] = "semgrep"
    legacy_raw = encode(legacy_obj)
    legacy_slot = impl.Slot("semgrep", "JSON", 11, 1, hashlib.sha256(legacy_raw).hexdigest())
    check(report(impl, "new", (legacy_slot, other[0]), ((legacy_slot, legacy_raw), other))["coverage"],
          "UNKNOWN", "legacy alias refused")
    return len(invalid)+len(raws)+5+3+10+4+11


def mutants():
    source = Path(sut.__file__).read_text(encoding="utf-8")
    changes = (
        ("artifact", "if digest(raw) != slot.artifact_sha256:", "if False:"),
        ("binding", "if canonical(obj[\"header\"]) != canonical(header(revision, slot)):", "if False:"),
        ("freshness", "and fresh\n", "\n"),
        ("completeness", "complete = not unknown and len(accepted) == len(expected) and all(", "complete = all("),
        ("dedup", 'digest(canonical([SCOPE, identity]))', 'digest(canonical([SCOPE, scanner, identity]))'),
        ("provenance", 'if proof not in group["provenance"]:', 'if not group["provenance"]:'),
        ("conflict", 'len({p["severity"] for p in group["provenance"]}) > 1', 'False'),
        ("unknown comparison", 'if old_complete else []', 'if True else []'),
        ("message", 'return tuple(out)\n\n\ndef normalize', 'out.append((CANARY, "x", "x", "x", 7, "HIGH", None))\n    return tuple(out)\n\n\ndef normalize'),
    )
    # Last mutant would reference undefined input; replace with a direct emitted
    # fixture message instead. The negative must be observed as wrong behavior.
    changes = changes[:-1] + (("registry trust", "and digest(registry) == REGISTRY_SHA256", "and True"),
                               ("format pair", "and slot.fmt in SCANNER_FORMATS[slot.scanner]", "and True"),
                               ("message leak", 'return tuple(out)\n\n\ndef normalize',
                                'out.append((rows[0]["message"]["text"], "x", "x", "x", 7, "HIGH", None)) if rows else None\n    return tuple(out)\n\n\ndef normalize'),)
    killed = []
    for i, (name, old, new) in enumerate(changes):
        if source.count(old) != 1:
            raise AssertionError("mutation anchor " + name)
        module = types.ModuleType("fixture_mutant_" + str(i))
        sys.modules[module.__name__] = module
        exec(compile(source.replace(old, new, 1), "<synthetic mutant>", "exec"), module.__dict__)
        try:
            exercise(module)
            invalid_controls(module)
        except AssertionError as exc:
            expected_reasons = {"artifact": "coverage", "binding": "repository",
                                "freshness": "coverage", "completeness": "coverage",
                                "dedup": "dedup/provenance", "provenance": "dedup/provenance",
                                "conflict": "conflict", "unknown comparison": "comparison unknown/observed",
                                "message leak": "privacy projection", "format pair": "unsupported scanner format pair", "registry trust": "unbound canonical registry"}
            # Explicit counterexample reason, not an unrelated assertion or crash.
            check(str(exc), expected_reasons[name], "mutation " + name + ": " + str(exc))
            killed.append(name)
        else:
            raise AssertionError("surviving mutation " + name)
        finally:
            sys.modules.pop(module.__name__, None)
    return killed


if __name__ == "__main__":
    worlds, comparisons = exercise()
    controls = invalid_controls()
    killed = mutants()
    print(f"receipt_worlds={worlds} comparison_worlds={comparisons} literal_controls={controls} "
          f"FP=0 FN=0 wrong_dedup=0 leaks=0 mutations={len(killed)}/{len(killed)}")
    print("SYNTHETIC_ONLY; ACTUAL_VERIFICATION=NOT_RUN; AUTHORITY=false")
