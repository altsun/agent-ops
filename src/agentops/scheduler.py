"""Explicit owner-account Windows task lifecycle; no background installation."""

import base64
import json
import os
import subprocess
from pathlib import Path
from typing import Any
from uuid import UUID

from agentops.install_plan import scheduler_xml


def task_script(action: str, device: str, executable: Path | None = None) -> str:
    if action not in {"install", "status", "uninstall"}:
        raise ValueError("invalid_scheduler_action")
    identity = str(UUID(device))
    name = f"agent-ops-sync-{identity}"
    description = f"agent-ops managed sync {identity}"
    script = f"""$ErrorActionPreference = 'Stop'
$name = '{name}'
$description = '{description}'
$task = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if ($task -and $task.Description -ne $description) {{ throw 'unowned_task' }}
"""
    if action == "install":
        if executable is None:
            raise ValueError("executable_required")
        xml = scheduler_xml(executable)
        # The XML itself is data, never interpolated PowerShell syntax.
        encoded = base64.b64encode(xml.encode()).decode()
        script += f"""$encodedXml = '{encoded}'
$xmlText = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($encodedXml))
[xml]$xml = $xmlText
$info = $xml.CreateElement('RegistrationInfo', $xml.DocumentElement.NamespaceURI)
$desc = $xml.CreateElement('Description', $xml.DocumentElement.NamespaceURI)
$desc.InnerText = $description
[void]$info.AppendChild($desc)
[void]$xml.DocumentElement.PrependChild($info)
$owner = [Security.Principal.WindowsIdentity]::GetCurrent().Name
if ($task) {{
  Register-ScheduledTask -TaskName $name -Xml $xml.OuterXml -User $owner -Force | Out-Null
}} else {{
  Register-ScheduledTask -TaskName $name -Xml $xml.OuterXml -User $owner | Out-Null
}}
@{{status='installed'; task=$name}} | ConvertTo-Json -Compress
"""
    elif action == "uninstall":
        script += """if ($task) { Unregister-ScheduledTask -TaskName $name -Confirm:$false }
@{status='not_installed'; task=$name} | ConvertTo-Json -Compress
"""
    else:
        script += """$state = if ($task) { $task.State.ToString() } else { 'not_installed' }
@{status=$state; task=$name; native_smoke='unverified'} | ConvertTo-Json -Compress
"""
    return script


def manage_task(action: str, device: str, executable: Path | None = None, *,
                dry_run: bool = True) -> dict[str, Any]:
    script = task_script(action, device, executable)
    if dry_run:
        return {"dry_run": True, "script": script, "native_smoke": "unverified"}
    if os.name != "nt":
        raise ValueError("windows_scheduler_only")
    encoded = base64.b64encode(script.encode("utf-16-le")).decode()
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive",
                             "-EncodedCommand", encoded], capture_output=True, timeout=30)
    if result.returncode:
        # Task errors can contain personal paths; do not surface raw stderr.
        raise ValueError("scheduler_operation_failed")
    return dict(json.loads(result.stdout.decode("utf-8-sig")))
