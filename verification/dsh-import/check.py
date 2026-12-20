"""Bounded formal models for the DeepSeek Harness import invariants.

Run from the repository root: python verification/dsh-import/check.py
This is finite/bounded model checking plus targeted mutation controls, not an
unbounded proof of the Python or PowerShell implementation.
"""

import sys
from itertools import product
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from agentops.dsh_import import map_dsh_usage  # noqa: E402

MAX = 2**53 - 1


def usage(u: Any, o: Any, cr: Any = None, cw: Any = None, r: Any = None,
          t: Any = None) -> dict[str, Any]:
    raw: dict[str, Any] = {"inputTokens": u, "outputTokens": o}
    for name, value in (("cacheReadTokens", cr), ("cacheWriteTokens", cw),
                        ("reasoningTokens", r), ("totalTokens", t)):
        if value is not None:
            raw[name] = value
    return raw


# ---------------------------------------------------------------------------
# 1. Token normalization: bounded exhaustive comparison with a relational oracle
# ---------------------------------------------------------------------------

def is_count(value: Any) -> bool:
    return type(value) is int and 0 <= value <= MAX


def token_oracle(raw: Any) -> dict[str, Any] | None:
    """Set-based model of the DSH TokenUsage -> canonical prompt constraints.

    Derivation: DSH's TokenUsage JSDoc and token-meter turn-usage rules define
    inputTokens/cacheReadTokens/cacheWriteTokens as disjoint buckets, output as
    output, reasoning as an output subset, and totalTokens as the full call
    total. A complete prompt must satisfy every authoritative statement that is
    present; conflicting statements leave no candidate.
    """
    if not isinstance(raw, dict):
        return None
    u, o = raw.get("inputTokens"), raw.get("outputTokens")
    cr, cw = raw.get("cacheReadTokens"), raw.get("cacheWriteTokens")
    r, t = raw.get("reasoningTokens"), raw.get("totalTokens")
    if not is_count(u) or not is_count(o):
        return None
    if cr is not None and not is_count(cr):
        return None
    if cw is not None and not is_count(cw):
        return None
    if r is not None and (not is_count(r) or r > o):
        return None
    known = u
    if cr is not None:
        known += cr
    if cw is not None:
        known += cw
    if known > MAX:
        return None

    candidates: set[int] = set()
    if t is not None:
        if not is_count(t):
            return None
        candidates.add(t - o)
    elif cr is not None and cw is not None:
        candidates.add(known)
    if cr is not None and cw is not None:
        candidates.add(known)
    if len(candidates) != 1:
        return None
    prompt = candidates.pop()
    if prompt < 0 or prompt > MAX or prompt < known:
        return None
    if cr is not None and cr > prompt:
        return None
    if t is None and prompt + o > MAX:
        return None
    return {
        "semantics": "attempt_delta",
        "input_tokens": prompt,
        "cached_input_tokens": cr,
        "cache_write_input_tokens": cw,
        "output_tokens": o,
        "reasoning_output_tokens": r,
        "quality": "reported",
    }


def token_cases() -> list[dict[str, Any]]:
    counts = (0, 1, 2, 3, MAX - 1, MAX)
    optional = (None, *counts)
    totals = (None, 0, 1, 2, 3, 4, 5, 6, MAX - 1, MAX)
    cases: list[dict[str, Any]] = []
    for u, o, cr, cw, r, t in product(counts, counts, optional, optional, optional, totals):
        raw = {"inputTokens": u, "outputTokens": o}
        for name, value in (("cacheReadTokens", cr), ("cacheWriteTokens", cw),
                            ("reasoningTokens", r), ("totalTokens", t)):
            if value is not None:
                raw[name] = value
        cases.append(raw)
    # Invalid type/range representatives on every field, plus missing required
    # counters. These are outside the integer-count domain above.
    base = usage(2, 1, 0, 0, 0, 3)
    invalid = (-1, MAX + 1, True, False, 1.0, "1", [], {})
    for field in ("inputTokens", "outputTokens", "cacheReadTokens",
                  "cacheWriteTokens", "reasoningTokens", "totalTokens"):
        for bad in invalid:
            cases.append({**base, field: bad})
    cases.extend([{"outputTokens": 1}, {"inputTokens": 1}, {}, {"inputTokens": 2,
                                                                  "outputTokens": 1,
                                                                  "cacheReadTokens": None,
                                                                  "cacheWriteTokens": None}])
    return cases


def mutant_missing_cache_zero(raw: dict[str, Any]) -> dict[str, Any] | None:
    result = map_dsh_usage(raw)
    if result is not None and result["cached_input_tokens"] is None:
        result = {**result, "cached_input_tokens": 0}
    return result


def mutant_ignore_inconsistent_total(raw: dict[str, Any]) -> dict[str, Any] | None:
    if (raw.get("totalTokens") is not None and raw.get("cacheReadTokens") is not None
            and raw.get("cacheWriteTokens") is not None):
        return map_dsh_usage({**raw, "totalTokens": None})
    return map_dsh_usage(raw)


def mutant_reasoning_over_output(raw: dict[str, Any]) -> dict[str, Any] | None:
    if raw.get("reasoningTokens") is not None:
        sanitized = {**raw, "reasoningTokens": None}
        result = map_dsh_usage(sanitized)
        if result is not None:
            return {**result, "reasoning_output_tokens": raw["reasoningTokens"]}
    return map_dsh_usage(raw)


def mutant_ignore_cache_writes(raw: dict[str, Any]) -> dict[str, Any] | None:
    if raw.get("cacheWriteTokens") not in (None, 0):
        return map_dsh_usage({**raw, "cacheWriteTokens": 0})
    return map_dsh_usage(raw)


def check_tokens() -> None:
    cases = token_cases()
    mismatches = [case for case in cases if map_dsh_usage(case) != token_oracle(case)]
    assert not mismatches, mismatches[0]
    print(f"PASS token model: {len(cases)} exhaustive bounded inputs match the independent oracle")
    for name, mutant in (
        ("missing_cache_as_zero", mutant_missing_cache_zero),
        ("ignore_inconsistent_total", mutant_ignore_inconsistent_total),
        ("reasoning_over_output", mutant_reasoning_over_output),
        ("ignore_cache_writes", mutant_ignore_cache_writes),
    ):
        failures = [case for case in cases if mutant(case) != token_oracle(case)]
        assert failures, f"surviving mutation: {name}"
        print(f"PASS token negative control: {name} rejected ({len(failures)} counterexamples)")

    positive = map_dsh_usage(usage(3099, 153, 14080, 0, None, 17332))
    assert positive is not None and positive["input_tokens"] == 17179
    unknown_cache = map_dsh_usage(usage(10928, 30, t=10958))
    assert unknown_cache is not None and unknown_cache["cached_input_tokens"] is None
    assert unknown_cache["input_tokens"] == 10928
    zero = map_dsh_usage(usage(0, 0, 0, 0, None, 0))
    assert zero is not None and zero["input_tokens"] == 0
    boundary = map_dsh_usage(usage(MAX - 1, 1, 0, 0, None, MAX))
    assert boundary is not None and boundary["input_tokens"] == MAX - 1
    partial = map_dsh_usage(usage(1, 1, 0, None, None, 2))
    assert partial is not None and partial["input_tokens"] == 1
    assert partial["cache_write_input_tokens"] is None
    assert map_dsh_usage(usage(1, 1, 0, 0, None, 4)) is None
    assert map_dsh_usage(usage(1, 1, 0, 0, 2, 2)) is None
    assert map_dsh_usage(usage(1, 1, 0, None)) is None
    print("PASS token witnesses: complete, unknown-cache, zero, MAX boundary, "
          "invalid/unknown controls")


# ---------------------------------------------------------------------------
# 2. Idempotent replay: finite state model of the outbox comparison branch
# ---------------------------------------------------------------------------

KEYS = ("A", "B")
CONTENTS = ("v0", "v1")
CAPTURES = (0, 1)
ACTIONS = tuple(product(KEYS, CONTENTS, CAPTURES))
State = tuple[tuple[str, str, int], ...]
EMPTY: State = ()


def model_import(state: State, action: tuple[str, str, int],
                 mutant: str | None = None) -> tuple[State, str]:
    """Model of import_dsh_sessions' existing-payload duplicate/conflict branch."""
    key, content, capture = action
    existing = [entry for entry in state if entry[0] == key]
    if not existing:
        return tuple(sorted((*state, (key, content, capture)))), "captured"
    old_content, _old_capture = existing[0][1], existing[0][2]
    if old_content == content:
        if mutant == "overwrite_capture":
            replaced = tuple((k, c, capture) if k == key else (k, c, p) for k, c, p in state)
            return tuple(sorted(replaced)), "duplicate"
        if mutant == "duplicate_creates_new_row":
            return tuple(sorted((*state, (key, content, capture)))), "duplicate"
        return state, "duplicate"
    if mutant == "overwrite_conflict":
        replaced = tuple((k, content, capture) if k == key else (k, c, p) for k, c, p in state)
        return tuple(sorted(replaced)), "conflict"
    return state, "conflict"


def transition_violations(state: State, action: tuple[str, str, int],
                          mutant: str | None = None) -> list[str]:
    key, content, _ = action
    existing = [entry for entry in state if entry[0] == key]
    next_state, outcome = model_import(state, action, mutant)
    violations: list[str] = []
    if len({entry[0] for entry in next_state}) != len(next_state):
        violations.append("duplicate_source_record")
    if existing:
        if next_state != state:
            violations.append("existing_record_changed")
        expected = "duplicate" if existing[0][1] == content else "conflict"
        if outcome != expected:
            violations.append("wrong_outcome")
    else:
        if outcome != "captured":
            violations.append("new_record_not_captured")
        added = [entry for entry in next_state if entry[0] == key]
        if added != [(key, content, action[2])]:
            violations.append("captured_payload_mismatch")
        if any(entry not in next_state for entry in state):
            violations.append("unrelated_record_lost")
    return violations


def check_idempotency() -> None:
    seen: set[State] = {EMPTY}
    frontier = [EMPTY]
    outcomes: set[str] = set()
    while frontier:
        state = frontier.pop()
        for action in ACTIONS:
            next_state, outcome = model_import(state, action)
            outcomes.add(outcome)
            violations = transition_violations(state, action)
            assert not violations, (state, action, violations)
            if next_state not in seen:
                seen.add(next_state)
                frontier.append(next_state)
    assert len(seen) == 25
    assert outcomes == {"captured", "duplicate", "conflict"}
    # Non-vacuity witnesses: positive capture, unchanged duplicate, unchanged conflict.
    first = model_import(EMPTY, ("A", "v0", 0))
    assert first[1] == "captured" and first[0] == (("A", "v0", 0),)
    duplicate = model_import(first[0], ("A", "v0", 1))
    assert duplicate == (first[0], "duplicate")
    conflict = model_import(first[0], ("A", "v1", 0))
    assert conflict == (first[0], "conflict")
    print(f"PASS idempotency model: {len(seen)} reachable states, {len(ACTIONS)} actions, "
          "capture/duplicate/conflict witnesses")
    for name in ("overwrite_capture", "overwrite_conflict", "duplicate_creates_new_row"):
        state, path = EMPTY, []
        found = None
        for _ in range(3):
            for action in ACTIONS:
                if transition_violations(state, action, name):
                    found = (state, action, transition_violations(state, action, name))
                    break
            if found:
                break
            # choose a deterministic capturing transition to build a witness path
            action = ("A", "v0", 0) if not state else (
                "A", "v0", 1) if state[0][1] == "v0" else ("A", "v1", 0)
            path.append(action)
            state, _ = model_import(state, action, name)
        assert found is not None, f"surviving mutation: {name}"
        print(f"PASS idempotency negative control: {name} rejected ({found[2][0]})")


# ---------------------------------------------------------------------------
# 3. Scheduler ownership: exhaustive three-state transition model
# ---------------------------------------------------------------------------

SCHEDULER_STATES = ("absent", "owned", "foreign")
SCHEDULER_OPS = ("preview_install", "apply_install", "preview_uninstall",
                 "apply_uninstall", "status")


def scheduler_model(state: str, op: str, mutant: str | None = None) -> tuple[str, str]:
    if mutant == "no_owner_guard":
        if op == "apply_install":
            return "owned", "installed"
        if op == "apply_uninstall":
            return "absent", "not_installed"
    if mutant == "preview_mutates":
        if op == "preview_install":
            return "owned", "installed"
        if op == "preview_uninstall":
            return "absent", "not_installed"
    if op.startswith("preview"):
        return state, "preview"
    if state == "foreign":
        return state, "rejected"
    if op == "apply_install":
        return "owned", "installed"
    if op == "apply_uninstall":
        return "absent", "not_installed"
    if op == "status":
        return state, "status"
    raise AssertionError((state, op))


def scheduler_violations(state: str, op: str, mutant: str | None = None) -> list[str]:
    next_state, outcome = scheduler_model(state, op, mutant)
    violations: list[str] = []
    if state == "foreign" and next_state != "foreign":
        violations.append("foreign_task_modified")
    if state == "foreign" and not op.startswith("preview") and outcome != "rejected":
        violations.append("unowned_task_not_refused")
    if op.startswith("preview") and next_state != state:
        violations.append("preview_changed_state")
    if op == "apply_install" and state != "foreign" and next_state != "owned":
        violations.append("install_did_not_own")
    if op == "apply_uninstall" and state != "foreign" and next_state != "absent":
        violations.append("uninstall_did_not_remove")
    if op == "status" and next_state != state:
        violations.append("status_changed_state")
    return violations


def check_scheduler() -> None:
    pairs = list(product(SCHEDULER_STATES, SCHEDULER_OPS))
    assert len(pairs) == 15
    for state, op in pairs:
        assert not scheduler_violations(state, op), (state, op)
    # Non-vacuity witnesses for each ownership state and guarded operation.
    assert scheduler_model("foreign", "apply_install") == ("foreign", "rejected")
    assert scheduler_model("foreign", "apply_uninstall") == ("foreign", "rejected")
    assert scheduler_model("owned", "apply_uninstall") == ("absent", "not_installed")
    assert scheduler_model("absent", "apply_install") == ("owned", "installed")
    assert scheduler_model("owned", "apply_install") == ("owned", "installed")
    assert scheduler_model("owned", "status") == ("owned", "status")
    assert scheduler_model("absent", "preview_install") == ("absent", "preview")
    print("PASS scheduler model: exhaustive 15 state/operation pairs, "
          "refusal and ownership witnesses")
    for name in ("no_owner_guard", "preview_mutates"):
        failures = [(state, op) for state, op in pairs if scheduler_violations(state, op, name)]
        assert failures, f"surviving mutation: {name}"
        print(f"PASS scheduler negative control: {name} rejected ({failures[0][0]}/"
              f"{failures[0][1]})")


def main() -> None:
    check_tokens()
    check_idempotency()
    check_scheduler()
    print("LIMIT: bounded models cover decision logic and abstract state transitions; "
          "they do not prove the real filesystem/Node/PowerShell implementation "
          "unboundedly. Integration tests and the Windows smoke run cover that interface.")


if __name__ == "__main__":
    main()
