"""Observe Codex CLI instruction loading via a synthetic, loopback-only Responses endpoint."""

import argparse
import json
import os
import platform
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from uuid import UUID

# Expected order from the Codex AGENTS.md discovery documentation, not a renderer.
CASES = {
    "root_base": (False, False, False, False, ["global_base", "root_base"]),
    "child_base": (True, False, False, False, ["global_base", "root_base", "child_base"]),
    "child_override": (True, False, False, True, ["global_base", "root_base", "child_override"]),
    "root_overrides": (False, True, True, True, ["global_override", "root_override"]),
    "all_overrides": (True, True, True, True,
                      ["global_override", "root_override", "child_override"]),
}
LABELS = tuple(f"{scope}_{kind}" for scope in ("global", "root", "child")
               for kind in ("base", "override"))
MODEL = "synthetic-instruction-probe"


def marker_order(payload, markers):
    """Look only in model-visible instruction/message text, never metadata or tool results."""
    texts = []
    if isinstance(payload.get("instructions"), str):
        texts.append(payload["instructions"])
    items = payload.get("input", [])
    if isinstance(items, list):
        for item in items:
            if (not isinstance(item, dict)
                    or item.get("role") not in ("developer", "system", "user")):
                continue
            if item.get("type", "message") != "message":
                continue
            content = item.get("content")
            if isinstance(content, str):
                texts.append(content)
            elif isinstance(content, list):
                texts.extend(part["text"] for part in content if isinstance(part, dict)
                             and part.get("type") in ("input_text", "text")
                             and isinstance(part.get("text"), str))
    text = "\n".join(texts)
    reverse = {token: label for label, token in markers.items()}
    pattern = re.compile("|".join(re.escape(token) for token in reverse))
    return [reverse[match.group()] for match in pattern.finditer(text)]


@contextmanager
def provider(markers):
    observations = []
    rejected = []

    class Handler(BaseHTTPRequestHandler):
        timeout = 5

        def log_message(self, *args):
            pass

        def reject(self, code=400):
            rejected.append(True)
            self.send_error(code)

        def do_CONNECT(self):
            self.reject(403)

        def do_GET(self):
            self.reject(404)

        def do_POST(self):
            if self.path != "/v1/responses":
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    if 0 < size <= 4_000_000:
                        self.rfile.read(size)
                except (ValueError, OSError):
                    pass
                self.reject(404)
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 4_000_000:
                    raise ValueError("request_size")
                raw = self.rfile.read(size)
                if len(raw) != size:
                    raise ValueError("incomplete_request")
                payload = json.loads(raw)
                if not isinstance(payload, dict) or payload.get("model") != MODEL:
                    raise ValueError("unexpected_model")
                observations.append(marker_order(payload, markers))
            except (ValueError, OSError):
                self.reject()
                return
            # No model inference: finish the Responses stream with synthetic usage.
            response = {"id": "resp_instruction_probe", "object": "response", "status": "completed",
                        "output": [], "usage": {"input_tokens": 0, "output_tokens": 0,
                                                "total_tokens": 0,
                                                "input_tokens_details": {"cached_tokens": 0},
                                                "output_tokens_details": {"reasoning_tokens": 0}}}
            events = [{"type": kind, "response": response} for kind in
                      ("response.created", "response.completed")]
            body = "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"
                           for event in events).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server.server_port, observations, rejected
        finally:
            server.shutdown()
            thread.join()


def isolated_env(root, port, git_binary):
    env = {name: os.environ[name] for name in
           ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "SYSTEMDRIVE") if name in os.environ}
    system_path = str(Path(env["SYSTEMROOT"]) / "System32") if os.name == "nt" else os.defpath
    env["PATH"] = os.pathsep.join((str(Path(git_binary).parent), system_path))
    for name in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TMP", "TEMP", "TMPDIR",
                 "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"):
        env[name] = str(root)
    proxy = f"http://127.0.0.1:{port}"
    env.update(CODEX_HOME=str(root / "codex"), OTEL_SDK_DISABLED="true", RUST_LOG="off",
               HTTP_PROXY=proxy, HTTPS_PROXY=proxy, ALL_PROXY=proxy, NO_PROXY="127.0.0.1",
               http_proxy=proxy, https_proxy=proxy, all_proxy=proxy, no_proxy="127.0.0.1",
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ATTR_NOSYSTEM="1",
               GIT_ALLOW_PROTOCOL="file", GIT_TERMINAL_PROMPT="0")
    return env


def fixture(root, case, markers, git_binary, env, port):
    child_cwd, global_override, root_override, child_override, _ = CASES[case]
    home, project = root / "codex", root / "project"
    child = project / "child"
    home.mkdir()
    child.mkdir(parents=True)
    subprocess.run([git_binary, "init", "--quiet", str(project)], env=env, check=True,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   timeout=10)
    for scope, folder, override in (("global", home, global_override),
                                    ("root", project, root_override),
                                    ("child", child, child_override)):
        content = f"Synthetic marker: {markers[scope + '_base']}\n"
        if scope == "root":
            content = "<!-- agentops:begin -->\n" + content + "<!-- agentops:end -->\n"
        (folder / "AGENTS.md").write_text(content, encoding="utf-8")
        if override:
            (folder / "AGENTS.override.md").write_text(
                f"Synthetic marker: {markers[scope + '_override']}\n", encoding="utf-8")
    (home / "config.toml").write_text(f'''model = "{MODEL}"
model_provider = "probe"
approval_policy = "never"
check_for_update_on_startup = false
cli_auth_credentials_store = "file"
[analytics]
enabled = false
[features]
hooks = false
[model_providers.probe]
name = "Loopback instruction probe"
base_url = "http://127.0.0.1:{port}/v1"
wire_api = "responses"
requires_openai_auth = false
request_max_retries = 0
stream_max_retries = 0
[projects.{json.dumps(str(project))}]
trust_level = "trusted"
''', encoding="utf-8")
    return child if child_cwd else project


def run_case(binary, git_binary, root, case):
    root.mkdir()
    markers = {label: "AO_PROBE_" + secrets.token_hex(16) for label in LABELS}
    expected = CASES[case][-1]
    exit_code = None
    with provider(markers) as (port, observations, rejected):
        env = isolated_env(root, port, git_binary)
        cwd = fixture(root, case, markers, git_binary, env, port)
        try:
            result = subprocess.run([binary, "exec", "--ephemeral", "--sandbox", "read-only",
                                     "Synthetic instruction discovery probe."],
                                    cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                    timeout=45)
            exit_code = result.returncode
        except subprocess.TimeoutExpired:
            pass
    # One request only: retries/unknown traffic/duplicates/missing markers cannot pass.
    return {"expected": expected, "observed_orders": observations, "exit_code": exit_code,
            "unexpected_http_count": len(rejected),
            "observed": exit_code == 0 and observations == [expected] and not rejected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex", help="Trusted native CLI executable")
    parser.add_argument("--device-id", required=True,
                        help="Same synthetic UUID as distribution report")
    parser.add_argument("--offline-confirmed", action="store_true",
                        help="Confirm external network isolation (loopback remains enabled)")
    args = parser.parse_args()
    if not args.offline_confirmed:
        parser.error("Disconnect external network or block egress before running this probe")
    binary, git_binary = shutil.which(args.codex), shutil.which("git")
    if not binary or not git_binary:
        parser.error("Native Codex CLI and Git executables are required")
    try:
        device_id = str(UUID(args.device_id))
        binary, git_binary = str(Path(binary).resolve()), str(Path(git_binary).resolve())
        with tempfile.TemporaryDirectory(prefix="agentops instruction ") as directory:
            root = Path(directory).resolve()
            version = subprocess.run([binary, "--version"], cwd=root,
                                     env=isolated_env(root, 1, git_binary),
                                     stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10,
                                     check=True).stdout.decode().strip()
            if not re.fullmatch(r"codex-cli [0-9]+(?:\.[0-9]+)+(?:[-+][a-zA-Z0-9.+-]+)?", version):
                raise ValueError("unexpected_cli_version")
            cases = {case: run_case(binary, git_binary, root / case, case) for case in CASES}
    except (OSError, ValueError, subprocess.SubprocessError):
        print(json.dumps({"observed": False, "error": "native_probe_failed"}))
        return 1
    report = {"schema_version": 1, "evidence": "native_cli_with_synthetic_provider",
              "probe_device_id": device_id, "os": platform.system(), "version": version,
              "cases": cases, "observed": all(case["observed"] for case in cases.values()),
              "external_egress_isolation": "operator_confirmed_not_verified_by_script"}
    print(json.dumps(report, indent=2))
    return 0 if report["observed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
