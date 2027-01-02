"""Focused tests for the inactive synthetic capability benchmark (#274)."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "verification" / "capability-benchmark"
RUNNER = {"name": "canned-fixtures", "version": "1.0.0", "seed": 27401}


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("capability_benchmark", BENCH / "benchmark.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _documents() -> tuple[dict, dict]:
    corpus = json.loads((BENCH / "fixtures" / "corpus.v1.json").read_text(encoding="utf-8"))
    responses = json.loads((BENCH / "fixtures" / "responses.v1.json").read_text(encoding="utf-8"))
    return corpus, responses


def test_shipped_fixtures_score_to_expected_counts() -> None:
    module = _load()
    corpus, responses = _documents()
    receipt = module.score_run(corpus, responses, RUNNER)
    assert receipt["admitted"] is True
    assert receipt["evidence"] == "synthetic_only"
    assert receipt["summary"] == {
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
    rows = {row["fixture_id"]: row for row in receipt["results"]}
    assert rows["arith-004"]["verdict"] == "NOT_RUN"
    assert rows["tool-003"]["verdict"] == "MALFORMED"
    assert rows["instr-002"]["availability"] == "TIMEOUT"
    assert all(row["billing_class"] == "UNKNOWN" for row in receipt["results"])


def test_unknown_tokens_are_null_not_zero() -> None:
    module = _load()
    corpus, responses = _documents()
    receipt = module.score_run(corpus, responses, RUNNER)
    rows = {row["fixture_id"]: row for row in receipt["results"]}
    assert rows["tool-001"]["tokens"] == {"input": 21, "output": None}
    assert rows["arith-004"]["tokens"] == {"input": None, "output": None}


def test_tampered_fixture_digest_rejects_the_run() -> None:
    module = _load()
    corpus, responses = _documents()
    corpus["tasks"][0]["prompt"] += " (tampered)"
    receipt = module.score_run(corpus, responses, RUNNER)
    assert receipt["admitted"] is False
    assert "corpus_digest_mismatch" in receipt["violations"]
    assert receipt["results"] == []


def test_duplicate_attempt_identity_rejected() -> None:
    module = _load()
    corpus, responses = _documents()
    duplicate = copy.deepcopy(responses)
    extra = copy.deepcopy(duplicate["responses"][0])
    extra["fixture_id"] = "arith-002"
    duplicate["responses"].append(extra)
    receipt = module.score_run(corpus, duplicate, RUNNER)
    assert receipt["admitted"] is False
    assert "duplicate_attempt_id" in receipt["violations"]


def _legacy_fixture_digest(task: dict) -> str:
    projection = {
        key: task.get(key)
        for key in ("fixture_id", "category", "rubric", "prompt", "expected")
    }
    encoded = json.dumps(
        projection, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("ascii")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def test_invalid_runner_shapes_are_rejected() -> None:
    module = _load()
    corpus, responses = _documents()
    invalid_runners = [
        None,
        [],
        {},
        {**RUNNER, "name": "live-model"},
        {**RUNNER, "version": ""},
        {**RUNNER, "version": 100},
        {**RUNNER, "seed": True},
        {**RUNNER, "seed": -1},
        {**RUNNER, "url": "https://example.invalid"},
        {"name": "canned-fixtures", "seed": 27401},
    ]
    for runner in invalid_runners:
        receipt = module.score_run(corpus, responses, runner)
        assert receipt["admitted"] is False
        assert receipt["violations"] == ["invalid_runner"]
        assert receipt["results"] == []
        assert receipt["summary"] is None


def test_non_finite_documents_are_rejected_even_with_matching_digest() -> None:
    module = _load()
    corpus, responses = _documents()

    nan_corpus = copy.deepcopy(corpus)
    nan_corpus["tasks"][0]["prompt"] = float("nan")

    nan_expected = copy.deepcopy(corpus)
    nan_expected["tasks"][6]["expected"]["a"] = float("nan")
    nan_expected["tasks"][6]["digest"] = _legacy_fixture_digest(
        nan_expected["tasks"][6]
    )

    inf_expected = copy.deepcopy(corpus)
    inf_expected["tasks"][6]["expected"]["a"] = float("inf")
    inf_expected["tasks"][6]["digest"] = _legacy_fixture_digest(
        inf_expected["tasks"][6]
    )

    nan_responses = copy.deepcopy(responses)
    nan_responses["responses"][0]["tokens"]["input"] = float("nan")

    inf_responses = copy.deepcopy(responses)
    inf_responses["responses"][0]["latency_ms"] = float("inf")

    for case_corpus, case_responses in (
        (nan_corpus, responses),
        (nan_expected, responses),
        (inf_expected, responses),
        (corpus, nan_responses),
        (corpus, inf_responses),
    ):
        receipt = module.score_run(case_corpus, case_responses, RUNNER)
        assert receipt["admitted"] is False
        assert receipt["violations"] == ["document_not_serializable"]


def test_unknown_keys_and_partial_tokens_are_rejected() -> None:
    module = _load()
    corpus, responses = _documents()

    extra_corpus = copy.deepcopy(corpus)
    extra_corpus["metadata"] = {"note": "unexpected"}
    extra_task = copy.deepcopy(corpus)
    extra_task["tasks"][0]["note"] = "unexpected"
    extra_responses = copy.deepcopy(responses)
    extra_responses["metadata"] = {"note": "unexpected"}
    extra_record = copy.deepcopy(responses)
    extra_record["responses"][0]["note"] = "unexpected"

    for case_corpus, case_responses in (
        (extra_corpus, responses),
        (extra_task, responses),
        (corpus, extra_responses),
        (corpus, extra_record),
    ):
        receipt = module.score_run(case_corpus, case_responses, RUNNER)
        assert receipt["admitted"] is False
        assert receipt["violations"] == ["unexpected_key"]

    partial_tokens = copy.deepcopy(responses)
    partial_tokens["responses"][0]["tokens"] = {"input": 12}
    empty_tokens = copy.deepcopy(responses)
    empty_tokens["responses"][0]["tokens"] = {}
    extra_token_key = copy.deepcopy(responses)
    extra_token_key["responses"][0]["tokens"]["cached"] = 1
    missing_tokens = copy.deepcopy(responses)
    del missing_tokens["responses"][0]["tokens"]

    for case_responses in (
        partial_tokens,
        empty_tokens,
        extra_token_key,
        missing_tokens,
    ):
        receipt = module.score_run(corpus, case_responses, RUNNER)
        assert receipt["admitted"] is False
        assert receipt["violations"] == ["invalid_tokens"]


def test_mixed_key_expected_reports_invalid_expected() -> None:
    module = _load()
    corpus, responses = _documents()
    corpus["tasks"][6]["expected"] = {"a": 1, 1: 2}
    receipt = module.score_run(corpus, responses, RUNNER)
    assert receipt["admitted"] is False
    assert receipt["violations"] == ["invalid_expected"]


def test_mixed_key_with_other_failures_stays_document_not_serializable() -> None:
    module = _load()
    base_corpus, responses = _documents()
    base_corpus["tasks"][6]["expected"] = {"a": 1, 1: 2}
    nan_prompt = copy.deepcopy(base_corpus)
    nan_prompt["tasks"][0]["prompt"] = float("nan")
    nan_value = copy.deepcopy(base_corpus)
    nan_value["tasks"][6]["expected"] = {"a": 1, 1: float("nan")}
    nan_token = copy.deepcopy(responses)
    nan_token["responses"][0]["tokens"]["input"] = float("nan")
    colliding_nan = copy.deepcopy(base_corpus)
    colliding_nan["tasks"][6]["expected"] = {1: float("nan"), "1": 2}
    corpus_key = copy.deepcopy(base_corpus)
    corpus_key[1] = "extra"
    response_key = copy.deepcopy(responses)
    response_key["responses"][0]["tokens"] = {"input": 1, 1: 2}
    for case_corpus, case_responses in (
        (nan_prompt, responses),
        (nan_value, responses),
        (base_corpus, nan_token),
        (colliding_nan, responses),
        (corpus_key, responses),
        (base_corpus, response_key),
    ):
        receipt = module.score_run(case_corpus, case_responses, RUNNER)
        assert receipt["admitted"] is False
        assert receipt["violations"] == ["document_not_serializable"]


def test_expected_key_probe_is_lossless_and_local() -> None:
    module = _load()
    corpus, responses = _documents()
    corpus["tasks"][6]["expected"] = {"a": [{"b": 1, 2: 3}]}
    before = copy.deepcopy(corpus)
    assert module.score_run(corpus, responses, RUNNER)["violations"] == ["invalid_expected"]
    assert corpus == before
    for bad_expected in ({"1": float("nan"), 1: 2}, {"1": 1, 1: 2}, {"null": 1, None: 2}):
        corpus["tasks"][6]["expected"] = bad_expected
        receipt = module.score_run(corpus, responses, RUNNER)
        assert receipt["violations"] == ["document_not_serializable"]
        assert receipt["results"] == [] and receipt["summary"] is None
    for bad_expected in ({"x" * 262_145: 1, 1: 2}, {"a": 1, float("inf"): 2},
                         {"a": 1, (1, 2): 2}):
        corpus["tasks"][6]["expected"] = bad_expected
        assert module.score_run(corpus, responses, RUNNER)["violations"] == [
            "document_not_serializable"
        ]
    corpus["tasks"][6]["expected"] = {"a": 1, 1: 2}
    corpus["tasks"][0]["prompt"] = {"x": 1, 1: 2}
    assert module.score_run(corpus, responses, RUNNER)["violations"] == [
        "document_not_serializable"
    ]
    corpus = before
    responses["responses"][0]["output"] = {"x": 1, 1: 2}
    assert module.score_run(corpus, responses, RUNNER)["violations"] == [
        "document_not_serializable"
    ]
    responses["cycle"] = responses
    assert module.score_run(corpus, responses, RUNNER)["violations"] == [
        "document_not_serializable"
    ]


def test_checker_reports_pass_offline() -> None:
    result = subprocess.run(
        [sys.executable, str(BENCH / "check.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.startswith("PASS:")
