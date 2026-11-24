"""Run an isolated Codex CLI against a synthetic loopback Responses server."""

import argparse
from contextlib import contextmanager
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading


ID_FIELDS = (
    "request_id", "client_request_id", "provider_request_id", "response_id",
    "model_request_id", "attempt_id", "model_attempt_id", "native_attempt_id",
    "source_record_id", "turn_id",
)
REQUEST_HEADERS = ("x-request-id", "x-client-request-id", "idempotency-key")
USAGE_FIELDS = (
    "input_tokens", "cached_input_tokens", "cache_write_input_tokens",
    "output_tokens", "reasoning_output_tokens", "total_tokens",
)
CASES = {"baseline": [200], "retry": [503, 200], "null_usage": [200], "two_attempts": [200, 200]}


def identifiers(values, fields, key):
    return {
        name: hmac.new(key, value.encode(), hashlib.sha256).hexdigest()
        for name in fields
        if isinstance(value := values.get(name), str) and 0 < len(value) <= 512
    }


def filter_callback(payload, key):
    usage = payload.get("token_usage")
    return {
        "event_valid": payload.get("hook_event_name") == "PostModelRequest",
        "status": payload.get("status") if payload.get("status") in
        ("completed", "failed", "cancelled", "canceled", "incomplete", "error") else None,
        "ids": identifiers(payload, ID_FIELDS, key),
        "usage_state": (
            "missing" if "token_usage" not in payload else
            "null" if usage is None else "object" if isinstance(usage, dict) else "invalid"
        ),
        "usage": {
            name: usage[name] for name in USAGE_FIELDS
            if type(usage.get(name)) is int and usage[name] >= 0
        } if isinstance(usage, dict) else None,
    }


def expected_usage(repo):
    fixture_path = repo / "tests" / "fixtures" / "codex-post-model-request.json"
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    if fixture["synthetic"] is not True or fixture["payload"]["hook_event_name"] != "PostModelRequest":
        raise ValueError("Expected the synthetic PostModelRequest fixture")
    return {name: fixture["payload"]["token_usage"][name] for name in USAGE_FIELDS}


@contextmanager
def responses_server(case, usage, key):
    requests = []
    statuses = CASES[case]

    class Handler(BaseHTTPRequestHandler):
        timeout = 5

        def log_message(self, *args):
            pass

        def do_POST(self):
            if self.path != "/v1/responses":
                self.send_error(404)
                return
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4_000_000:
                self.send_error(413)
                return
            if len(self.rfile.read(size)) != size:
                return
            index = len(requests)
            status = statuses[index] if index < len(statuses) else 400
            request_id = f"req_probe_{case}_{index + 1}"
            response_id = f"resp_probe_{case}_{index + 1}"
            issued = {"request_id": request_id}
            if status == 200:
                issued["response_id"] = response_id
            requests.append({
                "ordinal": index + 1,
                "http_status": status,
                "client_ids": identifiers(self.headers, REQUEST_HEADERS, key),
                "server_ids": identifiers(issued, issued, key),
            })
            if status == 200:
                output = []
                if case == "two_attempts" and index == 0:
                    # An unknown function prompts a follow-up without executing a tool.
                    output.append({
                        "type": "function_call", "id": "fc_probe", "call_id": "call_probe",
                        "name": "probe_nonexistent_function", "arguments": "{}", "status": "completed",
                    })
                response = {
                    "id": response_id, "object": "response", "status": "completed",
                    "output": output, "usage": None if case == "null_usage" else usage[index],
                }
                events = [{"type": "response.created", "response": {**response, "output": []}}]
                events.extend({"type": "response.output_item.done", "output_index": 0, "item": item}
                              for item in output)
                events.append({"type": "response.completed", "response": response})
                body = "".join(
                    f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events
                ).encode()
                content_type = "text/event-stream"
            else:
                body = b'{"error":{"message":"synthetic probe failure"}}'
                content_type = "application/json"
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("x-request-id", request_id)
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            yield server.server_port, requests
        finally:
            server.shutdown()
            worker.join()


def isolated_env(root, port):
    env = {
        name: os.environ[name] for name in
        ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "SYSTEMDRIVE")
        if name in os.environ
    }
    if os.name == "nt":
        env["PATH"] = str(Path(env["SYSTEMROOT"]) / "System32")
    else:
        env["PATH"] = os.defpath
    for name in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TMP", "TEMP", "TMPDIR",
                 "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"):
        env[name] = str(root)
    env.update(
        CODEX_HOME=str(root / "codex"), OTEL_SDK_DISABLED="true", RUST_LOG="off",
        HTTP_PROXY=f"http://127.0.0.1:{port}", HTTPS_PROXY=f"http://127.0.0.1:{port}",
        ALL_PROXY=f"http://127.0.0.1:{port}", NO_PROXY="127.0.0.1",
    )
    return env


def run_case(binary, root, case, expected, key):
    root.mkdir()
    workspace = root / "workspace"
    workspace.mkdir()
    expected_by_request = [expected.copy() for _ in CASES[case]]
    if case == "two_attempts":
        # Distinct usage identifies each controlled response independently of native IDs.
        expected_by_request[1]["input_tokens"] += 1
        expected_by_request[1]["total_tokens"] += 1
    usage = [{
        **{name: tokens[name] for name in ("input_tokens", "output_tokens", "total_tokens")},
        "input_tokens_details": {"cached_tokens": tokens["cached_input_tokens"]},
        "output_tokens_details": {"reasoning_tokens": tokens["reasoning_output_tokens"]},
    } for tokens in expected_by_request]
    with responses_server(case, usage, key) as (port, requests):
        env = isolated_env(root, port)
        home = Path(env["CODEX_HOME"])
        home.mkdir()
        # Keep shell arguments static and relative to the isolated working directory.
        shutil.copyfile(__file__, workspace / "probe_receiver.py")
        argv = [sys.executable, "-I", "probe_receiver.py", "--receive"]
        command = subprocess.list2cmdline(argv) if os.name == "nt" else shlex.join(argv)
        env["PROBE_CALLBACKS"] = str(workspace / "callbacks.jsonl")
        env["PROBE_KEY"] = key.hex()
        (home / "hooks.json").write_text(json.dumps({"hooks": {"PostModelRequest": [{
            "hooks": [{"type": "command", "command": command, "commandWindows": command}]
        }]}}), encoding="utf-8")
        (home / "config.toml").write_text(f"""
model = "synthetic-usage-probe"
model_provider = "probe"
approval_policy = "never"
check_for_update_on_startup = false
cli_auth_credentials_store = "file"
[analytics]
enabled = false
[features]
hooks = true
[model_providers.probe]
name = "Loopback probe"
base_url = "http://127.0.0.1:{port}/v1"
wire_api = "responses"
requires_openai_auth = false
request_max_retries = 1
stream_max_retries = 0
""", encoding="utf-8")
        try:
            result = subprocess.run(
                [binary, "exec", "--ephemeral", "--skip-git-repo-check", "--ignore-rules",
                 "--sandbox", "read-only", "--dangerously-bypass-hook-trust",
                 "Synthetic callback probe."],
                cwd=workspace, env=env, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60,
            )
            exit_code = result.returncode
        except subprocess.TimeoutExpired:
            exit_code = None
    records = workspace / "callbacks.jsonl"
    callbacks = [json.loads(line) for line in records.read_text(encoding="utf-8").splitlines()
                 ] if records.exists() else []
    for callback in callbacks:
        callback_values = set(callback["ids"].values())
        callback["matching_http_ordinals"] = [
            request["ordinal"] for request in requests
            if callback_values.intersection(
                set(request["client_ids"].values()) | set(request["server_ids"].values())
            )
        ]
        callback["matching_usage_ordinals"] = [
            index for index, request in enumerate(requests, 1)
            if request["http_status"] == 200 and (
                callback["usage_state"] == "null" if case == "null_usage"
                else callback["usage"] == expected_by_request[index - 1]
            )
        ]
    expected_callbacks = 2 if case == "two_attempts" else 1
    observed_usage = sorted(
        ordinal for callback in callbacks for ordinal in callback["matching_usage_ordinals"]
    )
    return {
        "exit_code": exit_code, "http_requests": requests, "callbacks": callbacks,
        "callback_count": len(callbacks),
        "observed": exit_code == 0 and [r["http_status"] for r in requests] == CASES[case]
        and len(callbacks) == expected_callbacks
        and observed_usage == [i for i, status in enumerate(CASES[case], 1) if status == 200]
        and all(c["event_valid"] and c["status"] == "completed"
                and len(c["matching_usage_ordinals"]) == 1 for c in callbacks),
    }


def main():
    if sys.argv[1:] == ["--receive"]:
        record = filter_callback(json.load(sys.stdin), bytes.fromhex(os.environ["PROBE_KEY"]))
        with Path(os.environ["PROBE_CALLBACKS"]).open("a", encoding="utf-8") as output:
            output.write(json.dumps(record) + "\n")
        return 0

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="agent-ops checkout")
    parser.add_argument("--codex", default="codex", help="Path or name of Codex CLI executable")
    args = parser.parse_args()
    binary = shutil.which(args.codex)
    if not binary:
        parser.error("Codex CLI executable was not found")
    binary = str(Path(binary).resolve())
    expected = expected_usage(args.repo)
    with tempfile.TemporaryDirectory(prefix="codex-probe-") as directory:
        root = Path(directory)
        version = subprocess.run(
            [binary, "--version"], cwd=root, env=isolated_env(root, 0),
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=10, check=True,
        ).stdout.decode().strip()
        if not re.fullmatch(r"codex-cli [0-9]+(?:\.[0-9]+)+(?:[-+][a-zA-Z0-9.+-]+)?", version):
            parser.error("Unexpected CLI version output")
        key = secrets.token_bytes(32)
        cases = {case: run_case(binary, root / case, case, expected, key) for case in CASES}
    print(json.dumps({"surface": "codex-cli", "version": version, "cases": cases}, indent=2))
    return 0 if all(case["observed"] for case in cases.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
