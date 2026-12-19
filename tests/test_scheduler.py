import json
import subprocess
import sys

import pytest
from typer.testing import CliRunner

from agentops import cli
from agentops.scheduler import dsh_task_script, manage_dsh_task, manage_task, task_script
from agentops.settings import Settings, save_settings
from agentops.storage import Outbox

DEVICE = "54fb2bfb-d99a-48f3-a2e9-77d3ae21c04c"  # Synthetic; never a real task.


def test_scheduler_preview_has_ownership_and_no_execution(tmp_path, monkeypatch):
    (tmp_path / "pythonw.exe").touch()
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    executable = tmp_path / "space đ agentops.exe"
    executable.touch()
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("preview executed task"))
    result = manage_task("install", DEVICE, executable)
    assert result["dry_run"] is True
    assert "unowned_task" in result["script"]
    assert "Register-ScheduledTask" in result["script"]
    assert "FromBase64String" in result["script"]
    assert "Unregister-ScheduledTask" in task_script("uninstall", DEVICE)
    assert "Get-ScheduledTask" in task_script("status", DEVICE)


def test_scheduler_rejects_untrusted_identity_and_action():
    with pytest.raises(ValueError):
        task_script("install", "bad'; Stop-Computer")
    with pytest.raises(ValueError):
        task_script("arbitrary", DEVICE)
    with pytest.raises(ValueError):
        dsh_task_script("arbitrary", DEVICE)


def test_dsh_scheduler_preview_is_separately_owned_and_has_no_execution(tmp_path, monkeypatch):
    (tmp_path / "pythonw.exe").touch()
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    executable = tmp_path / "agentops.exe"
    executable.touch()
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "events.db").touch()
    node = tmp_path / "node.exe"
    node.touch()
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("preview executed task"))
    result = manage_dsh_task("install", DEVICE, executable, sessions_root=sessions,
                             data_dir=data_dir, node=node)
    assert result["dry_run"] is True
    script = result["script"]
    assert f"agent-ops-dsh-{DEVICE}" in script
    assert f"agent-ops managed dsh import {DEVICE}" in script
    assert "unowned_task" in script
    assert "Register-ScheduledTask" in script
    assert "FromBase64String" in script
    assert "Unregister-ScheduledTask" in dsh_task_script("uninstall", DEVICE)
    assert "Get-ScheduledTask" in dsh_task_script("status", DEVICE)
    with pytest.raises(ValueError, match="dsh_task_parameters_required"):
        dsh_task_script("install", DEVICE)
    with pytest.raises(ValueError):
        dsh_task_script("install", "bad'; Stop-Computer")


def test_cli_dsh_scheduler_install_preview_uses_explicit_data_dir(tmp_path, monkeypatch, event):
    launcher = tmp_path / "pythonw.exe"
    launcher.touch()
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    executable = tmp_path / "agentops.exe"
    executable.touch()
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    data_dir = tmp_path / "data"
    Outbox(data_dir).initialize()
    save_settings(data_dir, Settings(device_id=event["device_id"],
                                     api_url="https://example.invalid"))
    result = CliRunner().invoke(cli.app, [
        "scheduler", "install-dsh", str(executable), "--sessions-root", str(sessions),
        "--data-dir", str(data_dir)])
    assert result.exit_code == 0, result.output
    preview = json.loads(result.stdout)
    assert preview["dry_run"] is True
    assert f"agent-ops-dsh-{event['device_id']}" in preview["script"]
