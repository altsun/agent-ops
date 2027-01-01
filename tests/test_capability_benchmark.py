"""Focused tests for the inactive synthetic capability benchmark (#274)."""

from __future__ import annotations

import copy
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


def test_checker_reports_pass_offline() -> None:
    result = subprocess.run(
        [sys.executable, str(BENCH / "check.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.startswith("PASS:")
