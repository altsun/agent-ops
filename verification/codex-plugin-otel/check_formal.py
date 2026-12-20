"""Bounded trace checker: finite-state safety properties only, not a native proof."""

from __future__ import annotations

from itertools import product

from agentops.otlp_preview import reconcile


def attribute(key: str, value: str | int) -> dict:
    return {"key": key, "value": ({"intValue": str(value)} if type(value) is int
                                  else {"stringValue": value})}


def hook(attempt: str, *, bad: bool = False, known: bool = True) -> dict:
    return {
        "event_kind": "model.request.finished",
        "native_session_id": "session",
        "native_turn_id": "turn",
        "native_attempt_id": attempt if known else None,
        "model_provider": "openai", "model": "gpt-6.3-astra",
        "usage": {"semantics": "attempt_delta", "input_tokens": 10,
                  "output_tokens": 4, "cached_input_tokens": 1 if not bad else 2,
                  "cache_write_input_tokens": 0, "reasoning_output_tokens": 2},
    }


def span(attempt: str) -> dict:
    args: dict[str, str | int] = {
        "codex.session.id": "session", "codex.turn.id": "turn",
        "codex.attempt.id": attempt, "gen_ai.provider.name": "openai",
        "gen_ai.response.model": "gpt-6.3-astra",
        "gen_ai.usage.input_tokens": 10, "gen_ai.usage.output_tokens": 4,
        "gen_ai.usage.input_tokens.cache_read": 1,
        "gen_ai.usage.input_tokens.cache_write": 0,
        "gen_ai.usage.output_tokens.reasoning": 2,
    }
    return {"attributes": [attribute(k, v) for k, v in args.items()]}


def main() -> None:
    # Each independently identified attempt can have no observation, a hook,
    # an OTLP span, both agreeing, both disagreeing, or only a hook missing ID.
    # Across 3 independent attempts this is 6^3 = 216 complete traces.
    visited = 0
    for trace in product(range(6), repeat=3):
        hooks, spans = [], []
        valid, conflicts, excluded = 0, 0, 0
        for i, case in enumerate(trace):
            attempt = "a" + str(i)
            if case in (1, 3, 4):
                hooks.append(hook(attempt, bad=case == 4))
            if case in (2, 3, 4):
                spans.append(span(attempt))
            if case == 5:
                hooks.append(hook(attempt, known=False))
                excluded += 1
            if case in (1, 2, 3):
                valid += 1
            if case == 4:
                conflicts += 1
        otlp = {"resourceSpans": [{"scopeSpans": [{"spans": spans}]}]}
        result = reconcile(hooks, otlp)
        assert len(result["observations"]) == valid, trace
        assert len(result["conflicts"]) == conflicts, trace
        assert result["excluded_without_proven_identity"] == excluded, trace
        assert result["eligible_total_input_tokens"] == 10 * valid, trace
        assert result["eligible_total_output_tokens"] == 4 * valid, trace
        visited += 1
    assert visited == 216
    print(f"BOUNDED_MODEL_PASS {visited} traces; native_attested=false")


if __name__ == "__main__":
    main()
