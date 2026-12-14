"""Score an offline, manually adjudicated reviewer comparison; print only aggregate evidence."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from deepseek_review_pilot import (
    MAX_CALLS,
    REPOS,
    PilotError,
    exact,
    read_json,
    require,
    safe_path,
    valid_sha,
    valid_text,
)

VERDICTS = {"new", "known", "material-false-positive", "minor-noise", "unjudged"}
MODEL_STATES = {"complete", "invalid", "truncated", "failed"}
BASELINE_STATES = {"complete", "missing", "failed"}


def recommendation(scored: int, incremental_prs: int, material_false_positives: int) -> str:
    if scored != MAX_CALLS:
        return "inconclusive"
    if incremental_prs >= 2 and material_false_positives <= 2:
        return "keep-manual"
    return "keep-two"


def paths(value: object) -> set[str]:
    require(isinstance(value, list) and len(value) <= 1000, "invalid baseline coverage")
    require(all(safe_path(path) for path in value), "invalid coverage path")
    require(len(set(value)) == len(value), "duplicate coverage path")
    return set(value)


def receipt(row: object, allowed_states: set[str]) -> None:
    require(isinstance(row, dict), "expected a review receipt")
    require(isinstance(row["status"], str) and row["status"] in allowed_states,
            "unknown review status")
    sha = row["head_sha"]
    require(valid_sha(sha) or (sha is None and row["status"] != "complete"),
            "invalid review head SHA")


def score(ledger: object) -> dict:
    exact(ledger, "version", "cases")
    require(type(ledger["version"]) is int and ledger["version"] == 1, "invalid version")
    cases = ledger["cases"]
    require(isinstance(cases, list) and len(cases) <= MAX_CALLS, "too many pilot cases")
    seen, excluded = set(), {}
    scored = incremental_prs = incremental_findings = false_positives = 0
    outside_comparison = 0
    for row in cases:
        exact(row, "repo", "pr", "head_sha", "codex", "coderabbit", "deepseek")
        repo, pr, sha = row["repo"], row["pr"], row["head_sha"]
        require(isinstance(repo, str) and repo in REPOS, "repository not allowlisted")
        require(type(pr) is int and 0 < pr <= 2**31 - 1 and valid_sha(sha), "invalid PR identity")
        require((repo, pr) not in seen, "duplicate PR identity")
        seen.add((repo, pr))
        ds = row["deepseek"]
        exact(ds, "status", "head_sha", "findings")
        receipt(ds, MODEL_STATES)
        if ds["status"] != "complete":
            require(ds["findings"] is None, "inconclusive review must not have findings")
        else:
            require(isinstance(ds["findings"], list) and len(ds["findings"]) <= 10,
                    "completed review requires an explicit findings array")
        refs = (row["codex"], row["coderabbit"])
        coverage = []
        for ref in refs:
            exact(ref, "status", "head_sha", "paths")
            receipt(ref, BASELINE_STATES)
            coverage.append(paths(ref["paths"]))
            require(ref["status"] == "complete" or not coverage[-1],
                    "incomplete baseline must not claim coverage")
        shared = coverage[0] & coverage[1]
        findings = ds["findings"] or []
        keys = set()
        for f in findings:
            exact(f, "key", "path", "verdict", "evidence")
            key, path, verdict = f["key"], f["path"], f["verdict"]
            require(isinstance(key, str) and bool(re.fullmatch(r"[a-z0-9-]{1,80}", key))
                    and key not in keys, "invalid or duplicate finding key")
            keys.add(key)
            require(safe_path(path), "invalid finding path")
            require(isinstance(verdict, str) and verdict in VERDICTS, "invalid verdict")
            require(f["evidence"] is None if verdict == "unjudged"
                    else valid_text(f["evidence"], 500), "invalid adjudication evidence")

        if ds["status"] != "complete" or ds["head_sha"] != sha:
            reason = "deepseek-inconclusive"
        elif any(ref["status"] != "complete" or ref["head_sha"] != sha for ref in refs):
            reason = "baseline-not-at-head"
        elif not shared:
            reason = "no-common-coverage"
        elif any(f["verdict"] == "unjudged" for f in findings):
            reason = "unjudged-findings"
        else:
            scored += 1
            new = sum(f["verdict"] == "new" and f["path"] in shared for f in findings)
            incremental_prs += int(new > 0)
            incremental_findings += new
            false_positives += sum(f["verdict"] == "material-false-positive" for f in findings)
            outside_comparison += sum(
                f["verdict"] == "new" and f["path"] not in shared for f in findings
            )
            continue
        excluded[reason] = excluded.get(reason, 0) + 1
    return {
        "scored_prs": scored,
        "excluded_prs_by_reason": excluded,
        "incremental_prs": incremental_prs,
        "incremental_findings": incremental_findings,
        "material_false_positives": false_positives,
        "new_outside_baseline_coverage": outside_comparison,
        "recommendation": recommendation(scored, incremental_prs, false_positives),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("ledger", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(score(read_json(args.ledger)), indent=2, sort_keys=True))
        return 0
    except (ValueError, OSError, RecursionError) as exc:
        message = str(exc) if isinstance(exc, PilotError) else "unreadable or invalid input"
        print(f"scoring refused: {message}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
