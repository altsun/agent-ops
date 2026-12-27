"""Bounded known-answer verification for explicit per-session usage authority.

The oracle is a truth table over labeled synthetic attempts, not output from
the implementation. Three attempts each have one of six source states; each
state runs under no declaration, hook authority, or OTLP authority. All three
values are derived from the declared source of record: declared sessions never
combine both sources, undeclared sessions keep the attempt-keyed contract, and
OTLP-authoritative usage keeps an explicit attempt identity when present and
otherwise needs a span record identity plus the declared provider.
"""

from __future__ import annotations

import copy
import sys
from itertools import product
from pathlib import Path
from types import ModuleType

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


def legacy_span(index: int) -> dict:
    attributes = {
        "codex.session.id": SESSION, "codex.turn.id": TURN,
        "codex.attempt.id": f"a{index}", "gen_ai.provider.name": "openai",
        "gen_ai.response.model": MODEL,
        "gen_ai.usage.input_tokens": 100, "gen_ai.usage.output_tokens": 20,
        "gen_ai.usage.input_tokens.cache_read": 10,
        "gen_ai.usage.input_tokens.cache_write": 0,
        "gen_ai.usage.output_tokens.reasoning": 3,
    }
    return {"traceId": "trace", "spanId": f"legacy{index}", "name": "model-request",
            "attributes": [attr(key, value) for key, value in attributes.items()]}


def native_span(index: int, span_id: str, parent: str | None, name: str,
                attributes: list[dict]) -> dict:
    item = {"traceId": "trace", "spanId": span_id, "name": name, "attributes": attributes}
    if parent is not None:
        item["parentSpanId"] = parent
    return item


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


def expected(state: tuple[int, ...], authority: str | None
             ) -> tuple[list[tuple[str, str]], int, int]:
    """Independent truth table: (source, key suffix) entries, identity exclusions,
    non-authoritative exclusions."""
    entries: list[tuple[str, str]] = []
    excluded_identity = 0
    excluded_authority = 0
    for index, one in enumerate(state):
        present_hook = has_hook(one)
        kind = otlp_kind(one)
        attempt = f"a{index}"
        if authority is None:
            if present_hook:
                entries.append(("hook", attempt))
            elif kind == "legacy":
                entries.append(("otlp", attempt))
            if kind == "native":
                excluded_identity += 1
        elif authority == "hook":
            if present_hook:
                entries.append(("hook", attempt))
            if kind == "legacy":
                excluded_authority += 1
            elif kind == "native":
                excluded_identity += 1
        else:
            if kind == "native":
                entries.append(("otlp", f"otlp-record:5:trace:usage{index}"))
            elif kind == "legacy":
                entries.append(("otlp", attempt))
            if present_hook:
                excluded_authority += 1
    return entries, excluded_identity, excluded_authority


def failure(label: str, state: tuple[int, ...], authority: str | None) -> None:
    raise AssertionError(f"{label}: state={state} authority={authority}")


def validate_result(state: tuple[int, ...], authority: str | None, result: dict) -> None:
    """Single validator used by real cases and by every falsified-result control."""
    entries, excluded_identity, excluded_authority = expected(state, authority)
    observations = result["observations"]
    if len(observations) != len(entries):
        failure("observation count", state, authority)
    if sorted((o.source, o.key[2]) for o in observations) != sorted(entries):
        failure("observation identities", state, authority)
    if result["conflicts"] != []:
        failure("conflicts", state, authority)
    if result["excluded_without_proven_identity"] != excluded_identity:
        failure("excluded identity count", state, authority)
    if result["excluded_with_incomplete_breakdown"] != 0:
        failure("excluded incomplete breakdown count", state, authority)
    if result["excluded_non_authoritative_source"] != excluded_authority:
        failure("excluded non-authoritative source count", state, authority)
    if result["conflicting_authoritative_sessions"] != []:
        failure("conflicting authoritative sessions", state, authority)
    if result["eligible_total_input_tokens"] != 100 * len(entries):
        failure("input accounting", state, authority)
    if result["eligible_total_output_tokens"] != 20 * len(entries):
        failure("output accounting", state, authority)
    for observation in observations:
        if (observation.key[0], observation.key[1]) != (SESSION, TURN):
            failure("observation session/turn", state, authority)
        if observation.model != MODEL or observation.model_provider != "openai":
            failure("model attribution", state, authority)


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


def check(state: tuple[int, ...], authority: str | None) -> None:
    hooks, spans = inputs(state)
    payload = {"resourceSpans": [{"scopeSpans": [{"spans": spans}]}]}
    declared = {
        None: None,
        "hook": {SESSION: SessionAuthority("hook")},
        "otlp": {SESSION: SessionAuthority("otlp", "openai")},
    }[authority]
    result = reconcile(hooks, payload, authority=declared)
    validate_result(state, authority, result)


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
            try:
                result = module.reconcile(hooks, {
                    "resourceSpans": [{"scopeSpans": [{"spans": spans}]}],
                }, authority=declared)
                validate_result(state, authority, result)
            except (AssertionError, ValueError, KeyError):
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

    source = (sys.modules[reconcile.__module__].__file__ or "")
    code = Path(source).read_text(encoding="utf-8")
    source_mutant(
        code,
        "        if observation.source == \"otlp\" and observation.key[0] in hook_sessions:\n"
        "            excluded_by_authority += 1\n"
        "        else:\n"
        "            authoritative.append(observation)\n",
        "        authoritative.append(observation)\n",
        "ignore-hook-authority",
    )
    source_mutant(
        code,
        "        elif one.key[0] in otlp_sessions:\n"
        "            excluded_by_authority += 1\n"
        "        else:\n"
        "            observations.append(one)\n",
        "        else:\n"
        "            observations.append(one)\n",
        "count-hook-under-otlp-authority",
    )
    source_mutant(
        code,
        "        if declared_provider is not None and isinstance(session_value, str):\n",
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

    state = (4, 0, 0)
    authority = "otlp"
    base = reconcile([hook(0)], {
        "resourceSpans": [{"scopeSpans": [{"spans": native_spans(0)}]}],
    }, authority={SESSION: SessionAuthority("otlp", "openai")})
    mutations = (
        ("conflicts", "conflicts", [("s", "t", "a0")]),
        ("excluded identity count", "excluded_without_proven_identity", 99),
        ("excluded incomplete breakdown count", "excluded_with_incomplete_breakdown", 99),
        ("excluded non-authoritative source count",
         "excluded_non_authoritative_source", 99),
        ("conflicting authoritative sessions", "conflicting_authoritative_sessions",
         ["s"]),
        ("input accounting", "eligible_total_input_tokens", 1),
        ("output accounting", "eligible_total_output_tokens", 1),
    )
    for label, field, value in mutations:
        mutant = copy.copy(base)
        mutant[field] = value
        try:
            validate_result(state, authority, mutant)
        except AssertionError as caught:
            if not str(caught).startswith(label + ":"):
                raise
        else:
            raise AssertionError(f"falsified result accepted: {label}")
    print("AUTHORITATIVE_SOURCE_PASS 648 bounded states; 4 source mutants; "
          f"{len(mutations)} falsified-result controls; native=false")


if __name__ == "__main__":
    main()
