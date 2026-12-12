import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "verification/native-acceptance/linux"

pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux fixture lane")


def test_linux_fixture_is_not_native_acceptance():
    finished = subprocess.run(
        [sys.executable, str(ROOT / "check.py")], check=True, capture_output=True,
        encoding="utf-8", timeout=135,
    )
    assert json.loads(finished.stdout) == {
        "platform": "linux", "status": "FIXTURE_PASS_NOT_NATIVE",
        "cases": 4, "native_attested": False,
    }


def test_linux_fixture_scope_model():
    subprocess.run(
        [sys.executable, str(ROOT / "formal.py")], check=True,
        capture_output=True, timeout=20,
    )
