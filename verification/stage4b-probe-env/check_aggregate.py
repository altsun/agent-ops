"""Finite actual parser admission for canonical JUnit counters (synthetic only)."""
import argparse
import ast
import collections
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import stat
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "scripts/stage4b_load_probe.py"
PARENT_SHA = "ce1e4a63641587f022596713d6491d84bafbd2e4b8cb26052ebad57f8c5aadf8"
CANDIDATE_SHA = "236e2b3a079bc94e6ac661cfec5be89afb4d9ad4dfbf50ece7a9ef028b9c5fcf"
STATUSES = ("passed", "failure", "error", "skipped")
KEYS = ("tests", "failures", "errors", "skipped")
NAMES = ("test_stage4b_probe", "test_postgresql_revoke_over_legacy_cap")


def need(condition, reason):
    if not condition:
        raise AssertionError(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def definitions(raw):
    t = ast.parse(raw)
    defs = {n.name: n for n in t.body if isinstance(n, (ast.ClassDef, ast.FunctionDef))}
    return t, defs


def isolated(raw, candidate):
    t, defs = definitions(raw)
    names = {"read_junit_cases", "verification_passed", "_JUnitTreeBuilder"}
    if candidate:
        names.add("_check_junit_counts")
    selected = [defs[n] for n in names]
    selected.sort(key=lambda n: n.lineno)
    caps = [n for n in t.body if isinstance(n, ast.Assign)
            and any(isinstance(x, ast.Name) and x.id == "JUNIT_MAX_BYTES" for x in n.targets)]
    need(len(caps) == 1 and len(selected) == len(names), "parser definition inventory")
    env = {"os": os, "stat": stat, "math": math, "ET": ET}
    exec(compile(ast.Module(body=caps + selected, type_ignores=[]), "isolated JUnit", "exec"), env)
    return env["read_junit_cases"], env["verification_passed"]


def truth(states):
    # Independent histogram: the labels are chosen before XML is created.
    c = collections.Counter(states)
    return (len(states), c["failure"], c["error"], c["skipped"])


def attrs(counts):
    return dict(zip(KEYS, map(str, counts)))


def make(suites, wrapper):
    root = ET.Element("testsuites", wrapper or {})
    for names, states, counters in suites:
        elem = ET.SubElement(root, "testsuite", counters)
        for name, status in zip(names, states):
            case = ET.SubElement(elem, "testcase", name=name, time="0.1")
            if status != "passed":
                ET.SubElement(case, status)
    return root


def observe(parse, gate, path, root, names, states, wanted):
    path.write_bytes(ET.tostring(root, encoding="utf-8"))
    try:
        result = parse(path, names)
    except ValueError as exc:
        need(not wanted and str(exc) == "junit_aggregate", "unexpected rejection")
        return 0, 0
    need(wanted, "inconsistent counter admission")
    need([(x["name"], x["result"]) for x in result] == list(zip(names, states)), "case state")
    checks = 0
    for exit_code, complete in itertools.product((0, 1), (False, True)):
        expect = exit_code == 0 and complete and set(states) == {"passed"}
        need(gate(exit_code, result, len(names), complete) == expect, "independent final gate")
        checks += 1
    return 1, checks


def exercise(parse, gate, path):
    cases = admitted = gates = 0
    for size in (1, 2):
        names = NAMES[:size]
        for states in itertools.product(STATUSES, repeat=size):
            correct = truth(states)
            for counters in itertools.product(range(3), repeat=4):
                counts = attrs(counters)
                wrong = dict(attrs(correct), tests=str(size + 1))
                for wrapper in (None, attrs(correct), wrong):
                    root = make([(names, states, counts)], wrapper)
                    want = counters == correct and wrapper != wrong
                    inc, gates_here = observe(parse, gate, path, root, names, states, want)
                    cases += 1
                    admitted += inc
                    gates += gates_here
                # Standalone suite is supported too.
                root = make([(names, states, counts)], None)[0]
                inc, gates_here = observe(parse, gate, path, root, names, states, counters == correct)
                cases += 1
                admitted += inc
                gates += gates_here
            if size == 2:
                # Distinct suites: independently vary either suite's counters.
                for index in (0, 1):
                    for counters in itertools.product(range(3), repeat=4):
                        splits = [(names[i:i+1], states[i:i+1], attrs(counters if i == index else truth(states[i:i+1]))) for i in (0, 1)]
                        root = make(splits, attrs(correct))
                        inc, gates_here = observe(parse, gate, path, root, names, states,
                                                  counters == truth(states[index:index+1]))
                        cases += 1
                        admitted += inc
                        gates += gates_here
    # 20 status worlds * 81 declared vectors * 4 document types;
    # plus 16 two-case worlds * 2 independent suite locations * 81.
    need((cases, admitted, gates) == (9072, 92, 368), "non-vacuity / model denominator")
    return cases, admitted, gates


def controls(parse, path):
    name, state = NAMES[:1], ("passed",)
    good = attrs(truth(state))
    fixtures = []
    for field in KEYS:
        x = dict(good); del x[field]
        fixtures.append((make([(name, state, x)], None), "junit_aggregate"))
        x = dict(good); x[field] = "00"
        fixtures.append((make([(name, state, x)], None), "junit_aggregate"))
    fixtures.append((make([(name, state, good)], {"tests": "1"}), "junit_aggregate"))
    fixtures.append((make([(name, state, {})], None), "junit_aggregate"))
    misplaced = make([(name, state, good)], None)
    ET.SubElement(misplaced[0], "failure")
    fixtures.append((misplaced, "junit_case_state"))
    for root, reason in fixtures:
        path.write_bytes(ET.tostring(root, encoding="utf-8"))
        try:
            parse(path, name)
        except ValueError as exc:
            need(str(exc) == reason, "control wrong refusal")
        else:
            raise AssertionError("negative control admitted")
    return len(fixtures)


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--baseline", type=Path, required=True)
    args = cli.parse_args()
    old, new = args.baseline.read_bytes(), SOURCE.read_bytes()
    need(digest(old) == PARENT_SHA and digest(new) == CANDIDATE_SHA, "source identity")
    _, a = definitions(old)
    _, b = definitions(new)
    need(set(b) - set(a) == {"_check_junit_counts"} and set(a) <= set(b), "definition delta")
    for name in a:
        if name != "read_junit_cases":
            need(ast.dump(a[name]) == ast.dump(b[name]), "unexpected function/class change")
    prior = a["read_junit_cases"].body
    after = b["read_junit_cases"].body
    need([ast.dump(n) for n in prior[:-1]] == [ast.dump(n) for n in after[:len(prior)-1]],
         "existing XML/file/identity/state checks changed")
    parse, gate = isolated(new, True)
    prev, prevgate = isolated(old, False)
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "synthetic.xml"
        state = ("passed",); names = NAMES[:1]
        for counters in ({}, dict(attrs(truth(state)), failures="1")):
            root = make([(names, state, counters)], None)
            p.write_bytes(ET.tostring(root, encoding="utf-8"))
            need(prevgate(0, prev(p, names), 1, True), "baseline discrepancy not reproduced")
        cases, admitted, final = exercise(parse, gate, p)
        negative = controls(parse, p)
        text = new.decode("utf-8")
        mutations = [
            ("if any(element.get(key) != str(value) for key, value in counters.items()):", "if False:"),
            ("_check_junit_counts(suite, result[offset:offset + size], required=True)", "_check_junit_counts(suite, result[offset:offset + size], required=False)"),
            ("_check_junit_counts(root, result, required=False)", "pass"),
            ("if sum(1 for _ in root.iter(status)) != sum(case['result'] == status for case in result):", "if False:"),
        ]
        killed = 0
        for old_piece, new_piece in mutations:
            need(text.count(old_piece) == 1, "mutation anchor")
            bad, badgate = isolated(text.replace(old_piece, new_piece).encode(), True)
            try:
                controls(bad, p)
            except AssertionError:
                killed += 1
            else:
                try:
                    exercise(bad, badgate, p)
                except AssertionError:
                    killed += 1
                else:
                    raise AssertionError("mutation survived")
        need(killed == len(mutations), "all mutations")
    print(json.dumps({"baseline_discrepancies": 2, "worlds": cases, "admitted": admitted,
                      "refused": cases-admitted, "final_gate_worlds": final,
                      "negative_controls": negative, "mutants": killed,
                      "parent_sha256": PARENT_SHA, "candidate_sha256": CANDIDATE_SHA}, sort_keys=True))


if __name__ == "__main__":
    main()
