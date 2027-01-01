"""Versioned stdlib-only exact historical/current intent proof runner."""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
PROOF = ROOT / "verification/contributors-intent-bridge"
COMBINED = ROOT / "verification/contributors-relationships-reader-combined"
PLANNER = "scripts/plan-contributors-readme.py"
BRIDGE = "verification/contributors-intent-bridge/bridge.py"
CHECK = "verification/contributors-intent-bridge/check.py"
OLD_PIN = "8194895770ef868412e240146bca7469f8f561d94ed215f62f4d17dbb85c6ca1"
CURRENT_PIN = "643751babdcaa4460ea35cd2c23d804d9336ca91489f86a7779d5cdb41be8824"
OLD_BRIDGE = "5dec5eb6287fff7a8906fe6feee423560254ca1a08d914449e7d6bfdd5b308fd"
CURRENT_BRIDGE = "117c631c03f61acc8b5173abe5b5c60186c9288b2fb83ed6315f0cf261dbde3c"
COMMON = {
    BRIDGE: OLD_BRIDGE,
    CHECK: "24f8419926a620c8866d61e0dec691327331b6313fe6eaea50f69b5cc05de0ae",
    "scripts/preview-contributors-reader-p2.py":
        "021160d908d3c92635bbd3c2cd0c716f319c4c59654c4989777ae51dd0ced3bd",
    ".github/workflows/contributors-readme.yml":
        "a36d264a58cfb8f33610bed376a641c63ffcecb1789e3692036e12f7f6b16799",
    "verification/contributors-planner/check.py":
        "07bffd9c9607879f6f39a8241f54af71a1e8ae5dabb3b3ff2756708daf1b32f3",
    "verification/contributors-intent-bridge/evidence.json":
        "a19543a054bf045e8acac85db7a6d26949e59533011e80a0c4aa085200493a23",
}


def checked(data, expected):
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("intent source pin drift")
    return data


def materialize(dest, current):
    # Verify every input byte against a literal reviewed SHA before execution.
    common = {name: checked((ROOT / name).read_bytes(), pin) for name, pin in COMMON.items()}
    old = checked((COMBINED / "historical-planner-445ba5f.py.fixture").read_bytes(), OLD_PIN)
    current_source = checked((ROOT / PLANNER).read_bytes(), CURRENT_PIN)
    if current:
        # Exactly one explicit reviewed pin substitution for the compatibility
        # witness. Never derive a new expected pin from an unreviewed file.
        raw = common[BRIDGE]
        if raw.count(OLD_PIN.encode()) != 1:
            raise ValueError("intent pin anchor drift")
        common[BRIDGE] = checked(
            raw.replace(OLD_PIN.encode(), CURRENT_PIN.encode()), CURRENT_BRIDGE
        )
    common[PLANNER] = current_source if current else old
    for path, data in common.items():
        target = dest / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)



DRIFT_PATHS = (
    PLANNER, BRIDGE, "verification/contributors-planner/check.py",
    "verification/contributors-relationships-reader-combined/historical-planner-445ba5f.py.fixture",
)


def need(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def verify(dest, current, opts):
    evidence = json.loads((PROOF / "evidence.json").read_bytes())
    materialize(dest, current)
    result = subprocess.run(
        [sys.executable, "-I", "-B", *opts, str(dest / CHECK)],
        cwd=dest, capture_output=True, text=True, timeout=30, check=False,
    )
    need(result.returncode == 0 and not result.stderr, "actual intent proof failed")
    got = json.loads(result.stdout)
    need(got.pop("elapsed_seconds") >= 0, "elapsed")
    need(got.pop("source_sha256") == (CURRENT_BRIDGE if current else OLD_BRIDGE), "bridge pin")
    need(got.pop("writer_authority") is False and got.pop("actual_provider_calls") is False, "authority")
    need(got == evidence["result"], "historical/current literal oracle")


def reject_drift(dest, path, current):
    original = Path.read_bytes
    target = ROOT / path

    def corrupted(self):
        data = original(self)
        return data + b"\n" if self == target else data

    with patch.object(Path, "read_bytes", corrupted):
        try:
            materialize(dest, current)
        except ValueError as exc:
            need(str(exc) == "intent source pin drift", "wrong corruption refusal")
        else:
            raise RuntimeError("input drift admitted")
    need(not list(dest.iterdir()), "corruption wrote fixture")


def main():
    with tempfile.TemporaryDirectory(prefix="intent-proof-") as parent:
        root = Path(parent)
        opts = ["-O"] if sys.flags.optimize else []
        for current in (False, True):
            dest = root / ("current" if current else "historical")
            verify(dest, current, opts)
        count = 0
        for current in (False, True):
            for path in DRIFT_PATHS:
                dest = root / ("drift-" + str(count))
                dest.mkdir()
                reject_drift(dest, path, current)
                count += 1
        need(count == 8, "drift controls")
        evidence = json.loads((PROOF / "evidence.json").read_bytes())
        print(json.dumps({"historical":evidence["result"],"current":evidence["result"],
                          "actual_materialization_drift_negatives":count,"actual_provider_calls":0,
                          "writer_authority":False},sort_keys=True))


if __name__ == "__main__":
    main()
