"""Offline synthetic capability benchmark scorer (issue #274; inactive, synthetic-only).

Deterministic, offline and provider-free: scores canned model-output fixtures against a
versioned synthetic corpus and emits a machine-readable receipt. There is no network
access, no model invocation, no execution of generated code and no telemetry wiring.
A receipt is a bounded scoring record, never a model ranking, billing classification or
permission to dispatch requests.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any

CORPUS_SCHEMA = "capability-benchmark-corpus.v1"
RESPONSES_SCHEMA = "capability-benchmark-responses.v1"
RECEIPT_SCHEMA = "capability-benchmark-receipt.v1"
EVIDENCE = "synthetic_only"
MAX_BYTES = 262_144
MAX_DEPTH = 32

CATEGORIES = ("arithmetic", "data_transform", "instruction_compliance", "tool_call_description")
RUBRICS = ("exact", "json")
RUNNER_FIELDS = frozenset({"name", "version", "seed"})
CORPUS_FIELDS = frozenset({"schema", "corpus_version", "seed", "tasks"})
TASK_FIELDS = frozenset({"fixture_id", "category", "rubric", "prompt", "expected", "digest"})
RESPONSES_FIELDS = frozenset({"schema", "responses"})
RECORD_FIELDS = frozenset({"fixture_id", "attempt_id", "status", "output", "latency_ms", "tokens"})
TOKEN_FIELDS = frozenset({"input", "output"})
STATUSES = ("ok", "timeout", "capacity", "error", "incomplete")

VERDICTS = (
    "CORRECT",
    "INCORRECT",
    "MALFORMED",
    "NOT_SCORED_TIMEOUT",
    "NOT_SCORED_CAPACITY",
    "NOT_SCORED_ERROR",
    "NOT_SCORED_INCOMPLETE",
    "NOT_RUN",
)
AVAILABILITIES = ("AVAILABLE", "TIMEOUT", "CAPACITY", "ERROR", "INCOMPLETE", "UNKNOWN")
CORRECTNESS = ("CORRECT", "INCORRECT", "MALFORMED", "UNKNOWN")
REASON_CODES = (
    "exact_match",
    "exact_mismatch",
    "json_match",
    "json_mismatch",
    "malformed_json",
    "timeout_not_scored",
    "capacity_not_scored",
    "error_not_scored",
    "incomplete_not_scored",
    "no_attempt_recorded",
)
VIOLATIONS = (
    "corpus_schema_unsupported",
    "responses_schema_unsupported",
    "document_too_large",
    "document_not_serializable",
    "document_nesting_exceeded",
    "unexpected_key",
    "invalid_runner",
    "duplicate_fixture_id",
    "unknown_category",
    "unknown_rubric",
    "invalid_fixture_id",
    "invalid_expected",
    "corpus_digest_mismatch",
    "response_unknown_fixture",
    "duplicate_attempt_id",
    "duplicate_fixture_attempt",
    "invalid_status",
    "invalid_tokens",
    "invalid_latency",
)
LIMITATIONS = (
    "Synthetic canned outputs only: no model was invoked, so no provider availability, "
    "capability ranking or billing class is established.",
    "The sample size is the fixture count reported below; accuracy is an exact count over "
    "valid scored attempts, without statistical confidence claims.",
    "Latency is copied from canned metadata, not measured, and is excluded from the "
    "deterministic replay comparison.",
    "Token observations may be unknown (null); unknown is never treated as zero.",
    "Billing class is not assessed here; every receipt reports UNKNOWN.",
)

_FIXTURE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{2,31}$")
_ATTEMPT_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("ascii")


def _digest(value: Any) -> str:
    return "sha256:" + hashlib.sha256(_canonical(value)).hexdigest()


def fixture_projection(task: dict[str, Any]) -> dict[str, Any]:
    """Fields bound by the immutable fixture digest."""
    fields = ("fixture_id", "category", "rubric", "prompt", "expected")
    return {key: task.get(key) for key in fields}


def fixture_digest(task: dict[str, Any]) -> str:
    return _digest(fixture_projection(task))


def document_digest(document: Any) -> str:
    return _digest(document)


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_json_value(value: Any) -> bool:
    """Strict JSON value domain: finite numbers, string keys, plain containers."""
    stack = [value]
    while stack:
        node = stack.pop()
        if node is None or isinstance(node, (str, bool, int)):
            continue
        if isinstance(node, float):
            if not math.isfinite(node):
                return False
            continue
        if isinstance(node, list):
            stack.extend(node)
            continue
        if isinstance(node, dict):
            for key, item in node.items():
                if not isinstance(key, str):
                    return False
                stack.append(item)
            continue
        return False
    return True


def verify_runner(runner: Any) -> list[str]:
    """Closed-shape admission check for caller-supplied runner metadata."""
    if not isinstance(runner, dict) or set(runner) != RUNNER_FIELDS:
        return ["invalid_runner"]
    if runner.get("name") != "canned-fixtures":
        return ["invalid_runner"]
    if not isinstance(runner.get("version"), str) or not runner["version"]:
        return ["invalid_runner"]
    if not _is_count(runner.get("seed")):
        return ["invalid_runner"]
    return []


def _add(violations: list[str], code: str) -> None:
    if code not in violations:
        violations.append(code)


def corpus_version_ok(value: Any) -> bool:
    return isinstance(value, str) and len(value) > 0


def _bounded_canonical(document: Any) -> bytes | None:
    try:
        return _canonical(document)
    except (RecursionError, ValueError, TypeError):
        return None


def nesting_exceeds(document: Any, limit: int = MAX_DEPTH) -> bool:
    """Iterative depth bound so deep input never depends on the interpreter stack."""
    stack: list[tuple[Any, int]] = [(document, 0)]
    while stack:
        node, depth = stack.pop()
        if depth > limit:
            return True
        if isinstance(node, dict):
            for value in node.values():
                stack.append((value, depth + 1))
        elif isinstance(node, list):
            for item in node:
                stack.append((item, depth + 1))
    return False


def document_rejection(document: Any) -> str | None:
    if nesting_exceeds(document):
        return "document_nesting_exceeded"
    encoded = _bounded_canonical(document)
    if encoded is None:
        return "document_not_serializable"
    if len(encoded) > MAX_BYTES:
        return "document_too_large"
    return None


def _contains_non_string_key(value: Any) -> bool:
    stack = [value]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            for key, item in node.items():
                if not isinstance(key, str):
                    return True
                stack.append(item)
        elif isinstance(node, list):
            stack.extend(node)
    return False


def _json_expected_has_non_string_key(corpus: Any) -> bool:
    """True when a json-rubric expected object carries a non-string key."""
    if not isinstance(corpus, dict) or not isinstance(corpus.get("tasks"), list):
        return False
    for task in corpus["tasks"]:
        if isinstance(task, dict) and task.get("rubric") == "json":
            expected = task.get("expected")
            if isinstance(expected, dict) and _contains_non_string_key(expected):
                return True
    return False


def _rekey_containers(value: Any) -> Any:
    """Probe only expected-object keys; preserve every value and reject collisions."""
    if isinstance(value, dict):
        converted: dict[str, Any] = {}
        for key, item in value.items():
            if isinstance(key, str):
                probe_key = key
            elif type(key) in (int, float, bool, type(None)):
                # Match the JSON encoder's scalar key spellings without coercing
                # unsupported objects or non-finite keys into apparently valid text.
                probe_key = json.dumps(key, allow_nan=False)
            else:
                raise ValueError("unsupported expected key")
            if probe_key in converted:
                raise ValueError("ambiguous expected key")
            converted[probe_key] = _rekey_containers(item)
        return converted
    if isinstance(value, list):
        return [_rekey_containers(item) for item in value]
    return value


def _corpus_with_rekeyed_expected(corpus: Any) -> Any | None:
    """Copy corpus, rekeying only json expected values that have non-string keys."""
    if not isinstance(corpus, dict) or not isinstance(corpus.get("tasks"), list):
        return None
    tasks: list[Any] = []
    replaced = False
    for task in corpus["tasks"]:
        expected = task.get("expected") if isinstance(task, dict) else None
        if (
            isinstance(task, dict)
            and task.get("rubric") == "json"
            and isinstance(expected, dict)
            and _contains_non_string_key(expected)
        ):
            replacement = dict(task)
            replacement["expected"] = _rekey_containers(expected)
            tasks.append(replacement)
            replaced = True
        else:
            tasks.append(task)
    if not replaced:
        return None
    probed = dict(corpus)
    probed["tasks"] = tasks
    return probed


def _mixed_key_only_failure(corpus: Any, responses: Any) -> bool:
    """Refine only a lossless, bounded expected-key serialization failure."""
    if document_rejection(corpus) != "document_not_serializable":
        return False
    if document_rejection(responses) is not None:
        return False
    if not _json_expected_has_non_string_key(corpus):
        return False
    try:
        probed = _corpus_with_rekeyed_expected(corpus)
    except (ValueError, TypeError, RecursionError):
        return False
    return probed is not None and document_rejection(probed) is None


def verify_corpus(corpus: Any) -> list[str]:
    """Structural, digest and identity checks for a corpus document (closed reasons only)."""
    violations: list[str] = []
    rejection = document_rejection(corpus)
    if rejection:
        return [rejection]
    if not isinstance(corpus, dict) or corpus.get("schema") != CORPUS_SCHEMA:
        return ["corpus_schema_unsupported"]
    if set(corpus) - CORPUS_FIELDS:
        _add(violations, "unexpected_key")
    if not corpus_version_ok(corpus.get("corpus_version")) or not _is_count(corpus.get("seed")):
        _add(violations, "corpus_schema_unsupported")
    tasks = corpus.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        _add(violations, "corpus_schema_unsupported")
        return violations
    seen: set[str] = set()
    for task in tasks:
        if not isinstance(task, dict):
            _add(violations, "invalid_fixture_id")
            continue
        if set(task) - TASK_FIELDS:
            _add(violations, "unexpected_key")
        fixture_id = task.get("fixture_id")
        if not isinstance(fixture_id, str) or not _FIXTURE_ID.match(fixture_id):
            _add(violations, "invalid_fixture_id")
            continue
        if fixture_id in seen:
            _add(violations, "duplicate_fixture_id")
            continue
        seen.add(fixture_id)
        if task.get("category") not in CATEGORIES:
            _add(violations, "unknown_category")
        rubric = task.get("rubric")
        if rubric not in RUBRICS:
            _add(violations, "unknown_rubric")
        expected = task.get("expected")
        if rubric == "exact" and not isinstance(expected, str):
            _add(violations, "invalid_expected")
        elif rubric == "json" and (
            not isinstance(expected, dict) or not _is_json_value(expected)
        ):
            _add(violations, "invalid_expected")
        if not isinstance(task.get("prompt"), str) or not task["prompt"]:
            _add(violations, "corpus_schema_unsupported")
        if task.get("digest") != fixture_digest(task):
            _add(violations, "corpus_digest_mismatch")
    return violations


def verify_responses(responses: Any, corpus: dict[str, Any]) -> list[str]:
    """Identity, shape and value-domain checks for a canned-response document."""
    violations: list[str] = []
    rejection = document_rejection(responses)
    if rejection:
        return [rejection]
    if not isinstance(responses, dict) or responses.get("schema") != RESPONSES_SCHEMA:
        return ["responses_schema_unsupported"]
    records = responses.get("responses")
    if not isinstance(records, list):
        return ["responses_schema_unsupported"]
    if set(responses) - RESPONSES_FIELDS:
        _add(violations, "unexpected_key")
    known = {
        task["fixture_id"] for task in corpus.get("tasks", []) if isinstance(task, dict)
    }
    seen_attempts: set[str] = set()
    seen_fixtures: set[str] = set()
    for record in records:
        if not isinstance(record, dict):
            _add(violations, "responses_schema_unsupported")
            continue
        if set(record) - RECORD_FIELDS:
            _add(violations, "unexpected_key")
        fixture_id = record.get("fixture_id")
        attempt_id = record.get("attempt_id")
        if not isinstance(fixture_id, str) or fixture_id not in known:
            _add(violations, "response_unknown_fixture")
        if not isinstance(attempt_id, str) or not _ATTEMPT_ID.match(attempt_id):
            _add(violations, "responses_schema_unsupported")
        elif attempt_id in seen_attempts:
            _add(violations, "duplicate_attempt_id")
        else:
            seen_attempts.add(attempt_id)
        if isinstance(fixture_id, str) and fixture_id in known:
            if fixture_id in seen_fixtures:
                _add(violations, "duplicate_fixture_attempt")
            else:
                seen_fixtures.add(fixture_id)
        if record.get("status") not in STATUSES:
            _add(violations, "invalid_status")
        latency = record.get("latency_ms")
        if "latency_ms" not in record or (latency is not None and not _is_count(latency)):
            _add(violations, "invalid_latency")
        tokens = record.get("tokens")
        if not isinstance(tokens, dict) or set(tokens) != TOKEN_FIELDS:
            _add(violations, "invalid_tokens")
        else:
            for value in tokens.values():
                if value is not None and not _is_count(value):
                    _add(violations, "invalid_tokens")
    return violations


def _strict_json(text: str) -> Any:
    def no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        keys = [key for key, _ in pairs]
        if len(set(keys)) != len(keys):
            raise ValueError("duplicate key")
        return dict(pairs)

    def no_constants(_: str) -> Any:
        raise ValueError("non-finite constant")

    return json.loads(text, object_pairs_hook=no_duplicates, parse_constant=no_constants)


def _score_output(rubric: str, output: Any, expected: Any) -> tuple[str, str]:
    if not isinstance(output, str):
        return "MALFORMED", "malformed_json"
    if rubric == "exact":
        if output.strip() == expected:
            return "CORRECT", "exact_match"
        return "INCORRECT", "exact_mismatch"
    try:
        parsed = _strict_json(output)
        if not isinstance(parsed, dict) or nesting_exceeds(parsed):
            return "MALFORMED", "malformed_json"
        if _canonical(parsed) == _canonical(expected):
            return "CORRECT", "json_match"
    except (ValueError, TypeError, RecursionError):
        return "MALFORMED", "malformed_json"
    return "INCORRECT", "json_mismatch"


_OUTCOME: dict[str, tuple[str, str, str, str]] = {
    "timeout": (
        "NOT_SCORED_TIMEOUT",
        "TIMEOUT",
        "UNKNOWN",
        "timeout_not_scored",
    ),
    "capacity": (
        "NOT_SCORED_CAPACITY",
        "CAPACITY",
        "UNKNOWN",
        "capacity_not_scored",
    ),
    "error": ("NOT_SCORED_ERROR", "ERROR", "UNKNOWN", "error_not_scored"),
    "incomplete": (
        "NOT_SCORED_INCOMPLETE",
        "INCOMPLETE",
        "UNKNOWN",
        "incomplete_not_scored",
    ),
}


def _tokens_of(record: dict[str, Any] | None) -> dict[str, int | None]:
    if not record:
        return {"input": None, "output": None}
    tokens = record.get("tokens")
    if not isinstance(tokens, dict):
        return {"input": None, "output": None}
    return {"input": tokens.get("input"), "output": tokens.get("output")}


def rejected_receipt(violations: list[str]) -> dict[str, Any]:
    return {
        "schema": RECEIPT_SCHEMA,
        "evidence": EVIDENCE,
        "admitted": False,
        "violations": violations,
        "results": [],
        "summary": None,
    }


def score_run(
    corpus: dict[str, Any], responses: dict[str, Any], runner: dict[str, Any]
) -> dict[str, Any]:
    """Validate both documents, then score every fixture deterministically."""
    violations = verify_corpus(corpus)
    if not violations:
        violations = verify_responses(responses, corpus)
    if not violations:
        violations = verify_runner(runner)
    if violations == ["document_not_serializable"] and _mixed_key_only_failure(corpus, responses):
        violations = ["invalid_expected"]
    if violations:
        return rejected_receipt(violations)

    attempts = {record["fixture_id"]: record for record in responses["responses"]}
    results: list[dict[str, Any]] = []
    for task in sorted(corpus["tasks"], key=lambda item: item["fixture_id"]):
        record = attempts.get(task["fixture_id"])
        latency = record.get("latency_ms") if record else None
        base = {
            "fixture_id": task["fixture_id"],
            "category": task["category"],
            "latency_ms": latency,
            "tokens": _tokens_of(record),
            "billing_class": "UNKNOWN",
        }
        if record is None:
            results.append(
                {
                    **base,
                    "verdict": "NOT_RUN",
                    "availability": "UNKNOWN",
                    "correctness": "UNKNOWN",
                    "reason": "no_attempt_recorded",
                }
            )
            continue
        status = record["status"]
        if status != "ok":
            verdict, availability, correctness, reason = _OUTCOME[status]
            results.append(
                {
                    **base,
                    "verdict": verdict,
                    "availability": availability,
                    "correctness": correctness,
                    "reason": reason,
                }
            )
            continue
        verdict, reason = _score_output(task["rubric"], record.get("output"), task.get("expected"))
        correctness = verdict if verdict in ("CORRECT", "INCORRECT") else "MALFORMED"
        results.append(
            {
                **base,
                "verdict": verdict,
                "availability": "AVAILABLE",
                "correctness": correctness,
                "reason": reason,
            }
        )

    counts = _counts(results)
    return {
        "schema": RECEIPT_SCHEMA,
        "evidence": EVIDENCE,
        "admitted": True,
        "violations": [],
        "corpus": {
            "corpus_version": corpus["corpus_version"],
            "seed": corpus["seed"],
            "digest": document_digest(corpus),
        },
        "responses_digest": document_digest(responses),
        "runner": {
            "name": runner["name"],
            "version": runner["version"],
            "seed": runner["seed"],
        },
        "results": results,
        "summary": counts,
        "limitations": list(LIMITATIONS),
    }


def _counts(results: list[dict[str, Any]]) -> dict[str, Any]:
    tally = dict.fromkeys(VERDICTS, 0)
    for row in results:
        tally[row["verdict"]] += 1
    correct = tally["CORRECT"]
    valid = tallies_valid(tally)
    return {
        "fixtures": len(results),
        "attempts_recorded": sum(1 for row in results if row["verdict"] != "NOT_RUN"),
        "not_run": tally["NOT_RUN"],
        "correct": correct,
        "incorrect": tally["INCORRECT"],
        "malformed": tally["MALFORMED"],
        "not_scored_timeout": tally["NOT_SCORED_TIMEOUT"],
        "not_scored_capacity": tally["NOT_SCORED_CAPACITY"],
        "not_scored_error": tally["NOT_SCORED_ERROR"],
        "not_scored_incomplete": tally["NOT_SCORED_INCOMPLETE"],
        "accuracy": {"correct": correct, "valid_scored": valid},
    }


def tallies_valid(tally: dict[str, int]) -> int:
    """Denominator of the exact accuracy count: only well-formed scored outputs."""
    return tally["CORRECT"] + tally["INCORRECT"]
