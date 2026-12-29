"""Preview repository-size policy decisions locally; never enforce a gate."""

import json
import subprocess
import sys
from pathlib import Path

REPORTER = Path(__file__).resolve().with_name("report-repository-size.py")
LEVELS = {"WITHIN_THRESHOLD": 0, "WARNING": 1, "PROPOSED_HOLD": 2, "UNVERIFIED": -1}
EXCEPTIONS = {"NONE", "EXPIRED", "CEILING_EXCEEDED", "DECLARED_APPLICABLE"}
METRICS = {
    "repository_size": "kb",
    "new_blob": "bytes",
    "pr_new_blobs": "bytes",
    "growth_7d": "kb",
    "growth_30d": "kb",
}


class InvalidReceipt(ValueError):
    """The local reporter did not produce the expected P0 contract."""


def require(ok):
    if not ok:
        raise InvalidReceipt("invalid_local_report")


def envelope():
    return {
        "schema_version": 1,
        "mode": "P2_PREVIEW_ONLY",
        "gate_status": "UNVERIFIED",
        "blocking_authority": False,
        "merge_authority": False,
        "exception_authority_verified": False,
        "live_inventory_verified": False,
        "growth_verified": False,
        "manual_review_required": True,
    }


def unavailable(reason):
    return envelope() | {
        "local_blob_preview": "UNVERIFIED",
        "threshold_signal": "UNVERIFIED",
        "metrics": {},
        "reason": reason,
    }


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result)
        result[key] = value
    return result


def number(value):
    return type(value) is int and 0 <= value <= 2**53 - 1


def projection(report, exit_code):
    # P0 is invoked directly below; this is not a caller-supplied report endpoint.
    require(
        isinstance(report, dict)
        and report.get("mode") == "WARNING_ONLY"
        and report.get("blocking_authority") is False
    )
    status = report.get("status")
    if status == "UNVERIFIED":
        require(exit_code == 2)
        return unavailable("P0_UNVERIFIED")
    require(type(report.get("schema_version")) is int and report["schema_version"] == 1)
    if status == "ARCHIVED_NOT_EVALUATED":
        require(
            exit_code == 0 and report.get("archive_state") == "true" and report.get("metrics") == {}
        )
        return envelope() | {
            "gate_status": "ARCHIVED_NOT_EVALUATED",
            "local_blob_preview": "ARCHIVED_NOT_EVALUATED",
            "threshold_signal": "NOT_EVALUATED",
            "manual_review_required": False,
            "metrics": {},
            "reason": "CALLER_DECLARED_ARCHIVED",
        }
    require(
        (exit_code, status, report.get("archive_state"))
        in {
            (0, "LOCAL_BLOBS_REPORTED", "false"),
            (2, "UNVERIFIED_SCOPE", "unknown"),
        }
    )
    raw = report.get("metrics")
    require(isinstance(raw, dict) and set(raw) == set(METRICS))
    projected = {}
    override = report.get("override")
    require(override in {"DEFAULT", "DECLARED_ACTIVE", "EXPIRED_DEFAULT_USED"})
    limits = report.get("limits")
    expected_limits = {
        f"{prefix}_{kind}_{unit}"
        for prefix, unit in (("repository", "kb"), ("blob", "bytes"), ("pr", "bytes"))
        for kind in ("warning", "proposed_hold")
    } | {"growth_7d_review_kb", "growth_30d_review_kb"}
    require(
        isinstance(limits, dict)
        and set(limits) == expected_limits
        and all(number(value) and value > 0 for value in limits.values())
    )
    for name, unit in METRICS.items():
        row = raw[name]
        require(isinstance(row, dict) and row.get("unit") == unit)
        severity = row.get("status")
        require(isinstance(severity, str) and severity in LEVELS)
        value = row.get("value")
        require(
            set(row)
            == (
                {"value", "unit", "status", "reason"}
                if name.startswith("growth_")
                else {"value", "unit", "status", "exception"}
            )
        )
        exception = row.get("exception", "NONE")
        require(isinstance(exception, str) and exception in EXCEPTIONS)
        require(
            (value is None and severity == "UNVERIFIED" and exception == "NONE")
            or (number(value) and severity != "UNVERIFIED")
        )
        # P0 has no comparable history; reject future contract drift rather than
        # silently taking authority from a newly populated growth field.
        if name.startswith("growth_"):
            require(value is None and severity == "UNVERIFIED")
        if name == "repository_size":
            require(
                report.get("reported_repository_size_source")
                == (None if value is None else "CALLER_DECLARED_GITHUB_KB")
            )
        if name in {"new_blob", "pr_new_blobs"}:
            require(value is not None)
        projected[name] = {
            "value": value,
            "unit": unit,
            "status": severity,
            "exception": exception,
            "evidence": (
                "NOT_OBSERVED"
                if value is None
                else "CALLER_DECLARED_GITHUB_KB"
                if name == "repository_size"
                else "LOCAL_GIT_OBJECT_REPORT"
            ),
        }

    def signal(names):
        rank = max(LEVELS[projected[name]["status"]] for name in names)
        return {2: "PROPOSED_HOLD", 1: "MANUAL_REVIEW", 0: "NO_THRESHOLD_SIGNAL", -1: "UNVERIFIED"}[
            rank
        ]

    local = "UNVERIFIED" if status == "UNVERIFIED_SCOPE" else signal(("new_blob", "pr_new_blobs"))
    return envelope() | {
        "local_blob_preview": local,
        # Raw declared exceptions never reduce the underlying signal.
        "threshold_signal": signal(METRICS),
        "metrics": projected,
        "override": override,
        "limits": limits,
        "reason": "INCOMPLETE_LIVE_EVIDENCE",
    }


def main():
    # P0 owns argument definitions. Unknown/malformed wrapper input cannot
    # leak caller arguments through argparse diagnostics.
    forwarded = sys.argv[1:]
    if forwarded == ["--help"]:
        print(__doc__ + "\nUsage: preview-repository-size-budget.py -- <P0 reporter arguments>")
        return 0
    if len(forwarded) < 2 or forwarded[0] != "--":
        print(json.dumps(unavailable("INVALID_PREVIEW_ARGUMENTS"), sort_keys=True))
        return 2
    command = [sys.executable, "-I", "-B"]
    if sys.flags.optimize:
        command.append("-O")
    try:
        result = subprocess.run(
            [*command, str(REPORTER), *forwarded[1:]],
            capture_output=True,
            timeout=900,
            check=False,
        )
        if result.stderr:
            raise InvalidReceipt("reporter_diagnostic")
        receipt = json.loads(result.stdout, object_pairs_hook=unique)
        preview = projection(receipt, result.returncode)
    except (OSError, ValueError, subprocess.TimeoutExpired, TypeError, KeyError):
        preview = unavailable("LOCAL_REPORT_UNAVAILABLE")
    print(json.dumps(preview, sort_keys=True))
    # Zero means diagnostic generation finished, not authorization. Unknown and
    # incomplete local reporting return 2, including malformed reporter output.
    return 2 if preview["local_blob_preview"] == "UNVERIFIED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
