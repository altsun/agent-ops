"""Independent synthetic truth table for the native Codex OTLP trace shape.

Expected outcomes come from the observed native trace contract, not from the
preview implementation: the exporter's usage span has no identity; session and
turn are observable only on the observed ancestor/sampling spans; the captured
native traces carry no attempt or provider attribute. A synthetic injection of
both is the only admitted state. Unrelated spans (including a decoy model)
must never contribute identity or model data.
"""

from __future__ import annotations

import copy
from itertools import product

from agentops.otlp_preview import reconcile


def attr(key: str, value: str | int) -> dict:
    return {"key": key, "value": ({"intValue": str(value)} if type(value) is int
                                  else {"stringValue": value})}


def span(span_id: str, parent: str | None, name: str, attributes: list[dict]) -> dict:
    item = {"traceId": "trace", "spanId": span_id, "name": name, "attributes": attributes}
    if parent is not None:
        item["parentSpanId"] = parent
    return item


def payload(native_names: bool, run_turn: bool, sampling_child: bool,
            duplicate_thread: bool, inject_identity: bool, decoy: bool,
            reverse_attributes: bool) -> dict:
    usage = {
        "gen_ai.usage.input_tokens": 100,
        "gen_ai.usage.output_tokens": 20,
    }
    if native_names:
        usage.update({
            "gen_ai.usage.cache_read.input_tokens": 10,
            "gen_ai.usage.cache_write.input_tokens": 0,
            "codex.usage.reasoning_output_tokens": 3,
        })
    else:
        usage.update({
            "gen_ai.usage.input_tokens.cache_read": 10,
            "gen_ai.usage.input_tokens.cache_write": 0,
            "gen_ai.usage.output_tokens.reasoning": 3,
        })
    usage_attributes = [attr(k, v) for k, v in usage.items()]
    if duplicate_thread:
        usage_attributes += [attr("thread.id", 20), attr("thread.id", 21)]
    if reverse_attributes:
        usage_attributes.reverse()
    own = {}
    if inject_identity:
        own = {"codex.attempt.id": "attempt-1", "gen_ai.provider.name": "openai"}
    spans = [
        span("usage", "recv", "handle_responses",
             usage_attributes + [attr(k, v) for k, v in own.items()]),
        span("recv", "try", "receiving_stream", [attr("thread.id", 9)]),
        span("try", "run", "try_run_sampling_request",
             [attr("turn_id", "turn"), attr("model", "gpt-6.3-astra")]),
        span("run", "turn" if run_turn else None, "run_sampling_request",
             [attr("turn_id", "turn"), attr("model", "gpt-6.3-astra")]),
    ]
    if run_turn:
        spans.append(span("turn", "session", "run_turn",
                          [attr("conversation.id", "session"), attr("turn.id", "turn")]))
    if sampling_child:
        spans.append(span("sampling", "try", "codex.sampling",
                          [attr("conversation.id", "session"), attr("turn.id", "turn")]))
    spans.append(span("exec", None, "codex.exec",
                      [attr("thread.id", 1), attr("thread.id", 2)]))
    if decoy:
        spans.append(span("decoy", None, "get_model_info",
                          [attr("conversation.id", "other-session"),
                           attr("turn.id", "other-turn"), attr("model", "wrong-model")]))
        spans.append(span("unconnected-run", None, "run_sampling_request",
                          [attr("turn_id", "other-turn"), attr("model", "wrong-model")]))
    return {"resourceSpans": [{"scopeSpans": [{"spans": spans}]}]}


def note(hook_cache: int = 10) -> dict:
    return {
        "event_kind": "model.request.finished", "native_session_id": "session",
        "native_turn_id": "turn", "native_attempt_id": "attempt-1",
        "model_provider": "openai", "model": "gpt-6.3-astra",
        "usage": {"semantics": "attempt_delta", "input_tokens": 100, "output_tokens": 20,
                  "cached_input_tokens": hook_cache, "cache_write_input_tokens": 0,
                  "reasoning_output_tokens": 3},
    }


def check(expected_admitted: bool, result: dict) -> None:
    observations = result["observations"]
    if len(observations) != (1 if expected_admitted else 0):
        raise AssertionError("observation count")
    if result["conflicts"]:
        raise AssertionError("unexpected conflict")
    if result["excluded_without_proven_identity"] != (0 if expected_admitted else 1):
        raise AssertionError("excluded identity count")
    if result["excluded_with_incomplete_breakdown"] != 0:
        raise AssertionError("unexpected incomplete breakdown")
    if result["eligible_total_input_tokens"] != (100 if expected_admitted else 0):
        raise AssertionError("input accounting")
    if result["eligible_total_output_tokens"] != (20 if expected_admitted else 0):
        raise AssertionError("output accounting")
    if expected_admitted:
        item = observations[0]
        if (item.key, item.source, item.model_provider, item.model) != (
                ("session", "turn", "attempt-1"), "otlp", "openai", "gpt-6.3-astra"):
            raise AssertionError("attributed identity/model")
        if (item.input_tokens, item.output_tokens, item.cached_input_tokens,
                item.cache_write_input_tokens, item.reasoning_output_tokens) != (
                100, 20, 10, 0, 3):
            raise AssertionError("token mapping")


def main() -> None:
    checked = 0
    for flags in product((False, True), repeat=7):
        native_names, run_turn, sampling_child, duplicate_thread, inject, decoy, reverse = flags
        data = payload(native_names, run_turn, sampling_child, duplicate_thread,
                       inject, decoy, reverse)
        admitted = inject and (run_turn or sampling_child)
        check(admitted, reconcile([], data))
        hook_result = reconcile([note()], data)
        if len(hook_result["observations"]) != 1 \
                or hook_result["observations"][0].source != "hook" \
                or hook_result["eligible_total_input_tokens"] != 100 \
                or hook_result["excluded_without_proven_identity"] != (0 if admitted else 1) \
                or hook_result["conflicts"]:
            raise AssertionError(("hook reconciliation", flags))
        checked += 1

    representative = payload(True, True, True, True, True, True, False)
    positive = reconcile([], representative)
    check(True, positive)
    for label, change in (
        ("observation count", {"observations": []}),
        ("excluded identity count", {"excluded_without_proven_identity": 1}),
        ("input accounting", {"eligible_total_input_tokens": 200}),
        ("output accounting", {"eligible_total_output_tokens": 40}),
    ):
        mutant = copy.copy(positive)
        mutant.update(change)
        try:
            check(True, mutant)
        except AssertionError as caught:
            if str(caught) != label:
                raise
        else:
            raise AssertionError(f"negative control accepted: {label}")
    conflict = reconcile([note(hook_cache=9)], representative)
    if conflict["conflicts"] != [("attempt", "session", "turn", "attempt-1")] \
            or conflict["eligible_total_input_tokens"] != 0:
        raise AssertionError("disagreement not quarantined")
    print(f"NATIVE_MAPPING_PASS {checked} states x 2 sources; controls=4/4; native=false")


if __name__ == "__main__":
    main()
