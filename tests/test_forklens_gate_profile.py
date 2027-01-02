"""Run the exact inactive ForkLens profile proof as part of ordinary offline CI."""
import json
import subprocess
import sys
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[1]


def test_forklens_profile_identity_and_decision() -> None:
    profile = json.loads((ROOT / "merge-gate/profiles/forklens.json").read_text())
    schema = json.loads((ROOT / "merge-gate/schemas/profile.v1.schema.json").read_text())
    jsonschema.validate(profile, schema)
    checker = ROOT / "verification/merge-gate/forklens-bootstrap/check.py"
    result = subprocess.run(
        [sys.executable, "-I", "-B", str(checker)],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    receipt = json.loads(result.stdout)
    assert receipt["status"] == "PASS"
    assert receipt["fp"] == receipt["fn"] == receipt["decision_mismatches"] == 0
    assert receipt["worlds"] == 1050
    assert receipt["missing_local"] == "HOLD"
    assert receipt["authority"] == "NONE"
