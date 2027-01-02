"""Synthetic evidence only. Run with python -ISB verify.py. No external services."""

import hashlib
import json
import runpy
import sys
import tempfile
from dataclasses import replace
from datetime import timedelta
from itertools import product
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import matrix as m  # noqa: E402

LABELS = "4996a233a8e54b9bf6b7c42d8138f90a857ef142e9f55938f60e1e98ad39e892"
CLOCK = "5400c1c9730428a943fd25151c303dd271e2395a909b32bb7656d34a0095af66"
P, Q = "1" * 64, "2" * 64
TIMES = (1209616, 1209617)
GRACE, ELIGIBLE = "WAIT_GRACE", "HANDOFF_ELIGIBLE"
TARGET = m.Build(
    "a" * 40,
    "b" * 40,
    "clock-v1",
    "caller-v1",
    "lab-v1",
    (604817, *TIMES),
    (GRACE, ELIGIBLE),
)
S = ("S", "agent-v1", "harness-v1", "adapter-v1")
LOAD = m.Runtime("r", "observer", TARGET, S, 30, 40, P, P)
STALE = replace(LOAD, valid_until=39)
OTHER = replace(LOAD, ref="q", loaded=Q, enforced=Q)
REVIEW = m.Review(
    TARGET,
    (S, P),
    "review-record",
    39,
    "reader",
    "designated-model",
    True,
    frozenset(("patch", "callers", "evidence")),
    "APPROVE",
)
H0 = replace(TARGET, head="c" * 40)
B0 = replace(TARGET, base="d" * 40)
OLD = replace(REVIEW, build=H0)
# A separate inventory from the cumulative policy, used to test omissions.
ROSTER = (
    "syntax consistency lint",
    "unit integration positive negative boundaries regression",
    "bounded-proof witnesses oracle early late entry security performance end-to-end",
    "faults stress recovery failure-modes representative",
)


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def pinned(path, digest):
    source = path.read_text(encoding="utf-8")
    require(hashlib.sha256(source.encode()).hexdigest() == digest, path.name)
    return source


def observe(path):
    clock = runpy.run_path(str(path))
    case = clock["fixture"](
        adoption=0,
        head_observed=0,
        notice=0,
        reminder="posted",
        reminder_head="a" * 40,
        reminder_time=604817,
        reminder_link="synthetic",
    )
    return tuple(clock["decide"](dict(case, now=t)) for t in TIMES)


def clock_controls():
    path = HERE.parent / "contributor-hold-handoff" / "check.py"
    source = pinned(path, CLOCK)
    # Exactly two instants, exhaustive on C. Elapsed duration instead of adding
    # a week to an anchor. Neither the checker nor the validator supplies the labels.
    elapsed = [timedelta(seconds=t - 604817) for t in TIMES]
    expected = tuple(GRACE if d < timedelta(days=7) else ELIGIBLE for d in elapsed)
    original = observe(path)
    require(expected == (GRACE, ELIGIBLE) and original == expected, "clock witnesses")
    old = "if now < grace_anchor + week:"
    require(source.count(old) == 1, "ambiguous clock mutation")
    with tempfile.TemporaryDirectory() as tmp:
        for name, sign, wrong in (
            ("early", "-", (ELIGIBLE, ELIGIBLE)),
            ("late", "+", (GRACE, GRACE)),
        ):
            changed = source.replace(old, f"if now < grace_anchor + week {sign} 1:")
            copy = Path(tmp, name + ".py")
            copy.write_text(changed, encoding="utf-8")
            seen = observe(copy)
            require(seen == wrong, f"{name} survived or failed for an unrelated reason")
            (witness,) = (t for t, x, y in zip(TIMES, seen, expected, strict=True) if x != y)
            print(name, "rejected at", witness)
    print("elapsed seconds", [int(d.total_seconds()) for d in elapsed], expected)
    return m.Run(TARGET, 20, "original-runner", original)


def controls(level=3):
    for line in ROSTER[:level]:
        for name in line.split():
            want = "REJECTED" if name in ("early", "late") else "PASS"
            yield m.Control("ok-" + name, "control-runner", TARGET, name, 25, want, want, "met")


def fail(name):
    return m.Control(
        "f-" + name,
        "control-runner",
        TARGET,
        name,
        26,
        "REJECTED",
        "SURVIVED",
        "one-second defect missed",
    )


def without(items, name):
    return tuple(item for item in items if item.name != name)


def examples(run):
    good = m.Evidence((run,), (LOAD,), REVIEW, tuple(controls()), 2)
    return {
        "complete": good,
        "expired": replace(good, runtime=(STALE,)),
        "current-q": replace(good, runtime=(OTHER,)),
        "lock-only": replace(good, runtime=()),
        "survivor": replace(good, controls=without(good.controls, "early") + (fail("early"),)),
        "early": replace(good, runs=(replace(run, results=(ELIGIBLE, ELIGIBLE)),)),
        "not-run": replace(good, runs=()),
        "old-review": replace(good, review=OLD),
    }


def labeled(cases):
    expected = json.loads(pinned(HERE / "labels.json", LABELS))
    require(len(expected) == len(cases) == len({row[0] for row in expected}) == 8, "cardinality")
    hits = fp = fn = 0
    mismatches = []
    for key, behavior, policy, decision, why in expected:
        r = m.evaluate(cases[key])
        actual = [r.behavior, r.policy, r.decision, list(r.reasons)]
        hits += decision == "PASS"
        fp += decision == "HOLD" and r.decision == "PASS"
        fn += decision == "PASS" and r.decision == "HOLD"
        print(key, *actual)
        if actual != [behavior, policy, decision, why]:
            mismatches.append(key)
    print(f"FP {fp}/{8 - hits} FN {fn}/{hits}")
    require(hits == 1 and fp == fn == 0 and not mismatches, ("fixture mismatch", mismatches))


def expect(case, *reasons):
    result = m.evaluate(case)
    require(result.reasons == tuple(sorted(reasons)), (result.reasons, reasons))
    require(result.decision == ("HOLD" if reasons else "PASS"), result.decision)
    require(result.history == case.controls, "lost history")
    return result


def ladder(good):
    missing = set()
    for level in range(1, 5):
        receipts = tuple(controls(level))
        require(not m.control_gaps(level, receipts), ("unreachable", level))
        for target in receipts:
            gaps = m.control_gaps(level, without(receipts, target.name))
            require(gaps == {"missing:" + target.name}, (target.name, level))
            missing.add((target.name, level))
    for name, level in missing:
        for higher in range(level + 1, 5):
            require((name, higher) in missing, ("lost requirement", name, higher))
    require(len(missing) == 53, "unexpected inventory")
    for low in (1, 2, 3):
        expect(
            replace(good, edit_level=low, controls=without(good.controls, "oracle")),
            "missing:oracle",
        )
    expect(replace(good, edit_level=4, controls=tuple(controls(4))))
    expect(replace(good, edit_level=4), *("missing:" + name for name in ROSTER[3].split()))
    expect(replace(good, edit_level=True), "risk:unknown")
    print("L1-L4 positives 4, unique omissions", len(missing))


def bindings(cases):
    good = cases["complete"]
    (run,) = good.runs
    for old in (
        H0,
        B0,
        replace(TARGET, checker="other"),
        replace(TARGET, caller="other"),
        replace(TARGET, environment="other"),
        replace(TARGET, inputs=(0, *TIMES)),
        replace(TARGET, expected=(GRACE, GRACE)),
    ):
        r = expect(replace(good, runs=(replace(run, build=old),)), "behavior:binding")
        require(r.behavior == "UNVERIFIABLE", "cross-build run")
        expect(replace(good, runtime=(replace(LOAD, build=old),)), "policy:binding")
        expect(replace(good, review=replace(REVIEW, build=old)), "review:revision")
        bad = replace(good.controls[0], build=old)
        expect(
            replace(good, controls=(bad, *good.controls[1:])), "invalid:ok-syntax", "missing:syntax"
        )
    for variation, cause in [
        (dict(actor="author"), "independence"),
        (dict(actor="editor"), "independence"),
        (dict(independent=False), "independence"),
        (dict(model=None), "designation"),
        (dict(model="substitute"), "designation"),
        (dict(source="self"), "record"),
        (dict(claim=(S, Q)), "revision"),
        (dict(recorded_verdict="BLOCK"), "verdict"),
        (dict(inspected=frozenset(("patch", "evidence"))), "scope"),
    ]:
        expect(replace(good, review=replace(REVIEW, **variation)), "review:" + cause)
    for mutation, cause in [
        (dict(session=("T", *S[1:])), "binding"),
        (dict(session=(*S[:-1], "adapter-v2")), "binding"),
        (dict(source="lock"), "binding"),
        (dict(valid_until=None), "freshness"),
        (dict(at=41, valid_until=45), "freshness"),
        (dict(at=True), "freshness"),
        (dict(loaded=None), "incomplete"),
        (dict(enforced=None), "incomplete"),
        (dict(enforced=Q), "conflict"),
        (dict(loaded=Q), "conflict"),
    ]:
        result = expect(replace(good, runtime=(replace(LOAD, **mutation),)), "policy:" + cause)
        require(
            result.policy == ("CONTRADICTORY" if cause == "conflict" else "UNVERIFIABLE"), mutation
        )
    expect(replace(good, runtime=(LOAD, LOAD)), "policy:replay")
    expect(replace(good, runtime=(LOAD, STALE)), "policy:replay", "policy:stale")
    expect(
        replace(good, controls=(*good.controls, good.controls[0])),
        "reference:ok-syntax",
        "missing:syntax",
    )
    for change in (dict(expected="other"), dict(at=41), dict(source="self"), dict(reason="")):
        invalid = replace(good.controls[0], **change)
        expect(
            replace(good, controls=(invalid, *good.controls[1:])),
            "invalid:ok-syntax",
            "missing:syntax",
        )
    expect(replace(good, runs=(replace(run, results=(None, ELIGIBLE)),)), "behavior:incomplete")
    expect(replace(good, runs=(replace(run, source="mutant"),)), "behavior:binding")
    expect(replace(good, review=None), "review:missing")
    partial = replace(run, results=(None, ELIGIBLE))
    gap = expect(replace(good, runs=(partial, run)), "behavior:incomplete")
    require(gap.behavior == "UNVERIFIABLE", gap)
    expect(replace(good, runs=(replace(run, results=(GRACE, GRACE)),)), "timing:1209617")
    for reverse in (False, True):
        conflict = replace(
            good,
            runtime=(LOAD, OTHER)[:: -1 if reverse else 1],
            runs=(run, *cases["early"].runs)[:: -1 if reverse else 1],
        )
        result = expect(conflict, "behavior:dispute", "timing:1209616", "policy:conflict")
        require(
            (result.behavior, result.policy) == ("COUNTEREXAMPLE", "CONTRADICTORY"),
            "lost independent conflict",
        )
    print("binding, reviewer, replay, freshness and simultaneous conflict checks passed")


def histories(good):
    early, late = fail("early"), fail("late")
    history = (*good.controls, early, late)
    restore = replace(
        early,
        ref="fix-early",
        actual="REJECTED",
        at=30,
        reason="specific rerun",
        resolves=early.ref,
    )
    final = replace(restore, ref="fix-late", name="late", resolves=late.ref)
    for step in (1, -1):

        def stage(*extras, runtime=LOAD, direction=step):
            return replace(good, runtime=(runtime,), controls=(*history, *extras)[::direction])

        expect(stage(runtime=STALE), "failed:f-early", "failed:f-late", "policy:stale")
        expect(stage(), "failed:f-early", "failed:f-late")
        expect(stage(replace(restore, resolves=None)), "failed:f-early", "failed:f-late")
        for invalid in (replace(restore, resolves=late.ref), replace(restore, at=26)):
            expect(stage(invalid), "failed:f-early", "failed:f-late", "resolution:fix-early")
        expect(stage(restore), "failed:f-late")
        expect(stage(final), "failed:f-early")
        expect(stage(restore, final))
    print("two independent failures, either repair, both repairs and both orders passed")


def finite_product(cases):
    # The only allowed point in this product is the Cartesian origin.
    good = cases["complete"]
    axes = [
        [good.runs, cases["early"].runs, ()],
        [good.runtime, (STALE,), (OTHER,), ()],
        [REVIEW, OLD, None, replace(REVIEW, actor="author")],
        [
            good.controls,
            without(good.controls, "witnesses"),
            cases["survivor"].controls,
            (*good.controls, fail("late")),
        ],
    ]
    witnesses = []
    n = 0
    for point in product(*(range(len(a)) for a in axes)):
        fields = (a[i] for a, i in zip(axes, point, strict=True))
        decision = m.evaluate(m.Evidence(*fields, 2)).decision
        require(decision in ("PASS", "HOLD"), point)
        if decision == "PASS":
            witnesses.append(point)
        n += 1
    require(n == 192 and witnesses == [(0, 0, 0, 0)], witnesses)
    print(n, "bounded states, 1 PASS, 191 HOLD")


if __name__ == "__main__":
    fixtures = examples(clock_controls())
    labeled(fixtures)
    ladder(fixtures["complete"])
    bindings(fixtures)
    histories(fixtures["complete"])
    finite_product(fixtures)
