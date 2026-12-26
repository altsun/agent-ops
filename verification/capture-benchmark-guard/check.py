"""Finite admission/child-isolation checks of the actual capture benchmark."""
import hashlib
import itertools
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import types
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[2]
SOURCE = ROOT / "scripts" / "benchmark_capture.py"
SOURCE_SHA256 = "f6db89843219c340a937bdbfc847353c2cae85aea2ea692887c81c908c06b486"
FIXTURE = ROOT / "tests" / "fixtures" / "event.json"
BASE_BLOB = "fc8cac78c74443d5e10949c50464219f01e9a0bb"
BASE = "db1bcba1cf0794a03d5490b7b473c0b172ee2550"


def need(ok, message):
    if not ok:
        raise AssertionError(message)


def source_bytes(path, digest):
    need(path.resolve(strict=True) == SOURCE.resolve(strict=True), "wrong source path")
    raw = path.read_bytes()
    need(hashlib.sha256(raw).hexdigest() == digest, "wrong source bytes")
    return raw


RAW = source_bytes(SOURCE, SOURCE_SHA256)
KNOWN = json.loads(FIXTURE.read_bytes())
FIXTURE_CANONICAL = "d4c3705864caf0fcc9b81ff4687b6927c95c89c060421fb4eb2cf4ad3b7a301e"
need(hashlib.sha256(json.dumps(KNOWN, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
     == FIXTURE_CANONICAL, "known fixture changed")


class Harness:
    def __init__(self, exit_ok=True, stdout_ok=True, stderr_ok=True, count_ok=True):
        self.calls = []
        self.exit_ok, self.stdout_ok, self.stderr_ok, self.count_ok = exit_ok, stdout_ok, stderr_ok, count_ok
        self.outbox_root = None
        self.modules = {name: types.ModuleType(name) for name in
                        ("agentops", "agentops.settings", "agentops.storage")}
        self.modules["agentops"].__path__ = []
        self.modules["agentops.settings"].Settings = lambda **kwargs: kwargs
        self.modules["agentops.settings"].save_settings = lambda *args: None
        self.modules["agentops.storage"].Outbox = self.outbox

    def outbox(self, root):
        self.outbox_root = root
        return types.SimpleNamespace(initialize=lambda: None,
                                     status=lambda: {"counts": {"pending": 30 if self.count_ok else 29}})

    def fake_run(self, command, **kw):
        self.calls.append((command, kw))
        need(command == [sys.executable, "-I", "-m", "agentops.capture", "canonical-test"],
             "child import isolation or mode changed")
        env = kw["env"]
        root = str(self.outbox_root)
        expected = {name: root for name in
                    ("HOME", "USERPROFILE", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
                     "TMPDIR", "TEMP", "TMP", "AGENTOPS_DATA_DIR")}
        expected["PYTHON_KEYRING_BACKEND"] = "keyring.backends.null.Keyring"
        if os.name == "nt":
            expected.update({k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR") if k in os.environ})
        need(env == expected and str(kw["cwd"]) == root and kw["timeout"] == 10,
             "child environment/cwd differs from independent oracle")
        event = json.loads(kw["input"])
        need({k: v for k, v in event.items() if k != "event_id"} ==
             {k: v for k, v in KNOWN["event"].items() if k != "event_id"}, "fixture payload changed")
        return types.SimpleNamespace(returncode=0 if self.exit_ok else 1,
                                     stdout=b"" if self.stdout_ok else b"unexpected",
                                     stderr=b"" if self.stderr_ok else b"unexpected")

    def namespace(self, raw=RAW):
        ns = {"__file__": str(SOURCE), "__name__": "synthetic_fixture"}
        with patch.dict(sys.modules, self.modules):
            exec(compile(raw, str(SOURCE), "exec"), ns)
        return ns

    def run(self, path, raw=RAW):
        env = {"SYSTEMROOT": "synthetic-systemroot", "WINDIR": "synthetic-windir",
               "MANA_SYNTHETIC_SECRET": "synthetic-only", "AGENTOPS_UPLOAD_TOKEN": "synthetic-only",
               "PYTHONPATH": "synthetic-only", "HOME": "synthetic-only", "HTTP_PROXY": "synthetic-only"}
        with patch.dict(os.environ, env, clear=True), patch.object(subprocess, "run", self.fake_run):
            return self.namespace(raw)["run_benchmark"](path)


def cases(raw=RAW):
    counts = {"accepted": 0, "refused": 0}
    with tempfile.TemporaryDirectory() as directory:
        path = pathlib.Path(directory) / "fixture.json"
        for fixture_ok, exit_ok, stdout_ok, stderr_ok, count_ok in itertools.product((False, True), repeat=5):
            f = json.loads(json.dumps(KNOWN))
            if not fixture_ok:
                f["event"]["model"] = "synthetic-mutated-model"
            path.write_text(json.dumps(f), encoding="utf-8")
            h = Harness(exit_ok, stdout_ok, stderr_ok, count_ok)
            expected = all((fixture_ok, exit_ok, stdout_ok, stderr_ok, count_ok))
            try:
                report = h.run(path, raw)
            except ValueError:
                need(not expected, "valid benchmark rejected")
                need(len(h.calls) == (0 if not fixture_ok else 1 if not all((exit_ok, stdout_ok, stderr_ok)) else 30),
                     "failure accepted further child calls")
                counts["refused"] += 1
            else:
                need(expected and report["synthetic"] is True and report["samples"] == 30
                     and len(h.calls) == 30, "false synthetic receipt")
                counts["accepted"] += 1
    need(counts == {"accepted": 1, "refused": 31}, "non-vacuity")
    return counts


def fixture_controls(raw=RAW):
    h = Harness()
    with tempfile.TemporaryDirectory() as directory:
        path = pathlib.Path(directory) / "fixture.json"
        valid = json.dumps(KNOWN, indent=4).encode()
        path.write_bytes(valid.replace(b"\n", b"\r\n"))
        need(h.namespace(raw)["load_fixture"](path) == KNOWN, "CRLF acceptance")
        bad = [
            valid.replace(b'"synthetic": true', b'"synthetic": false'),
            valid.replace(b'"synthetic": true', b'"synthetic": 1'),
            b'{"synthetic":true,' + valid.lstrip()[1:],  # duplicate, identical marker
            valid + b" " * 8193,
        ]
        for payload in bad:
            path.write_bytes(payload)
            try:
                h.namespace(raw)["load_fixture"](path)
            except ValueError:
                continue
            raise AssertionError("invalid fixture accepted")
    return len(bad) + 1


def env_worlds(raw=RAW):
    candidate = Harness().namespace(raw)["benchmark_environment"]
    keys = ("SYSTEMROOT", "WINDIR", "PATH", "PYTHONPATH", "PYTHONOPTIMIZE",
            "MANA_SYNTHETIC_SECRET", "AGENTOPS_ADMIN_TOKEN", "HOME", "HTTP_PROXY", "TMP")
    count = 0
    for windows, bits in itertools.product((False, True), itertools.product((False, True), repeat=len(keys))):
        src = {k: "sentinel:" + k for k, present in zip(keys, bits, strict=True) if present}
        expected = dict.fromkeys(("HOME", "USERPROFILE", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
                                  "TMPDIR", "TEMP", "TMP", "AGENTOPS_DATA_DIR"), "synthetic-root")
        expected["PYTHON_KEYRING_BACKEND"] = "keyring.backends.null.Keyring"
        expected.update({k: src[k] for k in ("SYSTEMROOT", "WINDIR") if windows and k in src})
        need(candidate(pathlib.Path("synthetic-root"), src, windows) == expected, "environment projection")
        count += 1
    return count


def mutations():
    source = RAW.decode()
    changes = {
        "fixture_hash": ('hashlib.sha256(canonical.encode("utf-8")).hexdigest() == FIXTURE_SHA256', "True"),
        "returncode": ("type(result.returncode) is int and result.returncode == 0", "True"),
        "stdout": ('result.stdout == b""', "True"),
        "stderr": ('result.stderr == b""', "True"),
        "count": ('Outbox(root).status()["counts"] == {"pending": SAMPLES}', "True"),
        "environment": ("environment = benchmark_environment(root, os.environ, os.name == \"nt\")",
                        "environment = dict(os.environ)"),
        "isolated_import": ('sys.executable, "-I", "-m"', 'sys.executable, "-m"'),
        "duplicate": ('require(key not in data, "ambiguous benchmark fixture")', "pass"),
        "fixture_bytes": ('require(len(raw) <= 8192, "benchmark fixture exceeds byte budget")', "pass"),
    }
    for name, (a, z) in changes.items():
        need(source.count(a) == 1, "mutation anchor")
        mutant = source.replace(a, z).encode()
        try:
            if name in ("duplicate", "fixture_bytes"):
                fixture_controls(mutant)
            else:
                cases(mutant)
        except AssertionError:
            continue
        raise AssertionError("mutant survived: " + name)
    return len(changes)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as td:
        wrong = pathlib.Path(td) / SOURCE.name
        wrong.write_bytes(RAW)
        for path, digest in ((wrong, SOURCE_SHA256), (SOURCE, "0" * 64)):
            try:
                source_bytes(path, digest)
            except AssertionError:
                continue
            raise SystemExit("source negative survived")
    print(json.dumps({"admission_worlds": cases(), "fixture_controls": fixture_controls(),
                      "environment_worlds": env_worlds(), "mutants_rejected": mutations(),
                      "source_controls": 3}, sort_keys=True))
