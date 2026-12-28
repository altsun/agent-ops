"""Read an offline OTLP/JSON *fixture* and reconcile it with native hook events.

No transport, credentials, network, migrations or production activation.
This deliberately refuses to infer attempt identity from token totals or times.

The usage attribute names and cross-span relationship below cover both the
original preview fixture and the native Codex 0.167.0/0.177.4 traces recorded
in ``verification/codex-plugin-otel/native-acceptance-2026-12-20.md``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, cast

MAX_TOKENS = 2**53 - 1
MAX_SPAN_DEPTH = 128
_TRY_SPAN = "try_run_sampling_request"
_SAMPLING_SPAN = "codex.sampling"
_NATIVE_REQUIRED_PATH = (
    "handle_responses", "receiving_stream", _TRY_SPAN, "run_sampling_request",
)
# Preview fixture names first, then native names emitted by Codex 0.167.0/0.177.4.
COUNT_ALIASES: dict[str, tuple[str, ...]] = {
    "input_tokens": ("gen_ai.usage.input_tokens",),
    "output_tokens": ("gen_ai.usage.output_tokens",),
    "cached_input_tokens": ("gen_ai.usage.input_tokens.cache_read",
                            "gen_ai.usage.cache_read.input_tokens"),
    "cache_write_input_tokens": ("gen_ai.usage.input_tokens.cache_write",
                                 "gen_ai.usage.cache_write.input_tokens"),
    "reasoning_output_tokens": ("gen_ai.usage.output_tokens.reasoning",
                                "codex.usage.reasoning_output_tokens"),
}
TOTAL_ATTRIBUTES = ("gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens")
IDENTITY_ALIASES: dict[str, tuple[str, ...]] = {
    "session": ("codex.session.id", "conversation.id"),
    "turn": ("codex.turn.id", "turn.id", "turn_id"),
    "attempt": ("codex.attempt.id",),
}
PROVIDER_ATTRIBUTES = ("gen_ai.provider.name",)
MODEL_ATTRIBUTES = ("gen_ai.response.model", "model")
_USAGE_ATTRIBUTES = frozenset(
    attr for aliases in COUNT_ALIASES.values() for attr in aliases
)
_LEGACY_IDENTITY_KEYS = frozenset({"codex.session.id", "codex.turn.id", "codex.attempt.id"})
_RELEVANT_ATTRIBUTES = frozenset(
    attr
    for aliases in (*COUNT_ALIASES.values(), *IDENTITY_ALIASES.values(),
                    PROVIDER_ATTRIBUTES, MODEL_ATTRIBUTES)
    for attr in aliases
)
# ``gen_ai.response.model`` belongs to a legacy span-local observation; the
# generic native ``model`` key is only accepted on the observed ancestor roles.
_CANDIDATE_ATTRIBUTES = _RELEVANT_ATTRIBUTES - {"model"}
# A complete legacy identity triple keeps the original span-local attribute contract.
_LEGACY_CANDIDATE_ATTRIBUTES = (
    _USAGE_ATTRIBUTES | _LEGACY_IDENTITY_KEYS | frozenset(PROVIDER_ATTRIBUTES)
    | {"gen_ai.response.model"}
)
_OBSERVED_INHERITED_ATTRIBUTES: dict[str, frozenset[str]] = {
    _TRY_SPAN: frozenset({"turn_id", "model"}),
    "run_sampling_request": frozenset({"turn_id", "model"}),
    "run_turn": frozenset({"conversation.id", "turn.id"}),
}
_SAMPLING_CHILD_ATTRIBUTES = frozenset({"conversation.id", "turn.id"})
_ATTEMPT_IDENTITY = "attempt"
_OTLP_RECORD_IDENTITY = "otlp-record"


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
    # Which identity domain ``key[2]`` belongs to: a provider attempt
    # identifier, or an OTLP span record fallback key.
    identity_kind: str = _ATTEMPT_IDENTITY

    def comparable(self) -> tuple[Any, ...]:
        return (self.model_provider, self.model, self.input_tokens, self.output_tokens,
                self.cached_input_tokens, self.cache_write_input_tokens,
                self.reasoning_output_tokens)


class _IncompleteBreakdown(ValueError):
    """An otherwise attributable source did not report every breakdown."""


@dataclass(frozen=True)
class SessionAuthority:
    """Caller-declared source of record for one native session's usage.

    ``hook`` admits only hook-attributed observations for the session.
    ``otlp`` uses that session's OTLP usage spans as the source of record; the
    caller supplies the model provider because native Codex spans carry none.
    This declaration is trusted operator input, never evidence read from
    telemetry. Undeclared sessions keep the default attempt-keyed contract.
    """

    source: str
    model_provider: str | None = None

    def __post_init__(self) -> None:
        if self.source not in ("hook", "otlp"):
            raise ValueError("invalid_authoritative_source")
        if self.source == "hook":
            if self.model_provider is not None:
                raise ValueError("invalid_authoritative_provider")
        elif self.model_provider not in ("openai", "deepseek"):
            raise ValueError("unverified_authoritative_provider")


@dataclass(frozen=True)
class _Span:
    trace_id: str | None
    span_id: str | None
    parent_id: str | None
    name: str | None
    attrs: dict[str, object]
    ambiguous: frozenset[str]
    counter_errors: tuple[str, ...] = ()


_SamplingChildEvidence = tuple[tuple[_Span, frozenset[str]], ...]
_SamplingChildCache = dict[
    tuple[str, str], tuple[_SamplingChildEvidence, str | None]
]


def _candidate_scope(span: _Span) -> frozenset[str]:
    """Prefer the canonical legacy attributes when that identity triple is present."""
    if _complete_legacy_identity(span):
        return _LEGACY_CANDIDATE_ATTRIBUTES
    return _CANDIDATE_ATTRIBUTES


def _complete_legacy_identity(span: _Span) -> bool:
    return all(isinstance(span.attrs.get(key), str) and span.attrs.get(key)
               for key in _LEGACY_IDENTITY_KEYS)


def _ownership_evidence(span: _Span) -> tuple[object, ...]:
    """Ownership attributes only: usage disagreement is a bucket conflict.

    Two records with one trace/span ID but different identity, provider or
    model evidence are ambiguous and fail closed as before. Differences only in
    usage counters stay as separate records for the conflict bucket.
    """
    attributes = tuple(sorted(
        (key, value) for key, value in span.attrs.items()
        if key in _RELEVANT_ATTRIBUTES and key not in _USAGE_ATTRIBUTES
    ))
    ambiguous = frozenset(
        key for key in span.ambiguous
        if key in _RELEVANT_ATTRIBUTES and key not in _USAGE_ATTRIBUTES
    )
    return (span.trace_id, span.span_id, span.parent_id, span.name, attributes, ambiguous)


def strict_count(value: object) -> int:
    if type(value) is not int or not 0 <= value <= MAX_TOKENS:
        raise ValueError("invalid_token_count")
    return value


def _validated_usage(counts: dict[str, object]) -> dict[str, int]:
    required = {"input_tokens", "output_tokens"}
    if any(counts.get(name) is None for name in required):
        raise ValueError("unknown_total_tokens")
    number: dict[str, int] = {}
    incomplete = False
    for name in COUNT_ALIASES:
        value = counts.get(name)
        if value is None:
            # Native usage emits present-but-unknown optional counters as None.
            incomplete = True
            continue
        number[name] = strict_count(value)
    if incomplete or len(number) != len(COUNT_ALIASES):
        raise _IncompleteBreakdown("unknown_token_breakdown")
    if (number["cached_input_tokens"] + number["cache_write_input_tokens"]
            > number["input_tokens"]
            or number["reasoning_output_tokens"] > number["output_tokens"]):
        raise ValueError("invalid_token_partition")
    return number


def _validate_reported_usage(counts: dict[str, object]) -> None:
    """Validate present counter values without requiring every total field."""
    for name in COUNT_ALIASES:
        value = counts.get(name)
        if value is not None:
            strict_count(value)


def _make(key: tuple[str, str, str], source: str, provider: object,
          model: object, counts: dict[str, object],
          identity_kind: str = _ATTEMPT_IDENTITY) -> Observation:
    if any(not isinstance(value, str) or not value or len(value) > 128 for value in key):
        raise ValueError("missing_attempt_identity")
    if provider not in ("openai", "deepseek") or not isinstance(model, str) or not model:
        raise ValueError("unverified_provider_or_model")
    number = _validated_usage(counts)
    return Observation(key, source, provider, model, **number,
                       identity_kind=identity_kind)


def _hook_observation(event: dict[str, Any]) -> Observation | None:
    """Use only a native_attempt_id actually supplied by the source."""
    if event.get("event_kind") != "model.request.finished":
        return None
    key = tuple(event.get(field) for field in
                ("native_session_id", "native_turn_id", "native_attempt_id"))
    if any(not isinstance(v, str) or not v for v in key):
        return None
    usage = event.get("usage")
    if not isinstance(usage, dict) or usage.get("semantics") != "attempt_delta":
        return None
    provider = event.get("model_provider")
    model = event.get("model")
    # Schema-valid capture may persist a null provider/model when config cannot
    # attribute them. Exclude that hook without discarding the rest of the batch.
    if not isinstance(provider, str) or not provider or not isinstance(model, str) or not model:
        return None
    # Missing required totals are also schema-valid in stored native events.
    if usage.get("input_tokens") is None or usage.get("output_tokens") is None:
        raise _IncompleteBreakdown("unknown_total_tokens")
    return _make(cast(tuple[str, str, str], key), "hook", provider, model, usage)


def hook_observation(event: dict[str, Any]) -> Observation | None:
    """An incomplete token breakdown cannot participate in preview pricing."""
    try:
        return _hook_observation(event)
    except _IncompleteBreakdown:
        return None


def _attributes(
    attributes: object,
) -> tuple[dict[str, object], frozenset[str], tuple[str, ...]]:
    """Parse scalar attributes; remember duplicates and counter parse failures.

    Invalid numeric syntax on a usage-counter key is recorded so a declared
    OTLP session can be quarantined later. Other malformed attributes still
    fail the whole payload exactly as before.
    """
    if not isinstance(attributes, list):
        raise ValueError("invalid_otlp_attributes")
    result: dict[str, object] = {}
    ambiguous: set[str] = set()
    counter_errors: list[str] = []
    for item in attributes:
        if not isinstance(item, dict) or not isinstance(item.get("key"), str):
            raise ValueError("invalid_otlp_attribute")
        key = item["key"]
        if key in result or key in ambiguous:
            ambiguous.add(key)
            continue
        value = item.get("value")
        if not isinstance(value, dict) or len(value) != 1:
            if key in _USAGE_ATTRIBUTES:
                counter_errors.append("invalid_otlp_value")
                result[key] = None
                continue
            raise ValueError("invalid_otlp_value")
        datatype, raw = next(iter(value.items()))
        if datatype == "intValue":
            if type(raw) is int:
                try:
                    raw = str(raw)
                except ValueError:
                    raw = None
            if not isinstance(raw, str) or not raw.isascii() or not raw.isdecimal():
                if key in _USAGE_ATTRIBUTES:
                    counter_errors.append("invalid_otlp_int")
                    result[key] = None
                    continue
                raise ValueError("invalid_otlp_int")
            try:
                parsed: object = int(raw)
            except ValueError:
                if key in _USAGE_ATTRIBUTES:
                    counter_errors.append("invalid_otlp_int")
                    result[key] = None
                    continue
                raise ValueError("invalid_otlp_int") from None
        elif datatype == "stringValue" and isinstance(raw, str):
            parsed = raw
        else:
            # Ignore unrelated OTLP attribute types, but never turn bool into a token count.
            if key in _USAGE_ATTRIBUTES:
                counter_errors.append("invalid_otlp_value_type")
                result[key] = None
                continue
            parsed = None
        result[key] = parsed
    return result, frozenset(ambiguous), tuple(counter_errors)


def _optional_string(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _has_overlong_identity(span: _Span) -> bool:
    values = [
        span.attrs.get(alias)
        for aliases in IDENTITY_ALIASES.values()
        for alias in aliases
    ]
    return any(isinstance(value, str) and len(value) > 128 for value in values)


def _span_parents(records: list[_Span]) -> dict[tuple[str, str], _Span | None]:
    index: dict[tuple[str, str], _Span | None] = {}
    for record in records:
        if record.trace_id is None or record.span_id is None:
            continue
        key = (record.trace_id, record.span_id)
        if key not in index:
            index[key] = record
        else:
            existing = index[key]
            if (existing is not None
                    and _ownership_evidence(existing) != _ownership_evidence(record)):
                # Two different spans claiming one identity cannot be used for correlation.
                index[key] = None
    return index


def _children(records: list[_Span]) -> dict[tuple[str, str], list[_Span]]:
    result: dict[tuple[str, str], list[_Span]] = {}
    for record in records:
        if (record.trace_id is not None and record.span_id is not None
                and record.parent_id is not None):
            result.setdefault((record.trace_id, record.parent_id), []).append(record)
    return result


def _span_chain(candidate: _Span, parents: dict[tuple[str, str], _Span | None]) -> list[_Span]:
    """Return candidate first, then its resolvable ancestors in the same trace."""
    chain = [candidate]
    seen: set[tuple[str, str]] = set()
    current = candidate
    while current.trace_id is not None and current.span_id is not None \
            and current.parent_id is not None:
        key = (current.trace_id, current.parent_id)
        if key in seen:
            raise ValueError("cyclic_otlp_parentage")
        seen.add(key)
        if key not in parents:
            break
        parent = parents[key]
        if parent is None:
            # Distinguish a conflicting duplicate record from a missing ancestor.
            raise ValueError("ambiguous_otlp_span_identity")
        chain.append(parent)
        if len(chain) >= MAX_SPAN_DEPTH:
            # Correlation beyond the bounded traversal simply remains unresolved.
            break
        current = parent
    return chain


def _authoritative_record_key(span: _Span) -> str | None:
    """The OTLP span record's stable key, never a provider attempt identifier.

    The trace length prefix keeps arbitrary trace/span strings unambiguous, so
    two distinct span records can never collapse into one key via a delimiter.
    """
    if span.trace_id is None or span.span_id is None:
        return None
    key = f"otlp-record:{len(span.trace_id)}:{span.trace_id}:{span.span_id}"
    return key if len(key) <= 128 else None


def _bucket_key(observation: Observation) -> tuple[str, str, str, str]:
    """Prefix the identity kind so attempt text and record keys never coalesce."""
    return (observation.identity_kind, *observation.key)


def _usage_claims_conflict(claims: list[dict[str, object]]) -> bool:
    for name in COUNT_ALIASES:
        values: set[object] = {
            claim[name] for claim in claims if claim.get(name) is not None
        }
        if len(values) > 1:
            return True
    return False


def _native_correlation_chain(chain: list[_Span]) -> list[_Span]:
    """Keep the directly observed role path, with optional adjacent run_turn."""
    end = len(_NATIVE_REQUIRED_PATH)
    if tuple(span.name for span in chain[:end]) != _NATIVE_REQUIRED_PATH:
        return []
    if len(chain) > end and chain[end].name == "run_turn":
        end += 1
    return chain[:end]


def _attribution_spans(
    candidate: _Span,
    chain: list[_Span],
    children: dict[tuple[str, str], list[_Span]],
    parents: dict[tuple[str, str], _Span | None],
    sampling_cache: _SamplingChildCache | None = None,
) -> list[tuple[_Span, frozenset[str]]]:
    """Return spans allowed to contribute identity, provider and model.

    Native 0.167.0/0.177.4 puts ``conversation.id``/``turn.id`` on the
    ``codex.sampling`` child of ``try_run_sampling_request`` (and sometimes on
    an exported ``run_turn`` ancestor), ``turn_id``/``model`` on the two
    sampling-request ancestors, and usage only on the candidate. Each observed
    span role may contribute only the keys observed on that role. Unrelated
    spans and unexpected keys on ancestors are never consulted.
    """
    related: list[tuple[_Span, frozenset[str]]] = [(candidate, _candidate_scope(candidate))]
    for span in chain[1:]:
        allowed = _OBSERVED_INHERITED_ATTRIBUTES.get(span.name or "")
        if allowed is not None:
            related.append((span, allowed))
    for span in chain:
        if (span.name != _TRY_SPAN or span.trace_id is None
                or span.span_id is None):
            continue
        key = (span.trace_id, span.span_id)
        if sampling_cache is not None and key in sampling_cache:
            evidence, diagnostic = sampling_cache[key]
            if diagnostic is not None:
                raise ValueError(diagnostic)
        else:
            collected: list[tuple[_Span, frozenset[str]]] = []
            diagnostic = None
            for child in children.get(key, ()):
                if child.name != _SAMPLING_SPAN:
                    continue
                if (child.trace_id is not None and child.span_id is not None
                        and (child.trace_id, child.span_id) in parents
                        and parents[(child.trace_id, child.span_id)] is None):
                    diagnostic = "ambiguous_otlp_span_identity"
                    break
                collected.append((child, _SAMPLING_CHILD_ATTRIBUTES))
            evidence = tuple(collected)
            if sampling_cache is not None:
                sampling_cache[key] = (evidence, diagnostic)
            if diagnostic is not None:
                raise ValueError(diagnostic)
        related.extend(evidence)
    return related


def _field(spans: list[tuple[_Span, frozenset[str]]],
           aliases: tuple[str, ...]) -> str | None:
    """Take one non-empty string value shared by all annotated related spans."""
    values: set[str] = set()
    for span, allowed in spans:
        for attr in aliases:
            if attr not in allowed:
                continue
            if attr in span.ambiguous:
                raise ValueError("ambiguous_otlp_attribute")
            value = span.attrs.get(attr)
            if isinstance(value, str) and value:
                values.add(value)
    if len(values) > 1:
        raise ValueError("ambiguous_span_identity")
    return next(iter(values), None)


def _native_counts(span: _Span) -> dict[str, object]:
    counts: dict[str, object] = {}
    for name, aliases in COUNT_ALIASES.items():
        reported: list[object] = []
        for attr in aliases:
            if attr in span.ambiguous:
                raise ValueError("ambiguous_otlp_attribute")
            if attr in span.attrs:
                reported.append(span.attrs[attr])
        if len(reported) > 1 and any(value != reported[0] for value in reported[1:]):
            raise ValueError("conflicting_otlp_usage_attributes")
        if reported:
            counts[name] = reported[0]
    return counts


def _cycle_tolerant_span_chain(
    span: _Span,
    parents: dict[tuple[str, str], _Span | None],
) -> tuple[list[_Span], tuple[str, str] | None]:
    """Follow parents for declaration membership without raising on cycles."""
    chain = [span]
    known: set[tuple[str, str]] = set()
    if span.trace_id is not None and span.span_id is not None:
        known.add((span.trace_id, span.span_id))
    current = span
    while (current.trace_id is not None and current.span_id is not None
           and current.parent_id is not None):
        key = (current.trace_id, current.parent_id)
        if key in known:
            break
        known.add(key)
        if key not in parents:
            break
        parent = parents[key]
        if parent is None:
            return chain, key
        chain.append(parent)
        if len(chain) >= MAX_SPAN_DEPTH:
            break
        current = parent
    return chain, None


def _declared_attribution_candidates(
    records: list[_Span],
    parents: dict[tuple[str, str], _Span | None],
    children: dict[tuple[str, str], list[_Span]],
    declared_sessions: set[str],
    sampling_cache: _SamplingChildCache | None = None,
) -> dict[int, str | None]:
    """Identify partial candidates whose permitted chain names a declared session."""
    if not declared_sessions:
        return {}

    def has_declared_session(
        related: list[tuple[_Span, frozenset[str]]],
    ) -> bool:
        return any(
            alias in allowed
            and isinstance(source.attrs.get(alias), str)
            and source.attrs.get(alias) in declared_sessions
            for source, allowed in related
            for alias in IDENTITY_ALIASES["session"]
        )

    records_by_identity: dict[tuple[str, str], list[_Span]] = {}
    for record in records:
        if record.trace_id is not None and record.span_id is not None:
            records_by_identity.setdefault(
                (record.trace_id, record.span_id), []).append(record)
    roles_by_identity = {
        identity: frozenset(copy.name for copy in copies)
        for identity, copies in records_by_identity.items()
    }
    session_roles = {
        role: tuple(
            alias for alias in IDENTITY_ALIASES["session"]
            if alias in allowed)
        for role, allowed in _OBSERVED_INHERITED_ATTRIBUTES.items()
        if any(alias in allowed for alias in IDENTITY_ALIASES["session"])
    }
    role_session_evidence: dict[
        tuple[tuple[str, str], str], tuple[frozenset[str], str | None]
    ] = {}
    if session_roles:
        for identity, copies in records_by_identity.items():
            names = {copy.name for copy in copies}
            for role, aliases in session_roles.items():
                if role not in names:
                    continue
                values: set[str] = set()
                diagnostic: str | None = None
                for copy in copies:
                    if copy.name != role:
                        continue
                    for alias in aliases:
                        if alias in copy.ambiguous:
                            diagnostic = "ambiguous_otlp_attribute"
                        value = copy.attrs.get(alias)
                        if isinstance(value, str) and value:
                            values.add(value)
                if len(values) > 1 and diagnostic is None:
                    diagnostic = "ambiguous_span_identity"
                role_session_evidence[(identity, role)] = (
                    frozenset(values), diagnostic)

    result: dict[int, str | None] = {}
    for record in records:
        if not ((set(record.attrs) | set(record.ambiguous)) & _USAGE_ATTRIBUTES):
            continue
        if all(key in record.attrs for key in TOTAL_ATTRIBUTES):
            continue
        candidate_scope = _candidate_scope(record)
        if any(
            alias in candidate_scope
            and isinstance(record.attrs.get(alias), str)
            and record.attrs.get(alias) in declared_sessions
            for alias in IDENTITY_ALIASES["session"]
        ):
            result[id(record)] = None
            continue
        try:
            if _complete_legacy_identity(record):
                chain: list[_Span] = [record]
                needs_native_identity = False
                ambiguous_parent = None
            else:
                anchored_legacy = record.name == "model-request" and any(
                    _optional_string(record.attrs.get(key)) is not None
                    for key in ("codex.session.id", "codex.turn.id")
                )
                needs_native_identity = not (
                    anchored_legacy or _complete_legacy_identity(record))
                chain, ambiguous_parent = _cycle_tolerant_span_chain(
                    record, parents)
            if ambiguous_parent is not None:
                prefix_chain = (
                    _native_correlation_chain(chain)
                    if needs_native_identity else chain)
                related_prefix = _attribution_spans(
                    record, prefix_chain, children, parents, sampling_cache)
                prefix_session = _field(
                    related_prefix, IDENTITY_ALIASES["session"])
                if has_declared_session(related_prefix):
                    result[id(record)] = None
                    continue
                if needs_native_identity:
                    end = len(_NATIVE_REQUIRED_PATH)
                    chain_names = tuple(span.name for span in chain)
                    prefix_length = min(len(chain), end)
                    if (chain_names[:prefix_length]
                            != _NATIVE_REQUIRED_PATH[:prefix_length]):
                        continue
                    parent_roles = roles_by_identity.get(
                        ambiguous_parent, frozenset())
                    if len(chain) < end:
                        expected = _NATIVE_REQUIRED_PATH[len(chain)]
                        if expected in parent_roles:
                            result[id(record)] = None
                        continue
                    if len(chain) != end or "run_turn" not in parent_roles:
                        continue
                    possible_values, diagnostic = role_session_evidence.get(
                        (ambiguous_parent, "run_turn"), (frozenset(), None))
                    if diagnostic is not None:
                        result[id(record)] = diagnostic
                        continue
                    if prefix_session is None:
                        result[id(record)] = None
                        continue
                    if possible_values - {prefix_session}:
                        result[id(record)] = "ambiguous_span_identity"
                    continue
                if (roles_by_identity.get(ambiguous_parent, frozenset())
                        & _OBSERVED_INHERITED_ATTRIBUTES.keys()):
                    result[id(record)] = None
                continue
            if needs_native_identity:
                chain = _native_correlation_chain(chain)
            related = _attribution_spans(
                record, chain, children, parents, sampling_cache)
            _field(related, IDENTITY_ALIASES["session"])
        except ValueError as error:
            result[id(record)] = str(error)
            continue
        if has_declared_session(related):
            result[id(record)] = None
    return result


def _collect_otlp(
    payload: dict[str, Any],
    otlp_authority: Mapping[str, str] | None = None,
    hook_authority: set[str] | None = None,
) -> tuple[list[Observation], int, int, int, frozenset[str], int,
           frozenset[tuple[str, str, str, str]],
           frozenset[tuple[str, str, str, str]]]:
    """Return complete spans and distinct incomplete-identity and breakdown counts.

    OTLP content may include sensitive prompt attributes. They are discarded.
    Caller must provide a trusted, bounded offline fixture and never log payloads.

    ``otlp_authority`` maps an explicitly declared OTLP-authoritative session to
    its declared model provider. Those sessions admit a native usage span
    without an attempt attribute, keyed by the OTLP span record identity.
    ``hook_authority`` names sessions whose OTLP spans are excluded as
    non-authoritative before any usage-counter validation.
    A session whose explicit provider contradicts that declaration, or whose
    authoritative usage fails token validation, is quarantined and returned
    separately rather than aborting the whole batch.
    """
    if not isinstance(payload, dict) or not isinstance(payload.get("resourceSpans"), list):
        raise ValueError("invalid_otlp_json")
    records: list[_Span] = []
    for resource in payload["resourceSpans"]:
        if not isinstance(resource, dict):
            raise ValueError("invalid_resource")
        for scope in resource.get("scopeSpans", []):
            if not isinstance(scope, dict):
                raise ValueError("invalid_scope")
            for span in scope.get("spans", []):
                if not isinstance(span, dict):
                    raise ValueError("invalid_span")
                attrs, ambiguous, counter_errors = _attributes(span.get("attributes", []))
                records.append(_Span(
                    _optional_string(span.get("traceId")),
                    _optional_string(span.get("spanId")),
                    _optional_string(span.get("parentSpanId")),
                    _optional_string(span.get("name")),
                    attrs, ambiguous, counter_errors,
                ))
    parents = _span_parents(records)
    children = _children(records)
    sampling_cache: _SamplingChildCache = {}
    declared_sessions = set(otlp_authority or ()) | set(hook_authority or ())
    declared_candidates = _declared_attribution_candidates(
        records, parents, children, declared_sessions, sampling_cache)
    accepted: list[Observation] = []
    skipped = incomplete = quarantined_excluded = 0
    quarantined_sessions: set[str] = set()
    excluded_hook_authority = 0
    claims: dict[
        tuple[tuple[str, str, str, str], str, str],
        list[dict[str, object]],
    ] = {}
    admitted_claim_records: set[
        tuple[tuple[str, str, str, str], str, str]
    ] = set()
    for span in records:
        # Ignore ordinary non-generation spans; do not count the same total at
        # both session/agent and generation levels.
        missing_totals = not all(key in span.attrs for key in TOTAL_ATTRIBUTES)
        if missing_totals:
            hard_errors = [
                error for error in span.counter_errors
                if error != "invalid_otlp_value_type"
            ]
            if (not hard_errors
                    and not (set(span.attrs) & _USAGE_ATTRIBUTES)
                    and not (span.ambiguous & _USAGE_ATTRIBUTES)):
                continue
            # Partial usage candidates fall through identity and authority
            # handling so they can contribute claims, quarantine or exclude
            # without ever becoming eligible observations.
        if span.trace_id is not None and span.span_id is not None:
            identity = (span.trace_id, span.span_id)
            if (not missing_totals
                    and identity in parents and parents[identity] is None):
                raise ValueError("ambiguous_otlp_span_identity")
        # Only keys used from this candidate (legacy or native contract) matter.
        candidate_attributes = _candidate_scope(span)
        if (not missing_totals
                and span.ambiguous & (candidate_attributes - _USAGE_ATTRIBUTES)):
            raise ValueError("ambiguous_otlp_attribute")
        counter_error: str | None = None
        counter_error_soft = False
        counter_error_from_counts = False
        counts: dict[str, object] = {}
        hard_errors = [
            error for error in span.counter_errors
            if error != "invalid_otlp_value_type"
        ]
        if hard_errors:
            counter_error = hard_errors[0]
        else:
            if span.counter_errors:
                counter_error = span.counter_errors[0]
                counter_error_soft = True
            try:
                counts = _native_counts(span)
            except ValueError as error:
                counter_error = str(error)
                counter_error_soft = False
                counter_error_from_counts = True
        values: dict[str, str | None] = {}
        provider: str | None = None
        model: str | None = None
        complete = False
        needs_native_identity = False
        linked_incomplete = False
        related: list[tuple[_Span, frozenset[str]]] | None = None
        try:
            # Only the complete canonical legacy triple keeps the merge-base
            # span-local shortcut. Native attribution always validates its links.
            if _complete_legacy_identity(span):
                own: list[tuple[_Span, frozenset[str]]] = [(span, candidate_attributes)]
                values = {name: _field(own, aliases)
                          for name, aliases in IDENTITY_ALIASES.items()}
                provider = _field(own, PROVIDER_ATTRIBUTES)
                model = _field(own, MODEL_ATTRIBUTES)
                complete = (not any(value is None for value in values.values())
                            and provider is not None and model is not None)
            if not complete:
                chain = _span_chain(span, parents)
                anchored_legacy = span.name == "model-request" and any(
                    _optional_string(span.attrs.get(key)) is not None
                    for key in ("codex.session.id", "codex.turn.id")
                )
                needs_native_identity = not (anchored_legacy or _complete_legacy_identity(span))
                if needs_native_identity:
                    chain = _native_correlation_chain(chain)
                    if not chain:
                        local_session: str | None = None
                        if otlp_authority is not None or hook_authority is not None:
                            try:
                                local_session = _field(
                                    [(span, candidate_attributes)],
                                    IDENTITY_ALIASES["session"])
                            except ValueError:
                                local_session = None
                        if isinstance(local_session, str):
                            if (hook_authority is not None
                                    and local_session in hook_authority):
                                excluded_hook_authority += 1
                                continue
                            declared_local = (
                                otlp_authority.get(local_session)
                                if otlp_authority is not None else None
                            )
                            if declared_local is not None:
                                if _has_overlong_identity(span):
                                    skipped += 1
                                    continue
                                local_provider = _field(
                                    [(span, candidate_attributes)], PROVIDER_ATTRIBUTES)
                                if (local_provider is not None
                                        and local_provider != declared_local):
                                    quarantined_sessions.add(local_session)
                                    quarantined_excluded += 1
                                    continue
                                if counter_error is not None:
                                    quarantined_sessions.add(local_session)
                                    quarantined_excluded += 1
                                    continue
                                if missing_totals:
                                    try:
                                        _validate_reported_usage(counts)
                                    except ValueError:
                                        quarantined_sessions.add(local_session)
                                        quarantined_excluded += 1
                                        continue
                                    continue
                                try:
                                    _validated_usage(counts)
                                except _IncompleteBreakdown:
                                    pass
                                except ValueError:
                                    quarantined_sessions.add(local_session)
                                    quarantined_excluded += 1
                                    continue
                                skipped += 1
                                continue
                        if counter_error is not None and not counter_error_soft:
                            if missing_totals and counter_error_from_counts:
                                continue
                            raise ValueError(counter_error)
                        skipped += 1
                        continue
                related = _attribution_spans(
                    span, chain, children, parents, sampling_cache)
                values = {name: _field(related, aliases)
                          for name, aliases in IDENTITY_ALIASES.items()}
                provider = _field(related, PROVIDER_ATTRIBUTES)
                model = _field(related, MODEL_ATTRIBUTES)
                if needs_native_identity:
                    linked = related[1:]
                    linked_incomplete = (
                        any(_field(linked, IDENTITY_ALIASES[field]) is None
                            for field in ("session", "turn"))
                        or _field(linked, MODEL_ATTRIBUTES) is None
                    )
        except ValueError:
            if not missing_totals:
                raise
            partial_hard_errors = [
                error for error in span.counter_errors
                if error != "invalid_otlp_value_type"
            ]
            known_session: str | None = None
            session_resolution_ambiguous = False
            if related is not None:
                try:
                    known_session = _field(
                        related, IDENTITY_ALIASES["session"])
                except ValueError:
                    session_resolution_ambiguous = True
            elif _complete_legacy_identity(span):
                known_session = values.get("session")
                if not isinstance(known_session, str):
                    try:
                        known_session = _field(
                            [(span, candidate_attributes)],
                            IDENTITY_ALIASES["session"])
                    except ValueError:
                        session_resolution_ambiguous = True
            if isinstance(known_session, str):
                declared_here = (
                    (otlp_authority is not None and known_session in otlp_authority)
                    or (hook_authority is not None
                        and known_session in hook_authority))
                if declared_here:
                    raise
                if partial_hard_errors:
                    raise ValueError(partial_hard_errors[0]) from None
                skipped += 1
                continue
            if partial_hard_errors:
                raise ValueError(partial_hard_errors[0]) from None
            if (session_resolution_ambiguous
                    and (otlp_authority is not None
                         or hook_authority is not None)):
                raise
            if id(span) in declared_candidates:
                candidate_diagnostic = declared_candidates[id(span)]
                if candidate_diagnostic is not None:
                    raise ValueError(candidate_diagnostic) from None
                raise
            skipped += 1
            continue
        session_value = values["session"]
        declared_provider = (
            otlp_authority.get(session_value)
            if isinstance(session_value, str) and otlp_authority is not None
            else None
        )
        if (hook_authority is not None and isinstance(session_value, str)
                and session_value in hook_authority):
            excluded_hook_authority += 1
            continue
        if declared_provider is not None and isinstance(session_value, str):
            # An overlong present identity is unresolvable by contract and
            # excludes only this span, before counter/provider quarantine.
            if any(isinstance(value, str) and len(value) > 128
                   for value in (values["session"], values["turn"], values["attempt"])):
                skipped += 1
                continue
            if provider is not None and provider != declared_provider:
                quarantined_sessions.add(session_value)
                quarantined_excluded += 1
                continue
        if counter_error is not None:
            if declared_provider is not None and isinstance(session_value, str):
                quarantined_sessions.add(session_value)
                quarantined_excluded += 1
                continue
            if not counter_error_soft:
                if missing_totals and counter_error_from_counts:
                    continue
                raise ValueError(counter_error)
            counter_error = None
        if missing_totals:
            try:
                _validate_reported_usage(counts)
            except ValueError:
                if declared_provider is not None and isinstance(session_value, str):
                    quarantined_sessions.add(session_value)
                    quarantined_excluded += 1
                continue
        if (declared_provider is not None and isinstance(session_value, str)
                and not missing_totals):
            try:
                _validated_usage(counts)
            except _IncompleteBreakdown:
                pass
            except ValueError:
                quarantined_sessions.add(session_value)
                quarantined_excluded += 1
                continue
        if linked_incomplete:
            skipped += 1
            continue
        key: tuple[str | None, str | None, str | None]
        identity_kind = _ATTEMPT_IDENTITY
        if declared_provider is not None and isinstance(session_value, str):
            if values["attempt"] is not None:
                # A provider attempt identifier the preview already accepts
                # keeps its at-most-one guarantee even under OTLP authority.
                key = (session_value, values["turn"], values["attempt"])
            else:
                if not needs_native_identity:
                    skipped += 1
                    continue
                record_key = _authoritative_record_key(span)
                if record_key is None:
                    skipped += 1
                    continue
                key = (session_value, values["turn"], record_key)
                identity_kind = _OTLP_RECORD_IDENTITY
            if any(value is None for value in key) or model is None:
                skipped += 1
                continue
            provider = declared_provider
        else:
            key = (values["session"], values["turn"], values["attempt"])
            if (any(value is None for value in key) or provider is None or model is None):
                skipped += 1
                continue
        claim_bucket = (
            identity_kind,
            cast(str, key[0]),
            cast(str, key[1]),
            cast(str, key[2]),
        )
        claim_record = (
            claim_bucket, cast(str, span.trace_id), cast(str, span.span_id)
        )
        has_record_ids = span.trace_id is not None and span.span_id is not None
        if missing_totals:
            if has_record_ids:
                claims.setdefault(claim_record, []).append(dict(counts))
            continue
        try:
            observation = _make(
                cast(tuple[str, str, str], key), "otlp",
                provider, model, counts, identity_kind=identity_kind,
            )
        except _IncompleteBreakdown:
            incomplete += 1
            if has_record_ids:
                claims.setdefault(claim_record, []).append(dict(counts))
                admitted_claim_records.add(claim_record)
        except ValueError as error:
            if declared_provider is None or not isinstance(session_value, str):
                raise
            if str(error) == "missing_attempt_identity":
                skipped += 1
                continue
            quarantined_sessions.add(session_value)
            quarantined_excluded += 1
        else:
            accepted.append(observation)
            if has_record_ids:
                claims.setdefault(claim_record, []).append(dict(counts))
                admitted_claim_records.add(claim_record)
    if quarantined_sessions:
        still_accepted: list[Observation] = []
        for observation in accepted:
            if observation.key[0] in quarantined_sessions:
                quarantined_excluded += 1
            else:
                still_accepted.append(observation)
        accepted = still_accepted
    record_conflicts = {
        claim_record
        for claim_record, copies in claims.items()
        if claim_record[0][1] not in quarantined_sessions
        and _usage_claims_conflict(copies)
    }
    claim_conflicts = frozenset(
        claim_record[0] for claim_record in record_conflicts
    )
    nonpartial_claim_conflicts = frozenset(
        claim_record[0]
        for claim_record in record_conflicts
        if claim_record in admitted_claim_records
    )
    partial_claim_conflicts = frozenset(
        bucket_key for bucket_key in claim_conflicts
        if bucket_key not in nonpartial_claim_conflicts
    )
    return (accepted, skipped, quarantined_excluded, incomplete,
            frozenset(quarantined_sessions), excluded_hook_authority,
            claim_conflicts, partial_claim_conflicts)


def otlp_observations(payload: dict[str, Any]) -> tuple[list[Observation], int]:
    """Return complete spans and the sum of attributable-candidate exclusions."""
    (accepted, unidentified, quarantined, incomplete, _, hook_excluded,
     claim_conflicts, partial_claim_conflicts) = _collect_otlp(payload)
    kept = [
        item for item in accepted
        if (_bucket_key(item) not in claim_conflicts
            or _bucket_key(item) in partial_claim_conflicts)
    ]
    removed = len(accepted) - len(kept)
    return kept, unidentified + quarantined + incomplete + hook_excluded + removed


def _session_authority(
    authority: Mapping[str, SessionAuthority] | None,
) -> dict[str, SessionAuthority]:
    if authority is None:
        return {}
    if not isinstance(authority, Mapping):
        raise ValueError("invalid_authority")
    result: dict[str, SessionAuthority] = {}
    for session, declaration in authority.items():
        if not isinstance(session, str) or not session or len(session) > 128:
            raise ValueError("invalid_authority_session")
        if not isinstance(declaration, SessionAuthority):
            raise ValueError("invalid_authority")
        result[session] = declaration
    return result


def reconcile(
    hooks: Iterable[dict[str, Any]],
    otlp: dict[str, Any],
    *,
    authority: Mapping[str, SessionAuthority] | None = None,
) -> dict[str, Any]:
    """At most one attributed usage charge per attempt; disagreement is quarantined.

    ``authority`` optionally declares the single source of record per session:
    ``SessionAuthority("hook")`` or ``SessionAuthority("otlp", model_provider)``.
    Declared sessions never combine both sources. Sessions absent from the map
    keep the unchanged attempt-keyed cross-source contract.
    """
    declared = _session_authority(authority)
    otlp_sessions: dict[str, str] = {}
    hook_sessions: set[str] = set()
    for session, declaration in declared.items():
        if declaration.source == "otlp":
            provider = declaration.model_provider
            if not isinstance(provider, str) or provider not in ("openai", "deepseek"):
                raise ValueError("unverified_authoritative_provider")
            otlp_sessions[session] = provider
        else:
            hook_sessions.add(session)
    (observations, excluded, quarantined_excluded, incomplete, authority_conflicts,
     hook_excluded, claim_conflicts, partial_claim_conflicts) = _collect_otlp(
        otlp, otlp_sessions or None, hook_sessions or None,
    )
    excluded_by_authority = hook_excluded
    for event in hooks:
        event_session = event.get("native_session_id")
        if (event.get("event_kind") == "model.request.finished"
                and isinstance(event_session, str) and event_session in otlp_sessions):
            excluded_by_authority += 1
            continue
        try:
            one = _hook_observation(event)
        except _IncompleteBreakdown:
            incomplete += 1
            continue
        if one is None:
            excluded += 1
        else:
            observations.append(one)
    buckets: dict[tuple[str, str, str, str], list[Observation]] = {}
    for observation in observations:
        buckets.setdefault(_bucket_key(observation), []).append(observation)
    accepted: list[Observation] = []
    conflicts: list[tuple[str, str, str]] = []
    conflict_kinds: list[str] = []
    diagnostic_conflicts: list[tuple[str, str, str]] = []
    diagnostic_conflict_kinds: list[str] = []
    for bucket_key in sorted(set(buckets) | set(claim_conflicts)):
        items = buckets.get(bucket_key, [])
        comparable = {item.comparable() for item in items}
        conflict = bucket_key in claim_conflicts or len(comparable) != 1
        nonblocking_conflict = (
            conflict and bool(items)
            and bucket_key in partial_claim_conflicts
            and len(comparable) == 1
        )
        if conflict:
            if nonblocking_conflict:
                diagnostic_conflict_kinds.append(bucket_key[0])
                diagnostic_conflicts.append(bucket_key[1:])
            else:
                conflict_kinds.append(bucket_key[0])
                conflicts.append(bucket_key[1:])
        if items and (not conflict or nonblocking_conflict):
            accepted.append(next((item for item in items if item.source == "hook"), items[0]))
    return {"observations": accepted, "conflicts": conflicts,
            "conflict_identity_kinds": conflict_kinds,
            "diagnostic_conflicts": diagnostic_conflicts,
            "diagnostic_conflict_identity_kinds": diagnostic_conflict_kinds,
            "excluded_without_proven_identity": excluded,
            "excluded_with_incomplete_breakdown": incomplete,
            "excluded_with_quarantined_session": quarantined_excluded,
            "excluded_non_authoritative_source": excluded_by_authority,
            "quarantined_authoritative_sessions": sorted(authority_conflicts),
            "eligible_total_input_tokens": sum(v.input_tokens for v in accepted),
            "eligible_total_output_tokens": sum(v.output_tokens for v in accepted)}
