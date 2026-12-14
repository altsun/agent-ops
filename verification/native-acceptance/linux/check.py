"""Run the portable AO-001 fixture checks on Linux without promoting the result."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

KIT = Path(__file__).resolve().parent.parent / "windows"
SCOPES = (
    ("cli", "reboot"),
    ("cli", "logon"),
    ("vscode", "reboot"),
    ("vscode", "logon"),
)


def summarize(receipt: object) -> dict[str, str | bool | int]:
    if (
        not isinstance(receipt, dict)
        or receipt.get("status") != "FIXTURE_PASS_NOT_NATIVE"
        or receipt.get("native_attested") is not False
        or not isinstance(receipt.get("cases"), list)
        or len(receipt["cases"]) != len(SCOPES)
    ):
        raise ValueError("not_a_portable_receipt")

    seen = set()
    for case in receipt["cases"]:
        if not isinstance(case, dict) or case.get("origin") != "fixture":
            raise ValueError("not_a_fixture_case")
        surface = case.get("surface")
        recovery = case.get("recovery")
        if not isinstance(surface, str) or not isinstance(recovery, str):
            raise ValueError("bad_fixture_scope")
        pair = (surface, recovery)
        if pair not in SCOPES or pair in seen:
            raise ValueError("bad_fixture_scope")
        seen.add(pair)

    return {"platform": "linux", "status": "FIXTURE_PASS_NOT_NATIVE",
            "cases": len(seen), "native_attested": False}


def run_fixture() -> dict[str, str | bool | int]:
    if not sys.platform.startswith("linux"):
        raise ValueError("linux_runner_required")
    with TemporaryDirectory(prefix="agentops-offline-fixture-") as directory:
        isolated = Path(directory)
        data = isolated / "fixtures"

        def invoke(script: str, *paths: Path) -> str:
            result = subprocess.run(
                [sys.executable, str(KIT / script), *map(str, paths)],
                cwd=isolated, check=True, capture_output=True, encoding="utf-8", timeout=60,
                env={"HOME": str(isolated), "TMPDIR": str(isolated), "PYTHONNOUSERSITE": "1",
                     "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"},
            )
            return result.stdout

        invoke("fixture.py", data)
        files = [data / f"{surface}-{recovery}.json" for surface, recovery in SCOPES]
        return summarize(json.loads(invoke("verify.py", *files)))


if __name__ == "__main__":
    print(json.dumps(run_fixture(), sort_keys=True))
