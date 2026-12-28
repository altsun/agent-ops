"""Bounded known-answer verification for explicit per-session usage authority.

The oracle is a truth table over labeled synthetic attempts, not output from
the implementation. Three attempts each have one of six source states; each
state runs under no declaration, hook authority, or OTLP authority. Expected
entries name both the attribution source and the identity kind. A separate
labeled set covers equal-text identities from different kinds, repeated
explicit attempts and repeated fallback records, with divergent usage inside
each kind.
"""

from __future__ import annotations

import copy
import sys
from collections.abc import Callable
from dataclasses import dataclass, replace
from itertools import product
from pathlib import Path
from types import ModuleType
from typing import Any

from agentops.otlp_preview import SessionAuthority, reconcile

MODEL = "gpt-6.3-astra"
SESSION = "s"
TURN = "t"


def attr(key: str, value: str | int) -> dict:
    return {"key": key, "value": ({"intValue": str(value)} if type(value) is int
                                  else {"stringValue": value})}


def hook(index: int) -> dict:
    return {
        "event_kind": "model.request.finished", "native_session_id": SESSION,
        "native_turn_id": TURN, "native_attempt_id": f"a{index}",
        "model_provider": "openai", "model": MODEL,
        "usage": {"semantics": "attempt_delta", "input_tokens": 100, "output_tokens": 20,
                  "cached_input_tokens": 10, "cache_write_input_tokens": 0,
                  "reasoning_output_tokens": 3},
    }


def explicit_span(attempt_text: str, *, span_id: str = "explicit-span",
                  trace_id: str = "explicit-trace", cache: int = 10,
                  provider: str = "openai") -> dict:
    attributes = {
        "codex.session.id": SESSION, "codex.turn.id": TURN,
        "codex.attempt.id": attempt_text, "gen_ai.provider.name": provider,
        "gen_ai.response.model": MODEL,
        "gen_ai.usage.input_tokens": 100, "gen_ai.usage.output_tokens": 20,
        "gen_ai.usage.input_tokens.cache_read": cache,
        "gen_ai.usage.input_tokens.cache_write": 0,
        "gen_ai.usage.output_tokens.reasoning": 3,
    }
    return {"traceId": trace_id, "spanId": span_id, "name": "model-request",
            "attributes": [attr(key, value) for key, value in attributes.items()]}


def legacy_span(index: int) -> dict:
    return explicit_span(f"a{index}", span_id=f"legacy{index}", trace_id="trace")


def native_span(index: int, span_id: str, parent: str | None, name: str,
                attributes: list[dict]) -> dict:
    item = {"traceId": "trace", "spanId": span_id, "name": name, "attributes": attributes}
    if parent is not None:
        item["parentSpanId"] = parent
    return item


def native_record_key(index: int) -> str:
    return f"otlp-record:5:trace:usage{index}"


def native_spans(index: int) -> list[dict]:
    usage = {
        "gen_ai.usage.input_tokens": 100, "gen_ai.usage.output_tokens": 20,
        "gen_ai.usage.cache_read.input_tokens": 10,
        "gen_ai.usage.cache_write.input_tokens": 0,
        "codex.usage.reasoning_output_tokens": 3,
    }
    return [
        native_span(index, f"usage{index}", f"recv{index}", "handle_responses",
                    [attr(key, value) for key, value in usage.items()]),
        native_span(index, f"recv{index}", f"try{index}", "receiving_stream",
                    [attr("thread.id", index)]),
        native_span(index, f"try{index}", f"run{index}", "try_run_sampling_request",
                    [attr("turn_id", TURN), attr("model", MODEL)]),
        native_span(index, f"run{index}", None, "run_sampling_request",
                    [attr("turn_id", TURN), attr("model", MODEL)]),
        native_span(index, f"sampling{index}", f"try{index}", "codex.sampling",
                    [attr("conversation.id", SESSION), attr("turn.id", TURN)]),
    ]


def with_cache_read(span: dict, cache: int) -> dict:
    changed = copy.deepcopy(span)
    for attribute in changed["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": str(cache)}
    return changed


STATE_NAMES = ("none", "hook", "otlp-native", "otlp-legacy",
               "hook+otlp-native", "hook+otlp-legacy")


def has_hook(state: int) -> bool:
    return state in (1, 4, 5)


def otlp_kind(state: int) -> str | None:
    if state in (2, 4):
        return "native"
    if state in (3, 5):
        return "legacy"
    return None


@dataclass(frozen=True)
class Expected:
    entries: tuple[tuple[str, str, str], ...] = ()
    conflicts: tuple[tuple[str, str, str], ...] = ()
    conflict_kinds: tuple[str, ...] = ()
    diagnostic_conflicts: tuple[tuple[str, str, str], ...] = ()
    diagnostic_conflict_kinds: tuple[str, ...] = ()
    excluded_identity: int = 0
    excluded_incomplete: int = 0
    excluded_quarantined: int = 0
    excluded_authority: int = 0
    quarantined_sessions: tuple[str, ...] = ()
    input_tokens: int = 0
    output_tokens: int = 0
    breakdowns: tuple[tuple[int, int, int], ...] = ()
    token_counts: tuple[tuple[int, int], ...] = ()


def expected(state: tuple[int, ...], authority: str | None) -> Expected:
    """Independent truth table for labels -> (source, identity kind, suffix)."""
    entries: list[tuple[str, str, str]] = []
    excluded_identity = 0
    excluded_authority = 0
    for index, one in enumerate(state):
        present_hook = has_hook(one)
        kind = otlp_kind(one)
        attempt = f"a{index}"
        if authority is None:
            if present_hook:
                entries.append(("hook", "attempt", attempt))
            elif kind == "legacy":
                entries.append(("otlp", "attempt", attempt))
            if kind == "native":
                excluded_identity += 1
        elif authority == "hook":
            if present_hook:
                entries.append(("hook", "attempt", attempt))
            if kind in ("legacy", "native"):
                excluded_authority += 1
        else:
            if kind == "native":
                entries.append(("otlp", "otlp-record", native_record_key(index)))
            elif kind == "legacy":
                entries.append(("otlp", "attempt", attempt))
            if present_hook:
                excluded_authority += 1
    return Expected(
        entries=tuple(entries), excluded_identity=excluded_identity,
        excluded_authority=excluded_authority,
        input_tokens=100 * len(entries), output_tokens=20 * len(entries),
        breakdowns=tuple((10, 0, 3) for _ in entries),
        token_counts=tuple((100, 20) for _ in entries),
    )


def failure(label: str) -> None:
    raise AssertionError(label)


def validate_result(result: dict, spec: Expected) -> None:
    """Single validator used by real cases and by every falsified-result control."""
    observations = result["observations"]
    if len(observations) != len(spec.entries):
        failure("observation count")
    expected_breakdowns = (
        spec.breakdowns or ((10, 0, 3),) * len(spec.entries)
    )
    if len(expected_breakdowns) != len(spec.entries):
        failure("observation breakdown count")
    expected_tokens = spec.token_counts or ((100, 20),) * len(spec.entries)
    if len(expected_tokens) != len(spec.entries):
        failure("observation token count")
    expected_rows = sorted(
        (entry[0], entry[1], entry[2], *tokens, *breakdown)
        for entry, tokens, breakdown in zip(
            spec.entries, expected_tokens, expected_breakdowns, strict=True)
    )
    actual_rows = sorted(
        (o.source, o.identity_kind, o.key[2],
         o.input_tokens, o.output_tokens,
         o.cached_input_tokens, o.cache_write_input_tokens,
         o.reasoning_output_tokens)
        for o in observations
    )
    if actual_rows != expected_rows:
        failure("observation identities, tokens and breakdowns")
    if tuple(result["conflicts"]) != spec.conflicts:
        failure("conflicts")
    if tuple(result["conflict_identity_kinds"]) != spec.conflict_kinds:
        failure("conflict identity kinds")
    if tuple(result["diagnostic_conflicts"]) != spec.diagnostic_conflicts:
        failure("diagnostic conflicts")
    if (tuple(result["diagnostic_conflict_identity_kinds"])
            != spec.diagnostic_conflict_kinds):
        failure("diagnostic conflict identity kinds")
    if result["excluded_without_proven_identity"] != spec.excluded_identity:
        failure("excluded identity count")
    if result["excluded_with_incomplete_breakdown"] != spec.excluded_incomplete:
        failure("excluded incomplete breakdown count")
    if result["excluded_with_quarantined_session"] != spec.excluded_quarantined:
        failure("excluded quarantined session count")
    if result["excluded_non_authoritative_source"] != spec.excluded_authority:
        failure("excluded non-authoritative source count")
    if tuple(result["quarantined_authoritative_sessions"]) != spec.quarantined_sessions:
        failure("quarantined authoritative sessions")
    if result["eligible_total_input_tokens"] != spec.input_tokens:
        failure("input accounting")
    if result["eligible_total_output_tokens"] != spec.output_tokens:
        failure("output accounting")
    for observation in observations:
        if (observation.key[0], observation.key[1]) != (SESSION, TURN):
            failure("observation session/turn")
        if observation.model != MODEL or observation.model_provider != "openai":
            failure("model attribution")


def inputs(state: tuple[int, ...]) -> tuple[list[dict], list[dict]]:
    hooks: list[dict] = []
    spans: list[dict] = []
    for index, one in enumerate(state):
        if has_hook(one):
            hooks.append(hook(index))
        kind = otlp_kind(one)
        if kind == "native":
            spans.extend(native_spans(index))
        elif kind == "legacy":
            spans.append(legacy_span(index))
    return hooks, spans


def payload(spans: list[dict]) -> dict:
    return {"resourceSpans": [{"scopeSpans": [{"spans": spans}]}]}


def check(state: tuple[int, ...], authority: str | None) -> None:
    hooks, spans = inputs(state)
    declared = {
        None: None,
        "hook": {SESSION: SessionAuthority("hook")},
        "otlp": {SESSION: SessionAuthority("otlp", "openai")},
    }[authority]
    result = reconcile(hooks, payload(spans), authority=declared)
    validate_result(result, expected(state, authority))


def validate_identity_kind_cases(run_reconcile: Callable[..., dict[str, Any]],
                                 authority_type: type[SessionAuthority]) -> int:
    """Labeled cases for equal-text identities, repeat identities and divergence."""
    checked = 0
    text = native_record_key(0)
    otlp_authority = {SESSION: authority_type("otlp", "openai")}
    ho_entries = tuple(sorted((("otlp", "attempt", text),
                               ("otlp", "otlp-record", text))))

    # Equal display text, different identity kinds: both are independent records.
    agrees = run_reconcile([], payload(native_spans(0) + [explicit_span(text)]),
                           authority=otlp_authority)
    validate_result(agrees, Expected(entries=ho_entries, input_tokens=200,
                                     output_tokens=40))
    checked += 1

    differs = run_reconcile([], payload(
        native_spans(0) + [explicit_span(text, cache=9)]), authority=otlp_authority)
    validate_result(differs, Expected(entries=ho_entries, input_tokens=200,
                                      output_tokens=40,
                                      breakdowns=((9, 0, 3), (10, 0, 3))))
    if sorted(o.cached_input_tokens for o in differs["observations"]) != [9, 10]:
        failure("distinct-kind usage preservation")
    checked += 1

    # Repeated explicit attempt: agreeing copies collapse, divergence conflicts.
    two_explicit = [
        explicit_span("explicit-attempt", span_id="first", trace_id="trace-a"),
        explicit_span("explicit-attempt", span_id="second", trace_id="trace-b"),
    ]
    collapsed = run_reconcile([], payload(two_explicit), authority=otlp_authority)
    validate_result(collapsed, Expected(
        entries=(("otlp", "attempt", "explicit-attempt"),),
        input_tokens=100, output_tokens=20))
    checked += 1

    conflicting_explicit = [
        explicit_span("explicit-attempt", span_id="first", trace_id="trace-a"),
        explicit_span("explicit-attempt", span_id="second", trace_id="trace-b", cache=9),
    ]
    conflict = run_reconcile([], payload(conflicting_explicit), authority=otlp_authority)
    validate_result(conflict, Expected(
        conflicts=((SESSION, TURN, "explicit-attempt"),), conflict_kinds=("attempt",)))
    checked += 1

    # Repeated fallback record: equal copy collapses; divergent counts fail closed.
    repeated_record = native_spans(0)
    repeated_record.append(copy.deepcopy(repeated_record[0]))
    collapsed_record = run_reconcile([], payload(repeated_record), authority=otlp_authority)
    validate_result(collapsed_record, Expected(
        entries=(("otlp", "otlp-record", text),), input_tokens=100, output_tokens=20))
    checked += 1

    divergent_record = native_spans(0)
    divergent_record.append(with_cache_read(divergent_record[0], 9))
    divergent_result = run_reconcile(
        [], payload(divergent_record), authority=otlp_authority)
    validate_result(divergent_result, Expected(
        conflicts=((SESSION, TURN, text),), conflict_kinds=("otlp-record",)))
    checked += 1

    # Undeclared session keeps the attempt-keyed contract: only the explicit kind.
    without_authority = run_reconcile([], payload(native_spans(0) + [explicit_span(text)]))
    validate_result(without_authority, Expected(
        entries=(("otlp", "attempt", text),), excluded_identity=1,
        input_tokens=100, output_tokens=20))
    checked += 1

    # Non-authoritative exclusion still counts the other source for a hook session.
    hook_authority = {SESSION: authority_type("hook")}
    other_source = run_reconcile([], payload(native_spans(0) + [explicit_span(text)]),
                                 authority=hook_authority)
    validate_result(other_source, Expected(excluded_authority=2))
    checked += 1

    # A token-partition failure in one authoritative session is contained to it.
    invalid_usage = native_spans(0)
    invalid_usage[0] = with_cache_read(invalid_usage[0], 101)
    quarantine = run_reconcile([], payload(invalid_usage), authority=otlp_authority)
    validate_result(quarantine, Expected(
        excluded_quarantined=1, quarantined_sessions=(SESSION,)))
    checked += 1

    invalid_syntax = native_spans(0)
    for attribute in invalid_syntax[0]["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "-1"}
    syntax_quarantine = run_reconcile([], payload(invalid_syntax), authority=otlp_authority)
    validate_result(syntax_quarantine, Expected(
        excluded_quarantined=1, quarantined_sessions=(SESSION,)))
    checked += 1

    conflicting_aliases = native_spans(0)
    conflicting_aliases[0]["attributes"].append(
        attr("gen_ai.usage.input_tokens.cache_read", 9))
    alias_quarantine = run_reconcile([], payload(conflicting_aliases),
                                     authority=otlp_authority)
    validate_result(alias_quarantine, Expected(
        excluded_quarantined=1, quarantined_sessions=(SESSION,)))
    checked += 1

    overlong = [explicit_span("x" * 129, span_id="overlong"),
                explicit_span("a1", span_id="valid")]
    overlong_result = run_reconcile([], payload(overlong), authority=otlp_authority)
    validate_result(overlong_result, Expected(
        entries=(("otlp", "attempt", "a1"),), excluded_identity=1,
        input_tokens=100, output_tokens=20))
    checked += 1

    # An overlong identity excludes only its span before counter/provider quarantine.
    competing = explicit_span("x" * 129, span_id="overlong-faults", provider="deepseek")
    competing["attributes"].append(attr("gen_ai.usage.cache_read.input_tokens", 9))
    competing_result = run_reconcile(
        [], payload([competing, explicit_span("a1", span_id="valid-faults")]),
        authority=otlp_authority)
    validate_result(competing_result, Expected(
        entries=(("otlp", "attempt", "a1"),), excluded_identity=1,
        input_tokens=100, output_tokens=20))
    checked += 1

    huge = native_spans(0)
    for attribute in huge[0]["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "9" * 5000}
    huge_result = run_reconcile([], payload(huge), authority=otlp_authority)
    validate_result(huge_result, Expected(
        excluded_quarantined=1, quarantined_sessions=(SESSION,)))
    checked += 1

    duplicate_key = native_spans(0)
    duplicate_key[0]["attributes"].append(attr("gen_ai.usage.cache_read.input_tokens", 10))
    duplicate_result = run_reconcile([], payload(duplicate_key), authority=otlp_authority)
    validate_result(duplicate_result, Expected(
        excluded_quarantined=1, quarantined_sessions=(SESSION,)))
    checked += 1

    missing_turn = native_spans(0)
    for item in missing_turn:
        item["attributes"] = [
            attribute for attribute in item["attributes"]
            if attribute["key"] not in {"turn_id", "turn.id", "codex.turn.id"}
        ]
    for attribute in missing_turn[0]["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "-1"}
    missing_turn_result = run_reconcile(
        [], payload(missing_turn), authority=otlp_authority)
    validate_result(missing_turn_result, Expected(
        excluded_quarantined=1, quarantined_sessions=(SESSION,)))
    checked += 1

    incomplete = native_spans(0)
    incomplete[0]["attributes"] = [
        attribute for attribute in incomplete[0]["attributes"]
        if attribute["key"] != "gen_ai.usage.cache_write.input_tokens"
    ]
    for attribute in incomplete[0]["attributes"]:
        if attribute["key"] == "codex.usage.reasoning_output_tokens":
            attribute["value"] = {"intValue": "21"}
    incomplete_result = run_reconcile(
        [], payload(incomplete), authority=otlp_authority)
    validate_result(incomplete_result, Expected(excluded_incomplete=1))
    checked += 1

    anchored = explicit_span("a1", span_id="anchored", trace_id="anchor-trace")
    anchored["attributes"] = [
        attribute for attribute in anchored["attributes"]
        if attribute["key"] not in {"codex.attempt.id", "gen_ai.provider.name"}
    ]
    anchored_result = run_reconcile(
        [], payload([anchored]), authority=otlp_authority)
    validate_result(anchored_result, Expected(excluded_identity=1))
    checked += 1

    invalid_local = {
        "name": "handle_responses",
        "attributes": [
            attr("gen_ai.usage.input_tokens", 100),
            attr("gen_ai.usage.output_tokens", 20),
            attr("gen_ai.usage.cache_read.input_tokens", -1),
            attr("conversation.id", SESSION),
            attr("codex.attempt.id", "x" * 129),
        ],
    }
    local_result = run_reconcile(
        [], payload([invalid_local, explicit_span("a1", span_id="valid-local")]),
        authority=otlp_authority)
    validate_result(local_result, Expected(
        entries=(("otlp", "attempt", "a1"),), excluded_identity=1,
        input_tokens=100, output_tokens=20))
    checked += 1

    invalid_hook = hook(0)
    invalid_hook["usage"]["reasoning_output_tokens"] = 21
    try:
        hook_result = run_reconcile([invalid_hook], payload([]), authority=otlp_authority)
    except ValueError:
        failure("otlp-authority hook was validated")
    validate_result(hook_result, Expected(excluded_authority=1))
    checked += 1

    hook_owner = hook(0)
    hook_authority = {SESSION: authority_type("hook")}
    try:
        hook_partition = run_reconcile(
            [hook_owner], payload([explicit_span("a0", cache=101)]),
            authority=hook_authority)
    except ValueError:
        failure("hook-authority OTLP partition was validated")
    validate_result(hook_partition, Expected(
        entries=(("hook", "attempt", "a0"),), excluded_authority=1,
        input_tokens=100, output_tokens=20))
    checked += 1

    hook_parse_span = explicit_span("a0")
    for attribute in hook_parse_span["attributes"]:
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read":
            attribute["value"] = {"intValue": "-1"}
    try:
        hook_parse = run_reconcile(
            [hook_owner], payload([hook_parse_span]), authority=hook_authority)
    except ValueError:
        failure("hook-authority OTLP counter was validated")
    validate_result(hook_parse, Expected(
        entries=(("hook", "attempt", "a0"),), excluded_authority=1,
        input_tokens=100, output_tokens=20))
    checked += 1

    for invalid_cache in (9007199254740992, 101):
        missing_turn_range = native_spans(0)
        for item in missing_turn_range:
            item["attributes"] = [
                attribute for attribute in item["attributes"]
                if attribute["key"] not in {"turn_id", "turn.id", "codex.turn.id"}
            ]
        missing_turn_range[0] = with_cache_read(missing_turn_range[0], invalid_cache)
        range_result = run_reconcile(
            [], payload(missing_turn_range), authority=otlp_authority)
        validate_result(range_result, Expected(
            excluded_quarantined=1, quarantined_sessions=(SESSION,)))
        checked += 1

    huge_python_int = native_spans(0)
    for attribute in huge_python_int[0]["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": 10 ** 5000}
    huge_python_result = run_reconcile(
        [], payload(huge_python_int), authority=otlp_authority)
    validate_result(huge_python_result, Expected(
        excluded_quarantined=1, quarantined_sessions=(SESSION,)))
    checked += 1

    unsupported = native_spans(0)
    for attribute in unsupported[0]["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"boolValue": True}
    unsupported_result = run_reconcile(
        [], payload(unsupported), authority=otlp_authority)
    validate_result(unsupported_result, Expected(
        excluded_quarantined=1, quarantined_sessions=(SESSION,)))
    checked += 1

    contradiction = native_spans(0)
    for item in contradiction:
        item["attributes"] = [
            attribute for attribute in item["attributes"]
            if attribute["key"] != "model"
        ]
    contradiction[0]["attributes"].append(
        attr("gen_ai.provider.name", "deepseek"))
    contradiction_result = run_reconcile(
        [], payload(contradiction + [explicit_span(
            "a1", span_id="valid-contradiction", trace_id="trace-contradiction")]),
        authority=otlp_authority)
    validate_result(contradiction_result, Expected(
        excluded_quarantined=2, quarantined_sessions=(SESSION,)))
    checked += 1

    unavailable = native_spans(0)
    for item in unavailable:
        item["traceId"] = "t" * 129
    unavailable[0] = with_cache_read(unavailable[0], 101)
    unavailable_result = run_reconcile(
        [], payload(unavailable), authority=otlp_authority)
    validate_result(unavailable_result, Expected(
        excluded_quarantined=1, quarantined_sessions=(SESSION,)))
    checked += 1

    anchored_invalid = explicit_span(
        "a0", span_id="anchored-invalid", trace_id="anchor-invalid")
    anchored_invalid["attributes"] = [
        attribute for attribute in anchored_invalid["attributes"]
        if attribute["key"] not in {"codex.attempt.id", "gen_ai.provider.name"}
    ]
    for attribute in anchored_invalid["attributes"]:
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read":
            attribute["value"] = {"intValue": "101"}
    anchored_invalid_result = run_reconcile(
        [], payload([anchored_invalid, explicit_span(
            "a1", span_id="anchored-valid", trace_id="anchor-valid")]),
        authority=otlp_authority)
    validate_result(anchored_invalid_result, Expected(
        excluded_quarantined=2, quarantined_sessions=(SESSION,)))
    checked += 1

    undeclared_chainless = {
        "name": "handle_responses",
        "attributes": [
            attr("gen_ai.usage.input_tokens", 100),
            attr("gen_ai.usage.output_tokens", 20),
            attr("gen_ai.usage.cache_read.input_tokens", 10),
            attr("gen_ai.usage.cache_write.input_tokens", 0),
            attr("codex.usage.reasoning_output_tokens", 3),
            attr("conversation.id", SESSION),
            attr("turn.id", "one"),
            attr("turn_id", "two"),
        ],
    }
    chainless_result = run_reconcile(
        [hook(0)], payload([undeclared_chainless]))
    validate_result(chainless_result, Expected(
        entries=(("hook", "attempt", "a0"),), excluded_identity=1,
        input_tokens=100, output_tokens=20))
    checked += 1

    non_scalar = explicit_span(
        "a0", span_id="non-scalar", trace_id="non-scalar-trace")
    for attribute in non_scalar["attributes"]:
        if attribute["key"] == "gen_ai.usage.output_tokens.reasoning":
            attribute["value"] = {"stringValue": None}
    non_scalar_result = run_reconcile([hook(0)], payload([non_scalar]))
    validate_result(non_scalar_result, Expected(
        entries=(("hook", "attempt", "a0"),), excluded_incomplete=1,
        input_tokens=100, output_tokens=20))
    checked += 1

    chainless_conflict = {
        "name": "handle_responses",
        "attributes": [
            attr("gen_ai.usage.input_tokens", 100),
            attr("gen_ai.usage.output_tokens", 20),
            attr("gen_ai.usage.cache_read.input_tokens", 10),
            attr("gen_ai.usage.cache_write.input_tokens", 0),
            attr("codex.usage.reasoning_output_tokens", 3),
            attr("conversation.id", SESSION),
            attr("gen_ai.provider.name", "deepseek"),
        ],
    }
    chainless_conflict_result = run_reconcile(
        [], payload([chainless_conflict, explicit_span(
            "a1", span_id="valid-chainless-provider",
            trace_id="trace-chainless-provider")]),
        authority=otlp_authority)
    validate_result(chainless_conflict_result, Expected(
        excluded_quarantined=2, quarantined_sessions=(SESSION,)))
    checked += 1

    incomplete_record = native_spans(0)
    incomplete_copy = with_cache_read(native_spans(0)[0], 9)
    incomplete_copy["attributes"] = [
        attribute for attribute in incomplete_copy["attributes"]
        if attribute["key"] != "gen_ai.usage.cache_write.input_tokens"
    ]
    incomplete_record.append(incomplete_copy)
    incomplete_record_result = run_reconcile(
        [], payload(incomplete_record), authority=otlp_authority)
    validate_result(incomplete_record_result, Expected(
        conflicts=((SESSION, TURN, text),), conflict_kinds=("otlp-record",),
        excluded_incomplete=1))
    checked += 1

    attempt_record = explicit_span(
        "explicit-attempt", span_id="same-attempt-record",
        trace_id="same-attempt-trace")
    incomplete_attempt = copy.deepcopy(attempt_record)
    for attribute in incomplete_attempt["attributes"]:
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read":
            attribute["value"] = {"intValue": "9"}
    incomplete_attempt["attributes"] = [
        attribute for attribute in incomplete_attempt["attributes"]
        if attribute["key"] != "gen_ai.usage.input_tokens.cache_write"
    ]
    attempt_record_result = run_reconcile(
        [], payload([attempt_record, incomplete_attempt]))
    validate_result(attempt_record_result, Expected(
        conflicts=((SESSION, TURN, "explicit-attempt"),),
        conflict_kinds=("attempt",), excluded_incomplete=1))
    checked += 1

    distinct_complete = explicit_span(
        "explicit-attempt", span_id="distinct-complete",
        trace_id="distinct-complete-trace")
    distinct_incomplete = explicit_span(
        "explicit-attempt", span_id="distinct-incomplete",
        trace_id="distinct-incomplete-trace")
    for attribute in distinct_incomplete["attributes"]:
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read":
            attribute["value"] = {"intValue": "9"}
    distinct_incomplete["attributes"] = [
        attribute for attribute in distinct_incomplete["attributes"]
        if attribute["key"] != "gen_ai.usage.input_tokens.cache_write"
    ]
    distinct_result = run_reconcile(
        [], payload([distinct_complete, distinct_incomplete]))
    validate_result(distinct_result, Expected(
        entries=(("otlp", "attempt", "explicit-attempt"),),
        excluded_incomplete=1, input_tokens=100, output_tokens=20))
    checked += 1

    incomplete_only = native_spans(0)
    incomplete_only[0]["attributes"] = [
        attribute for attribute in incomplete_only[0]["attributes"]
        if attribute["key"] != "gen_ai.usage.cache_write.input_tokens"
    ]
    incomplete_only.append(with_cache_read(incomplete_only[0], 9))
    incomplete_only_result = run_reconcile(
        [], payload(incomplete_only), authority=otlp_authority)
    validate_result(incomplete_only_result, Expected(
        conflicts=((SESSION, TURN, text),), conflict_kinds=("otlp-record",),
        excluded_incomplete=2))
    checked += 1

    legacy_complete = explicit_span(
        "explicit-attempt", span_id="unused", trace_id="unused")
    legacy_complete.pop("traceId")
    legacy_complete.pop("spanId")
    legacy_incomplete = copy.deepcopy(legacy_complete)
    for attribute in legacy_incomplete["attributes"]:
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read":
            attribute["value"] = {"intValue": "9"}
    legacy_incomplete["attributes"] = [
        attribute for attribute in legacy_incomplete["attributes"]
        if attribute["key"] != "gen_ai.usage.input_tokens.cache_write"
    ]
    legacy_hook = hook(0)
    legacy_hook["native_attempt_id"] = "explicit-attempt"
    legacy_no_ids_result = run_reconcile(
        [legacy_hook], payload([legacy_complete, legacy_incomplete]))
    validate_result(legacy_no_ids_result, Expected(
        entries=(("hook", "attempt", "explicit-attempt"),),
        excluded_incomplete=1, input_tokens=100, output_tokens=20))
    checked += 1

    partial_record = native_spans(0)
    partial_copy = with_cache_read(native_spans(0)[0], 9)
    partial_copy["attributes"] = [
        attribute for attribute in partial_copy["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    partial_record.append(partial_copy)
    partial_record_result = run_reconcile(
        [], payload(partial_record), authority=otlp_authority)
    validate_result(partial_record_result, Expected(
        conflicts=((SESSION, TURN, text),), conflict_kinds=("otlp-record",)))
    checked += 1

    partial_attempt = explicit_span(
        "explicit-attempt", span_id="partial-attempt",
        trace_id="partial-attempt-trace")
    partial_attempt_copy = copy.deepcopy(partial_attempt)
    for attribute in partial_attempt_copy["attributes"]:
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read":
            attribute["value"] = {"intValue": "9"}
    partial_attempt_copy["attributes"] = [
        attribute for attribute in partial_attempt_copy["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    partial_attempt_result = run_reconcile(
        [], payload([partial_attempt, partial_attempt_copy]))
    validate_result(partial_attempt_result, Expected(
        conflicts=((SESSION, TURN, "explicit-attempt"),),
        conflict_kinds=("attempt",)))
    checked += 1

    partial_error = native_spans(0)
    partial_error[0]["attributes"] = [
        attribute for attribute in partial_error[0]["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    for attribute in partial_error[0]["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "-1"}
    partial_error_result = run_reconcile(
        [], payload(partial_error), authority=otlp_authority)
    validate_result(partial_error_result, Expected(
        excluded_quarantined=1, quarantined_sessions=(SESSION,)))
    checked += 1

    partial_error_hook = run_reconcile(
        [hook(0)], payload(partial_error), authority=hook_authority)
    validate_result(partial_error_hook, Expected(
        entries=(("hook", "attempt", "a0"),), excluded_authority=1,
        input_tokens=100, output_tokens=20))
    checked += 1

    partial_sibling = explicit_span(
        "b1", span_id="valid-partial-malformed", trace_id="valid-partial-trace")
    partial_provider = explicit_span(
        "a1", span_id="partial-provider", trace_id="partial-provider-trace",
        provider="deepseek")
    partial_provider["attributes"] = [
        attribute for attribute in partial_provider["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    partial_duplicate = native_spans(0)
    partial_duplicate[0]["attributes"] = [
        attribute for attribute in partial_duplicate[0]["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    reusable_cache = next(
        attribute for attribute in partial_duplicate[0]["attributes"]
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens"
    )
    partial_duplicate[0]["attributes"].append(copy.deepcopy(reusable_cache))
    partial_alias = native_spans(0)
    partial_alias[0]["attributes"] = [
        attribute for attribute in partial_alias[0]["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    partial_alias[0]["attributes"].append(
        attr("gen_ai.usage.input_tokens.cache_read", 9))
    partial_unsupported = native_spans(0)
    partial_unsupported[0]["attributes"] = [
        attribute for attribute in partial_unsupported[0]["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    for attribute in partial_unsupported[0]["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"boolValue": True}
    for partial_spans in (
        [partial_provider, partial_sibling],
        partial_duplicate + [partial_sibling],
        partial_alias + [partial_sibling],
        partial_unsupported + [partial_sibling],
    ):
        partial_result = run_reconcile(
            [], payload(partial_spans), authority=otlp_authority)
        validate_result(partial_result, Expected(
            excluded_quarantined=2, quarantined_sessions=(SESSION,)))
        checked += 1

    partial_only = native_spans(0)
    partial_only[0]["attributes"] = [
        attribute for attribute in partial_only[0]["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    partial_only.append(with_cache_read(partial_only[0], 9))
    partial_only_result = run_reconcile(
        [], payload(partial_only), authority=otlp_authority)
    validate_result(partial_only_result, Expected(
        conflicts=((SESSION, TURN, text),), conflict_kinds=("otlp-record",)))
    checked += 1

    undeclared_duplicate = explicit_span(
        "a1", span_id="undeclared-partial-dup",
        trace_id="undeclared-partial-dup-trace")
    undeclared_duplicate["attributes"] = [
        attribute for attribute in undeclared_duplicate["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    undeclared_cache = next(
        attribute for attribute in undeclared_duplicate["attributes"]
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read"
    )
    undeclared_duplicate["attributes"].append(copy.deepcopy(undeclared_cache))
    undeclared_duplicate_result = run_reconcile(
        [hook(0)], payload([undeclared_duplicate]))
    validate_result(undeclared_duplicate_result, Expected(
        entries=(("hook", "attempt", "a0"),),
        input_tokens=100, output_tokens=20))
    checked += 1

    undeclared_alias = explicit_span(
        "a1", span_id="undeclared-partial-alias",
        trace_id="undeclared-partial-alias-trace")
    undeclared_alias["attributes"] = [
        attribute for attribute in undeclared_alias["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    undeclared_alias["attributes"].append(
        attr("gen_ai.usage.cache_read.input_tokens", 9))
    undeclared_alias_result = run_reconcile([hook(0)], payload([undeclared_alias]))
    validate_result(undeclared_alias_result, Expected(
        entries=(("hook", "attempt", "a0"),),
        input_tokens=100, output_tokens=20))
    checked += 1

    undeclared_scalar = explicit_span(
        "a1", span_id="undeclared-partial-scalar",
        trace_id="undeclared-partial-scalar-trace")
    undeclared_scalar["attributes"] = [
        attribute for attribute in undeclared_scalar["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    for attribute in undeclared_scalar["attributes"]:
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read":
            attribute["value"] = {"stringValue": "9"}
    undeclared_scalar_result = run_reconcile([hook(0)], payload([undeclared_scalar]))
    validate_result(undeclared_scalar_result, Expected(
        entries=(("hook", "attempt", "a0"),),
        input_tokens=100, output_tokens=20))
    checked += 1

    chainless_partial = {
        "name": "handle_responses",
        "attributes": [
            attr("gen_ai.usage.input_tokens", 100),
            attr("gen_ai.usage.cache_read.input_tokens", 10),
            attr("gen_ai.usage.cache_write.input_tokens", 0),
            attr("codex.usage.reasoning_output_tokens", 3),
            attr("conversation.id", SESSION),
            attr("gen_ai.provider.name", "openai"),
        ],
    }
    chainless_sibling = explicit_span(
        "b1", span_id="chainless-partial-sibling",
        trace_id="chainless-partial-sibling-trace")
    chainless_partial_result = run_reconcile(
        [], payload([chainless_partial, chainless_sibling]),
        authority=otlp_authority)
    validate_result(chainless_partial_result, Expected(
        entries=(("otlp", "attempt", "b1"),),
        input_tokens=100, output_tokens=20))
    checked += 1

    chainless_invalid = copy.deepcopy(chainless_partial)
    for attribute in chainless_invalid["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"stringValue": "9"}
    chainless_invalid_result = run_reconcile(
        [], payload([chainless_invalid, chainless_sibling]),
        authority=otlp_authority)
    validate_result(chainless_invalid_result, Expected(
        excluded_quarantined=2, quarantined_sessions=(SESSION,)))
    checked += 1

    linked_invalid = explicit_span(
        "a1", span_id="linked-partial-invalid",
        trace_id="linked-partial-invalid-trace")
    linked_invalid["attributes"] = [
        attribute for attribute in linked_invalid["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    for attribute in linked_invalid["attributes"]:
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read":
            attribute["value"] = {"stringValue": "9"}
    linked_invalid_result = run_reconcile(
        [], payload([linked_invalid, chainless_sibling]),
        authority=otlp_authority)
    validate_result(linked_invalid_result, Expected(
        excluded_quarantined=2, quarantined_sessions=(SESSION,)))
    checked += 1

    ambiguous_owner = explicit_span(
        "a1", span_id="undeclared-partial-ambiguous-owner",
        trace_id="undeclared-partial-ambiguous-owner-trace")
    ambiguous_owner["attributes"] = [
        attribute for attribute in ambiguous_owner["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    ambiguous_provider = next(
        attribute for attribute in ambiguous_owner["attributes"]
        if attribute["key"] == "gen_ai.provider.name"
    )
    ambiguous_owner["attributes"].append(copy.deepcopy(ambiguous_provider))
    ambiguous_owner_result = run_reconcile(
        [hook(0)], payload([ambiguous_owner]))
    validate_result(ambiguous_owner_result, Expected(
        entries=(("hook", "attempt", "a0"),),
        excluded_identity=1, input_tokens=100, output_tokens=20))
    checked += 1

    breakdown_only_record = native_spans(0)
    breakdown_only_copy = copy.deepcopy(breakdown_only_record[0])
    breakdown_only_copy["attributes"] = [
        attribute for attribute in breakdown_only_copy["attributes"]
        if attribute["key"] not in {
            "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens",
        }
    ]
    for attribute in breakdown_only_copy["attributes"]:
        if attribute["key"] == "gen_ai.usage.cache_read.input_tokens":
            attribute["value"] = {"intValue": "9"}
    breakdown_only_record.append(breakdown_only_copy)
    breakdown_only_record_result = run_reconcile(
        [], payload(breakdown_only_record), authority=otlp_authority)
    validate_result(breakdown_only_record_result, Expected(
        conflicts=((SESSION, TURN, text),), conflict_kinds=("otlp-record",)))
    checked += 1

    breakdown_only_attempt = explicit_span(
        "a1", span_id="breakdown-attempt", trace_id="breakdown-attempt-trace")
    breakdown_attempt_copy = copy.deepcopy(breakdown_only_attempt)
    breakdown_attempt_copy["attributes"] = [
        attribute for attribute in breakdown_attempt_copy["attributes"]
        if attribute["key"] not in {
            "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens",
        }
    ]
    for attribute in breakdown_attempt_copy["attributes"]:
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read":
            attribute["value"] = {"intValue": "9"}
    breakdown_attempt_result = run_reconcile(
        [], payload([breakdown_only_attempt, breakdown_attempt_copy]))
    validate_result(breakdown_attempt_result, Expected(
        conflicts=((SESSION, TURN, "a1"),), conflict_kinds=("attempt",)))
    checked += 1

    ambiguous_attribution = native_spans(0)
    ambiguous_attribution[0]["attributes"] = [
        attribute for attribute in ambiguous_attribution[0]["attributes"]
        if attribute["key"] not in {
            "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens",
        }
    ]
    ambiguous_attribution[0]["attributes"].append(
        attr("conversation.id", "other-session"))
    ambiguous_attribution_result = run_reconcile(
        [hook(0)], payload(ambiguous_attribution))
    validate_result(ambiguous_attribution_result, Expected(
        entries=(("hook", "attempt", "a0"),),
        excluded_identity=1, input_tokens=100, output_tokens=20))
    checked += 1

    cyclic_partial = native_spans(0)
    cyclic_partial[0]["attributes"] = [
        attribute for attribute in cyclic_partial[0]["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    for item in cyclic_partial:
        if item["name"] == "run_sampling_request":
            item["parentSpanId"] = item["spanId"]
    cyclic_partial_result = run_reconcile([hook(0)], payload(cyclic_partial))
    validate_result(cyclic_partial_result, Expected(
        entries=(("hook", "attempt", "a0"),),
        excluded_identity=1, input_tokens=100, output_tokens=20))
    checked += 1

    unrelated_cycle = copy.deepcopy(cyclic_partial)
    unrelated_cycle_result = run_reconcile(
        [hook(0)], payload(unrelated_cycle),
        authority={"other": SessionAuthority("otlp", "openai")})
    validate_result(unrelated_cycle_result, Expected(
        entries=(("hook", "attempt", "a0"),),
        excluded_identity=1, input_tokens=100, output_tokens=20))
    checked += 1

    unlinked_session_marker = native_spans(0)
    unlinked_session_marker[0]["attributes"] = [
        attribute for attribute in unlinked_session_marker[0]["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    unlinked_session_marker[0]["parentSpanId"] = unlinked_session_marker[0]["spanId"]
    unlinked_session_marker.append({
        "traceId": "trace", "spanId": "unlinked-session-marker",
        "name": "run_turn",
        "attributes": [attr("conversation.id", SESSION)],
    })
    unlinked_marker_result = run_reconcile(
        [hook(0)], payload(unlinked_session_marker),
        authority={SESSION: SessionAuthority("hook")})
    validate_result(unlinked_marker_result, Expected(
        entries=(("hook", "attempt", "a0"),),
        excluded_identity=1, input_tokens=100, output_tokens=20))
    checked += 1

    ambiguous_parent = native_spans(0)
    ambiguous_parent[0]["attributes"] = [
        attribute for attribute in ambiguous_parent[0]["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    ambiguous_parent[0]["parentSpanId"] = "conflict-parent"
    for provider in ("openai", "deepseek"):
        ambiguous_parent.append({
            "traceId": "trace", "spanId": "conflict-parent",
            "name": "unrelated_parent",
            "attributes": [attr("gen_ai.provider.name", provider)],
        })
    ambiguous_parent_result = run_reconcile(
        [hook(0)], payload(ambiguous_parent),
        authority={SESSION: SessionAuthority("hook")})
    validate_result(ambiguous_parent_result, Expected(
        entries=(("hook", "attempt", "a0"),),
        excluded_identity=1, input_tokens=100, output_tokens=20))
    checked += 1

    conflicting_run_turn = native_spans(0)
    conflicting_run_turn[0]["attributes"] = [
        attribute for attribute in conflicting_run_turn[0]["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    for item in list(conflicting_run_turn):
        if item["name"] == "run_sampling_request":
            item["parentSpanId"] = "turn"
        if item["name"] == "codex.sampling":
            for attribute in item["attributes"]:
                if attribute["key"] == "conversation.id":
                    attribute["value"] = {"stringValue": "session-a"}
    for turn_value in (TURN, "other-turn"):
        conflicting_run_turn.append({
            "traceId": "trace", "spanId": "turn", "name": "run_turn",
            "attributes": [
                attr("conversation.id", "session-a"),
                attr("turn.id", turn_value),
            ],
        })
    conflicting_run_turn_result = run_reconcile(
        [hook(0)], payload(conflicting_run_turn),
        authority={SESSION: SessionAuthority("hook")})
    validate_result(conflicting_run_turn_result, Expected(
        entries=(("hook", "attempt", "a0"),),
        excluded_identity=1, input_tokens=100, output_tokens=20))
    checked += 1

    for use_unrelated_authority in (False, True):
        ambiguous_turn = native_spans(0)
        ambiguous_turn[0]["attributes"] = [
            attribute for attribute in ambiguous_turn[0]["attributes"]
            if attribute["key"] != "gen_ai.usage.output_tokens"
        ]
        ambiguous_turn[0]["attributes"].append(attr("turn.id", "other-turn"))
        turn_result = run_reconcile(
            [hook(0)], payload(ambiguous_turn),
            authority=({"other": SessionAuthority("otlp", "openai")}
                       if use_unrelated_authority else None))
        validate_result(turn_result, Expected(
            entries=(("hook", "attempt", "a0"),),
            excluded_identity=1, input_tokens=100, output_tokens=20))
        checked += 1

    ambiguous_owner_partial = native_spans(0)
    ambiguous_usage = ambiguous_owner_partial[0]
    ambiguous_usage["attributes"] = [
        attribute for attribute in ambiguous_usage["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    ambiguous_usage["attributes"].append(attr("gen_ai.provider.name", "openai"))
    ambiguous_owner_copy = copy.deepcopy(ambiguous_usage)
    for attribute in ambiguous_owner_copy["attributes"]:
        if attribute["key"] == "gen_ai.provider.name":
            attribute["value"] = {"stringValue": "deepseek"}
    ambiguous_owner_partial.append(ambiguous_owner_copy)
    ambiguous_owner_partial_result = run_reconcile(
        [hook(0)], payload(ambiguous_owner_partial))
    validate_result(ambiguous_owner_partial_result, Expected(
        entries=(("hook", "attempt", "a0"),),
        excluded_identity=2, input_tokens=100, output_tokens=20))
    checked += 1

    partial_veto_payload = explicit_span(
        "a0", span_id="partial-veto", trace_id="partial-veto-trace")
    partial_veto_payload["attributes"] = [
        attribute for attribute in partial_veto_payload["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    partial_veto_copy = copy.deepcopy(partial_veto_payload)
    for attribute in partial_veto_copy["attributes"]:
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read":
            attribute["value"] = {"intValue": "9"}
    partial_veto_result = run_reconcile(
        [hook(0)], payload([partial_veto_payload, partial_veto_copy]))
    validate_result(partial_veto_result, Expected(
        entries=(("hook", "attempt", "a0"),),
        diagnostic_conflicts=((SESSION, TURN, "a0"),),
        diagnostic_conflict_kinds=("attempt",),
        input_tokens=100, output_tokens=20))
    checked += 1

    partial_record_conflict = explicit_span(
        "a1", span_id="partial-conflict-record",
        trace_id="partial-conflict-record-trace")
    partial_record_conflict["attributes"] = [
        attribute for attribute in partial_record_conflict["attributes"]
        if attribute["key"] != "gen_ai.usage.output_tokens"
    ]
    partial_record_copy = copy.deepcopy(partial_record_conflict)
    for attribute in partial_record_copy["attributes"]:
        if attribute["key"] == "gen_ai.usage.input_tokens.cache_read":
            attribute["value"] = {"intValue": "9"}
    valid_other_record = explicit_span(
        "a1", span_id="valid-other-record", trace_id="valid-other-record-trace")
    record_admission_result = run_reconcile(
        [], payload([partial_record_conflict, partial_record_copy, valid_other_record]))
    validate_result(record_admission_result, Expected(
        entries=(("otlp", "attempt", "a1"),),
        diagnostic_conflicts=((SESSION, TURN, "a1"),),
        diagnostic_conflict_kinds=("attempt",),
        input_tokens=100, output_tokens=20))
    checked += 1

    incomplete_other_record = explicit_span(
        "a1", span_id="incomplete-other-record",
        trace_id="incomplete-other-record-trace")
    incomplete_other_record["attributes"] = [
        attribute for attribute in incomplete_other_record["attributes"]
        if attribute["key"] != "gen_ai.usage.input_tokens.cache_write"
    ]
    record_veto_result = run_reconcile(
        [hook(1)],
        payload([partial_record_conflict, partial_record_copy,
                 incomplete_other_record]))
    validate_result(record_veto_result, Expected(
        entries=(("hook", "attempt", "a1"),),
        diagnostic_conflicts=((SESSION, TURN, "a1"),),
        diagnostic_conflict_kinds=("attempt",),
        excluded_incomplete=1, input_tokens=100, output_tokens=20))
    checked += 1
    return checked


def source_mutant(source: str, old: str, new: str, label: str) -> None:
    if source.count(old) != 1:
        raise AssertionError(f"mutation anchor not unique: {label}")
    module = ModuleType("_authority_mutant_" + label)
    sys.modules[module.__name__] = module
    exec(compile(source.replace(old, new), "otlp_preview.py", "exec"), module.__dict__)
    failures = 0
    for state in product(range(6), repeat=3):
        for authority in (None, "hook", "otlp"):
            hooks, spans = inputs(state)
            declared = {
                None: None,
                "hook": {SESSION: module.SessionAuthority("hook")},
                "otlp": {SESSION: module.SessionAuthority("otlp", "openai")},
            }[authority]
            result = module.reconcile(hooks, payload(spans), authority=declared)
            try:
                validate_result(result, expected(state, authority))
            except AssertionError:
                failures += 1
    try:
        validate_identity_kind_cases(module.reconcile, module.SessionAuthority)
    except AssertionError:
        failures += 1
    if not failures:
        raise AssertionError(f"mutation survived: {label}")
    print(f"{label}: {failures} intentional oracle mismatches")


def main() -> None:
    if not __debug__:
        raise SystemExit("authoritative-source verification requires assertions enabled")
    visited = 0
    for state in product(range(6), repeat=3):
        for authority in (None, "hook", "otlp"):
            check(state, authority)
            visited += 1
    if visited != 648:
        raise AssertionError(visited)
    identity_cases = validate_identity_kind_cases(reconcile, SessionAuthority)

    source = (sys.modules[reconcile.__module__].__file__ or "")
    code = Path(source).read_text(encoding="utf-8")
    source_mutant(
        code,
        "        otlp, otlp_sessions or None, hook_sessions or None,\n",
        "        otlp, otlp_sessions or None,\n",
        "ignore-hook-authority",
    )
    source_mutant(
        code,
        "                and isinstance(event_session, str) and event_session in otlp_sessions):\n",
        "                and isinstance(event_session, str) and False):\n",
        "count-hook-under-otlp-authority",
    )
    source_mutant(
        code,
        "        identity_kind = _ATTEMPT_IDENTITY\n"
        "        if declared_provider is not None and isinstance(session_value, str):\n",
        "        identity_kind = _ATTEMPT_IDENTITY\n"
        "        if (declared_provider is not None and isinstance(session_value, str)\n"
        "                and values[\"attempt\"] is not None):\n",
        "require-attempt-for-authorized-otlp",
    )
    source_mutant(
        code,
        "            if values[\"attempt\"] is not None:\n",
        "            if False:\n",
        "drop-known-attempt-identity",
    )
    source_mutant(
        code,
        "    return (observation.identity_kind, *observation.key)\n",
        "    return (\"attempt\", *observation.key)\n",
        "remove-identity-kind-discriminator",
    )
    source_mutant(
        code,
        "    return Observation(key, source, provider, model, **number,\n",
        "    return Observation(key, source, provider, model, "
        "**{**number, \"reasoning_output_tokens\": 0},\n",
        "zero-reasoning-breakdown",
    )

    base_state = (4, 0, 0)
    base = reconcile([hook(0)], payload(native_spans(0)),
                     authority={SESSION: SessionAuthority("otlp", "openai")})
    base_expected = expected(base_state, "otlp")
    mutations = (
        ("conflicts", "conflicts", [("s", "t", "a0")]),
        ("conflict identity kinds", "conflict_identity_kinds", ["attempt"]),
        ("diagnostic conflicts", "diagnostic_conflicts", [("s", "t", "a0")]),
        ("diagnostic conflict identity kinds",
         "diagnostic_conflict_identity_kinds", ["attempt"]),
        ("excluded identity count", "excluded_without_proven_identity", 99),
        ("excluded incomplete breakdown count", "excluded_with_incomplete_breakdown", 99),
        ("excluded quarantined session count", "excluded_with_quarantined_session", 99),
        ("excluded non-authoritative source count",
         "excluded_non_authoritative_source", 99),
        ("quarantined authoritative sessions", "quarantined_authoritative_sessions",
         ["s"]),
        ("input accounting", "eligible_total_input_tokens", 1),
        ("output accounting", "eligible_total_output_tokens", 1),
    )
    for label, field, value in mutations:
        mutant = copy.copy(base)
        mutant[field] = value
        try:
            validate_result(mutant, base_expected)
        except AssertionError as caught:
            if not str(caught).startswith(label):
                raise
        else:
            raise AssertionError(f"falsified result accepted: {label}")
    two_observation_result = reconcile(
        [], payload([
            explicit_span("a1", span_id="shift-a", trace_id="shift-a-trace"),
            explicit_span("b1", span_id="shift-b", trace_id="shift-b-trace"),
        ]),
        authority={SESSION: SessionAuthority("otlp", "openai")})
    expected_two = Expected(
        entries=(("otlp", "attempt", "a1"), ("otlp", "attempt", "b1")),
        input_tokens=200, output_tokens=40)
    validate_result(two_observation_result, expected_two)
    shifted = copy.deepcopy(two_observation_result)
    first, second = shifted["observations"]
    shifted["observations"] = [
        replace(first, input_tokens=first.input_tokens + 10),
        replace(second, input_tokens=second.input_tokens - 10),
    ]
    try:
        validate_result(shifted, expected_two)
    except AssertionError as caught:
        if not str(caught).startswith("observation identities, tokens and breakdowns"):
            raise
    else:
        raise AssertionError("falsified result accepted: shifted per-observation input")
    print(f"AUTHORITATIVE_SOURCE_PASS 648 bounded states; {identity_cases} oracle cases; "
          f"6 source mutants; {len(mutations) + 1} falsified-result controls; native=false")


if __name__ == "__main__":
    main()
