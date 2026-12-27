"""Synthetic source-contract audit; no CLI start, account, filesystem input, or network."""
from __future__ import annotations

import json
from collections import Counter
from itertools import permutations, product

from agentops.otlp_preview import reconcile

VERSIONS = ("0.178.0", "0.179.0")
A = ("fixture-parent-session", "fixture-turn", "attempt-1")
B = ("fixture-parent-session", "fixture-turn", "attempt-2")
C = ("fixture-child-session", "fixture-turn", "attempt-1")
ALPHA = (19, 7, 2, 1, 3)
BETA = (20, 9, 3, 1, 4)
COUNTS = ("input_tokens", "output_tokens", "cached_input_tokens",
          "cache_write_input_tokens", "reasoning_output_tokens")


def observation(key, counts=ALPHA):
    return dict(event_kind="model.request.finished", model_provider="openai",
                model="fixture-model", native_session_id=key[0],
                native_turn_id=key[1], native_attempt_id=key[2],
                usage=dict(zip(COUNTS, counts, strict=True), semantics="attempt_delta"))


def span(key, counts=ALPHA):
    ids = ("codex.session.id", "codex.turn.id", "codex.attempt.id")
    attributes = dict(zip(ids, key, strict=True))
    attributes.update({"gen_ai.provider.name": "openai", "gen_ai.response.model": "fixture-model"})
    usage_keys = (
        "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens",
        "gen_ai.usage.input_tokens.cache_read", "gen_ai.usage.input_tokens.cache_write",
        "gen_ai.usage.output_tokens.reasoning",
    )
    attributes.update(zip(usage_keys, counts, strict=True))
    return {
        "attributes": [
            {"key": k, "value": {"intValue" if type(v) is int else "stringValue": str(v)}}
            for k, v in attributes.items()
        ],
    }


def diagnostic_frame(state):
    """One synthetic externally delimited invocation, never account telemetry."""
    item = {"id": "item_0", "type": "tool_call", "tool": "fixture-tool"}
    base = [{"type": "thread.started", "thread_id": "fixture-thread"}, {"type": "turn.started"}]
    usage = {"type": "turn.completed", "usage": dict(zip(COUNTS, ALPHA, strict=True))}
    failed = {"type": "turn.failed", "error": {"message": "fixture-sensitive-failure"}}
    warning = {"type": "item.completed", "item": {"id": "item_1", "type": "error",
               "severity": "warning", "message": "fixture-sensitive-warning"}}
    child = {"type": "item.completed", "item": {"id": "item_2", "type": "sub_agent_activity",
             "kind": "completed"}}
    hook = {"type": "item.completed", "item": {"id": "item_3", "type": "hook_prompt"}}
    if state == "empty":
        return base
    if state == "completed":
        return base + [usage]
    if state == "retry-artifacts":
        started = {"type": "item.started", "item": item}
        completed = {"type": "item.completed", "item": item}
        return base + [warning, started, completed, completed, hook, usage]
    if state == "child-artifacts":
        return base + [child, child, hook, usage]
    if state == "duplicate-summary":
        return base + [usage, usage]
    if state == "failed":
        return base + [warning, child, failed]
    if state == "interrupted":
        return base + [warning, {"type": "item.started", "item": item}]
    raise AssertionError(state)


def actual(wire, hooks, spans, mutation=None):
    raw = [json.loads(x) for x in wire.splitlines()]
    assert raw[0].get("type") == "thread.started"
    # Source contract: every raw exec JSONL record remains diagnostic-only.
    # This deliberately does not accept item ID, turn position, rendered usage
    # or tool names as provider attempt identifiers, even with matching totals.
    safe_hooks = list(hooks)
    if mutation == "aggregate-as-attempt":
        safe_hooks.extend(observation(A) for x in raw if x.get("type") == "turn.completed")
    if mutation == "item-as-attempt":
        safe_hooks.extend(observation(C) for x in raw if x.get("type") == "item.completed")
    packed = {"resourceSpans": [{"scopeSpans": [{"spans": spans}]}]}
    result = reconcile(safe_hooks, packed)
    if mutation == "first-seen-conflict":
        result = reconcile(safe_hooks, {"resourceSpans": []})
    rows = [(o.key, o.input_tokens, o.output_tokens) for o in result["observations"]]
    if mutation == "drop-equal-count-retry":
        rows = list({(i, o): (key, i, o) for key, i, o in rows}.values())
    if mutation == "flatten-child-session":
        rows = [((A[0], *key[1:]), i, o) for key, i, o in rows]
    totals = (result["eligible_total_input_tokens"], result["eligible_total_output_tokens"])
    if mutation == "duplicate-charge":
        rows = rows + rows
        totals = (totals[0] * 2, totals[1] * 2)
    observations = Counter(rows)
    diagnostics = tuple(x["type"] for x in raw)  # structural tags only; never a persisted export
    assert "fixture-sensitive" not in repr((diagnostics, result))
    return observations, frozenset(result["conflicts"]), totals


# Oracle is a direct fixture ledger, not the implementation or its outputs.
LEDGER = {
    "none": (Counter(), frozenset(), (0, 0)),
    "agree": (Counter({(A, 19, 7): 1}), frozenset(), (19, 7)),
    "retry": (Counter({(A, 19, 7): 1, (B, 19, 7): 1}), frozenset(), (38, 14)),
    "child": (Counter({(A, 19, 7): 1, (C, 19, 7): 1}), frozenset(), (38, 14)),
    "conflict": (Counter(), frozenset({("attempt", *A)}), (0, 0)),
}


def inputs(case):
    if case == "none":
        return [], []
    if case == "agree":
        return [observation(A), observation(A)], [span(A), span(A)]
    if case == "retry":
        return [observation(A), observation(B)], [span(B), span(A)]
    if case == "child":
        return [observation(A), observation(C)], [span(C), span(A)]
    if case == "conflict":
        return [observation(A)], [span(A, BETA)]
    raise AssertionError(case)


FRAMES = ("empty", "completed", "retry-artifacts", "child-artifacts",
          "duplicate-summary", "failed", "interrupted")


def wire_for(frame):
    return "\n".join(json.dumps(x, separators=(",", ":")) for x in diagnostic_frame(frame))


def main():
    states = 0
    for _, frame, case in product(VERSIONS, FRAMES, LEDGER):
        hooks, spans = inputs(case)
        for hp, sp, extra in product(permutations(hooks), permutations(spans), (False, True)):
            left = list(hp) * (1 + extra)
            right = list(sp) * (1 + extra)
            assert actual(wire_for(frame), left, right) == LEDGER[case], (frame, case)
            states += 1
    controls = [
        ("aggregate-as-attempt", "duplicate-summary", "none"),
        ("item-as-attempt", "child-artifacts", "none"),
        ("drop-equal-count-retry", "retry-artifacts", "retry"),
        ("flatten-child-session", "child-artifacts", "child"),
        ("first-seen-conflict", "completed", "conflict"),
        ("duplicate-charge", "completed", "agree"),
    ]
    for mutant, frame, case in controls:
        assert actual(wire_for(frame), *inputs(case), mutation=mutant) != LEDGER[case], mutant
    assert not LEDGER["none"][0]
    assert sum(LEDGER["retry"][0].values()) == sum(LEDGER["child"][0].values()) == 2
    assert LEDGER["conflict"][1] == {("attempt", *A)}
    print(f"PASS {states} labeled comparisons; {len(controls)} fault controls; "
          "multiplicity and eligible totals checked; provider identity and billing "
          "never derived from exec frames")


if __name__ == "__main__":
    main()
