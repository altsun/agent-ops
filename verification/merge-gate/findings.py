#!/usr/bin/env python3
"""Pure, fail-closed evaluation of non-blocking review findings tracking.

The input is already-collected GitHub metadata: current-HEAD review
attestations and the GitHub issue/PR objects they reference as follow-ups.
This module performs no I/O, clock access or environment reads so the
eligibility contract can be model-checked with an independent oracle.

Severity is the only source of blocking/non-blocking classification. An
attestation cannot override it, so a blocking finding cannot be made
non-blocking by choosing a follow-up disposition.
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

SUCCESS = "SUCCESS"
MISSING = "MISSING"
FAILURE = "FAILURE"
INVALID_EVIDENCE = "INVALID_EVIDENCE"
HOLDING = {MISSING, "PENDING", "QUEUED", "NEUTRAL", "STALE", "UNKNOWN",
           "MISSING_REQUIRED_REVIEW"}
BLOCKING = {FAILURE, "CANCELLED", "TIMED_OUT", "REQUIRED_SKIPPED", INVALID_EVIDENCE}

DISPOSITIONS = {"follow_up", "fixed", "rejected", "invalid", "duplicate"}
FOLLOW_UP_KINDS = {"issue", "pr"}
SEVERITIES = ("P0", "P1", "P2", "P3")


def _is_text(value: Any) -> bool:
    return type(value) is str and bool(value.strip())


def _is_int(value: Any) -> bool:
    return type(value) is int


def _rank(severity: str) -> int:
    return SEVERITIES.index(severity)


def _strict_json(text: str) -> Any:
    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    def constant(_value: str) -> Any:
        raise ValueError("non-finite JSON number")

    return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)


def _policy_config(policy: Mapping[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    raw = policy.get("findings_policy")
    if not isinstance(raw, Mapping):
        return None, "findings policy configuration is absent"
    if raw.get("schema_version") != 1:
        return None, "findings policy schema_version must be 1"
    blocking = raw.get("blocking_severities")
    severities = raw.get("severities")
    labels = raw.get("required_issue_labels")
    dispositions = raw.get("dispositions")
    begin = raw.get("marker_begin")
    end = raw.get("marker_end")
    max_findings = raw.get("max_findings")
    max_follow_ups = raw.get("max_follow_ups_per_finding")
    max_evidence = raw.get("max_follow_up_evidence")
    trusted = raw.get("trusted_repository")
    if (
        not isinstance(severities, list)
        or not severities
        or any(item not in SEVERITIES for item in severities)
        or len(set(severities)) != len(severities)
        or not isinstance(blocking, list)
        or not blocking
        or any(item not in severities for item in blocking)
        or len(set(blocking)) != len(blocking)
        or len(blocking) == len(severities)
    ):
        return None, "findings policy severity configuration is invalid"
    if (
        not isinstance(dispositions, list)
        or not dispositions
        or any(item not in DISPOSITIONS for item in dispositions)
        or len(set(dispositions)) != len(dispositions)
    ):
        return None, "findings policy dispositions are invalid"
    if (
        not isinstance(labels, list)
        or not labels
        or any(not _is_text(item) or len(item) > 100 for item in labels)
        or len(set(labels)) != len(labels)
    ):
        return None, "findings policy required issue labels are invalid"
    if (
        not _is_text(begin)
        or not _is_text(end)
        or begin == end
        or len(begin) > 200
        or len(end) > 200
    ):
        return None, "findings policy marker is invalid"
    if (
        not _is_int(max_findings)
        or not 1 <= max_findings <= 128
        or not _is_int(max_follow_ups)
        or not 1 <= max_follow_ups <= 16
        or not _is_int(max_evidence)
        or not 1 <= max_evidence <= 256
    ):
        return None, "findings policy bounds are invalid"
    if not _is_text(trusted) or not trusted.startswith("altsun/"):
        return None, "findings policy trusted repository is invalid"
    return {
        "severities": set(severities),
        "blocking": set(blocking),
        "dispositions": set(dispositions),
        "required_issue_labels": set(labels),
        "marker_begin": begin,
        "marker_end": end,
        "max_findings": max_findings,
        "max_follow_ups": max_follow_ups,
        "max_evidence": max_evidence,
        "trusted_repository": trusted,
    }, None


def _marker_payload(body: Any, begin: str, end: str) -> tuple[Mapping[str, Any] | None, str | None]:
    if not isinstance(body, str):
        return None, "follow-up has no readable body"
    if body.count(begin) != 1 or body.count(end) != 1:
        return None, "follow-up marker is absent, duplicated or malformed"
    start = body.index(begin)
    stop = body.index(end)
    if start > stop:
        return None, "follow-up marker ordering is invalid"
    inner = body[start + len(begin):stop].strip()
    try:
        payload = _strict_json(inner)
    except ValueError:
        return None, "follow-up marker is not strict JSON"
    if not isinstance(payload, Mapping) or payload.get("schema_version") != 1:
        return None, "follow-up marker schema is unsupported"
    return payload, None


def _review_records(
    profile: Mapping[str, Any],
    evidence: Mapping[str, Any],
    context: Mapping[str, Any],
) -> tuple[list[Mapping[str, Any]], str | None]:
    required = profile.get("required_review")
    if not isinstance(required, Mapping) or required.get("enabled") is not True:
        return [], "findings policy requires review evidence"
    allowed = required.get("allowed_associations")
    if not isinstance(allowed, list) or not allowed:
        return [], "review policy has invalid allowed associations"
    allow_same = required.get("allow_same_account_reviewer") is True
    records = evidence.get("reviews")
    if not isinstance(records, list):
        return [], "review evidence is not a list"
    current: list[Mapping[str, Any]] = []
    for record in records:
        if not isinstance(record, Mapping):
            return [], "review record is not an object"
        if record.get("repository") != context["repository"] or record.get("pr") != context["pr"]:
            continue
        if record.get("head_sha") != context["head_sha"]:
            continue
        if record.get("schema_version") != 1:
            return [], "review attestation schema is unsupported"
        if record.get("verdict") != "APPROVE":
            continue
        if record.get("author_association") not in allowed:
            return [], "review author association is not trusted"
        if not _is_text(record.get("reviewer")):
            return [], "review has no reviewer identity"
        if record.get("independence") not in ("independent", "separate-run"):
            return [], "review has no supported independence attestation"
        if record.get("reviewer_login") == context.get("author_login") and not allow_same:
            return [], "review is from the PR author account and policy forbids it"
        current.append(record)
    return current, None


def _follow_up_objects(evidence: Mapping[str, Any], config: Mapping[str, Any]) -> tuple[
    dict[tuple[str, int], Mapping[str, Any]], str | None
]:
    raw = evidence.get("follow_ups", [])
    if not isinstance(raw, list) or len(raw) > config["max_evidence"]:
        return {}, "follow-up evidence is missing or exceeds its bound"
    objects: dict[tuple[str, int], Mapping[str, Any]] = {}
    for item in raw:
        if not isinstance(item, Mapping):
            return {}, "follow-up evidence entry is not an object"
        repository = item.get("repository")
        number = item.get("number")
        if not _is_text(repository) or not _is_int(number) or number < 1:
            return {}, "follow-up evidence identity is malformed"
        key = (repository, number)
        if key in objects:
            return {}, "follow-up evidence is duplicated"
        objects[key] = item
    return objects, None


def _evaluate_follow_up(
    reference: Any,
    *,
    finding_id: str,
    severity: str,
    context: Mapping[str, Any],
    config: Mapping[str, Any],
    objects: Mapping[tuple[str, int], Mapping[str, Any]],
    allowed_associations: list[Any],
) -> tuple[str, str | None]:
    if not isinstance(reference, Mapping):
        return INVALID_EVIDENCE, "follow-up reference is not an object"
    repository = reference.get("repository")
    number = reference.get("number")
    kind = reference.get("kind")
    if (
        not _is_text(repository)
        or not _is_int(number)
        or number < 1
        or kind not in FOLLOW_UP_KINDS
    ):
        return INVALID_EVIDENCE, "follow-up reference is malformed"
    if repository not in (context["repository"], config["trusted_repository"]):
        return INVALID_EVIDENCE, "follow-up repository is not allowed"
    item = objects.get((repository, number))
    if item is None:
        return MISSING, f"follow-up {repository}#{number} evidence is absent"
    observed_kind = item.get("kind")
    if observed_kind != kind:
        return INVALID_EVIDENCE, f"follow-up {repository}#{number} kind does not match"
    if item.get("author_association") not in allowed_associations:
        return INVALID_EVIDENCE, f"follow-up {repository}#{number} author is not trusted"
    if kind == "issue":
        state = item.get("state")
        state_ok = state == "open" or (
            state == "closed" and item.get("state_reason") == "completed"
        )
        if not state_ok:
            return INVALID_EVIDENCE, (
                f"follow-up {repository}#{number} issue is not open or completed"
            )
        labels_raw = item.get("labels")
        if not isinstance(labels_raw, list) or any(
            not isinstance(label, str) for label in labels_raw
        ):
            return INVALID_EVIDENCE, f"follow-up {repository}#{number} labels are malformed"
        missing_labels = config["required_issue_labels"] - set(labels_raw)
        if missing_labels:
            return INVALID_EVIDENCE, f"follow-up {repository}#{number} lacks required labels"
    else:
        if not (item.get("state") == "open" or item.get("merged") is True):
            return INVALID_EVIDENCE, f"follow-up {repository}#{number} PR is not open or merged"
    payload, error = _marker_payload(item.get("body"), config["marker_begin"], config["marker_end"])
    if error is not None or payload is None:
        return INVALID_EVIDENCE, f"follow-up {repository}#{number}: {error}"
    if (
        payload.get("source_repository") != context["repository"]
        or payload.get("source_pr") != context["pr"]
    ):
        return INVALID_EVIDENCE, f"follow-up {repository}#{number} is bound to another source"
    covered = payload.get("findings")
    if (
        not isinstance(covered, list)
        or not covered
        or any(not _is_text(item_id) or len(item_id) > 128 for item_id in covered)
        or len(set(covered)) != len(covered)
    ):
        return INVALID_EVIDENCE, f"follow-up {repository}#{number} finding list is malformed"
    if finding_id not in covered:
        return INVALID_EVIDENCE, f"follow-up {repository}#{number} does not cover {finding_id}"
    if kind == "issue":
        severity_value = payload.get("severity")
        if (
            severity_value not in config["severities"]
            or _rank(severity_value) > _rank(severity)
        ):
            return INVALID_EVIDENCE, (
                f"follow-up {repository}#{number} severity is missing or lower"
            )
        for field in ("description", "source_review", "acceptance_criteria"):
            if not _is_text(payload.get(field)):
                return INVALID_EVIDENCE, f"follow-up {repository}#{number} lacks {field}"
    return "COVERED", None


def evaluate_finding(
    finding: Any,
    *,
    all_ids: set[str],
    context: Mapping[str, Any],
    config: Mapping[str, Any],
    objects: Mapping[tuple[str, int], Mapping[str, Any]],
    allowed_associations: list[Any],
) -> dict[str, Any]:
    result: dict[str, Any] = {"status": INVALID_EVIDENCE, "reason": None}
    if not isinstance(finding, Mapping):
        result["reason"] = "finding record is not an object"
        return result
    finding_id = finding.get("id")
    severity = finding.get("severity")
    disposition = finding.get("disposition")
    if not _is_text(finding_id) or len(finding_id) > 128:
        result["reason"] = "finding id is invalid"
        return result
    if not _is_text(finding.get("summary")) or len(str(finding.get("summary"))) > 2000:
        result["reason"] = f"finding {finding_id} summary is invalid"
        return result
    if severity not in config["severities"]:
        result["reason"] = f"finding {finding_id} severity is invalid"
        return result
    if disposition not in config["dispositions"]:
        result["reason"] = f"finding {finding_id} disposition is invalid"
        return result
    blocking = severity in config["blocking"]
    result.update(finding_id=finding_id, severity=severity, blocking=blocking,
                  disposition=disposition)
    rationale = finding.get("rationale")
    if disposition in {"fixed", "rejected", "invalid", "duplicate"} and not _is_text(rationale):
        result["reason"] = f"finding {finding_id} requires a rationale for {disposition}"
        return result
    if disposition == "duplicate":
        duplicate_of = finding.get("duplicate_of")
        if not _is_text(duplicate_of) or duplicate_of == finding_id or duplicate_of not in all_ids:
            result["reason"] = f"finding {finding_id} duplicate target is invalid"
            return result
    if disposition == "follow_up":
        if blocking:
            result["status"] = FAILURE
            result["reason"] = (
                f"blocking finding {finding_id} cannot be resolved by a follow-up; "
                "it must be fixed under mandatory gates"
            )
            return result
        references = finding.get("follow_ups")
        if references is None or (isinstance(references, list) and not references):
            result["status"] = MISSING
            result["reason"] = f"finding {finding_id} has no linked follow-up"
            return result
        if not isinstance(references, list) or len(references) > config["max_follow_ups"]:
            result["reason"] = (
                f"finding {finding_id} follow-up list is malformed or exceeds its bound"
            )
            return result
        outcomes: list[tuple[str, str]] = []
        for reference in references:
            outcome, reason = _evaluate_follow_up(
                reference,
                finding_id=finding_id,
                severity=severity,
                context=context,
                config=config,
                objects=objects,
                allowed_associations=allowed_associations,
            )
            outcomes.append((outcome, reason or "follow-up is not eligible"))
        covered = [reason for outcome, reason in outcomes if outcome == "COVERED"]
        if covered:
            result["status"] = SUCCESS
            result["follow_ups"] = outcomes
            return result
        invalid = [reason for outcome, reason in outcomes if outcome == INVALID_EVIDENCE]
        if invalid:
            result["status"] = INVALID_EVIDENCE
            result["reason"] = "; ".join(sorted(set(invalid)))
        else:
            result["status"] = MISSING
            result["reason"] = "; ".join(sorted({reason for _, reason in outcomes}))
        result["follow_ups"] = outcomes
        return result
    # fixed, rejected, invalid and duplicate with a valid rationale are closed.
    result["status"] = SUCCESS
    return result


def evaluate_findings(
    profile: Mapping[str, Any],
    evidence: Mapping[str, Any],
    context: Mapping[str, Any],
    policy: Mapping[str, Any],
) -> dict[str, Any] | None:
    """Return the findings requirement, or None when the profile opts out."""
    required = profile.get("required_review")
    if not isinstance(required, Mapping):
        return None
    findings_policy = required.get("findings_policy")
    if not isinstance(findings_policy, Mapping) or findings_policy.get("enabled") is not True:
        return None
    requirement: dict[str, Any] = {
        "id": "non-blocking-findings",
        "kind": "findings",
        "status": INVALID_EVIDENCE,
        "reason": None,
        "findings": [],
    }
    config, error = _policy_config(policy)
    if error is not None or config is None:
        requirement["reason"] = error or "findings policy configuration is invalid"
        return requirement
    allowed = required.get("allowed_associations")
    if not isinstance(allowed, list) or not allowed or any(
        type(item) is not str or not item for item in allowed
    ):
        requirement["reason"] = "review policy has invalid allowed associations"
        return requirement
    records, error = _review_records(profile, evidence, context)
    if error is not None:
        requirement["reason"] = error
        return requirement
    objects, error = _follow_up_objects(evidence, config)
    if error is not None:
        requirement["reason"] = error
        return requirement
    if not records:
        requirement["status"] = MISSING
        requirement["reason"] = "no current-HEAD APPROVE attestation declares findings"
        return requirement
    findings: list[Any] = []
    for record in records:
        declared = record.get("findings")
        if declared is None:
            requirement["status"] = MISSING
            requirement["reason"] = "approved attestation lacks the required findings declaration"
            return requirement
        if not isinstance(declared, list):
            requirement["reason"] = "approved attestation findings is not a list"
            return requirement
        findings.extend(declared)
    if len(findings) > config["max_findings"]:
        requirement["reason"] = "findings exceed the policy bound"
        return requirement
    ids: list[str] = []
    for finding in findings:
        if isinstance(finding, Mapping) and _is_text(finding.get("id")):
            ids.append(finding["id"])
        else:
            requirement["reason"] = "a finding has no valid identifier"
            return requirement
    if len(set(ids)) != len(ids):
        requirement["reason"] = "finding identifiers are duplicated across attestations"
        return requirement
    all_ids = set(ids)
    statuses: list[str] = []
    for finding in findings:
        outcome = evaluate_finding(
            finding,
            all_ids=all_ids,
            context=context,
            config=config,
            objects=objects,
            allowed_associations=allowed,
        )
        if outcome.get("finding_id"):
            outcome["finding_id"] = str(outcome["finding_id"])
        requirement["findings"].append(outcome)
        statuses.append(outcome["status"])
    if INVALID_EVIDENCE in statuses:
        status = INVALID_EVIDENCE
    elif FAILURE in statuses:
        status = FAILURE
    elif MISSING in statuses:
        status = MISSING
    else:
        status = SUCCESS
    requirement["status"] = status
    if status != SUCCESS:
        reasons = [item.get("reason") for item in requirement["findings"] if item.get("reason")]
        requirement["reason"] = "; ".join(sorted(set(reasons))) or "findings tracking is incomplete"
    return requirement