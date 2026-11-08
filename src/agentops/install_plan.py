"""Generate reviewable installation artifacts; never install or alter trust state."""

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any
from uuid import uuid4
from xml.etree.ElementTree import Element, SubElement, tostring

from agentops.catalog import atomic_text

EVENTS = ("SessionStart", "PostModelRequest", "Stop", "SessionEnd", "Interrupt")


def hook_plan(existing: Path, receiver: Path) -> dict[str, Any]:
    if not receiver.is_absolute() or not receiver.is_file():
        raise ValueError("installed_absolute_receiver_required")
    # Codex command handlers invoke a shell; reject metacharacters instead of pretending
    # list2cmdline alone escapes arbitrary executable paths for every supported shell.
    if any(c in str(receiver) for c in '\"%&|<>^!`$;\r\n'):
        raise ValueError("unsupported_receiver_path")
    original = json.loads(existing.read_text(encoding="utf-8")) if existing.exists() else {}
    hooks = original.setdefault("hooks", {})
    command = f'"{receiver}" codex'
    for event in EVENTS:
        groups = hooks.setdefault(event, [])
        if not any(handler.get("command") == command
                   for group in groups for handler in group.get("hooks", [])):
            groups.append({"hooks": [{"type": "command", "command": command,
                                       "timeout": 2}]})
    return original


def scheduler_xml(executable: Path) -> str:
    if not executable.is_absolute() or not executable.is_file():
        raise ValueError("installed_absolute_executable_required")
    launcher = Path(sys.executable).with_name("pythonw.exe")
    if not launcher.is_file():
        raise ValueError("installed_pythonw_required")
    task = Element("Task", {"version": "1.2",
                            "xmlns": "http://schemas.microsoft.com/windows/2004/02/mit/task"})
    triggers = SubElement(task, "Triggers")
    trigger = SubElement(triggers, "TimeTrigger")
    SubElement(trigger, "StartBoundary").text = "2026-01-01T00:00:00"
    repetition = SubElement(trigger, "Repetition")
    SubElement(repetition, "Interval").text = "PT5M"
    SubElement(trigger, "Enabled").text = "true"
    principals = SubElement(task, "Principals")
    principal = SubElement(principals, "Principal", {"id": "Owner"})
    SubElement(principal, "LogonType").text = "InteractiveToken"
    SubElement(principal, "RunLevel").text = "LeastPrivilege"
    settings = SubElement(task, "Settings")
    SubElement(settings, "MultipleInstancesPolicy").text = "IgnoreNew"
    SubElement(settings, "StartWhenAvailable").text = "true"
    SubElement(settings, "ExecutionTimeLimit").text = "PT2M"
    actions = SubElement(task, "Actions", {"Context": "Owner"})
    action = SubElement(actions, "Exec")
    SubElement(action, "Command").text = str(launcher)
    SubElement(action, "Arguments").text = subprocess.list2cmdline(
        ["-m", "agentops.background", str(executable), "telemetry", "sync", "--once"])
    return '<?xml version="1.0" encoding="utf-8"?>\n' + tostring(task, encoding="unicode")


def probe(executable: Path) -> dict[str, str]:
    result = subprocess.run([str(executable.resolve()), "--version"], check=True,
                            capture_output=True, text=True, timeout=10)
    # Version is not compatibility evidence. No config, credentials or transcripts read.
    version = result.stdout.strip()
    if len(version) > 128 or not version.startswith("codex-cli "):
        raise ValueError("unexpected_version_output")
    return {"version": version, "hooks": "unverified", "trust": "unknown",
            "token_mapping": "unverified", "native_smoke": "not_run"}


def write_plan(output: Path, content: str) -> None:
    if output.exists():
        raise ValueError("plan_output_already_exists")
    atomic_text(output, content)


def configure_hooks(home: Path, receiver: Path | None = None, *, uninstall: bool = False,
                    dry_run: bool = True) -> dict[str, Any]:
    """Install/uninstall only owned JSON groups. Calling code chooses a trusted home.

    Does not edit config.toml, trust state or native token semantics. Native use
    still needs per-surface approval and smoke evidence.
    """
    from agentops.catalog import fingerprint, safe_path
    home = home.resolve()
    path = safe_path(home, "hooks.json")
    state = safe_path(home, ".agentops-hooks.json")
    original = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    lock = json.loads(state.read_text(encoding="utf-8")) if state.exists() else None
    if uninstall and not lock:
        return {"dry_run": dry_run, "candidate": original, "trust": "unchanged",
                "compatibility": "unverified"}
    result = deepcopy(original)
    groups = result.setdefault("hooks", {})
    if lock:
        for event, owned in lock["groups"].items():
            matches = [g for g in groups.get(event, []) if fingerprint(g) == fingerprint(owned)]
            if len(matches) != 1:
                raise ValueError("owned_hook_missing_or_modified")
            groups[event].remove(matches[0])
            if not groups[event]:
                del groups[event]
    if not uninstall:
        if receiver is None:
            raise ValueError("receiver_required")
        # Reuse the validated plan's definitions without modifying any file.
        candidate = hook_plan(path, receiver)
        command = f'"{receiver}" codex'
        owned_groups = {}
        for event in EVENTS:
            # Never adopt an identical handler installed without our ownership record.
            if any(h.get("command") == command for g in groups.get(event, [])
                   for h in g.get("hooks", [])):
                raise ValueError("existing_unowned_handler")
            owned = next(g for g in candidate["hooks"][event]
                         if any(h.get("command") == command for h in g.get("hooks", [])))
            owned_groups[event] = owned
            groups.setdefault(event, []).append(owned)
        next_lock = {"schema_version": 1, "groups": owned_groups}
    else:
        next_lock = None
    if not dry_run:
        home.mkdir(parents=True, exist_ok=True)
        if path.exists():
            atomic_text(safe_path(home, f"hooks.agentops-backup-{uuid4()}.json"),
                        path.read_text(encoding="utf-8"))
        atomic_text(path, json.dumps(result, indent=2) + "\n")
        if next_lock is None:
            state.unlink(missing_ok=True)
        else:
            atomic_text(state, json.dumps(next_lock, indent=2) + "\n")
    return {"dry_run": dry_run, "candidate": result, "trust": "review_required",
            "compatibility": "unverified"}
