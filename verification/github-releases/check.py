"""Offline formal verification and controls for local GitHub Releases.

Bounded models, independent oracles, positive/negative controls, targeted
source mutants and loopback-only publication integration checks. No network,
GitHub, credentials, real tag, release or production access is used.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import http.server
import io
import itertools
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import threading
import types
import urllib.parse
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import fetch_ci_evidence  # noqa: E402
import prepare_provenance_inputs  # noqa: E402
import release_gate  # noqa: E402
import release_package  # noqa: E402
import release_publication  # noqa: E402

ASSET_NAMES = ("a.tar.gz", "b.json", "c.sha256")
ASSET_DIGESTS = ("1" * 64, "2" * 64, "3" * 64)
KNOWN_SHA256_ABC = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
GATE_WITNESSES = (
    "repository_exact",
    "checkout_exact",
    "version_exact",
    "tag_exact",
    "ci_present",
    "ci_identity",
    "ci_success",
    "provenance_present",
    "provenance_binding",
    "provenance_verified",
    "package_verified",
)
GATE_ORACLE = {name: True for name in GATE_WITNESSES}


class VerificationError(ValueError):
    pass


def require(condition: Any, message: str) -> None:
    if not condition:
        raise VerificationError(message)


def check_digest_known_answer(controls: dict[str, int]) -> None:
    require(release_package.sha256_hex(b"abc") == KNOWN_SHA256_ABC, "sha256 known-answer mismatch")
    controls["positive"] += 1
    print("PASS digest known answer: SHA-256('abc') matches published vector")


def workflow_policy_findings(source: str) -> list[str]:
    findings: list[str] = []
    text = source.replace("\r\n", "\n")
    if not text.startswith("name: release\n"):
        findings.append("workflow_name")
    if "on:\n  push:\n    tags: ['v*']\n" not in text:
        findings.append("tag_trigger")
    for forbidden in ("pull_request:", "workflow_run:", "workflow_dispatch:", "repository_dispatch:"):
        if forbidden in text:
            findings.append("unsafe_trigger:" + forbidden.rstrip(":"))
    if "\npermissions:\n  contents: read\n" not in text:
        findings.append("top_level_permissions")
    if text.count("permissions:") != 2:
        findings.append("permission_scope_count")
    if "    permissions:\n      contents: write\n      actions: read\n" not in text:
        findings.append("job_permissions")
    if "concurrency:\n  group: release-${{ github.repository }}-${{ github.ref }}\n  cancel-in-progress: false\n" not in text:
        findings.append("concurrency")
    if "if: github.repository == 'altsun/agent-ops'" not in text:
        findings.append("repository_guard")
    if "&& vars.AGENT_OPS_RELEASE_ENABLED == 'true'" not in text:
        findings.append("activation_job_guard")
    if '          RELEASE_ENABLED: ${{ vars.AGENT_OPS_RELEASE_ENABLED }}\n' not in text:
        findings.append("activation_env_binding")
    if '          [ "${RELEASE_ENABLED-}" = \'true\' ]\n' not in text:
        findings.append("activation_exact_shell_guard")
    actions = [line.strip() for line in text.split("\n") if line.strip().startswith("- uses:")]
    if not actions:
        findings.append("missing_action_pin")
    for line in actions:
        if not re.fullmatch(
            r"- uses: [A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+",
            line,
        ):
            findings.append("unpinned_action")
    expected_checkout = (
        "- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1"
    )
    if expected_checkout not in actions:
        findings.append("checkout_pin")
    if "          persist-credentials: false\n" not in text:
        findings.append("checkout_credentials")
    if "          fetch-depth: 0\n" not in text:
        findings.append("checkout_history")
    if "secrets." in text or "secrets:" in text:
        findings.append("forbidden_secrets")
    if "git push" in text or "--force" in text:
        findings.append("forbidden_push")
    for required in (
        "scripts/fetch_ci_evidence.py",
        "scripts/prepare_provenance_inputs.py",
        "verification/github-releases/check.py",
        "scripts/release_gate.py",
        "scripts/release_publication.py",
    ):
        if required not in text:
            findings.append("missing_step:" + required)
    if "GITHUB_TOKEN: ${{ github.token }}" not in text:
        findings.append("missing_github_token")
    return sorted(set(findings))


def check_workflow_controls(controls: dict[str, int]) -> dict[str, Any]:
    path = ROOT / ".github/workflows/release.yml"
    source = path.read_text(encoding="utf-8")
    require(workflow_policy_findings(source) == [], "workflow policy failed")
    release_gate_source = (ROOT / "scripts/release_gate.py").read_text(encoding="utf-8")
    require(
        '"verification/provenance/check.py"' in release_gate_source,
        "provenance checker is not reused",
    )
    ci_source = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    require("name: checks\n" in ci_source and "tags: ['**']\n" in ci_source, "tag CI reuse drift")
    require(
        release_gate.EXPECTED_WORKFLOW == "checks"
        and release_gate.EXPECTED_WORKFLOW_PATH == ".github/workflows/ci.yml",
        "tag CI identity drift",
    )
    controls["positive"] += 1
    mutations = (
        (
            "write-all-permissions",
            "permissions:\n  contents: read",
            "permissions: write-all",
        ),
        (
            "unpinned-checkout",
            "      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1",
            "      - uses: actions/checkout@v7",
        ),
        (
            "remove-actions-read",
            "      contents: write\n      actions: read\n",
            "      contents: write\n",
        ),
        (
            "persist-checkout-credentials",
            "          persist-credentials: false\n",
            "          persist-credentials: true\n",
        ),
        (
            "secret-reference",
            "        env:\n          GITHUB_TOKEN: ${{ github.token }}\n          REPOSITORY: ${{ github.repository }}\n        run: |\n          set -euo pipefail\n          python3 -B scripts/release_publication.py \\\n",
            "        env:\n          GITHUB_TOKEN: ${{ secrets.SYNTHETIC_TEST_TOKEN }}\n          REPOSITORY: ${{ github.repository }}\n        run: |\n          set -euo pipefail\n          python3 -B scripts/release_publication.py \\\n",
        ),
        (
            "broad-tag-trigger",
            "    tags: ['v*']\n",
            "    tags: ['**']\n",
        ),
        (
            "remove-activation-job-guard",
            " && vars.AGENT_OPS_RELEASE_ENABLED == 'true'",
            "",
        ),
        (
            "remove-activation-exact-shell-guard",
            '          [ "${RELEASE_ENABLED-}" = \'true\' ]\n',
            "",
        ),
        (
            "remove-gate-step",
            "          python3 -B scripts/release_gate.py \\\n",
            "          python3 -B scripts/no_gate.py \\\n",
        ),
    )
    reports: list[dict[str, Any]] = []
    for label, old, new in mutations:
        mutated = _mutate(source, old, new, "workflow-" + label)
        findings = workflow_policy_findings(mutated)
        require(bool(findings), f"surviving workflow mutation:{label}")
        reports.append({"name": label, "findings": findings})
    print(
        f"PASS workflow policy: pinned actions, least privilege, no secrets/push; "
        f"{len(mutations)}/{len(mutations)} mutants killed"
    )
    return {
        "actions": [line.strip() for line in source.split("\n") if line.strip().startswith("- uses:")],
        "mutants": reports,
        "mutants_killed": len(mutations),
        "mutants_survived": 0,
    }


def _load_module_from_source(name: str, source: str) -> types.ModuleType:
    module = types.ModuleType(name)
    module.__dict__["__file__"] = f"<{name}>"
    exec(compile(source, f"<{name}>", "exec"), module.__dict__)
    return module


def _mutate(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    require(count == 1, f"mutation_not_applied:{label}:{count}")
    return source.replace(old, new, 1)


def check_release_gate_model(controls: dict[str, int]) -> dict[str, Any]:
    require(tuple(release_gate.REQUIRED_GATES) == GATE_WITNESSES, "gate witness list drift")
    states = 0
    accepted = 0
    oracle_fp = 0
    oracle_fn = 0
    omitted_counterexamples = 0
    for values in itertools.product((False, True, None), repeat=len(GATE_WITNESSES)):
        states += 1
        facts = dict(zip(GATE_WITNESSES, values, strict=True))
        oracle = facts == GATE_ORACLE
        actual = release_gate.decide(facts) == "accept"
        if actual and not oracle:
            oracle_fp += 1
        if oracle and not actual:
            oracle_fn += 1
        if oracle:
            accepted += 1
        if not oracle and sum(1 for value in values if value is not True) == 1:
            omitted_counterexamples += 1
            require(actual is False, "omitted gate accepted")
    require(states == 3 ** len(GATE_WITNESSES), "gate state count")
    require(accepted == 1 and oracle_fp == 0 and oracle_fn == 0, "gate oracle mismatch")
    require(omitted_counterexamples == 2 * len(GATE_WITNESSES), "gate omitted counterexamples")
    controls["positive"] += 1

    source = (ROOT / "scripts/release_gate.py").read_text(encoding="utf-8")
    mutants = (
        (
            "accept-unknown",
            "return \"accept\" if all(gates.get(name) is True for name in REQUIRED_GATES) else \"reject\"",
            "return \"accept\" if all(gates.get(name) is not False for name in REQUIRED_GATES) else \"reject\"",
        ),
        (
            "always-accept",
            "return \"accept\" if all(gates.get(name) is True for name in REQUIRED_GATES) else \"reject\"",
            "return \"accept\"",
        ),
        (
            "skip-last-gate",
            "return \"accept\" if all(gates.get(name) is True for name in REQUIRED_GATES) else \"reject\"",
            "return \"accept\" if all(gates.get(name) is True for name in REQUIRED_GATES[:-1]) else \"reject\"",
        ),
        (
            "skip-ci-success",
            "return \"accept\" if all(gates.get(name) is True for name in REQUIRED_GATES) else \"reject\"",
            "return \"accept\" if all(gates.get(name) is True for name in REQUIRED_GATES if name != 'ci_success') else \"reject\"",
        ),
    )
    mutant_reports: list[dict[str, int | str]] = []
    for label, old, new in mutants:
        mutated_source = _mutate(source, old, new, label)
        module = _load_module_from_source("mutant_gate_" + label.replace("-", "_"), mutated_source)
        false_positives = 0
        false_negatives = 0
        for values in itertools.product((False, True, None), repeat=len(GATE_WITNESSES)):
            facts = dict(zip(GATE_WITNESSES, values, strict=True))
            oracle = facts == GATE_ORACLE
            actual = module.decide(facts) == "accept"
            if actual and not oracle:
                false_positives += 1
            if oracle and not actual:
                false_negatives += 1
        require(false_positives + false_negatives > 0, f"surviving mutation:{label}")
        mutant_reports.append(
            {"name": label, "false_positives": false_positives, "false_negatives": false_negatives}
        )
    print(
        f"PASS gate model: {states} ternary states, {accepted} accepted, "
        f"oracle FP={oracle_fp} FN={oracle_fn}, "
        f"{len(mutants)}/{len(mutants)} mutants killed"
    )
    return {
        "states": states,
        "accepted": accepted,
        "oracle_fp": oracle_fp,
        "oracle_fn": oracle_fn,
        "omitted_counterexamples": omitted_counterexamples,
        "mutants": mutant_reports,
        "mutants_killed": len(mutants),
        "mutants_survived": 0,
    }


def _publication_expected() -> dict[str, Any]:
    return {
        "tag": "v0.1.0",
        "commit": "a" * 40,
        "name": "agent-ops v0.1.0",
        "body": "synthetic body\n",
        "assets": [
            {"name": name, "sha256": digest, "size": index + 1}
            for index, (name, digest) in enumerate(zip(ASSET_NAMES[:2], ASSET_DIGESTS[:2], strict=True))
        ],
    }


def _publication_state(
    *,
    tag_ok: bool = True,
    target_ok: bool = True,
    name_ok: bool = True,
    body_ok: bool = True,
    prerelease_ok: bool = True,
    draft: bool = True,
    asset_states: tuple[str, ...] = ("missing", "missing"),
    extra: bool = False,
) -> dict[str, Any]:
    expected = _publication_expected()
    assets = []
    for item, state in zip(expected["assets"], asset_states, strict=True):
        if state == "missing":
            continue
        if state == "match":
            digest = "sha256:" + item["sha256"]
        elif state == "mismatch":
            digest = "sha256:" + "f" * 64
        elif state == "nodigest":
            digest = None
        else:
            raise VerificationError("unknown asset state")
        assets.append({"name": item["name"], "size": item["size"], "digest": digest, "state": "uploaded"})
    if extra:
        assets.append({"name": "unexpected.bin", "size": 1, "digest": "sha256:" + "e" * 64})
    return {
        "id": 7,
        "tag_name": expected["tag"] if tag_ok else "v9.9.9",
        "target_commitish": expected["commit"] if target_ok else "b" * 40,
        "name": expected["name"] if name_ok else "wrong name",
        "body": expected["body"] if body_ok else "wrong body",
        "draft": draft,
        "prerelease": False if prerelease_ok else True,
        "assets": assets,
        "upload_url": "https://uploads.github.com/synthetic{?name,label}",
    }


def _publication_oracle(state: dict[str, Any] | None, expected: dict[str, Any]) -> tuple[str, tuple[str, ...]]:
    names = tuple(sorted(item["name"] for item in expected["assets"]))
    if state is None:
        return "create", names
    if (
        state.get("tag_name") != expected["tag"]
        or state.get("target_commitish") != expected["commit"]
        or state.get("name") != expected["name"]
        or state.get("body") != expected["body"]
        or state.get("prerelease") is not False
    ):
        return "reject", ()
    assets = {asset["name"]: asset for asset in state.get("assets", [])}
    expected_assets = {item["name"]: item for item in expected["assets"]}
    if set(assets) - set(expected_assets):
        return "reject", ()
    for name, asset in assets.items():
        if name not in expected_assets:
            return "reject", ()
        if asset.get("digest") != "sha256:" + expected_assets[name]["sha256"] or asset.get("state") != "uploaded":
            return "reject", ()
        if type(asset.get("size")) is not int or asset["size"] != expected_assets[name]["size"]:
            return "reject", ()
    missing = tuple(sorted(set(names) - set(assets)))
    if state.get("draft") is True:
        return "resume", missing
    if missing:
        return "reject", ()
    return "noop", ()


def _publication_states() -> list[dict[str, Any] | None]:
    states: list[dict[str, Any] | None] = [None]
    for flags in itertools.product((False, True), repeat=6):
        tag_ok, target_ok, name_ok, body_ok, prerelease_ok, draft = flags
        for asset_states in itertools.product(("missing", "match", "mismatch", "nodigest"), repeat=2):
            for extra in (False, True):
                states.append(
                    _publication_state(
                        tag_ok=tag_ok,
                        target_ok=target_ok,
                        name_ok=name_ok,
                        body_ok=body_ok,
                        prerelease_ok=prerelease_ok,
                        draft=draft,
                        asset_states=asset_states,
                        extra=extra,
                    )
                )
    return states


def _apply_publication_plan(
    state: dict[str, Any] | None,
    plan: dict[str, Any],
    expected: dict[str, Any],
) -> dict[str, Any] | None:
    if plan["action"] in ("noop", "reject"):
        return state
    if plan["action"] == "create":
        require(state is None, "create from existing state")
        state = _publication_state(draft=True, asset_states=("missing", "missing"))
    require(state is not None, "resume without state")
    names = {asset["name"] for asset in state["assets"]}
    require(set(plan["upload"]) <= set(sorted(item["name"] for item in expected["assets"])),
            "plan uploads unknown asset")
    for name in plan["upload"]:
        require(name not in names, "plan overwrites existing asset")
        matching = next(item for item in expected["assets"] if item["name"] == name)
        state["assets"].append(
            {"name": name, "size": matching["size"], "digest": "sha256:" + matching["sha256"], "state": "uploaded"}
        )
    if plan["publish"]:
        state["draft"] = False
    return state


def _evaluate_publication_module(module: types.ModuleType, states: list[dict[str, Any] | None]) -> dict[str, int]:
    expected = _publication_expected()
    false_positive = 0
    false_negative = 0
    mismatches = 0
    transition_violations = 0
    for state in states:
        oracle_action, oracle_upload = _publication_oracle(state, expected)
        try:
            plan = module.plan_publication(state, expected)
        except Exception:
            mismatches += 1
            continue
        actual_action = plan.get("action")
        actual_upload = tuple(sorted(plan.get("upload", [])))
        if (actual_action, actual_upload) != (oracle_action, oracle_upload):
            mismatches += 1
        if actual_action != "reject" and oracle_action == "reject":
            false_positive += 1
        if actual_action == "reject" and oracle_action != "reject":
            false_negative += 1
        snapshot = json.loads(json.dumps(state)) if state is not None else None
        try:
            result = _apply_publication_plan(json.loads(json.dumps(state)) if state is not None else None,
                                             plan, expected)
        except Exception:
            transition_violations += 1
            continue
        if plan.get("action") == "reject":
            if snapshot != state:
                transition_violations += 1
        elif plan.get("action") == "noop":
            if snapshot != state:
                transition_violations += 1
            if oracle_action != "noop":
                transition_violations += 1
        else:
            require_ok = result is not None
            if not require_ok:
                transition_violations += 1
            else:
                final_action, final_upload = _publication_oracle(result, expected)
                if (final_action, final_upload) != ("noop", ()):
                    transition_violations += 1
                second = module.plan_publication(result, expected)
                if second.get("action") != "noop" or second.get("upload") != []:
                    transition_violations += 1
    return {
        "false_positive": false_positive,
        "false_negative": false_negative,
        "mismatches": mismatches,
        "transition_violations": transition_violations,
    }


def check_publication_model(controls: dict[str, int]) -> dict[str, Any]:
    require(tuple(release_gate.REQUIRED_GATES) == GATE_WITNESSES, "gate witness list drift")
    states = _publication_states()
    expected = _publication_expected()
    classes = {"create": 0, "resume": 0, "noop": 0, "reject": 0}
    oracle_fp = 0
    oracle_fn = 0
    omitted = 0
    for state in states:
        oracle_action, oracle_upload = _publication_oracle(state, expected)
        classes[oracle_action] += 1
        plan = release_publication.plan_publication(state, expected)
        if (plan["action"], tuple(sorted(plan["upload"]))) != (oracle_action, oracle_upload):
            if plan["action"] != "reject" and oracle_action == "reject":
                oracle_fp += 1
            elif plan["action"] == "reject" and oracle_action != "reject":
                oracle_fn += 1
            else:
                raise VerificationError("publication oracle action/upload mismatch")
        snapshot = json.loads(json.dumps(state)) if state is not None else None
        result = _apply_publication_plan(
            json.loads(json.dumps(state)) if state is not None else None, plan, expected
        )
        if plan["action"] == "reject":
            require(snapshot == state, "reject mutated state")
            omitted += 1
        elif plan["action"] == "noop":
            require(snapshot == state, "noop mutated state")
        else:
            require(result is not None, "published transition missing state")
            final_action, final_upload = _publication_oracle(result, expected)
            require((final_action, final_upload) == ("noop", ()), "accepted state not published exact")
            second = release_publication.plan_publication(result, expected)
            require(second["action"] == "noop" and second["upload"] == [], "publication not idempotent")
    require(oracle_fp == 0 and oracle_fn == 0, "publication oracle mismatch")
    require(all(count > 0 for count in classes.values()), "publication class unreachable")
    controls["positive"] += 1

    source = (ROOT / "scripts/release_publication.py").read_text(encoding="utf-8")
    mutants = (
        (
            "ignore-unexpected-asset",
            "    if unexpected:\n        return _reject(\"unexpected_asset\")",
            "    if False:\n        return _reject(\"unexpected_asset\")",
        ),
        (
            "ignore-asset-mismatch",
            "    if mismatch:\n        return _reject(\"asset_mismatch\")",
            "    if False:\n        return _reject(\"asset_mismatch\")",
        ),
        (
            "published-missing-uploadable",
            "    if missing:\n        return _reject(\"published_asset_missing\")",
            "    if missing:\n        return {\"action\": \"resume\", \"upload\": missing, \"publish\": True}",
        ),
        (
            "draft-treated-as-noop",
            "    if draft:\n        return {\n            \"action\": \"resume\",\n            \"upload\": missing,\n            \"publish\": True,\n        }",
            "    if draft:\n        return {\"action\": \"noop\", \"upload\": [], \"publish\": False}",
        ),
    )
    mutant_reports: list[dict[str, Any]] = []
    for label, old, new in mutants:
        mutated_source = _mutate(source, old, new, label)
        module = _load_module_from_source("mutant_publication_" + label.replace("-", "_"), mutated_source)
        evaluation = _evaluate_publication_module(module, states)
        require(
            evaluation["mismatches"] > 0 or evaluation["transition_violations"] > 0,
            f"surviving mutation:{label}",
        )
        mutant_reports.append({"name": label, **evaluation})
    print(
        f"PASS publication model: {len(states)} states, classes "
        f"create={classes['create']} resume={classes['resume']} noop={classes['noop']} "
        f"reject={classes['reject']}, oracle FP={oracle_fp} FN={oracle_fn}, "
        f"{len(mutants)}/{len(mutants)} mutants killed"
    )
    return {
        "states": len(states),
        "classes": classes,
        "oracle_fp": oracle_fp,
        "oracle_fn": oracle_fn,
        "rejected_states": omitted,
        "mutants": mutant_reports,
        "mutants_killed": len(mutants),
        "mutants_survived": 0,
    }


def _git_env() -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_NO_REPLACE_OBJECTS="1",
        GIT_ALLOW_PROTOCOL="",
        GIT_NO_LAZY_FETCH="1",
        GIT_TERMINAL_PROMPT="0",
        GIT_ATTR_NOSYSTEM="1",
        GIT_AUTHOR_DATE="2000-01-01T00:00:00Z",
        GIT_COMMITTER_DATE="2000-01-01T00:00:00Z",
    )
    return env


def _git(repo: Path, *args: str, binary: bool = False) -> bytes | str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        env=_git_env(),
        capture_output=True,
        timeout=30,
        check=False,
    )
    require(result.returncode == 0, f"fixture git failed: {args}: {result.stderr!r}")
    if binary:
        return result.stdout
    return result.stdout.decode("utf-8").strip()


def _base_files(version: str = "0.1.0") -> dict[str, bytes]:
    return {
        "pyproject.toml": (
            f"[project]\nname = \"agent-ops\"\nversion = \"{version}\"\n"
        ).encode("utf-8"),
        "package.json": (
            json.dumps({"name": "agent-ops", "version": version, "private": True}) + "\n"
        ).encode("utf-8"),
        ".github/workflows/ci.yml": _git(ROOT, "show", "HEAD:.github/workflows/ci.yml", binary=True),
        "LICENSE": _git(ROOT, "show", "HEAD:LICENSE", binary=True),
        "catalog/rules/core/coding.md": b"Synthetic coding rule.\n",
        "catalog/skills/fix-bug/SKILL.md": b"Synthetic fix-bug skill.\n",
        "catalog/profiles/default.yaml": b"rules: {}\nskills: {}\n",
        "config/defaults.yaml": b"rules: {}\nskills: {}\n",
        ".codex/hooks.json": b"{\"hooks\": {}}\n",
        ".githooks/pre-push": b"#!/bin/sh\nexit 0\n",
        "schemas/project-manifest.v1.schema.json": b"{\"type\": \"object\"}\n",
    }


def _make_repo(
    root: Path,
    *,
    version: str = "0.1.0",
    tag: str = "v0.1.0",
    annotated: bool = True,
    omit: set[str] | None = None,
    extra: dict[str, bytes] | None = None,
    overrides: dict[str, bytes] | None = None,
) -> dict[str, Any]:
    root.mkdir(parents=True)
    files = _base_files(version)
    for path in omit or set():
        files.pop(path, None)
    files.update(extra or {})
    files.update(overrides or {})
    for relative, content in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    _git(root, "init", "-q")
    for key, value in (
        ("user.name", "Synthetic"),
        ("user.email", "synthetic@example.invalid"),
        ("core.autocrlf", "false"),
    ):
        _git(root, "config", key, value)
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "synthetic release fixture")
    commit = str(_git(root, "rev-parse", "HEAD"))
    if annotated:
        _git(root, "tag", "-a", tag, "-m", "synthetic annotated tag")
    else:
        _git(root, "tag", tag)
    tag_object = str(_git(root, "rev-parse", f"refs/tags/{tag}"))
    return {"repo": root, "commit": commit, "tag": tag, "tag_object": tag_object}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _ci_evidence(commit: str, tag: str = "v0.1.0", **changes: Any) -> dict[str, Any]:
    value: dict[str, Any] = {
        "repository": "altsun/agent-ops",
        "workflow": "checks",
        "workflow_path": ".github/workflows/ci.yml",
        "event": "push",
        "head_sha": commit,
        "head_branch": tag,
        "run_id": 4242,
        "run_attempt": 1,
        "status": "completed",
        "conclusion": "success",
        "html_url": "https://github.com/altsun/agent-ops/actions/runs/4242",
    }
    value.update(changes)
    return value


def _provenance_record(fixture: dict[str, Any], archive: bytes, evidence: bytes) -> dict[str, Any]:
    return {
        "repository": "altsun/agent-ops",
        "tag": fixture["tag"],
        "commit": fixture["commit"],
        "tag_object": fixture["tag_object"],
        "source_sha256": _sha(archive),
        "evidence_sha256": _sha(evidence),
    }


def _export_archive(repo: Path, commit: str, path: Path) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(repo), "archive", "--format=tar", "--output=" + str(path), commit],
        env=_git_env(),
        capture_output=True,
        timeout=30,
        check=False,
    )
    require(result.returncode == 0 and path.is_file(), "fixture archive failed")
    return path.read_bytes()


def _expect_release_error(code: str, function: Callable[[], Any], *, prefix: bool = False) -> None:
    try:
        function()
    except release_package.ReleaseError as error:
        if prefix:
            require(error.code.startswith(code), f"expected {code}*, got {error.code}")
        else:
            require(error.code == code, f"expected {code}, got {error.code}")
        return
    raise VerificationError(f"expected rejection {code}, but accepted")


def check_package_controls(controls: dict[str, int], root: Path) -> dict[str, Any]:
    repo_dir = root / "package-positive"
    fixture = _make_repo(repo_dir)
    ci = _ci_evidence(fixture["commit"])
    provenance = _provenance_record(fixture, b"source", b"evidence")
    record_sha = _sha(b"record")

    def build(output: Path, **changes: Any) -> dict[str, Any]:
        args: dict[str, Any] = {
            "repo": fixture["repo"],
            "commit": fixture["commit"],
            "tag": fixture["tag"],
            "repository": "altsun/agent-ops",
            "output_dir": output,
            "ci_evidence": ci,
            "provenance_record": provenance,
            "provenance_record_sha256": record_sha,
        }
        args.update(changes)
        return release_package.build_package(**args)

    first = build(root / "out1")
    release_package.verify_package(first)
    sidecar = json.loads(Path(first["manifest"]).read_text(encoding="utf-8"))
    inner = first["inner_manifest"]
    require(sidecar["version"] == "0.1.0" and sidecar["commit"] == fixture["commit"], "manifest identity")
    require(sidecar["tag"] == fixture["tag"] and sidecar["repository"] == "altsun/agent-ops", "manifest tag/repo")
    require(sidecar["tag_object"] == fixture["tag_object"], "manifest tag object")
    require(sidecar["archive"]["sha256"] == first["archive_sha256"], "manifest archive hash")
    require(sidecar["archive"]["filename"] == "agent-ops-0.1.0.tar.gz", "manifest archive name")
    require(inner["evidence"]["ci"]["run_id"] == 4242, "manifest CI evidence")
    require(inner["evidence"]["provenance"]["record_sha256"] == record_sha, "manifest provenance evidence")
    roles = {item["role"] for item in inner["files"]}
    require(roles == {"rules", "skills", "hooks", "catalog", "manifest", "license"}, "manifest roles")
    require([item["path"] for item in inner["files"]] == sorted(item["path"] for item in inner["files"]),
            "manifest file order")
    for item in inner["files"]:
        content = (fixture["repo"] / item["path"]).read_bytes()
        require(item["sha256"] == _sha(content) and item["size"] == len(content), "manifest file hash")
    require("verification/provenance/check.py" not in {item["path"] for item in inner["files"]},
            "unallowlisted file packaged")
    second = build(root / "out2")
    require(Path(first["archive"]).read_bytes() == Path(second["archive"]).read_bytes(),
            "nondeterministic archive")
    require(Path(first["manifest"]).read_bytes() == Path(second["manifest"]).read_bytes(),
            "nondeterministic manifest")
    require(Path(first["checksum"]).read_bytes() == Path(second["checksum"]).read_bytes(),
            "nondeterministic checksum")
    (fixture["repo"] / "catalog/rules/core/coding.md").write_bytes(b"dirty local edit\n")
    after_dirty = release_package.collect_files(fixture["repo"], fixture["commit"])
    require(
        [(item["path"], item["sha256"]) for item in after_dirty]
        == [(item["path"], item["sha256"]) for item in inner["files"]],
        "working tree edit entered package",
    )
    controls["positive"] += 1

    missing_schema = _make_repo(
        root / "missing-schema", omit={"schemas/project-manifest.v1.schema.json"}
    )
    _expect_release_error(
        "missing_required_path:schemas/project-manifest.v1.schema.json",
        lambda: release_package.collect_metadata(
            missing_schema["repo"], missing_schema["commit"], missing_schema["tag"], "altsun/agent-ops"
        ),
    )
    controls["negative"] += 1

    missing_rules = _make_repo(
        root / "missing-rules", omit={"catalog/rules/core/coding.md", "catalog/profiles/default.yaml"}
    )
    _expect_release_error(
        "missing_group:rules",
        lambda: release_package.collect_metadata(
            missing_rules["repo"], missing_rules["commit"], missing_rules["tag"], "altsun/agent-ops"
        ),
    )
    controls["negative"] += 1

    for label, path in (
        ("rule", "catalog/rules/core/evil.txt"),
        ("skill", "catalog/skills/fix-bug/evil.exe"),
        ("profile", "catalog/profiles/evil.txt"),
    ):
        bad = _make_repo(root / f"unallowlisted-{label}", extra={path: b"bad\n"})
        _expect_release_error(
            f"unallowlisted_path:{path}",
            lambda bad=bad: release_package.collect_metadata(
                bad["repo"], bad["commit"], bad["tag"], "altsun/agent-ops"
            ),
        )
        controls["negative"] += 1

    lightweight = _make_repo(root / "lightweight", annotated=False)
    _expect_release_error(
        "annotated_tag_required",
        lambda: release_package.collect_metadata(
            lightweight["repo"], lightweight["commit"], lightweight["tag"], "altsun/agent-ops"
        ),
    )
    controls["negative"] += 1

    deleted_tag = _make_repo(root / "deleted-tag")
    _git(deleted_tag["repo"], "update-ref", "-d", "refs/tags/v0.1.0")
    _expect_release_error(
        "missing_tag",
        lambda: release_package.collect_metadata(
            deleted_tag["repo"], deleted_tag["commit"], deleted_tag["tag"], "altsun/agent-ops"
        ),
    )
    controls["negative"] += 1

    mismatched_header = _make_repo(root / "tag-header-mismatch")
    _git(mismatched_header["repo"], "tag", "-a", "other", "-m", "other tag")
    other_oid = str(_git(mismatched_header["repo"], "rev-parse", "refs/tags/other"))
    _git(mismatched_header["repo"], "update-ref", "refs/tags/v0.1.0", other_oid)
    _expect_release_error(
        "tag_binding_mismatch",
        lambda: release_package.collect_metadata(
            mismatched_header["repo"],
            mismatched_header["commit"],
            mismatched_header["tag"],
            "altsun/agent-ops",
        ),
    )
    controls["negative"] += 1

    nested_tag = _make_repo(root / "tag-nested")
    inner_oid = str(_git(nested_tag["repo"], "rev-parse", "refs/tags/v0.1.0"))
    _git(nested_tag["repo"], "tag", "-a", "outer", inner_oid, "-m", "nested tag")
    outer_oid = str(_git(nested_tag["repo"], "rev-parse", "refs/tags/outer"))
    _git(nested_tag["repo"], "update-ref", "refs/tags/v0.1.0", outer_oid)
    _expect_release_error(
        "tag_binding_mismatch",
        lambda: release_package.collect_metadata(
            nested_tag["repo"], nested_tag["commit"], nested_tag["tag"], "altsun/agent-ops"
        ),
    )
    controls["negative"] += 1

    _expect_release_error(
        "tag_version_mismatch",
        lambda: release_package.collect_metadata(
            fixture["repo"], fixture["commit"], "v0.1.1", "altsun/agent-ops"
        ),
    )
    controls["negative"] += 1

    for bad_commit in (fixture["commit"][:12], "A" * len(fixture["commit"]), "f" * len(fixture["commit"])):
        _expect_release_error(
            "invalid_commit" if len(bad_commit) != len(fixture["commit"]) or any(c.isupper() for c in bad_commit) else "commit_unavailable",
            lambda bad_commit=bad_commit: release_package.collect_metadata(
                fixture["repo"], bad_commit, fixture["tag"], "altsun/agent-ops"
            ),
        )
        controls["negative"] += 1

    bad_package_version = _make_repo(
        root / "bad-package-version",
        overrides={"package.json": b"{\"name\":\"agent-ops\",\"version\":\"0.1.1\"}\n"},
    )
    _expect_release_error(
        "package_version_mismatch",
        lambda: release_package.collect_metadata(
            bad_package_version["repo"],
            bad_package_version["commit"],
            bad_package_version["tag"],
            "altsun/agent-ops",
        ),
    )
    controls["negative"] += 1

    for bad_repository in ("not a repo", "../x", "a/.."):
        _expect_release_error(
            "invalid_repository",
            lambda bad_repository=bad_repository: release_package.collect_metadata(
                fixture["repo"], fixture["commit"], fixture["tag"], bad_repository
            ),
        )
        controls["negative"] += 1

    for field, value, code in (
        ("head_sha", "0" * 40, "ci_commit_mismatch"),
        ("head_branch", "v9.9.9", "ci_tag_mismatch"),
        ("conclusion", "failure", "ci_not_success"),
        ("status", "in_progress", "ci_not_completed"),
        ("run_id", 0, "invalid_ci_run_id"),
        ("html_url", "https://example.invalid/run", "invalid_ci_url"),
    ):
        _expect_release_error(
            code,
            lambda field=field, value=value: build(root / f"ci-bad-{field}", ci_evidence={**ci, field: value}),
        )
        controls["negative"] += 1
    _expect_release_error(
        "invalid_ci_evidence_fields",
        lambda: build(root / "ci-missing-field", ci_evidence={k: v for k, v in ci.items() if k != "run_id"}),
    )
    controls["negative"] += 1

    for field, value, code in (
        ("tag", "v9.9.9", "provenance_tag_mismatch"),
        ("commit", "0" * 40, "provenance_commit_mismatch"),
        ("tag_object", "0" * 40, "provenance_tag_object_mismatch"),
        ("source_sha256", "bad", "invalid_provenance_source_sha256"),
        ("evidence_sha256", "bad", "invalid_provenance_evidence_sha256"),
    ):
        _expect_release_error(
            code,
            lambda field=field, value=value: build(
                root / f"prov-bad-{field}", provenance_record={**provenance, field: value}
            ),
        )
        controls["negative"] += 1
    _expect_release_error(
        "invalid_provenance_record_fields",
        lambda: build(
            root / "prov-missing-field",
            provenance_record={k: v for k, v in provenance.items() if k != "tag_object"},
        ),
    )
    controls["negative"] += 1
    _expect_release_error(
        "invalid_provenance_record_sha256",
        lambda: build(root / "prov-bad-record-sha", provenance_record_sha256="bad"),
    )
    controls["negative"] += 1

    for tamper, code in (
        ("archive", "package_archive_hash_mismatch"),
        ("manifest", "package_manifest_hash_mismatch"),
        ("checksum", "package_checksum_hash_mismatch"),
    ):
        tamper_dir = root / f"tamper-{tamper}"
        tamper_dir.mkdir()
        tampered = dict(first)
        for key in ("archive", "manifest", "checksum"):
            source = Path(first[key])
            target = tamper_dir / source.name
            target.write_bytes(source.read_bytes())
            tampered[key] = target
        target = Path(tampered[tamper])
        target.write_bytes(target.read_bytes() + b"x")
        _expect_release_error(code, lambda tampered=tampered: release_package.verify_package(tampered))
        controls["negative"] += 1
    _expect_release_error(
        "package_manifest_identity_mismatch",
        lambda: release_package.verify_package({**first, "version": "9.9.9"}),
    )
    controls["negative"] += 1
    return {
        "version": first["version"],
        "files": len(inner["files"]),
    }


def _license_package_variant(first: dict[str, Any], output: Path, variant: str) -> dict[str, Any]:
    """Independent re-seal: no production package serializer or hash helper."""
    inner = json.loads(json.dumps(first["inner_manifest"]))
    license_item = next(item for item in inner["files"] if item["path"] == "LICENSE")
    if variant == "omitted":
        inner["files"].remove(license_item)
    elif variant == "duplicate-manifest":
        inner["files"].append(dict(license_item))
    elif variant == "wrong-role":
        license_item["role"] = "catalog"
    elif variant == "wrong-mode":
        license_item["mode"] = "0755"
    root = "agent-ops-" + first["version"]
    output.mkdir(parents=True)
    archive_path = output / Path(first["archive"]).name
    with tarfile.open(first["archive"], "r:gz") as source, tarfile.open(archive_path, "w:gz") as packed:
        for member in source.getmembers():
            notice = member.name == root + "/LICENSE"
            if notice and variant == "omitted":
                continue
            data = source.extractfile(member).read()
            if member.name == root + "/manifest.json":
                data = (json.dumps(inner, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()
                member.size = len(data)
            if notice and variant == "wrong-mode":
                member.mode = 0o755
            if notice and variant == "archive-mode-mismatch":
                member.mode = 0o755
            if notice and variant == "archive-byte-mismatch":
                data = bytes([data[0] ^ 1]) + data[1:]
            packed.addfile(member, io.BytesIO(data))
            if notice and variant == "duplicate-archive":
                packed.addfile(member, io.BytesIO(data))
    archive_bytes = archive_path.read_bytes()
    digest = hashlib.sha256(archive_bytes).hexdigest()
    sidecar = {**inner, "archive": {"filename": archive_path.name, "sha256": digest,
                                    "size": len(archive_bytes)}}
    manifest_path = output / Path(first["manifest"]).name
    manifest_path.write_bytes((json.dumps(sidecar, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode())
    checksum_path = output / Path(first["checksum"]).name
    checksum_path.write_bytes(f"{digest}  {archive_path.name}\n".encode("ascii"))
    return {**first, "archive": archive_path, "manifest": manifest_path, "checksum": checksum_path,
            "archive_sha256": digest, "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
            "checksum_sha256": hashlib.sha256(checksum_path.read_bytes()).hexdigest(), "inner_manifest": inner}


def check_license_controls(controls: dict[str, int], root: Path) -> dict[str, Any]:
    """Literal path/mode/role and independent exact committed byte oracle."""
    before = controls.copy()
    fixture = _make_repo(root / "licensed")
    license_bytes = _git(fixture["repo"], "show", "HEAD:LICENSE", binary=True)
    # The fixture includes the actual committed public notice, not an invented
    # license or an independently re-licensed work.
    require(license_bytes == _git(ROOT, "show", "HEAD:LICENSE", binary=True),
            "fixture notice differs from committed notice")
    first = release_package.build_package(
        fixture["repo"], fixture["commit"], fixture["tag"], "altsun/agent-ops",
        root / "license-out", ci_evidence=_ci_evidence(fixture["commit"]),
        provenance_record=_provenance_record(fixture, b"source", b"evidence"),
        provenance_record_sha256=_sha(b"record"),
    )
    release_package.verify_package(first)
    literal_paths = {"LICENSE", "catalog/rules/core/coding.md", "catalog/skills/fix-bug/SKILL.md",
                     "catalog/profiles/default.yaml", "config/defaults.yaml", ".codex/hooks.json",
                     ".githooks/pre-push", "schemas/project-manifest.v1.schema.json"}
    manifest = json.loads(Path(first["manifest"]).read_bytes())
    require({item["path"] for item in manifest["files"]} == literal_paths, "literal package paths")
    row = {"path": "LICENSE", "role": "license", "mode": "0644",
           "size": len(license_bytes), "sha256": hashlib.sha256(license_bytes).hexdigest()}
    for candidate in (manifest, first["inner_manifest"]):
        require([item for item in candidate["files"] if item["path"] == "LICENSE"] == [row],
                "exact one license in manifest")
    with tarfile.open(first["archive"], "r:gz") as packed:
        members = [member for member in packed.getmembers() if member.name == "agent-ops-0.1.0/LICENSE"]
        require(len(members) == 1 and members[0].mode == 0o644
                and packed.extractfile(members[0]).read() == license_bytes,
                "exact committed notice in archive")
    controls["positive"] += 1
    (fixture["repo"] / "LICENSE").write_bytes(b"dirty uncommitted notice\n")
    (fixture["repo"] / "LICENSE.txt").write_bytes(b"unrelated untracked file\n")
    actual = release_package.collect_files(fixture["repo"], fixture["commit"])
    require([x["content"] for x in actual if x["path"] == "LICENSE"] == [license_bytes]
            and {x["path"] for x in actual} == literal_paths, "dirty notice changed immutable package")
    controls["positive"] += 1

    missing = _make_repo(root / "missing-license", omit={"LICENSE"}, extra={"LICENSE.txt": license_bytes})
    _expect_release_error("missing_required_path:LICENSE",
                          lambda: release_package.collect_files(missing["repo"], missing["commit"]))
    controls["negative"] += 1
    empty = _make_repo(root / "empty-license", overrides={"LICENSE": b""})
    _expect_release_error("empty_file:LICENSE",
                          lambda: release_package.collect_files(empty["repo"], empty["commit"]))
    controls["negative"] += 1
    executable = _make_repo(root / "executable-license")
    _git(executable["repo"], "update-index", "--chmod=+x", "LICENSE")
    _git(executable["repo"], "commit", "-q", "-m", "invalid executable notice")
    exec_commit = _git(executable["repo"], "rev-parse", "HEAD")
    _expect_release_error("invalid_license_mode",
                          lambda: release_package.collect_files(executable["repo"], exec_commit))
    controls["negative"] += 1
    for variant, reason in (
        ("omitted", "package_license_count_mismatch"),
        ("duplicate-manifest", "package_license_count_mismatch"),
        ("wrong-role", "package_license_metadata_mismatch"),
        ("wrong-mode", "package_license_metadata_mismatch"),
        ("archive-mode-mismatch", "package_file_mode_mismatch"),
        ("archive-byte-mismatch", "package_file_hash_mismatch"),
        ("duplicate-archive", "package_archive_duplicate_member"),
    ):
        altered = _license_package_variant(first, root / variant, variant)
        _expect_release_error(reason, lambda altered=altered: release_package.verify_package(altered))
        controls["negative"] += 1
    return {"positive": controls["positive"] - before["positive"],
            "negative": controls["negative"] - before["negative"],
            "paths": len(literal_paths), "license_sha256": row["sha256"], "license_bytes": row["size"]}


def _run_record(commit: str, **changes: Any) -> dict[str, Any]:
    value: dict[str, Any] = {
        "id": 4242,
        "run_attempt": 1,
        "name": "checks",
        "path": ".github/workflows/ci.yml",
        "event": "push",
        "head_sha": commit,
        "head_branch": "v0.1.0",
        "repository": {"full_name": "altsun/agent-ops", "id": 1450053763},
        "head_repository": {"full_name": "altsun/agent-ops", "id": 1450053763},
        "status": "completed",
        "conclusion": "success",
        "html_url": "https://github.com/altsun/agent-ops/actions/runs/4242",
    }
    value.update(changes)
    return value


def check_ci_controls(controls: dict[str, int], root: Path) -> None:
    commit = "a" * 40
    expected = {
        "repository": "altsun/agent-ops",
        "workflow": "checks",
        "workflow_path": ".github/workflows/ci.yml",
        "event": "push",
        "head_sha": commit,
        "head_branch": "v0.1.0",
        "run_id": 4242,
        "run_attempt": 1,
        "status": "completed",
        "conclusion": "success",
        "html_url": "https://github.com/altsun/agent-ops/actions/runs/4242",
    }
    actual = fetch_ci_evidence.select_ci_evidence(
        [_run_record(commit)], "altsun/agent-ops", "v0.1.0", commit
    )
    require(actual == expected, "CI evidence acceptable mismatch")
    for suffix in ("@v0.1.0", "@refs/tags/v0.1.0"):
        actual = fetch_ci_evidence.select_ci_evidence(
            [_run_record(commit, path=".github/workflows/ci.yml" + suffix)],
            "altsun/agent-ops", "v0.1.0", commit,
        )
        require(actual == expected, "CI exact tag path suffix")
        controls["positive"] += 1
    controls["positive"] += 1

    negative_cases = [
        ("ci_missing", [], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_invalid_response", "not-list", "altsun/agent-ops", "v0.1.0", commit),
        ("ci_missing", [_run_record(commit, head_branch="main")], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_missing", [_run_record(commit, name="other")], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_missing", [_run_record(commit, path=".github/workflows/other.yml")], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_missing", [_run_record(commit, path=".github/workflows/ci.yml@main")], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_repository_mismatch", [_run_record(commit, head_repository={"full_name": "other/repo"})], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_repository_mismatch", [_run_record(commit, repository=None)], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_duplicate_run_attempt", [_run_record(commit), _run_record(commit, conclusion="failure")], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_query_mismatch", [_run_record(commit, event="pull_request")], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_query_mismatch", [_run_record(commit, head_sha="b" * 40)], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_pending", [_run_record(commit, status="in_progress")], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_pending", [_run_record(commit, status="queued")], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_invalid_status", [_run_record(commit, status="mystery")], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_not_success:failure", [_run_record(commit, conclusion="failure")], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_not_success:cancelled", [_run_record(commit, conclusion="cancelled")], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_invalid_conclusion", [_run_record(commit, conclusion=None)], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_invalid_conclusion", [_run_record(commit, conclusion="")], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_invalid_run_id", [_run_record(commit, id=0)], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_invalid_run_id", [_run_record(commit, id=True)], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_invalid_run_attempt", [_run_record(commit, run_attempt=0)], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_invalid_url", [_run_record(commit, html_url="https://github.com/other/repo/actions/runs/4242")], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_invalid_url", [_run_record(commit, html_url="")], "altsun/agent-ops", "v0.1.0", commit),
        ("ci_invalid_response", [None], "altsun/agent-ops", "v0.1.0", commit),
        ("invalid_commit", [_run_record(commit)], "altsun/agent-ops", "v0.1.0", "short"),
        ("invalid_commit", [_run_record(commit)], "altsun/agent-ops", "v0.1.0", "G" * 40),
        ("invalid_tag", [_run_record(commit)], "altsun/agent-ops", "0.1.0", commit),
        ("invalid_repository", [_run_record(commit)], "bad repo", "v0.1.0", commit),
        ("invalid_repository", [_run_record(commit)], "../x", "v0.1.0", commit),
    ]
    for code, runs, repository, tag, sha in negative_cases:
        try:
            fetch_ci_evidence.select_ci_evidence(runs, repository, tag, sha)
        except fetch_ci_evidence.CiEvidenceError as error:
            require(error.code == code, f"expected CI rejection {code}, got {error.code}")
            controls["negative"] += 1
            continue
        raise VerificationError(f"expected CI rejection {code}, but accepted")
    # Latest failed tag run must not fall back to an older success.
    runs = [
        _run_record(commit, id=4000, conclusion="success"),
        _run_record(commit, id=4001, conclusion="failure"),
    ]
    try:
        fetch_ci_evidence.select_ci_evidence(runs, "altsun/agent-ops", "v0.1.0", commit)
    except fetch_ci_evidence.CiEvidenceError as error:
        require(error.code == "ci_not_success:failure", "latest-failure fallback")
        controls["negative"] += 1
    else:
        raise VerificationError("latest failure fell back to earlier success")

    original_client = fetch_ci_evidence.GitHubRunsClient

    class FakeRunsClient:
        def __init__(self, runs: list[dict[str, Any]]) -> None:
            self.runs = runs

        def list_runs(self, repository: str, commit: str) -> list[dict[str, Any]]:
            return self.runs

    class SequenceRunsClient:
        def __init__(self, batches: list[list[dict[str, Any]]]) -> None:
            self.batches = list(batches)

        def list_runs(self, repository: str, commit: str) -> list[dict[str, Any]]:
            if len(self.batches) > 1:
                return self.batches.pop(0)
            return self.batches[0]

    def fetch_with(
        runs: list[dict[str, Any]],
        timeout: float = 0.0,
        poll_seconds: float = 0.0,
    ) -> dict[str, Any]:
        return fetch_ci_evidence.fetch_ci_evidence(
            repository="altsun/agent-ops",
            tag="v0.1.0",
            commit=commit,
            token="synthetic",
            api_url="https://api.github.com",
            timeout_seconds=timeout,
            poll_seconds=poll_seconds,
        )

    try:
        fetch_ci_evidence.GitHubRunsClient = lambda api_url, token: FakeRunsClient([_run_record(commit)])  # type: ignore[assignment]
        require(fetch_with([])["run_id"] == 4242, "fetch success")
        controls["positive"] += 1
        fetch_ci_evidence.GitHubRunsClient = lambda api_url, token: SequenceRunsClient(
            [[], [], [_run_record(commit)]]
        )  # type: ignore[assignment]
        require(fetch_with([], timeout=1.0)["run_id"] == 4242, "fetch delayed run")
        controls["positive"] += 1
        fetch_ci_evidence.GitHubRunsClient = lambda api_url, token: FakeRunsClient([])  # type: ignore[assignment]
        try:
            fetch_with([], timeout=0.0)
        except fetch_ci_evidence.CiEvidenceError as error:
            require(error.code == "ci_timeout", "fetch missing timeout")
            controls["negative"] += 1
        else:
            raise VerificationError("fetch missing accepted")
        fetch_ci_evidence.GitHubRunsClient = lambda api_url, token: FakeRunsClient([_run_record(commit, status="in_progress")])  # type: ignore[assignment]
        try:
            fetch_with([], timeout=0.0)
        except fetch_ci_evidence.CiEvidenceError as error:
            require(error.code == "ci_timeout", "fetch timeout")
            controls["negative"] += 1
        else:
            raise VerificationError("fetch timeout accepted")
        fetch_ci_evidence.GitHubRunsClient = lambda api_url, token: FakeRunsClient([_run_record(commit, conclusion="failure")])  # type: ignore[assignment]
        try:
            fetch_with([])
        except fetch_ci_evidence.CiEvidenceError as error:
            require(error.code == "ci_not_success:failure", "fetch failure")
            controls["negative"] += 1
        else:
            raise VerificationError("fetch failure accepted")
    finally:
        fetch_ci_evidence.GitHubRunsClient = original_client  # type: ignore[assignment]

    for bad_api_url in (
        "http://api.example.invalid",
        "https://api.example.invalid",
        "https://api.github.com:443",
        "https://user:pass@api.github.com",
        "https://api.github.com?query=1",
    ):
        try:
            fetch_ci_evidence.GitHubRunsClient(bad_api_url, "synthetic")
        except fetch_ci_evidence.CiEvidenceError as error:
            require(error.code == "invalid_api_url", "fetch invalid API URL")
            controls["negative"] += 1
        else:
            raise VerificationError("invalid fetch API URL accepted")

    try:
        fetch_ci_evidence.fetch_ci_evidence(
            repository="../x",
            tag="v0.1.0",
            commit=commit,
            token="synthetic",
            timeout_seconds=0.0,
            poll_seconds=0.0,
        )
    except fetch_ci_evidence.CiEvidenceError as error:
        require(error.code == "invalid_repository", "fetch invalid repository")
        controls["negative"] += 1
    else:
        raise VerificationError("invalid fetch repository accepted")

    redirect_hits: list[str] = []

    class RedirectHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def do_GET(self) -> None:  # noqa: N802
            redirect_hits.append(self.path)
            self.send_response(302)
            self.send_header("Location", "/redirect-target")
            self.send_header("Content-Length", "0")
            self.end_headers()

    redirect_server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), RedirectHandler)
    redirect_thread = threading.Thread(
        target=redirect_server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
    )
    redirect_thread.start()
    try:
        host, port = redirect_server.server_address[:2]
        client = fetch_ci_evidence.GitHubRunsClient(f"http://{host}:{port}", "synthetic")
        try:
            client.list_runs("altsun/agent-ops", commit)
        except fetch_ci_evidence.CiEvidenceError as error:
            require(error.code == "ci_api_http_302", "fetch redirect rejection")
            require(len(redirect_hits) == 1, "fetch redirect target contacted")
            require(not any("/redirect-target" in hit for hit in redirect_hits), "fetch followed redirect")
            controls["negative"] += 1
        else:
            raise VerificationError("fetch redirect accepted")
    finally:
        redirect_server.shutdown()
        redirect_server.server_close()
        redirect_thread.join(timeout=10)

    # Provenance input materialization preserves exact bytes and rejects bad config.
    signers = b"release ssh-ed25519 AAAA synthetic\n"
    record = b'{"synthetic":true}\n'
    paths = prepare_provenance_inputs.materialize(
        root / "inputs",
        base64.b64encode(signers).decode("ascii"),
        base64.b64encode(record).decode("ascii"),
    )
    require(paths[0].read_bytes() == signers and paths[1].read_bytes() == record, "input decoding")
    controls["positive"] += 1
    for signers_b64, record_b64 in (
        ("", base64.b64encode(record).decode("ascii")),
        (base64.b64encode(signers).decode("ascii"), ""),
        ("not-base64!", base64.b64encode(record).decode("ascii")),
        (base64.b64encode(signers).decode("ascii"), "not-base64!"),
    ):
        try:
            prepare_provenance_inputs.materialize(
                root / "bad-inputs", signers_b64, record_b64
            )
        except release_package.ReleaseError:
            controls["negative"] += 1
        else:
            raise VerificationError("invalid provenance input accepted")


STUB_CHECKER = '''import argparse, hashlib, json, sys
from pathlib import Path
p = argparse.ArgumentParser()
for name in ("repo", "tag", "commit", "signers", "archive", "evidence", "expected"):
    p.add_argument("--" + name, required=True)
a = p.parse_args()
record = json.loads(Path(a.expected).read_text(encoding="utf-8"))
sha = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
if (record.get("repository") != a.repo or record.get("tag") != a.tag
        or record.get("commit") != a.commit
        or record.get("source_sha256") != sha(a.archive)
        or record.get("evidence_sha256") != sha(a.evidence)
        or not Path(a.signers).read_bytes()):
    sys.exit(1)
sys.exit(0)
'''


def _prepare_gate_case(
    root: Path,
    *,
    real_provenance: bool = False,
    token: bool = True,
    ci_override: bytes | None = None,
) -> dict[str, Path | str]:
    repo = root / "repo"
    checker = STUB_CHECKER if not real_provenance else (
        ROOT / "verification/provenance/check.py"
    ).read_text(encoding="utf-8")
    extra = {"verification/provenance/check.py": checker.encode("utf-8")}
    if ci_override is not None:
        extra[".github/workflows/ci.yml"] = ci_override
    fixture = _make_repo(repo, extra=extra)
    tokens = root / "ci-evidence.json"
    expected = root / "provenance.json"
    signers = root / "allowed_signers"
    archive = root / "source.tar"
    evidence = root / "evidence.json"
    archive_bytes = _export_archive(fixture["repo"], fixture["commit"], archive)
    evidence_bytes = b'{"synthetic_formal_evidence":true}\n'
    evidence.write_bytes(evidence_bytes)
    record = _provenance_record(fixture, archive_bytes, evidence_bytes)
    expected.write_text(
        json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    tokens.write_text(json.dumps(_ci_evidence(fixture["commit"]), sort_keys=True), encoding="utf-8")
    signers.write_text("release ssh-ed25519 AAAA synthetic\n", encoding="utf-8")
    fixture.update(
        {
            "ci": tokens,
            "expected": expected,
            "signers": signers,
            "archive": archive,
            "evidence": evidence,
            "output": root / "out",
        }
    )
    return fixture


def _gate_args(case: dict[str, Any], **changes: Any) -> dict[str, Any]:
    args: dict[str, Any] = {
        "repo_root": case["repo"],
        "repository": "altsun/agent-ops",
        "tag": case["tag"],
        "commit": case["commit"],
        "ci_evidence_path": case["ci"],
        "expected_path": case["expected"],
        "signers_path": case["signers"],
        "archive_path": case["archive"],
        "evidence_path": case["evidence"],
        "output_dir": case["output"],
    }
    args.update(changes)
    return args


def check_gate_controls(controls: dict[str, int], root: Path) -> dict[str, Any]:
    case = _prepare_gate_case(root / "gate-positive")
    result = release_gate.run_gate(**_gate_args(case))
    require(result["gate"] == "accept" and result["version"] == "0.1.0", "gate positive result")
    require(Path(result["archive"]).is_file() and Path(result["manifest"]).is_file(), "gate outputs")
    require(Path(result["release_plan"]).is_file(), "release plan missing")
    plan = json.loads(Path(result["release_plan"]).read_text(encoding="utf-8"))
    require(plan["tag"] == "v0.1.0" and plan["commit"] == case["commit"], "plan identity")
    require(len(plan["assets"]) == 3, "plan assets")
    controls["positive"] += 1

    def expect_gate(code: str, base: dict[str, Any], **changes: Any) -> None:
        _expect_release_error(code, lambda: release_gate.run_gate(**_gate_args(base, **changes)))
        controls["negative"] += 1

    expect_gate("repository_mismatch", case, repository="other/repo")
    stale_head = _prepare_gate_case(root / "gate-stale-head")
    _git(Path(stale_head["repo"]), "commit", "--allow-empty", "-q", "-m", "newer commit")
    expect_gate("head_commit_mismatch", stale_head)
    expect_gate("missing_ci_evidence", case, ci_evidence_path=root / "absent-ci.json")
    different_ci = _prepare_gate_case(
        root / "gate-unreviewed-ci", ci_override=b"name: checks\non: [push]\n"
    )
    expect_gate("ci_trigger_source_unreviewed", different_ci)

    ci_bad = root / "ci-bad.json"
    for changes, expected_code in (
        ({"conclusion": "failure"}, "ci_not_success"),
        ({"status": "in_progress"}, "ci_not_completed"),
        ({"head_sha": "0" * 40}, "ci_commit_mismatch"),
        ({"head_branch": "main"}, "ci_tag_mismatch"),
        ({"repository": "other/repo"}, "ci_repository_mismatch"),
        ({"html_url": "https://example.invalid/run"}, "invalid_ci_url"),
    ):
        ci = _ci_evidence(str(case["commit"]), **changes)
        ci_bad.write_text(json.dumps(ci), encoding="utf-8")
        expect_gate(expected_code, case, ci_evidence_path=ci_bad)

    expect_gate("missing_provenance_record", case, expected_path=root / "absent.json")
    expect_gate("missing_provenance_signers", case, signers_path=root / "absent-signers")
    expect_gate("missing_source_archive", case, archive_path=root / "absent.tar")
    expect_gate("missing_evidence", case, evidence_path=root / "absent-evidence")

    tampered = root / "tampered.tar"
    tampered.write_bytes(Path(case["archive"]).read_bytes() + b"x")
    expect_gate("provenance_source_mismatch", case, archive_path=tampered)
    tampered_evidence = root / "tampered-evidence.json"
    tampered_evidence.write_bytes(Path(case["evidence"]).read_bytes() + b"x")
    expect_gate("provenance_evidence_mismatch", case, evidence_path=tampered_evidence)
    wrong_expected = root / "wrong-provenance.json"
    record = json.loads(Path(case["expected"]).read_text(encoding="utf-8"))
    wrong_expected.write_text(
        json.dumps({**record, "tag": "v9.9.9"}, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    expect_gate("provenance_tag_mismatch", case, expected_path=wrong_expected)
    expect_gate("tag_version_mismatch", case, tag="v0.1.1")

    dirty = Path(case["repo"]) / "catalog/rules/core/dirty.md"
    dirty.write_text("untracked\n", encoding="utf-8")
    expect_gate("checkout_dirty", case)
    dirty.unlink()

    # The actual production provenance checker rejects an unsigned synthetic tag.
    real_case = _prepare_gate_case(root / "gate-real-provenance", real_provenance=True)
    _expect_release_error(
        "provenance_check_failed",
        lambda: release_gate.run_gate(**_gate_args(real_case)),
        prefix=True,
    )
    controls["negative"] += 1
    return {"release_plan_assets": len(plan["assets"])}


class FakeGitHubState:
    def __init__(self) -> None:
        self.releases: dict[str, dict[str, Any]] = {}
        self.extra_releases: list[dict[str, Any]] = []
        self.redirect_list = False
        self.next_id = 1
        self.tag_oid = "b" * 40
        self.tag_type = "tag"
        self.replace_after_create = False
        self.replace_after_upload = False
        self.tag_moves_after_upload = False
        self.release_pages = None
        self.ci_pages = None
        self.ci_totals = None
        self.pagination_fault = None
        self.requests: list[tuple[str, str]] = []

    def writes(self) -> list[tuple[str, str]]:
        return [(method, path) for method, path in self.requests if method != "GET"]

    def all_releases(self) -> list[dict[str, Any]]:
        return [*self.releases.values(), *self.extra_releases]

class FakeGitHubHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send(self, status: int, value: Any, link: str | None = None) -> None:
        data = json.dumps(value, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        if link is not None:
            # The synthetic server echoes request pagination data into Link.
            self.send_header("Link", link.replace("\r", "").replace("\n", ""))
        self.end_headers()
        self.wfile.write(data)

    def _body(self, *, max_bytes: int | None = None) -> bytes:
        length = int(self.headers.get("Content-Length", "0"))
        if max_bytes is not None:
            require(0 <= length <= max_bytes, "synthetic_upload_length")
        data = self.rfile.read(length)
        if max_bytes is not None:
            require(len(data) == length, "synthetic_upload_truncated")
        return data

    def _link(self, parsed, page, pages, state):
        if page + 1 not in pages:
            return None
        host, port = self.server.server_address[:2]
        query = urllib.parse.parse_qs(parsed.query)
        query["page"] = [str(page + 1)]
        if state.pagination_fault == "loop":
            query["page"] = [str(page)]
        if state.pagination_fault == "query":
            query["per_page"] = ["99"]
        path = parsed.path if state.pagination_fault != "path" else "/unexpected"
        host_url = f"http://{host}:{port}" if state.pagination_fault != "host" else "https://invalid.example"
        value = f'<{host_url}{path}?{urllib.parse.urlencode(query, doseq=True)}>; rel="next"'
        if state.pagination_fault == "duplicate":
            value += ", " + value
        return value

    def do_GET(self) -> None:  # noqa: N802
        state: FakeGitHubState = self.server.state  # type: ignore[attr-defined]
        parsed = urllib.parse.urlparse(self.path)
        state.requests.append(("GET", parsed.path))
        if parsed.path == "/repos/altsun/agent-ops/git/ref/tags/v0.1.0":
            if state.tag_oid is None:
                self._send(404, {"message": "not found"})
            else:
                self._send(200, {"ref": "refs/tags/v0.1.0",
                    "object": {"type": state.tag_type, "sha": state.tag_oid}})
            return
        if parsed.path == "/repos/altsun/agent-ops/actions/runs" and state.ci_pages is not None:
            page = int(urllib.parse.parse_qs(parsed.query).get("page", ["1"])[0])
            self._send(200, {"total_count": state.ci_totals[page],
                            "workflow_runs": state.ci_pages[page]},
                       self._link(parsed, page, state.ci_pages, state))
            return
        if parsed.path == "/repos/altsun/agent-ops/releases":
            if state.redirect_list:
                host, port = self.server.server_address[:2]
                self.send_response(302)
                self.send_header("Location", f"http://{host}:{port}/redirect-target")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            query = urllib.parse.parse_qs(parsed.query)
            try:
                page = int(query.get("page", ["1"])[0])
                per_page = int(query.get("per_page", ["30"])[0])
            except (TypeError, ValueError):
                self._send(400, {"message": "bad pagination"})
                return
            if page < 1 or per_page < 1 or per_page > 100:
                self._send(400, {"message": "bad pagination"})
                return
            if state.release_pages is not None:
                self._send(200, state.release_pages[page],
                           self._link(parsed, page, state.release_pages, state))
                return
            releases = state.all_releases()
            start = (page - 1) * per_page
            pages = dict.fromkeys(range(1, (len(releases) + per_page - 1) // per_page + 1))
            self._send(200, releases[start:start + per_page],
                       self._link(parsed, page, pages, state))
            return
        prefix = "/repos/altsun/agent-ops/releases/tags/"
        if parsed.path.startswith(prefix):
            tag = urllib.parse.unquote(parsed.path[len(prefix):])
            release = state.releases.get(tag)
            if release is None or release.get("draft") is True:
                self._send(404, {"message": "not found"})
            else:
                self._send(200, release)
            return
        self._send(404, {"message": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        state: FakeGitHubState = self.server.state  # type: ignore[attr-defined]
        parsed = urllib.parse.urlparse(self.path)
        state.requests.append(("POST", parsed.path))
        if parsed.path == "/repos/altsun/agent-ops/releases":
            payload = json.loads(self._body().decode("utf-8"))
            tag = payload.get("tag_name")
            if any(item.get("tag_name") == tag for item in state.all_releases()):
                self._send(422, {"message": "already exists"})
                return
            release_id = state.next_id
            state.next_id += 1
            host, port = self.server.server_address[:2]
            release = {
                "id": release_id,
                "tag_name": tag,
                "target_commitish": payload.get("target_commitish"),
                "name": payload.get("name"),
                "body": payload.get("body"),
                "draft": payload.get("draft"),
                "prerelease": payload.get("prerelease"),
                "upload_url": f"http://{host}:{port}/repos/altsun/agent-ops/releases/{release_id}/assets{{?name,label}}",
                "assets": [],
            }
            state.releases[tag] = release
            if state.replace_after_create:
                state.releases[tag] = {**release, "id": release_id + 1}
            self._send(201, release)
            return
        if re.fullmatch(r"/repos/altsun/agent-ops/releases/[0-9]+/assets", parsed.path):
            # A valid synthetic POST is fully framed before any response, including
            # early 404/422. Otherwise the HTTP/1.1 mock can close with unread bytes.
            data = self._body(max_bytes=1024 * 1024)
            release_id = int(parsed.path.split("/")[-2])
            query = urllib.parse.parse_qs(parsed.query)
            name = query.get("name", [""])[0]
            release = next(
                (item for item in state.releases.values() if item["id"] == release_id), None
            )
            if release is None:
                self._send(404, {"message": "not found"})
                return
            if any(asset["name"] == name for asset in release["assets"]):
                self._send(422, {"message": "asset exists"})
                return
            release["assets"].append(
                {"name": name, "size": len(data), "digest": "sha256:" + _sha(data), "state": "uploaded"}
            )
            if state.replace_after_upload:
                state.releases[release["tag_name"]] = {**release, "id": release_id + 1}
            if state.tag_moves_after_upload:
                state.tag_oid = "c" * 40
            self._send(201, {"name": name, "size": len(data)})
            return
        self._send(404, {"message": "not found"})

    def do_PATCH(self) -> None:  # noqa: N802
        state: FakeGitHubState = self.server.state  # type: ignore[attr-defined]
        parsed = urllib.parse.urlparse(self.path)
        state.requests.append(("PATCH", parsed.path))
        prefix = "/repos/altsun/agent-ops/releases/"
        if parsed.path.startswith(prefix):
            release_id = int(parsed.path[len(prefix):])
            payload = json.loads(self._body().decode("utf-8"))
            release = next(
                (item for item in state.releases.values() if item["id"] == release_id), None
            )
            if release is None:
                self._send(404, {"message": "not found"})
                return
            if payload.get("draft") is False:
                release["draft"] = False
            self._send(200, release)
            return
        self._send(404, {"message": "not found"})

    def do_DELETE(self) -> None:  # noqa: N802
        state: FakeGitHubState = self.server.state  # type: ignore[attr-defined]
        state.requests.append(("DELETE", urllib.parse.urlparse(self.path).path))
        self._send(405, {"message": "method not allowed"})

    def do_PUT(self) -> None:  # noqa: N802
        state: FakeGitHubState = self.server.state  # type: ignore[attr-defined]
        state.requests.append(("PUT", urllib.parse.urlparse(self.path).path))
        self._send(405, {"message": "method not allowed"})


class FakeGitHubServer:
    def __init__(self) -> None:
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeGitHubHandler)
        self.server.state = FakeGitHubState()  # type: ignore[attr-defined]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def state(self) -> FakeGitHubState:
        return self.server.state  # type: ignore[attr-defined,no-any-return]

    @property
    def url(self) -> str:
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}"

    def __enter__(self) -> "FakeGitHubServer":
        self.thread = threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.05},
            daemon=True,
        )
        self.thread.start()
        return self

    def __exit__(self, *args: Any) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=10)


def _http_plan(root: Path) -> tuple[dict[str, Any], Path]:
    asset_dir = root / "assets"
    asset_dir.mkdir(parents=True, exist_ok=True)
    assets = []
    contents = {
        "agent-ops-0.1.0.tar.gz": b"asset-a",
        "agent-ops-0.1.0.manifest.json": b"asset-b",
        "agent-ops-0.1.0.tar.gz.sha256": b"asset-c",
    }
    for name in sorted(contents):
        data = contents[name]
        (asset_dir / name).write_bytes(data)
        assets.append({"name": name, "sha256": _sha(data), "size": len(data)})
    plan = {
        "schema_version": 1,
        "repository": "altsun/agent-ops",
        "tag": "v0.1.0",
        "commit": "a" * 40,
        "tag_object": "b" * 40,
        "name": "agent-ops v0.1.0",
        "body": "synthetic release body\n",
        "assets": assets,
    }
    return plan, asset_dir


def _published_remote(plan: dict[str, Any], *, draft: bool = False) -> dict[str, Any]:
    return {
        "id": 1,
        "tag_name": plan["tag"],
        "target_commitish": plan["commit"],
        "name": plan["name"],
        "body": plan["body"],
        "draft": draft,
        "prerelease": False,
        "upload_url": "http://127.0.0.1/repos/altsun/agent-ops/releases/1/assets{?name,label}",
        "assets": [
            {
                "name": item["name"],
                "size": item["size"],
                "digest": "sha256:" + item["sha256"],
                "state": "uploaded",
            }
            for item in plan["assets"]
        ],
    }


def check_publication_http_controls(controls: dict[str, int], root: Path) -> dict[str, int]:
    positive_start = controls["positive"]
    negative_start = controls["negative"]
    plan, asset_dir = _http_plan(root / "http-create")
    with FakeGitHubServer() as fake:
        client = release_publication.GitHubReleaseClient(
            "altsun/agent-ops", "synthetic-token", fake.url
        )
        first = release_publication.publish_release(client, plan, asset_dir)
        require(first["result"] == "published" and first["uploaded"] == sorted(asset_dir_files(plan)),
                "create publish")
        final = fake.state.releases.get(plan["tag"])
        require(final is not None and final["draft"] is False, "create final state")
        require({a["name"] for a in final["assets"]} == {a["name"] for a in plan["assets"]},
                "create final assets")
        controls["positive"] += 1
        before = json.dumps(fake.state.releases, sort_keys=True)
        fake.state.requests.clear()
        second = release_publication.publish_release(client, plan, asset_dir)
        require(second["result"] == "noop" and second["uploaded"] == [], "rerun noop")
        require(fake.state.writes() == [], "rerun wrote remote state")
        require(json.dumps(fake.state.releases, sort_keys=True) == before, "rerun changed state")
        require(not any(method in ("DELETE", "PUT") for method, _ in fake.state.requests),
                "destructive method used")
        controls["positive"] += 1

    plan, asset_dir = _http_plan(root / "http-resume")
    with FakeGitHubServer() as fake:
        draft = _published_remote(plan, draft=True)
        draft["upload_url"] = fake.url + "/repos/altsun/agent-ops/releases/1/assets{?name,label}"
        draft["assets"] = draft["assets"][:1]
        fake.state.releases[plan["tag"]] = draft
        client = release_publication.GitHubReleaseClient(
            "altsun/agent-ops", "synthetic-token", fake.url
        )
        result = release_publication.publish_release(client, plan, asset_dir)
        expected_upload = sorted(a["name"] for a in plan["assets"])[1:]
        require(result["result"] == "published" and result["uploaded"] == expected_upload,
                "resume upload set")
        require(fake.state.releases[plan["tag"]]["draft"] is False, "resume final draft")
        require(fake.state.writes().count(("POST", "/repos/altsun/agent-ops/releases/1/assets")) == 2, "resume upload count")
        controls["positive"] += 1

    plan, asset_dir = _http_plan(root / "http-noop")
    with FakeGitHubServer() as fake:
        fake.state.releases[plan["tag"]] = _published_remote(plan, draft=False)
        client = release_publication.GitHubReleaseClient(
            "altsun/agent-ops", "synthetic-token", fake.url
        )
        result = release_publication.publish_release(client, plan, asset_dir)
        require(result["result"] == "noop" and fake.state.writes() == [], "published noop")
        controls["positive"] += 1

    negative_scenarios = (
        ("unexpected_asset", "draft-extra"),
        ("asset_mismatch", "draft-mismatch"),
        ("published_asset_missing", "published-missing"),
        ("body_mismatch", "published-body"),
        ("asset_mismatch", "starter-asset"),
    )
    for expected_reason, label in negative_scenarios:
        plan, asset_dir = _http_plan(root / f"http-{label}")
        with FakeGitHubServer() as fake:
            if label == "draft-extra":
                remote = _published_remote(plan, draft=True)
                remote["assets"].append(
                    {"name": "extra.bin", "size": 1, "digest": "sha256:" + "e" * 64}
                )
                fake.state.releases[plan["tag"]] = remote
            elif label == "draft-mismatch":
                remote = _published_remote(plan, draft=True)
                remote["assets"][0]["digest"] = "sha256:" + "f" * 64
                fake.state.releases[plan["tag"]] = remote
            elif label == "starter-asset":
                remote = _published_remote(plan, draft=True)
                remote["assets"][0]["state"] = "starter"
                fake.state.releases[plan["tag"]] = remote
            elif label == "published-missing":
                remote = _published_remote(plan, draft=False)
                remote["assets"] = remote["assets"][:2]
                fake.state.releases[plan["tag"]] = remote
            else:
                remote = _published_remote(plan, draft=False)
                remote["body"] = "different body\n"
                fake.state.releases[plan["tag"]] = remote
            before = json.dumps(fake.state.releases, sort_keys=True)
            client = release_publication.GitHubReleaseClient(
                "altsun/agent-ops", "synthetic-token", fake.url
            )
            try:
                release_publication.publish_release(client, plan, asset_dir)
            except release_publication.PublicationError as error:
                require(error.reason == expected_reason, f"{label} reason {error.reason}")
                require(fake.state.writes() == [], f"{label} performed writes")
                require(json.dumps(fake.state.releases, sort_keys=True) == before,
                        f"{label} mutated state")
                controls["negative"] += 1
            else:
                raise VerificationError(f"{label} accepted")

    plan, asset_dir = _http_plan(root / "http-local-mismatch")
    (asset_dir / "agent-ops-0.1.0.tar.gz").write_bytes(b"asset-z")
    with FakeGitHubServer() as fake:
        client = release_publication.GitHubReleaseClient(
            "altsun/agent-ops", "synthetic-token", fake.url
        )
        try:
            release_publication.publish_release(client, plan, asset_dir)
        except release_publication.PublicationError as error:
            require(error.reason == "local_asset_digest_mismatch", "local mismatch reason")
            require(fake.state.requests == [], "local mismatch contacted API")
            controls["negative"] += 1
        else:
            raise VerificationError("local digest mismatch accepted")

    try:
        release_publication.GitHubReleaseClient("altsun/agent-ops", "", "https://api.github.com")
    except release_publication.PublicationError as error:
        require(error.reason == "missing_github_token", "missing token reason")
        controls["negative"] += 1
    else:
        raise VerificationError("missing token accepted")

    for bad_repository in ("../x", "a/..", "not a repo"):
        try:
            release_publication.GitHubReleaseClient(
                bad_repository, "synthetic-token", "https://api.github.com"
            )
        except release_publication.PublicationError as error:
            require(error.reason == "invalid_repository", "publication invalid repository")
            controls["negative"] += 1
        else:
            raise VerificationError("invalid publication repository accepted")

    plan, asset_dir = _http_plan(root / "http-duplicate")
    with FakeGitHubServer() as fake:
        primary = _published_remote(plan, draft=False)
        duplicate = _published_remote(plan, draft=False)
        duplicate["id"] = 2
        fake.state.releases[plan["tag"]] = primary
        fake.state.extra_releases.append(duplicate)
        before = json.dumps(
            [fake.state.releases, fake.state.extra_releases], sort_keys=True
        )
        client = release_publication.GitHubReleaseClient(
            "altsun/agent-ops", "synthetic-token", fake.url
        )
        try:
            release_publication.publish_release(client, plan, asset_dir)
        except release_publication.PublicationError as error:
            require(error.reason == "duplicate_release_for_tag", "duplicate reason")
            require(fake.state.writes() == [], "duplicate performed writes")
            require(
                json.dumps([fake.state.releases, fake.state.extra_releases], sort_keys=True)
                == before,
                "duplicate mutated state",
            )
            controls["negative"] += 1
        else:
            raise VerificationError("duplicate release accepted")

    plan, asset_dir = _http_plan(root / "http-upload-host")
    with FakeGitHubServer() as fake:
        remote = _published_remote(plan, draft=True)
        remote["upload_url"] = "https://evil.example/upload/1{?name,label}"
        fake.state.releases[plan["tag"]] = remote
        client = release_publication.GitHubReleaseClient(
            "altsun/agent-ops", "synthetic-token", fake.url
        )
        try:
            release_publication.publish_release(client, plan, asset_dir)
        except release_publication.PublicationError as error:
            require(error.reason == "invalid_upload_url", "upload host reason")
            require(fake.state.writes() == [], "upload host performed writes")
            controls["negative"] += 1
        else:
            raise VerificationError("invalid upload host accepted")

    plan, asset_dir = _http_plan(root / "http-races")
    for label, change, expected_reason, expected_writes in (
        ("missing-tag", {"tag_oid": None}, "api_http_404", 0),
        ("tag-drift", {"tag_oid": "c" * 40}, "remote_tag_mismatch", 0),
        ("lightweight-tag", {"tag_type": "commit"}, "remote_tag_mismatch", 0),
        ("replacement-after-create", {"replace_after_create": True}, "release_identity_changed", 1),
        ("replacement-after-upload", {"replace_after_upload": True}, "release_identity_changed", 2),
        ("tag-moves-after-upload", {"tag_moves_after_upload": True}, "remote_tag_mismatch", 2),
    ):
        with FakeGitHubServer() as fake:
            for key, value in change.items():
                setattr(fake.state, key, value)
            client = release_publication.GitHubReleaseClient(
                "altsun/agent-ops", "synthetic-token", fake.url
            )
            try:
                release_publication.publish_release(client, plan, asset_dir)
            except release_publication.PublicationError as error:
                require(error.reason == expected_reason, f"{label}: {error.reason}")
                require(len(fake.state.writes()) == expected_writes, f"{label}: unexpected writes")
                require(not any(method == "PATCH" for method, _ in fake.state.writes()), label)
                controls["negative"] += 1
            else:
                raise VerificationError(label)
    for bad_suffix in (
        "/repos/other/repo/releases/1/assets{?name,label}",
        "/repos/altsun/agent-ops/releases/2/assets{?name,label}",
    ):
        with FakeGitHubServer() as fake:
            remote = _published_remote(plan, draft=True)
            remote["upload_url"] = fake.url + bad_suffix
            fake.state.releases[plan["tag"]] = remote
            client = release_publication.GitHubReleaseClient("altsun/agent-ops", "synthetic-token", fake.url)
            try:
                release_publication.publish_release(client, plan, asset_dir)
            except release_publication.PublicationError as error:
                require(error.reason == "invalid_upload_url" and not fake.state.writes(), "wrong upload identity")
                controls["negative"] += 1
            else:
                raise VerificationError("wrong upload identity accepted")
    for bad_url in ("https://evil.example", "https://api.github.com:443"):
        try:
            release_publication.GitHubReleaseClient("altsun/agent-ops", "synthetic-token", bad_url)
        except release_publication.PublicationError as error:
            require(error.reason == "invalid_api_url", "external API token host")
            controls["negative"] += 1
        else:
            raise VerificationError("external API host accepted")

    plan, asset_dir = _http_plan(root / "http-redirect")
    with FakeGitHubServer() as fake:
        fake.state.redirect_list = True
        client = release_publication.GitHubReleaseClient(
            "altsun/agent-ops", "synthetic-token", fake.url
        )
        try:
            release_publication.publish_release(client, plan, asset_dir)
        except release_publication.PublicationError as error:
            require(error.reason == "api_http_302", "publication redirect reason")
            require(fake.state.writes() == [], "publication redirect writes")
            require(
                not any(path == "/redirect-target" for _, path in fake.state.requests),
                "publication followed redirect",
            )
            controls["negative"] += 1
        else:
            raise VerificationError("publication redirect accepted")

    for label, changes, expected_reason in (
        ("repository", {"repository": "other/repo"}, "repository_mismatch"),
        ("schema", {"schema_version": 2}, "invalid_release_plan"),
    ):
        plan, asset_dir = _http_plan(root / f"http-plan-{label}")
        bad_plan = {**plan, **changes}
        with FakeGitHubServer() as fake:
            client = release_publication.GitHubReleaseClient(
                "altsun/agent-ops", "synthetic-token", fake.url
            )
            try:
                release_publication.publish_release(client, bad_plan, asset_dir)
            except release_publication.PublicationError as error:
                require(error.reason == expected_reason, f"plan {label} reason")
                require(fake.state.requests == [], f"plan {label} contacted API")
                controls["negative"] += 1
            else:
                raise VerificationError(f"invalid plan {label} accepted")

    return {
        "http_positive": controls["positive"] - positive_start,
        "http_negative": controls["negative"] - negative_start,
    }


def check_pagination_controls(controls: dict[str, int], root: Path) -> dict[str, Any]:
    before = controls.copy()
    plan, asset_dir = _http_plan(root / "pagination")
    exact = _published_remote(plan, draft=False)
    other = {**exact, "id": 2, "tag_name": "v9.9.9"}
    with FakeGitHubServer() as fake:
        fake.state.release_pages = {1: [other], 2: [exact]}
        client = release_publication.GitHubReleaseClient("altsun/agent-ops", "synthetic-token", fake.url)
        require(release_publication.publish_release(client, plan, asset_dir)["result"] == "noop",
                "short page with next lost existing release")
        require(not fake.state.writes(), "pagination no-op wrote")
        controls["positive"] += 1
    for label, pages, fault, reason in (
        ("duplicate-id", {1:[other],2:[other]}, None, "duplicate_release_id"),
        ("empty-next", {1:[],2:[exact]}, None, "invalid_pagination_link"),
        *((x,{1:[other],2:[exact]},x,"invalid_pagination_link")
          for x in ("host","loop","path","query","duplicate")),
        ("page-cap", {i:[{**other,"id":i}] for i in range(1,12)}, None, "api_pagination_limit"),
    ):
        with FakeGitHubServer() as fake:
            fake.state.release_pages = pages
            fake.state.pagination_fault = fault
            client = release_publication.GitHubReleaseClient("altsun/agent-ops", "synthetic-token", fake.url)
            try:
                release_publication.publish_release(client, plan, asset_dir)
            except release_publication.PublicationError as error:
                require(error.reason == reason and not fake.state.writes(), "release pagination " + label)
                controls["negative"] += 1
            else:
                raise VerificationError("release pagination accepted " + label)
    commit = "a"*40
    one = _run_record(commit,id=1)
    two = _run_record(commit,id=2)
    with FakeGitHubServer() as fake:
        fake.state.ci_pages = {1:[one],2:[two]}
        fake.state.ci_totals = {1:2,2:2}
        client = fetch_ci_evidence.GitHubRunsClient(fake.url,"synthetic")
        require(client.list_runs("altsun/agent-ops",commit)==[one,two], "CI short-page continuation")
        controls["positive"] += 1
    for label,pages,totals,fault,reason in (
        ("duplicate-id",{1:[one],2:[one]},{1:2,2:2},None,"ci_duplicate_run_id"),
        ("total-drift",{1:[one],2:[two]},{1:2,2:3},None,"ci_pagination_total_mismatch"),
        ("short-terminal",{1:[one]},{1:2},None,"ci_pagination_total_mismatch"),
        ("empty-next",{1:[],2:[two]},{1:1,2:1},None,"ci_pagination_total_mismatch"),
        *((x,{1:[one],2:[two]},{1:2,2:2},x,"ci_invalid_pagination_link")
          for x in ("host","loop","path","query","duplicate")),
        ("page-cap",{i:[_run_record(commit,id=i)] for i in range(1,12)},
         {i:11 for i in range(1,12)},None,"ci_pagination_limit"),
    ):
        with FakeGitHubServer() as fake:
            fake.state.ci_pages = pages
            fake.state.ci_totals = totals
            fake.state.pagination_fault = fault
            client = fetch_ci_evidence.GitHubRunsClient(fake.url,"synthetic")
            try:
                client.list_runs("altsun/agent-ops",commit)
            except fetch_ci_evidence.CiEvidenceError as error:
                require(error.code == reason, "CI pagination " + label + ":" + error.code)
                controls["negative"] += 1
            else:
                raise VerificationError("CI pagination accepted " + label)
    from release_http import checked_next
    require(checked_next(
        '<https://api.github.com/repositories/1450053763/releases?per_page=100&page=2>; rel="next"',
        "https://api.github.com/repos/altsun/agent-ops/releases?per_page=100&page=1",1),
        "numeric reference route")
    controls["positive"] += 1
    return {"positive":controls["positive"]-before["positive"],
            "negative":controls["negative"]-before["negative"]}


def check_census_controls(controls: dict[str, int], root: Path) -> dict[str, Any]:
    """Literal independent witnesses against the actual HTTP census/executor."""
    before = controls.copy()
    plan, asset_dir = _http_plan(root / "census")
    exact = _published_remote(plan, draft=False)
    # Other fully identified releases are not the target; tags need not use v.
    with FakeGitHubServer() as fake:
        fake.state.releases[plan["tag"]] = exact
        fake.state.release_pages = {1: [{**exact, "id": 2, "tag_name": "legacy/stable",
                                        "draft": True}, exact]}
        client = release_publication.GitHubReleaseClient("altsun/agent-ops", "synthetic-token", fake.url)
        require(release_publication.publish_release(client, plan, asset_dir)["result"] == "noop",
                "known unrelated release withheld exact no-op")
        require(not fake.state.writes(), "known unrelated release wrote")
        controls["positive"] += 1
    missing = object()
    release_cases = (
        ("tag_name", missing, "invalid_release_tag"),
        ("tag_name", None, "invalid_release_tag"),
        ("tag_name", 4, "invalid_release_tag"),
        ("tag_name", "", "invalid_release_tag"),
        ("tag_name", " ", "invalid_release_tag"),
        ("tag_name", "a..b", "invalid_release_tag"),
        ("draft", missing, "invalid_release_draft"),
        ("draft", None, "invalid_release_draft"),
        ("draft", 1, "invalid_release_draft"),
        ("draft", "false", "invalid_release_draft"),
    )
    for field, value, reason in release_cases:
        row = {**exact, "id": 2, "tag_name": "legacy/stable"}
        if value is missing:
            del row[field]
        else:
            row[field] = value
        with FakeGitHubServer() as fake:
            fake.state.releases[plan["tag"]] = exact
            # A terminal page may be structurally complete yet unclassifiable.
            fake.state.release_pages = {1: [row]}
            client = release_publication.GitHubReleaseClient("altsun/agent-ops", "synthetic-token", fake.url)
            try:
                release_publication.publish_release(client, plan, asset_dir)
            except release_publication.PublicationError as error:
                require(error.reason == reason and not fake.state.writes(), "release census " + field)
                controls["negative"] += 1
            else:
                raise VerificationError("release census accepted " + field)

    commit = "a" * 40
    older = _run_record(commit)
    newer = _run_record(commit, id=4243, status="in_progress", conclusion=None,
                        html_url="https://github.com/altsun/agent-ops/actions/runs/4243")
    # A fully witnessed unrelated run, even newer and pending, must not mask
    # the exact tag workflow. Literal expected identity is deliberately fixed.
    with FakeGitHubServer() as fake:
        fake.state.ci_pages = {1: [older], 2: [{**newer, "name": "Other Checks",
                "path": ".github/workflows/other.yaml@refs/heads/main", "head_branch": "main"}]}
        fake.state.ci_totals = {1: 2, 2: 2}
        result = fetch_ci_evidence.fetch_ci_evidence(repository="altsun/agent-ops", tag="v0.1.0",
            commit=commit, token="synthetic", api_url=fake.url, timeout_seconds=0)
        require(result["run_id"] == 4242 and result["run_attempt"] == 1, "CI known unrelated witness")
        require(not fake.state.writes(), "CI census wrote")
        controls["positive"] += 1
    ci_cases = (
        ("name", missing, "ci_invalid_workflow_name"),
        ("name", None, "ci_invalid_workflow_name"),
        ("name", "", "ci_invalid_workflow_name"),
        ("name", 1, "ci_invalid_workflow_name"),
        ("path", missing, "ci_invalid_workflow_path"),
        ("path", None, "ci_invalid_workflow_path"),
        ("path", 1, "ci_invalid_workflow_path"),
        ("path", ".github/workflows/ci.yml@", "ci_invalid_workflow_path"),
        ("path", "", "ci_invalid_workflow_path"),
        ("event", missing, "ci_query_mismatch"),
        ("event", "pull_request", "ci_query_mismatch"),
        ("head_sha", missing, "ci_query_mismatch"),
        ("head_sha", "b" * 40, "ci_query_mismatch"),
        ("head_branch", missing, "ci_invalid_head_branch"),
        ("head_branch", None, "ci_invalid_head_branch"),
        ("head_branch", " ", "ci_invalid_head_branch"),
        ("repository", missing, "ci_repository_mismatch"),
        ("repository", {"full_name": "altsun/agent-ops"}, "ci_invalid_repository_id"),
        ("repository", {"full_name": "altsun/agent-ops", "id": True}, "ci_invalid_repository_id"),
        ("repository", {"full_name": "altsun/agent-ops", "id": 2}, "ci_repository_mismatch"),
        ("head_repository", missing, "ci_repository_mismatch"),
        ("head_repository", {"full_name": "altsun/agent-ops", "id": None}, "ci_invalid_repository_id"),
        ("head_repository", {"full_name": "other/repo", "id": 1450053763}, "ci_repository_mismatch"),
        ("id", missing, "ci_invalid_run_id"),
        ("run_attempt", missing, "ci_invalid_run_attempt"),
        ("run_attempt", True, "ci_invalid_run_attempt"),
    )
    for field, value, reason in ci_cases:
        row = dict(newer)
        if value is missing:
            del row[field]
        else:
            row[field] = value
        with FakeGitHubServer() as fake:
            fake.state.ci_pages = {1: [older], 2: [row]}
            fake.state.ci_totals = {1: 2, 2: 2}
            try:
                fetch_ci_evidence.fetch_ci_evidence(repository="altsun/agent-ops", tag="v0.1.0",
                    commit=commit, token="synthetic", api_url=fake.url, timeout_seconds=0)
            except fetch_ci_evidence.CiEvidenceError as error:
                require(error.code == reason and not fake.state.writes(),
                        "CI census " + field + ":" + error.code)
                controls["negative"] += 1
            else:
                raise VerificationError("CI census accepted " + field)
    return {"positive": controls["positive"] - before["positive"],
            "negative": controls["negative"] - before["negative"]}


def check_regression_mutants(controls: dict[str, int], root: Path) -> dict[str, Any]:
    reports: list[dict[str, Any]] = []

    package_source = (ROOT / "scripts/release_package.py").read_text(encoding="utf-8")
    package_mutant = _load_module_from_source(
        "mutant_package_tag_binding",
        _mutate(
            package_source,
            '    require(isinstance(tag_body, str) and tag_body.startswith(expected_header), "tag_binding_mismatch")\n',
            '    if False:\n        require(isinstance(tag_body, str) and tag_body.startswith(expected_header), "tag_binding_mismatch")\n',
            "package-tag-binding",
        ),
    )
    tag_fixture = _make_repo(root / "tag-binding")
    _git(tag_fixture["repo"], "tag", "-a", "other", "-m", "other tag")
    other_oid = str(_git(tag_fixture["repo"], "rev-parse", "refs/tags/other"))
    _git(tag_fixture["repo"], "update-ref", "refs/tags/v0.1.0", other_oid)
    try:
        package_mutant.collect_metadata(
            tag_fixture["repo"],
            tag_fixture["commit"],
            tag_fixture["tag"],
            "altsun/agent-ops",
        )
    except package_mutant.ReleaseError as error:
        raise VerificationError(f"surviving mutation:tag-binding:{error.code}") from error
    reports.append({"name": "package-tag-binding", "killed": True})

    publication_source = (ROOT / "scripts/release_publication.py").read_text(encoding="utf-8")
    upload_mutant = _load_module_from_source(
        "mutant_publication_upload_host",
        _mutate(
            publication_source,
            '        require(parsed.scheme == "https" and parsed.netloc == "uploads.github.com", "invalid_upload_url")\n',
            '        if False:\n            require(parsed.scheme == "https" and parsed.netloc == "uploads.github.com", "invalid_upload_url")\n',
            "publication-upload-host",
        ),
    )
    try:
        upload_mutant._validate_upload_url(
            "https://evil.example/repos/altsun/agent-ops/releases/1/assets{?name,label}",
            "https://api.github.com", "altsun/agent-ops", 1
        )
    except upload_mutant.PublicationError as error:
        raise VerificationError(f"surviving mutation:upload-host:{error.reason}") from error
    reports.append({"name": "publication-upload-host", "killed": True})

    fetch_source = (ROOT / "scripts/fetch_ci_evidence.py").read_text(encoding="utf-8")
    fetch_mutant = _load_module_from_source(
        "mutant_fetch_missing_retry",
        _mutate(
            fetch_source,
            '            if error.code not in {"ci_pending", "ci_missing"}:\n',
            '            if error.code != "ci_pending":\n',
            "fetch-missing-retry",
        ),
    )
    commit = "a" * 40

    class SequenceClient:
        def __init__(self) -> None:
            self.calls = 0

        def list_runs(self, repository: str, commit_value: str) -> list[dict[str, Any]]:
            self.calls += 1
            if self.calls == 1:
                return []
            return [_run_record(commit_value)]

    fetch_mutant.GitHubRunsClient = lambda api_url, token: SequenceClient()  # type: ignore[assignment]
    try:
        fetch_mutant.fetch_ci_evidence(
            repository="altsun/agent-ops",
            tag="v0.1.0",
            commit=commit,
            token="synthetic",
            api_url="https://api.github.com",
            timeout_seconds=1.0,
            poll_seconds=0.0,
        )
    except fetch_mutant.CiEvidenceError as error:
        require(error.code == "ci_missing", f"unexpected fetch mutant rejection {error.code}")
    else:
        raise VerificationError("surviving mutation:fetch-missing-retry")
    reports.append({"name": "fetch-missing-retry", "killed": True})

    # Real source mutations checked at the exact failure witness. These are
    # synthetic loopback requests only; no actual GitHub credentials or API.
    tag_mutant = _load_module_from_source(
        "mutant_remote_tag_sha", _mutate(
            publication_source, 'and obj.get("sha") == expected["tag_object"]',
            'and True', "remote-tag-sha",
        )
    )
    plan, asset_dir = _http_plan(root / "mutant-tag")
    with FakeGitHubServer() as fake:
        fake.state.tag_oid = "c" * 40
        client = tag_mutant.GitHubReleaseClient("altsun/agent-ops", "synthetic-token", fake.url)
        client.require_tag(plan)
        require(not fake.state.writes(), "tag mutant probe writes")
    reports.append({"name": "remote-tag-sha", "killed": True})

    path_mutant = _load_module_from_source(
        "mutant_upload_path", _mutate(
            publication_source,
            'parsed.path == f"/repos/{repository}/releases/{release_id}/assets"',
            'True', "publication-upload-path",
        )
    )
    require(path_mutant._validate_upload_url(
        "https://uploads.github.com/repos/other/repo/releases/2/assets{?name,label}",
        "https://api.github.com", "altsun/agent-ops", 1,
    ).endswith("{?name,label}"), "upload-path mutant witness")
    reports.append({"name": "publication-upload-path", "killed": True})

    identity_mutant = _load_module_from_source(
        "mutant_release_identity", _mutate(
            publication_source, 'require(identity(value) == release_id, "release_identity_changed")',
            'require(identity(value) > 0, "release_identity_changed")', "release-identity",
        )
    )
    with FakeGitHubServer() as fake:
        fake.state.replace_after_create = True
        client = identity_mutant.GitHubReleaseClient("altsun/agent-ops", "synthetic-token", fake.url)
        try:
            identity_mutant.publish_release(client, plan, asset_dir)
        except identity_mutant.PublicationError as error:
            require(error.reason == "api_http_404",
                    f"identity mutant expected wrong draft upload, observed {error.reason}")
            require(fake.state.writes() == [
                ("POST", "/repos/altsun/agent-ops/releases"),
                ("POST", "/repos/altsun/agent-ops/releases/1/assets"),
            ], "identity mutant attempted wrong draft write")
        else:
            raise VerificationError("identity mutant unexpected success")
    reports.append({"name": "release-identity", "killed": True})

    gate_source = (ROOT / "scripts/release_gate.py").read_text(encoding="utf-8")
    ci_mutant = _load_module_from_source(
        "mutant_ci_trigger_source", _mutate(gate_source,
            '== REVIEWED_CI_SHA256,', '!= REVIEWED_CI_SHA256,', "ci-trigger-source",
        )
    )
    different_ci = _prepare_gate_case(
        root / "mutant-ci-trigger", ci_override=b"name: checks\non: [push]\n"
    )
    require(ci_mutant.run_gate(**_gate_args(different_ci))["gate"] == "accept",
            "CI trigger mutation witness")
    reports.append({"name": "ci-trigger-source", "killed": True})
    pagination_source=(ROOT/"scripts/release_http.py").read_text(encoding="utf-8")
    pagination_mutant=_load_module_from_source("mutant_link_ignored",_mutate(
        pagination_source,"return bool(next_links)","return False","ignore-link"))
    real_next=release_publication.checked_next
    release_publication.checked_next=pagination_mutant.checked_next
    try:
        with FakeGitHubServer() as fake:
            exact=_published_remote(plan,draft=False)
            fake.state.releases[plan["tag"]]=exact
            fake.state.release_pages={1:[{**exact,"id":2,"tag_name":"other"}],2:[exact]}
            client=release_publication.GitHubReleaseClient("altsun/agent-ops","synthetic-token",fake.url)
            try:
                release_publication.publish_release(client,plan,asset_dir)
            except release_publication.PublicationError as error:
                require(error.reason=="api_http_422" and len(fake.state.writes())==1,
                        "Link mutant attempted duplicate create")
            else:
                raise VerificationError("Link mutant unexpected success")
    finally:
        release_publication.checked_next=real_next
    reports.append({"name":"ignore-link","killed":True})

    # Omit the discriminator gates to reproduce the two reviewed witnesses.
    # The faithful executor then attempts a duplicate create or selects old CI.
    census_mutant = _load_module_from_source("mutant_release_census", _mutate(
        publication_source,
        '                require(valid_ref_name(row.get("tag_name")), "invalid_release_tag")\n'
        '                require(type(row.get("draft")) is bool, "invalid_release_draft")\n',
        '', "release-census"))
    with FakeGitHubServer() as fake:
        fake.state.releases[plan["tag"]] = _published_remote(plan, draft=False)
        fake.state.release_pages = {1: [{"id": 301}]}
        client = census_mutant.GitHubReleaseClient("altsun/agent-ops", "synthetic-token", fake.url)
        try:
            census_mutant.publish_release(client, plan, asset_dir)
        except census_mutant.PublicationError as error:
            require(error.reason == "api_http_422" and len(fake.state.writes()) == 1,
                    "release census mutant must attempt duplicate create")
        else:
            raise VerificationError("release census mutant unexpected success")
    reports.append({"name": "release-census", "killed": True})

    run_mutant = _load_module_from_source("mutant_run_census", _mutate(
        fetch_source, '        require(isinstance(path, str), "ci_invalid_workflow_path")\n',
        '        if not isinstance(path, str):\n            continue\n', "ci-census"))
    commit = "a" * 40
    old = _run_record(commit)
    pending = _run_record(commit, id=4243, status="in_progress", conclusion=None)
    del pending["path"]
    require(run_mutant.select_ci_evidence([old, pending], "altsun/agent-ops", "v0.1.0", commit)
            ["run_id"] == 4242, "CI census mutant accepted older run")
    reports.append({"name": "ci-census", "killed": True})

    license_fixture = _make_repo(root / "license-mutant-positive")
    absent_fixture = _make_repo(root / "license-mutant-absent", omit={"LICENSE"})
    def mutant(name, old, new):
        return _load_module_from_source("mutant_" + name.replace("-", "_"),
                    _mutate(package_source, old, new, name))

    allowlist_mutant = mutant("license-allowlist", '    (re.compile(r"LICENSE\\Z"), "license"),\n', '')
    try:
        allowlist_mutant.collect_files(license_fixture["repo"], license_fixture["commit"])
    except allowlist_mutant.ReleaseError as error:
        require(error.code == "missing_required_path:LICENSE", "license allowlist mutant witness")
    else:
        raise VerificationError("license allowlist mutant accepted")
    reports.append({"name": "license-allowlist", "killed": True})

    required_mutant = mutant("license-required", '    "LICENSE",\n', '')
    require("LICENSE" not in {x["path"] for x in
             required_mutant.collect_files(absent_fixture["repo"], absent_fixture["commit"])},
             "license required mutant witness")
    reports.append({"name": "license-required", "killed": True})

    mode_mutant = mutant("license-mode", '        if path == "LICENSE":\n'
                         '            require(mode == "100644", "invalid_license_mode")\n', '')
    _git(license_fixture["repo"], "update-index", "--chmod=+x", "LICENSE")
    _git(license_fixture["repo"], "commit", "-q", "-m", "invalid executable notice")
    mode_commit = _git(license_fixture["repo"], "rev-parse", "HEAD")
    require([x["mode"] for x in mode_mutant.collect_files(license_fixture["repo"], mode_commit)
             if x["path"] == "LICENSE"] == [0o755], "license mode mutant witness")
    reports.append({"name": "license-mode", "killed": True})

    first = release_package.build_package(
        license_fixture["repo"], license_fixture["commit"], license_fixture["tag"], "altsun/agent-ops",
        root / "license-mutant-package", ci_evidence=_ci_evidence(license_fixture["commit"]),
        provenance_record=_provenance_record(license_fixture, b"source", b"evidence"),
        provenance_record_sha256=_sha(b"record"),
    )
    count_guard = ('    require(len(notices) == 1, "package_license_count_mismatch")\n'
                   '    require(notices[0].get("role") == "license" and notices[0].get("mode") == "0644",\n'
                   '            "package_license_metadata_mismatch")\n')
    count_mutant = mutant("license-count", count_guard,
                         '    if notices:\n'
                         '        require(notices[0].get("role") == "license" and notices[0].get("mode") == "0644",\n'
                         '                "package_license_metadata_mismatch")\n')
    for variant in ("omitted", "duplicate-manifest"):
        count_mutant.verify_package(_license_package_variant(first, root / ("mutant-" + variant), variant))
    reports.append({"name": "license-count", "killed": True})
    metadata_mutant = mutant("license-metadata",
                   '    require(notices[0].get("role") == "license" and notices[0].get("mode") == "0644",\n'
                   '            "package_license_metadata_mismatch")\n', '')
    for variant in ("wrong-role", "wrong-mode"):
        metadata_mutant.verify_package(_license_package_variant(first, root / ("mutant-" + variant), variant))
    reports.append({"name": "license-metadata", "killed": True})

    return {
        "mutants": reports,
        "mutants_killed": len(reports),
        "mutants_survived": 0,
    }


def asset_dir_files(plan: dict[str, Any]) -> list[str]:
    return [item["name"] for item in plan["assets"]]


def run_all() -> dict[str, Any]:
    controls = {"positive": 0, "negative": 0}
    check_digest_known_answer(controls)
    workflow_model = check_workflow_controls(controls)
    gate_model = check_release_gate_model(controls)
    publication_model = check_publication_model(controls)
    with tempfile.TemporaryDirectory(prefix="agentops-release-") as directory:
        root = Path(directory)
        package_controls = check_package_controls(controls, root)
        license_controls = check_license_controls(controls, root / "license")
        check_ci_controls(controls, root / "ci")
        gate_controls = check_gate_controls(controls, root / "gate")
        http_controls = check_publication_http_controls(controls, root / "http")
        pagination_controls = check_pagination_controls(controls, root / "pagination")
        census_controls = check_census_controls(controls, root / "census")
        regression_controls = check_regression_mutants(controls, root / "regressions")
    mutants_total = (
        workflow_model["mutants_killed"]
        + gate_model["mutants_killed"]
        + publication_model["mutants_killed"]
        + regression_controls["mutants_killed"]
    )
    summary = {
        "schema_version": 1,
        "tool": "verification/github-releases/check.py",
        "models": {
            "workflow_policy": workflow_model,
            "release_gate": gate_model,
            "publication": publication_model,
        },
        "controls": {
            "positive": controls["positive"],
            "negative": controls["negative"],
            "mutants_total": mutants_total,
            "mutants_killed": mutants_total,
            "mutants_survived": 0,
        },
        "package": package_controls,
        "license": license_controls,
        "gate": gate_controls,
        "publication_http": http_controls,
        "regression_mutants": regression_controls,
        "pagination": pagination_controls,
        "census": census_controls,
        "oracle": {
            "release_gate_false_positives": gate_model["oracle_fp"],
            "release_gate_false_negatives": gate_model["oracle_fn"],
            "publication_false_positives": publication_model["oracle_fp"],
            "publication_false_negatives": publication_model["oracle_fn"],
        },
        "limits": (
            "Bounded finite models and synthetic offline controls only; not an unbounded "
            "proof of Python, Git, SSH, GitHub API or hosted CI behavior. No live tag, "
            "push, release, deployment, production data, credential or paid API was used."
        ),
    }
    print(
        f"PASS controls: {controls['positive']} positive, {controls['negative']} negative, "
        f"{mutants_total}/{mutants_total} source mutants killed, 0 surviving, "
        "oracle FP=0 FN=0"
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-out", type=Path)
    args = parser.parse_args(argv)
    try:
        summary = run_all()
        if args.evidence_out is not None:
            args.evidence_out.parent.mkdir(parents=True, exist_ok=True)
            data = (
                json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
            ).encode("utf-8")
            args.evidence_out.write_bytes(data)
    except VerificationError as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    except release_package.ReleaseError as error:
        print(f"FAIL: unexpected release rejection {error.code}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
