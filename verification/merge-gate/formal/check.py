#!/usr/bin/env python3
"""Bounded exhaustive model check, differential oracle and mutation suite.

Formal claim: for the finite abstract state space described in README.md, the
reference evaluator's decision equals an independently written predicate for
every enumerated state.  This is a proof over the model, not a proof of GitHub,
the network collector, runner isolation or Python's interpreter.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shutil
import sys
import tempfile
from itertools import product
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
GATE = HERE.parent
REAL = GATE / "decision.py"
HEAD = "a" * 40
OLD = "9" * 40
BASE = "b" * 40
FILE_HASH = "c" * 64
REPO = "altsun/example"
WORKFLOW_ID = 123
PATH = ".github/workflows/ci.yml"
JOBS = ["test (linux)", "test (windows)"]

BLOCKING = {"FAILURE", "CANCELLED", "TIMED_OUT", "REQUIRED_SKIPPED", "INVALID_EVIDENCE"}
HOLDING = {"MISSING", "PENDING", "QUEUED", "NEUTRAL", "STALE", "UNKNOWN", "MISSING_REQUIRED_REVIEW"}
ELIGIBLE = {"SUCCESS", "JUSTIFIED_NOT_APPLICABLE"}


class CheckFailure(AssertionError):
    pass


def load_module(path: Path, name: str = "merge_gate_candidate") -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise CheckFailure("cannot load candidate")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def profile(*, jna: str | None = None, review: bool = True, allow_same: bool = True) -> dict[str, Any]:
    item: dict[str, Any] = {
        "schema_version": 1,
        "repository": REPO,
        "base_branch": "main",
        "enforcement_mode": "WORKFLOW_READY",
        "gate_check_name": "agent-ops / quality-gate",
        "required_workflows": [
            {
                "id": "example-ci",
                "workflow_id": WORKFLOW_ID,
                "name": "CI",
                "path": PATH,
                "file_sha256": FILE_HASH,
                "required_jobs": list(JOBS),
            }
        ],
        "required_review": {
            "enabled": review,
            "allowed_associations": ["OWNER", "MEMBER", "COLLABORATOR"],
            "allow_same_account_reviewer": allow_same,
        },
        "advisory_workflows": [],
        "local_profile": {"path": ".github/merge-gate/profile.v1.json", "required": True},
    }
    if jna is not None:
        item["required_workflows"][0]["justified_not_applicable"] = jna
    return item


def context(*, draft: bool = False) -> dict[str, Any]:
    return {
        "repository": REPO,
        "pr": 7,
        "head_sha": HEAD,
        "base_sha": BASE,
        "event": "pull_request",
        "draft": draft,
        "author_login": "altsun",
    }


def job(name: str, **changes: Any) -> dict[str, Any]:
    value = {
        "name": name,
        "status": "completed",
        "conclusion": "success",
        "head_sha": HEAD,
        "run_id": 10,
        "run_attempt": 1,
    }
    value.update(changes)
    return value


def run(*, jobs: list[dict[str, Any]] | None = None, **changes: Any) -> dict[str, Any]:
    value = {
        "id": 10,
        "run_attempt": 1,
        "run_number": 10,
        "created_at": "2027-01-01T00:00:00Z",
        "head_sha": HEAD,
        "event": "pull_request",
        "status": "completed",
        "conclusion": "success",
        "repository": REPO,
        "pull_request_number": 7,
        "jobs": jobs if jobs is not None else [job(name) for name in JOBS],
    }
    value.update(changes)
    return value


def review(**changes: Any) -> dict[str, Any]:
    value = {
        "schema_version": 1,
        "repository": REPO,
        "pr": 7,
        "head_sha": HEAD,
        "verdict": "APPROVE",
        "reviewer": "deepseek-flash (separate review run)",
        "reviewer_login": "altsun",
        "independence": "separate-run",
        "comment_id": 1,
        "author_association": "OWNER",
    }
    value.update(changes)
    return value


def evidence(
    *,
    runs: list[dict[str, Any]] | None = None,
    workflows: list[dict[str, Any]] | None = None,
    reviews: list[dict[str, Any]] | None = None,
    file_sha: str | None = FILE_HASH,
    repository: str = REPO,
    pr: int = 7,
    head: str = HEAD,
) -> dict[str, Any]:
    return {
        "repository": repository,
        "pr": pr,
        "head_sha": head,
        "workflows": workflows
        if workflows is not None
        else [
            {
                "workflow_id": WORKFLOW_ID,
                "path": PATH,
                "file_sha256": file_sha,
                "runs": runs if runs is not None else [run()],
            }
        ],
        "reviews": reviews if reviews is not None else [review()],
        "advisory": [],
    }


def oracle_status(status: str) -> str:
    return "BLOCK" if status in BLOCKING else "HOLD" if status in HOLDING else "ELIGIBLE" if status in ELIGIBLE else "INVALID"


def oracle_decision(statuses: list[str]) -> str:
    """Independent predicate derived from the decision contract, not a status table copy."""
    if not statuses:
        return "BLOCK"
    if any(item in BLOCKING for item in statuses):
        return "BLOCK"
    if all(item in ELIGIBLE for item in statuses):
        return "ELIGIBLE"
    if all(item in ELIGIBLE or item in HOLDING for item in statuses):
        return "HOLD"
    return "BLOCK"


def _raw_job_case(case: str) -> list[dict[str, Any]]:
    if case == "success":
        return [job(JOBS[0]), job(JOBS[1])]
    if case == "extra_unrelated_success":
        return [job(JOBS[0]), job(JOBS[1]), job("unrelated-advisory")]
    if case == "first_failure":
        return [job(JOBS[0], conclusion="failure"), job(JOBS[1])]
    if case == "second_failure":
        return [job(JOBS[0]), job(JOBS[1], conclusion="failure")]
    if case == "both_failure":
        return [job(JOBS[0], conclusion="failure"), job(JOBS[1], conclusion="failure")]
    if case == "first_skipped":
        return [job(JOBS[0], conclusion="skipped"), job(JOBS[1])]
    if case == "second_skipped":
        return [job(JOBS[0]), job(JOBS[1], conclusion="skipped")]
    if case == "first_cancelled":
        return [job(JOBS[0], conclusion="cancelled"), job(JOBS[1])]
    if case == "second_timed_out":
        return [job(JOBS[0]), job(JOBS[1], conclusion="timed_out")]
    if case == "neutral":
        return [job(JOBS[0], conclusion="neutral"), job(JOBS[1])]
    if case == "unknown":
        return [job(JOBS[0], conclusion="surprise"), job(JOBS[1])]
    if case == "missing_first":
        return [job(JOBS[1])]
    if case == "missing_second":
        return [job(JOBS[0])]
    if case == "missing_both":
        return [job("unrelated-advisory")]
    if case == "duplicate_first":
        return [job(JOBS[0]), job(JOBS[0]), job(JOBS[1])]
    if case == "job_wrong_sha":
        return [job(JOBS[0], head_sha=OLD), job(JOBS[1])]
    if case == "job_wrong_runid":
        return [job(JOBS[0], run_id=999), job(JOBS[1])]
    if case == "job_pending":
        return [job(JOBS[0], status="in_progress", conclusion=None), job(JOBS[1])]
    if case == "job_queued":
        return [job(JOBS[0], status="queued", conclusion=None), job(JOBS[1])]
    raise CheckFailure("unknown raw job case")


def _raw_oracle_status(state: dict[str, str | None]) -> str:
    jna = state["jna"]
    if jna == "valid":
        return "JUSTIFIED_NOT_APPLICABLE"
    if jna == "empty":
        return "INVALID_EVIDENCE"
    binding = state["binding"]
    if binding in ("missing_workflow", "wrong_workflow_id", "wrong_run_repo",
                   "wrong_run_pr", "wrong_run_event", "wrong_run_sha"):
        return "MISSING"
    if binding in ("wrong_path", "wrong_hash", "duplicate_workflow"):
        return "INVALID_EVIDENCE"
    run_state = state["run_state"]
    if run_state == "missing":
        return "MISSING"
    if run_state == "queued":
        return "QUEUED"
    if run_state == "in_progress":
        return "PENDING"
    conclusion = state["conclusion"]
    if conclusion == "cancelled":
        return "CANCELLED"
    if conclusion == "timed_out":
        return "TIMED_OUT"
    if conclusion == "startup_failure":
        return "FAILURE"
    case = state["job_case"]
    mapping = {
        "success": "SUCCESS",
        "extra_unrelated_success": "SUCCESS",
        "first_failure": "FAILURE",
        "second_failure": "FAILURE",
        "both_failure": "FAILURE",
        "first_skipped": "REQUIRED_SKIPPED",
        "second_skipped": "REQUIRED_SKIPPED",
        "first_cancelled": "CANCELLED",
        "second_timed_out": "TIMED_OUT",
        "neutral": "NEUTRAL",
        "unknown": "UNKNOWN",
        "missing_first": "MISSING",
        "missing_second": "MISSING",
        "missing_both": "MISSING",
        "duplicate_first": "INVALID_EVIDENCE",
        "job_wrong_sha": "INVALID_EVIDENCE",
        "job_wrong_runid": "INVALID_EVIDENCE",
        "job_pending": "PENDING",
        "job_queued": "QUEUED",
    }
    return mapping[case]


def _raw_review_state(module: Any, review_state: str, allow_same: bool) -> dict[str, Any]:
    if review_state == "approve":
        records = [review()]
    elif review_state == "missing":
        records = []
    elif review_state == "block":
        records = [review(verdict="BLOCK")]
    elif review_state == "stale":
        records = [review(head_sha=OLD)]
    elif review_state == "invalid_assoc":
        records = [review(author_association="FIRST_TIME_CONTRIBUTOR")]
    elif review_state == "wrong_repo":
        records = [review(repository="altsun/other")]
    elif review_state == "invalid_independence":
        records = [review(independence="self")]
    else:
        raise CheckFailure("unknown review state")
    return records


def _raw_case(
    state: dict[str, str | None], *, allow_same: bool
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], str]:
    binding = state["binding"]
    run_state = state["run_state"]
    case_name = state["job_case"]
    assert case_name is not None
    conclusion = state["conclusion"]
    jna = state["jna"]
    profile_value = profile(
        jna={"valid": "workflow is not applicable to this path", "empty": " "}.get(jna or "none")
        if jna in ("valid", "empty")
        else None,
        allow_same=allow_same,
    )
    runs: list[dict[str, Any]] = []
    if run_state == "missing":
        runs = []
    elif run_state == "queued":
        runs = [run(status="queued", conclusion=None)]
    elif run_state == "in_progress":
        runs = [run(status="in_progress", conclusion=None)]
    else:
        runs = [run(jobs=_raw_job_case(case_name), conclusion=conclusion)]
    run_changes: dict[str, Any] = {}
    if binding == "wrong_run_repo":
        run_changes["repository"] = "altsun/other"
    elif binding == "wrong_run_pr":
        run_changes["pull_request_number"] = 8
    elif binding == "wrong_run_event":
        run_changes["event"] = "push"
    elif binding == "wrong_run_sha":
        run_changes["head_sha"] = OLD
    if run_changes and runs:
        runs[0].update(run_changes)
    workflows: list[dict[str, Any]] | None = None
    if binding == "missing_workflow":
        workflows = []
    elif binding == "wrong_workflow_id":
        workflows = [{"workflow_id": 999, "path": PATH, "file_sha256": FILE_HASH, "runs": runs}]
    elif binding == "wrong_path":
        workflows = [{"workflow_id": WORKFLOW_ID, "path": ".github/workflows/other.yml",
                      "file_sha256": FILE_HASH, "runs": runs}]
    elif binding == "wrong_hash":
        workflows = [{"workflow_id": WORKFLOW_ID, "path": PATH,
                      "file_sha256": "d" * 64, "runs": runs}]
    elif binding == "duplicate_workflow":
        workflows = [
            {"workflow_id": WORKFLOW_ID, "path": PATH, "file_sha256": FILE_HASH, "runs": runs},
            {"workflow_id": WORKFLOW_ID, "path": PATH, "file_sha256": FILE_HASH, "runs": runs},
        ]
    evidence_value = evidence(
        runs=runs,
        workflows=workflows,
        reviews=_raw_review_state(None, state["review_state"], allow_same),
    )
    workflow_status = _raw_oracle_status(state)
    review_status = {
        "approve": "SUCCESS",
        "missing": "MISSING_REQUIRED_REVIEW",
        "block": "FAILURE",
        "stale": "STALE",
        "invalid_assoc": "INVALID_EVIDENCE",
        "wrong_repo": "INVALID_EVIDENCE",
        "invalid_independence": "INVALID_EVIDENCE",
        "same_account_forbidden": "INVALID_EVIDENCE",
    }[state["review_state"]]
    return profile_value, evidence_value, context(), oracle_decision([workflow_status, review_status])


RAW_DIMENSIONS = {
    "binding": [
        "ok", "missing_workflow", "wrong_workflow_id", "wrong_path", "wrong_hash",
        "duplicate_workflow", "wrong_run_repo", "wrong_run_pr", "wrong_run_event",
        "wrong_run_sha",
    ],
    "run_state": ["missing", "queued", "in_progress", "completed"],
    "conclusion": ["success", "failure", "cancelled", "timed_out", "startup_failure", "surprise"],
    "job_case": [
        "success", "extra_unrelated_success", "first_failure", "second_failure",
        "both_failure", "first_skipped", "second_skipped", "first_cancelled",
        "second_timed_out", "neutral", "unknown", "missing_first", "missing_second",
        "missing_both", "duplicate_first", "job_wrong_sha", "job_wrong_runid",
        "job_pending", "job_queued",
    ],
    "jna": ["none", "valid", "empty"],
    "review_state": [
        "approve", "missing", "block", "stale", "invalid_assoc", "wrong_repo",
        "invalid_independence",
    ],
}


def exhaustive_raw(module: Any) -> tuple[int, list[str]]:
    checked = 0
    failures: list[str] = []
    for values in product(
        RAW_DIMENSIONS["binding"],
        RAW_DIMENSIONS["run_state"],
        RAW_DIMENSIONS["conclusion"],
        RAW_DIMENSIONS["job_case"],
        RAW_DIMENSIONS["jna"],
        RAW_DIMENSIONS["review_state"],
    ):
        state = dict(zip(RAW_DIMENSIONS, values, strict=True))
        # A missing/queued/in-progress run has no job evidence; fixing irrelevant
        # dimensions avoids counting meaningless Cartesian products.
        if state["run_state"] != "completed" and state["conclusion"] != "success":
            continue
        if state["run_state"] != "completed" and state["job_case"] != "success":
            continue
        profile_value, evidence_value, context_value, expected = _raw_case(state, allow_same=True)
        actual = module.evaluate(profile_value, evidence_value, context_value)["decision"]
        checked += 1
        if actual != expected:
            failures.append(json.dumps({"state": state, "expected": expected, "actual": actual}))
            if len(failures) >= 20:
                break
    return checked, failures


def _workflow_fixture(workflow_id: int, category: str) -> tuple[dict[str, Any], dict[str, Any]]:
    path = f".github/workflows/wf-{workflow_id}.yml"
    requirement = {
        "id": f"wf-{workflow_id}",
        "workflow_id": workflow_id,
        "name": f"workflow {workflow_id}",
        "path": path,
        "file_sha256": FILE_HASH,
        "required_jobs": ["test"],
    }
    status_map = {
        "success": "SUCCESS",
        "failure": "FAILURE",
        "skipped": "REQUIRED_SKIPPED",
        "missing_run": "MISSING",
        "pending": "PENDING",
        "queued": "QUEUED",
        "neutral": "NEUTRAL",
        "unknown": "UNKNOWN",
        "invalid_hash": "INVALID_EVIDENCE",
    }
    if category == "missing_run":
        runs: list[dict[str, Any]] = []
    elif category == "pending":
        runs = [run(status="in_progress", conclusion=None, jobs=[job("test")])]
    elif category == "queued":
        runs = [run(status="queued", conclusion=None, jobs=[job("test")])]
    else:
        conclusion = {
            "success": "success",
            "failure": "failure",
            "skipped": "skipped",
            "neutral": "neutral",
            "unknown": "surprise",
            "invalid_hash": "success",
        }[category]
        runs = [run(jobs=[job("test", conclusion=conclusion)])]
    record = {
        "workflow_id": workflow_id,
        "path": path,
        "file_sha256": "d" * 64 if category == "invalid_hash" else FILE_HASH,
        "runs": runs,
    }
    return requirement, {"record": record, "status": status_map[category]}


def two_requirement_domain(module: Any) -> tuple[int, list[str]]:
    checked = 0
    failures: list[str] = []
    categories = [
        "success", "failure", "skipped", "missing_run", "pending", "queued",
        "neutral", "unknown", "invalid_hash",
    ]
    review_cases = {
        "approve": ("SUCCESS", [review()]),
        "missing": ("MISSING_REQUIRED_REVIEW", []),
        "block": ("FAILURE", [review(verdict="BLOCK")]),
        "stale": ("STALE", [review(head_sha=OLD)]),
    }
    for first, second, review_case in product(categories, categories, review_cases):
        req_a, fixture_a = _workflow_fixture(123, first)
        req_b, fixture_b = _workflow_fixture(124, second)
        review_status, review_records = review_cases[review_case]
        profile_value = profile(review=False)
        profile_value["required_workflows"] = [req_a, req_b]
        profile_value["required_review"]["enabled"] = True
        evidence_value = evidence(
            workflows=[fixture_a["record"], fixture_b["record"]],
            reviews=review_records,
        )
        expected = oracle_decision([fixture_a["status"], fixture_b["status"], review_status])
        actual = module.evaluate(profile_value, evidence_value, context())["decision"]
        checked += 1
        if actual != expected:
            failures.append(
                json.dumps(
                    {
                        "case": "two_workflows",
                        "first": first,
                        "second": second,
                        "review": review_case,
                        "expected": expected,
                        "actual": actual,
                    }
                )
            )
            if len(failures) >= 20:
                break
    return checked, failures


def targeted_cases() -> list[tuple[str, dict[str, Any], dict[str, Any], dict[str, Any], str]]:
    cases: list[tuple[str, dict[str, Any], dict[str, Any], dict[str, Any], str]] = []
    cases.append(("positive", profile(), evidence(), context(), "ELIGIBLE"))
    cases.append(("empty_inventory", {**profile(), "required_workflows": []}, evidence(), context(), "BLOCK"))
    cases.append(("draft", profile(), evidence(), context(draft=True), "HOLD"))
    cases.append(("jna_valid", profile(jna="not applicable"), evidence(runs=[]), context(), "ELIGIBLE"))
    cases.append(("jna_empty", profile(jna=" "), evidence(runs=[]), context(), "BLOCK"))
    cases.append(("review_disabled", profile(review=False), evidence(reviews=[]), context(), "ELIGIBLE"))
    cases.append(("wrong_repo_top", profile(), evidence(repository="altsun/other"), context(), "BLOCK"))
    cases.append(("wrong_pr_top", profile(), evidence(pr=8), context(), "BLOCK"))
    cases.append(("stale_head_top", profile(), evidence(head=OLD), context(), "HOLD"))
    cases.append(("missing_review", profile(), evidence(reviews=[]), context(), "HOLD"))
    cases.append(("block_review", profile(), evidence(reviews=[review(verdict="BLOCK")]), context(), "BLOCK"))
    cases.append(
        (
            "approve_and_block_review",
            profile(),
            evidence(reviews=[review(verdict="APPROVE"), review(verdict="BLOCK", comment_id=2)]),
            context(),
            "BLOCK",
        )
    )
    cases.append(
        (
            "same_account_forbidden",
            profile(allow_same=False),
            evidence(),
            context(),
            "BLOCK",
        )
    )
    cases.append(
        (
            "advisory_cannot_substitute",
            profile(),
            {
                **evidence(runs=[]),
                "advisory": [{"workflow_id": 9, "status": "completed", "conclusion": "success"}],
            },
            context(),
            "HOLD",
        )
    )
    cases.append(
        (
            "advisory_failure_does_not_block_success",
            profile(),
            {
                **evidence(),
                "advisory": [{"workflow_id": 9, "status": "completed", "conclusion": "failure"}],
            },
            context(),
            "ELIGIBLE",
        )
    )
    partial = evidence(runs=[run(jobs=[job(JOBS[0])])])
    cases.append(("partial_matrix_hold", profile(), partial, context(), "HOLD"))
    # Evidence removal, adding a failure, unrelated checks and reruns.
    cases.append(("evidence_removed_run", profile(), evidence(runs=[]), context(), "HOLD"))
    cases.append(
        (
            "evidence_removed_leg",
            profile(),
            evidence(runs=[run(jobs=[job(JOBS[0])])]),
            context(),
            "HOLD",
        )
    )
    failed = run(jobs=[job(JOBS[0], conclusion="failure"), job(JOBS[1])])
    cases.append(("added_failure", profile(), evidence(runs=[failed]), context(), "BLOCK"))
    unrelated = run(jobs=[job("unrelated-advisory")])
    cases.append(("unrelated_success", profile(), evidence(runs=[unrelated]), context(), "HOLD"))
    old_success = run(run_id=10, run_attempt=1)
    newer_failure = run(
        run_id=10,
        run_attempt=2,
        jobs=[job(JOBS[0], run_attempt=2, conclusion="failure"), job(JOBS[1], run_attempt=2)],
    )
    cases.append(
        (
            "rerun_latest_revision_failure",
            profile(),
            evidence(runs=[old_success, newer_failure]),
            context(),
            "BLOCK",
        )
    )
    newer_pending = run(run_id=10, run_attempt=3, status="in_progress", conclusion=None)
    cases.append(
        (
            "rerun_pending_hold",
            profile(),
            evidence(runs=[old_success, newer_pending]),
            context(),
            "HOLD",
        )
    )
    old_head_context = context()
    old_head_evidence = evidence()
    old_decision = load_module(REAL).evaluate(profile(), old_head_evidence, old_head_context)["decision"]
    if old_decision != "ELIGIBLE":
        raise CheckFailure("revision transition precondition failed")
    cases.append(
        (
            "changed_head_invalidates",
            profile(),
            evidence(head=HEAD),
            {**context(), "head_sha": "e" * 40},
            "HOLD",
        )
    )
    return cases


def run_targeted(module: Any) -> tuple[int, list[str]]:
    checked = 0
    failures: list[str] = []
    for name, profile_value, evidence_value, context_value, expected in targeted_cases():
        actual = module.evaluate(profile_value, evidence_value, context_value)["decision"]
        checked += 1
        if actual != expected:
            failures.append(json.dumps({"case": name, "expected": expected, "actual": actual}))
    return checked, failures


def inventory_monotonicity(module: Any) -> tuple[int, list[str]]:
    checked = 0
    failures: list[str] = []
    outcomes = ["SUCCESS", "MISSING", "FAILURE", "REQUIRED_SKIPPED", "PENDING", "UNKNOWN"]

    def outcome_job(name: str, outcome: str) -> dict[str, Any] | None:
        if outcome == "MISSING":
            return None
        if outcome == "SUCCESS":
            return job(name)
        if outcome == "FAILURE":
            return job(name, conclusion="failure")
        if outcome == "REQUIRED_SKIPPED":
            return job(name, conclusion="skipped")
        if outcome == "PENDING":
            return job(name, status="in_progress", conclusion=None)
        if outcome == "UNKNOWN":
            return job(name, conclusion="surprise")
        raise CheckFailure("unknown monotonicity outcome")

    for first, second in product(outcomes, repeat=2):
        first_job = outcome_job(JOBS[0], first)
        second_job = outcome_job(JOBS[1], second)
        jobs = [item for item in (first_job, second_job) if item is not None]
        full = module.evaluate(profile(), evidence(runs=[run(jobs=jobs)]), context())["decision"]
        removed_second = (
            module.evaluate(profile(), evidence(runs=[run(jobs=[first_job])]), context())["decision"]
            if first_job is not None
            else "HOLD"
        )
        removed_first = (
            module.evaluate(profile(), evidence(runs=[run(jobs=[second_job])]), context())["decision"]
            if second_job is not None
            else "HOLD"
        )
        checked += 1
        if (removed_first == "ELIGIBLE" or removed_second == "ELIGIBLE") and full != "ELIGIBLE":
            failures.append(json.dumps({"case": "remove_evidence", "first": first, "second": second}))
        checked += 1
        if first == "SUCCESS" and second == "SUCCESS":
            if full != "ELIGIBLE":
                failures.append(json.dumps({"case": "positive_control", "first": first, "second": second}))
        elif full == "ELIGIBLE":
            failures.append(json.dumps({"case": "non_success_eligible", "first": first, "second": second}))
    return checked, failures


def mutations(source: str) -> list[tuple[str, str]]:
    """Targeted source mutants; each replacement must occur exactly once."""
    return [
        ("blocking_statuses_ignored",
         "        if status in BLOCKING:\n            return status",
         "        if False and status in BLOCKING:\n            return status"),
        ("holding_statuses_ignored",
         "        if status in HOLDING:\n            return status",
         "        if False and status in HOLDING:\n            return status"),
        ("missing_review_accepted",
         '                "status": "STALE" if stale else "MISSING_REQUIRED_REVIEW",',
         '                "status": "SUCCESS",'),
        ("block_review_ignored",
         '    if any(record["verdict"] == "BLOCK" for record in current):',
         '    if False and any(record["verdict"] == "BLOCK" for record in current):'),
        ("stale_review_accepted",
         '        if record.get("head_sha") != context["head_sha"]:',
         '        if False and record.get("head_sha") != context["head_sha"]:'),
        ("repository_binding_ignored",
         '    if evidence.get("repository") != repo:',
         '    if False and evidence.get("repository") != repo:'),
        ("pr_binding_ignored",
         '    if evidence.get("pr") != context["pr"]:',
         '    if False and evidence.get("pr") != context["pr"]:'),
        ("revision_binding_ignored",
         '    if evidence.get("head_sha") != context["head_sha"]:',
         '    if False and evidence.get("head_sha") != context["head_sha"]:'),
        ("draft_accepted",
         '    if context["draft"]:',
         '    if False and context["draft"]:'),
        ("empty_inventory_accepted",
         '    if not isinstance(requirements, list) or not requirements:\n        return reject("EMPTY_REQUIRED_INVENTORY"',
         '    if False and (not isinstance(requirements, list) or not requirements):\n        return reject("EMPTY_REQUIRED_INVENTORY"'),
        ("missing_job_ignored",
         '        if not found:\n            result["jobs"].append({"name": name, "status": "MISSING"})',
         '        if False and not found:\n            result["jobs"].append({"name": name, "status": "MISSING"})'),
        ("duplicate_job_ignored",
         '        if len(found) != 1:\n            result["jobs"].append({"name": name, "status": "INVALID_EVIDENCE"})',
         '        if False and len(found) != 1:\n            result["jobs"].append({"name": name, "status": "INVALID_EVIDENCE"})'),
        ("job_head_ignored",
         '    if job.get("head_sha") != head_sha:',
         '    if False and job.get("head_sha") != head_sha:'),
        ("skipped_accepted",
         '    "skipped": "REQUIRED_SKIPPED",',
         '    "skipped": "SUCCESS",'),
        ("unknown_conclusion_accepted",
         '    return _CONCLUSIONS.get(conclusion, "UNKNOWN"), None',
         '    return _CONCLUSIONS.get(conclusion, "SUCCESS"), None'),
        ("workflow_hash_ignored",
         '        if workflow.get("file_sha256") != requirement["file_sha256"]:',
         '        if False and workflow.get("file_sha256") != requirement["file_sha256"]:'),
        ("workflow_path_ignored",
         '        if workflow.get("path") != requirement["path"]:',
         '        if False and workflow.get("path") != requirement["path"]:'),
        ("old_attempt_selected",
         '    runs.sort(key=lambda item: item[0])\n    run = runs[-1][1]',
         '    runs.sort(key=lambda item: item[0])\n    run = runs[0][1]'),
        ("pending_run_accepted",
         '    if run.get("status") != "completed":',
         '    if False and run.get("status") != "completed":'),
        ("cancelled_run_ignored",
         '    if run.get("conclusion") in ("cancelled", "timed_out", "startup_failure"):',
         '    if False and run.get("conclusion") in ("cancelled", "timed_out", "startup_failure"):'),
    ]


def load_mutant(source: str, name: str) -> Any:
    with tempfile.TemporaryDirectory(prefix="merge-gate-mutant-") as directory:
        path = Path(directory) / "decision.py"
        path.write_text(source, encoding="utf-8")
        # decision.py resolves its pure findings sibling next to itself when the
        # gate directory is not on sys.path; keep the sibling with the mutant.
        shutil.copy2(REAL.with_name("findings.py"), Path(directory) / "findings.py")
        return load_module(path, name)


def verify(module: Any, *, formal: bool = True) -> dict[str, Any]:
    report: dict[str, Any] = {"formal": formal, "mutants": [], "survivors": []}
    positive_count, positive_failures = run_targeted(module)
    report["targeted_checked"] = positive_count
    report["targeted_failures"] = positive_failures
    if positive_failures:
        raise CheckFailure("targeted controls failed: " + json.dumps(positive_failures[:5]))
    if formal:
        count, failures = exhaustive_raw(module)
        report["raw_states_checked"] = count
        report["raw_failures"] = failures
        if failures:
            raise CheckFailure("raw model mismatch: " + json.dumps(failures[:5]))
        count, failures = inventory_monotonicity(module)
        report["monotonicity_checks"] = count
        report["monotonicity_failures"] = failures
        if failures:
            raise CheckFailure("monotonicity mismatch: " + json.dumps(failures[:5]))
        count, failures = two_requirement_domain(module)
        report["two_requirement_states_checked"] = count
        report["two_requirement_failures"] = failures
        if failures:
            raise CheckFailure("two-requirement mismatch: " + json.dumps(failures[:5]))
    return report


def mutation_suite() -> dict[str, Any]:
    source = REAL.read_text(encoding="utf-8")
    report: dict[str, Any] = {"mutants": [], "survivors": []}
    for name, old, new in mutations(source):
        if source.count(old) != 1:
            raise CheckFailure(f"mutation replacement count is not one: {name}")
        mutated = source.replace(old, new)
        try:
            module = load_mutant(mutated, "mutant_" + re.sub(r"[^a-z0-9_]", "_", name))
        except SyntaxError as error:
            raise CheckFailure(f"mutant is syntactically invalid: {name}") from error
        try:
            verify(module, formal=True)
        except CheckFailure as error:
            report["mutants"].append({"name": name, "result": "KILLED", "reason": str(error)[:300]})
        else:
            report["survivors"].append(name)
            report["mutants"].append({"name": name, "result": "SURVIVED"})
    if report["survivors"]:
        raise CheckFailure("surviving mutants: " + ", ".join(report["survivors"]))
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--mutations", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.candidate:
            module = load_module(args.candidate)
            report = verify(module, formal=True)
            print(json.dumps(report, indent=2))
            return 0
        module = load_module(REAL)
        report = verify(module, formal=True)
        if args.mutations:
            report.update(mutation_suite())
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 0
    except CheckFailure as error:
        print(f"FORMAL CHECK FAILED: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())