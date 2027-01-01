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
    assert "PASS mutants: 6/6 killed, 0 surviving" in result.stdout
    assert "surviving mutation" not in result.stderr
    assert EVIDENCE.read_bytes() == output.read_bytes()
    evidence = json.loads(output.read_text(encoding="utf-8"))
    assert evidence["controls"]["positive"] >= 3
    assert evidence["controls"]["negative"] >= 30
    assert evidence["oracle"]["false_positive"] == 0
    assert evidence["oracle"]["false_negative"] == 0
    assert evidence["mutants"]["total"] == 6
    assert evidence["mutants"]["survived"] == 0
    assert evidence["mutants"]["killed"] == evidence["mutants"]["total"]
    names = {item["name"] for item in evidence["mutants"]["items"]}
    assert names == {
        "hash-pin-binding",
        "version-binding",
        "tag-binding",
        "commit-binding",
        "allowlist-binding",
        "path-safety-binding",
    }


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
