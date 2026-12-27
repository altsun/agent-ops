"""Bounded known-answer verification for explicit per-session usage authority.

The oracle is a truth table over labeled synthetic attempts, not output from
the implementation. Three attempts each have one of six source states; each
state runs under no declaration, hook authority, or OTLP authority. All three
values are derived from the declared source of record: declared sessions never
combine both sources, undeclared sessions keep the attempt-keyed contract, and
OTLP-authoritative usage needs a span record identity plus the declared
provider because native spans carry neither attempt nor provider.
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
             ) -> tuple[list[str], int, int, list[str]]:
    """Independent truth table for labels -> (sources, identity, authority exclusions, keys)."""
    sources: list[str] = []
    records: list[str] = []
    excluded_identity = 0
    excluded_authority = 0
    for index, one in enumerate(state):
        present_hook = has_hook(one)
        kind = otlp_kind(one)
        if authority is None:
            if present_hook:
                sources.append("hook")
            if kind == "legacy" and not present_hook:
                sources.append("otlp")
            if kind == "native":
                excluded_identity += 1
        elif authority == "hook":
            if present_hook:
                sources.append("hook")
            if kind == "legacy":
                excluded_authority += 1
            elif kind == "native":
                excluded_identity += 1
        else:
            if kind is not None:
                sources.append("otlp")
                record_span = f"usage{index}" if kind == "native" else f"legacy{index}"
                records.append(f"otlp-record:trace:{record_span}")
            if present_hook:
                excluded_authority += 1
    return sources, excluded_identity, excluded_authority, records


def check(state: tuple[int, ...], authority: str | None) -> None:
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
    payload = {"resourceSpans": [{"scopeSpans": [{"spans": spans}]}]}
    declared = {
        None: None,
        "hook": {SESSION: SessionAuthority("hook")},
        "otlp": {SESSION: SessionAuthority("otlp", "openai")},
    }[authority]
    result = reconcile(hooks, payload, authority=declared)
    sources, excluded_identity, excluded_authority, records = expected(state, authority)
    observations = result["observations"]
    checks: list[tuple[str, bool]] = [
        ("observation count", len(observations) == len(sources)),
        ("observation sources", sorted(o.source for o in observations) == sorted(sources)),
        ("conflicts", result["conflicts"] == []),
        ("excluded identity count",
         result["excluded_without_proven_identity"] == excluded_identity),
        ("excluded incomplete breakdown count",
         result["excluded_with_incomplete_breakdown"] == 0),
        ("excluded non-authoritative source count",
         result["excluded_non_authoritative_source"] == excluded_authority),
        ("input accounting", result["eligible_total_input_tokens"] == 100 * len(sources)),
        ("output accounting", result["eligible_total_output_tokens"] == 20 * len(sources)),
    ]
    for label, passed in checks:
        if not passed:
            raise AssertionError((label, state, authority))
    for observation in observations:
        if (observation.key[0], observation.key[1]) != (SESSION, TURN):
            raise AssertionError(("observation session/turn", state, authority))
        if observation.model != MODEL or observation.model_provider != "openai":
            raise AssertionError(("model attribution", state, authority))
    if authority == "otlp":
        actual_keys = sorted(o.key[2] for o in observations if o.source == "otlp")
        if actual_keys != sorted(records):
            raise AssertionError(("otlp record identity", state, authority))


def source_mutant(source: str, old: str, new: str, label: str) -> None:
    if source.count(old) != 1:
        raise AssertionError(f"mutation anchor not unique: {label}")
    module = ModuleType("_authority_mutant_" + label)
    sys.modules[module.__name__] = module
    exec(compile(source.replace(old, new), "otlp_preview.py", "exec"), module.__dict__)
    failures = 0
    for state in product(range(6), repeat=3):
        for authority in (None, "hook", "otlp"):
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
            declared = {
                None: None,
                "hook": {SESSION: module.SessionAuthority("hook")},
                "otlp": {SESSION: module.SessionAuthority("otlp", "openai")},
            }[authority]
            try:
                result = module.reconcile(hooks, {
                    "resourceSpans": [{"scopeSpans": [{"spans": spans}]}],
                }, authority=declared)
                sources, ident, nonauth, _ = expected(state, authority)
                if (len(result["observations"]) != len(sources)
                        or sorted(o.source for o in result["observations"])
                        != sorted(sources)
                        or result["excluded_without_proven_identity"] != ident
                        or result["excluded_non_authoritative_source"] != nonauth):
                    failures += 1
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
        "        if declared_provider is not None:\n",
        "        if declared_provider is not None and values[\"attempt\"] is not None:\n",
        "require-attempt-for-authorized-otlp",
    )
    for label, field, value in (
        ("input accounting", "eligible_total_input_tokens", 1),
        ("output accounting", "eligible_total_output_tokens", 1),
        ("excluded identity count", "excluded_without_proven_identity", 99),
        ("excluded non-authoritative source count",
         "excluded_non_authoritative_source", 99),
        ("conflicts", "conflicts", [("s", "t", "a0")]),
    ):
        result = reconcile([hook(0)], {
            "resourceSpans": [{"scopeSpans": [{"spans": native_spans(0)}]}],
        }, authority={SESSION: SessionAuthority("otlp", "openai")})
        mutant = copy.copy(result)
        mutant[field] = value
        try:
            sources, ident, nonauth, records = expected((4, 0, 0), "otlp")
            if (mutant["eligible_total_input_tokens"] != 100 * len(sources)
                    or mutant["eligible_total_output_tokens"] != 20 * len(sources)
                    or mutant["excluded_without_proven_identity"] != ident
                    or mutant["excluded_non_authoritative_source"] != nonauth
                    or mutant["conflicts"]):
                raise AssertionError(label)
        except AssertionError as caught:
            if str(caught) != label:
                raise
        else:
            raise AssertionError(f"falsified result accepted: {label}")
    print("AUTHORITATIVE_SOURCE_PASS 648 bounded states; 3 source mutants; "
          "5 falsified-result controls; native=false")


if __name__ == "__main__":
    main()
