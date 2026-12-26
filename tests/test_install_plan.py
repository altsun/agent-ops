import json
import os
import subprocess
import sys
from pathlib import Path
from xml.etree.ElementTree import fromstring

import pytest

from agentops.install_plan import (
    configure_hooks,
    dsh_scheduler_xml,
    hook_plan,
    probe,
    scheduler_xml,
    write_plan,
)


def test_hook_merge_is_repeatable_and_preserves_other_handlers(tmp_path):
    receiver = tmp_path / "space unicode đ" / "agentops-capture.exe"
    receiver.parent.mkdir()
    receiver.touch()
    existing = tmp_path / "hooks.json"
    original = {"hooks": {"Stop": [{"hooks": [{"command": "user-owned"}]}]}}
    existing.write_text(json.dumps(original), encoding="utf-8")
    plan = hook_plan(existing, receiver)
    assert plan["hooks"]["Stop"][0]["hooks"][0]["command"] == "user-owned"
    assert json.loads(existing.read_text()) == original
    existing.write_text(json.dumps(plan), encoding="utf-8")
    assert hook_plan(existing, receiver) == plan
    assert "trust" not in json.dumps(plan)


def test_scheduler_artifact_and_no_overwrite(tmp_path, monkeypatch):
    launcher = tmp_path / "pythonw.exe"
    launcher.touch()
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    executable = tmp_path / "agentops.exe"
    executable.touch()
    xml = scheduler_xml(executable)
    root = fromstring(xml)
    ns = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
    assert root.find(".//t:Command", ns).text == str(launcher)
    assert root.find(".//t:Arguments", ns).text == subprocess.list2cmdline(
        ["-m", "agentops.background", str(executable), "telemetry", "sync", "--once"])
    assert root.find(".//t:Interval", ns).text == "PT5M"
    output = tmp_path / "task.xml"
    write_plan(output, xml)
    with pytest.raises(ValueError, match="already_exists"):
        write_plan(output, "replacement")


def test_scheduler_requires_windowless_runtime(tmp_path, monkeypatch):
    executable = tmp_path / "agentops.exe"
    executable.touch()
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    with pytest.raises(ValueError, match="installed_pythonw_required"):
        scheduler_xml(executable)


def test_dsh_scheduler_artifact_runs_explicit_import_with_data_dir(tmp_path, monkeypatch):
    launcher = tmp_path / "pythonw.exe"
    launcher.touch()
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    executable = tmp_path / "agentops.exe"
    executable.touch()
    sessions = tmp_path / "dsh sessions tiếng Việt"
    sessions.mkdir()
    data_dir = tmp_path / "agentops data"
    data_dir.mkdir()
    (data_dir / "events.db").touch()
    node = tmp_path / "node.exe"
    node.touch()
    xml = dsh_scheduler_xml(executable, sessions, data_dir, node=node)
    # In-memory Register-ScheduledTask -Xml strings must not carry an encoding.
    assert xml.startswith('<?xml version="1.0"?>')
    root = fromstring(xml)
    ns = {"t": "http://schemas.microsoft.com/windows/2004/02/mit/task"}
    assert root.find(".//t:Command", ns).text == str(launcher)
    assert root.find(".//t:Arguments", ns).text == subprocess.list2cmdline([
        "-m", "agentops.background", "--env", f"AGENTOPS_DATA_DIR={data_dir}",
        str(executable), "import-dsh", "--root", str(sessions), "--node", str(node)])
    assert root.find(".//t:Interval", ns).text == "PT5M"
    assert root.find(".//t:ExecutionTimeLimit", ns).text == "PT4M"
    assert root.find(".//t:MultipleInstancesPolicy", ns).text == "IgnoreNew"
    assert root.find(".//t:StartWhenAvailable", ns).text == "true"
    assert root.find(".//t:LogonType", ns).text == "InteractiveToken"
    assert root.find(".//t:RunLevel", ns).text == "LeastPrivilege"
    without_node = fromstring(dsh_scheduler_xml(executable, sessions, data_dir))
    assert "--node" not in without_node.find(".//t:Arguments", ns).text


def test_dsh_scheduler_requires_existing_absolute_explicit_paths(tmp_path, monkeypatch):
    executable = tmp_path / "agentops.exe"
    executable.touch()
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    with pytest.raises(ValueError, match="initialized_absolute_data_dir_required"):
        dsh_scheduler_xml(executable, sessions, data_dir)
    (data_dir / "events.db").touch()
    with pytest.raises(ValueError, match="absolute_dsh_sessions_root_required"):
        dsh_scheduler_xml(executable, tmp_path / "missing", data_dir)
    with pytest.raises(ValueError, match="absolute_node_executable_required"):
        dsh_scheduler_xml(executable, sessions, data_dir, node=Path("node.exe"))


def test_owned_hook_install_uninstall_and_drift_in_isolated_home(tmp_path):
    home = tmp_path / "synthetic-codex-home"
    home.mkdir()
    receiver = tmp_path / "agentops-capture.exe"
    receiver.touch()
    path = home / "hooks.json"
    original = {"hooks": {"Stop": [{"hooks": [{"command": "user-owned"}]}]}}
    path.write_text(json.dumps(original), encoding="utf-8")
    configure_hooks(home, receiver)
    assert json.loads(path.read_text()) == original
    configure_hooks(home, receiver, dry_run=False)
    first = json.loads(path.read_text())
    configure_hooks(home, receiver, dry_run=False)
    assert json.loads(path.read_text()) == first
    configure_hooks(home, uninstall=True, dry_run=False)
    assert json.loads(path.read_text()) == original
    configure_hooks(home, receiver, dry_run=False)
    changed = json.loads(path.read_text())
    changed["hooks"]["PostModelRequest"][0]["hooks"][0]["timeout"] = 5
    path.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(ValueError, match="modified"):
        configure_hooks(home, uninstall=True, dry_run=False)
    assert json.loads(path.read_text()) == changed

def test_probe_version_child_environment_is_scoped(tmp_path, monkeypatch):
    executable = tmp_path / "codex.exe"
    executable.touch()
    monkeypatch.setenv("MANA_SYNTHETIC_PROBE_SECRET", "fixture-only")
    monkeypatch.setenv("PYTHONPATH", "unrelated-fixture")
    calls = []

    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, "codex-cli fixture\n", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = probe(executable)
    assert result["version"] == "codex-cli fixture"
    assert result["trust"] == "unknown"
    assert len(calls) == 1
    argv, kwargs = calls[0]
    assert argv == [str(executable.resolve()), "--version"]
    allowed = {"PATH", "SYSTEMROOT", "WINDIR", "PATHEXT"} if os.name == "nt" else {"PATH"}
    assert kwargs["env"] == {key: os.environ[key] for key in allowed if key in os.environ}
    assert kwargs["timeout"] == 10 and kwargs["check"] is True


def test_probe_rejects_missing_or_directory(tmp_path, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("subprocess reached with an invalid probe path")

    monkeypatch.setattr(subprocess, "run", unexpected)
    for path in (tmp_path / "missing.exe", tmp_path):
        with pytest.raises(ValueError, match="installed_probe_executable_required"):
            probe(path)
