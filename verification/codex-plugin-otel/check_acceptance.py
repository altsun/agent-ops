"""Bounded identity, deduplication and data-minimization checks for the offline preview.

Expected results come from the fixture-state truth table, not the reconciler.
The state space is synthetic; it does not attest any native exporter or client.
"""

from __future__ import annotations

import copy
from itertools import product

from agentops.otlp_preview import reconcile
from check_formal import attribute, hook, span

# (accepted source, quarantined, original excluded count) per independent attempt.
# Known identity is a fixture assumption, not inferred by this verifier.
EXPECT = ((None, False, 0), ("hook", False, 0), ("otlp", False, 0),
          ("hook", False, 0), (None, True, 0), (None, False, 1),
          (None, False, 1), ("hook", False, 1))
PRIVATE = "__synthetic_text_must_not_be_returned__"


def build(trace: tuple[int, ...]) -> tuple[list, list]:
    hooks, spans = [], []
    for i, state in enumerate(trace):
        key = f"a{i}"
        if state in (1, 3, 4, 5, 7):
            row = hook(key, bad=state == 4, known=state != 5)
            row.update(prompt=PRIVATE, response=PRIVATE)
            hooks.append(row)
        if state in (2, 3, 4, 6, 7):
            row = span(key)
            if state in (6, 7):
                row["attributes"] = [a for a in row["attributes"]
                                     if a["key"] != "codex.attempt.id"]
            row["attributes"] += [attribute("gen_ai.prompt", PRIVATE),
                                  attribute("gen_ai.response", PRIVATE)]
            spans.append(row)
    return hooks, spans


def invoke(hooks: list, spans: list) -> dict:
    return reconcile(hooks, {"resourceSpans": [{"scopeSpans": [{"spans": spans}]}]})


def check(trace: tuple[int, ...], result: dict) -> None:
    expected = [(("session", "turn", f"a{i}"), source)
                for i, state in enumerate(trace) if (source := EXPECT[state][0])]
    conflicts = [("attempt", "session", "turn", f"a{i}") for i, state in enumerate(trace)
                 if EXPECT[state][1]]
    excluded = sum(EXPECT[state][2] for state in trace)
    got = [(observation.key, observation.source) for observation in result["observations"]]
    assert got == expected, "attributed identity/source"
    assert result["conflicts"] == conflicts, "quarantined identity"
    assert result["excluded_without_proven_identity"] == excluded, "excluded identity count"
    assert result["eligible_total_input_tokens"] == 10 * len(expected), "input accounting"
    assert result["eligible_total_output_tokens"] == 4 * len(expected), "output accounting"
    assert PRIVATE not in repr(result), "private data returned"


def main() -> None:
    visited = 0
    for trace in product(range(len(EXPECT)), repeat=3):
        hooks, spans = build(trace)
        # Reverse both sources; repeat only known-identity rows. Duplicating a
        # missing-ID observation legitimately increments the exclusion count.
        checked = invoke(hooks, spans)
        check(trace, checked)
        check(trace, invoke(list(reversed(hooks)), list(reversed(spans))))
        known_hooks = [row for row in hooks if row["native_attempt_id"] is not None]
        known_spans = [row for row in spans
                       if any(a["key"] == "codex.attempt.id" for a in row["attributes"])]
        check(trace, invoke(hooks + known_hooks, spans + known_spans))
        visited += 1

    trace = (1, 4, 6)  # non-vacuity: known hook, real disagreement, OTLP without ID
    positive = invoke(*build(trace))
    check(trace, positive)
    # Negative controls validate the actual checker (not a side calculation).
    for label, change in (
        ("attributed identity/source", {"observations": []}),
        ("quarantined identity",
         {"conflicts": [("attempt", "session", "turn", "wrong-key")]}),
        ("excluded identity count", {"excluded_without_proven_identity": 0}),
        ("input accounting", {"eligible_total_input_tokens": 20}),
        ("output accounting", {"eligible_total_output_tokens": 6}),
        ("private data returned", {"unexpected": PRIVATE}),
    ):
        control = copy.copy(positive)
        control.update(change)
        try:
            check(trace, control)
        except AssertionError as caught:
            if str(caught) != label:
                raise
        else:
            raise AssertionError(f"negative control was accepted: {label}")
    print(f"BOUNDED_ACCEPTANCE_PASS {visited} traces x 3 variants; controls=6/6; native=false")


if __name__ == "__main__":
    main()
