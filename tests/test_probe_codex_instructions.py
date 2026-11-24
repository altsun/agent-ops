"""Unit tests for the synthetic provider; these never execute a native Codex CLI."""

import json
import runpy
import shutil
import subprocess
import tomllib
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

import pytest

PROBE = runpy.run_path("scripts/probe-codex-instructions.py")


def test_marker_order_ignores_non_instruction_fields_and_preserves_duplicates():
    markers = {"global_base": "GLOBAL_1", "root_base": "ROOT_2", "child_base": "CHILD_3"}
    payload = {
        "instructions": "GLOBAL_1",
        "input": [
            {"role": "developer", "content": [{"type": "input_text", "text": "ROOT_2"}]},
            {"role": "user", "content": "CHILD_3 ROOT_2"},
            {"role": "assistant", "content": "GLOBAL_1"},
            {"type": "function_call_output", "role": "user", "content": "GLOBAL_1"},
        ],
        "metadata": {"unrelated": "GLOBAL_1"},
    }
    assert PROBE["marker_order"](payload, markers) == [
        "global_base", "root_base", "child_base", "root_base",
    ]


def post(port, payload, path="/v1/responses"):
    opener = build_opener(ProxyHandler({}))
    request = Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"}, method="POST")
    with opener.open(request, timeout=5) as response:
        return response.read().decode()


def test_provider_rejects_wrong_model_and_route_without_retaining_payload():
    with PROBE["provider"]({"root_base": "SYNTHETIC_1"}) as (port, observed, rejected):
        with pytest.raises(HTTPError, match="400"):
            post(port, {"model": "wrong", "instructions": "SYNTHETIC_1"})
        with pytest.raises(HTTPError, match="404"):
            post(port, {"model": PROBE["MODEL"]}, "/unexpected")
        body = post(port, {"model": PROBE["MODEL"], "instructions": "SYNTHETIC_1"})
    assert "response.completed" in body
    assert observed == [["root_base"]]
    assert len(rejected) == 2


@pytest.mark.parametrize("case", list(PROBE["CASES"]))
def test_run_case_with_simulated_transport(tmp_path, monkeypatch, case):
    git_binary = shutil.which("git")
    assert git_binary
    real_run = subprocess.run

    def fake_run(argv, **kwargs):
        if argv[0] != "fake-codex":
            return real_run(argv, **kwargs)
        env = kwargs["env"]
        assert "OPENAI_API_KEY" not in env and "AGENTOPS_UPLOAD_TOKEN" not in env
        assert "CODEX_HOME" in env and "--sandbox" in argv and "read-only" in argv
        home = Path(env["CODEX_HOME"])
        config = tomllib.loads((home / "config.toml").read_text(encoding="utf-8"))
        assert config["features"]["hooks"] is False
        assert config["model_providers"]["probe"]["requires_openai_auth"] is False
        cwd = kwargs["cwd"]
        root = home.parent / "project"
        folders = [home, root] + ([root / "child"] if cwd == root / "child" else [])
        # A fake payload validates the harness, NOT the installed Codex discovery algorithm.
        content = []
        for folder in folders:
            override = folder / "AGENTS.override.md"
            base = folder / "AGENTS.md"
            content.append((override if override.exists() else base).read_text(encoding="utf-8"))
        port = int(config["model_providers"]["probe"]["base_url"].split(":")[-1].split("/")[0])
        post(port, {"model": config["model"], "instructions": "\n".join(content)})
        return subprocess.CompletedProcess(argv, 0)

    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-not-a-secret")
    monkeypatch.setattr(subprocess, "run", fake_run)
    report = PROBE["run_case"]("fake-codex", git_binary, tmp_path / case, case)
    assert report["observed"] is True
    assert report["observed_orders"] == [PROBE["CASES"][case][-1]]


@pytest.mark.parametrize(
    "problem", ["reversed", "duplicate", "missing", "excluded", "retry", "exit"],
)
def test_run_case_fails_closed_on_bad_observations(tmp_path, monkeypatch, problem):
    git_binary = shutil.which("git")
    assert git_binary
    real_run = subprocess.run

    def fake_run(argv, **kwargs):
        if argv[0] != "fake-codex":
            return real_run(argv, **kwargs)
        home = Path(kwargs["env"]["CODEX_HOME"])
        project = home.parent / "project"
        config = tomllib.loads((home / "config.toml").read_text(encoding="utf-8"))
        global_text = (home / "AGENTS.md").read_text(encoding="utf-8")
        root_text = (project / "AGENTS.md").read_text(encoding="utf-8")
        child_text = (project / "child/AGENTS.md").read_text(encoding="utf-8")
        contents = {
            "reversed": root_text + global_text,
            "duplicate": global_text + root_text + root_text,
            "missing": global_text,
            "excluded": global_text + root_text + child_text,
            "retry": global_text + root_text,
            "exit": global_text + root_text,
        }
        port = int(config["model_providers"]["probe"]["base_url"].split(":")[-1].split("/")[0])
        payload = {"model": config["model"], "instructions": contents[problem]}
        post(port, payload)
        if problem == "retry":
            post(port, payload)
        return subprocess.CompletedProcess(argv, 1 if problem == "exit" else 0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    report = PROBE["run_case"]("fake-codex", git_binary, tmp_path / problem, "root_base")
    assert report["observed"] is False
