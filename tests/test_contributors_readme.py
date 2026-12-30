import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROOF = ROOT / "verification/contributors-readme"


def test_contributor_readme_offline_proof(tmp_path):
    evidence = json.loads((PROOF / "evidence.json").read_bytes())["v2"]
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
        assert observed == evidence["win_" + mode] == evidence["wsl_" + mode]
        assert observed["oracle_fp"] == observed["oracle_fn"] == 0
        assert observed["mutants"] == 11
        assert observed["reached"]["PR_CREATED"] == 1
