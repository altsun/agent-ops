#!/usr/bin/env python3
"""Independent oracle for the non-blocking findings eligibility contract.

The oracle is derived from the policy statement, not from decision.py or
findings.py. It consumes the abstract state used to generate synthetic GitHub
evidence: each finding has a severity, a resolution and, for follow-ups, a
coverage category. It never parses the generated marker, labels or GitHub
objects; the candidate implementation must do that and reach the same status.

Shared assumptions with the test generator (intentional):
- severity P0-P2 is blocking under the default policy; a policy may explicitly
  list a different blocking subset of its declared severities;
- a follow-up covers a finding only when the generated issue/PR is a valid,
  trusted, readable, source-bound and finding-bound object; the coverage
  categories enumerate exactly which validity condition is violated;
- one shared follow-up can cover several related findings.
"""
from __future__ import annotations

VALID_COVERAGE = {"issue", "pr", "pr_merged", "shared_issue"}
ABSENT_COVERAGE = {"none", "evidence_absent"}
INVALID_COVERAGE = {
    "unrelated", "wrong_source", "missing_label", "missing_acceptance",
    "issue_closed", "pr_closed", "marker_absent", "untrusted_author",
    "lower_severity", "shared_partial",
}
CLOSED_RESOLUTIONS = {"fixed", "rejected", "invalid"}


def status_for(finding: dict, blocking: set[str]) -> str:
    """Return the contract status for one finding from its abstract state."""
    severity = finding["severity"]
    resolution = finding["resolution"]
    if resolution == "follow_up":
        if severity in blocking:
            return "FAILURE"  # a follow-up can never substitute for a blocking fix
        coverage = finding.get("coverage", "none")
        if coverage in VALID_COVERAGE:
            return "SUCCESS"
        if coverage in ABSENT_COVERAGE:
            return "MISSING"
        if coverage in INVALID_COVERAGE:
            return "INVALID_EVIDENCE"
        raise ValueError(f"unknown coverage category {coverage!r}")
    if resolution in CLOSED_RESOLUTIONS:
        return "SUCCESS" if finding.get("rationale") is True else "INVALID_EVIDENCE"
    if resolution == "duplicate":
        closed = finding.get("rationale") is True and finding.get("target_exists") is True
        return "SUCCESS" if closed else "INVALID_EVIDENCE"
    raise ValueError(f"unknown resolution {resolution!r}")


def aggregate_statuses(statuses: list[str]) -> str:
    """Fail-closed aggregation: INVALID > FAILURE > MISSING > SUCCESS."""
    for status in ("INVALID_EVIDENCE", "FAILURE", "MISSING"):
        if status in statuses:
            return status
    return "SUCCESS"


def expected(findings: list[dict], blocking: set[str], gates_ok: bool = True) -> tuple[str, str]:
    """Return (findings requirement status, merge decision)."""
    status = aggregate_statuses([status_for(finding, blocking) for finding in findings])
    if gates_ok and status == "SUCCESS":
        decision = "ELIGIBLE"
    elif status in ("FAILURE", "INVALID_EVIDENCE"):
        decision = "BLOCK"
    else:
        decision = "HOLD"
    return status, decision