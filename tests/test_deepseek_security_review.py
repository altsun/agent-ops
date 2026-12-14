import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "deepseek_security_review.py"
PACK = ROOT / "tests" / "fixtures" / "security-review" / "pack.json"
REPLIES = PACK.with_name("responses.json")


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), str(PACK), *args], cwd=ROOT,
                          capture_output=True, text=True, check=False)


def test_preview_and_evaluate_through_cli():
    preview = run()
    assert preview.returncode == 0 and preview.stderr == ""
    data = json.loads(preview.stdout)
    assert data["eligible_cases"] == 2
    assert "write_export" not in preview.stdout
    result = run("--approval", data["approval_sha256"], "--fixture-response", str(REPLIES))
    assert result.returncode == 0 and result.stderr == ""
    review = json.loads(result.stdout)
    assert review["verdict"] == "fixture-only"
    assert review["network_calls"] == review["estimated_charge_microusd"] == 0
    assert review["simulated_cases"] == 2
    assert review["skipped_dependency_only"] == 1
    assert review["finding_counts"] == {"private-data": 1}
    assert review["anchors"][0]["line"] == 1
    assert "Another local account" not in result.stdout


def test_cli_refuses_stale_approval_and_partial_options():
    for opts in (("--approval", "0" * 64, "--fixture-response", str(REPLIES)),
                 ("--fixture-response", str(REPLIES)), ("--live",)):
        failure = run(*opts)
        assert failure.returncode == 2
        assert failure.stdout == ""


def test_bounded_admission_and_negative_controls():
    check = subprocess.run(
        [sys.executable, str(ROOT / "verification" / "security-review" / "check.py")],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    assert "1024 bounded admission states; 3 weakened gates rejected" in check.stdout


def test_execution_has_no_network_shell_or_file_writes():
    harness = """
import pathlib
import runpy
import sys

script, pack, replies = map(pathlib.Path, sys.argv[1:])
sys.path.insert(0, str(script.parent))
sys.dont_write_bytecode = True
from deepseek_review_pilot import read_json
from deepseek_security_review import prepare

approval = prepare(read_json(pack))["approval_sha256"]

def forbid(event, args):
    if (event.startswith(("socket.", "subprocess.", "os.exec", "os.spawn", "sqlite3."))
            or event == "os.system"
            or event == "open" and args[2] & 3):
        raise AssertionError(event)

sys.addaudithook(forbid)
sys.argv = [str(script), str(pack), "--approval", approval, "--fixture-response", str(replies)]
runpy.run_path(str(script), run_name="__main__")
"""
    proc = subprocess.run(
        [sys.executable, "-B", "-c", harness, str(SCRIPT), str(PACK), str(REPLIES)],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    assert json.loads(proc.stdout)["verdict"] == "fixture-only"
