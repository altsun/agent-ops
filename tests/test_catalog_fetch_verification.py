"""Run the offline L3 catalog-fetch verification and compare its evidence."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

from agentops import catalog_release

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "verification/catalog-fetch/evidence.json"


def test_catalog_fetch_offline_verification_evidence(tmp_path):
    output = tmp_path / "evidence.json"
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            str(ROOT / "verification/catalog-fetch/check.py"),
            "--evidence-out",
            str(output),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stderr == ""
    assert "PASS controls:" in result.stdout
    assert "PASS oracle:" in result.stdout
    assert "FP=0 FN=0" in result.stdout
    assert (
        "PASS mutants: acceptance 8/8 killed, 0 surviving; "
        "diagnostic 6 still rejected, 6 reason changed"
    ) in result.stdout
    assert "surviving mutation" not in result.stderr
    assert EVIDENCE.read_bytes() == output.read_bytes()
    evidence = json.loads(output.read_text(encoding="utf-8"))
    assert evidence["schema_version"] == 2
    assert evidence["controls"]["positive"] >= 5
    assert evidence["controls"]["negative"] >= 30
    assert evidence["oracle"]["false_positive"] == 0
    assert evidence["oracle"]["false_negative"] == 0
    acceptance = evidence["mutants"]["acceptance_invariant"]
    assert acceptance["total"] == 8
    assert acceptance["survived"] == 0
    assert acceptance["killed"] == acceptance["total"]
    assert {item["name"] for item in acceptance["items"]} == {
        "pin-binding-removed",
        "tag-binding-removed",
        "commit-format-binding-removed",
        "allowlist-binding-removed",
        "archive-mode-binding-removed",
        "path-safety-and-allowlist-removed",
        "archive-and-materialize-hash-binding-removed",
        "overstrict-version-check",
    }
    for item in acceptance["items"]:
        assert item["verdict_flipped"] is True
        assert item["killed"] is True
        assert "failed" not in item["specificity"]
    diagnostic = evidence["mutants"]["diagnostic"]
    assert diagnostic["total"] == 6
    assert diagnostic["still_rejected"] == 6
    assert diagnostic["reason_changed"] == 6
    assert all(item["still_rejected"] for item in diagnostic["items"])
    historical = evidence["historical_v0_1_0_format"]
    assert historical["fetch"] == "accepted"
    assert historical["offline_sync"] == "accepted"
    assert "NOT RUN" in historical["actual_v0_1_0_release_artifact"]


def test_release_verification_allowlist_matches_packager():
    """The fetch verifier and release packager must agree on the allowlist."""
    path = ROOT / "scripts/release_package.py"
    spec = importlib.util.spec_from_file_location("release_package_under_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert [
        (pattern.pattern, role) for pattern, role in catalog_release.ALLOWLIST
    ] == [(pattern.pattern, role) for pattern, role in module.ALLOWLIST]
    assert catalog_release.REQUIRED_PATHS == module.REQUIRED_PATHS
    assert catalog_release.REQUIRED_GROUPS == module.REQUIRED_GROUPS
    assert any(
        pattern.fullmatch("catalog/agents.yaml") and role == "catalog"
        for pattern, role in catalog_release.ALLOWLIST
    )
