"""Bounded model check of shared-rule selection, not the resolver or prose semantics.

Run from the repository root: python verification/shared-rule/check.py
The ordered-selection model mirrors the rule-selection loop in catalog.resolve;
the independent oracle is a Boolean membership recurrence.
"""

from itertools import product
from pathlib import Path

import yaml

RULE = "core/verification"
ROOT = Path(__file__).resolve().parents[2]


def model(layers, *, mutant=None):
    selected = []
    for layer in layers:
        actions = ("exclude", "include") if mutant == "reverse" else ("include", "exclude")
        for action in actions:
            for value in layer.get(action, []):
                if action == "include" and (value not in selected or mutant == "duplicate"):
                    selected.append(value)
                elif action == "exclude" and value in selected and mutant != "ignore-exclude":
                    selected.remove(value)
    return selected


def oracle(layers):
    present = False
    for layer in layers:
        present = (present or RULE in layer.get("include", [])) and RULE not in layer.get(
            "exclude", []
        )
    return int(present)


def bounded_cases():
    states = [
        {"include": [RULE] * include, "exclude": [RULE] * exclude}
        for include, exclude in product(range(2), repeat=2)
    ]
    return list(product(states, repeat=3))


def mismatches(cases, mutant=None):
    return sum(model(layers, mutant=mutant).count(RULE) != oracle(layers) for layers in cases)


def main():
    cases = bounded_cases()
    assert len(cases) == 64
    assert mismatches(cases) == 0
    print(f"PASS: {len(cases)} exhaustive three-layer membership cases")
    for mutant in ("reverse", "duplicate", "ignore-exclude"):
        failures = mismatches(cases, mutant)
        assert failures > 0, f"surviving mutation: {mutant}"
        print(f"PASS negative control: {mutant} rejected ({failures} counterexamples)")
    defaults = yaml.safe_load((ROOT / "config/defaults.yaml").read_text(encoding="utf-8"))["rules"]
    assert defaults.get("include", []).count(RULE) == 1
    assert (ROOT / "catalog/rules/core/verification.md").is_file()
    profiles = sorted((ROOT / "catalog/profiles").glob("*.yaml"))
    assert profiles
    for path in profiles:
        profile = yaml.safe_load(path.read_text(encoding="utf-8")).get("rules", {})
        for manifest, expected in (
            ({}, 1),
            ({"include": [RULE]}, 1),
            ({"exclude": [RULE]}, 0),
            ({"include": [RULE], "exclude": [RULE]}, 0),
        ):
            layers = (defaults, profile, manifest)
            assert model(layers).count(RULE) == oracle(layers) == expected, path
    print(f"PASS: {len(profiles) * 4} model cases for current catalog profiles")
    missing = {"include": [r for r in defaults["include"] if r != RULE]}
    assert model((missing, {}, {})).count(RULE) != 1
    print("PASS negative control: missing default registration detected")
    print("LIMIT: model and catalog data only; real resolver pytest and agent compliance not proven")


if __name__ == "__main__":
    main()
