import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "verification/github-releases/evidence.json"


def test_github_releases_offline_verification_models_controls_and_evidence(tmp_path):
    output = tmp_path / "evidence.json"
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            str(ROOT / "verification/github-releases/check.py"),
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
    assert "PASS gate model: 177147 ternary states, 1 accepted, oracle FP=0 FN=0" in result.stdout
    assert "PASS publication model: 2049 states" in result.stdout
    assert "PASS workflow policy:" in result.stdout
    assert "32/32 source mutants killed" in result.stdout
    assert "0 surviving" in result.stdout
    assert "surviving mutation:" not in result.stderr
    assert result.stderr == ""
    assert EVIDENCE.read_bytes() == output.read_bytes()
    evidence = json.loads(output.read_text(encoding="utf-8"))
    assert evidence["oracle"] == {
        "publication_false_negatives": 0,
        "publication_false_positives": 0,
        "release_gate_false_negatives": 0,
        "release_gate_false_positives": 0,
    }
    assert evidence["controls"]["mutants_survived"] == 0
    assert evidence["controls"]["mutants_killed"] == evidence["controls"]["mutants_total"]
    assert evidence["regression_mutants"]["mutants_killed"] == 15
    assert evidence["license"]["positive"] == 2
    assert evidence["license"]["negative"] == 10
    assert evidence["license"]["paths"] == 8
    assert evidence["census"] == {"positive": 2, "negative": 36}
    assert evidence["regression_mutants"]["mutants_survived"] == 0
    assert evidence["controls"]["positive"] > 0
    assert evidence["controls"]["negative"] > 0


def test_github_releases_synthetic_upload_framing():
    result = subprocess.run(
        [
            sys.executable, "-I", "-B",
            str(ROOT / "verification/github-releases/check-upload-framing.py"),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "9 literal worlds FP=0 FN=0; 4 invalid length controls" in result.stdout
    assert "2/2 source mutants" in result.stdout
    assert "8/8 loopback exact 404, two POSTs, no PATCH" in result.stdout
    assert result.stderr == ""
