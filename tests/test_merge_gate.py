from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import jsonschema
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
GATE_DIR = ROOT / "verification" / "merge-gate"
sys.path.insert(0, str(GATE_DIR))

from consumer_check import main as consumer_check_main  # noqa: E402
from decision import apply_local_profile, evaluate  # noqa: E402
from github_collector import (  # noqa: E402
    POLICY_BEGIN,
    POLICY_END,
    EvidenceUnavailable,
    _review_records,
    collect_evidence,
    strict_json,
)

HEAD = "a" * 40
OLD = "9" * 40
BASE = "b" * 40
FILE_HASH = "c" * 64
REPO = "altsun/example"


def profile(jobs: list[str] | None = None, *, review: bool = True) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "repository": REPO,
        "base_branch": "main",
        "enforcement_mode": "WORKFLOW_READY",
        "gate_check_name": "agent-ops / quality-gate",
        "required_workflows": [
            {
                "id": "example-ci",
                "workflow_id": 123,
                "name": "CI",
                "path": ".github/workflows/ci.yml",
                "file_sha256": FILE_HASH,
                "required_jobs": jobs or ["test"],
            }
        ],
        "required_review": {
            "enabled": review,
            "allowed_associations": ["OWNER", "MEMBER", "COLLABORATOR"],
            "allow_same_account_reviewer": True,
        },
        "advisory_workflows": [],
        "local_profile": {"path": ".github/merge-gate/profile.v1.json", "required": True},
    }


def context(**changes: Any) -> dict[str, Any]:
    value = {
        "repository": REPO,
        "pr": 7,
        "head_sha": HEAD,
        "base_sha": BASE,
        "event": "pull_request",
        "draft": False,
        "author_login": "altsun",
    }
    value.update(changes)
    return value


def run(
    jobs: list[dict[str, Any]] | None = None,
    *,
    run_id: int = 10,
    attempt: int = 1,
    created: str = "2027-01-01T00:00:00Z",
    status: str = "completed",
    conclusion: str | None = "success",
    head: str = HEAD,
) -> dict[str, Any]:
    return {
        "id": run_id,
        "run_attempt": attempt,
        "run_number": run_id,
        "created_at": created,
        "head_sha": head,
        "event": "pull_request",
        "status": status,
        "conclusion": conclusion,
        "repository": REPO,
        "pull_request_number": 7,
        "jobs": jobs
        if jobs is not None
        else [
            {
                "id": 100 + run_id,
                "name": "test",
                "status": "completed",
                "conclusion": "success",
                "head_sha": head,
                "run_id": run_id,
                "run_attempt": attempt,
            }
        ],
    }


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
    runs: list[dict[str, Any]] | None = None,
    *,
    reviews: list[dict[str, Any]] | None = None,
    file_sha: str | None = FILE_HASH,
    head: str = HEAD,
) -> dict[str, Any]:
    return {
        "repository": REPO,
        "pr": 7,
        "head_sha": head,
        "workflows": [
            {
                "workflow_id": 123,
                "path": ".github/workflows/ci.yml",
                "file_sha256": file_sha,
                "runs": runs if runs is not None else [run()],
            }
        ],
        "reviews": reviews if reviews is not None else [review()],
        "advisory": [],
    }


def evaluate_default(**changes: Any) -> dict[str, Any]:
    args = {"profile": profile(), "evidence": evidence(), "context": context()}
    args.update(changes)
    return evaluate(args["profile"], args["evidence"], args["context"])


def test_positive_control_is_eligible() -> None:
    report = evaluate_default()
    assert report["decision"] == "ELIGIBLE"
    assert report["reasons"] == []


def test_empty_inventory_is_blocked() -> None:
    value = profile()
    value["required_workflows"] = []
    report = evaluate(value, evidence(), context())
    assert report["decision"] == "BLOCK"
    assert report["reasons"][0]["code"] == "EMPTY_REQUIRED_INVENTORY"


def test_required_failure_blocks_even_with_advisory_success() -> None:
    failed = run(
        jobs=[
            {
                "name": "test",
                "status": "completed",
                "conclusion": "failure",
                "head_sha": HEAD,
                "run_id": 10,
                "run_attempt": 1,
            }
        ]
    )
    value = evidence([failed])
    value["advisory"] = [{"workflow_id": 9, "status": "completed", "conclusion": "success"}]
    assert evaluate(profile(), value, context())["decision"] == "BLOCK"


def test_skipped_and_cancelled_are_blocking() -> None:
    for conclusion in ("skipped", "cancelled", "timed_out"):
        failed = run(
            jobs=[
                {
                    "name": "test",
                    "status": "completed",
                    "conclusion": conclusion,
                    "head_sha": HEAD,
                    "run_id": 10,
                    "run_attempt": 1,
                }
            ]
        )
        report = evaluate(profile(), evidence([failed]), context())
        assert report["decision"] == "BLOCK", conclusion


def test_pending_and_missing_hold() -> None:
    pending = run(status="in_progress", conclusion=None)
    report = evaluate(profile(), evidence([pending]), context())
    assert report["decision"] == "HOLD"
    assert report["reasons"][0]["code"] == "REQUIRED_WORKFLOW_PENDING"
    queued = run(status="queued", conclusion=None)
    assert evaluate(profile(), evidence([queued]), context())["decision"] == "HOLD"
    assert evaluate(profile(), evidence([]), context())["decision"] == "HOLD"


def test_missing_matrix_leg_cannot_pass() -> None:
    value = profile(["test (linux)", "test (windows)"])
    partial = run(
        jobs=[
            {
                "name": "test (linux)",
                "status": "completed",
                "conclusion": "success",
                "head_sha": HEAD,
                "run_id": 10,
                "run_attempt": 1,
            }
        ]
    )
    report = evaluate(value, evidence([partial]), context())
    assert report["decision"] == "HOLD"
    assert report["requirements"][0]["status"] == "MISSING"


def test_stale_revision_and_old_review_hold() -> None:
    assert evaluate(profile(), evidence(head=OLD), context())["decision"] == "HOLD"
    old_review = [review(head_sha=OLD)]
    assert evaluate(profile(), evidence(reviews=old_review), context())["decision"] == "HOLD"


def test_wrong_repo_or_pr_is_invalid() -> None:
    wrong_repo = evidence() | {"repository": "altsun/other"}
    wrong_pr = evidence() | {"pr": 8}
    assert evaluate(profile(), wrong_repo, context())["decision"] == "BLOCK"
    assert evaluate(profile(), wrong_pr, context())["decision"] == "BLOCK"


def test_successful_unrelated_check_does_not_satisfy_required_job() -> None:
    unrelated = run(
        jobs=[
            {
                "name": "advisory-only",
                "status": "completed",
                "conclusion": "success",
                "head_sha": HEAD,
                "run_id": 10,
                "run_attempt": 1,
            }
        ]
    )
    assert evaluate(profile(), evidence([unrelated]), context())["decision"] == "HOLD"


def test_workflow_file_digest_and_repo_pr_binding() -> None:
    assert evaluate(profile(), evidence(file_sha="d" * 64), context())["decision"] == "BLOCK"
    tampered = evidence()
    tampered["workflows"][0]["runs"][0]["repository"] = "altsun/other"
    assert evaluate(profile(), tampered, context())["decision"] == "HOLD"


def test_review_required_and_blocking() -> None:
    assert evaluate(profile(), evidence(reviews=[]), context())["decision"] == "HOLD"
    blocked = [review(verdict="BLOCK")]
    assert evaluate(profile(), evidence(reviews=blocked), context())["decision"] == "BLOCK"
    disabled = profile(review=False)
    assert evaluate(disabled, evidence(reviews=[]), context())["decision"] == "ELIGIBLE"


def test_not_applicable_requires_nonempty_justification() -> None:
    value = profile()
    requirement = value["required_workflows"][0]
    requirement["justified_not_applicable"] = "workflow does not apply to this path"
    report = evaluate(value, evidence([]), context())
    assert report["decision"] == "ELIGIBLE"
    value["required_workflows"][0]["justified_not_applicable"] = " "
    assert evaluate(value, evidence([]), context())["decision"] == "BLOCK"


def test_draft_is_hold() -> None:
    assert evaluate(profile(), evidence(), context(draft=True))["decision"] == "HOLD"


def test_rerun_uses_latest_attempt_and_preserves_revision() -> None:
    failed = run(
        jobs=[
            {
                "name": "test",
                "status": "completed",
                "conclusion": "failure",
                "head_sha": HEAD,
                "run_id": 10,
                "run_attempt": 1,
            }
        ],
        attempt=1,
    )
    success = run(attempt=2)
    assert evaluate(profile(), evidence([failed, success]), context())["decision"] == "ELIGIBLE"
    pending = run(status="in_progress", conclusion=None, attempt=3)
    all_runs = [failed, success, pending]
    assert evaluate(profile(), evidence(all_runs), context())["decision"] == "HOLD"


def test_duplicate_jobs_and_unknown_conclusion_are_not_success() -> None:
    def completed(conclusion: str) -> dict[str, Any]:
        return {
            "name": "test",
            "status": "completed",
            "conclusion": conclusion,
            "head_sha": HEAD,
            "run_id": 10,
            "run_attempt": 1,
        }

    duplicate = run(
        jobs=[completed("success"), completed("success")]
    )
    assert evaluate(profile(), evidence([duplicate]), context())["decision"] == "BLOCK"
    unknown = run(jobs=[completed("surprise")])
    assert evaluate(profile(), evidence([unknown]), context())["decision"] == "HOLD"


def test_local_profile_is_additive_only() -> None:
    local = {
        "schema_version": 1,
        "repository": REPO,
        "required_jobs": [
            {"workflow_path": ".github/workflows/ci.yml", "name": "test"},
            {"workflow_path": ".github/workflows/ci.yml", "name": "lint"},
        ],
        "test_commands": ["npm test"],
    }
    merged = apply_local_profile(profile(), local)
    assert merged["required_workflows"][0]["required_jobs"] == ["test", "lint"]
    local["required_jobs"] = [{"workflow_path": ".github/workflows/ci.yml", "name": "lint"}]
    try:
        apply_local_profile(profile(), local)
    except ValueError:
        pass
    else:
        raise AssertionError("removing a canonical job must be rejected")


def test_strict_json_rejects_duplicates_and_non_finite() -> None:
    for text in ('{"a": 1, "a": 2}', '{"a": NaN}', '{"a": Infinity}'):
        try:
            strict_json(text)
        except ValueError:
            pass
        else:
            raise AssertionError(f"accepted invalid JSON: {text}")


def test_policy_and_schema_assets_are_consistent() -> None:
    value = json.loads((ROOT / "merge-gate" / "policy.v1.json").read_text())
    schema = json.loads((ROOT / "merge-gate" / "schemas" / "policy.v1.schema.json").read_text())
    jsonschema.validate(value, schema)
    current = json.loads((ROOT / "merge-gate" / "profiles" / "agent-ops.json").read_text())
    profile_schema_path = ROOT / "merge-gate" / "schemas" / "profile.v1.schema.json"
    profile_schema = json.loads(profile_schema_path.read_text())
    jsonschema.validate(current, profile_schema)


def test_local_profile_schema_validates() -> None:
    local = json.loads((ROOT / ".github" / "merge-gate" / "profile.v1.json").read_text())
    schema_path = ROOT / "merge-gate" / "schemas" / "local-profile.v1.schema.json"
    schema = json.loads(schema_path.read_text())
    jsonschema.validate(local, schema)


def test_runner_imports_and_check_conclusions() -> None:
    import run

    assert run.CONCLUSION == {
        "ELIGIBLE": "success",
        "HOLD": "action_required",
        "BLOCK": "failure",
    }
    assert run._pr_from_event({"issue": {"number": 7, "pull_request": {}}}) == 7
    assert run._pr_from_event({"issue": {"number": 7}}) is None
    assert run._pr_from_event({"pull_request": {"number": 8}}) == 8


def test_bridge_resolves_review_comments_and_serializes_by_head() -> None:
    trigger = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "merge-gate-trigger.yml").read_text()
    )
    events = trigger.get(True, trigger.get("on"))
    assert set(events) == {"workflow_run", "issue_comment"}
    assert "resolve" in trigger["jobs"]
    gate = trigger["jobs"]["quality-gate"]
    assert gate["needs"] == "resolve"
    assert "needs.resolve.outputs.head_sha" in gate["concurrency"]["group"]
    assert trigger["jobs"]["resolve"]["permissions"]["checks"] == "write"
    assert gate["with"]["head-sha"] == "${{ needs.resolve.outputs.head_sha }}"
    resolver_run = trigger["jobs"]["resolve"]["steps"][0]["run"]
    assert "status=\"in_progress\"" in resolver_run
    assert "check-runs" in resolver_run
    assert "author_association" in trigger["jobs"]["resolve"]["if"]
    assert "pull_request_target" in trigger["jobs"]["resolve"]["if"]
    assert "if" not in gate
    reusable = yaml.safe_load(
        (ROOT / ".github" / "workflows" / "merge-gate.yml").read_text()
    )
    permissions = reusable["jobs"]["evaluate"]["permissions"]
    assert permissions["issues"] == "read"
    assert permissions["checks"] == "write"


def test_untrusted_review_markers_cannot_block_an_owner_approval() -> None:
    class FakeClient:
        def __init__(self, comments: list[dict[str, Any]]) -> None:
            self.comments = comments

        def get_pages(self, *_args: Any, **_kwargs: Any) -> list[dict[str, Any]]:
            return self.comments

    def comment(association: str, body: str, login: str = "external") -> dict[str, Any]:
        return {
            "id": 1,
            "user": {"login": login},
            "author_association": association,
            "body": body,
        }

    attestation = {
        "schema_version": 1,
        "repository": REPO,
        "pr": 7,
        "head_sha": HEAD,
        "verdict": "APPROVE",
        "reviewer": "independent",
        "reviewer_login": "owner",
        "independence": "separate-run",
    }
    valid = POLICY_BEGIN + json.dumps(attestation) + POLICY_END
    malformed = POLICY_BEGIN + "{not-json" + POLICY_END
    owner = comment("OWNER", valid, "owner")
    untrusted = [comment("NONE", malformed), comment("NONE", valid)]
    records = _review_records(FakeClient([owner, *untrusted]), REPO, 7, HEAD, {"OWNER"})
    assert len(records) == 1
    assert records[0]["verdict"] == "APPROVE"
    assert evaluate(profile(), evidence(reviews=records), context())["decision"] == "ELIGIBLE"
    trusted_bad = _review_records(
        FakeClient([comment("OWNER", malformed, "owner")]),
        REPO,
        7,
        HEAD,
        {"OWNER"},
    )
    assert trusted_bad[0]["schema_version"] == 0


def test_policy_bounds_and_review_associations_are_enforced() -> None:
    local = {
        "schema_version": 1,
        "repository": REPO,
        "required_jobs": [
            {"workflow_path": ".github/workflows/ci.yml", "name": "test"},
            {"workflow_path": ".github/workflows/ci.yml", "name": "lint"},
        ],
        "test_commands": ["npm test"],
    }
    merged = apply_local_profile(profile(), local)
    policy = {
        "max_required_workflows": 64,
        "max_required_jobs": 1,
        "review_attestation": {"allowed_associations": ["OWNER"]},
    }
    report = evaluate(merged, evidence(), context(), policy)
    assert report["decision"] == "BLOCK"
    assert report["reasons"][0]["code"] == "REQUIRED_JOB_BOUND"
    narrowed = {
        "max_required_workflows": 64,
        "max_required_jobs": 64,
        "review_attestation": {"allowed_associations": ["OWNER"]},
    }
    report = evaluate(profile(), evidence(), context(), narrowed)
    assert report["reasons"][0]["code"] == "REVIEW_POLICY_BOUND"


def test_policy_contract_and_review_markers_match_runtime() -> None:
    from decision import DECISION_CONTRACT

    policy = json.loads((ROOT / "merge-gate" / "policy.v1.json").read_text())
    assert policy["decision_contract"] == DECISION_CONTRACT
    assert policy["review_attestation"]["marker_begin"] == POLICY_BEGIN
    assert policy["review_attestation"]["marker_end"] == POLICY_END


def test_advanced_pr_head_is_held_before_evidence_collection() -> None:
    class FakeClient:
        def get_json(self, _path: str, **_kwargs: Any) -> dict[str, Any]:
            return {
                "number": 7,
                "state": "open",
                "base": {
                    "ref": "main",
                    "sha": BASE,
                    "repo": {"full_name": REPO},
                },
                "head": {"sha": HEAD},
                "user": {"login": "altsun"},
                "draft": False,
            }

    try:
        collect_evidence(
            FakeClient(), REPO, 7, profile(), expected_head_sha=OLD
        )
    except EvidenceUnavailable as error:
        assert "advanced" in str(error)
    else:
        raise AssertionError("an advanced PR head must not be evaluated as current")


def test_error_paths_publish_terminal_hold_and_block_checks() -> None:
    import run as gate_run

    class FakeClient:
        def __init__(self) -> None:
            self.body: dict[str, Any] | None = None

        def post_json(self, _path: str, body: dict[str, Any]) -> None:
            self.body = body

    fake = FakeClient()
    assert gate_run._publish_error_check(
        fake, REPO, "agent-ops / quality-gate", HEAD, "HOLD", "unavailable", "a" * 40
    )
    assert fake.body is not None
    assert fake.body["conclusion"] == "action_required"
    assert fake.body["head_sha"] == HEAD


def test_consumer_check_requires_all_required_workflows(tmp_path: Path) -> None:
    workflows = tmp_path / ".github" / "workflows"
    gate_dir = tmp_path / ".github" / "merge-gate"
    workflows.mkdir(parents=True)
    gate_dir.mkdir(parents=True)
    ci = workflows / "ci.yml"
    ci.write_text("name: CI\n", encoding="utf-8")
    bridge = workflows / "merge-gate-trigger.yml"
    bridge_text = (
        "on:\n  workflow_run:\n    workflows: [\"CI\", \"Windows CI\"]\n"
        "jobs:\n  q:\n    uses: altsun/agent-ops/.github/workflows/merge-gate.yml@"
        + "a" * 40
        + "\n    with:\n      policy-revision: "
        + "a" * 40
        + "\n      head-sha: ${{ needs.resolve.outputs.head_sha }}\n"
    )
    bridge.write_text(bridge_text, encoding="utf-8")
    local = {
        "schema_version": 1,
        "repository": REPO,
        "required_jobs": [
            {"workflow_path": ".github/workflows/ci.yml", "name": "test"},
            {"workflow_path": ".github/workflows/ci.yml", "name": "windows"},
        ],
        "test_commands": ["npm test"],
    }
    canonical = {
        "schema_version": 1,
        "repository": REPO,
        "base_branch": "main",
        "enforcement_mode": "WORKFLOW_READY",
        "gate_check_name": "agent-ops / quality-gate",
        "required_workflows": [
            {
                "id": "ci",
                "workflow_id": 1,
                "name": "CI",
                "path": ".github/workflows/ci.yml",
                "file_sha256": hashlib.sha256(ci.read_bytes()).hexdigest(),
                "required_jobs": ["test"],
            },
            {
                "id": "windows-ci",
                "workflow_id": 2,
                "name": "Windows CI",
                "path": ".github/workflows/ci.yml",
                "file_sha256": hashlib.sha256(ci.read_bytes()).hexdigest(),
                "required_jobs": ["windows"],
            },
        ],
        "required_review": {
            "enabled": True,
            "allowed_associations": ["OWNER"],
            "allow_same_account_reviewer": True,
        },
        "advisory_workflows": [],
        "local_profile": {
            "path": ".github/merge-gate/profile.v1.json",
            "required": True,
        },
    }
    (gate_dir / "profile.v1.json").write_text(json.dumps(local), encoding="utf-8")
    canonical_path = gate_dir / "canonical-profile.v1.json"
    canonical_path.write_text(json.dumps(canonical), encoding="utf-8")
    assert consumer_check_main(
        ["--repo-root", str(tmp_path), "--canonical-profile", str(canonical_path)]
    ) == 0
    block_bridge = bridge_text.replace(
        '    workflows: ["CI", "Windows CI"]',
        '    workflows:\n      - "CI"\n      - "Windows CI"',
    )
    bridge.write_text(block_bridge, encoding="utf-8")
    assert consumer_check_main(
        ["--repo-root", str(tmp_path), "--canonical-profile", str(canonical_path)]
    ) == 0
    bridge.write_text(
        bridge_text.replace('["CI", "Windows CI"]', '["CI"]'), encoding="utf-8"
    )
    with pytest.raises(SystemExit):
        consumer_check_main(
            ["--repo-root", str(tmp_path), "--canonical-profile", str(canonical_path)]
        )
    bridge.write_text(
        bridge_text.replace(
            "      head-sha: ${{ needs.resolve.outputs.head_sha }}\n", ""
        ),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit):
        consumer_check_main(
            ["--repo-root", str(tmp_path), "--canonical-profile", str(canonical_path)]
        )
    decoy_head = bridge_text.replace(
        "      head-sha: ${{ needs.resolve.outputs.head_sha }}\n", ""
    ) + (
        "  decoy:\n"
        "    env:\n"
        "      head-sha: ${{ needs.resolve.outputs.head_sha }}\n"
    )
    bridge.write_text(decoy_head, encoding="utf-8")
    with pytest.raises(SystemExit):
        consumer_check_main(
            ["--repo-root", str(tmp_path), "--canonical-profile", str(canonical_path)]
        )
    decoy_workflows = bridge_text.replace('["CI", "Windows CI"]', '["CI"]') + (
        "  decoy:\n"
        "    env:\n"
        '      workflows: ["CI", "Windows CI"]\n'
    )
    bridge.write_text(decoy_workflows, encoding="utf-8")
    with pytest.raises(SystemExit):
        consumer_check_main(
            ["--repo-root", str(tmp_path), "--canonical-profile", str(canonical_path)]
        )
    bridge.write_text(
        bridge_text.replace(
            "      policy-revision: " + "a" * 40,
            "      policy-revision: " + "b" * 40,
        ),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit):
        consumer_check_main(
            ["--repo-root", str(tmp_path), "--canonical-profile", str(canonical_path)]
        )


REMOVE = object()


def _consumer_fixture(root: Path) -> tuple[dict[str, Any], Path]:
    workflows = root / ".github" / "workflows"
    gate_dir = root / ".github" / "merge-gate"
    workflows.mkdir(parents=True)
    gate_dir.mkdir(parents=True)
    ci = workflows / "ci.yml"
    ci.write_text("name: CI\n", encoding="utf-8")
    bridge = workflows / "merge-gate-trigger.yml"
    bridge.write_text(
        "on:\n  workflow_run:\n    workflows: [\"CI\", \"Windows CI\"]\n"
        "jobs:\n  q:\n    uses: altsun/agent-ops/.github/workflows/merge-gate.yml@"
        + "a" * 40
        + "\n    with:\n      policy-revision: "
        + "a" * 40
        + "\n      head-sha: ${{ needs.resolve.outputs.head_sha }}\n",
        encoding="utf-8",
    )
    local = {
        "schema_version": 1,
        "repository": REPO,
        "required_jobs": [
            {"workflow_path": ".github/workflows/ci.yml", "name": "test"},
            {"workflow_path": ".github/workflows/ci.yml", "name": "windows"},
        ],
        "test_commands": ["npm test"],
    }
    canonical = {
        "schema_version": 1,
        "repository": REPO,
        "base_branch": "main",
        "enforcement_mode": "WORKFLOW_READY",
        "gate_check_name": "agent-ops / quality-gate",
        "required_workflows": [
            {
                "id": "ci",
                "workflow_id": 1,
                "name": "CI",
                "path": ".github/workflows/ci.yml",
                "file_sha256": hashlib.sha256(ci.read_bytes()).hexdigest(),
                "required_jobs": ["test"],
            },
            {
                "id": "windows-ci",
                "workflow_id": 2,
                "name": "Windows CI",
                "path": ".github/workflows/ci.yml",
                "file_sha256": hashlib.sha256(ci.read_bytes()).hexdigest(),
                "required_jobs": ["windows"],
            },
        ],
        "required_review": {
            "enabled": True,
            "allowed_associations": ["OWNER"],
            "allow_same_account_reviewer": True,
        },
        "advisory_workflows": [],
        "local_profile": {
            "path": ".github/merge-gate/profile.v1.json",
            "required": True,
        },
    }
    (gate_dir / "profile.v1.json").write_text(json.dumps(local), encoding="utf-8")
    canonical_path = gate_dir / "canonical-profile.v1.json"
    canonical_path.write_text(json.dumps(canonical), encoding="utf-8")
    return canonical, canonical_path


def test_consumer_check_requires_readable_canonical_profile(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    canonical, canonical_path = _consumer_fixture(tmp_path)
    assert consumer_check_main(["--repo-root", str(tmp_path)]) == 0
    output = json.loads(capsys.readouterr().out)
    expected_digest = hashlib.sha256(
        json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    assert output["ok"] is True
    assert output["canonical_profile_sha256"] == expected_digest

    canonical_path.unlink()
    with pytest.raises(SystemExit) as exc:
        consumer_check_main(["--repo-root", str(tmp_path)])
    assert exc.value.code == 1
    assert "canonical profile is required" in capsys.readouterr().err

    missing = tmp_path / "missing.json"
    with pytest.raises(SystemExit) as exc:
        consumer_check_main(
            ["--repo-root", str(tmp_path), "--canonical-profile", str(missing)]
        )
    assert exc.value.code == 1
    assert "canonical profile is unreadable" in capsys.readouterr().err

    malformed = tmp_path / "malformed.json"
    malformed.write_text("{not-json", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        consumer_check_main(
            ["--repo-root", str(tmp_path), "--canonical-profile", str(malformed)]
        )
    assert exc.value.code == 1
    assert "canonical profile is unreadable" in capsys.readouterr().err


@pytest.mark.parametrize("bad_name", [REMOVE, None, "", 7])
def test_consumer_check_rejects_malformed_canonical_workflow_name(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    bad_name: Any,
) -> None:
    canonical, canonical_path = _consumer_fixture(tmp_path)
    if bad_name is REMOVE:
        del canonical["required_workflows"][0]["name"]
    else:
        canonical["required_workflows"][0]["name"] = bad_name
    canonical_path.write_text(json.dumps(canonical), encoding="utf-8")
    bridge = tmp_path / ".github" / "workflows" / "merge-gate-trigger.yml"
    bridge.write_text(
        bridge.read_text(encoding="utf-8").replace(
            '["CI", "Windows CI"]', '["Unrelated"]'
        ),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit) as exc:
        consumer_check_main(["--repo-root", str(tmp_path)])
    assert exc.value.code == 1
    assert "missing a non-empty string name" in capsys.readouterr().err


def test_consumer_check_rejects_malformed_canonical_job_entry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    canonical, canonical_path = _consumer_fixture(tmp_path)
    canonical["required_workflows"][0]["required_jobs"] = [{}]
    canonical_path.write_text(json.dumps(canonical), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        consumer_check_main(["--repo-root", str(tmp_path)])
    assert exc.value.code == 1
    assert "invalid identity or job list" in capsys.readouterr().err


def test_consumer_check_rejects_decoy_uses_outside_calling_job(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _consumer_fixture(tmp_path)
    bridge = tmp_path / ".github" / "workflows" / "merge-gate-trigger.yml"
    pin = "a" * 40
    bridge.write_text(
        bridge.read_text(encoding="utf-8").replace(
            "uses: altsun/agent-ops/.github/workflows/merge-gate.yml@" + pin,
            "uses: altsun/agent-ops/.github/workflows/merge-gate.yml@main",
        )
        + (
            "  decoy:\n"
            "    env:\n"
            "      uses: altsun/agent-ops/.github/workflows/merge-gate.yml@"
            + pin
            + "\n"
        ),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit) as exc:
        consumer_check_main(["--repo-root", str(tmp_path)])
    assert exc.value.code == 1
    assert "full-SHA reusable workflow pin" in capsys.readouterr().err


def test_consumer_check_rejects_decoy_policy_revision_outside_with(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _consumer_fixture(tmp_path)
    bridge = tmp_path / ".github" / "workflows" / "merge-gate-trigger.yml"
    pin = "a" * 40
    bridge.write_text(
        bridge.read_text(encoding="utf-8").replace(
            "      policy-revision: " + pin,
            "      policy-revision: " + "b" * 40,
        )
        + (
            "  decoy:\n"
            "    env:\n"
            "      policy-revision: " + pin + "\n"
        ),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit) as exc:
        consumer_check_main(["--repo-root", str(tmp_path)])
    assert exc.value.code == 1
    assert "bridge workflow pin and policy revision differ" in capsys.readouterr().err


@pytest.mark.parametrize("field", ["workflow_path", "name"])
@pytest.mark.parametrize("bad_value", [REMOVE, "", "   ", None, 7])
def test_consumer_check_rejects_malformed_local_job_identity(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    field: str,
    bad_value: Any,
) -> None:
    _consumer_fixture(tmp_path)
    profile = tmp_path / ".github" / "merge-gate" / "profile.v1.json"
    local = json.loads(profile.read_text(encoding="utf-8"))
    if bad_value is REMOVE:
        del local["required_jobs"][0][field]
    else:
        local["required_jobs"][0][field] = bad_value
    profile.write_text(json.dumps(local), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        consumer_check_main(["--repo-root", str(tmp_path)])
    assert exc.value.code == 1
    assert "local required job is missing workflow_path or name" in capsys.readouterr().err
