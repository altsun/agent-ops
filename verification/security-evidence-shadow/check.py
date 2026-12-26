#!/usr/bin/env python3
"""Synthetic-only shadow assessment. Never authorizes a merge or changes a gate."""
from dataclasses import dataclass, replace
from enum import Enum
from itertools import product
import re

SCOPE = ("npm", "pypi", "source", "image", "secrets", "infrastructure")
HEAD = "a" * 40
OTHER = "b" * 40
HEX = re.compile(r"[0-9a-f]{64}")

class State(Enum):
    MISSING = "missing"
    INCOMPLETE = "incomplete"
    NO_MATCH = "no_match"
    FINDING = "finding"

@dataclass(frozen=True)
class Receipt:
    scope: str
    revision: str
    state: State
    evidence_id: str
    complete: bool
    fresh: bool
    independently_bound: bool

def eligible(r, head):
    return (
        isinstance(r.scope, str) and r.scope in SCOPE
        and r.revision == head
        and isinstance(r.state, State)
        and r.state in (State.NO_MATCH, State.FINDING)
        and isinstance(r.evidence_id, str) and HEX.fullmatch(r.evidence_id) is not None
        and r.complete is True and r.fresh is True and r.independently_bound is True
    )

def assess(head, required, receipts):
    # Deliberately no externally supplied policy, live receipts, network, or merge API.
    if not isinstance(head, str) or not re.fullmatch(r"[0-9a-f]{40}", head):
        return "INSUFFICIENT_EVIDENCE", False
    groups = {s: [] for s in SCOPE}
    complete = required == SCOPE
    has_finding = False
    identifiers = []
    for r in receipts:
        if not isinstance(r, Receipt) or not eligible(r, head):
            complete = False
            continue
        groups[r.scope].append(r)
        identifiers.append(r.evidence_id)
        has_finding |= r.state == State.FINDING
    if any(len(g) != 1 for g in groups.values()):
        complete = False
    if len(set(identifiers)) != len(identifiers):
        complete = False
    if not complete:
        return "INSUFFICIENT_EVIDENCE", has_finding
    return "COMPLETE_SYNTHETIC_SCOPE_ONLY", has_finding

def fixture(scope, state, i):
    return Receipt(scope, HEAD, state, f"{i+1:064x}",
                   state in (State.NO_MATCH, State.FINDING), True, True)

def expect_equal(actual, expected, what):
    if actual != expected:
        raise RuntimeError(f"{what}: {actual} != {expected}")

def main():
    # Independent counting oracle: complete partitions are binary choices of
    # match/no-match for every scope. Of 2^6 such combinations, exactly one
    # contains no findings. Every other 4^6 - 2^6 world lacks a complete scope.
    totals = {}
    for states in product(State, repeat=len(SCOPE)):
        receipts = tuple(fixture(s, v, i) for i, (s, v) in enumerate(zip(SCOPE, states))
                         if v != State.MISSING)
        actual = assess(HEAD, SCOPE, receipts)
        # Oracle by number of required slots supported, then counting findings.
        supported = sum(v in (State.NO_MATCH, State.FINDING) for v in states)
        expected = ("INSUFFICIENT_EVIDENCE" if supported < len(SCOPE) else
                    "COMPLETE_SYNTHETIC_SCOPE_ONLY", bool(states.count(State.FINDING)))
        expect_equal(actual, expected, states)
        totals[actual] = totals.get(actual, 0) + 1
    expect_equal(totals, {("INSUFFICIENT_EVIDENCE", False): 728, ("INSUFFICIENT_EVIDENCE", True): 3304,
                         ("COMPLETE_SYNTHETIC_SCOPE_ONLY", False): 1,
                         ("COMPLETE_SYNTHETIC_SCOPE_ONLY", True): 63}, "partition cardinalities")
    good = tuple(fixture(s, State.NO_MATCH, i) for i, s in enumerate(SCOPE))
    expect_equal(assess(HEAD, SCOPE, good), ("COMPLETE_SYNTHETIC_SCOPE_ONLY", False), "non-vacuity")
    # Counterexamples to weakening the individual proof obligations.
    controls = {
        "missing_scope": good[:-1],
        "wrong_revision": (replace(good[0], revision=OTHER), *good[1:]),
        "stale": (replace(good[0], fresh=False), *good[1:]),
        "unbound": (replace(good[0], independently_bound=False), *good[1:]),
        "incomplete": (replace(good[0], complete=False), *good[1:]),
        "no_match_unverified": (replace(good[0], state=State.INCOMPLETE), *good[1:]),
        "duplicate_scope": (*good, replace(good[0], evidence_id="f"*64)),
        "duplicate_evidence_id": (replace(good[0], evidence_id=good[1].evidence_id), *good[1:]),
        "missing_digest": (replace(good[0], evidence_id=""), *good[1:]),
        "unknown_scope": (replace(good[0], scope="unknown"), *good[1:]),
    }
    for name, value in controls.items():
        expect_equal(assess(HEAD, SCOPE, value), ("INSUFFICIENT_EVIDENCE", False), name)
    expect_equal(assess(HEAD, SCOPE[:-1], good[:-1]), ("INSUFFICIENT_EVIDENCE", False), "scope downgrade")
    expect_equal(assess(HEAD, SCOPE, (replace(good[0], state=State.FINDING), *good[1:])),
                 ("COMPLETE_SYNTHETIC_SCOPE_ONLY", True), "finding witness")
    expect_equal(assess(HEAD, SCOPE, (replace(good[0], state=State.FINDING), *good[1:-1])),
                 ("INSUFFICIENT_EVIDENCE", True), "finding despite missing scope")
    print("4096 synthetic worlds:", totals)
    print(f"{len(controls)+1} negative controls, 3 non-vacuity witnesses")
    print("NO LIVE EVIDENCE VERIFIED; NO MERGE OR POLICY MUTATION AUTHORITY")

if __name__ == "__main__":
    main()
