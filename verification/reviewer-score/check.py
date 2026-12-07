"""Bounded independent check against the actual offline scoring entry point."""

from __future__ import annotations

import importlib
import itertools
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
score_module = importlib.import_module("score_deepseek_review_pilot")
SHA = "a" * 40


def case(index, kind):
    finding = {"key": "case-finding", "path": "code.py", "evidence": "Synthetic adjudication"}
    if kind in {"new", "outside", "two-new"}:
        finding["verdict"] = "new"
    elif kind == "false":
        finding["verdict"] = "material-false-positive"
    if kind == "outside":
        finding["path"] = "lockfile.json"
    findings = [finding] if "verdict" in finding else []
    if kind == "two-new":
        findings.append({**finding, "key": "different-root-cause"})
    return {
        "repo": "altsun/agent-ops", "pr": index + 1, "head_sha": SHA,
        "codex": {"status": "complete", "head_sha": SHA, "paths": ["code.py", "lockfile.json"]},
        "coderabbit": {"status": "complete", "head_sha": SHA, "paths": ["code.py"]},
        "deepseek": {
            "status": "failed" if kind == "missing" else "complete",
            "head_sha": SHA,
            "findings": None if kind == "missing" else findings,
        },
    }


def verify(candidate):
    alphabet = ("clean", "new", "two-new", "outside", "false", "missing")
    count = 0
    for states in itertools.product(alphabet, repeat=5):
        scored = 5 - states.count("missing")
        distinct = states.count("new") + states.count("two-new")
        false = states.count("false")
        if scored < 5:
            expected = "inconclusive"
        elif distinct >= 2 and false <= 2:
            expected = "keep-manual"
        else:
            expected = "keep-two"
        result = candidate({
            "version": 1,
            "cases": [case(i, state) for i, state in enumerate(states)],
        })
        actual = (
            result["scored_prs"], result["incremental_prs"], result["incremental_findings"],
            result["material_false_positives"], result["new_outside_baseline_coverage"],
            result["recommendation"],
        )
        expectation = (
            scored, distinct, distinct + states.count("two-new"), false,
            states.count("outside"), expected,
        )
        if actual != expectation:
            raise AssertionError(f"{states}: expected {expectation}, got {actual}")
        count += 1
    return count


def negative_controls(score):
    def altered(ledger, knob):
        for row in ledger["cases"]:
            ds = row["deepseek"]
            if knob == "failed-is-clean" and ds["status"] == "failed":
                ds.update(status="complete", findings=[])
            if knob == "no-common-scope":
                row["coderabbit"]["paths"].append("lockfile.json")
        result = score(ledger)
        if knob == "count-findings-instead-of-prs":
            result["incremental_prs"] = result["incremental_findings"]
        if knob == "ignore-false-positive-cap":
            if result["scored_prs"] == 5 and result["incremental_prs"] >= 2:
                result["recommendation"] = "keep-manual"
        return result

    for knob in ("failed-is-clean", "no-common-scope",
                 "count-findings-instead-of-prs", "ignore-false-positive-cap"):
        try:
            verify(lambda ledger: altered(ledger, knob))
        except AssertionError:
            continue
        raise SystemExit("Negative control survived: " + knob)


if __name__ == "__main__":
    cases = verify(score_module.score)
    negative_controls(score_module.score)
    print(f"PASS: {cases} five-PR cohorts; 4 negative controls rejected")
