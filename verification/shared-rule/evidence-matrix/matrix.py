"""One closed synthetic example for #238. Pure functions, no action or merge interface."""

from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Build:
    head: str
    base: str
    checker: str
    caller: str
    environment: str
    inputs: tuple[int, int, int]
    expected: tuple[str, str]


# The target is fixed independently of the receipts. All identifiers are fictional.
TARGET = Build(
    "a" * 40,
    "b" * 40,
    "clock-v1",
    "caller-v1",
    "lab-v1",
    (604817, 1209616, 1209617),
    ("WAIT_GRACE", "HANDOFF_ELIGIBLE"),
)
P = "1" * 64  # Opaque stand-in for the #214 canonical fingerprint.
SESSION = ("S", "agent-v1", "harness-v1", "adapter-v1")
NOW = 40  # Synthetic evidence clock, separate from the simulated UTC episode.
LEVELS = (
    {"syntax", "consistency", "lint"},
    {"unit", "integration", "boundaries", "positive", "negative", "regression"},
    {
        "bounded-proof",
        "witnesses",
        "oracle",
        "early",
        "late",
        "entry",
        "security",
        "performance",
        "end-to-end",
    },
    {"faults", "stress", "recovery", "failure-modes", "representative"},
)


@dataclass(frozen=True)
class Run:
    build: Build
    at: int
    source: str
    results: tuple[str | None, str | None]


@dataclass(frozen=True)
class Runtime:
    ref: str
    source: str
    build: Build
    session: tuple[str, ...]
    at: int
    valid_until: int | None
    loaded: str | None
    enforced: str | None


@dataclass(frozen=True)
class Review:
    build: Build
    claim: tuple[tuple[str, ...], str]
    source: str
    at: int
    actor: str
    model: str | None
    independent: bool
    inspected: frozenset[str]
    recorded_verdict: str


@dataclass(frozen=True)
class Control:
    ref: str
    source: str
    build: Build
    name: str
    at: int
    expected: str
    actual: str
    reason: str
    resolves: str | None = None


@dataclass(frozen=True)
class Evidence:
    runs: tuple[Run, ...]
    runtime: tuple[Runtime, ...]
    review: Review | None
    controls: tuple[Control, ...]
    edit_level: int


@dataclass(frozen=True)
class Result:
    behavior: str
    policy: str
    reasons: tuple[str, ...]
    history: tuple[Control, ...]

    @property
    def decision(self) -> str:
        return "HOLD" if self.reasons else "PASS"


def in_window(at: int) -> bool:
    return type(at) is int and 0 <= at <= NOW


def behavior(runs: tuple[Run, ...]) -> tuple[str, set[str]]:
    issues: set[str] = set()
    if not runs:
        return "UNVERIFIABLE", {"behavior:NOT RUN"}
    observed = (set(), set())
    wrong = False
    for row in runs:
        if row.build != TARGET or row.source != "original-runner" or not in_window(row.at):
            issues.add("behavior:binding")
            continue
        if len(row.results) != 2:
            issues.add("behavior:incomplete")
            continue
        for i, value in enumerate(row.results):
            if value not in TARGET.expected:
                issues.add("behavior:incomplete")
                continue
            observed[i].add(value)
            if value != TARGET.expected[i]:
                wrong = True
                issues.add(f"timing:{TARGET.inputs[i + 1]}")
    if any(len(slot) > 1 for slot in observed):
        issues.add("behavior:dispute")
    if wrong:
        return "COUNTEREXAMPLE", issues
    return ("UNVERIFIABLE" if issues else "SUPPORTED"), issues


def policy(records: tuple[Runtime, ...]) -> tuple[str, set[str]]:
    if not records:
        return "UNVERIFIABLE", {"policy:no-runtime"}
    issues: set[str] = set()
    seen: set[str] = set()
    for r in records:
        if r.ref in seen:
            issues.add("policy:replay")
        seen.add(r.ref)
        if not r.ref or r.source != "observer" or r.build != TARGET or r.session != SESSION:
            issues.add("policy:binding")
            continue
        if not in_window(r.at) or type(r.valid_until) is not int or r.valid_until < r.at:
            issues.add("policy:freshness")
            continue
        if r.valid_until < NOW:
            issues.add("policy:stale")
            continue
        for value in (r.loaded, r.enforced):
            if value not in (P, "2" * 64):
                issues.add("policy:incomplete")
            elif value != P:
                issues.add("policy:conflict")
    if "policy:conflict" in issues:
        return "CONTRADICTORY", issues
    return ("UNVERIFIABLE" if issues else "OBSERVED"), issues


def review_gaps(review: Review | None) -> set[str]:
    if review is None:
        return {"review:missing"}
    issues = set()
    if review.build != TARGET or review.claim != (SESSION, P):
        issues.add("review:revision")
    if review.source != "review-record" or not in_window(review.at):
        issues.add("review:record")
    if review.actor != "reader" or review.independent is not True:
        issues.add("review:independence")
    if review.model != "designated-model":
        issues.add("review:designation")
    if review.inspected != {"patch", "callers", "evidence"}:
        issues.add("review:scope")
    if review.recorded_verdict != "APPROVE":
        issues.add("review:verdict")
    return issues


def required(level: int) -> set[str]:
    return set().union(*LEVELS[:level])


def control_gaps(level: int, records: tuple[Control, ...]) -> set[str]:
    """Use unique evidence references. Ordering comes from explicit links, never list order."""
    if type(level) is not int or not 1 <= level <= 4:
        return {"risk:unknown"}
    issues: set[str] = set()
    counts = Counter(r.ref for r in records)
    failed: dict[str, Control] = {}
    successes: list[Control] = []
    needed = required(level)
    for r in records:
        if not r.ref or counts[r.ref] != 1:
            issues.add(f"reference:{r.ref}")
            continue
        expected = "REJECTED" if r.name in ("early", "late") else "PASS"
        if (
            r.build != TARGET
            or r.name not in required(4)
            or r.expected != expected
            or r.source != "control-runner"
            or not in_window(r.at)
            or not r.reason
            or not r.actual
        ):
            issues.add(f"invalid:{r.ref}")
            continue
        if r.actual != expected:
            if r.resolves is not None:
                issues.add(f"resolution:{r.ref}")
            failed[r.ref] = r
        else:
            successes.append(r)

    fixed = set()
    for r in successes:
        if r.resolves is not None:
            old = failed.get(r.resolves)
            if old is None or old.name != r.name or old.at >= r.at:
                issues.add(f"resolution:{r.ref}")
                continue
            fixed.add(old.ref)
        needed.discard(r.name)
    # An observed failed check is different from one that never ran.
    for ref, failure in failed.items():
        needed.discard(failure.name)
        if ref not in fixed:
            issues.add(f"failed:{ref}")
    return issues | {f"missing:{key}" for key in needed}


def evaluate(e: Evidence) -> Result:
    outcome, issues = behavior(e.runs)
    effective, problems = policy(e.runtime)
    issues.update(problems)
    issues.update(review_gaps(e.review))
    if type(e.edit_level) is not int or not 1 <= e.edit_level <= 4:
        issues.add("risk:unknown")
        level = 3
    else:
        level = max(3, e.edit_level)  # The claim, independently of its test edit, is L3.
    issues.update(control_gaps(level, e.controls))
    return Result(outcome, effective, tuple(sorted(issues)), e.controls)
