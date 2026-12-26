"""Replay the prior bounded-resource defect with a synthetic mocked child."""
import ast
import json
import subprocess
import types
from typing import Any

from agentops.callback_probe import MAX_CLI_STDOUT, PROMPT, ProbeError

BASE = "db1bcba1cf0794a03d5490b7b473c0b172ee2550"


def main() -> None:
    # Source only; not a real CLI or real provider request.
    src = subprocess.check_output(
        ["git", "show", f"{BASE}:src/agentops/callback_probe.py"]
    ).decode()
    node = next(n for n in ast.parse(src).body
                if isinstance(n, ast.FunctionDef) and n.name == "run_cli")
    prefix = (b'{"type":"thread.started","thread_id":"fixture"}\n'
              b'{"type":"turn.completed","usage":{}}\n')
    payload = prefix + b"x" * (MAX_CLI_STDOUT + 1 - len(prefix))
    calls = 0

    def mocked_run(command, **kwargs):
        nonlocal calls
        calls += 1
        return subprocess.CompletedProcess(command, 0, payload)

    shim = types.SimpleNamespace(
        run=mocked_run, DEVNULL=subprocess.DEVNULL, PIPE=subprocess.PIPE,
        TimeoutExpired=subprocess.TimeoutExpired,
    )
    namespace = {
        "json": json, "subprocess": shim, "ProbeError": ProbeError,
        "PROMPT": PROMPT, "Any": Any,
    }
    exec(compile(ast.Module(body=[node], type_ignores=[]),
                 "<frozen-baseline-run-cli>", "exec"), namespace)
    result = namespace["run_cli"]("synthetic-never-launched", 1)
    if result != ("fixture", {}) or calls != 1 or len(payload) != MAX_CLI_STDOUT + 1:
        raise SystemExit("Expected baseline acceptance was not reproduced")
    print(json.dumps({"baseline_accepts_over_cap": True, "synthetic_bytes": len(payload),
                      "cap": MAX_CLI_STDOUT, "subprocess_calls_mocked": 1, "external_calls": 0}))


if __name__ == "__main__":
    main()
