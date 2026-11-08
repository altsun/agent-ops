import subprocess
import sys

import pytest

from agentops.scheduler import manage_task, task_script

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
