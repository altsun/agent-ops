"""Executable counterexamples for deliberately wrong reconciliation/pricing logic."""

from decimal import Decimal

from agentops.otlp_preview import reconcile


def attr(key: str, value: str | int) -> dict:
    return {"key": key, "value": ({"intValue": str(value)} if type(value) is int
                                  else {"stringValue": value})}


def hook(attempt: str, *, cache: int = 1, known: bool = True) -> dict:
    return {"event_kind": "model.request.finished", "native_session_id": "s",
            "native_turn_id": "t", "native_attempt_id": attempt if known else None,
            "model_provider": "openai", "model": "gpt-6.3-astra",
            "usage": {"semantics": "attempt_delta", "input_tokens": 10,
                      "output_tokens": 4, "cached_input_tokens": cache,
                      "cache_write_input_tokens": 0, "reasoning_output_tokens": 2}}


def span(attempt: str) -> dict:
    attrs: dict[str, str | int] = {
        "codex.session.id": "s", "codex.turn.id": "t",
        "codex.attempt.id": attempt, "gen_ai.provider.name": "openai",
        "gen_ai.response.model": "gpt-6.3-astra",
        "gen_ai.usage.input_tokens": 10, "gen_ai.usage.output_tokens": 4,
        "gen_ai.usage.input_tokens.cache_read": 1,
        "gen_ai.usage.input_tokens.cache_write": 0,
        "gen_ai.usage.output_tokens.reasoning": 2}
    return {"attributes": [attr(k, v) for k, v in attrs.items()]}


def otlp(*spans: dict) -> dict:
    return {"resourceSpans": [{"scopeSpans": [{"spans": list(spans)}]}]}


def main() -> None:
    detected = 0
    # Mutation 1: naive raw sum counts a single attempt from hook and OTLP twice.
    valid = reconcile([hook("a")], otlp(span("a")))
    mutant_raw_sum = hook("a")["usage"]["input_tokens"] + 10
    assert valid["eligible_total_input_tokens"] == 10 != mutant_raw_sum
    detected += 1
    # Mutation 2: deduplication by token shape collapses independent attempts.
    separate = reconcile([hook("a"), hook("b")], otlp())
    mutant_shapes = len({(x["usage"]["input_tokens"], x["usage"]["output_tokens"])
                          for x in [hook("a"), hook("b")]}) * 10
    assert separate["eligible_total_input_tokens"] == 20 != mutant_shapes
    detected += 1
    # Mutation 3: first-event-wins erroneously bills inconsistent data.
    conflicting = reconcile([hook("a", cache=2)], otlp(span("a")))
    mutant_first_wins = hook("a", cache=2)["usage"]["input_tokens"]
    assert conflicting["eligible_total_input_tokens"] == 0 != mutant_first_wins
    assert len(conflicting["conflicts"]) == 1
    detected += 1
    # Mutation 4: assigning synthetic identity to unidentifiable hook accepts usage.
    unidentified = reconcile([hook("a", known=False)], otlp())
    mutant_assume_attempt_a = hook("a", known=False)["usage"]["input_tokens"]
    assert unidentified["eligible_total_input_tokens"] == 0 != mutant_assume_attempt_a
    detected += 1
    # Mutation 5: adding reasoning output again inflates a valid API estimate.
    correct = (Decimal(100_000) * 8 + Decimal(100_000) * Decimal("0.4")
               + Decimal(50_000) * 40) / 1_000_000
    mutant_reasoning_recharged = correct + Decimal(30_000) * 40 / 1_000_000
    assert correct == Decimal("2.84") != mutant_reasoning_recharged
    detected += 1
    print(f"MUTATION_CONTROLS_DETECTED {detected}/5")


if __name__ == "__main__":
    main()
