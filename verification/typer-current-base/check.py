"""Exact current-base Typer lock delta and independent CLI known answers."""
import argparse
from copy import deepcopy
import hashlib
import inspect
import itertools
import json
from pathlib import Path
import tomllib

ROOT = Path(__file__).resolve().parents[2]
LOCK_SHA = "111086ac2b2ddb8361d0900a71b5922fbf8ee808a9257e645e2c63ed4d05299d"
OTHER_SHA = "76c94de646d8da5821701bb3f8980ea71549f6221ce270321e62fff13104a77c"
VERSION = "0.30.1"
SOURCE = {"registry": "https://pypi.org/simple"}
DEPS = [
    {"name": "annotated-doc"},
    {"name": "colorama", "marker": "sys_platform == 'win32'"},
    {"name": "pydantic"}, {"name": "rich"}, {"name": "shellingham"},
]
SDIST = {
    "url": "https://files.pythonhosted.org/packages/18/51/023fa24a8cae06262fa95852a55cf91f243b32cc353af74fe23b2cfb770a/typer-0.30.1.tar.gz",
    "hash": "sha256:bd3dc915be19531d07f0414cef6b93353168238b323a310b48175d1c11aaedb0",
    "size": 212779, "upload-time": "2026-12-26T13:11:23.797Z",
}
WHEEL = {
    "url": "https://files.pythonhosted.org/packages/8f/1a/2e6a4175e32b1761f722d58d0cabcf3120ba4b6f36d83600d93c67a299d8/typer-0.30.1-py3-none-any.whl",
    "hash": "sha256:598887a1a4367d0d2ff3d94006e35a60acd410a6911c63d1df4250e70391b0bd",
    "size": 124277, "upload-time": "2026-12-26T13:11:22.272Z",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def projection(data):
    result = deepcopy(data)
    result["package"] = [p for p in data["package"] if p["name"] != "typer"]
    return digest(json.dumps(result, sort_keys=True, separators=(",", ":"),
                             ensure_ascii=True, allow_nan=False).encode("ascii"))


def decision(data):
    rows = data["package"]
    targets = [p for p in rows if p["name"] == "typer"]
    if len(targets) != 1:
        return "target-count"
    target = targets[0]
    if target.get("version") != VERSION:
        return "version"
    if target.get("source") != SOURCE or target.get("dependencies") != DEPS:
        return "dependency-identity"
    if target.get("sdist") != SDIST or target.get("wheels") != [WHEEL]:
        return "artifact"
    if projection(data) != OTHER_SHA:
        return "other-lock"
    return "PASS"


def require(ok, reason):
    if not ok:
        raise SystemExit(reason)


def parse_exact(raw):
    # Git can materialize LF or uniform CRLF on Windows; no other edits.
    if b"\r" in raw:
        require(raw.count(b"\r") == raw.count(b"\r\n") == raw.count(b"\n"),
                "mixed-newline")
        raw = raw.replace(b"\r\n", b"\n")
    require(digest(raw) == LOCK_SHA, "lock-byte-identity")
    return tomllib.loads(raw.decode("utf-8"))


def model(data):
    original = inspect.getsource(decision)
    guards = (
        "if len(targets) != 1:",
        'if target.get("version") != VERSION:',
        'if target.get("source") != SOURCE or target.get("dependencies") != DEPS:',
        'if target.get("sdist") != SDIST or target.get("wheels") != [WHEEL]:',
        "if projection(data) != OTHER_SHA:",
    )
    reasons = ("target-count", "version", "dependency-identity", "artifact", "other-lock")
    witnesses = {}
    admits = fp = fn = 0
    for bits in itertools.product((True, False), repeat=5):
        sample = deepcopy(data)
        target = next(p for p in sample["package"] if p["name"] == "typer")
        if not bits[0]:
            sample["package"].append(deepcopy(target))
        if not bits[1]:
            target["version"] = "0.29.5"
        if not bits[2]:
            target["dependencies"][1]["marker"] = "sys_platform == 'linux'"
        if not bits[3]:
            target["wheels"][0]["hash"] = "sha256:" + "0" * 64
        if not bits[4]:
            sample["revision"] = -99
        expected = bits == (True, True, True, True, True)
        result = decision(sample)
        admits += result == "PASS"
        fp += result == "PASS" and not expected
        fn += result != "PASS" and expected
        if bits.count(False) == 1:
            index = bits.index(False)
            require(result == reasons[index], "reason-specific negative mismatch")
            witnesses[index] = sample
    require((admits, fp, fn) == (1, 0, 0), "bounded oracle mismatch")
    killed = 0
    for index, guard in enumerate(guards):
        require(original.count(guard) == 1, "mutation anchor drift")
        scope = dict(globals())
        exec(compile(original.replace(guard, "if False:", 1), "<mutant>", "exec"), scope)
        require(scope["decision"](data) == "PASS", "mutant positive changed")
        require(scope["decision"](witnesses[index]) == "PASS", "mutant survived")
        killed += 1
    # Independently distinguish raw byte changes and line-ending handling.
    raw = (ROOT / "uv.lock").read_bytes().replace(b"\r\n", b"\n")
    require(parse_exact(raw.replace(b"\n", b"\r\n")) == data, "CRLF parity")
    for wrong, reason in ((raw + b"\n", "lock-byte-identity"),
                          (raw.replace(b"\n", b"\r\n", 1), "mixed-newline")):
        try:
            parse_exact(wrong)
        except SystemExit as exc:
            require(str(exc) == reason, "byte negative mismatch")
        else:
            raise SystemExit("byte negative admitted")
    return {"worlds": 32, "admitted": admits, "FP": fp, "FN": fn,
            "reason_negatives": 7, "CRLF_positive": 1, "mutants_killed": killed}


def cli_controls():
    # Scope is explicitly runtime; refuse unverified dependency or source.
    from importlib.metadata import version
    from unittest.mock import patch
    require(version("typer") == VERSION, "exact typer runtime missing")
    from typer.testing import CliRunner
    from agentops import cli
    require(Path(cli.__file__).resolve() == ROOT / "src/agentops/cli.py",
            "CLI is not this checkout")
    runner = CliRunner()
    # Independent literal known answers; the real reporter is never called.
    data = {"from": "2026-01-01", "to": "2026-02-01", "timezone": "UTC",
            "rows": [{"group_key": "synthetic", "known_amount": "0.123456789",
                      "output_tokens": None}]}
    with patch.object(cli, "report_data", return_value=data) as report:
        for command, endpoint in (("usage", "/v1/usage"), ("cost", "/v1/costs")):
            report.reset_mock()
            result = runner.invoke(cli.app, [command, "--format", "json",
                                             "--group-by", "model", "--from", "2026-01-01",
                                             "--to", "2026-02-01", "--timezone", "UTC"])
            require(result.exit_code == 0 and json.loads(result.stdout) == data,
                    "CLI known answer mismatch")
            require(report.call_count == 1 and report.call_args.args ==
                    ("api-equivalent", "model", "2026-01-01", "2026-02-01", "UTC", endpoint),
                    "CLI argument binding mismatch")
        for args, expected in ((["usage", "--help"], 0),
                               (["not-an-agentops-command"], 2),
                               (["cost", "--period", "fortnight"], 2),
                               (["usage", "--format"], 2)):
            report.reset_mock()
            result = runner.invoke(cli.app, args)
            require(result.exit_code == expected and report.call_count == 0,
                    "CLI help/invalid parsing mismatch")
    return {"runtime": "PASS", "CLI_controls": 6, "provider_calls": 0}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime", action="store_true")
    args = parser.parse_args()
    data = parse_exact((ROOT / "uv.lock").read_bytes())
    require(len(data["package"]) == 65 and decision(data) == "PASS", "lock projection mismatch")
    receipt = model(data)
    receipt.update(cli_controls() if args.runtime else {"runtime": "NOT RUN"})
    print(json.dumps(receipt, sort_keys=True))


if __name__ == "__main__":
    main()
