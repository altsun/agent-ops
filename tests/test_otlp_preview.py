"""Offline native-hook/OTLP reconciliation tests, including independent oracle."""

import copy
import sys
from contextlib import contextmanager
from itertools import product

import pytest

from agentops.otlp_preview import (
    SessionAuthority,
    hook_observation,
    otlp_observations,
    reconcile,
)


@contextmanager
def _int_digit_limit(limit=4300):
    setter = getattr(sys, "set_int_max_str_digits", None)
    getter = getattr(sys, "get_int_max_str_digits", None)
    if setter is None or getter is None:
        pytest.skip("interpreter has no integer string conversion limit")
    previous = getter()
    setter(limit)
    try:
        yield
    finally:
        setter(previous)


def attr(key, value):
    field = "intValue" if type(value) is int else "stringValue"
    return {"key": key, "value": {field: str(value) if field == "intValue" else value}}


def span(attempt="a1", input_tokens=100, output_tokens=20, cache=10,
         provider="openai", model="gpt-6.3-astra"):
    data = {
        "codex.session.id": "session", "codex.turn.id": "turn",
        "codex.attempt.id": attempt, "gen_ai.provider.name": provider,
        "gen_ai.response.model": model, "gen_ai.usage.input_tokens": input_tokens,
        "gen_ai.usage.output_tokens": output_tokens,
        "gen_ai.usage.input_tokens.cache_read": cache,
        "gen_ai.usage.input_tokens.cache_write": 0,
        "gen_ai.usage.output_tokens.reasoning": 3,
    }
    return {"name": "model-request", "attributes": [attr(k, v) for k, v in data.items()]}


def otlp(*spans):
    return {"resourceSpans": [{"scopeSpans": [{"spans": list(spans)}]}]}


def hook(attempt="a1", cache=10, model="gpt-6.3-astra"):
    return {
        "event_kind": "model.request.finished", "native_session_id": "session",
        "native_turn_id": "turn", "native_attempt_id": attempt,
        "model_provider": "openai", "model": model,
        "usage": {"semantics": "attempt_delta", "input_tokens": 100,
                  "output_tokens": 20, "cached_input_tokens": cache,
                  "cache_write_input_tokens": 0, "reasoning_output_tokens": 3},
    }


def test_cross_source_duplicate_is_one_request():
    result = reconcile([hook()], otlp(span()))
    assert result["eligible_total_input_tokens"] == 100
    assert result["eligible_total_output_tokens"] == 20
    assert len(result["observations"]) == 1
    assert result["observations"][0].source == "hook"
    assert not result["conflicts"]


def test_conflicting_metadata_fails_closed_not_first_wins():
    mismatch = reconcile([hook()], otlp(span(cache=9)))
    assert mismatch["observations"] == []
    assert mismatch["conflicts"] == [("session", "turn", "a1")]
    assert mismatch["conflict_identity_kinds"] == ["attempt"]
    assert mismatch["eligible_total_input_tokens"] == 0


def test_unknown_attempt_id_is_not_inferred_from_identical_tokens():
    native = hook()
    native["native_attempt_id"] = None  # Matches an older capture adapter.
    result = reconcile([native], otlp(span(attempt="a1")))
    assert len(result["observations"]) == 1
    assert result["excluded_without_proven_identity"] == 1
    assert hook_observation(native) is None


def test_same_tokens_different_attempts_count_twice():
    result = reconcile([hook(attempt="a1"), hook(attempt="a2")], otlp())
    assert result["eligible_total_input_tokens"] == 200


@pytest.mark.parametrize("bad", [True, -1, 2.3, "19", 2**53, None])
def test_bad_counts_never_accepted(bad):
    with pytest.raises(ValueError):
        otlp_observations(otlp(span(input_tokens=bad)))


def test_subset_violations_and_unknown_provider():
    for changed in (span(cache=101), span(output_tokens=2), span(provider="alien")):
        with pytest.raises(ValueError):
            otlp_observations(otlp(changed))


def test_duplicate_otlp_attribute_fails():
    item = span()
    item["attributes"].append(item["attributes"][0])
    with pytest.raises(ValueError, match="ambiguous"):
        otlp_observations(otlp(item))


def test_non_generation_spans_never_double_count():
    session_span = {"name": "session", "attributes": [attr("gen_ai.usage.input_tokens", 100)]}
    result = reconcile([], otlp(session_span, span()))
    assert result["eligible_total_input_tokens"] == 100


def test_bounded_traces_against_independent_keyset_oracle():
    # Oracle is the number of unique request identities, NOT the number of spans.
    # 4**4 traces; duplicated exports never create a new request.
    for ids in product(("a1", "a2", "a3", "a1"), repeat=4):
        result = reconcile([], otlp(*(span(attempt=i) for i in ids)))
        assert not result["conflicts"]
        assert result["eligible_total_input_tokens"] == 100 * len(set(ids))
        assert result["eligible_total_output_tokens"] == 20 * len(set(ids))


def test_missing_breakdown_does_not_contradict_reported_cache_read():
    item = span()
    item["attributes"] = [a for a in item["attributes"]
                          if a["key"] != "gen_ai.usage.input_tokens.cache_read"]
    result = reconcile([hook()], otlp(item))
    assert result["conflicts"] == []
    assert result["eligible_total_input_tokens"] == 100
    assert result["excluded_without_proven_identity"] == 0
    assert result["excluded_with_incomplete_breakdown"] == 1


def test_reported_zero_can_contradict_an_explicit_nonzero():
    result = reconcile([hook()], otlp(span(cache=0)))
    assert result["conflicts"] == [("session", "turn", "a1")]
    assert result["conflict_identity_kinds"] == ["attempt"]
    assert result["eligible_total_input_tokens"] == 0
    assert result["excluded_with_incomplete_breakdown"] == 0


BREAKDOWN_ATTRIBUTES = (
    "gen_ai.usage.input_tokens.cache_read",
    "gen_ai.usage.input_tokens.cache_write",
    "gen_ai.usage.output_tokens.reasoning",
)
OPTIONAL_USAGE_FIELDS = (
    "cached_input_tokens", "cache_write_input_tokens", "reasoning_output_tokens",
)


def without_attribute(item, key):
    item["attributes"] = [a for a in item["attributes"] if a["key"] != key]
    return item


@pytest.mark.parametrize("attribute", BREAKDOWN_ATTRIBUTES)
def test_missing_otlp_breakdown_is_excluded_not_compared_or_billed(attribute):
    result = reconcile([], otlp(without_attribute(span(), attribute)))
    assert result["observations"] == []
    assert result["conflicts"] == []
    assert result["excluded_with_incomplete_breakdown"] == 1
    assert result["excluded_without_proven_identity"] == 0
    assert result["eligible_total_input_tokens"] == 0
    assert result["eligible_total_output_tokens"] == 0


@pytest.mark.parametrize("attribute", BREAKDOWN_ATTRIBUTES[1:])
def test_each_missing_otlp_breakdown_defers_to_complete_hook(attribute):
    result = reconcile([hook()], otlp(without_attribute(span(), attribute)))
    assert result["conflicts"] == []
    assert [item.source for item in result["observations"]] == ["hook"]
    assert result["excluded_with_incomplete_breakdown"] == 1
    assert result["eligible_total_input_tokens"] == 100
    assert result["eligible_total_output_tokens"] == 20


@pytest.mark.parametrize("field", OPTIONAL_USAGE_FIELDS)
def test_explicit_none_native_breakdown_is_incomplete_not_invalid(field):
    native = hook()
    native["usage"][field] = None
    assert hook_observation(native) is None
    result = reconcile([native], otlp())
    assert result["observations"] == []
    assert result["conflicts"] == []
    assert result["excluded_with_incomplete_breakdown"] == 1
    assert result["eligible_total_input_tokens"] == 0


def test_incomplete_hook_defers_to_complete_otlp_source():
    native = hook()
    native["usage"]["reasoning_output_tokens"] = None
    result = reconcile([native], otlp(span()))
    assert result["conflicts"] == []
    assert [item.source for item in result["observations"]] == ["otlp"]
    assert result["excluded_with_incomplete_breakdown"] == 1
    assert result["eligible_total_input_tokens"] == 100
    assert result["eligible_total_output_tokens"] == 20


def test_present_but_non_scalar_otlp_breakdown_is_incomplete_not_zero():
    item = without_attribute(span(), "gen_ai.usage.output_tokens.reasoning")
    item["attributes"].append({"key": "gen_ai.usage.output_tokens.reasoning",
                               "value": {"stringValue": None}})
    result = reconcile([], otlp(item))
    assert result["observations"] == []
    assert result["conflicts"] == []
    assert result["excluded_with_incomplete_breakdown"] == 1
    # Declared OTLP sessions quarantine the invalid optional counter instead.
    declared = reconcile([], otlp(item), authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert declared["observations"] == []
    assert declared["excluded_with_incomplete_breakdown"] == 0
    assert declared["excluded_with_quarantined_session"] == 1
    assert declared["quarantined_authoritative_sessions"] == ["session"]


def native_span(span_id, parent, name, attributes):
    data = {"traceId": "native-trace", "spanId": span_id, "name": name,
            "attributes": attributes}
    if parent:
        data["parentSpanId"] = parent
    return data


def native_trace(attempt="a1", provider="openai", include_run_turn=True,
                 model="gpt-6.3-astra", cached=10):
    usage = {
        "gen_ai.usage.input_tokens": 100,
        "gen_ai.usage.output_tokens": 20,
        "gen_ai.usage.cache_read.input_tokens": cached,
        "gen_ai.usage.cache_write.input_tokens": 0,
        "codex.usage.reasoning_output_tokens": 3,
    }
    # Observed native traces carry no attempt or provider here; tests inject
    # them on the candidate usage span so attribution never relies on totals.
    own = {}
    if attempt is not None:
        own["codex.attempt.id"] = attempt
    if provider is not None:
        own["gen_ai.provider.name"] = provider
    spans = [
        native_span("usage", "recv", "handle_responses",
                    [attr(k, v) for k, v in usage.items()]
                    + [attr(k, v) for k, v in own.items()]),
        native_span("recv", "try", "receiving_stream", [attr("thread.id", 9)]),
        native_span("try", "run", "try_run_sampling_request",
                    [attr("turn_id", "turn"), attr("model", model)]),
        native_span("run", "turn" if include_run_turn else None,
                    "run_sampling_request",
                    [attr("turn_id", "turn"), attr("model", model)]),
        native_span("sampling", "try", "codex.sampling",
                    [attr("conversation.id", "session"), attr("turn.id", "turn")]),
        # Native 0.167.0/0.177.4 repeats thread.id on this non-generation span.
        native_span("exec", None, "codex.exec",
                    [attr("thread.id", 1), attr("thread.id", 2)]),
    ]
    if include_run_turn:
        spans.append(native_span(
            "turn", "session-task", "run_turn",
            [attr("conversation.id", "session"), attr("turn.id", "turn")],
        ))
    return otlp(*spans)


def test_native_shape_maps_actual_attributes_and_ancestor_identity():
    observations, excluded = otlp_observations(native_trace())
    assert excluded == 0
    assert len(observations) == 1
    item = observations[0]
    assert item.key == ("session", "turn", "a1")
    assert item.source == "otlp"
    assert item.model_provider == "openai"
    assert item.model == "gpt-6.3-astra"
    assert item.input_tokens == 100
    assert item.output_tokens == 20
    assert item.cached_input_tokens == 10
    assert item.cache_write_input_tokens == 0
    assert item.reasoning_output_tokens == 3


def test_native_missing_provider_is_excluded_not_rejected():
    result = reconcile([], native_trace(provider=None))
    assert result["observations"] == []
    assert result["excluded_without_proven_identity"] == 1
    assert result["excluded_with_incomplete_breakdown"] == 0


def test_native_without_attempt_cannot_reconcile_a_known_hook_attempt():
    result = reconcile([hook(attempt="a1")], native_trace(attempt=None))
    assert [item.source for item in result["observations"]] == ["hook"]
    assert result["conflicts"] == []
    assert result["excluded_without_proven_identity"] == 1
    assert result["eligible_total_input_tokens"] == 100


def test_native_matching_attempt_is_one_observation_and_conflict_quarantines():
    matched = reconcile([hook(attempt="a1")], native_trace(attempt="a1"))
    assert [item.source for item in matched["observations"]] == ["hook"]
    assert matched["conflicts"] == []
    assert matched["excluded_without_proven_identity"] == 0
    assert matched["eligible_total_input_tokens"] == 100
    conflict = reconcile([hook(attempt="a1")], native_trace(attempt="a1", cached=9))
    assert conflict["observations"] == []
    assert conflict["conflicts"] == [("session", "turn", "a1")]
    assert conflict["conflict_identity_kinds"] == ["attempt"]
    assert conflict["eligible_total_input_tokens"] == 0


def test_native_correlation_uses_codex_sampling_child_when_run_turn_is_absent():
    observations, excluded = otlp_observations(native_trace(include_run_turn=False))
    assert excluded == 0
    assert [item.key for item in observations] == [("session", "turn", "a1")]


def test_native_unrelated_model_span_is_not_used_for_correlation():
    payload = native_trace()
    payload["resourceSpans"][0]["scopeSpans"][0]["spans"].append({
        "traceId": "native-trace", "spanId": "unrelated", "name": "get_model_info",
        "attributes": [attr("model", "wrong-model")],
    })
    observations, _ = otlp_observations(payload)
    assert observations[0].model == "gpt-6.3-astra"


def test_native_duplicate_irrelevant_attribute_is_ignored_on_generation_span():
    payload = native_trace()
    usage_span = payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    usage_span["attributes"] += [attr("thread.id", 5), attr("thread.id", 6)]
    observations, excluded = otlp_observations(payload)
    assert excluded == 0
    assert len(observations) == 1


def test_native_duplicate_relevant_attribute_on_generation_span_still_fails():
    payload = native_trace()
    usage_span = payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    usage_span["attributes"].append(attr("gen_ai.usage.cache_read.input_tokens", 10))
    with pytest.raises(ValueError, match="ambiguous"):
        otlp_observations(payload)


def test_native_and_preview_usage_names_must_agree_when_both_are_present():
    item = span()
    item["attributes"] += [
        attr("gen_ai.usage.cache_read.input_tokens", 10),
        attr("gen_ai.usage.cache_write.input_tokens", 0),
        attr("codex.usage.reasoning_output_tokens", 3),
    ]
    observations, _ = otlp_observations(otlp(item))
    assert len(observations) == 1
    conflicting = span()
    conflicting["attributes"].append(attr("codex.usage.reasoning_output_tokens", 4))
    with pytest.raises(ValueError, match="conflicting_otlp_usage_attributes"):
        otlp_observations(otlp(conflicting))


def test_native_conflicting_ancestor_identity_is_not_guessed():
    payload = native_trace()
    for item in payload["resourceSpans"][0]["scopeSpans"][0]["spans"]:
        if item["name"] == "codex.sampling":
            item["attributes"] = [
                {"key": "conversation.id", "value": {"stringValue": "session"}},
                {"key": "turn.id", "value": {"stringValue": "other-turn"}},
            ]
    with pytest.raises(ValueError, match="ambiguous_span_identity"):
        otlp_observations(payload)


def test_native_conflicting_duplicate_identity_attribute_on_ancestor_fails():
    payload = native_trace()
    try_span = payload["resourceSpans"][0]["scopeSpans"][0]["spans"][2]
    try_span["attributes"].append(attr("model", "other-model"))
    with pytest.raises(ValueError, match="ambiguous"):
        otlp_observations(payload)


def test_native_unexpected_identity_keys_on_observed_ancestors_are_ignored():
    payload = native_trace(attempt=None, provider=None)
    for item in payload["resourceSpans"][0]["scopeSpans"][0]["spans"]:
        if item["name"] == "run_turn":
            item["attributes"] += [attr("codex.attempt.id", "a1"),
                                   attr("gen_ai.provider.name", "openai")]
    observations, excluded = otlp_observations(payload)
    assert observations == []
    assert excluded == 1


def test_native_unknown_ancestor_role_cannot_supply_identity():
    payload = native_trace(attempt=None, provider=None)
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    usage_span = spans[0]
    usage_span["parentSpanId"] = "mystery"
    spans.append(native_span(
        "mystery", "recv", "mystery_parent",
        [attr("codex.attempt.id", "a1"), attr("gen_ai.provider.name", "openai"),
         attr("conversation.id", "other-session"), attr("turn_id", "turn"),
         attr("model", "wrong-model")],
    ))
    observations, excluded = otlp_observations(payload)
    assert observations == []
    assert excluded == 1


def test_native_duplicate_span_identity_with_different_records_fails():
    payload = native_trace()
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    duplicate = copy.deepcopy(spans[0])
    duplicate["attributes"].append(attr("codex.attempt.id", "a2"))
    spans.append(duplicate)
    with pytest.raises(ValueError, match="ambiguous_otlp_span_identity"):
        otlp_observations(payload)


def test_native_equal_duplicate_span_records_reconcile_once():
    payload = native_trace()
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    spans.append(copy.deepcopy(spans[0]))
    result = reconcile([], payload)
    assert [item.source for item in result["observations"]] == ["otlp"]
    assert result["conflicts"] == []
    assert result["eligible_total_input_tokens"] == 100


def test_hook_with_unresolved_provider_is_excluded_without_dropping_batch():
    unresolved = hook(attempt="a1")
    unresolved["model_provider"] = None
    assert hook_observation(unresolved) is None
    result = reconcile([unresolved, hook(attempt="a2")], otlp())
    assert [item.key for item in result["observations"]] == [("session", "turn", "a2")]
    assert result["excluded_without_proven_identity"] == 1
    assert result["excluded_with_incomplete_breakdown"] == 0
    assert result["eligible_total_input_tokens"] == 100


@pytest.mark.parametrize("field", ["input_tokens", "output_tokens"])
def test_hook_missing_required_total_is_incomplete_without_dropping_batch(field):
    incomplete = hook(attempt="a1")
    incomplete["usage"][field] = None
    assert hook_observation(incomplete) is None
    result = reconcile([incomplete, hook(attempt="a2")], otlp())
    assert [item.key for item in result["observations"]] == [("session", "turn", "a2")]
    assert result["excluded_with_incomplete_breakdown"] == 1
    assert result["excluded_without_proven_identity"] == 0
    assert result["eligible_total_input_tokens"] == 100


def test_native_codex_sampling_ancestor_is_not_a_substitute_for_observed_child():
    payload = native_trace(include_run_turn=False)
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    for item in spans:
        if item["name"] == "codex.sampling":
            item.pop("parentSpanId", None)
        if item["name"] == "run_sampling_request":
            item["parentSpanId"] = "sampling"
    observations, excluded = otlp_observations(payload)
    assert observations == []
    assert excluded == 1


def test_native_conflicting_duplicate_sampling_child_fails():
    payload = native_trace(include_run_turn=False)
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    sampling = next(item for item in spans if item["name"] == "codex.sampling")
    duplicate = copy.deepcopy(sampling)
    duplicate["parentSpanId"] = "unrelated"
    duplicate["attributes"] = [
        attr("conversation.id", "other-session"), attr("turn.id", "turn"),
    ]
    spans.append(duplicate)
    with pytest.raises(ValueError, match="ambiguous_otlp_span_identity"):
        otlp_observations(payload)


def test_native_sampling_child_without_span_identity_cannot_supply_session():
    payload = native_trace(include_run_turn=False)
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    for item in spans:
        if item["name"] == "codex.sampling":
            del item["spanId"]
    observations, excluded = otlp_observations(payload)
    assert observations == []
    assert excluded == 1


def test_native_conflicting_duplicate_run_turn_ancestor_fails():
    payload = native_trace()
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    run_turn = next(item for item in spans if item["name"] == "run_turn")
    duplicate = copy.deepcopy(run_turn)
    duplicate["attributes"] = [
        attr("conversation.id", "other-session"), attr("turn.id", "turn"),
    ]
    spans.append(duplicate)
    with pytest.raises(ValueError, match="ambiguous_otlp_span_identity"):
        otlp_observations(payload)


def test_legacy_span_local_model_is_not_redefined_by_generic_model_attribute():
    item = span()
    item["attributes"].append(attr("model", "generic-model"))
    observations, excluded = otlp_observations(otlp(item))
    assert excluded == 0
    assert [observation.model for observation in observations] == ["gpt-6.3-astra"]


def test_legacy_identity_contract_ignores_distinct_native_identity_aliases():
    item = span()
    item["attributes"] += [
        attr("conversation.id", "other-session"),
        attr("turn.id", "other-turn"),
        attr("turn_id", "third-turn"),
    ]
    observations, excluded = otlp_observations(otlp(item))
    assert excluded == 0
    assert [observation.key for observation in observations] == [("session", "turn", "a1")]


def test_legacy_identity_keys_must_have_nonempty_values_to_take_precedence():
    item = span()
    for attribute in item["attributes"]:
        if attribute["key"] == "codex.session.id":
            attribute["value"] = {"stringValue": ""}
    item["attributes"].append(attr("conversation.id", "native-session"))
    observations, excluded = otlp_observations(otlp(item))
    assert excluded == 0
    assert [observation.key for observation in observations] == [
        ("native-session", "turn", "a1")
    ]


def test_native_usage_span_local_aliases_must_agree_with_linked_sampling_child():
    payload = native_trace(include_run_turn=False, attempt=None, provider=None)
    usage_span = payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    usage_span["attributes"] += [
        attr("conversation.id", "session"),
        attr("turn.id", "other-turn"),
        attr("gen_ai.response.model", "gpt-6.3-astra"),
        attr("gen_ai.provider.name", "openai"),
        attr("codex.attempt.id", "a1"),
    ]
    with pytest.raises(ValueError, match="ambiguous_span_identity"):
        otlp_observations(payload)


def test_legacy_duplicate_spans_differing_only_in_discarded_text_are_accepted():
    first = span()
    first.update(traceId="legacy-trace", spanId="legacy-span")
    first["attributes"].append(attr("gen_ai.prompt", "PRIVATE-ONE"))
    duplicate = copy.deepcopy(first)
    for attribute in duplicate["attributes"]:
        if attribute["key"] == "gen_ai.prompt":
            attribute["value"] = {"stringValue": "PRIVATE-TWO"}
    result = reconcile([], otlp(first, duplicate))
    assert [observation.source for observation in result["observations"]] == ["otlp"]
    assert result["conflicts"] == []
    assert result["eligible_total_input_tokens"] == 100
    assert "PRIVATE" not in repr(result)


def test_legacy_complete_span_with_overlong_trace_is_still_accepted():
    item = span()
    item.update(traceId="deep-trace", spanId="s0", parentSpanId="s1")
    spans = [item]
    for index in range(1, 140):
        parent = {"traceId": "deep-trace", "spanId": f"s{index}", "name": "unrelated",
                  "attributes": [attr("sequence", index)]}
        if index < 139:
            parent["parentSpanId"] = f"s{index + 1}"
        spans.append(parent)
    observations, excluded = otlp_observations(otlp(*spans))
    assert excluded == 0
    assert [observation.key for observation in observations] == [("session", "turn", "a1")]


def set_conversation(payload, conversation):
    for item in payload["resourceSpans"][0]["scopeSpans"][0]["spans"]:
        for attribute in item["attributes"]:
            if attribute["key"] == "conversation.id":
                attribute["value"] = {"stringValue": conversation}
    return payload


def set_trace_identity(payload, trace, usage_span_id):
    for item in payload["resourceSpans"][0]["scopeSpans"][0]["spans"]:
        item["traceId"] = trace
        if item["name"] == "handle_responses":
            item["spanId"] = usage_span_id
    return payload


def test_authority_otlp_admits_native_span_without_attempt_or_provider():
    payload = native_trace(attempt=None, provider=None)
    result = reconcile([], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [item.source for item in result["observations"]] == ["otlp"]
    item = result["observations"][0]
    assert item.key == ("session", "turn", "otlp-record:12:native-trace:usage")
    assert item.model_provider == "openai"
    assert item.model == "gpt-6.3-astra"
    assert (item.input_tokens, item.output_tokens) == (100, 20)
    assert (item.cached_input_tokens, item.cache_write_input_tokens,
            item.reasoning_output_tokens) == (10, 0, 3)
    assert result["excluded_without_proven_identity"] == 0
    assert result["excluded_non_authoritative_source"] == 0
    assert result["eligible_total_input_tokens"] == 100

    baseline = reconcile([], payload)
    assert baseline["observations"] == []
    assert baseline["excluded_without_proven_identity"] == 1
    assert baseline["eligible_total_input_tokens"] == 0


def test_authority_hook_excludes_an_otherwise_agreeing_otlp_observation():
    result = reconcile([hook()], otlp(span()), authority={
        "session": SessionAuthority("hook"),
    })
    assert [item.source for item in result["observations"]] == ["hook"]
    assert result["conflicts"] == []
    assert result["excluded_non_authoritative_source"] == 1
    assert result["eligible_total_input_tokens"] == 100


def test_authority_hook_never_compares_the_otlp_usage():
    result = reconcile([hook()], otlp(span(cache=0)), authority={
        "session": SessionAuthority("hook"),
    })
    assert [item.source for item in result["observations"]] == ["hook"]
    assert result["conflicts"] == []
    assert result["excluded_non_authoritative_source"] == 1
    assert result["eligible_total_input_tokens"] == 100


def test_authority_otlp_excludes_hooks_and_keeps_otlp_usage():
    payload = native_trace(attempt=None, provider=None)
    result = reconcile([hook(cache=7), hook(attempt="a2")], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [item.source for item in result["observations"]] == ["otlp"]
    assert result["observations"][0].cached_input_tokens == 10
    assert result["conflicts"] == []
    assert result["excluded_non_authoritative_source"] == 2
    assert result["eligible_total_input_tokens"] == 100


def test_authority_does_not_fall_back_to_the_other_source():
    hook_only = reconcile([hook()], otlp(), authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert hook_only["observations"] == []
    assert hook_only["excluded_non_authoritative_source"] == 1
    assert hook_only["eligible_total_input_tokens"] == 0

    otlp_only = reconcile([], otlp(span()), authority={
        "session": SessionAuthority("hook"),
    })
    assert otlp_only["observations"] == []
    assert otlp_only["excluded_non_authoritative_source"] == 1
    assert otlp_only["eligible_total_input_tokens"] == 0


def test_authority_is_scoped_to_the_declared_session():
    payload = set_conversation(native_trace(attempt=None, provider=None), "native-session")
    payload["resourceSpans"][0]["scopeSpans"][0]["spans"].append(span(attempt="a1"))
    result = reconcile([hook()], payload, authority={
        "native-session": SessionAuthority("otlp", "openai"),
    })
    keys = sorted((item.source, item.key) for item in result["observations"])
    assert keys == [
        ("hook", ("session", "turn", "a1")),
        ("otlp", ("native-session", "turn", "otlp-record:12:native-trace:usage")),
    ]
    assert result["excluded_non_authoritative_source"] == 0
    assert result["eligible_total_input_tokens"] == 200


def test_authority_otlp_keeps_explicit_attempt_identity_without_record_ids():
    accepted = reconcile([], otlp(span()))
    assert len(accepted["observations"]) == 1
    result = reconcile([], otlp(span()), authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [item.key for item in result["observations"]] == [("session", "turn", "a1")]
    assert result["eligible_total_input_tokens"] == 100
    assert result["excluded_without_proven_identity"] == 0


def test_authority_otlp_attemptless_legacy_record_requires_native_chain():
    item = span()
    item["attributes"] = [
        attribute for attribute in item["attributes"]
        if attribute["key"] not in {"codex.attempt.id", "gen_ai.provider.name"}
    ]
    excluded = reconcile([], otlp(item), authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert excluded["observations"] == []
    assert excluded["excluded_without_proven_identity"] == 1
    assert excluded["quarantined_authoritative_sessions"] == []

    item.update(traceId="trace-x", spanId="span-y")
    without_chain = reconcile([], otlp(item), authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert without_chain["observations"] == []
    assert without_chain["excluded_without_proven_identity"] == 1
    assert without_chain["quarantined_authoritative_sessions"] == []
    assert without_chain["eligible_total_input_tokens"] == 0


def test_authority_otlp_equal_duplicate_record_is_counted_once_but_distinct_spans_twice():
    payload = native_trace(attempt=None, provider=None)
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    spans.append(copy.deepcopy(spans[0]))
    duplicate = reconcile([], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert len(duplicate["observations"]) == 1
    assert duplicate["eligible_total_input_tokens"] == 100

    second = copy.deepcopy(spans[0])
    second["spanId"] = "usage2"
    spans.append(second)
    distinct = reconcile([], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [item.key[2] for item in distinct["observations"]] == [
        "otlp-record:12:native-trace:usage", "otlp-record:12:native-trace:usage2",
    ]
    assert distinct["eligible_total_input_tokens"] == 200
    assert distinct["eligible_total_output_tokens"] == 40


def test_authority_otlp_record_key_is_unambiguous_for_delimiter_values():
    first = set_trace_identity(native_trace(attempt=None, provider=None), "a:b", "c")
    second = set_trace_identity(native_trace(attempt=None, provider=None), "a", "b:c")
    spans = (first["resourceSpans"][0]["scopeSpans"][0]["spans"]
             + second["resourceSpans"][0]["scopeSpans"][0]["spans"])
    result = reconcile([], otlp(*spans), authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert len(result["observations"]) == 2
    assert result["eligible_total_input_tokens"] == 200
    assert result["conflicts"] == []
    assert sorted(item.key[2] for item in result["observations"]) == [
        "otlp-record:1:a:b:c", "otlp-record:3:a:b:c",
    ]


def test_authority_otlp_separates_equal_text_identity_kinds():
    payload = native_trace(attempt=None, provider=None)
    text = "otlp-record:12:native-trace:usage"
    payload["resourceSpans"][0]["scopeSpans"][0]["spans"].append(span(attempt=text))
    result = reconcile([], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert result["conflicts"] == []
    assert sorted((item.identity_kind, item.key[2]) for item in result["observations"]) == [
        ("attempt", text), ("otlp-record", text),
    ]
    assert result["eligible_total_input_tokens"] == 200


def test_authority_otlp_equal_text_identity_kinds_do_not_conflict_on_divergent_usage():
    payload = native_trace(attempt=None, provider=None)
    text = "otlp-record:12:native-trace:usage"
    payload["resourceSpans"][0]["scopeSpans"][0]["spans"].append(
        span(attempt=text, cache=9)
    )
    result = reconcile([], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert result["conflicts"] == []
    assert len(result["observations"]) == 2
    assert sorted(item.cached_input_tokens for item in result["observations"]) == [9, 10]
    assert result["eligible_total_input_tokens"] == 200


def test_authority_otlp_divergent_fallback_record_is_conflict():
    payload = native_trace(attempt=None, provider=None)
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    duplicate = copy.deepcopy(spans[0])
    for attribute in duplicate["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "9"}
    spans.append(duplicate)
    result = reconcile([], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert result["observations"] == []
    assert result["conflicts"] == [("session", "turn", "otlp-record:12:native-trace:usage")]
    assert result["conflict_identity_kinds"] == ["otlp-record"]
    assert result["eligible_total_input_tokens"] == 0
    assert result["quarantined_authoritative_sessions"] == []


def test_authority_otlp_keeps_attempt_level_dedup_and_conflict():
    first = span(attempt="a1")
    first.update(traceId="trace-1", spanId="span-1")
    second = span(attempt="a1")
    second.update(traceId="trace-2", spanId="span-2")
    duplicate = reconcile([], otlp(first, second), authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [item.key for item in duplicate["observations"]] == [("session", "turn", "a1")]
    assert [item.identity_kind for item in duplicate["observations"]] == ["attempt"]
    assert duplicate["eligible_total_input_tokens"] == 100

    conflicting = span(attempt="a1", cache=9)
    conflicting.update(traceId="trace-2", spanId="span-2")
    conflict = reconcile([], otlp(first, conflicting), authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert conflict["observations"] == []
    assert conflict["conflicts"] == [("session", "turn", "a1")]
    assert conflict["conflict_identity_kinds"] == ["attempt"]
    assert conflict["eligible_total_input_tokens"] == 0


def test_authority_otlp_accepts_an_agreeing_explicit_provider():
    matching = native_trace(attempt=None, provider="openai")
    accepted = reconcile([], matching, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [item.model_provider for item in accepted["observations"]] == ["openai"]
    assert accepted["quarantined_authoritative_sessions"] == []


def test_authority_provider_conflict_quarantines_only_the_affected_session():
    matching = native_trace(attempt=None, provider="openai")
    conflicting = span(attempt="a2", provider="deepseek")
    conflicting.update(traceId="trace-2", spanId="span-2")
    matching["resourceSpans"][0]["scopeSpans"][0]["spans"].append(conflicting)
    unrelated = hook(attempt="b1")
    unrelated["native_session_id"] = "unrelated"
    result = reconcile([unrelated], matching, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("hook", ("unrelated", "turn", "b1")),
    ]
    assert result["quarantined_authoritative_sessions"] == ["session"]
    assert result["conflicts"] == []
    assert result["excluded_without_proven_identity"] == 0
    assert result["excluded_with_quarantined_session"] == 2
    assert result["excluded_non_authoritative_source"] == 0
    assert result["eligible_total_input_tokens"] == 100


def test_authority_token_validation_failure_quarantines_only_its_session():
    payload = native_trace(attempt=None, provider=None)
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    valid_copy = copy.deepcopy(spans[0])
    valid_copy["spanId"] = "usage-valid"
    spans.append(valid_copy)
    for attribute in spans[0]["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "101"}
    unrelated = hook(attempt="b1")
    unrelated["native_session_id"] = "unrelated"
    result = reconcile([unrelated], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("hook", ("unrelated", "turn", "b1")),
    ]
    assert result["quarantined_authoritative_sessions"] == ["session"]
    assert result["conflicts"] == []
    assert result["excluded_without_proven_identity"] == 0
    assert result["excluded_with_quarantined_session"] == 2
    assert result["excluded_non_authoritative_source"] == 0
    assert result["eligible_total_input_tokens"] == 100


def test_authority_invalid_counter_quarantines_only_its_session():
    payload = native_trace(attempt=None, provider=None)
    for attribute in payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "-1"}
    unrelated = hook(attempt="b1")
    unrelated["native_session_id"] = "unrelated"
    result = reconcile([unrelated], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("hook", ("unrelated", "turn", "b1")),
    ]
    assert result["quarantined_authoritative_sessions"] == ["session"]
    assert result["excluded_with_quarantined_session"] == 1
    assert result["excluded_without_proven_identity"] == 0
    assert result["eligible_total_input_tokens"] == 100

    with pytest.raises(ValueError, match="invalid_otlp_int"):
        reconcile([], payload)


def test_authority_conflicting_counter_aliases_quarantine_only_its_session():
    payload = native_trace(attempt=None, provider=None)
    usage_span = payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    usage_span["attributes"].append(attr("gen_ai.usage.input_tokens.cache_read", 9))
    unrelated = hook(attempt="b1")
    unrelated["native_session_id"] = "unrelated"
    result = reconcile([unrelated], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("hook", ("unrelated", "turn", "b1")),
    ]
    assert result["quarantined_authoritative_sessions"] == ["session"]
    assert result["excluded_with_quarantined_session"] == 1
    assert result["eligible_total_input_tokens"] == 100

    with pytest.raises(ValueError, match="conflicting_otlp_usage_attributes"):
        reconcile([], payload)


def test_authority_overlong_attempt_identity_excludes_only_that_span():
    invalid = span(attempt="x" * 129)
    valid = span(attempt="a1")
    result = reconcile([], otlp(invalid, valid), authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [item.key for item in result["observations"]] == [("session", "turn", "a1")]
    assert result["excluded_without_proven_identity"] == 1
    assert result["excluded_with_quarantined_session"] == 0
    assert result["quarantined_authoritative_sessions"] == []
    assert result["eligible_total_input_tokens"] == 100


def test_authority_overlong_identity_precedes_counter_and_provider_quarantine():
    invalid = span(attempt="x" * 129, provider="deepseek")
    invalid["attributes"].append(attr("gen_ai.usage.cache_read.input_tokens", 9))
    valid = span(attempt="a1")
    result = reconcile([], otlp(invalid, valid), authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [item.key for item in result["observations"]] == [("session", "turn", "a1")]
    assert result["excluded_without_proven_identity"] == 1
    assert result["excluded_with_quarantined_session"] == 0
    assert result["quarantined_authoritative_sessions"] == []
    assert result["eligible_total_input_tokens"] == 100


def test_authority_huge_counter_digits_quarantine_only_its_session():
    payload = native_trace(attempt=None, provider=None)
    for attribute in payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "9" * 5000}
    unrelated = hook(attempt="b1")
    unrelated["native_session_id"] = "unrelated"
    result = reconcile([unrelated], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("hook", ("unrelated", "turn", "b1")),
    ]
    assert result["quarantined_authoritative_sessions"] == ["session"]
    assert result["excluded_with_quarantined_session"] == 1
    assert result["eligible_total_input_tokens"] == 100
    with _int_digit_limit():
        with pytest.raises(ValueError, match="invalid_otlp_int"):
            reconcile([], payload)


def test_authority_duplicate_usage_counter_key_quarantines_only_its_session():
    payload = native_trace(attempt=None, provider=None)
    usage_span = payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    usage_span["attributes"].append(attr("gen_ai.usage.cache_read.input_tokens", 10))
    unrelated = hook(attempt="b1")
    unrelated["native_session_id"] = "unrelated"
    result = reconcile([unrelated], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("hook", ("unrelated", "turn", "b1")),
    ]
    assert result["quarantined_authoritative_sessions"] == ["session"]
    assert result["excluded_with_quarantined_session"] == 1
    assert result["eligible_total_input_tokens"] == 100
    with pytest.raises(ValueError, match="ambiguous_otlp_attribute"):
        reconcile([], payload)


def test_authority_counter_error_with_missing_turn_quarantines_declared_session():
    payload = native_trace(attempt=None, provider=None)
    for item in payload["resourceSpans"][0]["scopeSpans"][0]["spans"]:
        item["attributes"] = [
            attribute for attribute in item["attributes"]
            if attribute["key"] not in {"turn_id", "turn.id", "codex.turn.id"}
        ]
    for attribute in payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "-1"}
    unrelated = hook(attempt="b1")
    unrelated["native_session_id"] = "unrelated"
    result = reconcile([unrelated], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("hook", ("unrelated", "turn", "b1")),
    ]
    assert result["quarantined_authoritative_sessions"] == ["session"]
    assert result["excluded_with_quarantined_session"] == 1
    assert result["eligible_total_input_tokens"] == 100

    plain = native_trace(attempt=None, provider=None)
    for item in plain["resourceSpans"][0]["scopeSpans"][0]["spans"]:
        item["attributes"] = [
            attribute for attribute in item["attributes"]
            if attribute["key"] not in {"turn_id", "turn.id", "codex.turn.id"}
        ]
    excluded = reconcile([], plain, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert excluded["observations"] == []
    assert excluded["excluded_without_proven_identity"] == 1
    assert excluded["quarantined_authoritative_sessions"] == []


def test_authority_incomplete_breakdown_is_excluded_before_partition_check():
    payload = native_trace(attempt=None, provider=None)
    usage_span = payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    usage_span["attributes"] = [
        attribute for attribute in usage_span["attributes"]
        if attribute["key"] != "gen_ai.usage.cache_write.input_tokens"
    ]
    for attribute in usage_span["attributes"]:
        if attribute["key"] == "codex.usage.reasoning_output_tokens":
            attribute["value"] = {"intValue": "21"}
    result = reconcile([], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert result["observations"] == []
    assert result["excluded_with_incomplete_breakdown"] == 1
    assert result["excluded_with_quarantined_session"] == 0
    assert result["quarantined_authoritative_sessions"] == []


def test_authority_chainless_local_overlong_identity_skips_only_span():
    usage_attributes = [
        attr("gen_ai.usage.input_tokens", 100),
        attr("gen_ai.usage.output_tokens", 20),
        attr("gen_ai.usage.cache_read.input_tokens", -1),
        attr("conversation.id", "session"),
        attr("codex.attempt.id", "x" * 129),
    ]
    invalid = {"name": "handle_responses", "attributes": usage_attributes}
    valid = span(attempt="a1")
    result = reconcile([], otlp(invalid, valid), authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [item.key for item in result["observations"]] == [("session", "turn", "a1")]
    assert result["excluded_without_proven_identity"] == 1
    assert result["excluded_with_quarantined_session"] == 0
    assert result["quarantined_authoritative_sessions"] == []

    missing_identity = copy.deepcopy(invalid)
    missing_identity["attributes"] = [
        attribute for attribute in missing_identity["attributes"]
        if attribute["key"] != "codex.attempt.id"
    ]
    quarantined = reconcile([], otlp(missing_identity, valid), authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert quarantined["observations"] == []
    assert quarantined["quarantined_authoritative_sessions"] == ["session"]
    assert quarantined["excluded_with_quarantined_session"] == 2


def test_authority_excludes_otlp_session_hook_before_token_validation():
    invalid_hook = hook(attempt="a1")
    invalid_hook["usage"]["reasoning_output_tokens"] = 21
    unrelated = hook(attempt="b1")
    unrelated["native_session_id"] = "unrelated"
    result = reconcile([invalid_hook, unrelated], otlp(), authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("hook", ("unrelated", "turn", "b1")),
    ]
    assert result["excluded_non_authoritative_source"] == 1
    assert result["excluded_without_proven_identity"] == 0
    assert result["excluded_with_incomplete_breakdown"] == 0
    assert result["eligible_total_input_tokens"] == 100


def test_authority_hook_excludes_otlp_usage_validation_failures():
    owner = hook(attempt="a1")
    authority = {"session": SessionAuthority("hook")}
    invalid_partition = span(attempt="a1", cache=101)
    result = reconcile([owner], otlp(invalid_partition), authority=authority)
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("hook", ("session", "turn", "a1")),
    ]
    assert result["excluded_non_authoritative_source"] == 1
    assert result["excluded_with_quarantined_session"] == 0
    assert result["quarantined_authoritative_sessions"] == []
    assert result["eligible_total_input_tokens"] == 100

    invalid_parse = span(attempt="a1")
    for attribute in invalid_parse["attributes"]:
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read":
            attribute["value"] = {"intValue": "-1"}
    parsed = reconcile([owner], otlp(invalid_parse), authority=authority)
    assert [(item.source, item.key) for item in parsed["observations"]] == [
        ("hook", ("session", "turn", "a1")),
    ]
    assert parsed["excluded_non_authoritative_source"] == 1
    assert parsed["quarantined_authoritative_sessions"] == []


def test_authority_missing_turn_range_or_partition_failure_quarantines():
    for value in ("9007199254740992", "101"):
        payload = native_trace(attempt=None, provider=None)
        for item in payload["resourceSpans"][0]["scopeSpans"][0]["spans"]:
            item["attributes"] = [
                attribute for attribute in item["attributes"]
                if attribute["key"] not in {"turn_id", "turn.id", "codex.turn.id"}
            ]
        for attribute in payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["attributes"]:
            if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
                attribute["value"] = {"intValue": value}
        result = reconcile([], payload, authority={
            "session": SessionAuthority("otlp", "openai"),
        })
        assert result["observations"] == []
        assert result["quarantined_authoritative_sessions"] == ["session"]
        assert result["excluded_with_quarantined_session"] == 1


def test_authority_huge_python_int_counter_quarantines_only_its_session():
    payload = native_trace(attempt=None, provider=None)
    for attribute in payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": 10 ** 5000}
    unrelated = hook(attempt="b1")
    unrelated["native_session_id"] = "unrelated"
    result = reconcile([unrelated], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("hook", ("unrelated", "turn", "b1")),
    ]
    assert result["quarantined_authoritative_sessions"] == ["session"]
    assert result["excluded_with_quarantined_session"] == 1
    assert result["eligible_total_input_tokens"] == 100
    with _int_digit_limit():
        with pytest.raises(ValueError, match="invalid_otlp_int"):
            reconcile([], payload)


def test_duplicate_span_usage_disagreement_is_conflict_in_default_mode():
    payload = native_trace()
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    duplicate = copy.deepcopy(spans[0])
    for attribute in duplicate["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "9"}
    spans.append(duplicate)
    result = reconcile([], payload)
    assert result["observations"] == []
    assert result["conflicts"] == [("session", "turn", "a1")]
    assert result["conflict_identity_kinds"] == ["attempt"]
    assert result["eligible_total_input_tokens"] == 0


def test_authority_provider_contradiction_precedes_incomplete_link_exclusion():
    payload = native_trace(attempt=None, provider="deepseek")
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    for item in spans:
        item["attributes"] = [
            attribute for attribute in item["attributes"]
            if attribute["key"] not in {"turn_id", "turn.id", "codex.turn.id", "model"}
        ]
    spans.append(span(attempt="a1"))
    result = reconcile([], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert result["observations"] == []
    assert result["quarantined_authoritative_sessions"] == ["session"]
    assert result["excluded_with_quarantined_session"] == 2


def test_authority_validates_usage_before_identity_only_skips():
    for value in ("101", "9007199254740992"):
        payload = native_trace(attempt=None, provider=None)
        spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
        for item in spans:
            item["traceId"] = "t" * 129
        for attribute in spans[0]["attributes"]:
            if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
                attribute["value"] = {"intValue": value}
        result = reconcile([], payload, authority={
            "session": SessionAuthority("otlp", "openai"),
        })
        assert result["observations"] == []
        assert result["quarantined_authoritative_sessions"] == ["session"]
        assert result["excluded_with_quarantined_session"] == 1

    legacy = span(attempt="a1")
    legacy["attributes"] = [
        attribute for attribute in legacy["attributes"]
        if attribute["key"] not in {"codex.attempt.id", "gen_ai.provider.name"}
    ]
    for attribute in legacy["attributes"]:
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read":
            attribute["value"] = {"intValue": "101"}
    result = reconcile([], otlp(legacy, span(attempt="b1")), authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert result["observations"] == []
    assert result["quarantined_authoritative_sessions"] == ["session"]
    assert result["excluded_with_quarantined_session"] == 2


def test_undeclared_chainless_ambiguous_local_aliases_still_exclude_identity():
    base_attributes = [
        attr("gen_ai.usage.input_tokens", 100),
        attr("gen_ai.usage.output_tokens", 20),
        attr("gen_ai.usage.cache_read.input_tokens", 10),
        attr("gen_ai.usage.cache_write.input_tokens", 0),
        attr("codex.usage.reasoning_output_tokens", 3),
    ]
    for extra in (
        [attr("conversation.id", "session"), attr("turn.id", "one"),
         attr("turn_id", "two")],
        [attr("conversation.id", "session"), attr("codex.session.id", "other"),
         attr("turn.id", "turn")],
    ):
        chainless = {"name": "handle_responses", "attributes": base_attributes + extra}
        result = reconcile([hook(attempt="a1")], otlp(chainless))
        assert [(item.source, item.key) for item in result["observations"]] == [
            ("hook", ("session", "turn", "a1")),
        ]
        assert result["excluded_without_proven_identity"] == 1
        assert result["eligible_total_input_tokens"] == 100


def test_authority_chainless_local_provider_conflict_quarantines_session():
    chainless = {
        "name": "handle_responses",
        "attributes": [
            attr("gen_ai.usage.input_tokens", 100),
            attr("gen_ai.usage.output_tokens", 20),
            attr("gen_ai.usage.cache_read.input_tokens", 10),
            attr("gen_ai.usage.cache_write.input_tokens", 0),
            attr("codex.usage.reasoning_output_tokens", 3),
            attr("conversation.id", "session"),
            attr("gen_ai.provider.name", "deepseek"),
        ],
    }
    result = reconcile([], otlp(chainless, span(attempt="a1")), authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert result["observations"] == []
    assert result["quarantined_authoritative_sessions"] == ["session"]
    assert result["excluded_with_quarantined_session"] == 2


def test_incomplete_duplicate_still_conflicts_on_shared_counter():
    payload = native_trace(attempt=None, provider=None)
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    incomplete = copy.deepcopy(spans[0])
    incomplete["attributes"] = [
        attribute for attribute in incomplete["attributes"]
        if attribute["key"] != "gen_ai.usage.cache_write.input_tokens"
    ]
    for attribute in incomplete["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "9"}
    spans.append(incomplete)
    result = reconcile([], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert result["observations"] == []
    assert result["conflicts"] == [("session", "turn", "otlp-record:12:native-trace:usage")]
    assert result["conflict_identity_kinds"] == ["otlp-record"]
    assert result["eligible_total_input_tokens"] == 0


def test_incomplete_duplicate_without_shared_counter_contradiction_is_dropped():
    payload = native_trace(attempt=None, provider=None)
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    incomplete = copy.deepcopy(spans[0])
    incomplete["attributes"] = [
        attribute for attribute in incomplete["attributes"]
        if attribute["key"] != "gen_ai.usage.cache_write.input_tokens"
    ]
    spans.append(incomplete)
    result = reconcile([], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert len(result["observations"]) == 1
    assert result["conflicts"] == []
    assert result["excluded_with_incomplete_breakdown"] == 1
    assert result["eligible_total_input_tokens"] == 100


def test_default_attempt_path_incomplete_duplicate_conflict():
    payload = native_trace()
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    incomplete = copy.deepcopy(spans[0])
    incomplete["attributes"] = [
        attribute for attribute in incomplete["attributes"]
        if attribute["key"] != "gen_ai.usage.cache_write.input_tokens"
    ]
    for attribute in incomplete["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "9"}
    spans.append(incomplete)
    result = reconcile([], payload)
    assert result["observations"] == []
    assert result["conflicts"] == [("session", "turn", "a1")]
    assert result["conflict_identity_kinds"] == ["attempt"]
    assert result["eligible_total_input_tokens"] == 0


def test_distinct_attempt_record_incomplete_does_not_conflict_with_complete():
    complete = span(attempt="a1")
    complete.update(traceId="trace-complete", spanId="span-complete")
    incomplete = span(attempt="a1", cache=9)
    incomplete.update(traceId="trace-incomplete", spanId="span-incomplete")
    incomplete["attributes"] = [
        attribute for attribute in incomplete["attributes"]
        if attribute["key"] != "gen_ai.usage.input_tokens.cache_write"
    ]
    result = reconcile([], otlp(complete, incomplete))
    assert len(result["observations"]) == 1
    assert result["observations"][0].cached_input_tokens == 10
    assert result["conflicts"] == []
    assert result["excluded_with_incomplete_breakdown"] == 1
    assert result["eligible_total_input_tokens"] == 100


def test_incomplete_only_duplicate_claims_report_conflict_diagnostic():
    payload = native_trace(attempt=None, provider=None)
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    first = spans[0]
    first["attributes"] = [
        attribute for attribute in first["attributes"]
        if attribute["key"] != "gen_ai.usage.cache_write.input_tokens"
    ]
    for attribute in first["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "9"}
    second = copy.deepcopy(first)
    for attribute in second["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "10"}
    spans.append(second)
    result = reconcile([], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert result["observations"] == []
    assert result["conflicts"] == [("session", "turn", "otlp-record:12:native-trace:usage")]
    assert result["conflict_identity_kinds"] == ["otlp-record"]
    assert result["excluded_with_incomplete_breakdown"] == 2
    assert result["eligible_total_input_tokens"] == 0


def test_otlp_observations_counts_claim_conflict_removals():
    first = span(attempt="a1")
    first.update(traceId="trace-conflict", spanId="span-conflict")
    second = copy.deepcopy(first)
    for attribute in second["attributes"]:
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read":
            attribute["value"] = {"intValue": "9"}
    observations, excluded = otlp_observations(otlp(first, second))
    assert observations == []
    assert excluded == 2


def test_legacy_no_record_id_incomplete_duplicate_does_not_suppress_agreeing_hook():
    complete = span(attempt="a1")
    incomplete = span(attempt="a1", cache=9)
    incomplete["attributes"] = [
        attribute for attribute in incomplete["attributes"]
        if attribute["key"] != "gen_ai.usage.input_tokens.cache_write"
    ]
    result = reconcile([hook(attempt="a1")], otlp(complete, incomplete))
    assert len(result["observations"]) == 1
    assert result["observations"][0].source == "hook"
    assert result["conflicts"] == []
    assert result["excluded_with_incomplete_breakdown"] == 1
    assert result["eligible_total_input_tokens"] == 100


def test_partial_duplicate_claims_conflict_with_complete_copy():
    payload = native_trace(attempt=None, provider=None)
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    partial = copy.deepcopy(spans[0])
    partial["attributes"] = [
        attribute for attribute in partial["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    for attribute in partial["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "9"}
    spans.append(partial)
    result = reconcile([], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert result["observations"] == []
    assert result["conflicts"] == [("session", "turn", "otlp-record:12:native-trace:usage")]
    assert result["conflict_identity_kinds"] == ["otlp-record"]
    assert result["eligible_total_input_tokens"] == 0

    attempt_payload = native_trace()
    attempt_spans = attempt_payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    attempt_partial = copy.deepcopy(attempt_spans[0])
    attempt_partial["attributes"] = [
        attribute for attribute in attempt_partial["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    for attribute in attempt_partial["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "9"}
    attempt_spans.append(attempt_partial)
    attempt_result = reconcile([], attempt_payload)
    assert attempt_result["observations"] == []
    assert attempt_result["conflicts"] == [("session", "turn", "a1")]
    assert attempt_result["conflict_identity_kinds"] == ["attempt"]
    assert attempt_result["eligible_total_input_tokens"] == 0
    observations, excluded = otlp_observations(attempt_payload)
    assert observations == []
    assert excluded == 1


def test_partial_counter_error_uses_authority_before_missing_total_exit():
    def partial_payload():
        payload = native_trace(attempt=None, provider=None)
        usage = payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        usage["attributes"] = [
            attribute for attribute in usage["attributes"]
            if attribute["key"] != "gen_ai.usage.output_tokens"
        ]
        for attribute in usage["attributes"]:
            if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
                attribute["value"] = {"intValue": "-1"}
        return payload

    with pytest.raises(ValueError, match="invalid_otlp_int"):
        reconcile([], partial_payload())

    unrelated = hook(attempt="b1")
    unrelated["native_session_id"] = "unrelated"
    declared = reconcile([unrelated], partial_payload(), authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [(item.source, item.key) for item in declared["observations"]] == [
        ("hook", ("unrelated", "turn", "b1")),
    ]
    assert declared["quarantined_authoritative_sessions"] == ["session"]
    assert declared["excluded_with_quarantined_session"] == 1
    assert declared["eligible_total_input_tokens"] == 100

    owner = hook(attempt="a1")
    by_hook = reconcile([owner], partial_payload(), authority={
        "session": SessionAuthority("hook"),
    })
    assert [(item.source, item.key) for item in by_hook["observations"]] == [
        ("hook", ("session", "turn", "a1")),
    ]
    assert by_hook["excluded_non_authoritative_source"] == 1
    assert by_hook["quarantined_authoritative_sessions"] == []


def test_authority_partial_malformed_candidates_quarantine_declared_session():
    def assert_quarantined(partial):
        result = reconcile([], otlp(partial, span(attempt="b1")), authority={
            "session": SessionAuthority("otlp", "openai"),
        })
        assert result["observations"] == []
        assert result["quarantined_authoritative_sessions"] == ["session"]
        assert result["excluded_with_quarantined_session"] == 2

    provider_conflict = without_attribute(
        span(attempt="a1", provider="deepseek"), "gen_ai.usage.output_tokens")
    assert_quarantined(provider_conflict)

    duplicate_key = without_attribute(span(attempt="a1"), "gen_ai.usage.output_tokens")
    duplicate_attribute = next(
        attribute for attribute in duplicate_key["attributes"]
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read"
    )
    duplicate_key["attributes"].append(copy.deepcopy(duplicate_attribute))
    assert_quarantined(duplicate_key)

    conflicting_alias = without_attribute(span(attempt="a1"), "gen_ai.usage.output_tokens")
    conflicting_alias["attributes"].append(attr("gen_ai.usage.cache_read.input_tokens", 9))
    assert_quarantined(conflicting_alias)

    unsupported = without_attribute(span(attempt="a1"), "gen_ai.usage.output_tokens")
    for attribute in unsupported["attributes"]:
        if attribute["key"] == "gen_ai.usage.output_tokens.reasoning":
            attribute["value"] = {"boolValue": True}
    assert_quarantined(unsupported)


def test_partial_only_duplicate_claims_report_conflict():
    payload = native_trace(attempt=None, provider=None)
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    first = without_attribute(spans[0], "gen_ai.usage.output_tokens")
    second = copy.deepcopy(first)
    for attribute in second["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "9"}
    spans.append(second)
    result = reconcile([], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert result["observations"] == []
    assert result["conflicts"] == [("session", "turn", "otlp-record:12:native-trace:usage")]
    assert result["conflict_identity_kinds"] == ["otlp-record"]
    assert result["eligible_total_input_tokens"] == 0

    attempt_payload = native_trace()
    attempt_spans = attempt_payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    attempt_first = without_attribute(attempt_spans[0], "gen_ai.usage.output_tokens")
    attempt_second = copy.deepcopy(attempt_first)
    for attribute in attempt_second["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "9"}
    attempt_spans.append(attempt_second)
    attempt_result = reconcile([], attempt_payload)
    assert attempt_result["observations"] == []
    assert attempt_result["conflicts"] == [("session", "turn", "a1")]
    assert attempt_result["conflict_identity_kinds"] == ["attempt"]
    assert attempt_result["eligible_total_input_tokens"] == 0


def test_undeclared_partial_counter_ambiguities_are_ignored_with_hooks():
    duplicate = without_attribute(span(attempt="a1"), "gen_ai.usage.output_tokens")
    cache_attribute = next(
        attribute for attribute in duplicate["attributes"]
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read"
    )
    duplicate["attributes"].append(copy.deepcopy(cache_attribute))
    duplicate_result = reconcile([hook(attempt="b1")], otlp(duplicate))
    assert [(item.source, item.key) for item in duplicate_result["observations"]] == [
        ("hook", ("session", "turn", "b1")),
    ]
    assert duplicate_result["conflicts"] == []
    assert duplicate_result["quarantined_authoritative_sessions"] == []
    assert duplicate_result["excluded_with_quarantined_session"] == 0
    assert duplicate_result["excluded_without_proven_identity"] == 0

    conflicting_alias = without_attribute(
        span(attempt="a1"), "gen_ai.usage.output_tokens")
    conflicting_alias["attributes"].append(attr("gen_ai.usage.cache_read.input_tokens", 9))
    alias_result = reconcile([hook(attempt="b1")], otlp(conflicting_alias))
    assert [(item.source, item.key) for item in alias_result["observations"]] == [
        ("hook", ("session", "turn", "b1")),
    ]
    assert alias_result["conflicts"] == []
    assert alias_result["quarantined_authoritative_sessions"] == []

    invalid_scalar = without_attribute(
        span(attempt="a1"), "gen_ai.usage.output_tokens")
    for attribute in invalid_scalar["attributes"]:
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read":
            attribute["value"] = {"stringValue": "9"}
    scalar_result = reconcile([hook(attempt="b1")], otlp(invalid_scalar))
    assert [(item.source, item.key) for item in scalar_result["observations"]] == [
        ("hook", ("session", "turn", "b1")),
    ]
    assert scalar_result["conflicts"] == []
    assert scalar_result["quarantined_authoritative_sessions"] == []


def test_chainless_partial_missing_total_does_not_quarantine_session():
    chainless = {
        "name": "handle_responses",
        "attributes": [
            attr("gen_ai.usage.input_tokens", 100),
            attr("gen_ai.usage.cache_read.input_tokens", 10),
            attr("gen_ai.usage.cache_write.input_tokens", 0),
            attr("codex.usage.reasoning_output_tokens", 3),
            attr("conversation.id", "session"),
            attr("gen_ai.provider.name", "openai"),
        ],
    }
    result = reconcile([], otlp(chainless, span(attempt="a1")), authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert [item.key for item in result["observations"]] == [
        ("session", "turn", "a1"),
    ]
    assert result["excluded_without_proven_identity"] == 0
    assert result["excluded_with_quarantined_session"] == 0
    assert result["quarantined_authoritative_sessions"] == []

    invalid_chainless = copy.deepcopy(chainless)
    for attribute in invalid_chainless["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"stringValue": "9"}
    invalid_result = reconcile(
        [], otlp(invalid_chainless, span(attempt="a1")), authority={
            "session": SessionAuthority("otlp", "openai"),
        })
    assert invalid_result["observations"] == []
    assert invalid_result["quarantined_authoritative_sessions"] == ["session"]
    assert invalid_result["excluded_with_quarantined_session"] == 2


def test_partial_declared_invalid_scalar_quarantines_session():
    partial = without_attribute(span(attempt="a1"), "gen_ai.usage.output_tokens")
    for attribute in partial["attributes"]:
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read":
            attribute["value"] = {"stringValue": "9"}
    result = reconcile([], otlp(partial, span(attempt="b1")), authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert result["observations"] == []
    assert result["quarantined_authoritative_sessions"] == ["session"]
    assert result["excluded_with_quarantined_session"] == 2


def test_undeclared_partial_ambiguous_ownership_attribute_is_ignored():
    partial = without_attribute(span(attempt="a1"), "gen_ai.usage.output_tokens")
    provider_attribute = next(
        attribute for attribute in partial["attributes"]
        if attribute["key"] == "gen_ai.provider.name"
    )
    partial["attributes"].append(copy.deepcopy(provider_attribute))
    result = reconcile([hook(attempt="b1")], otlp(partial))
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("hook", ("session", "turn", "b1")),
    ]
    assert result["conflicts"] == []
    assert result["excluded_without_proven_identity"] == 1
    assert result["quarantined_authoritative_sessions"] == []

    unrelated_authority = {"other": SessionAuthority("otlp", "openai")}
    unrelated_result = reconcile(
        [hook(attempt="b1")], otlp(copy.deepcopy(partial)),
        authority=unrelated_authority)
    assert [(item.source, item.key) for item in unrelated_result["observations"]] == [
        ("hook", ("session", "turn", "b1")),
    ]
    assert unrelated_result["quarantined_authoritative_sessions"] == []

    with pytest.raises(ValueError, match="ambiguous_otlp_attribute"):
        reconcile([], otlp(copy.deepcopy(partial)), authority={
            "session": SessionAuthority("otlp", "openai"),
        })


def test_inherited_session_still_enforces_partial_ownership_ambiguity():
    payload = native_trace()
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    usage = spans[0]
    usage["attributes"] = [
        attribute for attribute in usage["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    provider_attribute = next(
        attribute for attribute in usage["attributes"]
        if attribute["key"] == "gen_ai.provider.name"
    )
    usage["attributes"].append(copy.deepcopy(provider_attribute))
    spans.append(span(attempt="b1"))
    with pytest.raises(ValueError, match="ambiguous_otlp_attribute"):
        reconcile([], payload, authority={
            "session": SessionAuthority("otlp", "openai"),
        })

    undeclared = native_trace()
    undeclared_usage = undeclared["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    undeclared_usage["attributes"] = [
        attribute for attribute in undeclared_usage["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    inherited_provider = next(
        attribute for attribute in undeclared_usage["attributes"]
        if attribute["key"] == "gen_ai.provider.name"
    )
    undeclared_usage["attributes"].append(copy.deepcopy(inherited_provider))
    result = reconcile([hook(attempt="b1")], undeclared)
    assert [item.source for item in result["observations"]] == ["hook"]
    assert result["excluded_without_proven_identity"] == 1
    assert result["quarantined_authoritative_sessions"] == []


def test_ambiguous_partial_owner_keeps_hard_parser_error_for_undeclared():
    partial = without_attribute(span(attempt="a1"), "gen_ai.usage.output_tokens")
    provider_attribute = next(
        attribute for attribute in partial["attributes"]
        if attribute["key"] == "gen_ai.provider.name"
    )
    partial["attributes"].append(copy.deepcopy(provider_attribute))
    for attribute in partial["attributes"]:
        if attribute["key"] == "gen_ai.usage.output_tokens.reasoning":
            attribute["value"] = {"intValue": "bad"}
    with pytest.raises(ValueError, match="invalid_otlp_int"):
        reconcile([hook(attempt="b1")], otlp(partial))


def test_breakdown_only_duplicate_conflicts_with_complete_copy():
    payload = native_trace(attempt=None, provider=None)
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    breakdown_only = copy.deepcopy(spans[0])
    breakdown_only["attributes"] = [
        attribute for attribute in breakdown_only["attributes"]
        if attribute["key"] not in {
            "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens",
        }
    ]
    for attribute in breakdown_only["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "9"}
    spans.append(breakdown_only)
    result = reconcile([], payload, authority={
        "session": SessionAuthority("otlp", "openai"),
    })
    assert result["observations"] == []
    assert result["conflicts"] == [("session", "turn", "otlp-record:12:native-trace:usage")]
    assert result["conflict_identity_kinds"] == ["otlp-record"]
    assert result["excluded_without_proven_identity"] == 0
    assert result["eligible_total_input_tokens"] == 0

    attempt_payload = native_trace()
    attempt_spans = attempt_payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    attempt_breakdown = copy.deepcopy(attempt_spans[0])
    attempt_breakdown["attributes"] = [
        attribute for attribute in attempt_breakdown["attributes"]
        if attribute["key"] not in {
            "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens",
        }
    ]
    for attribute in attempt_breakdown["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "9"}
    attempt_spans.append(attempt_breakdown)
    attempt_result = reconcile([], attempt_payload)
    assert attempt_result["observations"] == []
    assert attempt_result["conflicts"] == [("session", "turn", "a1")]
    assert attempt_result["conflict_identity_kinds"] == ["attempt"]
    assert attempt_result["excluded_without_proven_identity"] == 0
    assert attempt_result["eligible_total_input_tokens"] == 0


def test_breakdown_only_undeclared_attribution_ambiguity_counts_as_excluded():
    def ambiguous_payload():
        payload = native_trace(attempt=None, provider=None)
        usage = payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        usage["attributes"] = [
            attribute for attribute in usage["attributes"]
            if attribute["key"] not in {
                "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens",
            }
        ]
        usage["attributes"].append(attr("conversation.id", "other-session"))
        return payload

    result = reconcile([hook(attempt="a1")], ambiguous_payload())
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("hook", ("session", "turn", "a1")),
    ]
    assert result["conflicts"] == []
    assert result["excluded_without_proven_identity"] == 1
    assert result["quarantined_authoritative_sessions"] == []

    with pytest.raises(ValueError, match="ambiguous_span_identity"):
        reconcile([hook(attempt="a1")], ambiguous_payload(), authority={
            "other": SessionAuthority("otlp", "openai"),
        })
    with pytest.raises(ValueError, match="ambiguous_span_identity"):
        reconcile([hook(attempt="a1")], ambiguous_payload(), authority={
            "session": SessionAuthority("otlp", "openai"),
        })


def test_conflicting_linked_session_cannot_use_local_undeclared_fallback():
    payload = native_trace()
    usage = payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    usage["attributes"] = [
        attribute for attribute in usage["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    usage["attributes"].append(attr("conversation.id", "local-session"))

    result = reconcile([hook(attempt="a1")], copy.deepcopy(payload))
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("hook", ("session", "turn", "a1")),
    ]
    assert result["excluded_without_proven_identity"] == 1

    for declared in ("session", "local-session", "other"):
        with pytest.raises(ValueError, match="ambiguous_span_identity"):
            reconcile([], copy.deepcopy(payload), authority={
                declared: SessionAuthority("otlp", "openai"),
            })


def test_undeclared_partial_cyclic_parentage_does_not_abort_hooks():
    def cyclic_payload():
        payload = native_trace(attempt=None, provider=None)
        spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
        usage = spans[0]
        usage["attributes"] = [
            attribute for attribute in usage["attributes"]
            if attribute["key"] != "gen_ai.usage.output_tokens"
        ]
        for item in spans:
            if item.get("name") == "run_sampling_request":
                item["parentSpanId"] = item["spanId"]
        return payload

    result = reconcile([hook(attempt="a1")], cyclic_payload())
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("hook", ("session", "turn", "a1")),
    ]
    assert result["excluded_without_proven_identity"] == 1
    assert result["quarantined_authoritative_sessions"] == []

    with pytest.raises(ValueError, match="cyclic_otlp_parentage"):
        reconcile([], cyclic_payload(), authority={
            "session": SessionAuthority("otlp", "openai"),
        })
    unrelated = reconcile(
        [hook(attempt="a1")], cyclic_payload(),
        authority={"other": SessionAuthority("otlp", "openai")})
    assert [(item.source, item.key) for item in unrelated["observations"]] == [
        ("hook", ("session", "turn", "a1")),
    ]
    assert unrelated["excluded_without_proven_identity"] == 1


def test_cyclic_partial_ignores_unrelated_session_markers_without_a_permitted_link():
    for marker_name in ("unrelated_role", "run_turn", "codex.sampling"):
        payload = native_trace(attempt=None, provider=None)
        spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
        usage = spans[0]
        usage["attributes"] = [
            attribute for attribute in usage["attributes"]
            if attribute["key"] != "gen_ai.usage.output_tokens"
        ]
        usage["parentSpanId"] = usage["spanId"]
        spans.append({
            "traceId": usage["traceId"], "spanId": "unrelated-session-marker",
            "name": marker_name,
            "attributes": [attr("conversation.id", "session")],
        })
        result = reconcile(
            [hook(attempt="a1")], payload,
            authority={"session": SessionAuthority("hook")})
        assert [(item.source, item.key) for item in result["observations"]] == [
            ("hook", ("session", "turn", "a1")),
        ]
        assert result["excluded_without_proven_identity"] == 1
        assert result["quarantined_authoritative_sessions"] == []


def test_cyclic_partial_conflicting_linked_sessions_still_fail_closed():
    def payload(cycle):
        data = native_trace(attempt=None, provider=None)
        spans = data["resourceSpans"][0]["scopeSpans"][0]["spans"]
        usage = spans[0]
        usage["attributes"] = [
            attribute for attribute in usage["attributes"]
            if attribute["key"] != "gen_ai.usage.output_tokens"
        ]
        usage["attributes"].append(attr("conversation.id", "other-session"))
        if cycle:
            for item in spans:
                if item.get("name") == "run_sampling_request":
                    item["parentSpanId"] = item["spanId"]
        return data

    for cycle in (False, True):
        with pytest.raises(ValueError, match="ambiguous_span_identity"):
            reconcile([], payload(cycle), authority={
                "other": SessionAuthority("otlp", "openai"),
            })
        plain = reconcile([hook(attempt="a1")], payload(cycle))
        assert [(item.source, item.key) for item in plain["observations"]] == [
            ("hook", ("session", "turn", "a1")),
        ]
        assert plain["excluded_without_proven_identity"] == 1


def test_ambiguous_parent_only_fails_closed_when_role_could_fit_native_path():
    def payload(parent_name):
        usage = {
            "name": "handle_responses", "traceId": "ambiguous-parent-trace",
            "spanId": "usage", "parentSpanId": "conflict-parent",
            "attributes": [
                attr("gen_ai.usage.input_tokens", 100),
                attr("gen_ai.usage.cache_read.input_tokens", 10),
                attr("gen_ai.usage.cache_write.input_tokens", 0),
                attr("codex.usage.reasoning_output_tokens", 3),
            ],
        }
        parents = []
        for provider in ("openai", "deepseek"):
            parents.append({
                "name": parent_name, "traceId": "ambiguous-parent-trace",
                "spanId": "conflict-parent",
                "attributes": [attr("gen_ai.provider.name", provider)],
            })
        return otlp(usage, *parents)

    valid_other_hook = hook(attempt="a1")
    valid_other_hook["native_session_id"] = "other"
    declared = {"session": SessionAuthority("otlp", "openai")}
    irrelevant = reconcile([valid_other_hook], payload("unrelated_parent"), authority=declared)
    assert [(item.source, item.key) for item in irrelevant["observations"]] == [
        ("hook", ("other", "turn", "a1")),
    ]
    assert irrelevant["excluded_without_proven_identity"] == 1

    with pytest.raises(ValueError, match="ambiguous_otlp_span_identity"):
        reconcile([valid_other_hook], payload("receiving_stream"), authority=declared)


def test_turn_conflict_on_duplicate_run_turn_does_not_block_other_session():
    def payload(conflicting_session=False):
        data = native_trace(attempt=None, provider=None)
        spans = data["resourceSpans"][0]["scopeSpans"][0]["spans"]
        usage = spans[0]
        usage["attributes"] = [
            attribute for attribute in usage["attributes"]
            if attribute["key"] != "gen_ai.usage.output_tokens"
        ]
        original = next(item for item in spans if item.get("name") == "run_turn")
        duplicate = copy.deepcopy(original)
        for attribute in duplicate["attributes"]:
            if attribute["key"] == "turn.id":
                attribute["value"] = {"stringValue": "other-turn"}
            if conflicting_session and attribute["key"] == "conversation.id":
                attribute["value"] = {"stringValue": "other-session"}
        spans.append(duplicate)
        return data

    declared_hook = hook(attempt="a1")
    declared_hook["native_session_id"] = "declared-other"
    declared = {"declared-other": SessionAuthority("hook")}
    result = reconcile([declared_hook], payload(), authority=declared)
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("hook", ("declared-other", "turn", "a1")),
    ]
    assert result["excluded_without_proven_identity"] == 1
    assert result["quarantined_authoritative_sessions"] == []

    with pytest.raises(ValueError, match="ambiguous_span_identity"):
        reconcile([declared_hook], payload(conflicting_session=True), authority=declared)


def test_ambiguous_parent_does_not_hide_declared_ancestry_behind_it():
    def payload(parent_copies):
        partial = without_attribute(
            without_attribute(span(attempt="a1"), "codex.attempt.id"),
            "gen_ai.usage.output_tokens")
        partial.update(
            traceId="legacy-ancestry-trace", spanId="legacy-partial",
            parentSpanId="ambiguous-parent")
        spans = [partial]
        for model in tuple(f"model-{index}" for index in range(parent_copies)):
            spans.append({
                "traceId": "legacy-ancestry-trace", "spanId": "ambiguous-parent",
                "parentSpanId": "declared-run-turn", "name": "run_sampling_request",
                "attributes": [attr("model", model)],
            })
        spans.append({
            "traceId": "legacy-ancestry-trace", "spanId": "declared-run-turn",
            "name": "run_turn",
            "attributes": [attr("conversation.id", "declared")],
        })
        return otlp(*spans)

    declared = {"declared": SessionAuthority("otlp", "openai")}
    with pytest.raises(ValueError, match="ambiguous_otlp_span_identity"):
        reconcile([], payload(2), authority=declared)
    with pytest.raises(ValueError, match="ambiguous_span_identity"):
        reconcile([], payload(1), authority=declared)


def test_unrelated_authority_does_not_abort_undeclared_partial_turn_ambiguity():
    def ambiguous_turn_payload():
        payload = native_trace()
        usage = payload["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        usage["attributes"] = [
            attribute for attribute in usage["attributes"]
            if attribute["key"] != "gen_ai.usage.output_tokens"
        ]
        usage["attributes"].append(attr("turn.id", "other-turn"))
        return payload

    plain = reconcile([hook(attempt="a1")], ambiguous_turn_payload())
    assert [(item.source, item.key) for item in plain["observations"]] == [
        ("hook", ("session", "turn", "a1")),
    ]
    assert plain["excluded_without_proven_identity"] == 1
    assert plain["quarantined_authoritative_sessions"] == []

    unrelated = reconcile(
        [hook(attempt="a1")], ambiguous_turn_payload(),
        authority={"other": SessionAuthority("otlp", "openai")})
    assert [(item.source, item.key) for item in unrelated["observations"]] == [
        ("hook", ("session", "turn", "a1")),
    ]
    assert unrelated["excluded_without_proven_identity"] == 1
    assert unrelated["quarantined_authoritative_sessions"] == []

    with pytest.raises(ValueError, match="ambiguous_span_identity"):
        reconcile([], ambiguous_turn_payload(), authority={
            "session": SessionAuthority("otlp", "openai"),
        })


def test_ambiguous_ownership_of_unused_partial_copies_is_contained():
    def payload():
        data = native_trace()
        usage = data["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        usage["attributes"] = [
            attribute for attribute in usage["attributes"]
            if attribute["key"] != "gen_ai.usage.output_tokens"
        ]
        conflicting = copy.deepcopy(usage)
        for attribute in conflicting["attributes"]:
            if attribute["key"] == "gen_ai.provider.name":
                attribute["value"] = {"stringValue": "deepseek"}
        data["resourceSpans"][0]["scopeSpans"][0]["spans"].append(conflicting)
        return data

    result = reconcile([hook(attempt="b1")], payload())
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("hook", ("session", "turn", "b1")),
    ]
    assert result["conflicts"] == []
    assert result["quarantined_authoritative_sessions"] == []

    complete = native_trace()
    partial = payload()
    complete["resourceSpans"][0]["scopeSpans"][0]["spans"].extend(
        partial["resourceSpans"][0]["scopeSpans"][0]["spans"][1:])
    with pytest.raises(ValueError, match="ambiguous_otlp_span_identity"):
        reconcile([], complete)


def test_partial_only_conflict_does_not_veto_default_hook():
    payload = native_trace(attempt="a1", cached=10)
    spans = payload["resourceSpans"][0]["scopeSpans"][0]["spans"]
    first = spans[0]
    first["attributes"] = [
        attribute for attribute in first["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    second = copy.deepcopy(first)
    for attribute in second["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "9"}
    spans.append(second)
    result = reconcile([hook(attempt="a1")], payload)
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("hook", ("session", "turn", "a1")),
    ]
    assert result["conflicts"] == []
    assert result["conflict_identity_kinds"] == []
    assert result["diagnostic_conflicts"] == [("session", "turn", "a1")]
    assert result["diagnostic_conflict_identity_kinds"] == ["attempt"]
    assert result["eligible_total_input_tokens"] == 100
    assert result["eligible_total_output_tokens"] == 20


def test_partial_only_conflict_does_not_discard_valid_record_same_attempt():
    def partial_record():
        first = span(attempt="a1")
        first.update(traceId="partial-record-trace", spanId="partial-record")
        first = without_attribute(first, "gen_ai.usage.output_tokens")
        second = copy.deepcopy(first)
        for attribute in second["attributes"]:
            if attribute["key"] == "gen_ai.usage.input_tokens.cache_read":
                attribute["value"] = {"intValue": "9"}
        return first, second

    first, second = partial_record()
    valid = span(attempt="a1")
    valid.update(traceId="valid-record-trace", spanId="valid-record")
    payload = otlp(first, second, valid)
    result = reconcile([], payload)
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("otlp", ("session", "turn", "a1")),
    ]
    assert result["conflicts"] == []
    assert result["conflict_identity_kinds"] == []
    assert result["diagnostic_conflicts"] == [("session", "turn", "a1")]
    assert result["diagnostic_conflict_identity_kinds"] == ["attempt"]
    assert result["eligible_total_input_tokens"] == 100
    assert result["eligible_total_output_tokens"] == 20

    observations, _ = otlp_observations(payload)
    assert [(item.source, item.key) for item in observations] == [
        ("otlp", ("session", "turn", "a1")),
    ]


def test_partial_only_conflict_still_allows_hook_with_other_incomplete_record():
    first = span(attempt="a1")
    first.update(traceId="partial-record-trace", spanId="partial-record")
    first = without_attribute(first, "gen_ai.usage.output_tokens")
    second = copy.deepcopy(first)
    for attribute in second["attributes"]:
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read":
            attribute["value"] = {"intValue": "9"}
    incomplete = without_attribute(
        span(attempt="a1"), "gen_ai.usage.input_tokens.cache_write")
    incomplete.update(traceId="incomplete-record-trace", spanId="incomplete-record")
    result = reconcile([hook(attempt="a1")], otlp(first, second, incomplete))
    assert [(item.source, item.key) for item in result["observations"]] == [
        ("hook", ("session", "turn", "a1")),
    ]
    assert result["conflicts"] == []
    assert result["diagnostic_conflicts"] == [("session", "turn", "a1")]
    assert result["diagnostic_conflict_identity_kinds"] == ["attempt"]
    assert result["excluded_with_incomplete_breakdown"] == 1
    assert result["eligible_total_input_tokens"] == 100
    assert result["eligible_total_output_tokens"] == 20


def test_authority_requires_an_explicit_valid_declaration():
    for args in (("other",), ("otlp",), ("hook", "openai"), ("otlp", "alien")):
        with pytest.raises(ValueError):
            SessionAuthority(*args)
    for bad in ({"": SessionAuthority("hook")},
                {"session": "otlp"}):
        with pytest.raises(ValueError):
            reconcile([], otlp(), authority=bad)  # type: ignore[arg-type]
