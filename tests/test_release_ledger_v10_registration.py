import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECK = (
    ROOT
    / "verification/github-releases/upload-only-preview/native-ledger-pilot"
    / "check-v15-registration.py"
)


def test_exact_v10_registration_and_frozen_historical_proof():
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(CHECK), "--historical-v10"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stderr == ""
    receipt = json.loads(result.stdout)
    assert receipt["registration_exact"] is True
    assert receipt["historical_sha256"] == (
        "5eb5260467ada3d1d77f46dfce2ad06687442bd3d1f9b2247f18617919d6f16a"
    )
    assert receipt["current_sha256"] == (
        "07fd72c87b6365fde3d62844689e0d2a781653625edc1ddf0ad7dc64e5ab30b5"
    )
    assert receipt["registration_mutants"] == 7
    assert receipt["source_pin_controls"] == 2
    assert receipt["source_pin_mutants"] == 1
    assert receipt["historical"]["actual_shell_controls"] == 14
    assert receipt["historical"]["FP"] == receipt["historical"]["FN"] == 0
    assert receipt["pure"]["worlds"] == 1792
    assert receipt["pure"]["FP"] == receipt["pure"]["FN"] == 0
    assert receipt["integrated"]["actual_shell_controls"] == 30
    assert receipt["integrated"]["FP"] == receipt["integrated"]["FN"] == 0
    assert receipt["native"]["actual_controls"] == 76
    assert receipt["native"]["inline_shell_controls"] == 9
    assert receipt["native"]["source_mutants"] == 6
    assert receipt["native"]["literal_native_pair"] == 2
    assert receipt["native"]["max_inert_read_calls"] == 32
    assert receipt["portable_actual_shell"] is True
    assert receipt["portable_env_controls"] == 4
    assert receipt["bash_identity_controls"] == 20
    assert receipt["bash_identity_mutants"] == 3
    assert receipt["actual_hosted"] is False
    assert receipt["write_authority"] is False

def test_exact_v11_read_only_registration_and_diagnostic():
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(CHECK), "--historical-v13-registration"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stderr == ""
    receipt = json.loads(result.stdout)
    assert receipt == {
        "FN": 0,
        "FP": 0,
        "actual_hosted": False,
        "actual_shell": 4,
        "admission_worlds": 256,
        "admitted": 1,
        "mutants": 11,
        "negative": 38,
        "positive": 2,
        "write_authority": False,
        "writer_calls": 0,
    }


def test_v11_inactive_malformed_diagnostic_regression():
    proof = CHECK.parent / "check-expiring-diagnostic-prepare.py"
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(proof)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stderr == ""
    receipt = json.loads(result.stdout)
    assert receipt == {
        "actual_hosted": False,
        "false_negative": 0,
        "false_positive": 0,
        "mutants_killed": 5,
        "negative": 41,
        "positive": 2,
        "write_authority": False,
        "writer_calls": 0,
    }

def test_exact_historical_v11_read_only_registration():
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(CHECK), "--historical-v11"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stderr == ""
    assert json.loads(result.stdout) == {
        "FN": 0,
        "FP": 0,
        "actual_hosted": False,
        "actual_shell": 4,
        "admission_worlds": 256,
        "admitted": 1,
        "mutants": 11,
        "negative": 38,
        "positive": 2,
        "write_authority": False,
        "writer_calls": 0,
    }


def test_v12_ruleset_fixed_subfield_diagnostic():
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(CHECK), "--historical-v12"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stderr == ""
    assert json.loads(result.stdout) == {
        "FN": 0,
        "FP": 0,
        "actual_hosted": False,
        "mutants": 4,
        "negative": 28,
        "positive": 3,
        "write_authority": False,
        "writer_calls": 0,
    }

def test_v13_exact_rfc3339_instant_only_correction():
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(CHECK), "--historical-v13"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stderr == ""
    assert json.loads(result.stdout) == {
        "FN": 0,
        "FP": 0,
        "actual_hosted": False,
        "mutants_killed": 4,
        "negative": 25,
        "positive": 5,
        "redundant_FN": 0,
        "redundant_FP": 0,
        "redundant_reason_differences": 2,
        "redundant_single_guard_survivors": 2,
        "redundant_worlds": 16,
        "write_authority": False,
        "writer_calls": 0,
    }

def test_exact_historical_v14_dual_timestamp_read_only_registration():
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(CHECK), "--historical-v14"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stderr == ""
    assert json.loads(result.stdout) == {
        "FN": 0,
        "FP": 0,
        "actual_hosted": False,
        "actual_shell": 4,
        "admission_worlds": 256,
        "admitted": 1,
        "mutants": 9,
        "negative": 28,
        "positive": 5,
        "redundant_FN": 0,
        "redundant_FP": 0,
        "redundant_reason_differences": 1,
        "redundant_single_guard_survivors": 3,
        "redundant_worlds": 15,
        "write_authority": False,
        "writer_calls": 0,
    }
