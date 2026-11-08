"""Measure isolated synthetic capture startup; never touch user configuration."""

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

fixture = json.loads(Path("tests/fixtures/event.json").read_text(encoding="utf-8"))
assert fixture["synthetic"] is True
durations = []
with tempfile.TemporaryDirectory(prefix="agentops-synthetic-benchmark-") as temporary:
    root = Path(temporary)
    Outbox(root).initialize()
    save_settings(root, Settings(device_id=fixture["event"]["device_id"],
                                 api_url="http://127.0.0.1:1", environment="test"))
    environment = {**os.environ, "AGENTOPS_DATA_DIR": str(root),
                   "PYTHON_KEYRING_BACKEND": "keyring.backends.null.Keyring"}
    for name in ("AGENTOPS_UPLOAD_TOKEN", "AGENTOPS_REPORT_TOKEN", "AGENTOPS_ADMIN_TOKEN"):
        environment.pop(name, None)
    for _ in range(30):
        event = {**fixture["event"], "event_id": str(uuid4())}
        started = time.perf_counter()
        result = subprocess.run([sys.executable, "-m", "agentops.capture", "canonical-test"],
                                input=json.dumps(event).encode(), capture_output=True,
                                env=environment, timeout=10)
        assert result.returncode == 0 and not result.stdout and not result.stderr
        durations.append((time.perf_counter() - started) * 1000)
    assert Outbox(root).status()["counts"] == {"pending": 30}
print(json.dumps({"synthetic": True, "samples": 30, "mode": "canonical-test",
                  "scope": "process_startup_and_durable_capture", "network": False,
                  "p50_ms": round(statistics.median(durations), 1),
                  "p95_ms": round(statistics.quantiles(
                      durations, n=100, method="inclusive")[94], 1)}))
