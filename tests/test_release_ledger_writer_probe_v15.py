"""Rerun the inactive V15 conditional synthetic probe verifier."""
import subprocess
import sys
from pathlib import Path


def test_v15_inactive_conditional_writer_probe():
    root = Path(__file__).resolve().parents[1]
    checker = (
        root / "verification/github-releases/upload-only-preview/native-ledger-pilot"
        / "check-writer-probe-v15.py"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(checker)],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "V15 PASS worlds=256 admits=1 FP=0 FN=0" in result.stdout

def test_v15_inactive_workflow_integration_preview():
    root = Path(__file__).resolve().parents[1]
    checker = (
        root / "verification/github-releases/upload-only-preview/native-ledger-pilot"
        / "check-v15-integration-preview.py"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(checker)],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "V15 INTEGRATION PASS" in result.stdout

def test_v15_inactive_native_writer_binding_preview():
    root = Path(__file__).resolve().parents[1]
    checker = (
        root / "verification/github-releases/upload-only-preview/native-ledger-pilot"
        / "check-v15-native-preview.py"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(checker)],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "V15 NATIVE PASS" in result.stdout

def test_v15_exact_registration_projection():
    root = Path(__file__).resolve().parents[1]
    checker = (
        root / "verification/github-releases/upload-only-preview/native-ledger-pilot"
        / "check-v15-registration.py"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(checker), "--current-v15"],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert '"registration_exact": true' in result.stdout
    assert '"old_grant_actual_shell_rejections": 2' in result.stdout
    assert '"old_live_input_removed": true' in result.stdout


def test_v15_stdlib_native_runtime_projection():
    root = Path(__file__).resolve().parents[1]
    checker = (
        root / "verification/github-releases/upload-only-preview/native-ledger-pilot"
        / "check-v15-runtime-dependency.py"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(checker)],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "V15 STDLIB PASS" in result.stdout

def test_v15_portable_private_shell_fixture():
    root = Path(__file__).resolve().parents[1]
    checker = (
        root / "verification/github-releases/upload-only-preview/native-ledger-pilot"
        / "check-v15-portable-shell.py"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(checker)],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "V15 PORTABLE SHELL PASS" in result.stdout
