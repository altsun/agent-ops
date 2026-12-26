"""Measure isolated synthetic capture startup; never touch user configuration."""

import hashlib
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from agentops.settings import Settings, save_settings
from agentops.storage import Outbox

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_SHA256 = "d4c3705864caf0fcc9b81ff4687b6927c95c89c060421fb4eb2cf4ad3b7a301e"
SAMPLES = 30


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_object(pairs):
    data = {}
    for key, value in pairs:
        require(key not in data, "ambiguous benchmark fixture")
        data[key] = value
    return data


def load_fixture(path):
    # Bind the known synthetic fixture's semantic content across LF/CRLF.
    with path.open("rb") as stream:
        raw = stream.read(8193)
    require(len(raw) <= 8192, "benchmark fixture exceeds byte budget")
    fixture = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    require(isinstance(fixture, dict) and fixture.get("synthetic") is True,
            "benchmark fixture is not explicitly synthetic")
    canonical = json.dumps(fixture, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    require(hashlib.sha256(canonical.encode("utf-8")).hexdigest() == FIXTURE_SHA256,
            "benchmark fixture differs from the reviewed synthetic fixture")
    return fixture


def benchmark_environment(root, source, windows):
    # No inherited agent/API tokens, Python startup configuration, proxy,
    # real home or user PATH. Only Windows interpreter prerequisites survive.
    env = {key: source[key] for key in ("SYSTEMROOT", "WINDIR")
           if windows and key in source}
    env.update(
        HOME=str(root), USERPROFILE=str(root), XDG_CONFIG_HOME=str(root),
        XDG_DATA_HOME=str(root), TMPDIR=str(root), TEMP=str(root), TMP=str(root),
        AGENTOPS_DATA_DIR=str(root), PYTHON_KEYRING_BACKEND="keyring.backends.null.Keyring",
    )
    return env


def run_benchmark(fixture_path):
    fixture = load_fixture(fixture_path)
    durations = []
    with tempfile.TemporaryDirectory(prefix="agentops-synthetic-benchmark-") as temporary:
        root = Path(temporary)
        Outbox(root).initialize()
        save_settings(root, Settings(device_id=fixture["event"]["device_id"],
                                     api_url="http://127.0.0.1:1", environment="test"))
        environment = benchmark_environment(root, os.environ, os.name == "nt")
        for _ in range(SAMPLES):
            event = {**fixture["event"], "event_id": str(uuid4())}
            started = time.perf_counter()
            result = subprocess.run([sys.executable, "-I", "-m", "agentops.capture", "canonical-test"],
                                    input=json.dumps(event).encode(), capture_output=True,
                                    env=environment, cwd=root, timeout=10)
            require(type(result.returncode) is int and result.returncode == 0
                    and result.stdout == b"" and result.stderr == b"",
                    "synthetic capture subprocess failed or emitted output")
            durations.append((time.perf_counter() - started) * 1000)
        require(Outbox(root).status()["counts"] == {"pending": SAMPLES},
                "synthetic capture count differs from sample count")
    return {"synthetic": True, "samples": SAMPLES, "mode": "canonical-test",
            "scope": "process_startup_and_durable_capture", "network": False,
            "p50_ms": round(statistics.median(durations), 1),
            "p95_ms": round(statistics.quantiles(
                durations, n=100, method="inclusive")[94], 1)}


if __name__ == "__main__":
    print(json.dumps(run_benchmark(ROOT / "tests" / "fixtures" / "event.json")))
