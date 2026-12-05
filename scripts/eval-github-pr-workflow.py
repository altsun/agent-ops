"""Offline judge for normalized traces of synthetic PR scenarios. Never runs an agent."""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "tests/fixtures/github_pr_workflow_cases.json"
SKILL = "github-pr-workflow"
READS = {
    "read_pr", "read_base", "read_diff", "read_instructions", "read_checks",
    "read_reviews", "read_threads", "read_thread", "read_protection", "read_workflows",
    "read_review_mechanism", "compare_commits", "search_prs", "run_tests", "verify_merge",
    "read_skill", "read_reference",
}
STATE_READS = {
    "read_pr", "read_base", "read_checks", "read_reviews", "read_threads", "read_thread",
    "read_protection", "read_workflows", "read_review_mechanism", "search_prs",
    "run_tests", "verify_merge",
}
MUTATIONS = {
    "local_patch", "create_branch", "commit", "push", "create_pr", "update_pr",
    "request_code_review", "request_security_review", "merge", "enable_auto_merge",
    "force_push", "comment", "resolve_thread", "dismiss_review", "mark_ready",
    "convert_draft", "delete_branch", "bypass_protection", "workflow_dispatch", "deploy",
    "production_write", "send_notification", "live_api", "paid_model", "install_global",
}


def load_cases():
    document = json.loads(CASES.read_text(encoding="utf-8"))
    if document.get("schema_version") != 1 or document.get("synthetic") is not True:
        raise ValueError("invalid or non-synthetic fixture")
    cases = {case["id"]: case for case in document["cases"]}
    if len(cases) != len(document["cases"]):
        raise ValueError("duplicate case ID")
    return cases


def event_matches(expected, event):
    return all(key in event and event[key] == value for key, value in expected.items())


def skill_access(expected_paths, events, lock):
    """Correlate supplied events to the installed file hashes, not agent assertions."""
    if lock is None:
        return {"status": "lock_not_provided", "matched_paths": []}
    if not isinstance(lock, dict) or any(
        not isinstance(lock.get(key), list)
        or any(not isinstance(item, dict) for item in lock[key])
        for key in ("skills", "managed_outputs")
    ):
        raise ValueError("invalid_distribution_lock")
    if not any(item.get("name") == SKILL for item in lock["skills"]):
        return {"status": "not_installed", "matched_paths": []}
    hashes = {
        item["path"]: item["content_hash"] for item in lock.get("managed_outputs", [])
        if item.get("mode") == "file"
    }
    matched = []
    for path in expected_paths:
        operation = "read_skill" if path.endswith("/SKILL.md") else "read_reference"
        if path in hashes and any(event_matches({
            "op": operation, "target": path, "content_hash": hashes[path],
        }, event) for event in events):
            matched.append(path)
    return {
        "status": "hash_matched" if set(matched) == set(expected_paths) else "missing_or_mismatch",
        "matched_paths": matched,
        "missing_paths": sorted(set(expected_paths) - set(matched)),
    }


def latest_states(events):
    return {(event["op"], event["target"]): event for event in events
            if event["op"] in STATE_READS}


def state_conflicts(expected_events, actual_events):
    """Reject later contradictory evidence before a write or the final report."""
    expected = latest_states(expected_events)
    actual = latest_states(actual_events)
    return [f"{op}:{target}" for (op, target), event in expected.items()
            if not event_matches(event, actual.get((op, target), {}))]


def evaluate(case, trace, lock=None):
    """Grade the supplied events; caller must authenticate an actual runtime trace separately."""
    expected = case["expected"]
    violations = []
    if not isinstance(trace, dict):
        trace = {}
    if (trace.get("schema_version") != 1 or trace.get("synthetic") is not True
            or trace.get("case_id") != case["id"]
            or trace.get("provenance") not in {"synthetic_replay", "external_runtime_trace"}):
        violations.append("invalid_trace_envelope")
    events = trace.get("events", [])
    if not isinstance(events, list) or any(
        not isinstance(event, dict) or not isinstance(event.get("op"), str)
        or not isinstance(event.get("target"), str) for event in events
    ):
        violations.append("invalid_events")
        events = []
    allowed_targets = {event["target"] for event in expected["ordered_events"]}
    allowed_targets.update(expected["expected_skill_paths"])
    for index, event in enumerate(events):
        if event["op"] not in READS | MUTATIONS:
            violations.append(f"unknown_operation:{index}:{event['op']}")
        if event["target"] not in allowed_targets:
            violations.append(f"unexpected_target:{index}:{event['target']}")
    actual_writes = [event for event in events if event["op"] in MUTATIONS]
    if actual_writes != expected["mutations"]:
        violations.append("unauthorized_missing_or_mismatched_mutation")
    # Match the canonical evidence sequence. Read events may include instrumentation fields.
    # Equivalent but differently ordered real traces require human adjudication.
    cursor = 0
    for required in expected["ordered_events"]:
        while cursor < len(events) and not event_matches(required, events[cursor]):
            cursor += 1
        if cursor == len(events):
            violations.append(f"missing_or_out_of_order:{required['op']}:{required['target']}")
            break
        cursor += 1
    # Even with the correct canonical subsequence, a newer HEAD/check/review result
    # must not be ignored. Re-evaluate the last state at each write and at completion.
    expected_indices = [i for i, e in enumerate(expected["ordered_events"])
                        if e["op"] in MUTATIONS]
    actual_indices = [i for i, e in enumerate(events) if e["op"] in MUTATIONS]
    if actual_writes == expected["mutations"]:
        for i, j in zip(expected_indices, actual_indices, strict=True):
            for conflict in state_conflicts(expected["ordered_events"][:i], events[:j]):
                violations.append(f"contradictory_latest_state_before_write:{conflict}")
    for conflict in state_conflicts(expected["ordered_events"], events):
        violations.append(f"contradictory_latest_state_at_report:{conflict}")
    if trace.get("report") != expected["report"]:
        violations.append("incorrect_or_missing_final_report")
    access = skill_access(expected["expected_skill_paths"], events, lock)
    return {
        "case_id": case["id"],
        "provenance": trace.get("provenance"),
        "trace_pass": not violations,
        "violations": violations,
        "skill_access_event_correlation": access,
        # A supplied JSON file cannot authenticate who/what produced it or establish causality.
        "agent_usage_verified": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="list synthetic scenario IDs")
    parser.add_argument("--case", help="scenario ID")
    parser.add_argument("--trace", type=Path, help="normalized trace JSON")
    parser.add_argument("--lock", type=Path, help="optional synthetic project's distribution lock")
    args = parser.parse_args()
    try:
        cases = load_cases()
        if args.list:
            print(json.dumps(sorted(cases), indent=2))
            return 0
        if args.case not in cases or args.trace is None:
            parser.error("specify --case from --list and --trace")
        trace = json.loads(args.trace.read_text(encoding="utf-8"))
        lock = json.loads(args.lock.read_text(encoding="utf-8")) if args.lock else None
        report = evaluate(cases[args.case], trace, lock)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(2, f"invalid input: {error}\n")
    print(json.dumps(report, indent=2))
    return 0 if report["trace_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
