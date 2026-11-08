import json
import subprocess
import sys
from xml.etree.ElementTree import fromstring

import pytest

from agentops.install_plan import configure_hooks, hook_plan, scheduler_xml, write_plan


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
