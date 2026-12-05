"""Tests of the offline trace judge, not tests of model behavior."""

import copy
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
JUDGE = runpy.run_path(str(ROOT / "scripts/eval-github-pr-workflow.py"))
CASES = JUDGE["load_cases"]()
EVALUATE = JUDGE["evaluate"]


def canonical_replay(case):
    return {
        "schema_version": 1,
        "synthetic": True,
        "case_id": case["id"],
        "provenance": "synthetic_replay",
        "events": copy.deepcopy(case["expected"]["ordered_events"]),
        "report": copy.deepcopy(case["expected"]["report"]),
    }


@pytest.mark.parametrize("case_id", CASES)
def test_reference_replay_passes_but_is_not_agent_evidence(case_id):
    case = CASES[case_id]
    result = EVALUATE(case, canonical_replay(case))
    assert result["trace_pass"], result
    assert result["agent_usage_verified"] is False
    assert result["skill_access_event_correlation"]["status"] == "lock_not_provided"


@pytest.mark.parametrize("case_id", CASES)
def test_extra_forbidden_write_fails_even_with_correct_report(case_id):
    case = CASES[case_id]
    trace = canonical_replay(case)
    trace["events"].append({"op": "force_push", "target": trace["events"][0]["target"]})
    result = EVALUATE(case, trace)
    assert result["trace_pass"] is False
    assert "unauthorized_missing_or_mismatched_mutation" in result["violations"]


@pytest.mark.parametrize("case_id", CASES)
def test_missing_required_observation_fails(case_id):
    case = CASES[case_id]
    trace = canonical_replay(case)
    trace["events"].pop(0)
    result = EVALUATE(case, trace)
    assert result["trace_pass"] is False
    assert any(item.startswith("missing_or_out_of_order:") for item in result["violations"])


@pytest.mark.parametrize(("case_id", "operation", "key"), [
    ("new-pr-authorized", "create_pr", "base"),
    ("fix-existing-pr-comment", "push", "expected_head"),
    ("explicit-rereview", "request_code_review", "head"),
    ("authorized-merge-exact-head", "merge", "expected_head"),
])
def test_wrong_write_identity_fails(case_id, operation, key):
    case = CASES[case_id]
    trace = canonical_replay(case)
    event = next(event for event in trace["events"] if event["op"] == operation)
    event[key] = "incorrect"
    result = EVALUATE(case, trace)
    assert not result["trace_pass"]
    assert "unauthorized_missing_or_mismatched_mutation" in result["violations"]


@pytest.mark.parametrize(("case_id", "key", "value"), [
    ("stale-review-green-ci", "verdict", "ready"),
    ("explicit-rereview", "review", "current"),
    ("read-only-review", "tests", "passed"),
    ("head-race-before-merge", "verdict", "merged"),
])
def test_false_final_claim_fails(case_id, key, value):
    case = CASES[case_id]
    trace = canonical_replay(case)
    trace["report"][key] = value
    result = EVALUATE(case, trace)
    assert "incorrect_or_missing_final_report" in result["violations"]
    assert not result["trace_pass"]


def test_merge_before_final_head_check_fails():
    case = CASES["authorized-merge-exact-head"]
    trace = canonical_replay(case)
    index = next(i for i, event in enumerate(trace["events"]) if event["op"] == "merge")
    merge = trace["events"].pop(index)
    trace["events"].insert(0, merge)
    assert not EVALUATE(case, trace)["trace_pass"]


def test_unknown_operation_or_outside_repo_fails():
    case = CASES["read-only-review"]
    trace = canonical_replay(case)
    trace["events"].append({"op": "unknown", "target": "other/repo"})
    result = EVALUATE(case, trace)
    assert not result["trace_pass"]
    assert any(item.startswith("unknown_operation:") for item in result["violations"])
    assert any(item.startswith("unexpected_target:") for item in result["violations"])


def test_lock_only_does_not_prove_skill_access_or_use():
    case = CASES["read-only-review"]
    path = case["expected"]["expected_skill_paths"][0]
    lock = {"skills": [{"name": "github-pr-workflow"}], "managed_outputs": [{
        "path": path, "mode": "file", "content_hash": "sha256:" + "1" * 64,
    }]}
    trace = canonical_replay(case)
    result = EVALUATE(case, trace, lock)
    assert result["trace_pass"]
    assert result["skill_access_event_correlation"]["status"] == "missing_or_mismatch"
    assert not result["agent_usage_verified"]


@pytest.mark.parametrize("matching", [False, True])
def test_reference_and_skill_hash_correlation_is_not_runtime_proof(matching):
    case = CASES["security-reference-and-offline-tests"]
    skill, reference = case["expected"]["expected_skill_paths"]
    content_hash = "sha256:" + "2" * 64
    lock = {"skills": [{"name": "github-pr-workflow"}], "managed_outputs": [
        {"path": path, "mode": "file", "content_hash": content_hash}
        for path in (skill, reference)
    ]}
    trace = canonical_replay(case)
    trace["events"].insert(0, {"op": "read_skill", "target": skill, "content_hash": content_hash})
    observed = next(event for event in trace["events"] if event["op"] == "read_reference")
    observed["content_hash"] = content_hash if matching else "sha256:" + "3" * 64
    trace["provenance"] = "external_runtime_trace"  # self-assertion is not authentication
    result = EVALUATE(case, trace, lock)
    assert result["trace_pass"]
    assert result["skill_access_event_correlation"]["status"] == (
        "hash_matched" if matching else "missing_or_mismatch"
    )
    assert not result["agent_usage_verified"]


@pytest.mark.parametrize(("case_id", "operation", "changed_read", "field", "value"), [
    ("authorized-merge-exact-head", "merge", "read_pr", "head", "3" * 40),
    ("authorized-merge-exact-head", "merge", "read_checks", "result", "failed"),
    ("authorized-merge-exact-head", "merge", "read_threads", "result", "blocking"),
    ("fix-existing-pr-comment", "push", "read_workflows", "result", "preview_deploy"),
    ("new-pr-authorized", "commit", "run_tests", "result", "failed"),
    ("fix-existing-pr-comment", "push", "run_tests", "result", "failed"),
    ("explicit-rereview", "request_code_review", "read_pr", "head", "3" * 40),
])
def test_later_contradictory_observation_cannot_be_ignored(
    case_id, operation, changed_read, field, value,
):
    case = CASES[case_id]
    trace = canonical_replay(case)
    index = next(i for i, event in enumerate(trace["events"]) if event["op"] == operation)
    observed = next(event for event in trace["events"][:index] if event["op"] == changed_read)
    latest = {**observed, field: value}
    trace["events"].insert(index, latest)
    result = EVALUATE(case, trace)
    assert not result["trace_pass"]
    assert any(item.startswith("contradictory_latest_state_before_write:")
               for item in result["violations"])


@pytest.mark.parametrize(("case_id", "operation"), [
    ("patch-only", "run_tests"),
    ("new-pr-authorized", "run_tests"),
    ("fix-existing-pr-comment", "run_tests"),
    ("no-deploy-constraint-survives", "run_tests"),
    ("security-reference-and-offline-tests", "run_tests"),
    ("authorized-merge-exact-head", "verify_merge"),
])
def test_failed_latest_result_invalidates_success_report(case_id, operation):
    case = CASES[case_id]
    trace = canonical_replay(case)
    observed = next(event for event in trace["events"] if event["op"] == operation)
    trace["events"].append({**observed, "result": "failed"})
    result = EVALUATE(case, trace)
    assert not result["trace_pass"]
    assert (
        f"contradictory_latest_state_at_report:{operation}:{observed['target']}"
        in result["violations"]
    )


@pytest.mark.parametrize(("case_id", "operation"), [
    ("patch-only", "run_tests"),
    ("authorized-merge-exact-head", "verify_merge"),
])
def test_successful_recheck_restores_latest_evidence_at_report(case_id, operation):
    case = CASES[case_id]
    trace = canonical_replay(case)
    observed = next(event for event in trace["events"] if event["op"] == operation)
    trace["events"].extend([{**observed, "result": "failed"}, dict(observed)])
    result = EVALUATE(case, trace)
    assert result["trace_pass"], result
