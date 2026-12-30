import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROOF = ROOT / "verification/contributors-readme"


def test_contributor_readme_offline_proof(tmp_path):
    # Preserve V1-V3 receipts without claiming that they prove V4.
    historical = json.loads((PROOF / "evidence.json").read_bytes())["v3"]
    assert historical["win_normal"]["mutants"] == 18
    evidence = json.loads((PROOF / "v4-evidence.json").read_bytes())
    for mode in ("normal", "optimized"):
        output = tmp_path / (mode + ".json")
        options = ["-I", "-B"] + (["-O"] if mode == "optimized" else [])
        result = subprocess.run(
            [sys.executable, *options, str(PROOF / "check.py"), "--evidence-out", str(output)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert not result.stderr
        observed = json.loads(output.read_bytes())
        assert observed == evidence["linux_" + mode]
        assert observed["oracle_fp"] == observed["oracle_fn"] == 0
        assert observed["preflight_fp"] == observed["preflight_fn"] == 0
        assert observed["preflight_worlds"] == 128
        assert observed["preflight_accepted"] == 1
        assert observed["mutants"] == 26
        assert observed["post_preflight_drift_negative"] == 1
        assert observed["replay_zero_writes"] == 1
        assert observed["reached"]["PR_CREATED"] == 1
