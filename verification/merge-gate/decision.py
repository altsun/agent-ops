#!/usr/bin/env python3
"""Pure, fail-closed merge-gate decision function.

The input is already-collected GitHub metadata.  This module performs no I/O,
clock access, cryptography or environment reads so the decision contract can be
model-checked independently of the network collector.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

try:  # normal module path (run.py/tests insert the gate directory)
    from findings import evaluate_findings
except ModuleNotFoundError:  # importlib file loaders (for example formal/check.py)
    import importlib.util

    from pathlib import Path

    _findings_spec = importlib.util.spec_from_file_location(
        "_agent_ops_merge_gate_findings", Path(__file__).with_name("findings.py")
    )
    if _findings_spec is None or _findings_spec.loader is None:
        raise
    _findings_module = importlib.util.module_from_spec(_findings_spec)
    _findings_spec.loader.exec_module(_findings_module)
    evaluate_findings = _findings_module.evaluate_findings

ALLOW = "ELIGIBLE"
HOLD = "HOLD"
BLOCK = "BLOCK"

DECISION_CONTRACT = {
    "SUCCESS": "ELIGIBLE",
    "FAILURE": "BLOCK",
    "CANCELLED": "BLOCK",
    "TIMED_OUT": "BLOCK",
    "REQUIRED_SKIPPED": "BLOCK",
    "MISSING": "HOLD",
    "PENDING": "HOLD",
    "QUEUED": "HOLD",
    "NEUTRAL": "HOLD",
    "STALE": "HOLD",
    "UNKNOWN": "HOLD",
    "INVALID_EVIDENCE": "BLOCK",
    "MISSING_REQUIRED_REVIEW": "HOLD",
    "JUSTIFIED_NOT_APPLICABLE": "ELIGIBLE",
}
BLOCKING = {name for name, result in DECISION_CONTRACT.items() if result == BLOCK}
HOLDING = {name for name, result in DECISION_CONTRACT.items() if result == HOLD}
ELIGIBLE = {name for name, result in DECISION_CONTRACT.items() if result == "ELIGIBLE"}

_CONCLUSIONS = {
    "success": "SUCCESS",
    "failure": "FAILURE",
    "cancelled": "CANCELLED",
    "timed_out": "TIMED_OUT",
    "skipped": "REQUIRED_SKIPPED",
    "neutral": "NEUTRAL",
    "stale": "STALE",
    "startup_failure": "FAILURE",
    "action_required": "FAILURE",
}
_RUN_STATES = {
    "queued": "QUEUED",
    "waiting": "QUEUED",
    "requested": "QUEUED",
    "pending": "QUEUED",
    "in_progress": "PENDING",
}


def _is_int(value: Any) -> bool:
    return type(value) is int


def _is_sha(value: Any) -> bool:
    return (
        type(value) is str
        and len(value) == 40
        and all(ch in "0123456789abcdef" for ch in value)
    )


def _is_hash(value: Any) -> bool:
    return (
        type(value) is str
        and len(value) == 64
        and all(ch in "0123456789abcdef" for ch in value)
    )


def _is_text(value: Any) -> bool:
    return type(value) is str and bool(value.strip())


def aggregate(statuses: list[str]) -> str:
    """Return the decision for a non-empty list of requirement statuses."""
    status = aggregate_status(statuses)
    return DECISION_CONTRACT[status]


def aggregate_status(statuses: list[str]) -> str:
    """Aggregate contract statuses without losing the blocking/hold reason."""
    if not statuses:
        return "INVALID_EVIDENCE"
    for status in statuses:
        if status in BLOCKING:
            return status
    for status in statuses:
        if status in HOLDING:
            return status
    if all(status == "JUSTIFIED_NOT_APPLICABLE" for status in statuses):
        return "JUSTIFIED_NOT_APPLICABLE"
    if all(status in ELIGIBLE for status in statuses):
        return "SUCCESS"
    return "INVALID_EVIDENCE"


def apply_local_profile(
    profile: Mapping[str, Any], local: Mapping[str, Any]
) -> Mapping[str, Any]:
    """Validate a consumer-owned additive inventory and merge it into the profile.

    The consumer inventory may add jobs to an existing canonical workflow but
    cannot remove a canonical job or introduce a workflow that the trusted
    profile does not already require.
    """
    if profile.get("schema_version") != 1 or local.get("schema_version") != 1:
        raise ValueError("profile schema_version must be 1")
    if local.get("repository") != profile.get("repository"):
        raise ValueError("local profile repository does not match the canonical profile")
    local_jobs = local.get("required_jobs")
    commands = local.get("test_commands")
    if (
        not isinstance(local_jobs, list)
        or not local_jobs
        or len(local_jobs) > 128
        or not isinstance(commands, list)
        or not commands
        or any(not _is_text(command) for command in commands)
        or len(set(commands)) != len(commands)
    ):
        raise ValueError("local profile has an invalid required-job or command inventory")
    requirements = profile.get("required_workflows")
    if not isinstance(requirements, list) or not requirements:
        raise ValueError("canonical profile has an empty workflow inventory")
    by_path: dict[str, dict[str, Any]] = {}
    for requirement in requirements:
        if not isinstance(requirement, Mapping):
            raise ValueError("canonical workflow requirement is not an object")
        path = requirement.get("path")
        jobs = requirement.get("required_jobs")
        if (
            not _is_text(path)
            or not isinstance(jobs, list)
            or not jobs
            or any(not _is_text(job) for job in jobs)
        ):
            raise ValueError("canonical workflow requirement is malformed")
        by_path[path] = {"required_jobs": list(jobs)}
    additions: dict[str, list[str]] = {path: [] for path in by_path}
    seen: set[tuple[str, str]] = set()
    for entry in local_jobs:
        if not isinstance(entry, Mapping):
            raise ValueError("local required job is not an object")
        path = entry.get("workflow_path")
        name = entry.get("name")
        if not _is_text(path) or not _is_text(name):
            raise ValueError("local required job has no workflow_path or name")
        if path not in by_path:
            raise ValueError("local required job names a workflow absent from the trusted profile")
        key = (path, name)
        if key in seen:
            raise ValueError("local required job is duplicated")
        seen.add(key)
        additions[path].append(name)
    for path, canonical in by_path.items():
        if not set(canonical["required_jobs"]).issubset(set(additions[path])):
            raise ValueError("local profile removes a canonical required job")
    merged = dict(profile)
    merged_requirements = []
    for requirement in requirements:
        item = dict(requirement)
        item["required_jobs"] = list(requirement["required_jobs"]) + [
            name
            for name in additions[item["path"]]
            if name not in requirement["required_jobs"]
        ]
        merged_requirements.append(item)
    merged["required_workflows"] = merged_requirements
    return merged


def _job_status(job: Mapping[str, Any], run: Mapping[str, Any], run_id: int,
                run_attempt: int, head_sha: str) -> tuple[str, str | None]:
    if job.get("run_id") is not None and job.get("run_id") != run_id:
        return "INVALID_EVIDENCE", "job run_id does not match its workflow run"
    if job.get("run_attempt") is not None and job.get("run_attempt") != run_attempt:
        return "INVALID_EVIDENCE", "job run_attempt does not match its workflow run"
    if job.get("head_sha") != head_sha:
        return "INVALID_EVIDENCE", "job head_sha does not match the reviewed revision"
    if job.get("status") != "completed":
        return _RUN_STATES.get(job.get("status"), "UNKNOWN"), None
    conclusion = job.get("conclusion")
    if not _is_text(conclusion):
        return "UNKNOWN", None
    return _CONCLUSIONS.get(conclusion, "UNKNOWN"), None


def _workflow_requirement(
    requirement: Mapping[str, Any],
    evidence: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any]:
    requirement_id = requirement.get("id")
    result: dict[str, Any] = {
        "id": requirement_id,
        "kind": "workflow",
        "workflow": {
            "id": requirement.get("workflow_id"),
            "path": requirement.get("path"),
            "file_sha256": requirement.get("file_sha256"),
        },
        "jobs": [],
    }
    required_jobs = requirement.get("required_jobs")
    if (
        not _is_int(requirement.get("workflow_id"))
        or not _is_text(requirement.get("path"))
        or not _is_hash(requirement.get("file_sha256"))
        or not isinstance(required_jobs, list)
        or not required_jobs
        or any(not _is_text(name) for name in required_jobs)
        or len(set(required_jobs)) != len(required_jobs)
    ):
        result.update(status="INVALID_EVIDENCE", reason="invalid required workflow shape")
        return result
    justification = requirement.get("justified_not_applicable")
    if justification is not None:
        if not _is_text(justification):
            result.update(status="INVALID_EVIDENCE", reason="empty not-applicable justification")
            return result
        result.update(status="JUSTIFIED_NOT_APPLICABLE", justification=justification)
        return result

    target = context["head_sha"]
    expected_event = context.get("evidence_event", "pull_request")
    matching: list[Mapping[str, Any]] = []
    for workflow in evidence.get("workflows", []):
        if not isinstance(workflow, Mapping):
            continue
        if workflow.get("workflow_id") != requirement["workflow_id"]:
            continue
        if workflow.get("path") != requirement["path"]:
            result.update(status="INVALID_EVIDENCE",
                          reason="workflow path does not match the required workflow")
            return result
        if workflow.get("file_sha256") != requirement["file_sha256"]:
            result.update(status="INVALID_EVIDENCE",
                          reason="workflow file content does not match the reviewed digest")
            return result
        matching.append(workflow)
    if len(matching) != 1:
        result.update(
            status="INVALID_EVIDENCE" if len(matching) > 1 else "MISSING",
            reason="required workflow evidence is ambiguous" if len(matching) > 1
            else "required workflow has no evidence",
        )
        return result

    runs: list[tuple[tuple[Any, ...], Mapping[str, Any]]] = []
    for run in matching[0].get("runs", []):
        if not isinstance(run, Mapping):
            continue
        if (
            run.get("head_sha") != target
            or run.get("event") != expected_event
            or run.get("repository") != context["repository"]
            or run.get("pull_request_number") != context["pr"]
        ):
            continue
        created = run.get("created_at")
        attempt = run.get("run_attempt")
        run_id = run.get("id")
        run_number = run.get("run_number")
        if not (
            _is_text(created)
            and _is_int(attempt)
            and attempt >= 1
            and _is_int(run_id)
            and _is_int(run_number)
        ):
            result.update(status="INVALID_EVIDENCE",
                          reason="workflow run has an invalid identity")
            return result
        runs.append(((created, attempt, run_id, run_number), run))
    if not runs:
        result.update(status="MISSING", reason="no workflow run matches repository, PR, event and revision")
        return result
    runs.sort(key=lambda item: item[0])
    run = runs[-1][1]
    run_id = int(run["id"])
    run_attempt = int(run["run_attempt"])
    result["run"] = {
        "id": run_id,
        "run_attempt": run_attempt,
        "head_sha": run.get("head_sha"),
        "event": run.get("event"),
        "status": run.get("status"),
        "conclusion": run.get("conclusion"),
        "created_at": run.get("created_at"),
    }
    if run.get("status") != "completed":
        result.update(status=_RUN_STATES.get(run.get("status"), "UNKNOWN"),
                      reason="latest required workflow run is not complete")
        return result
    if run.get("conclusion") in ("cancelled", "timed_out", "startup_failure"):
        result.update(status=_CONCLUSIONS.get(run.get("conclusion"), "UNKNOWN"),
                      reason="latest required workflow run did not complete normally")
        return result
    jobs = run.get("jobs")
    if not isinstance(jobs, list):
        result.update(status="INVALID_EVIDENCE", reason="workflow run has no job list")
        return result
    by_name: dict[str, list[Mapping[str, Any]]] = {}
    for job in jobs:
        if isinstance(job, Mapping) and _is_text(job.get("name")):
            by_name.setdefault(job["name"], []).append(job)
    statuses: list[str] = []
    reasons: list[str] = []
    for name in required_jobs:
        found = by_name.get(name, [])
        if not found:
            result["jobs"].append({"name": name, "status": "MISSING"})
            statuses.append("MISSING")
            reasons.append(f"required job {name!r} is missing")
            continue
        if len(found) != 1:
            result["jobs"].append({"name": name, "status": "INVALID_EVIDENCE"})
            statuses.append("INVALID_EVIDENCE")
            reasons.append(f"required job {name!r} is ambiguous")
            continue
        job = found[0]
        job_status, reason = _job_status(job, run, run_id, run_attempt, target)
        result["jobs"].append(
            {
                "name": name,
                "id": job.get("id"),
                "status": job_status,
                "conclusion": job.get("conclusion"),
                "url": job.get("html_url"),
            }
        )
        statuses.append(job_status)
        if reason:
            reasons.append(reason)
    aggregated = aggregate_status(statuses)
    result["status"] = aggregated
    if reasons:
        result["reason"] = "; ".join(reasons)
    return result


def _review_requirement(
    profile: Mapping[str, Any],
    evidence: Mapping[str, Any],
    context: Mapping[str, Any],
) -> dict[str, Any] | None:
    required = profile.get("required_review")
    if not isinstance(required, Mapping) or required.get("enabled") is not True:
        return None
    allowed = required.get("allowed_associations")
    if (
        not isinstance(allowed, list)
        or not allowed
        or any(type(item) is not str or not item for item in allowed)
    ):
        return {"id": "independent-review", "kind": "review", "status": "INVALID_EVIDENCE",
                "reason": "review policy has invalid allowed associations"}
    allow_same = required.get("allow_same_account_reviewer") is True
    records = evidence.get("reviews")
    if not isinstance(records, list):
        return {"id": "independent-review", "kind": "review",
                "status": "INVALID_EVIDENCE", "reason": "review evidence is not a list"}
    current: list[Mapping[str, Any]] = []
    stale = False
    invalid: list[str] = []
    for record in records:
        if not isinstance(record, Mapping):
            invalid.append("review record is not an object")
            continue
        if (
            record.get("repository") != context["repository"]
            or record.get("pr") != context["pr"]
        ):
            invalid.append("review evidence belongs to another repository or PR")
            continue
        if record.get("head_sha") != context["head_sha"]:
            stale = True
            continue
        if record.get("schema_version") != 1:
            invalid.append("review attestation schema is unsupported")
            continue
        if record.get("verdict") not in ("APPROVE", "BLOCK"):
            invalid.append("review verdict is not APPROVE or BLOCK")
            continue
        if record.get("author_association") not in allowed:
            invalid.append("review author association is not trusted")
            continue
        if not _is_text(record.get("reviewer")):
            invalid.append("review has no reviewer identity")
            continue
        if record.get("independence") not in ("independent", "separate-run"):
            invalid.append("review has no supported independence attestation")
            continue
        if record.get("reviewer_login") == context.get("author_login") and not allow_same:
            invalid.append("review is from the PR author account and policy forbids it")
            continue
        current.append(record)
    if invalid:
        return {"id": "independent-review", "kind": "review",
                "status": "INVALID_EVIDENCE", "reason": "; ".join(sorted(set(invalid)))}
    if not current:
        return {"id": "independent-review", "kind": "review",
                "status": "STALE" if stale else "MISSING_REQUIRED_REVIEW",
                "reason": "no review for the current HEAD" if stale
                else "required independent review evidence is absent"}
    if any(record["verdict"] == "BLOCK" for record in current):
        return {"id": "independent-review", "kind": "review", "status": "FAILURE",
                "reason": "a current-HEAD review verdict is BLOCK"}
    approved = [record for record in current if record["verdict"] == "APPROVE"]
    return {
        "id": "independent-review",
        "kind": "review",
        "status": "SUCCESS" if approved else "MISSING_REQUIRED_REVIEW",
        "reason": None if approved else "no current-HEAD APPROVE verdict",
        "records": [
            {
                "comment_id": record.get("comment_id"),
                "reviewer": record.get("reviewer"),
                "reviewer_login": record.get("reviewer_login"),
                "head_sha": record.get("head_sha"),
                "verdict": record.get("verdict"),
                "independence": record.get("independence"),
            }
            for record in approved
        ],
    }


def evaluate(
    profile: Mapping[str, Any],
    evidence: Mapping[str, Any],
    context: Mapping[str, Any],
    policy: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Evaluate one pull-request revision and return a machine-readable decision."""
    policy = policy or {}
    report: dict[str, Any] = {
        "schema_version": 1,
        "repository": context.get("repository"),
        "pr": context.get("pr"),
        "head_sha": context.get("head_sha"),
        "base_sha": context.get("base_sha"),
        "event": context.get("event"),
        "draft": context.get("draft"),
        "decision": BLOCK,
        "reasons": [],
        "requirements": [],
        "advisory": evidence.get("advisory", []),
        "limitations": [
            "A model-checked decision over GitHub-supplied metadata is not a proof that the GitHub service or runner executed correctly.",
            "Check-run provenance is bounded by the GitHub App integration; a workflow with write access can create a same-app check name.",
            "Review independence is a governance attestation; the gate binds repository, PR, HEAD, reviewer and verdict, not reviewer intent.",
            "Findings tracking relies on the current-HEAD reviewer attestation and the referenced GitHub issue/PR metadata; it does not prove the follow-up work will be completed.",
        ],
    }

    def reject(code: str, message: str, status: str = "INVALID_EVIDENCE") -> dict[str, Any]:
        report["decision"] = HOLD if status in HOLDING else BLOCK
        report["reasons"].append({"code": code, "message": message})
        report["requirements"].append(
            {"id": "gate-context", "kind": "context", "status": status, "reason": message}
        )
        return report

    repo = context.get("repository")
    if (
        not _is_text(repo)
        or not _is_int(context.get("pr"))
        or not _is_sha(context.get("head_sha"))
        or not _is_sha(context.get("base_sha"))
        or not _is_text(context.get("event"))
        or type(context.get("draft")) is not bool
    ):
        return reject("INVALID_CONTEXT", "repository, PR, SHA, event or draft flag is invalid")
    if evidence.get("repository") != repo:
        return reject("REPOSITORY_BINDING", "evidence repository does not match the evaluated repository")
    if evidence.get("pr") != context["pr"]:
        return reject("PR_BINDING", "evidence PR does not match the evaluated PR")
    if evidence.get("head_sha") != context["head_sha"]:
        return reject(
            "REVISION_BINDING",
            "evidence revision does not match the current HEAD",
            "STALE",
        )
    if profile.get("repository") != repo:
        return reject("PROFILE_BINDING", "profile repository does not match the evaluated repository")
    if profile.get("schema_version") != 1:
        return reject("PROFILE_SCHEMA", "profile schema_version must be 1")
    if context["event"] != "pull_request":
        return reject("UNSUPPORTED_EVENT", "only pull_request evidence is enabled for this rollout", "UNKNOWN")
    if context["draft"]:
        report["decision"] = HOLD
        report["requirements"].append(
            {"id": "ready-for-review", "kind": "context", "status": "MISSING",
             "reason": "pull request is still a draft"}
        )
        report["reasons"].append({"code": "DRAFT_PULL_REQUEST", "message": "draft pull requests are not eligible"})
        return report

    requirements = profile.get("required_workflows")
    if not isinstance(requirements, list) or not requirements:
        return reject("EMPTY_REQUIRED_INVENTORY", "the mandatory workflow inventory is empty")
    max_workflows = policy.get("max_required_workflows", 64)
    max_jobs = policy.get("max_required_jobs", 64)
    if (
        not _is_int(max_workflows)
        or not 1 <= max_workflows <= 64
        or not _is_int(max_jobs)
        or not 1 <= max_jobs <= 64
    ):
        return reject("INVALID_POLICY", "policy workflow/job bounds are invalid")
    if len(requirements) > max_workflows:
        return reject("REQUIRED_INVENTORY_BOUND", "the mandatory workflow inventory exceeds 64 entries")
    for requirement in requirements:
        if not isinstance(requirement, Mapping):
            return reject("INVALID_POLICY", "a required workflow is not an object")
        jobs = requirement.get("required_jobs")
        if not isinstance(jobs, list) or len(jobs) > max_jobs:
            return reject("REQUIRED_JOB_BOUND", "a required workflow exceeds the policy job bound")
    review_policy = profile.get("required_review")
    if isinstance(review_policy, Mapping) and review_policy.get("enabled") is True:
        policy_allowed = (policy.get("review_attestation") or {}).get("allowed_associations")
        if isinstance(policy_allowed, list) and not set(
            review_policy.get("allowed_associations", [])
        ).issubset(set(policy_allowed)):
            return reject("REVIEW_POLICY_BOUND", "profile review associations exceed policy")
    ids: list[Any] = []
    for requirement in requirements:
        if not isinstance(requirement, Mapping):
            return reject("INVALID_POLICY", "a required workflow is not an object")
        ids.append(requirement.get("id"))
        outcome = _workflow_requirement(requirement, evidence, context)
        report["requirements"].append(outcome)
        if outcome["status"] in BLOCKING or outcome["status"] in HOLDING:
            report["reasons"].append(
                {
                    "code": "REQUIRED_WORKFLOW_" + outcome["status"],
                    "requirement_id": outcome.get("id"),
                    "message": outcome.get("reason", "mandatory workflow is not eligible"),
                }
            )
    if any(not _is_text(item) for item in ids) or len(set(ids)) != len(ids):
        return reject("AMBIGUOUS_POLICY", "required workflow ids are missing or duplicated")

    review = _review_requirement(profile, evidence, context)
    if review is not None:
        report["requirements"].append(review)
        if review["status"] in BLOCKING or review["status"] in HOLDING:
            report["reasons"].append(
                {
                    "code": "REVIEW_" + review["status"],
                    "requirement_id": "independent-review",
                    "message": review.get("reason", "independent review is not eligible"),
                }
            )

    findings = evaluate_findings(profile, evidence, context, policy)
    if findings is not None:
        report["requirements"].append(findings)
        if findings["status"] in BLOCKING or findings["status"] in HOLDING:
            report["reasons"].append(
                {
                    "code": "FINDINGS_" + findings["status"],
                    "requirement_id": "non-blocking-findings",
                    "message": findings.get("reason", "findings tracking is not eligible"),
                }
            )

    statuses = [item["status"] for item in report["requirements"]]
    report["decision"] = aggregate(statuses)
    if report["decision"] == BLOCK and not report["reasons"]:
        report["reasons"].append(
            {"code": "UNCLASSIFIED_BLOCK", "message": "a mandatory requirement is blocking"}
        )
    if report["decision"] == HOLD and not report["reasons"]:
        report["reasons"].append(
            {"code": "UNCLASSIFIED_HOLD", "message": "a mandatory requirement is not yet verified"}
        )
    return report