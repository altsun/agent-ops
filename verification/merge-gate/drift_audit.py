#!/usr/bin/env python3
"""Read-only merge-gate drift audit and native-activation comparison."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from github_collector import EvidenceInvalid, EvidenceUnavailable, GitHubClient

ROOT = Path(__file__).resolve().parents[2]
REPOS_DIR = ROOT / "merge-gate" / "profiles"
PLAN_PATH = ROOT / "merge-gate" / "native" / "activation-plan.json"
CHECK_CONTEXT = "agent-ops / quality-gate"
TRIGGER_PATH = ".github/workflows/merge-gate-trigger.yml"
LOCAL_PATH = ".github/merge-gate/profile.v1.json"
PIN = re.compile(r"altsun/agent-ops/\.github/workflows/merge-gate\.yml@([0-9a-f]{40})")


def _try(client: GitHubClient, path: str, *, params: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        return {"ok": True, "data": client.get_json(path, params=params)}
    except EvidenceUnavailable as error:
        text = str(error)
        kind = "PLAN_LIMIT_403" if "403" in text and "Upgrade" in text else "UNAVAILABLE"
        return {"ok": False, "error": text[:300], "kind": kind}
    except EvidenceInvalid as error:
        return {"ok": False, "error": str(error)[:300], "kind": "INVALID_RESPONSE"}


def audit_repo(
    client: GitHubClient,
    repository: str,
    profile: dict[str, Any] | None,
    plan: dict[str, Any] | None,
) -> dict[str, Any]:
    meta = _try(client, f"/repos/{repository}")
    if not meta["ok"] or not isinstance(meta["data"], dict):
        return {
            "repository": repository,
            "enforcement": "UNVERIFIED",
            "reason": "repository metadata unavailable",
            "metadata": meta,
        }
    data = meta["data"]
    branch = data.get("default_branch", "main")
    result: dict[str, Any] = {
        "repository": repository,
        "visibility": data.get("visibility"),
        "private": data.get("private"),
        "default_branch": branch,
        "default_branch_head": None,
        "rulesets": _try(client, f"/repos/{repository}/rulesets", params={"per_page": 100}),
        "branch_protection": _try(client, f"/repos/{repository}/branches/{branch}/protection"),
        "branch_rules": _try(client, f"/repos/{repository}/rules/branches/{branch}"),
        "workflows": _try(client, f"/repos/{repository}/actions/workflows", params={"per_page": 100}),
        "required_check_contexts": [],
        "bypass_actors": [],
        "bridge_active": False,
        "bridge_pinned": False,
        "local_profile_present": False,
    }
    head = _try(client, f"/repos/{repository}/commits/{branch}")
    if head["ok"] and isinstance(head["data"], dict):
        result["default_branch_head"] = head["data"].get("sha")

    branch_rules = result["branch_rules"]
    if branch_rules["ok"] and isinstance(branch_rules["data"], list):
        contexts: list[str] = []
        required_ruleset_ids: set[int] = set()
        for rule in branch_rules["data"]:
            if not isinstance(rule, dict) or rule.get("type") != "required_status_checks":
                continue
            params = rule.get("parameters") if isinstance(rule.get("parameters"), dict) else {}
            checks = params.get("required_status_checks")
            if isinstance(checks, list):
                contexts.extend(
                    item.get("context")
                    for item in checks
                    if isinstance(item, dict) and isinstance(item.get("context"), str)
                )
            if type(rule.get("ruleset_id")) is int:
                required_ruleset_ids.add(rule["ruleset_id"])
        result["required_check_contexts"] = sorted(set(contexts))
        rulesets = result["rulesets"]
        if rulesets["ok"] and isinstance(rulesets["data"], list):
            for ruleset in rulesets["data"]:
                if not isinstance(ruleset, dict) or ruleset.get("id") not in required_ruleset_ids:
                    continue
                detail = _try(client, f"/repos/{repository}/rulesets/{ruleset['id']}")
                if detail["ok"] and isinstance(detail["data"], dict):
                    actors = detail["data"].get("bypass_actors")
                    if isinstance(actors, list):
                        result["bypass_actors"].extend(actors)

    workflows = result["workflows"]
    if workflows["ok"] and isinstance(workflows["data"], dict):
        items = workflows["data"].get("workflows")
        if isinstance(items, list):
            result["workflow_states"] = {
                item.get("path"): item.get("state")
                for item in items
                if isinstance(item, dict)
            }
            result["bridge_active"] = result["workflow_states"].get(TRIGGER_PATH) == "active"
    if result["bridge_active"] and isinstance(result.get("default_branch_head"), str):
        try:
            raw = client.get_raw(repository, TRIGGER_PATH, result["default_branch_head"])
            text = raw.decode("utf-8", errors="replace") if raw else ""
            if repository == "altsun/agent-ops":
                result["bridge_pinned"] = "uses: ./.github/workflows/merge-gate.yml" in text
            else:
                result["bridge_pinned"] = bool(PIN.search(text))
        except (EvidenceUnavailable, EvidenceInvalid):
            result["bridge_pinned"] = False
    if isinstance(result.get("default_branch_head"), str):
        try:
            local = client.get_content_json(repository, LOCAL_PATH, result["default_branch_head"])
            result["local_profile_present"] = isinstance(local, dict)
        except (EvidenceUnavailable, EvidenceInvalid):
            result["local_profile_present"] = False

    rulesets_ok = result["rulesets"]["ok"]
    required = CHECK_CONTEXT in result["required_check_contexts"]
    no_bypass = not result["bypass_actors"]
    if rulesets_ok and result["branch_rules"]["ok"]:
        if required and no_bypass:
            enforcement = "NATIVE_ENFORCED"
        elif required:
            enforcement = "PARTIAL"
        elif result["bridge_active"] and result["bridge_pinned"] and result["local_profile_present"]:
            if data.get("private") is True:
                enforcement = "AGENT_ENFORCED"
            elif profile and profile.get("enforcement_mode") == "AGENT_ENFORCED":
                enforcement = "AGENT_ENFORCED"
            else:
                enforcement = "WORKFLOW_READY"
        elif result["bridge_active"] or result["local_profile_present"]:
            enforcement = "PARTIAL"
        else:
            enforcement = "PARTIAL"
    elif result["rulesets"]["error"] and result["rulesets"].get("kind") == "PLAN_LIMIT_403":
        enforcement = (
            "AGENT_ENFORCED"
            if result["bridge_active"] and result["bridge_pinned"] and result["local_profile_present"]
            else "BLOCKED"
        )
    else:
        enforcement = "UNVERIFIED"
    result["enforcement"] = enforcement

    expected_contexts = [CHECK_CONTEXT]
    expected = {
        "required_status_checks": expected_contexts,
        "expected_integration_id": 15368,
        "ruleset_name": f"agent-ops-quality-gate-{repository.split('/', 1)[1].lower()}",
    }
    result["activation_diff"] = {
        "required_check_present": required,
        "bypass_free": no_bypass,
        "proposed_required_contexts": expected_contexts,
        "expected_integration_id": expected["expected_integration_id"],
        "proposed_ruleset_name": expected["ruleset_name"],
        "action": "NONE" if required and no_bypass else "REQUIRES_ADMIN_APPROVAL",
    }
    if plan and isinstance(plan.get("repositories"), list):
        plan_entry = next(
            (item for item in plan["repositories"] if isinstance(item, dict) and item.get("repository") == repository),
            None,
        )
        result["plan_entry_present"] = plan_entry is not None
        if plan_entry is not None:
            result["plan_ruleset_name"] = plan_entry.get("proposed_ruleset_name")
            result["plan_enforcement"] = plan_entry.get("enforcement")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", action="append", help="owner/name; defaults to public canonical profiles")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--api-url", default="https://api.github.com")
    args = parser.parse_args(argv)
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        print("drift audit: GitHub token is unavailable", file=sys.stderr)
        return 2
    client = GitHubClient(token, args.api_url)
    plan = None
    if PLAN_PATH.exists():
        plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    profiles: dict[str, dict[str, Any]] = {}
    if REPOS_DIR.exists():
        for path in sorted(REPOS_DIR.glob("*.json")):
            value = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(value, dict) and isinstance(value.get("repository"), str):
                profiles[value["repository"]] = value
    repositories = args.repo or sorted(profiles)
    results = []
    for repository in repositories:
        result = audit_repo(client, repository, profiles.get(repository), plan)
        results.append(result)
        print(f"{repository}: {result['enforcement']}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "read_only": True,
                "check_context": CHECK_CONTEXT,
                "repositories": results,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
