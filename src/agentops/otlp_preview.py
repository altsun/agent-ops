"""Read an offline OTLP/JSON *fixture* and reconcile it with native hook events.

No transport, credentials, network, migrations or production activation.
This deliberately refuses to infer attempt identity from token totals or times.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, cast

MAX_TOKENS = 2**53 - 1
# Preview allowlist, not a claim about every native Codex OTLP exporter version.
COUNT_KEYS = {
    "gen_ai.usage.input_tokens": "input_tokens",
    "gen_ai.usage.output_tokens": "output_tokens",
    "gen_ai.usage.input_tokens.cache_read": "cached_input_tokens",
    "gen_ai.usage.input_tokens.cache_write": "cache_write_input_tokens",
    "gen_ai.usage.output_tokens.reasoning": "reasoning_output_tokens",
}
IDENTITY_KEYS = ("codex.session.id", "codex.turn.id", "codex.attempt.id")


@dataclass(frozen=True)
class Observation:
    key: tuple[str, str, str]
    source: str
    model_provider: str
    model: str
    input_tokens: int
    output_tokens: int
    cached_input_tokens: int
    cache_write_input_tokens: int
    reasoning_output_tokens: int

    def comparable(self) -> tuple[Any, ...]:
        return (self.model_provider, self.model, self.input_tokens, self.output_tokens,
                self.cached_input_tokens, self.cache_write_input_tokens,
                self.reasoning_output_tokens)


class _IncompleteBreakdown(ValueError):
    """An otherwise attributable source did not report every breakdown."""


def strict_count(value: object) -> int:
    if type(value) is not int or not 0 <= value <= MAX_TOKENS:
        raise ValueError("invalid_token_count")
    return value


def _make(key: tuple[str, str, str], source: str, provider: object,
          model: object, counts: dict[str, object]) -> Observation:
    if any(not isinstance(value, str) or not value or len(value) > 128 for value in key):
        raise ValueError("missing_attempt_identity")
    if provider not in ("openai", "deepseek") or not isinstance(model, str) or not model:
        raise ValueError("unverified_provider_or_model")
    required = {"input_tokens", "output_tokens"}
    if any(counts.get(name) is None for name in required):
        raise ValueError("unknown_total_tokens")
    number: dict[str, int] = {}
    incomplete = False
    for name in COUNT_KEYS.values():
        value = counts.get(name)
        if value is None:
            # Native usage emits present-but-unknown optional counters as None.
            incomplete = True
            continue
        number[name] = strict_count(value)
    if incomplete or len(number) != len(COUNT_KEYS):
        raise _IncompleteBreakdown("unknown_token_breakdown")
    if (number["cached_input_tokens"] + number["cache_write_input_tokens"]
            > number["input_tokens"]
            or number["reasoning_output_tokens"] > number["output_tokens"]):
        raise ValueError("invalid_token_partition")
    return Observation(key, source, provider, model, **number)


def _hook_observation(event: dict[str, Any]) -> Observation | None:
    """Existing native capture has attempt_id=None; do not fabricate one."""
    if event.get("event_kind") != "model.request.finished":
        return None
    key = tuple(event.get(field) for field in
                ("native_session_id", "native_turn_id", "native_attempt_id"))
    if any(not isinstance(v, str) or not v for v in key):
        return None
    usage = event.get("usage")
    if not isinstance(usage, dict) or usage.get("semantics") != "attempt_delta":
        return None
    return _make(cast(tuple[str, str, str], key), "hook",
                 event.get("model_provider"), event.get("model"), usage)


def hook_observation(event: dict[str, Any]) -> Observation | None:
    """An incomplete token breakdown cannot participate in preview pricing."""
    try:
        return _hook_observation(event)
    except _IncompleteBreakdown:
        return None


def _attributes(attributes: object) -> dict[str, object]:
    if not isinstance(attributes, list):
        raise ValueError("invalid_otlp_attributes")
    result: dict[str, object] = {}
    for item in attributes:
        if not isinstance(item, dict) or not isinstance(item.get("key"), str):
            raise ValueError("invalid_otlp_attribute")
        key = item["key"]
        if key in result:
            raise ValueError("ambiguous_otlp_attribute")
        value = item.get("value")
        if not isinstance(value, dict) or len(value) != 1:
            raise ValueError("invalid_otlp_value")
        datatype, raw = next(iter(value.items()))
        if datatype == "intValue":
            if type(raw) is int:
                raw = str(raw)
            if not isinstance(raw, str) or not raw.isascii() or not raw.isdecimal():
                raise ValueError("invalid_otlp_int")
            parsed: object = int(raw)
        elif datatype == "stringValue" and isinstance(raw, str):
            parsed = raw
        else:
            # Ignore unrelated OTLP attribute types, but never turn bool into a token count.
            parsed = None
        result[key] = parsed
    return result


def _collect_otlp(payload: dict[str, Any]) -> tuple[list[Observation], int, int]:
    """Return complete spans and distinct incomplete-identity and breakdown counts.

    OTLP content may include sensitive prompt attributes. They are discarded.
    Caller must provide a trusted, bounded offline fixture and never log payloads.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get("resourceSpans"), list):
        raise ValueError("invalid_otlp_json")
    accepted: list[Observation] = []
    skipped = incomplete = 0
    for resource in payload["resourceSpans"]:
        if not isinstance(resource, dict):
            raise ValueError("invalid_resource")
        for scope in resource.get("scopeSpans", []):
            if not isinstance(scope, dict):
                raise ValueError("invalid_scope")
            for span in scope.get("spans", []):
                if not isinstance(span, dict):
                    raise ValueError("invalid_span")
                attrs = _attributes(span.get("attributes", []))
                # Ignore ordinary non-generation spans; do not count the same total at
                # both session/agent and generation levels.
                if not all(k in attrs for k in COUNT_KEYS if k in
                           ("gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens")):
                    continue
                key = tuple(attrs.get(k) for k in IDENTITY_KEYS)
                if any(not isinstance(v, str) or not v for v in key):
                    skipped += 1
                    continue
                counts = {name: attrs[attr] for attr, name in COUNT_KEYS.items()
                          if attr in attrs}
                try:
                    accepted.append(_make(cast(tuple[str, str, str], key), "otlp",
                                          attrs.get("gen_ai.provider.name"),
                                          attrs.get("gen_ai.response.model"), counts))
                except _IncompleteBreakdown:
                    incomplete += 1
    return accepted, skipped, incomplete


def otlp_observations(payload: dict[str, Any]) -> tuple[list[Observation], int]:
    """Return complete spans and the sum of attributable-candidate exclusions."""
    accepted, unidentified, incomplete = _collect_otlp(payload)
    return accepted, unidentified + incomplete


def reconcile(hooks: Iterable[dict[str, Any]], otlp: dict[str, Any]) -> dict[str, Any]:
    """At most one attributed usage charge per attempt; disagreement is quarantined."""
    observations, excluded, incomplete = _collect_otlp(otlp)
    for event in hooks:
        try:
            one = _hook_observation(event)
        except _IncompleteBreakdown:
            incomplete += 1
            continue
        if one is None:
            excluded += 1
        else:
            observations.append(one)
    buckets: dict[tuple[str, str, str], list[Observation]] = {}
    for observation in observations:
        buckets.setdefault(observation.key, []).append(observation)
    accepted: list[Observation] = []
    conflicts: list[tuple[str, str, str]] = []
    for key, items in sorted(buckets.items()):
        if len({item.comparable() for item in items}) != 1:
            conflicts.append(key)
        else:
            accepted.append(next((item for item in items if item.source == "hook"), items[0]))
    return {"observations": accepted, "conflicts": conflicts,
            "excluded_without_proven_identity": excluded,
            "excluded_with_incomplete_breakdown": incomplete,
            "eligible_total_input_tokens": sum(v.input_tokens for v in accepted),
            "eligible_total_output_tokens": sum(v.output_tokens for v in accepted)}
