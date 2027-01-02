"""Independent known-answer oracle and control suite for the inactive capability benchmark.

Runs offline against canned synthetic fixtures only. The expected table below was written
from the specification in README.md, not derived from benchmark.py output. Every control
names a known-invalid case and requires the intended closed reason. Selected source
mutants are compiled in memory and must change the observed result (killed mutants).
"""

from __future__ import annotations

import copy
import hashlib
import json
import sys
import types
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "benchmark.py"
FIXTURES = HERE / "fixtures"
SCHEMA = HERE.parents[1] / "schemas/prototypes/capability-benchmark-receipt.v1.schema.json"
RUNNER = {"name": "canned-fixtures", "version": "1.0.0", "seed": 27401}

# (verdict, availability, correctness, reason, latency_ms, tokens) by fixture_id.
ORACLE: dict[str, tuple[str, str, str, str, int | None, dict[str, int | None]]] = {
    "arith-001": ("CORRECT", "AVAILABLE", "CORRECT", "exact_match", 120,
                  {"input": 12, "output": 3}),
    "arith-002": ("CORRECT", "AVAILABLE", "CORRECT", "exact_match", 90,
                  {"input": 11, "output": 2}),
    "arith-003": ("INCORRECT", "AVAILABLE", "INCORRECT", "exact_mismatch", 95,
                  {"input": 13, "output": 2}),
    "arith-004": ("NOT_RUN", "UNKNOWN", "UNKNOWN", "no_attempt_recorded", None,
                  {"input": None, "output": None}),
    "instr-001": ("CORRECT", "AVAILABLE", "CORRECT", "exact_match", 60,
                  {"input": 16, "output": 3}),
    "instr-002": ("NOT_SCORED_TIMEOUT", "TIMEOUT", "UNKNOWN", "timeout_not_scored", 30000,
                  {"input": None, "output": None}),
    "instr-003": ("NOT_SCORED_INCOMPLETE", "INCOMPLETE", "UNKNOWN", "incomplete_not_scored",
                  2500, {"input": 17, "output": None}),
    "tool-001": ("CORRECT", "AVAILABLE", "CORRECT", "json_match", 210,
                 {"input": 21, "output": None}),
    "tool-002": ("NOT_SCORED_CAPACITY", "CAPACITY", "UNKNOWN", "capacity_not_scored", 250,
                 {"input": None, "output": None}),
    "tool-003": ("MALFORMED", "AVAILABLE", "MALFORMED", "malformed_json", 140,
                 {"input": 24, "output": 4}),
    "trans-001": ("NOT_SCORED_ERROR", "ERROR", "UNKNOWN", "error_not_scored", 40,
                  {"input": 15, "output": None}),
    "trans-002": ("CORRECT", "AVAILABLE", "CORRECT", "exact_match", 110,
                  {"input": 16, "output": 6}),
    "trans-003": ("CORRECT", "AVAILABLE", "CORRECT", "json_match", 130,
                  {"input": 18, "output": 14}),
}

ORACLE_SUMMARY = {
    "fixtures": 13,
    "attempts_recorded": 12,
    "not_run": 1,
    "correct": 6,
    "incorrect": 1,
    "malformed": 1,
    "not_scored_timeout": 1,
    "not_scored_capacity": 1,
    "not_scored_error": 1,
    "not_scored_incomplete": 1,
    "accuracy": {"correct": 6, "valid_scored": 7},
}


def load_module(source: str, name: str) -> types.ModuleType:
    module = types.ModuleType(name)
    exec(compile(source, name, "exec"), module.__dict__)
    return module


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def legacy_fixture_digest(task: dict[str, Any]) -> str:
    """Digest under Python's default allow_nan serialization, for matching-digest controls."""
    projection = {
        key: task.get(key)
        for key in ("fixture_id", "category", "rubric", "prompt", "expected")
    }
    encoded = json.dumps(
        projection, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("ascii")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def table_of(receipt: dict[str, Any]) -> dict[str, tuple[Any, ...]]:
    return {
        row["fixture_id"]: (
            row["verdict"],
            row["availability"],
            row["correctness"],
            row["reason"],
            row["latency_ms"],
            row["tokens"],
        )
        for row in receipt["results"]
    }


def control_cases(
    corpus: dict[str, Any], responses: dict[str, Any]
) -> list[tuple[str, Any, Any, Any, tuple[str, ...]]]:
    """(name, corpus, responses, runner, expected): rejection code, admission or verdict."""
    cases: list[tuple[str, Any, Any, Any, tuple[str, ...]]] = []

    def add_reject(
        name: str, c: Any, r: Any, code: str, runner: Any = RUNNER
    ) -> None:
        cases.append((name, c, r, runner, ("reject", code)))

    def add_verdict(name: str, response_fixture: str, key: str, value: Any, verdict: str) -> None:
        r = copy.deepcopy(responses)
        for record in r["responses"]:
            if record["fixture_id"] == response_fixture:
                record[key] = value
        cases.append((name, corpus, r, RUNNER, ("verdict", response_fixture, verdict)))

    def add_runner(name: str, runner: Any, expected: tuple[str, ...]) -> None:
        cases.append((name, corpus, responses, runner, expected))

    tampered = copy.deepcopy(corpus)
    tampered["tasks"][0]["prompt"] = tampered["tasks"][0]["prompt"] + " (tampered)"
    add_reject("corpus_digest_mismatch", tampered, responses, "corpus_digest_mismatch")

    dup_fixture = copy.deepcopy(corpus)
    dup_fixture["tasks"].append(copy.deepcopy(dup_fixture["tasks"][0]))
    add_reject("duplicate_fixture_id", dup_fixture, responses, "duplicate_fixture_id")

    bad_category = copy.deepcopy(corpus)
    bad_category["tasks"][0]["category"] = "ranking"
    add_reject("unknown_category", bad_category, responses, "unknown_category")

    bad_rubric = copy.deepcopy(corpus)
    bad_rubric["tasks"][0]["rubric"] = "fuzzy"
    add_reject("unknown_rubric", bad_rubric, responses, "unknown_rubric")

    bad_expected = copy.deepcopy(corpus)
    bad_expected["tasks"][6]["expected"] = "not-an-object"
    add_reject("invalid_expected", bad_expected, responses, "invalid_expected")

    oversized = copy.deepcopy(corpus)
    oversized["tasks"][0]["prompt"] = "x" * 300_000
    add_reject("document_too_large", oversized, responses, "document_too_large")

    bad_schema = copy.deepcopy(corpus)
    bad_schema["schema"] = "capability-benchmark-corpus.v0"
    add_reject("corpus_schema_unsupported", bad_schema, responses, "corpus_schema_unsupported")

    empty_version = copy.deepcopy(corpus)
    empty_version["corpus_version"] = ""
    add_reject("empty_corpus_version", empty_version, responses, "corpus_schema_unsupported")

    dup_attempt = copy.deepcopy(responses)
    extra = copy.deepcopy(dup_attempt["responses"][0])
    extra["fixture_id"] = "arith-002"
    dup_attempt["responses"].append(extra)
    add_reject("duplicate_attempt_id", corpus, dup_attempt, "duplicate_attempt_id")

    second_attempt = copy.deepcopy(responses)
    second = copy.deepcopy(second_attempt["responses"][0])
    second["attempt_id"] = "b-001"
    second_attempt["responses"].append(second)
    add_reject("duplicate_fixture_attempt", corpus, second_attempt, "duplicate_fixture_attempt")

    unknown = copy.deepcopy(responses)
    unknown["responses"][0]["fixture_id"] = "ghost-001"
    add_reject("response_unknown_fixture", corpus, unknown, "response_unknown_fixture")

    bad_status = copy.deepcopy(responses)
    bad_status["responses"][0]["status"] = "maybe"
    add_reject("invalid_status", corpus, bad_status, "invalid_status")

    bad_token = copy.deepcopy(responses)
    bad_token["responses"][0]["tokens"]["input"] = -1
    add_reject("negative_token", corpus, bad_token, "invalid_tokens")

    float_token = copy.deepcopy(responses)
    float_token["responses"][0]["tokens"]["output"] = 1.5
    add_reject("float_token", corpus, float_token, "invalid_tokens")

    bool_token = copy.deepcopy(responses)
    bool_token["responses"][0]["tokens"]["output"] = True
    add_reject("bool_token", corpus, bool_token, "invalid_tokens")

    bad_latency = copy.deepcopy(responses)
    bad_latency["responses"][0]["latency_ms"] = -5
    add_reject("negative_latency", corpus, bad_latency, "invalid_latency")

    missing_latency = copy.deepcopy(responses)
    del missing_latency["responses"][0]["latency_ms"]
    add_reject("missing_latency", corpus, missing_latency, "invalid_latency")

    partial_tokens = copy.deepcopy(responses)
    partial_tokens["responses"][0]["tokens"] = {"input": 12}
    add_reject("partial_tokens", corpus, partial_tokens, "invalid_tokens")

    empty_tokens = copy.deepcopy(responses)
    empty_tokens["responses"][0]["tokens"] = {}
    add_reject("empty_tokens", corpus, empty_tokens, "invalid_tokens")

    extra_token_key = copy.deepcopy(responses)
    extra_token_key["responses"][0]["tokens"]["cached"] = 1
    add_reject("extra_token_key", corpus, extra_token_key, "invalid_tokens")

    missing_tokens = copy.deepcopy(responses)
    del missing_tokens["responses"][0]["tokens"]
    add_reject("missing_tokens", corpus, missing_tokens, "invalid_tokens")

    extra_corpus_key = copy.deepcopy(corpus)
    extra_corpus_key["metadata"] = {"note": "unexpected"}
    add_reject("corpus_unknown_key", extra_corpus_key, responses, "unexpected_key")

    extra_task_key = copy.deepcopy(corpus)
    extra_task_key["tasks"][0]["note"] = "unexpected"
    add_reject("task_unknown_key", extra_task_key, responses, "unexpected_key")

    extra_responses_key = copy.deepcopy(responses)
    extra_responses_key["metadata"] = {"note": "unexpected"}
    add_reject("responses_unknown_key", corpus, extra_responses_key, "unexpected_key")

    extra_record_key = copy.deepcopy(responses)
    extra_record_key["responses"][0]["note"] = "unexpected"
    add_reject("record_unknown_key", corpus, extra_record_key, "unexpected_key")

    non_string_expected_key = copy.deepcopy(corpus)
    non_string_expected_key["tasks"][6]["expected"] = {1: "x"}
    add_reject(
        "non_string_expected_key", non_string_expected_key, responses, "invalid_expected"
    )

    mixed_expected_key = copy.deepcopy(corpus)
    mixed_expected_key["tasks"][6]["expected"] = {"a": 1, 1: 2}
    add_reject("mixed_expected_key", mixed_expected_key, responses, "invalid_expected")

    mixed_nan_prompt = copy.deepcopy(mixed_expected_key)
    mixed_nan_prompt["tasks"][0]["prompt"] = float("nan")
    add_reject(
        "mixed_key_with_nan_prompt",
        mixed_nan_prompt,
        responses,
        "document_not_serializable",
    )

    mixed_nan_value = copy.deepcopy(corpus)
    mixed_nan_value["tasks"][6]["expected"] = {"a": 1, 1: float("nan")}
    add_reject(
        "mixed_key_with_nan_value",
        mixed_nan_value,
        responses,
        "document_not_serializable",
    )

    mixed_inf_value = copy.deepcopy(corpus)
    mixed_inf_value["tasks"][6]["expected"] = {"a": 1, 1: float("inf")}
    add_reject(
        "mixed_key_with_infinity_value",
        mixed_inf_value,
        responses,
        "document_not_serializable",
    )

    mixed_nan_token = copy.deepcopy(responses)
    mixed_nan_token["responses"][0]["tokens"]["input"] = float("nan")
    add_reject(
        "mixed_key_with_nan_token",
        mixed_expected_key,
        mixed_nan_token,
        "document_not_serializable",
    )

    mixed_object_prompt = copy.deepcopy(mixed_expected_key)
    mixed_object_prompt["tasks"][0]["prompt"] = object()
    add_reject(
        "mixed_key_with_nonserializable_prompt",
        mixed_object_prompt,
        responses,
        "document_not_serializable",
    )

    colliding_nan = copy.deepcopy(corpus)
    colliding_nan["tasks"][6]["expected"] = {1: float("nan"), "1": 2}
    add_reject(
        "mixed_key_collision_hides_nan",
        colliding_nan,
        responses,
        "document_not_serializable",
    )

    corpus_nonstring_key = copy.deepcopy(mixed_expected_key)
    corpus_nonstring_key[1] = "extra"
    add_reject(
        "mixed_key_with_corpus_nonstring_key",
        corpus_nonstring_key,
        responses,
        "document_not_serializable",
    )

    response_nonstring_key = copy.deepcopy(responses)
    response_nonstring_key["responses"][0]["tokens"] = {"input": 1, 1: 2}
    add_reject(
        "mixed_key_with_response_nonstring_key",
        mixed_expected_key,
        response_nonstring_key,
        "document_not_serializable",
    )

    # Independent literal causal matrix: rows name the expected-object condition;
    # columns name an independently invalid document or no interference. Every
    # row except the pristine one already has a corpus canonicalization failure.
    expected_shapes = (
        ("pristine", None, ("admit",)),
        ("mixed", {"a": 1, 1: 2}, ("reject_exact", "invalid_expected")),
        ("nested_mixed", {"a": [{"b": 1, 2: 3}]}, ("reject_exact", "invalid_expected")),
        ("collision", {"1": 1, 1: 2}, ("reject_exact", "document_not_serializable")),
        ("hidden_nan", {"1": float("nan"), 1: 2}, ("reject_exact", "document_not_serializable")),
        ("hidden_object", {1: object(), "1": 2}, ("reject_exact", "document_not_serializable")),
        ("tuple_key", {"a": 1, (1, 2): 3}, ("reject_exact", "document_not_serializable")),
        ("nonfinite_key", {"a": 1, float("inf"): 2}, ("reject_exact", "document_not_serializable")),
        ("null_collision", {"null": 1, None: 2}, ("reject_exact", "document_not_serializable")),
    )
    for label, expected, alone in expected_shapes:
        for interference in ("none", "prompt", "response", "nan", "cycle", "deep", "oversize"):
            c, r = copy.deepcopy(corpus), copy.deepcopy(responses)
            if expected is not None:
                c["tasks"][6]["expected"] = copy.deepcopy(expected)
            code = "document_not_serializable"
            if interference == "prompt":
                c["tasks"][0]["prompt"] = {"a": 1, 1: 2}
            elif interference == "response":
                r["responses"][0]["output"] = {"a": 1, 1: 2}
            elif interference == "nan":
                r["responses"][0]["tokens"]["input"] = float("nan")
            elif interference == "cycle":
                r["cycle"] = r
                if label == "pristine":
                    code = "document_nesting_exceeded"
            elif interference == "deep":
                nested_value: Any = 0
                for _ in range(33):
                    nested_value = [nested_value]
                r["nested"] = nested_value
                if label == "pristine":
                    code = "document_nesting_exceeded"
            elif interference == "oversize":
                r["responses"][0]["output"] = "x" * 262_145
                if label == "pristine":
                    code = "document_too_large"
            outcome = alone if interference == "none" else ("reject_exact", code)
            cases.append((f"cause_{label}_{interference}", c, r, RUNNER, outcome))

    # Runner metadata has separate admission/precedence; it is not one of the
    # two canonical documents. A rejected corpus still precedes invalid_runner.
    cases.append(("mixed_key_invalid_runner", mixed_expected_key, responses,
                  {"name": "wrong"}, ("reject_exact", "invalid_expected")))
    # A depth-rejected corpus cannot become a more specific key diagnostic.
    c = copy.deepcopy(mixed_expected_key)
    c["tasks"][6]["expected"]["cycle"] = c["tasks"][6]["expected"]
    cases.append(("cause_expected_cycle", c, responses, RUNNER,
                  ("reject_exact", "document_nesting_exceeded")))
    # The key-only probe retains the byte bound, even when original key sorting fails.
    c = copy.deepcopy(mixed_expected_key)
    c["tasks"][6]["expected"]["large"] = "x" * 262_145
    cases.append(("cause_expected_oversize", c, responses, RUNNER,
                  ("reject_exact", "document_not_serializable")))

    # Construct the exact byte boundary from an independently serializable
    # control, preserving original string-key bytes. Only the integer key
    # needs coercion; the string key must not be replaced by a short token.
    shape = copy.deepcopy(corpus)
    shape["tasks"][6]["expected"] = {"x": 1, "1": 2}
    base_bytes = len(json.dumps(shape, ensure_ascii=True, sort_keys=True,
                                separators=(",", ":"), allow_nan=False).encode("ascii"))
    for label, delta, reason in (
        ("under_cap", -1, "invalid_expected"),
        ("at_cap", 0, "invalid_expected"),
        ("over_cap", 1, "document_not_serializable"),
    ):
        c = copy.deepcopy(corpus)
        c["tasks"][6]["expected"] = {"x" * (262_144 - base_bytes + 1 + delta): 1, 1: 2}
        cases.append((f"cause_string_key_{label}", c, responses, RUNNER,
                      ("reject_exact", reason)))
    c = copy.deepcopy(corpus)
    c["tasks"][6]["expected"] = {"x" * 262_145: 1, 1: 2}
    cases.append(("cause_original_oversize_key", c, responses, RUNNER,
                  ("reject_exact", "document_not_serializable")))

    nan_corpus = copy.deepcopy(corpus)
    nan_corpus["tasks"][0]["prompt"] = float("nan")
    add_reject("nan_in_corpus_document", nan_corpus, responses, "document_not_serializable")

    nan_expected = copy.deepcopy(corpus)
    nan_expected["tasks"][6]["expected"]["a"] = float("nan")
    nan_expected["tasks"][6]["digest"] = legacy_fixture_digest(nan_expected["tasks"][6])
    add_reject(
        "nan_in_expected_matching_digest",
        nan_expected,
        responses,
        "document_not_serializable",
    )

    inf_expected = copy.deepcopy(corpus)
    inf_expected["tasks"][6]["expected"]["a"] = float("inf")
    inf_expected["tasks"][6]["digest"] = legacy_fixture_digest(inf_expected["tasks"][6])
    add_reject(
        "infinity_in_expected_matching_digest",
        inf_expected,
        responses,
        "document_not_serializable",
    )

    nan_responses = copy.deepcopy(responses)
    nan_responses["responses"][0]["tokens"]["input"] = float("nan")
    add_reject(
        "nan_in_response_document", corpus, nan_responses, "document_not_serializable"
    )

    inf_responses = copy.deepcopy(responses)
    inf_responses["responses"][0]["latency_ms"] = float("inf")
    add_reject(
        "infinity_in_response_document", corpus, inf_responses, "document_not_serializable"
    )

    add_runner("runner_valid", copy.deepcopy(RUNNER), ("admit",))
    add_runner("runner_missing_version", {"name": "canned-fixtures", "seed": 27401},
               ("reject", "invalid_runner"))
    add_runner("runner_empty_version", {**RUNNER, "version": ""},
               ("reject", "invalid_runner"))
    add_runner("runner_extra_key", {**RUNNER, "url": "https://example.invalid"},
               ("reject", "invalid_runner"))
    add_runner("runner_wrong_name", {**RUNNER, "name": "live-model"},
               ("reject", "invalid_runner"))
    add_runner("runner_bool_seed", {**RUNNER, "seed": True},
               ("reject", "invalid_runner"))
    add_runner("runner_negative_seed", {**RUNNER, "seed": -1},
               ("reject", "invalid_runner"))
    add_runner("runner_wrong_type", {**RUNNER, "version": 100},
               ("reject", "invalid_runner"))
    add_runner("runner_not_object", ["canned-fixtures"], ("reject", "invalid_runner"))

    add_verdict("json_duplicate_keys", "tool-001", "output", '{"a":1,"a":2}', "MALFORMED")
    add_verdict("json_non_object", "tool-001", "output", "[1,2]", "MALFORMED")
    add_verdict("json_empty", "trans-003", "output", "", "MALFORMED")
    add_verdict("exact_whitespace_trim", "instr-001", "output", "  OK-7\n", "CORRECT")
    add_verdict("exact_leading_zero", "arith-001", "output", "042", "INCORRECT")
    add_verdict("json_type_strict", "trans-003", "output", '{"a":1.0,"b":2}', "INCORRECT")
    add_verdict("exact_case_sensitive", "instr-001", "output", "ok-7", "INCORRECT")
    deep_output = '{"a":' + "[" * 10000 + "0" + "]" * 10000 + "}"
    add_verdict("json_deep_nesting", "trans-003", "output", deep_output, "MALFORMED")
    nested: list[Any] = []
    cursor = nested
    for _ in range(3000):
        child: list[Any] = []
        cursor.append(child)
        cursor = child
    deep_document = copy.deepcopy(responses)
    deep_document["nested"] = nested
    add_reject("document_nesting_exceeded", corpus, deep_document, "document_nesting_exceeded")
    return cases


def run_controls(
    module: types.ModuleType, corpus: dict[str, Any], responses: dict[str, Any]
) -> list[str]:
    failures: list[str] = []
    for name, case_corpus, case_responses, case_runner, expected in control_cases(
        corpus, responses
    ):
        receipt = module.score_run(case_corpus, case_responses, case_runner)
        if expected[0] == "reject":
            ok = (not receipt["admitted"]) and expected[1] in receipt["violations"]
        elif expected[0] == "reject_exact":
            ok = (not receipt["admitted"]) and receipt["violations"] == [expected[1]]
        elif expected[0] == "admit":
            ok = receipt["admitted"] and receipt["runner"] == case_runner
        else:
            _, fixture_id, verdict = expected
            rows = {row["fixture_id"]: row["verdict"] for row in receipt["results"]}
            ok = receipt["admitted"] and rows.get(fixture_id) == verdict
        if not ok:
            failures.append(name)
    return failures


def run_diagnostic_mutants(source: str, corpus: dict[str, Any], responses: dict[str, Any]) -> bool:
    """Exact-reason witnesses, separately runnable with just the stdlib."""
    diagnostic_mutants = (
        ("collision_overwrite", "if probe_key in converted:", "if False:",
         "cause_hidden_nan_none"),
        ("unrelated_response_ignored", "if document_rejection(responses) is not None:",
         "if False:", "cause_mixed_response"),
        ("unrelated_prompt_coerced", "tasks.append(task)",
         "tasks.append(_rekey_containers(task))", "cause_mixed_prompt"),
        ("probe_size_omitted", "return probed is not None and document_rejection(probed) is None",
         "return probed is not None and _bounded_canonical(probed) is not None",
         "cause_expected_oversize"),
        ("original_string_key_shortened", "probe_key = key", "probe_key = 'short'",
         "cause_string_key_over_cap"),
        ("nonfinite_key_coerced", "probe_key = json.dumps(key, allow_nan=False)",
         "probe_key = json.dumps(key, allow_nan=True)", "cause_nonfinite_key_none"),
        ("unsupported_key_coerced", 'raise ValueError("unsupported expected key")',
         "probe_key = str(key)", "cause_tuple_key_none"),
    )
    # Named literal witness must fail for each targeted mutation, not merely crash.
    indexed = {case[0]: case for case in control_cases(corpus, responses)}
    for name, old, new, witness in diagnostic_mutants:
        if source.count(old) != 1:
            print("FAIL: diagnostic mutant anchor:", name)
            return False
        mutant = load_module(source.replace(old, new, 1), f"diagnostic_{name}")
        _, c, r, runner, expected = indexed[witness]
        observed = mutant.score_run(c, r, runner)
        if observed["admitted"] or observed["violations"] == [expected[1]]:
            print("FAIL: diagnostic mutant witness:", name)
            return False
    print("PASS: diagnostic causal matrix 63 worlds; 7/7 exact-reason mutants killed")
    return True


def main() -> int:
    sys.dont_write_bytecode = True
    source = SOURCE.read_text(encoding="utf-8")
    module = load_module(source, "capability_benchmark_under_test")
    corpus = load_json(FIXTURES / "corpus.v1.json")
    responses = load_json(FIXTURES / "responses.v1.json")

    receipt = module.score_run(corpus, responses, RUNNER)
    if not receipt["admitted"]:
        print("FAIL: shipped fixtures rejected:", receipt["violations"])
        return 1
    table = table_of(receipt)
    if table != ORACLE:
        print("FAIL: result table differs from the independent oracle")
        for key in sorted(set(table) | set(ORACLE)):
            if table.get(key) != ORACLE.get(key):
                print("  ", key, "observed", table.get(key), "expected", ORACLE.get(key))
        return 1
    if receipt["summary"] != ORACLE_SUMMARY:
        print("FAIL: summary differs from the independent oracle:", receipt["summary"])
        return 1

    replay = module.score_run(corpus, responses, RUNNER)
    if json.dumps(replay, sort_keys=True) != json.dumps(receipt, sort_keys=True):
        print("FAIL: replay is not deterministic")
        return 1

    import jsonschema

    schema = load_json(SCHEMA)
    validator = jsonschema.Draft7Validator(schema)
    errors = list(validator.iter_errors(receipt))
    if errors:
        print("FAIL: receipt schema:", errors[0].message)
        return 1
    for code in module.VIOLATIONS:
        rejected = module.rejected_receipt([code])
        if list(validator.iter_errors(rejected)):
            print("FAIL: rejected receipt schema for violation:", code)
            return 1

    seen_verdicts = {row["verdict"] for row in receipt["results"]}
    seen_availability = {row["availability"] for row in receipt["results"]}
    seen_correctness = {row["correctness"] for row in receipt["results"]}
    if seen_verdicts != set(module.VERDICTS):
        missing = sorted(set(module.VERDICTS) - seen_verdicts)
        print("FAIL: non-vacuity, verdicts not all reachable:", missing)
        return 1
    if seen_availability != set(module.AVAILABILITIES):
        print("FAIL: non-vacuity, availability states incomplete")
        return 1
    if seen_correctness != set(module.CORRECTNESS):
        print("FAIL: non-vacuity, correctness states incomplete")
        return 1

    control_failures = run_controls(module, corpus, responses)
    if control_failures:
        print("FAIL: controls:", control_failures)
        return 1

    base_fingerprint = json.dumps(
        [module.score_run(corpus, responses, RUNNER),
         [module.score_run(c, r, runner)
          for _, c, r, runner, _ in control_cases(corpus, responses)]],
        sort_keys=True,
    )
    mutants = [
        ("score_comparison_flipped",
         "if output.strip() == expected:",
         "if output.strip() != expected:"),
        ("exact_trim_removed",
         "if output.strip() == expected:",
         "if output == expected:"),
        ("capacity_reported_available",
         "\"CAPACITY\",\n        \"UNKNOWN\",",
         "\"AVAILABLE\",\n        \"UNKNOWN\","),
        ("digest_check_disabled",
         "if task.get(\"digest\") != fixture_digest(task):",
         "if False:"),
        ("missing_result_as_incorrect",
         "\"verdict\": \"NOT_RUN\",",
         "\"verdict\": \"INCORRECT\","),
        ("unknown_token_becomes_zero",
         "\"output\": tokens.get(\"output\")}",
         "\"output\": tokens.get(\"output\") or 0}"),
        ("duplicate_fixture_detection_disabled",
         "if fixture_id in seen_fixtures:",
         "if False:"),
        ("malformed_becomes_incorrect",
         "except (ValueError, TypeError, RecursionError):\n"
         "        return \"MALFORMED\", \"malformed_json\"",
         "except (ValueError, TypeError, RecursionError):\n"
         "        return \"INCORRECT\", \"json_mismatch\""),
        ("empty_version_accepted",
         "return isinstance(value, str) and len(value) > 0",
         "return isinstance(value, str)"),
        ("recursion_guard_removed",
         "except (ValueError, TypeError, RecursionError):\n"
         "        return \"MALFORMED\", \"malformed_json\"",
         "except (ValueError, TypeError):\n"
         "        return \"MALFORMED\", \"malformed_json\""),
        ("nesting_guard_disabled",
         "    if nesting_exceeds(document):\n        return \"document_nesting_exceeded\"\n",
         "    if False:\n        return \"document_nesting_exceeded\"\n"),
        ("duplicate_json_key_guard_disabled",
         "if len(set(keys)) != len(keys):\n            raise ValueError(\"duplicate key\")",
         "if False:\n            raise ValueError(\"duplicate key\")"),
        ("timeout_reported_available",
         "\"NOT_SCORED_TIMEOUT\",\n        \"TIMEOUT\",",
         "\"NOT_SCORED_TIMEOUT\",\n        \"AVAILABLE\","),
        ("runner_validation_disabled",
         "    if not violations:\n        violations = verify_runner(runner)\n",
         "    if False:\n        violations = verify_runner(runner)\n"),
        ("non_finite_canonicalization_enabled",
         "allow_nan=False",
         "allow_nan=True"),
        ("unknown_corpus_key_guard_disabled",
         "if set(corpus) - CORPUS_FIELDS:\n        _add(violations, \"unexpected_key\")",
         "if False:\n        _add(violations, \"unexpected_key\")"),
        ("token_shape_guard_disabled",
         "if not isinstance(tokens, dict) or set(tokens) != TOKEN_FIELDS:",
         "if not isinstance(tokens, dict) or set(tokens) - {\"input\", \"output\"}:"),
        ("mixed_key_mapping_removed",
         "if violations == [\"document_not_serializable\"] "
         "and _mixed_key_only_failure(corpus, responses):",
         "if False:"),
    ]
    killed = 0
    for name, old, new in mutants:
        if old not in source:
            print("FAIL: mutant anchor missing:", name)
            return 1
        mutant = load_module(source.replace(old, new, 1), f"mutant_{name}")
        cases = control_cases(corpus, responses)
        try:
            fingerprint = json.dumps(
                [mutant.score_run(corpus, responses, RUNNER),
                 [mutant.score_run(c, r, runner) for _, c, r, runner, _ in cases]],
                sort_keys=True,
            )
        except Exception:
            fingerprint = "mutant raised"
        if fingerprint != base_fingerprint:
            killed += 1
        else:
            print("FAIL: mutant survived:", name)
            return 1

    if not run_diagnostic_mutants(source, corpus, responses):
        return 1

    print(
        f"PASS: {len(ORACLE)} fixtures, {len(control_cases(corpus, responses))} controls, "
        f"{killed}/{len(mutants)} source mutants killed, deterministic replay and schema verified."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
