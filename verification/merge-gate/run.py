#!/usr/bin/env python3
"""Collect GitHub evidence, evaluate the merge gate and publish its check run."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from decision import ALLOW, BLOCK, DECISION_CONTRACT, HOLD, evaluate
from github_collector import (
    POLICY_BEGIN,
    POLICY_END,
    EvidenceInvalid,
    EvidenceUnavailable,
    GitHubClient,
    collect_evidence,
    strict_json,
)

SHA = re.compile(r"^[0-9a-f]{40}$")
CONCLUSION = {ALLOW: "success", HOLD: "action_required", BLOCK: "failure"}


def _is_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _load_json(path: Path) -> Any:
    return strict_json(path.read_text(encoding="utf-8"))


def _resolve_trigger(
    client: GitHubClient,
    repository: str,
    trigger_run_id: int,
    profile: dict[str, Any] | None,
) -> tuple[int, int, int]:
    run = client.get_json(f"/repos/{repository}/actions/runs/{trigger_run_id}")
    if not isinstance(run, dict) or run.get("id") != trigger_run_id:
        raise EvidenceInvalid("trigger workflow run identity is malformed")
    run_repo = run.get("repository") if isinstance(run.get("repository"), dict) else {}
    if run_repo.get("full_name") != repository:
        raise EvidenceInvalid("trigger workflow run belongs to another repository")
    if run.get("event") != "pull_request":
        raise EvidenceUnavailable("trigger workflow run is not a pull_request run")
    workflow_id = run.get("workflow_id")
    if type(workflow_id) is not int:
        raise EvidenceInvalid("trigger workflow run has no workflow identity")
    if profile is not None:
        allowed = {
            requirement.get("workflow_id")
            for requirement in profile.get("required_workflows", [])
            if isinstance(requirement, dict)
        }
        if workflow_id not in allowed:
            raise EvidenceInvalid("trigger workflow is not a required canonical workflow")
    pull_requests = run.get("pull_requests")
    numbers: list[int] = []
    if isinstance(pull_requests, list):
        numbers = [
            item.get("number")
            for item in pull_requests
            if isinstance(item, dict) and type(item.get("number")) is int
        ]
    if len(numbers) == 1:
        return numbers[0], int(run.get("run_attempt", 0)), workflow_id
    sha = run.get("head_sha")
    if not isinstance(sha, str):
        raise EvidenceInvalid("trigger workflow run has no head revision")
    head_repo = run.get("head_repository") if isinstance(run.get("head_repository"), dict) else {}
    head_branch = run.get("head_branch")
    head_full = head_repo.get("full_name")
    if isinstance(head_full, str) and isinstance(head_branch, str):
        owner = head_full.split("/", 1)[0]
        associated = client.get_json(
            f"/repos/{repository}/pulls",
            params={"head": f"{owner}:{head_branch}", "state": "open", "per_page": 100},
            allow_not_found=True,
        )
        open_numbers = [
            item.get("number")
            for item in (associated if isinstance(associated, list) else [])
            if isinstance(item, dict)
            and item.get("state") == "open"
            and type(item.get("number")) is int
            and isinstance(item.get("head"), dict)
            and item["head"].get("sha") == sha
        ]
        if len(open_numbers) == 1:
            return open_numbers[0], int(run.get("run_attempt", 0)), workflow_id
    raise EvidenceUnavailable("trigger workflow run has no unique pull request")


def _parse_event(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {}
    try:
        value = _load_json(path)
    except (OSError, ValueError) as error:
        raise EvidenceInvalid("GitHub event payload is unreadable or malformed") from error
    if not isinstance(value, dict):
        raise EvidenceInvalid("GitHub event payload is not an object")
    return value


def _pr_from_event(event: dict[str, Any]) -> int | None:
    pr_value = event.get("pull_request")
    if isinstance(pr_value, dict) and type(pr_value.get("number")) is int:
        return int(pr_value["number"])
    issue = event.get("issue")
    if (
        isinstance(issue, dict)
        and isinstance(issue.get("pull_request"), dict)
        and type(issue.get("number")) is int
    ):
        return int(issue["number"])
    return None


def _write_summary(wrapper: dict[str, Any]) -> None:
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if not target:
        return
    decision = wrapper["decision"]
    lines = [
        f"## {wrapper['gate_check_name']} — {decision['decision']}",
        "",
        f"Repository: `{decision['repository']}`  ",
        f"PR: `#{decision['pr']}`  ",
        f"HEAD: `{decision['head_sha']}`  ",
        f"Policy revision: `{wrapper['policy_revision']}`",
        "",
    ]
    for reason in decision["reasons"]:
        lines.append(f"- `{reason['code']}` {reason['message']}")
    if not decision["reasons"]:
        lines.append("- All mandatory requirements are eligible for this revision.")
    lines.append("")
    with open(target, "a", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")


def _publish_error_check(
    client: GitHubClient,
    repository: str,
    check_name: str,
    head_sha: str | None,
    result: str,
    message: str,
    policy_revision: str,
) -> bool:
    if not isinstance(head_sha, str) or not SHA.fullmatch(head_sha):
        return False
    try:
        client.post_json(
            f"/repos/{repository}/check-runs",
            {
                "name": check_name,
                "head_sha": head_sha,
                "status": "completed",
                "conclusion": CONCLUSION[result],
                "external_id": f"merge-gate:error:{repository}:{head_sha}:{policy_revision}",
                "details_url": f"https://github.com/{repository}/commit/{head_sha}/checks",
                "output": {
                    "title": f"{check_name}: {result}",
                    "summary": message[:65000],
                    "text": "Evidence was not sufficient to make an ELIGIBLE decision.",
                },
            },
        )
    except (EvidenceUnavailable, EvidenceInvalid):
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--pr", type=int)
    parser.add_argument("--trigger-run-id", type=int)
    parser.add_argument("--event-path", type=Path)
    parser.add_argument("--expected-head-sha")
    parser.add_argument("--policy-revision", default=os.environ.get("MERGE_GATE_POLICY_REVISION", "local"))
    parser.add_argument("--trusted-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--api-url", default=os.environ.get("GITHUB_API_URL", "https://api.github.com"))
    args = parser.parse_args(argv)

    if not re.match(r"^altsun/[A-Za-z0-9_.-]+$", args.repo):
        print("merge gate: invalid repository", file=sys.stderr)
        return 2
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        print("merge gate: GitHub token is unavailable", file=sys.stderr)
        return 2
    if not args.preflight and not SHA.fullmatch(args.policy_revision):
        print("merge gate: workflow mode requires a full policy revision SHA", file=sys.stderr)
        return 2
    if args.expected_head_sha is not None and not SHA.fullmatch(args.expected_head_sha):
        print("merge gate: expected head SHA is malformed", file=sys.stderr)
        return 2

    root = args.trusted_root
    try:
        policy = _load_json(root / "merge-gate" / "policy.v1.json")
        profile_path = root / "merge-gate" / "profiles" / (args.repo.split("/", 1)[1].lower() + ".json")
        profile = _load_json(profile_path) if profile_path.exists() else None
    except (OSError, ValueError) as error:
        print(f"merge gate: canonical policy is unavailable: {error}", file=sys.stderr)
        return 2
    if not isinstance(policy, dict) or (profile is not None and not isinstance(profile, dict)):
        print("merge gate: canonical policy or profile is not an object", file=sys.stderr)
        return 2
    if policy.get("decision_contract") != DECISION_CONTRACT:
        print("merge gate: policy decision contract drifted from the implementation", file=sys.stderr)
        return 2
    review_meta = policy.get("review_attestation")
    if (
        not isinstance(review_meta, dict)
        or review_meta.get("schema_version") != 1
        or review_meta.get("marker_begin") != POLICY_BEGIN
        or review_meta.get("marker_end") != POLICY_END
    ):
        print("merge gate: policy review attestation metadata drifted", file=sys.stderr)
        return 2

    event = {}
    try:
        event_path = args.event_path
        if event_path is None and os.environ.get("GITHUB_EVENT_PATH"):
            event_path = Path(os.environ["GITHUB_EVENT_PATH"])
        if event_path is not None:
            event = _parse_event(event_path)
    except EvidenceInvalid as error:
        print(f"merge gate: {error}", file=sys.stderr)
        return 2

    client: GitHubClient | None = None
    try:
        client = GitHubClient(token, args.api_url)
        pr = args.pr
        trigger_run_id = args.trigger_run_id
        trigger_workflow_id: int | None = None
        if trigger_run_id is None and isinstance(event.get("workflow_run"), dict):
            value = event["workflow_run"].get("id")
            if type(value) is int:
                trigger_run_id = value
        if pr is None and trigger_run_id is not None:
            pr, _, trigger_workflow_id = _resolve_trigger(
                client, args.repo, trigger_run_id, profile
            )
        if pr is None:
            pr = _pr_from_event(event)
        if pr is None:
            raise EvidenceUnavailable("no pull request was identified")
        if profile is None:
            pr_data = client.get_json(f"/repos/{args.repo}/pulls/{pr}")
            if not isinstance(pr_data, dict) or not isinstance(pr_data.get("base"), dict):
                raise EvidenceInvalid("pull request metadata is unavailable while loading the private profile")
            base_sha = pr_data["base"].get("sha")
            if not isinstance(base_sha, str):
                raise EvidenceInvalid("pull request base revision is invalid")
            profile = client.get_content_json(
                args.repo,
                ".github/merge-gate/canonical-profile.v1.json",
                base_sha,
            )
            if profile is None:
                raise EvidenceUnavailable("canonical profile is absent from the trusted base revision")
            if not isinstance(profile, dict):
                raise EvidenceInvalid("canonical profile is not an object")
        if trigger_workflow_id is not None:
            allowed = {
                requirement.get("workflow_id")
                for requirement in profile.get("required_workflows", [])
                if isinstance(requirement, dict)
            }
            if trigger_workflow_id not in allowed:
                raise EvidenceInvalid("trigger workflow is not a required canonical workflow")
        evidence, context, merged_profile = collect_evidence(
            client,
            args.repo,
            pr,
            profile,
            expected_head_sha=args.expected_head_sha,
            policy=policy,
        )
        report = evaluate(merged_profile, evidence, context, policy)
    except EvidenceUnavailable as error:
        print(f"merge gate HOLD: {error}", file=sys.stderr)
        if (
            not args.preflight
            and client is not None
            and _publish_error_check(
                client,
                args.repo,
                policy["gate_check_name"],
                args.expected_head_sha,
                HOLD,
                str(error),
                args.policy_revision,
            )
        ):
            return 0
        return 2
    except EvidenceInvalid as error:
        print(f"merge gate BLOCK: {error}", file=sys.stderr)
        if (
            not args.preflight
            and client is not None
            and _publish_error_check(
                client,
                args.repo,
                policy["gate_check_name"],
                args.expected_head_sha,
                BLOCK,
                str(error),
                args.policy_revision,
            )
        ):
            return 0
        return 1

    wrapper = {
        "schema_version": 1,
        "gate_check_name": policy.get("gate_check_name"),
        "policy_revision": args.policy_revision,
        "evaluated_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "decision": report,
    }
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(wrapper, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    _write_summary(wrapper)
    encoded = json.dumps(wrapper, ensure_ascii=False)
    result = report["decision"]
    print(f"merge gate {result}: {args.repo}#{pr} head={report['head_sha']} policy={args.policy_revision}")
    for reason in report["reasons"]:
        print(f"  {reason['code']}: {reason['message']}")

    if args.preflight:
        return 0 if result == ALLOW else (2 if result == HOLD else 1)

    try:
        client.post_json(
            f"/repos/{args.repo}/check-runs",
            {
                "name": policy["gate_check_name"],
                "head_sha": report["head_sha"],
                "status": "completed",
                "conclusion": CONCLUSION[result],
                "external_id": (
                    f"merge-gate:{args.repo}:{pr}:{report['head_sha']}:{args.policy_revision}"
                ),
                "details_url": f"https://github.com/{args.repo}/pull/{pr}/checks",
                "output": {
                    "title": f"{policy['gate_check_name']}: {result}",
                    "summary": "; ".join(
                        f"{item['code']}: {item['message']}" for item in report["reasons"]
                    )[:65000]
                    or "All mandatory requirements are eligible for this revision.",
                    "text": encoded[:65000],
                },
            },
        )
    except (EvidenceUnavailable, EvidenceInvalid) as error:
        print(f"merge gate: could not publish check run: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())